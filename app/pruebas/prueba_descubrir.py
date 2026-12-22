import socket
import time
import unittest

import descubrir


def puerto_libre():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def info(ip=None):
    return {"id": "abc", "nombre": "PC de prueba", "puerto": 25590,
            "version": "1.0", "codigo_abierto": False, "macs": ["aa:bb:cc:dd:ee:ff"]}


class PruebaDescubrir(unittest.TestCase):
    def setUp(self):
        self.p = puerto_libre()
        self.a = descubrir.Anunciador(info, self.p)
        self.a.iniciar()
        self.addCleanup(self.a.parar)

    def test_buscar_encuentra(self):
        r = descubrir.buscar(espera=0.5, puerto=self.p, destinos=["127.0.0.1"])
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["id"], "abc")
        self.assertEqual(r[0]["ip"], "127.0.0.1")
        self.assertEqual(r[0]["blockhost"], "agente")
        self.assertEqual(r[0]["puerto"], 25590)

    def test_ignora_basura(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(s.close)
        s.sendto(b"hola", ("127.0.0.1", self.p))
        s.sendto(b"x" * 2000, ("127.0.0.1", self.p))
        s.sendto(b'{"blockhost":"otro","v":1}', ("127.0.0.1", self.p))
        time.sleep(0.2)
        self.assertTrue(self.a._hilo.is_alive())
        r = descubrir.buscar(espera=0.5, puerto=self.p, destinos=["127.0.0.1"])
        self.assertEqual(len(r), 1)

    def test_sin_duplicados(self):
        r = descubrir.buscar(espera=0.5, puerto=self.p,
                             destinos=["127.0.0.1", "127.0.0.1"])
        self.assertEqual(len(r), 1)

    def test_contesta_una_vez_por_segundo_a_cada_direccion(self):
        """Sin tope, una PC de la red (o alguien que se haga pasar por ella) haria que el agente mandara un monton de respuestas."""
        hora = [100.0]
        a = descubrir.Anunciador(info, self.p, ahora=lambda: hora[0])
        enviados = []
        a._sock = type("Falso", (), {"sendto": lambda s, datos, origen: enviados.append(origen[0])})()
        pregunta = b'{"blockhost":"buscar","v":1}'
        for _ in range(50):
            a._responder(pregunta, ("192.168.1.9", 5000))
        a._responder(pregunta, ("192.168.1.10", 5000))
        self.assertEqual(enviados, ["192.168.1.9", "192.168.1.10"])
        hora[0] += descubrir.ENTRE_RESPUESTAS_S
        a._responder(pregunta, ("192.168.1.9", 5000))
        self.assertEqual(enviados.count("192.168.1.9"), 2)
        for n in range(descubrir.MAX_DIRECCIONES * 2):          # la memoria de quien pregunto tiene tope
            a._responder(pregunta, (f"10.0.{n // 250}.{n % 250}", 5000))
        self.assertLessEqual(len(a._ultima), descubrir.MAX_DIRECCIONES)

    def test_ignora_id_no_texto(self):
        malo = descubrir.Anunciador(lambda ip: {"id": ["x"], "nombre": "malo"}, self.p)
        self.a.parar()
        self.addCleanup(malo.parar)
        malo.iniciar()
        r = descubrir.buscar(espera=0.5, puerto=self.p, destinos=["127.0.0.1"])
        self.assertEqual(r, [])


if __name__ == "__main__":
    unittest.main()
