"""Con la red cortada o una pagina caida: se reintenta lo que tiene sentido y el mensaje es para personas."""
import http.server
import os
import sys
import threading
import unittest
import urllib.error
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


if __name__ == "__main__":
    unittest.main()
