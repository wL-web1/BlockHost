"""playit.gg: se marcan solos los pasos que ya estan en la PC, y "Probar" distingue una direccion que contesta de una que no."""
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import novamc  # noqa: E402
import tunel as T  # noqa: E402


def respuesta_srv(nombre, host, puerto):
    """Lo que contesta un DNS de verdad: la pregunta repetida y una respuesta que apunta a ella."""
    corto = b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0"
    datos = struct.pack(">3H", 0, 5, puerto) + corto
    pregunta = T._pregunta_srv(nombre)
    return pregunta[:4] + struct.pack(">4H", 1, 1, 0, 0) + pregunta[12:] + b"\xc0\x0c" + struct.pack(">2HIH", 33, 1, 60, len(datos)) + datos


class PruebaPasos(unittest.TestCase):
    tienda = None
    def ver(self, corriendo=False, toml=None, programa=False):
        with tempfile.TemporaryDirectory() as tmp:
            exe, clave = os.path.join(tmp, "playit"), os.path.join(tmp, "playit.toml")
            if programa:
                open(exe, "w").close()
            if toml is not None:
                with open(clave, "w", encoding="utf-8") as f:
                    f.write(toml)
            with mock.patch.object(T, "_carpetas", lambda: ([exe], [clave])), mock.patch.object(T, "_corriendo", lambda: corriendo), \
                    mock.patch.object(T.shutil, "which", lambda n: None), mock.patch.object(T, "_tienda", lambda: self.tienda):
                return T.ver()

    def test_cada_paso_segun_lo_que_hay(self):
        clave = 'secret_key = "abcdef0123456789"'
        self.assertEqual(self.ver(), {"puesto": False, "prendido": False, "unido": False, "instalable": False})
        self.assertEqual(self.ver(programa=True), {"puesto": True, "prendido": False, "unido": False, "instalable": False})
        self.assertEqual(self.ver(corriendo=True), {"puesto": True, "prendido": True, "unido": False, "instalable": False})
        self.assertEqual(self.ver(corriendo=True, toml=clave), {"puesto": True, "prendido": True, "unido": True, "instalable": False})
        self.assertEqual(self.ver(corriendo=True, toml="secret_key = ''")["unido"], False)

    def test_la_clave_nunca_sale(self):
        self.assertNotIn("abcdef", json.dumps(self.ver(toml='secret_key = "abcdef0123456789"')))

    def test_una_clave_que_no_se_puede_leer_no_se_inventa(self):
        with mock.patch("builtins.open", side_effect=PermissionError):
            self.assertIsNone(T._con_clave(["/etc/playit/playit.toml"]))


class PruebaInstalar(unittest.TestCase):
    """El boton usa el instalador de programas de Windows (winget): BlockDeck no baja ni trae playit."""

    def instalar(self, puesto=(False, True), tienda="C:/w/winget.exe", falla=None, codigo=0):
        estados = [{"puesto": p} for p in puesto]
        with mock.patch.object(T, "_tienda", lambda: tienda), mock.patch.object(T, "ver", lambda: estados.pop(0) if len(estados) > 1 else estados[0]), \
                mock.patch.object(T.subprocess, "run", return_value=mock.Mock(returncode=codigo, stdout=b"detalle"), side_effect=falla) as correr:
            return T.instalar(), correr

    def test_pide_ese_programa_y_ninguno_mas(self):
        r, correr = self.instalar()
        self.assertEqual(r, {"ok": True, "motivo": ""})
        orden = correr.call_args.args[0]
        self.assertEqual(orden[:6], ["C:/w/winget.exe", "install", "--id", "DevelopedMethods.playit", "--exact", "--source"])
        self.assertEqual(orden[6], "winget")
        self.assertNotIn("shell", correr.call_args.kwargs)

    def test_si_ya_esta_no_hace_nada(self):
        r, correr = self.instalar(puesto=(True,))
        self.assertEqual(r, {"ok": True, "motivo": ""})
        correr.assert_not_called()

    def test_cuenta_lo_que_quedo_y_no_lo_que_dijo(self):
        self.assertEqual(self.instalar(puesto=(False,))[0], {"ok": False, "motivo": "no_quedo"})          # dijo que si, pero no esta
        self.assertTrue(self.instalar(codigo=5)[0]["ok"])                                                  # dijo que no, pero ya estaba puesto

    def test_sin_tienda_o_si_falla(self):
        self.assertEqual(self.instalar(tienda=None)[0], {"ok": False, "motivo": "sin_tienda"})
        for falla in (OSError("x"), T.subprocess.TimeoutExpired("x", 1)):
            with self.subTest(falla):
                self.assertEqual(self.instalar(puesto=(False,), falla=falla)[0], {"ok": False, "motivo": "no_quedo"})

    def test_ver_dice_si_se_puede(self):
        with mock.patch.object(T, "_corriendo", lambda: False), mock.patch.object(T, "_con_clave", lambda r: False), mock.patch.object(T, "_carpetas", lambda: ([], [])), \
                mock.patch.object(T.shutil, "which", lambda n: None):
            for tienda, puede in (("C:/w/winget.exe", True), (None, False)):
                with mock.patch.object(T, "_tienda", lambda t=tienda: t):
                    self.assertEqual(T.ver()["instalable"], puede)

    def test_en_linux_no_hay_tienda(self):
        with mock.patch.object(T.os, "name", "posix"):
            self.assertIsNone(T._tienda())


class PruebaProbar(unittest.TestCase):
    def test_lee_a_que_puerto_manda_la_direccion(self):
        nombre = "_minecraft._tcp.primos.joinmc.link"
        self.assertEqual(T.leer_srv(respuesta_srv(nombre, "tun7.ply.gg", 40213)), ("tun7.ply.gg", 40213))
        self.assertIsNone(T.leer_srv(respuesta_srv(nombre, "tun7.ply.gg", 40213).replace(b"\x2b\x1c", b"\0\0", 1)))      # es de otra pregunta

    def test_una_respuesta_rara_no_rompe(self):
        for m in (b"", b"\x2b\x1c", respuesta_srv("a.b", "c.d", 1)[:-3], T._pregunta_srv("a.b")[:12] + b"\xc0\x0c" * 9):
            with mock.patch.object(T, "_servidores_dns", lambda: ["1.1.1.1"]), mock.patch.object(T.socket, "socket") as s:
                s.return_value.__enter__.return_value.recv.return_value = m
                self.assertIsNone(T.buscar_srv("a.b"))

    def probar(self, *a, ips=("203.0.113.9",), en_linea=True, srv=None):
        with mock.patch.object(T, "_de_internet", lambda h: list(ips)), mock.patch.object(T, "buscar_srv", lambda d: srv), \
                mock.patch.object(novamc, "ping_minecraft", return_value={"en_linea": en_linea}) as ping:
            return T.probar(*a), ping.call_args and ping.call_args[0]

    def test_java(self):
        self.assertEqual(self.probar("java", "a.joinmc.link", srv=("t.ply.gg", 4021)), ({"contesta": True, "motivo": ""}, ("203.0.113.9", 4021)))
        self.assertEqual(self.probar("java", "a.joinmc.link")[1][1], 25565)
        self.assertEqual(self.probar("java", "a.joinmc.link", 777)[1][1], 777)
        self.assertEqual(self.probar("java", "a.joinmc.link", en_linea=False)[0], {"contesta": False, "motivo": "callada"})

    def test_no_se_toca_nada_de_la_casa(self):
        for ip in ("192.168.1.1", "127.0.0.1", "10.0.0.2", "169.254.1.1", "::1"):
            with mock.patch.object(T.socket, "getaddrinfo", return_value=[(0, 0, 0, "", (ip, 0))]), mock.patch.object(novamc, "ping_minecraft") as ping:
                self.assertEqual(T.probar("java", "router.ejemplo.com", 80), {"contesta": False, "motivo": "de_casa"})
                ping.assert_not_called()

    def test_una_direccion_que_no_existe(self):
        with mock.patch.object(T.socket, "getaddrinfo", side_effect=socket.gaierror):
            self.assertEqual(T.probar("bedrock", "nada.ply.gg")["motivo"], "no_existe")

    def test_bedrock_contesta_o_no(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            s.settimeout(5)

            def contestar():
                datos, quien = s.recvfrom(100)
                s.sendto(b"\x1c" + datos[1:9], quien)
            hilo = threading.Thread(target=contestar)
            hilo.start()
            self.assertTrue(T.ping_bedrock("127.0.0.1", s.getsockname()[1]))
            hilo.join()
            with self.assertRaises(OSError):
                T.ping_bedrock("127.0.0.1", s.getsockname()[1], espera=.1)

    def test_ordenes_raras_no_pasan(self):
        for a in ([], ["probar"], ["probar", "java", "-x.com"], ["probar", "java", "a.com;ls"], ["probar", "ssh", "a.com"], ["probar", "java", "a.com", "0"], ["probar", "java", "a.com", "x"]):
            with mock.patch("sys.stderr"):
                self.assertIsNone(T.main(a), a)


if __name__ == "__main__":
    unittest.main()
