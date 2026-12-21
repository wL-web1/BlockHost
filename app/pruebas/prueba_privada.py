"""Ayudar desde otra casa: que dice el programa de la red privada y que conexiones se atienden."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import privada as P  # noqa: E402

ESTADO = {"BackendState": "Running", "Self": {"TailscaleIPs": ["fd7a:115c:a1e0::1", "100.90.1.2"]},
          "Peer": {"a": {"TailscaleIPs": ["100.90.1.3"], "Online": True}, "b": {"TailscaleIPs": ["100.90.1.4"], "Online": False},
                   "c": {"TailscaleIPs": ["8.8.8.8"], "Online": True}, "d": "raro", "e": {"Online": True}}}


class PruebaLeer(unittest.TestCase):
    def test_lista(self):
        self.assertEqual(P.leer(lambda: ESTADO), {"instalado": True, "conectado": True, "ip": "100.90.1.2", "equipos": ["100.90.1.3"]})

    def test_sin_programa_sin_sesion_o_con_algo_raro(self):
        self.assertFalse(P.leer(lambda: None)["instalado"])
        for d in ({}, [], "x", {**ESTADO, "BackendState": "NeedsLogin"}, {**ESTADO, "Self": None}, {**ESTADO, "Self": {"TailscaleIPs": ["192.168.1.4", "x"]}}):
            with self.subTest(d=d):
                self.assertEqual(P.leer(lambda d=d: d), {"instalado": True, "conectado": False, "ip": None, "equipos": []})
        self.assertEqual(P.leer(lambda: {**ESTADO, "Peer": None})["equipos"], [])

    def test_si_el_programa_falla(self):
        for e in (OSError("no"), json.JSONDecodeError("x", "", 0), subprocess.TimeoutExpired("t", 8), RecursionError()):
            def falla(e=e):
                raise e
            self.assertFalse(P.leer(falla)["conectado"])


class PruebaAtiende(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.veces, self.hora = 0, 0
        def leer():
            self.veces += 1
            return P.leer(lambda: ESTADO)
        self.red = P.RedPrivada(d.name, leer, lambda: self.hora)

    def test_nace_apagado_y_apagado_no_atiende(self):
        self.assertFalse(self.red.activa)
        self.assertFalse(self.red.atiende("100.90.1.2", "100.90.1.3"))
        self.red.poner(True)
        self.assertTrue(self.red.atiende("100.90.1.2", "100.90.1.3"))
        self.red.poner(False)
        self.assertFalse(self.red.atiende("100.90.1.2", "100.90.1.3"))

    def test_solo_por_la_direccion_de_la_red_privada(self):
        self.red.poner(True)
        for propia, remota in (("192.168.1.5", "100.90.1.3"), ("100.90.1.2", "192.168.1.9"), ("100.90.1.9", "100.90.1.3"), ("100.90.1.2", "8.8.8.8"), ("", "")):
            with self.subTest(propia=propia, remota=remota):
                self.assertFalse(self.red.atiende(propia, remota))
        self.assertTrue(self.red.es_de_ella("100.90.1.9", "192.168.1.9"))
        self.assertTrue(self.red.es_de_ella("::ffff:100.90.1.9", "::ffff:192.168.1.9"))
        self.assertFalse(self.red.es_de_ella("192.168.1.5", "192.168.1.9"))

    def test_no_pregunta_en_cada_conexion(self):
        self.red.poner(True)
        for _ in range(50):
            self.red.atiende("100.90.1.2", "100.90.1.3")
        self.assertEqual(self.veces, 1)
        self.hora = P.REVISAR_CADA_S
        self.red.estado()
        self.assertEqual(self.veces, 2)

    def test_la_pantalla_no_recibe_direcciones(self):
        self.assertNotIn("100.", json.dumps(P.para_ver(self.red)))


if __name__ == "__main__":
    unittest.main()
