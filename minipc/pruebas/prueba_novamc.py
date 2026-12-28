"""novamc.py: a que puerto mira cada servidor, y que la consola (RCON) no deje conexiones abiertas.

    python -B -m unittest minipc/pruebas/prueba_novamc.py
"""
import os
import sys
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import novamc  # noqa: E402


class PruebaPuertos(unittest.TestCase):
    """Un servidor que no usa 25565 (o el segundo de la PC) no puede mirar el puerto de otro."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d, True)
        with open(os.path.join(self.d, "server.properties"), "w", encoding="utf-8") as f:
            f.write("server-port=25570\nrcon.port=25580\n")
        self.config = mock.patch.dict(novamc.CONFIG, {"server_dir": self.d, "puerto_java": None, "puerto_bedrock": None})
        self.config.start()
        self.addCleanup(self.config.stop)

    def test_el_ping_va_al_puerto_de_server_properties(self):
        vistos = []

        def conectar(direccion, timeout=None):
            vistos.append(direccion)
            raise OSError("no")
        with mock.patch.object(novamc.socket, "create_connection", side_effect=conectar):
            novamc.ping_minecraft(intentos=1)
        self.assertEqual(vistos, [("127.0.0.1", 25570)])

    def test_el_puerto_que_puso_la_app_manda(self):
        novamc.CONFIG["puerto_java"] = 25600
        self.assertEqual(novamc.puerto_java(), 25600)

    def test_los_puertos_que_escuchan_son_los_de_este_servidor(self):
        salidas = {"-Htln": "LISTEN 0 50 *:25570 *:*\nLISTEN 0 50 *:22 *:*", "-Huln": "UNCONN 0 0 *:19140 *:*"}
        with mock.patch.object(novamc, "cmd", side_effect=lambda *a, **k: salidas[a[1]]), \
                mock.patch.object(novamc, "puerto_bedrock", return_value=19140):
            p = novamc.puertos()
        self.assertEqual(p, {"25570/tcp (Java)": True, "19140/udp (Bedrock)": True, "22/tcp (SSH)": True})

    def test_sin_geyser_no_se_inventa_el_de_bedrock(self):
        with mock.patch.object(novamc, "cmd", return_value=""):
            self.assertEqual(list(novamc.puertos()), ["25570/tcp (Java)", "22/tcp (SSH)"])


class PruebaNoEsperaDeMas(unittest.TestCase):
    """En Windows un puerto cerrado de esta PC tarda 2 s en decir que no: con el servidor apagado, Inicio tardaba 5."""

    def setUp(self):
        self.s = socket.socket()
        self.addCleanup(self.s.close)
        self.s.bind(("127.0.0.1", 0))          # nadie escucha todavia
        self.puerto = self.s.getsockname()[1]

    def _tarda(self, hacer):
        t = time.monotonic()
        r = hacer()
        return r, time.monotonic() - t

    def test_apagado_contesta_enseguida(self):
        r, s = self._tarda(lambda: novamc.ping_minecraft("127.0.0.1", self.puerto))
        self.assertEqual((r["en_linea"], set(r)), (False, {"en_linea", "error"}))
        self.assertLess(s, 1.5)

    def test_leer_de_la_consola_apagada_tambien(self):
        def entrar():
            with self.assertRaises(OSError):
                novamc.Rcon(self.puerto, "clave", solo_leer=True)
        self.assertLess(self._tarda(entrar)[1], 1.5)

    def test_una_orden_espera_a_que_la_consola_abra(self):
        """Apagar justo mientras arranca: si "stop" no entra, el servidor se acaba cerrando a la fuerza."""
        vistos = []

        def conectar(direccion, timeout=None):
            vistos.append(timeout)
            raise OSError("no")
        with mock.patch.object(novamc.socket, "create_connection", side_effect=conectar), \
                mock.patch.object(novamc, "_props_servidor", return_value={"enable-rcon": "true", "rcon.password": "x"}), self.assertRaises(OSError):
            novamc.ejecutar_rcon("stop")
        self.assertEqual(vistos, [5])

    def test_uno_lento_sigue_en_linea(self):
        """Tarda mas en contestar de lo que se espera para conectar: guardar el mundo no es estar apagado."""
        self.s.listen()
        cuerpo = b'{"players": {"online": 1, "max": 20}, "version": {"name": "1.21"}}'

        def servidor():
            c, _ = self.s.accept()
            with c:
                c.recv(200)
                time.sleep(1.2)
                dentro = b"\x00" + novamc._varint(len(cuerpo)) + cuerpo
                c.sendall(novamc._varint(len(dentro)) + dentro)
                c.sendall(b"\x09\x01" + bytes(8))
                while c.recv(200):          # hasta que cuelgue el otro lado: cerrar antes corta lo que falta
                    pass
        h = threading.Thread(target=servidor, daemon=True)
        h.start()
        self.assertTrue(novamc.ping_minecraft("127.0.0.1", self.puerto, intentos=1)["en_linea"])
        h.join(5)

    def test_si_contesta_mal_se_intenta_otra_vez(self):
        self.s.listen()
        veces = []

        def servidor():
            for _ in range(2):
                self.s.accept()[0].close()
                veces.append(1)
        h = threading.Thread(target=servidor, daemon=True)
        h.start()
        self.assertFalse(novamc.ping_minecraft("127.0.0.1", self.puerto)["en_linea"])
        h.join(5)
        self.assertEqual(len(veces), 2)

    def test_otra_pc_tiene_su_tiempo_entero(self):
        vistos = []

        def conectar(direccion, timeout=None):
            vistos.append(timeout)
            raise OSError("no")
        with mock.patch.object(novamc.socket, "create_connection", side_effect=conectar), mock.patch.object(novamc.time, "sleep"):
            novamc.ping_minecraft("192.168.1.50", 25565, timeout=6)
        self.assertEqual(vistos, [6, 6])


class PruebaRconCierra(unittest.TestCase):
    def test_con_la_clave_mala_cierra_la_conexion(self):
        con = mock.MagicMock()
        con.recv.side_effect = [b"\x0a\x00\x00\x00", b"\xff\xff\xff\xff\x02\x00\x00\x00\x00\x00"]     # id -1: clave mala
        with mock.patch.object(novamc.socket, "create_connection", return_value=con), self.assertRaises(PermissionError):
            novamc.Rcon(25575, "mala")
        con.close.assert_called_once_with()

    def test_si_se_corta_al_entrar_tambien_la_cierra(self):
        con = mock.MagicMock()
        con.recv.return_value = b""
        with mock.patch.object(novamc.socket, "create_connection", return_value=con), self.assertRaises(ConnectionError):
            novamc.Rcon(25575, "clave")
        con.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
