"""La sesion por SSH contra un servidor SSH de mentira: comandos largos, conexiones que se cortan y copias que llegan mal.

    cd app && python -B -m unittest pruebas.prueba_ssh -v
"""
import hashlib
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import paramiko

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402

import sesiones  # noqa: E402

LLAVE = paramiko.RSAKey.generate(2048)
MUCHO = 5 << 20          # mas de lo que cabe en la ventana del canal (2 MB): si nadie lo lee, el comando se queda parado


class Archivos(paramiko.SFTPServerInterface):
    """La carpeta personal de la PC del servidor."""

    def __init__(self, server, *a, **k):
        super().__init__(server, *a, **k)
        self.pc = server.pc

    def _de(self, ruta):
        return os.path.join(self.pc.casa, ruta.replace("/casa", "", 1).lstrip("/"))

    def canonicalize(self, path):
        return "/casa" if path == "." else path

    def stat(self, path):
        return paramiko.SFTPAttributes.from_stat(os.stat(self._de(path)))

    lstat = stat

    def open(self, path, flags, attr):
        if self.pc.sftp_mudo:
            self.pc.fin.wait(20)
        h = paramiko.SFTPHandle(flags)
        if flags & os.O_WRONLY or flags & os.O_RDWR:
            h.writefile = open(self._de(path), "wb", buffering=0)
            if self.pc.disco_lleno:
                h.write = lambda desde, datos: paramiko.SFTP_FAILURE
            return h
        h.readfile = open(self._de(path), "rb")
        if self.pc.estropear:
            leer = h.read
            h.read = lambda desde, cuanto: (lambda d: b"\0" * len(d) if isinstance(d, bytes) else d)(leer(desde, cuanto))
        h.stat = lambda: self.stat(path)
        return h


    def chattr(self, path, attr):
        return paramiko.SFTP_OK

    def posix_rename(self, de, a):
        os.replace(self._de(de), self._de(a))
        return paramiko.SFTP_OK


class Entrada(paramiko.ServerInterface):
    def __init__(self, pc):
        self.pc = pc

    def check_auth_password(self, usuario, pw):
        return paramiko.AUTH_SUCCESSFUL if pw == "clave" else paramiko.AUTH_FAILED

    def get_allowed_auths(self, usuario):
        return "password"

    def check_channel_request(self, clase, n):
        return paramiko.OPEN_SUCCEEDED

    def check_channel_exec_request(self, canal, orden):
        threading.Thread(target=self.pc.correr, args=(canal, orden.decode()), daemon=True).start()
        return True


class PcSsh:
    def __init__(self):
        self.casa, self.fin = tempfile.mkdtemp(), threading.Event()
        self.ordenes, self.conexiones, self.estropear, self.sftp_mudo, self.disco_lleno = [], [], False, False, False
        self.escucha = socket.create_server(("127.0.0.1", 0))
        self.puerto = self.escucha.getsockname()[1]
        threading.Thread(target=self._atender, daemon=True).start()

    def _atender(self):
        while True:
            try:
                c, _ = self.escucha.accept()
            except OSError:
                return
            t = paramiko.Transport(c)
            t.add_server_key(LLAVE)
            t.set_subsystem_handler("sftp", paramiko.SFTPServer, Archivos)
            t.start_server(server=Entrada(self))
            self.conexiones.append(t)

    def correr(self, canal, orden):
        self.ordenes.append(orden)
        time.sleep(0.02)          # que la respuesta a "exec" salga antes que lo que dice el comando
        codigo = 0
        if orden == "largo":
            self.fin.wait(20)
        elif orden == "mudo":
            canal.shutdown_write()          # ya no va a decir nada, pero tampoco dice que termino
            return self.fin.wait(20)
        elif orden == "errores":
            canal.sendall_stderr(b"e" * MUCHO)
            canal.sendall(b"listo")
            codigo = 3
        elif orden == "cortar":
            canal.sendall(b"a medi")
            return canal.get_transport().close()
        elif orden.startswith("sha256sum"):
            with open(os.path.join(self.casa, orden.split("~/", 1)[1].strip("'")), "rb") as f:
                canal.sendall(hashlib.sha256(f.read()).hexdigest().encode() + b"  -\n")
        else:
            canal.sendall(orden.encode())
        canal.send_exit_status(codigo)
        canal.close()

    def cerrar(self):
        self.fin.set()
        self.escucha.close()
        for t in self.conexiones:
            t.close()
        shutil.rmtree(self.casa, ignore_errors=True)


class PruebaSsh(unittest.TestCase):
    def setUp(self):
        self.pc = PcSsh()
        self.addCleanup(self.pc.cerrar)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        conectar = paramiko.SSHClient.connect
        for p in (mock.patch.object(sesiones, "KNOWN_HOSTS", os.path.join(self.tmp, "known_hosts")),
                  mock.patch.object(paramiko.SSHClient, "connect", lambda cli, host, **k: conectar(cli, host, port=self.pc.puerto, **k))):
            p.start()
            self.addCleanup(p.stop)
        self.s = S.Sesion()
        self.addCleanup(self.s.cerrar)
        huella = "SHA256:" + __import__("base64").b64encode(hashlib.sha256(LLAVE.asbytes()).digest()).decode().rstrip("=")
        self.s.conectar("127.0.0.1", "ana", "clave", huella)

    def en_hilo(self, funcion):
        r = []

        def correr():
            try:
                r.append(funcion())
            except Exception as e:
                r.append(e)
        h = threading.Thread(target=correr, daemon=True)
        h.start()
        return h, r

    def esperar_orden(self, orden):
        fin = time.monotonic() + 10
        while orden not in self.pc.ordenes and time.monotonic() < fin:
            time.sleep(0.01)
        self.assertIn(orden, self.pc.ordenes)

    def test_uno_largo_no_deja_esperando_a_los_demas(self):
        """Un respaldo tarda media hora: mientras, la pantalla pregunta el estado cada pocos segundos."""
        h, largo = self.en_hilo(lambda: self.s.ejecutar("largo", timeout=30))
        self.esperar_orden("largo")
        rapido, r = self.en_hilo(lambda: self.s.ejecutar("hola"))
        rapido.join(5)
        self.assertEqual(r, [(0, "hola", "")])
        self.assertTrue(h.is_alive())
        self.pc.fin.set()
        h.join(5)
        self.assertEqual(largo, [(0, "", "")])
        self.assertEqual(len(self.pc.conexiones), 1)

    def test_muchos_errores_antes_de_la_respuesta(self):
        """Se leia primero la salida y luego los errores: con mas de 2 MB de errores nadie avanzaba."""
        self.assertEqual(self.s.ejecutar("errores", timeout=10), (3, "listo", "e" * MUCHO))

    def test_el_que_pasa_de_tiempo_no_se_lleva_a_los_demas(self):
        h, largo = self.en_hilo(lambda: self.s.ejecutar("largo", timeout=30))
        self.esperar_orden("largo")
        for orden in ("largo", "mudo"):
            with self.subTest(orden), self.assertRaisesRegex(TimeoutError, "Tardó más de 1 segundos"):
                self.s.ejecutar(orden, timeout=1)
        self.assertEqual(self.s.ejecutar("hola")[1], "hola")          # entra otra vez
        self.assertTrue(h.is_alive())
        self.pc.fin.set()
        h.join(5)
        self.assertEqual(largo, [(0, "", "")])

    def test_si_se_corta_la_conexion_no_se_da_por_terminado(self):
        with self.assertRaises((ConnectionError, EOFError, paramiko.SSHException)):
            self.s.ejecutar("cortar", timeout=10)
        self.assertEqual(self.pc.ordenes.count("cortar"), 1)          # ya habia empezado: repetirlo podria hacerlo dos veces
        self.assertEqual(self.s.ejecutar("hola")[1], "hola")

    def test_avisa_que_sigue_ahi(self):
        self.assertGreater(self.s.cli.get_transport().packetizer._Packetizer__keepalive_interval, 0)

    def poner(self, datos):
        os.makedirs(os.path.join(self.pc.casa, "respaldos"))
        with open(os.path.join(self.pc.casa, "respaldos", "r.tar.gz"), "wb") as f:
            f.write(datos)
        return os.path.join(self.tmp, "r.tar.gz")

    def test_bajar_se_comprueba(self):
        datos = os.urandom(300_000)
        destino = self.poner(datos)
        self.s.bajar("respaldos/r.tar.gz", destino)
        with open(destino, "rb") as f:
            self.assertEqual(f.read(), datos)
        self.pc.estropear = True          # llega del mismo tamano, pero no es igual
        with self.assertRaisesRegex(RuntimeError, "No se pudo copiar el respaldo"):
            self.s.bajar("respaldos/r.tar.gz", destino)

    def test_subir_un_programa_lo_cambia_de_golpe(self):
        """Si se corta a la mitad, en la PC del servidor sigue el de antes."""
        ruta = os.path.join(self.pc.casa, "x.py")
        with open(ruta, "wb") as f:
            f.write(b"antes")
        self.pc.disco_lleno = True
        with self.assertRaises(OSError):
            self.s.escribir_bytes("x.py", b"nuevo", 0o755)
        with open(ruta, "rb") as f:
            self.assertEqual(f.read(), b"antes")
        self.pc.disco_lleno = False
        self.s.escribir_bytes("x.py", b"nuevo", 0o755)
        with open(ruta, "rb") as f:
            self.assertEqual(f.read(), b"nuevo")

    def test_bajar_no_espera_para_siempre(self):
        destino = self.poner(b"x")
        self.pc.sftp_mudo = True
        with mock.patch.object(sesiones, "ESPERA_SFTP_S", 1), self.assertRaises(TimeoutError):
            self.s.bajar("respaldos/r.tar.gz", destino)


if __name__ == "__main__":
    unittest.main()
