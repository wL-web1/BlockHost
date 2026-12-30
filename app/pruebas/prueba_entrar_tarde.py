"""Una PC que contesta cuando la persona ya se fue a otra no la cambia de servidor."""
import os, sys, threading, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from programa import S  # noqa: E402


class SesionLenta:
    """Contesta cuando la prueba quiere."""
    id, nombre, ip, host, puerto, macs, modo = "abc", "La lenta", "10.0.0.9", "10.0.0.9", 25590, (), "agente"

    def __init__(self, info=None):
        self.empezo, self.contesta = threading.Event(), threading.Event()

    def conectar(self):
        self.empezo.set()
        self.contesta.wait(10)


class EntrarTarde(unittest.TestCase):
    def setUp(self):
        self.lenta = SesionLenta()
        for nombre, por in (("SesionAgente", lambda info: self.lenta), ("poner_config", mock.Mock()), ("anotar", mock.Mock()),
                            ("CONOCIDOS", mock.Mock(obtener=lambda i: {"ip": "10.0.0.9", "puerto": 25590}))):
            p = mock.patch.object(S, nombre, por)
            p.start()
            self.addCleanup(p.stop)
        self.usadas = []
        p = mock.patch.object(type(S.SESION), "usar", lambda _, s: self.usadas.append(s))
        p.start()
        self.addCleanup(p.stop)

    def entrar_mientras(self, pasa):
        salio = []
        h = threading.Thread(target=lambda: salio.append(S.entrar_agente("abc")))
        h.start()
        self.assertTrue(self.lenta.empezo.wait(5))
        pasa()
        self.lenta.contesta.set()
        h.join(10)
        return salio[0]

    def test_si_nadie_se_fue_entra(self):
        self.assertEqual(self.entrar_mientras(lambda: None), (200, None))
        self.assertEqual(self.usadas, [self.lenta])

    def test_si_la_persona_toco_volver_no_entra(self):
        codigo, r = self.entrar_mientras(S.nuevo_intento)
        self.assertEqual((codigo, self.usadas), (200, []))
        self.assertTrue(r["cancelado"])

    def test_si_ya_entro_a_otra_no_la_cambia(self):
        otra = SesionLenta()
        self.entrar_mientras(lambda: S.usar_si_sigue(S.nuevo_intento(), otra))
        self.assertEqual(self.usadas, [otra])


if __name__ == "__main__":
    unittest.main()
