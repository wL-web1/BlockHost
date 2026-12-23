"""Un nombre fijo gratis (DuckDNS o Dynu) que sigue a la direccion de la casa. Aqui los servicios son de mentira."""
import hashlib
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nombre_fijo as N  # noqa: E402
import paso  # noqa: E402
import permisos  # noqa: E402

CODIGO = "a7c4d0ad-114e-40ef-ba1d-d217904a50f2"
CLAVE = "Clave&Rara=1"
IP, OTRA = "93.184.216.34", "93.184.216.99"
DUCK = {"servicio": "duckdns", "nombre": "primos", "codigo": CODIGO}
DYNU = {"servicio": "dynu", "nombre": "primos.mywire.org", "codigo": CLAVE}


class ConServicio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pedidos, self.contesta, self.dicho, self.ahora, prueba = [], (200, "OK"), [], 1_000_000.0, self

        class Falso(BaseHTTPRequestHandler):
            def do_GET(self):
                prueba.pedidos.append(self.path)
                codigo, texto = prueba.contesta
                self.send_response(codigo)
                if codigo == 302:
                    self.send_header("Location", "/robado")
                self.end_headers()
                self.wfile.write(texto.encode())

            def log_message(self, *a):
                pass
        self.srv = HTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        aqui = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.archivo = os.path.join(self.tmp, "nombre-fijo.json")
        self.sesion = mock.Mock(modo="windows")
        for nombre, valor in (("ARCHIVO", self.archivo), ("SESION", self.sesion), ("SITIOS", {k: aqui + v[v.index("/", 8):] for k, v in N.SITIOS.items()}),
                              ("anotar", self.dicho.append), ("_ahora", lambda: self.ahora), ("clave_servidor", lambda: "windows/creativo")):
            p = mock.patch.object(N, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def parametros(self, i=-1):
        return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.pedidos[i]).query, keep_blank_values=True))


class PruebaGuardar(ConServicio):
    def test_duckdns(self):
        self.assertEqual(N.guardar(DUCK, IP)[0], 0)
        self.assertEqual(self.parametros(), {"domains": "primos", "token": CODIGO, "ip": IP})
        self.assertEqual(N.ver(), {"servicio": "duckdns", "nombre": "primos.duckdns.org", "problema": ""})
        self.assertEqual(N.guardar({**DUCK, "nombre": " Primos.duckdns.org "}, IP)[0], 0)
        self.assertEqual(self.parametros()["domains"], "primos")

    def test_dynu_y_su_contrasena_no_viaja_ni_se_guarda_tal_cual(self):
        for texto in ("good 93.184.216.34", "nochg"):
            self.contesta = (200, texto)
            self.assertEqual(N.guardar(DYNU, IP)[0], 0)
        huella = hashlib.sha256(CLAVE.encode()).hexdigest()
        self.assertEqual(self.parametros(), {"hostname": "primos.mywire.org", "myip": IP, "myipv6": "no", "password": huella})
        with open(self.archivo, encoding="utf-8") as f:
            self.assertNotIn(CLAVE, f.read())

    def test_si_no_lo_acepta_no_se_guarda(self):
        for d, texto in ((DUCK, "KO"), (DYNU, "badauth"), (DYNU, "nohost"), (DYNU, "abuse"), (DYNU, "911"), (DUCK, "<html>")):
            self.contesta = (200, texto)
            with self.subTest(texto), self.assertRaises((ValueError, RuntimeError)):
                N.guardar(d, IP)
        self.contesta = (302, "")          # el codigo no se le repite a otra direccion
        with self.assertRaises(RuntimeError):
            N.guardar(DUCK, IP)
        self.assertFalse(os.path.exists(self.archivo))
        self.assertNotIn("/robado", self.pedidos)
        self.assertIsNone(N.ver())

    def test_una_respuesta_cortada_no_rompe_nada(self):
        for error in (http.client.BadStatusLine(""), http.client.IncompleteRead(b"")):
            with self.subTest(error), mock.patch.object(N.urllib.request, "build_opener") as abre, self.assertRaises(RuntimeError):
                abre.return_value.open.side_effect = error
                N.guardar(DUCK, IP)

    def test_lo_mal_escrito_no_sale_de_aqui(self):
        for d in ({}, {**DUCK, "servicio": "otro"}, {**DUCK, "nombre": "a b"}, {**DUCK, "nombre": "a.b.duckdns.org"}, {**DUCK, "nombre": ""}, {**DUCK, "nombre": 5}, {**DUCK, "codigo": "corto"},
                  {**DUCK, "codigo": None}, {**DYNU, "nombre": "primos"}, {**DYNU, "nombre": "a.com/x"}, {**DYNU, "codigo": ""}, {**DYNU, "codigo": "a\nb"}, {**DYNU, "codigo": "x" * 101}):
            with self.subTest(d), self.assertRaises(ValueError):
                N.guardar(d, IP)
        self.assertEqual(self.pedidos, [])

    def test_solo_por_https(self):
        with open(N.__file__, encoding="utf-8") as f:
            texto = f.read()
        self.assertNotIn("http://", texto)
        for url in N.PAGINAS.values():
            self.assertTrue(url.startswith(("https://www.duckdns.org/", "https://www.dynu.com/")))
        for raro in (None, "", "https://otra.com"):
            with self.assertRaises(ValueError):
                N.pagina(raro)

    def test_el_codigo_solo_esta_en_su_archivo(self):
        N.guardar(DUCK, IP)
        self.contesta = (500, "x")
        N.al_dia(OTRA)
        self.srv.shutdown()
        self.srv.server_close()
        self.ahora += N.OTRA_VEZ_S
        N.al_dia(OTRA)
        self.assertNotIn(CODIGO, json.dumps([self.dicho, N.ver()]))
        self.assertNotIn("primos", json.dumps(self.dicho))
        with self.assertRaises(RuntimeError) as e:
            N.guardar(DUCK, IP)
        self.assertNotIn(CODIGO, str(e.exception))

    def test_si_no_se_puede_guardar_solo_para_este_usuario_no_se_guarda(self):
        with mock.patch.object(N.pareo, "_solo_usuario", return_value=False), self.assertRaises(RuntimeError):
            N.guardar(DUCK, IP)
        self.assertFalse(os.path.exists(self.archivo))

    def test_si_no_se_puede_guardar_no_se_borra_lo_de_otras_pcs(self):
        with open(self.archivo, "w", encoding="utf-8") as f:
            json.dump({"remoto:otra": {"servicio": "duckdns", "nombre": "vecinos"}}, f)
        with mock.patch.object(N.pareo, "_solo_usuario", return_value=False), self.assertRaises(RuntimeError):
            N.guardar(DUCK, IP)
        with open(self.archivo, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"remoto:otra": {"servicio": "duckdns", "nombre": "vecinos"}})


class PruebaAlDia(ConServicio):
    def setUp(self):
        super().setUp()
        N.guardar(DUCK, IP)
        self.pedidos.clear()

    def test_solo_se_avisa_cuando_cambia(self):
        for _ in range(3):
            self.assertEqual(N.al_dia(IP), {"servicio": "duckdns", "nombre": "primos.duckdns.org", "problema": "", "listo": True})
        self.assertEqual(self.pedidos, [])
        self.assertTrue(N.al_dia(OTRA)["listo"])
        self.assertEqual([self.parametros(i)["ip"] for i in range(len(self.pedidos))], [OTRA])
        self.ahora += N.REPASO_S + 1          # de vez en cuando, aunque no cambie: que el servicio no lo de por abandonado
        N.al_dia(OTRA)
        self.assertEqual(len(self.pedidos), 2)

    def test_un_fallo_se_reintenta_mas_tarde_y_sin_insistir(self):
        self.contesta = (503, "")
        self.assertFalse(N.al_dia(OTRA)["listo"])
        N.al_dia(OTRA)
        self.assertEqual(len(self.pedidos), 1)
        self.contesta, self.ahora = (200, "OK"), self.ahora + N.OTRA_VEZ_S
        self.assertEqual((N.al_dia(OTRA)["listo"], N.ver()["problema"]), (True, ""))

    def test_un_codigo_que_ya_no_sirve_se_dice_y_no_se_repite(self):
        self.contesta = (200, "KO")
        r = N.al_dia(OTRA)
        self.assertFalse(r["listo"])
        self.assertIn("código", r["problema"])
        self.ahora += N.REPASO_S * 2
        N.al_dia(OTRA)
        self.assertEqual(len(self.pedidos), 1)
        self.contesta = (200, "OK")
        N.guardar(DUCK, OTRA)
        self.assertTrue(N.al_dia(OTRA)["listo"])

    def test_sin_saber_la_direccion_la_ve_el_servicio_si_blockhost_corre_en_esa_pc(self):
        self.ahora += N.A_CIEGAS_S
        self.assertTrue(N.al_dia("")["listo"])
        self.assertEqual(self.parametros(), {"domains": "primos", "token": CODIGO, "ip": ""})
        N.al_dia("")
        self.assertEqual(len(self.pedidos), 1)
        self.ahora += N.A_CIEGAS_S
        N.al_dia("")
        self.assertEqual(len(self.pedidos), 2)
        self.sesion.modo = "remoto"          # aqui se veria la direccion de esta PC, que puede ser otra casa
        self.ahora += N.A_CIEGAS_S
        N.al_dia("")
        self.assertEqual(len(self.pedidos), 2)
        with self.assertRaises(ValueError):
            N.guardar(DUCK, "")

    def test_cada_pc_tiene_el_suyo(self):
        with mock.patch.object(N, "clave_servidor", return_value="ip:192.168.1.60"):
            self.assertIsNone(N.al_dia(OTRA))
        self.assertEqual(self.pedidos, [])

    def test_quitar(self):
        self.assertEqual(N.quitar()[0], 0)
        self.assertIsNone(N.al_dia(OTRA))
        with open(self.archivo, encoding="utf-8") as f:
            self.assertNotIn(CODIGO, f.read())


class PruebaPaso(unittest.TestCase):
    def ver(self, r, fijo=None):
        with mock.patch.object(paso, "_router", return_value=r), mock.patch.object(paso.nombre_fijo, "al_dia", return_value=fijo) as al_dia:
            return paso.ver_paso(), al_dia

    def test_dice_la_direccion_de_la_casa_y_el_nombre(self):
        fijo = {"servicio": "duckdns", "nombre": "primos.duckdns.org", "problema": "", "listo": True}
        r, al_dia = self.ver({"estado": "abierto", "ip": IP, "puerto": 25565}, fijo)
        self.assertEqual((r["ip"], r["casa"], r["fijo"]), (IP, IP, fijo))
        al_dia.assert_called_once_with(IP)
        r, _ = self.ver({"estado": "cerrado", "ip": IP, "puerto": 25565})
        self.assertEqual((r["ip"], r["casa"], r["fijo"]), ("", IP, None))
        r, al_dia = self.ver({"estado": "sin_router"})
        self.assertEqual(r["casa"], "")
        al_dia.assert_called_once_with("")

    def test_si_la_compania_no_da_direccion_propia_el_nombre_no_sirve(self):
        _, al_dia = self.ver({"estado": "proveedor"})
        al_dia.assert_not_called()
        for estado in ("proveedor", "dos_routers"):
            with mock.patch.object(paso, "_router", return_value={"estado": estado}), self.assertRaisesRegex(ValueError, "túnel"):
                paso.cambiar_nombre(DUCK)

    def test_lo_mal_escrito_no_llega_al_router(self):
        with mock.patch.object(paso, "_router") as router, self.assertRaises(ValueError):
            paso.cambiar_nombre({})
        router.assert_not_called()

    def test_solo_el_dueno(self):
        for permiso in ("ayudante", "mirar"):
            self.assertFalse(permisos.puede(permiso, "/api/accion", "nombre_fijo"))
        self.assertEqual(permisos.FRASES["nombre_fijo"][1], None)          # en "Quien hizo que" no queda nada de lo escrito


if __name__ == "__main__":
    unittest.main()
