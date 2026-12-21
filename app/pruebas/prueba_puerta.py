"""La puerta del agente: extranos lentos, gigantes o por cientos no dejan afuera a nadie mas.

    cd app && python -m unittest pruebas.prueba_puerta -v
"""
import json
import os
import socket
import ssl
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import agente
import puerta
from pruebas import prueba_agente

EXTRANO, AYUDANTE = "127.0.0.9", "127.0.0.2"          # en la prueba solo 127.0.0.1 cuenta como esta PC


class PruebaLugares(unittest.TestCase):
    def setUp(self):
        self.hora = 1000.0
        self.lugares = puerta.Lugares(ahora=lambda: self.hora)

    def _llenar(self, ip, cuantas):
        return [x for x in (self.lugares.entra(ip) for _ in range(cuantas)) if x]

    def test_una_direccion_no_llena_todo(self):
        self.assertEqual(len(self._llenar("10.0.0.9", 50)), puerta.LUGARES["extrana"][1])
        self.assertTrue(self.lugares.entra("10.0.0.10"))

    def test_llenos_sale_el_extrano_mas_viejo_y_nadie_mas(self):
        total, por_ip = puerta.LUGARES["extrana"]
        primeras = [x for n in range(total // por_ip) for x in self._llenar(f"10.0.0.{n}", por_ip)]
        self.assertTrue(self.lugares.entra("10.0.1.1"))
        self.assertEqual(len(self.lugares), total)
        self.assertNotIn(primeras[0], self.lugares._abiertas)
        self.assertIn(primeras[1], self.lugares._abiertas)

    def test_los_extranos_no_ocupan_los_lugares_de_los_demas(self):
        x = self.lugares.entra("10.0.0.2")
        self.lugares.identificada(x)
        self.lugares.sale(x)
        for n in range(100):
            self._llenar(f"10.0.2.{n}", 8)
        self.assertEqual(len(self._llenar("10.0.0.2", 50)), puerta.LUGARES["conocida"][1])
        self.assertEqual(len(self._llenar("127.0.0.1", 40)), 40)

    def test_quien_pierde_el_acceso_vuelve_a_ser_extrano(self):
        x = self.lugares.entra("10.0.0.2")
        self.lugares.identificada(x)
        self.lugares.desconocer("10.0.0.2")
        self.assertEqual(self.lugares.entra("10.0.0.2").clase, "extrana")

    def test_el_ritmo_y_su_memoria_tienen_tope(self):
        entraron = 0
        for _ in range(200):
            x = self.lugares.entra("10.0.0.9")
            if x:
                entraron += 1
                self.lugares.sale(x)
        self.assertEqual(entraron, puerta.RITMO)
        self.hora += puerta.RITMO_S
        self.lugares.sale(self.lugares.entra("10.0.0.9"))
        for n in range(3000):
            x = self.lugares.entra(f"10.1.{n // 250}.{n % 250}")
            if x:
                self.lugares.sale(x)
        self.assertLessEqual(len(self.lugares._ritmo), puerta.MAX_DIRECCIONES)

    def test_se_corta_a_los_lentos_pero_no_a_quien_ya_se_identifico(self):
        lento, bueno = self.lugares.entra("10.0.0.8"), self.lugares.entra("10.0.0.9")
        self.lugares.identificada(bueno)
        self.hora += puerta.PLAZO_S
        self.lugares.cortar_lentas()
        self.assertEqual((lento in self.lugares._abiertas, bueno in self.lugares._abiertas), (False, True))


class PruebaPuerta(unittest.TestCase):
    _llamar = prueba_agente.PruebaAgente._llamar

    def setUp(self):
        prueba_agente.PruebaAgente.setUp(self)
        parche = mock.patch.object(puerta, "es_local", lambda ip: ip == "127.0.0.1")
        parche.start()
        self.addCleanup(parche.stop)
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.ctx.check_hostname, self.ctx.verify_mode = False, ssl.CERT_NONE

    tearDown = prueba_agente.PruebaAgente.tearDown

    def _conectar(self, desde=EXTRANO, tls=True):
        s = socket.create_connection(("127.0.0.1", self.puerto), timeout=10, source_address=(desde, 0))
        s = self.ctx.wrap_socket(s) if tls else s
        self.addCleanup(s.close)
        return s

    def _ping(self, cred, desde):
        inicio = time.monotonic()
        s = self._conectar(desde)
        s.sendall(f"GET /api/ping HTTP/1.0\r\nX-BlockHost-Credencial: {cred}\r\n\r\n".encode())
        return s.recv(15), time.monotonic() - inicio

    def _hasta_que_corte(self, s):
        """Cuanto tarda el otro lado en cerrar."""
        inicio = time.monotonic()
        try:
            while s.recv(65536):
                pass
        except TimeoutError:
            raise
        except OSError:
            pass
        return time.monotonic() - inicio

    def test_por_cientos_y_calladas_no_afectan_al_dueno_ni_a_quien_ayuda(self):
        cred = self.estado["pcs"].agregar("pc1", "PC", "dueno")
        self.assertIn(b"200", self._ping(cred, AYUDANTE)[0])
        hilos = threading.active_count()
        for n in range(300):
            try:
                self._conectar(f"127.0.1.{n % 50 + 1}", tls=False)
            except OSError:
                pass
            if n % 60 == 0:
                for quien, desde in ((cred, AYUDANTE), (self.local["credencial"], "127.0.0.1")):
                    respuesta, tardo = self._ping(quien, desde)
                    self.assertIn(b"200", respuesta)
                    self.assertLess(tardo, 3)
        self.assertLessEqual(threading.active_count() - hilos, puerta.LUGARES["extrana"][0] + puerta.MAX_SALIENDO)
        time.sleep(2 * puerta.VUELTA_S)                        # las que se cortaron sueltan su hilo
        self.assertLessEqual(threading.active_count() - hilos, puerta.LUGARES["extrana"][0] + 2)
        self.assertIn(b"200", self._ping(self.estado["pcs"].agregar("pc2", "Otra"), "127.0.0.77")[0])       # y uno nuevo tambien entra

    def test_lentas_y_a_gotas_se_cortan(self):
        with mock.patch.object(puerta, "PLAZO_S", 1):
            callada, sin_pedir, a_gotas = self._conectar(tls=False), self._conectar(), self._conectar()
            fin, corto = time.monotonic() + 8, False
            a_gotas.sendall(b"GET /api/ping HTTP/1.0\r\nX-Relleno: ")
            while time.monotonic() < fin and not corto:
                try:
                    a_gotas.sendall(b"a")
                    time.sleep(0.1)
                except OSError:
                    corto = True
            self.assertTrue(corto)
            for s in (callada, sin_pedir):
                self.assertLess(self._hasta_que_corte(s), 4)
        fin = time.monotonic() + 5
        while len(self.srv.lugares) and time.monotonic() < fin:
            time.sleep(0.05)
        self.assertEqual(len(self.srv.lugares), 0)

    def test_el_cuerpo_a_gotas_del_pareo_tambien_se_corta(self):
        with mock.patch.object(puerta, "PLAZO_S", 1):
            s = self._conectar()
            s.sendall(b"POST /pareo/inicio HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: 8000\r\n\r\n{")
            self.assertLess(self._hasta_que_corte(s), 4)

    def test_gigantes_no_se_leen_enteras(self):
        for nombre, pedazo in (("linea", b"a" * 1000), ("cabeceras", b"X-A: " + b"b" * 1000 + b"\r\n"), ("muchas", b"X-A: b\r\n" * 100)):
            with self.subTest(nombre):
                s, mando = self._conectar(), 0
                s.sendall(b"GET /api/ping HTTP/1.0\r\n" if nombre != "linea" else b"GET /")
                try:
                    while mando < 20 << 20:
                        s.sendall(pedazo * 10)
                        mando += len(pedazo) * 10
                except OSError:
                    pass
                self.assertLess(mando, 20 << 20)
        s = self._conectar()
        s.sendall(b"POST /pareo/inicio HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: 999999999999\r\n\r\n")
        self.assertIn(b"400", s.recv(15))

    def test_una_cabecera_normal_cabe(self):
        s = self._conectar("127.0.0.1")
        s.sendall(f"GET /api/ping HTTP/1.0\r\nX-A: {'a' * 3000}\r\nX-BlockHost-Credencial: {self.local['credencial']}\r\n\r\n".encode())
        self.assertIn(b"200", s.recv(15))

    def test_con_acceso_una_accion_lenta_no_se_corta(self):
        cred = self.estado["pcs"].agregar("pc1", "PC", "dueno")
        cuerpo = json.dumps({"tipo": "respaldo_ahora"}).encode()
        with mock.patch.object(puerta, "PLAZO_S", 1):
            s = self._conectar(AYUDANTE)
            s.sendall(f"POST /api/accion HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: {len(cuerpo)}\r\nX-BlockHost-Credencial: {cred}\r\n\r\n".encode())
            time.sleep(2.5)
            s.sendall(cuerpo)
            self.assertIn(b"200", s.recv(15))

    def test_se_puede_escuchar_en_una_sola_direccion(self):
        with tempfile.TemporaryDirectory() as d:
            srv, _ = agente.crear_servidor(self.app, d, puerto=0, host="127.0.0.3")
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                socket.create_connection(("127.0.0.3", srv.server_port), timeout=5).close()
                with self.assertRaises(OSError):
                    socket.create_connection(("127.0.0.1", srv.server_port), timeout=3).close()
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
