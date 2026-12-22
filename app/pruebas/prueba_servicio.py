"""Prender, apagar y reiniciar desde la app: "minecraft" es el servidor abierto, y con varios en la PC es su propio servicio.

    cd app && python -B -m unittest pruebas.prueba_servicio
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pruebas.programa import S  # noqa: E402


class Pc:
    _pw, usuario, modo = "x", "ana", "remoto"

    def __init__(self, servicio):
        self.servicio, self.de_root = servicio, []

    def root(self, orden, extra="", timeout=60):
        self.de_root.append(orden)
        return 0, "", ""


class PruebaServicioDelAbierto(unittest.TestCase):
    def correr(self, servicio, nombre, accion):
        pc = Pc(servicio)
        with mock.patch.object(S, "SESION", pc), mock.patch.object(S, "anotar", lambda t: None):
            S.accion({"tipo": "servicio", "nombre": nombre, "accion": accion})
        return pc.de_root[-1]

    def test_el_segundo_servidor_reinicia_el_suyo(self):
        for accion in ("start", "stop", "restart", "enable", "disable"):
            with self.subTest(accion):
                orden = self.correr("minecraft-amigos", "minecraft", accion)
                self.assertIn("minecraft-amigos", orden)
                self.assertNotRegex(orden, r"minecraft(?![-\w])")

    def test_el_primero_y_los_demas_programas_como_siempre(self):
        self.assertTrue(self.correr("minecraft", "minecraft", "restart").endswith("systemctl restart minecraft'"))
        self.assertEqual(self.correr("minecraft-amigos", "playit", "stop"), "systemctl stop playit")


if __name__ == "__main__":
    unittest.main()
