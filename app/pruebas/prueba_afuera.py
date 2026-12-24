"""¿Se puede entrar desde afuera?: un servicio de internet lo prueba, solo con permiso y nunca con una direccion de casa. Aqui el servicio es de mentira."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import afuera  # noqa: E402
import permisos  # noqa: E402

PRENDIDO, APAGADO = {"minecraft": {"estado": {"en_linea": True}}}, {"minecraft": {"estado": {"en_linea": False}}}
DORMIDO = {"minecraft": {"estado": {"en_linea": False, "dormido": True}}}
JUEGO = {"direccion": "primos.joinmc.link", "puerto": "", "bedrock": False}


class ConServicio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pedidos, self.contesta, self.estado, prueba = [], (200, {}), PRENDIDO, self

        class Falso(BaseHTTPRequestHandler):
            def do_GET(self):
                prueba.pedidos.append((self.path, dict(self.headers)))
                codigo, cabeceras = prueba.contesta
                self.send_response(codigo)
                for k, v in cabeceras.items():
                    self.send_header(k, v)
                self.end_headers()

            def log_message(self, *a):
                pass
        self.srv = HTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        sesion = mock.Mock()
        sesion.json_remoto = lambda _: self.estado
        for objeto, nombre, valor in ((afuera, "SERVICIO", f"http://127.0.0.1:{self.srv.server_address[1]}"), (afuera, "AFUERA_F", os.path.join(self.tmp, "afuera.json")),
                                      (afuera, "SESION", sesion), (afuera, "anotar", mock.Mock()), (afuera, "_resolver", lambda h: ["93.184.216.34"])):
            p = mock.patch.object(objeto, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def con_permiso(self):
        self.assertEqual(afuera.poner_permiso({"si": True})[0], 0)


class PruebaPermiso(ConServicio):
    def test_sin_permiso_no_se_llama(self):
        self.assertEqual(afuera.ver_afuera(), {"permiso": False})
        with self.assertRaises(ValueError):
            afuera.comprobar(JUEGO)
        self.assertEqual(self.pedidos, [])

    def test_el_si_se_guarda_y_se_puede_quitar(self):
        self.con_permiso()
        self.assertEqual(afuera.ver_afuera(), {"permiso": True})
        afuera.poner_permiso({"si": False})
        self.assertEqual(afuera.ver_afuera(), {"permiso": False})
        with self.assertRaises(ValueError):
            afuera.comprobar(JUEGO)
        for raro in ({}, {"si": "true"}, {"si": 1}):
            with self.assertRaises(ValueError):
                afuera.poner_permiso(raro)
        self.assertEqual(self.pedidos, [])

    def test_solo_el_dueno(self):
        for permiso in ("ayudante", "mirar"):
            self.assertFalse(permisos.puede(permiso, "/api/afuera"))
            self.assertFalse(permisos.puede(permiso, "/api/accion", "afuera_permiso"))
        self.assertIn("afuera_permiso", permisos.FRASES)


class PruebaComprobar(ConServicio):
    def setUp(self):
        super().setUp()
        self.con_permiso()

    def test_si_entra_no_entra_y_no_se_pudo_comprobar(self):
        for codigo, dice in ((200, "si"), (404, "no"), (403, "duda"), (429, "duda"), (500, "duda"), (503, "duda"), (204, "duda")):
            self.contesta = (codigo, {})
            with self.subTest(codigo):
                self.assertEqual(afuera.comprobar(JUEGO)["estado"], dice)

    def test_si_manda_a_otro_sitio_no_se_sigue(self):
        self.contesta = (302, {"Location": "/simple/otra"})
        self.assertEqual(afuera.comprobar(JUEGO)["estado"], "duda")
        self.assertEqual(len(self.pedidos), 1)

    def test_sin_internet_no_dice_que_no_entra(self):
        self.srv.shutdown()
        self.srv.server_close()
        r = afuera.comprobar(JUEGO)
        self.assertEqual(r["estado"], "duda")

    def test_que_se_le_manda(self):
        for d, ruta in ((JUEGO, "/simple/primos.joinmc.link"), ({**JUEGO, "direccion": "93.184.216.34", "puerto": "25565"}, "/simple/93.184.216.34"),
                        ({**JUEGO, "puerto": "25570"}, "/simple/primos.joinmc.link:25570"), ({**JUEGO, "bedrock": True}, "/bedrock/simple/primos.joinmc.link:19132")):
            with self.subTest(ruta):
                afuera.comprobar(d)
                self.assertEqual(self.pedidos[-1][0], ruta)
        cabeceras = self.pedidos[0][1]
        self.assertEqual(cabeceras["User-Agent"], "BlockDeck")
        self.assertLessEqual({k.lower() for k in cabeceras}, {"user-agent", "host", "connection", "accept-encoding"})          # nada mas de esta PC

    def test_una_direccion_de_casa_nunca_sale(self):
        for casa in ("192.168.1.50", "10.0.0.4", "127.0.0.1", "169.254.1.1", "100.64.3.2", "172.16.0.9", "localhost", "mini-pc", "pc.local", "pc.lan", "servidor.home.arpa"):
            with self.subTest(casa), self.assertRaises(ValueError):
                afuera.comprobar({**JUEGO, "direccion": casa})
        with mock.patch.object(afuera, "_resolver", lambda h: ["192.168.1.50"]), self.assertRaises(ValueError):
            afuera.comprobar({**JUEGO, "direccion": "casa.ejemplo.com"})
        self.assertEqual(self.pedidos, [])

    def test_nada_raro_llega_al_servicio(self):
        for d in ({}, {"direccion": 5}, {"direccion": "a.com/../x"}, {"direccion": "a.com?x=1"}, {"direccion": "a.com:80"}, {"direccion": "a.com\n"}, {"direccion": "a..com"},
                  {"direccion": "a.com", "puerto": "0"}, {"direccion": "a.com", "puerto": "99999"}, {"direccion": "a.com", "puerto": "1 2"}, {"direccion": "999.1.1.1"}):
            with self.subTest(d), self.assertRaises(ValueError):
                afuera.comprobar(d)
        self.assertEqual(self.pedidos, [])

    def test_con_el_servidor_apagado_no_hace_falta_preguntar(self):
        self.estado = APAGADO
        self.assertEqual(afuera.comprobar(JUEGO)["estado"], "apagado")
        self.assertEqual(self.pedidos, [])
        self.estado = DORMIDO          # dormido tambien contesta
        self.assertEqual(afuera.comprobar(JUEGO)["estado"], "si")

    def test_un_tunel_de_consola_que_no_contesta_queda_en_duda(self):
        self.contesta = (404, {})
        self.assertEqual(afuera.comprobar({"direccion": "a.tun.ply.gg", "puerto": "19132", "bedrock": True})["estado"], "duda")
        self.assertEqual(afuera.comprobar({"direccion": "93.184.216.34", "puerto": "19132", "bedrock": True})["estado"], "no")

    def test_de_verdad_es_por_https(self):
        with open(afuera.__file__, encoding="utf-8") as f:
            self.assertIn('SERVICIO = "https://api.mcsrvstat.us"', f.read())


if __name__ == "__main__":
    unittest.main()
