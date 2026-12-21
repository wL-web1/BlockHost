import os
import sys
import tempfile
import unittest
from unittest import mock

from cryptography.exceptions import InvalidTag

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pareo

H = "ab" * 32


def _ronda(cod_agente, cod_ctrl, h_vista):
    ag, co = pareo.PareoAgente(cod_agente, H), pareo.PareoControlador(cod_ctrl)
    msg_s = ag.paso1(co.paso1())
    prueba_c = co.paso2(msg_s, h_vista)
    return ag, co, ag.confirmar(prueba_c)


class PruebaPareo(unittest.TestCase):
    def test_pareo_mismo_codigo(self):
        ag, co, ps = _ronda("482913", "482913", H)
        self.assertIsNotNone(ps)
        self.assertTrue(co.verificar(ps))
        self.assertEqual(co.descifrar(ag.cifrar(b"x")), b"x")

    def test_pareo_codigo_distinto(self):
        self.assertIsNone(_ronda("482913", "482914", H)[2])

    def test_pareo_huella_distinta(self):
        self.assertIsNone(_ronda("482913", "482913", "cd" * 32)[2])

    def test_verificar_prueba_falsa(self):
        ag, co, ps = _ronda("482913", "482913", H)
        self.assertFalse(co.verificar(b"\x00" * 32))

    def test_descifrar_alterado(self):
        ag, co, ps = _ronda("482913", "482913", H)
        c = bytearray(ag.cifrar(b"secreto"))
        c[-1] ^= 1
        with self.assertRaises(InvalidTag):
            co.descifrar(bytes(c))

    def test_confirmar_antes_de_paso1(self):
        self.assertIsNone(pareo.PareoAgente("482913", H).confirmar(b"x" * 32))

    def test_confirmar_una_sola_vez(self):
        ag, co = pareo.PareoAgente("482913", H), pareo.PareoControlador("482913")
        prueba_c = co.paso2(ag.paso1(co.paso1()), H)
        self.assertIsNotNone(ag.confirmar(prueba_c))
        self.assertIsNone(ag.confirmar(prueba_c))

    def test_codigos_caduca(self):
        t = [1000.0]
        c = pareo.Codigos(ahora=lambda: t[0])
        c.nuevo()
        self.assertEqual(c.restante_s(), 300)
        t[0] += 301
        self.assertIsNone(c.vigente())
        self.assertEqual(c.restante_s(), 0)

    def test_codigos_tres_fallos(self):
        with mock.patch.object(pareo.time, "sleep"):
            c = pareo.Codigos()
            c.nuevo(); c.fallo(); c.fallo()
            self.assertIsNotNone(c.vigente())
            c.fallo()
            self.assertIsNone(c.vigente())
            c.nuevo()
            self.assertIsNotNone(c.vigente())
            c.usar()
            self.assertIsNone(c.vigente())

    def test_normalizar(self):
        self.assertEqual(pareo.normalizar_codigo("123 456"), "123456")
        self.assertEqual(pareo.normalizar_codigo("12-34-56"), "123456")
        self.assertIsNone(pareo.normalizar_codigo("12345"))
        self.assertIsNone(pareo.normalizar_codigo("abcdef"))

    def test_pcs_validar_y_quitar(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "pcs.json")
            p = pareo.PCsConAcceso(ruta)
            cred = p.agregar("pc1", "Portatil")
            self.assertEqual(p.validar(cred)["id"], "pc1")
            self.assertIsNone(p.validar("otra"))
            with open(ruta, encoding="utf-8") as f:
                self.assertNotIn(cred, f.read())
            self.assertEqual(p.lista()[0]["nombre"], "Portatil")
            self.assertTrue(p.quitar("pc1"))
            self.assertIsNone(p.validar(cred))

    def test_certificado_reutiliza(self):
        with tempfile.TemporaryDirectory() as d:
            a = pareo.generar_certificado(d)
            b = pareo.generar_certificado(d)
            self.assertEqual(a[2], b[2])
            self.assertEqual(len(a[2]), 64)

    def test_servidores_conocidos(self):
        with tempfile.TemporaryDirectory() as d:
            s = pareo.ServidoresConocidos(os.path.join(d, "s.json"))
            s.guardar({"id": "a", "nombre": "N", "huella": H, "ip": "1.1.1.1", "puerto": 25590,
                       "credencial": "c", "macs": []})
            self.assertEqual(s.obtener("a")["credencial"], "c")
            self.assertNotIn("credencial", s.lista()[0])
            s.actualizar_ip("a", "2.2.2.2", 25592)
            self.assertEqual(s.obtener("a")["ip"], "2.2.2.2")
            self.assertTrue(s.quitar("a"))
            self.assertIsNone(s.obtener("a"))


if __name__ == "__main__":
    unittest.main()
