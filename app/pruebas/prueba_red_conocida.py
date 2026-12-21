"""El control desde otras PCs se pausa solo fuera de las redes de la persona."""
import http.client
import json
import os
import shutil
import ssl
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
import agente  # noqa: E402
import descubrir  # noqa: E402
import red_conocida as R  # noqa: E402
from pruebas.programa import S  # noqa: E402

CASA, CAFE = "a4:00:00:00:00:01", "de:ad:be:ef:00:02"


class Base(unittest.TestCase):
    portatil = True

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.red, self.hora, self.log = [CASA], 0, []
        self.casa = self.nueva()

    def nueva(self):
        return R.RedDeCasa(self.tmp, leer=lambda: self.red, portatil=lambda: self.portatil, anotar=self.log.append, ahora=lambda: self.hora)

    def ir_a(self, *macs):
        self.red, self.hora = list(macs), self.hora + R.REVISAR_CADA_S


class PruebaRed(Base):
    def test_la_primera_red_es_la_casa_y_el_cafe_no(self):
        self.assertTrue(self.casa.en_casa())
        self.ir_a(CAFE)
        self.assertFalse(self.casa.en_casa())
        self.ir_a(CASA)
        self.assertTrue(self.casa.en_casa())
        self.ir_a(CAFE)
        self.assertFalse(self.nueva().en_casa())             # tambien despues de reiniciar

    def test_agregar_otra_red(self):
        self.casa.en_casa()
        self.ir_a(CAFE)
        self.assertTrue(self.casa.es_mia())
        self.assertTrue(self.casa.en_casa())
        self.ir_a(CASA)
        self.assertTrue(self.casa.en_casa())

    def test_portatil_sin_router_queda_en_pausa(self):
        self.casa.en_casa()
        self.ir_a()
        self.assertFalse(self.casa.en_casa())
        self.assertFalse(self.casa.es_mia())

    def test_no_se_guarda_la_mac(self):
        self.casa.en_casa()
        with open(os.path.join(self.tmp, R.ARCHIVO), encoding="utf-8") as f:
            self.assertNotIn(CASA, f.read())

    def test_router_en_linux(self):
        rutas, vecinos = os.path.join(self.tmp, "route"), os.path.join(self.tmp, "arp")
        with open(rutas, "w") as f:
            f.write("Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\nwlan0\t00000000\t0101A8C0\t0003\t0\t0\t600\t00000000\t0\n"
                    "wlan0\t0001A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF\t0\n")
        with open(vecinos, "w") as f:
            f.write("IP address       HW type     Flags       HW address            Mask     Device\n192.168.1.1      0x1         0x0         00:00:00:00:00:00     *        wlan0\n")

        def saludar(ip):
            self.assertEqual(ip, "192.168.1.1")
            with open(vecinos, "a") as f:
                f.write(f"192.168.1.1      0x1         0x2         {CASA.upper()}     *        wlan0\n")
        self.assertEqual(R._routers_linux(rutas, vecinos, saludar), [CASA])


class PruebaPcFija(Base):
    portatil = False

    def test_router_nuevo_no_deja_afuera(self):
        self.casa.en_casa()
        self.ir_a(CAFE)
        self.assertTrue(self.casa.en_casa())
        self.assertEqual(len(self.log), 2)                   # y queda anotado


class PruebaAgente(Base):
    """Por la IP de verdad de esta PC (como otra PC) y por 127.0.0.1 (como su propia ventana)."""

    def setUp(self):
        super().setUp()
        app = types.SimpleNamespace(Manejador=S.Manejador, DATOS=self.tmp, VERSION="9", SESION=mock.Mock(), RESPALDO_OK=S.RESPALDO_OK, anotar=self.log.append)
        self.srv, self.estado = agente.crear_servidor(app, self.tmp, puerto=0, casa=self.casa)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.fuera = next(iter(descubrir._ips_propias()), None)
        self.otra = self.estado["pcs"].agregar("f" * 32, "laptop")

    def pedir(self, ip, metodo, ruta, cred, datos=None):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        con = http.client.HTTPSConnection(ip, self.estado["puerto"], context=ctx, timeout=5)
        try:
            con.request(metodo, ruta, body=json.dumps(datos or {}) if metodo == "POST" else None,
                        headers={"X-BlockHost-Credencial": cred, "Content-Type": "application/json"})
            r = con.getresponse()
            return r.status, json.loads(r.read())
        finally:
            con.close()

    def test_en_otra_red_no_se_conecta_ni_se_usan_codigos(self):
        if not self.fuera:
            self.skipTest("esta PC no tiene red")
        local = self.estado["credencial_local"]
        self.assertEqual(self.pedir(self.fuera, "GET", "/api/agente/pcs", self.otra)[0], 200)
        codigo = self.pedir("127.0.0.1", "POST", "/api/agente/codigo", local, {"permiso": "dueno"})[1]["codigo"]
        self.ir_a(CAFE)
        for metodo, ruta in (("GET", "/api/agente/pcs"), ("POST", "/pareo/inicio"), ("POST", "/api/agente/red")):
            with self.subTest(ruta), self.assertRaises((OSError, http.client.HTTPException)):
                self.pedir(self.fuera, metodo, ruta, self.otra, {"codigo": codigo})
        st, r = self.pedir("127.0.0.1", "POST", "/api/agente/codigo", local)
        self.assertEqual((st, r["otra_red"]), (409, True))
        self.assertEqual(self.pedir("127.0.0.1", "GET", "/api/agente/red", local)[1], {"casa": False})
        self.assertTrue(self.pedir("127.0.0.1", "POST", "/api/agente/red", local)[1]["ok"])       # "Esta tambien es mi red"
        self.assertEqual(self.pedir(self.fuera, "GET", "/api/agente/pcs", self.otra)[0], 200)

    def test_otra_pc_no_puede_agregar_redes(self):
        self.assertEqual(self.pedir("127.0.0.1", "POST", "/api/agente/red", self.otra)[0], 400)

    def test_no_contesta_busquedas_fuera_de_casa(self):
        s = mock.Mock()
        a = descubrir.Anunciador(lambda ip: {"id": "x"} if self.casa.en_casa() else None)
        a._sock = s
        a._responder(b'{"blockhost": "buscar", "v": 1}', ("10.0.0.2", 5))
        self.assertEqual(s.sendto.call_count, 1)
        self.ir_a(CAFE)
        a._responder(b'{"blockhost": "buscar", "v": 1}', ("10.0.0.2", 5))
        self.assertEqual(s.sendto.call_count, 1)


if __name__ == "__main__":
    unittest.main()
