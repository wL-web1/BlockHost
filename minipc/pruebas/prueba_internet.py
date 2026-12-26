"""Con la red cortada o una pagina caida: se reintenta lo que tiene sentido y el mensaje es para personas."""
import http.server
import os
import ssl
import sys
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import internet  # noqa: E402


class _Pagina(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.pedidos += 1
        codigo = self.server.codigos.pop(0) if self.server.codigos else 200
        self.send_response(codigo)
        self.send_header("Content-Length", "50" if codigo == 206 else "2")       # 206: promete mas de lo que manda
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


class PruebaInternet(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Pagina)
        self.srv.pedidos, self.srv.codigos = 0, []
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/"
        p = mock.patch.object(internet.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def pedir(self, *codigos):
        self.srv.codigos, self.srv.pedidos = list(codigos), 0
        return internet.leer_json(self.url)

    def test_reintenta_si_la_pagina_esta_ocupada_o_se_corta(self):
        for codigos in ((503, 429), (206,)):
            self.assertEqual(self.pedir(*codigos), {})
            self.assertEqual(self.srv.pedidos, len(codigos) + 1)

    def test_lo_que_no_existe_no_se_reintenta(self):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.pedir(404)
        self.assertEqual((c.exception.code, self.srv.pedidos), (404, 1))

    def test_si_sigue_caida_dice_quien(self):
        with self.assertRaises(internet.SinInternet) as c:
            self.pedir(500, 500, 500)
        self.assertEqual(str(c.exception), "Esa página no contesta. Prueba otra vez en unos minutos.")
        self.assertIn("Modrinth", str(internet._explicar("https://api.modrinth.com/v2/x", OSError("timed out"))))

    def test_sin_red_no_se_queda_esperando(self):
        fallo = urllib.error.URLError(OSError(11001, "getaddrinfo failed"))
        with mock.patch.object(internet.urllib.request, "urlopen", side_effect=fallo) as abrir, self.assertRaises(internet.SinInternet) as c:
            internet.leer("https://api.modrinth.com/")
        self.assertEqual((abrir.call_count, str(c.exception)), (1, "No hay internet. Revísalo y prueba otra vez."))


class PruebaCertificados(unittest.TestCase):
    """Windows guarda certificados intermedios vencidos (ISRG Root X2, 2025) y Python los prefiere al vigente que manda la pagina."""
    VENCIDO = urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1032)"))

    def test_con_uno_vencido_en_windows_se_prueba_con_la_otra_lista(self):
        with mock.patch.object(internet.urllib.request, "urlopen", side_effect=[self.VENCIDO, "bien"]) as abrir:
            self.assertEqual(internet.abrir("https://x", 5), "bien")
        ctx = abrir.call_args[1]["context"]
        self.assertEqual((ctx.verify_mode, ctx.check_hostname), (ssl.CERT_REQUIRED, True))          # nunca se apaga la verificacion

    def test_tambien_sin_seguir_desvios_y_sin_perder_ese_cuidado(self):
        cuidado = urllib.request.HTTPRedirectHandler()
        with mock.patch.object(internet.urllib.request, "build_opener") as hacer:
            hacer.return_value.open.side_effect = [self.VENCIDO, "bien"]
            self.assertEqual(internet.abrir("https://x", 5, cuidado), "bien")
        self.assertEqual([c[0][0] for c in hacer.call_args_list], [cuidado, cuidado])

    def test_si_tampoco_vale_en_la_otra_lista_no_se_abre(self):
        with mock.patch.object(internet.urllib.request, "urlopen", side_effect=self.VENCIDO) as abrir, self.assertRaises(urllib.error.URLError):
            internet.abrir("https://x", 5)
        self.assertEqual(abrir.call_count, 2)


ARCHIVO = bytes(range(256)) * 2000          # 512 KB: mas que MINIMO


class _Almacen(http.server.BaseHTTPRequestHandler):
    """Un archivo grande que se corta en los bytes que diga `cortes`. Con `pedazos`, sabe seguir desde la mitad."""
    def do_GET(self):
        s, desde = self.server, 0
        s.rangos.append(self.headers.get("Range"))
        if s.pedazos and self.headers.get("Range") and self.headers.get("If-Range") == '"v1"':
            desde = int(self.headers["Range"][6:-1])
        self.send_response(206 if desde else 200)
        if desde:
            self.send_header("Content-Range", f"bytes {desde}-{len(ARCHIVO) - 1}/{len(ARCHIVO)}")
        if s.pedazos:
            self.send_header("ETag", '"v1"')
        self.send_header("Content-Length", str(len(ARCHIVO) - desde))
        self.end_headers()
        self.wfile.write(ARCHIVO[desde:s.cortes.pop(0) if s.cortes else None])
        if s.trabar:
            s.trabar -= 1
            self.wfile.flush()
            s.suelta.wait(5)

    def log_message(self, *a):
        pass


class PruebaArchivosGrandes(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Almacen)
        self.srv.rangos, self.srv.cortes, self.srv.pedazos, self.srv.trabar, self.srv.suelta = [], [], True, 0, threading.Event()
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.srv.suelta.set)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/a.jar"
        p = mock.patch.object(internet.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def test_si_se_corta_sigue_desde_donde_iba(self):
        self.srv.cortes, visto = [100000, 300000], []
        self.assertEqual(internet.bajar(self.url, al_avanzar=lambda lleva, total: visto.append((lleva, total))), ARCHIVO)
        self.assertEqual(self.srv.rangos, [None, "bytes=100000-", "bytes=300000-"])
        self.assertEqual(visto[-1], (len(ARCHIVO), len(ARCHIVO)))
        self.assertEqual(visto, sorted(visto))

    def test_si_la_pagina_no_da_pedazos_no_se_repite_nada(self):
        self.srv.cortes, self.srv.pedazos = [100000], False
        self.assertEqual(internet.bajar(self.url), ARCHIVO)
        self.assertEqual(self.srv.rangos, [None, None])

    def test_si_se_traba_no_se_queda_esperando(self):
        self.srv.cortes, self.srv.trabar = [100000], 1
        self.assertEqual(internet.bajar(self.url, timeout=0.5), ARCHIVO)
        self.assertEqual(self.srv.rangos, [None, "bytes=100000-"])

    def test_cortarse_muchas_veces_no_importa_si_avanza(self):
        self.srv.cortes = list(range(50000, 500000, 50000))
        self.assertEqual(internet.bajar(self.url), ARCHIVO)

    def test_si_nunca_avanza_se_rinde_y_lo_dice(self):
        self.srv.cortes = [10] * 9
        with self.assertRaises(internet.SinInternet):
            internet.bajar(self.url)
        self.assertEqual(len(self.srv.rangos), 3)

    def test_una_conexion_que_gotea_cuenta_como_cortada(self):
        gotas = mock.Mock(read1=mock.Mock(return_value=b"x"))
        with mock.patch.object(internet.time, "monotonic", side_effect=range(0, 1000, 10)), self.assertRaises(TimeoutError):
            list(internet._trozos(gotas))

    def test_respeta_el_tope(self):
        self.assertEqual(internet.bajar(self.url, maximo=70000), ARCHIVO[:70000])


if __name__ == "__main__":
    unittest.main()
