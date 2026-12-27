"""BlockDeck junto al reloj al prender la PC, y lo que la persona apago en Windows. Sin tocar el registro real."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import winsrv as W  # noqa: E402


class JuntoAlReloj(unittest.TestCase):
    def test_se_anota_con_su_nombre_y_se_borra(self):
        escrito = {}
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", r"C:\Mis cosas\BlockDeck.exe"):
            W.poner_inicio_ventana(True, escribir=escrito.__setitem__)
            self.assertEqual(escrito, {"BlockDeckVentana": r'"C:\Mis cosas\BlockDeck.exe" --junto-al-reloj'})
        W.poner_inicio_ventana(False, escribir=escrito.__setitem__)
        self.assertEqual(escrito, {"BlockDeckVentana": None})

    def test_no_se_confunde_con_el_agente_ni_con_el_servidor(self):
        self.assertEqual(len({W.RUN_VENTANA, W.RUN_AGENTE, W.RUN_SERVIDOR}), 3)
        self.assertTrue(W.inicio_ventana_activado(leer={W.RUN_VENTANA: "x"}.get))
        self.assertFalse(W.inicio_ventana_activado(leer={W.RUN_AGENTE: "x"}.get))

    def test_lo_que_se_apago_en_windows(self):
        for dato, apagado in ((None, False), (b"\x02" + bytes(11), False), (b"\x06" + bytes(11), False), (b"\x03" + bytes(11), True), (b"\x07" + bytes(11), True), (b"", False), ("3", False)):
            with self.subTest(dato):
                self.assertIs(W.apagado_en_windows("BlockHost", leer={"BlockHost": dato}.get), apagado)


if __name__ == "__main__":
    unittest.main()
