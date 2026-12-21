"""Fase 10 del plan 2: Ayuda es una lista corta, todas las filas miden igual, y cada tema se abre y se cierra con el teclado."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pruebas.prueba_interfaz as pi  # noqa: E402
from pruebas.falso.panel import Panel  # noqa: E402

FILAS = "#temasAyuda .categoria:visible"


class PruebaAyuda(pi.ConNavegador):
    def test_todas_las_filas_miden_lo_mismo(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayuda"))
            for ancho in (1280, 760):
                g.p.set_viewport_size({"width": ancho, "height": 800})
                medidas = {(round(c["width"]), round(c["height"])) for c in (f.bounding_box() for f in g.p.locator(FILAS).all())}
                self.assertEqual(len(medidas), 1, (ancho, medidas))

    def test_cada_tema_se_abre_y_se_cierra_con_el_teclado(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayuda"))
            temas = [f.get_attribute("data-tema") for f in g.p.locator(FILAS).all()]
            self.assertLessEqual(len(temas), 12)
            for t in temas:
                with self.subTest(t):
                    fila = g.p.locator(f"[data-tema={t}]")
                    fila.focus()
                    g.p.keyboard.press("Enter")
                    g.p.locator("#temaAyuda .btn").first.wait_for()
                    self.assertEqual(g.p.locator(FILAS).count(), 0)
                    self.assertEqual(g.p.evaluate("document.activeElement.innerText.trim()"), "Volver")
                    self.assertEqual(g.problemas(), [])
                    g.p.keyboard.press("Escape")
                    self.assertTrue(fila.evaluate("f => f === document.activeElement"))

    def test_el_buscador(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayuda"))
            for escribe, sale in (("no entra", "amigo"), ("TÚNEL", "internet"), ("qr", "celular"), ("restaurar", "volver"), ("lista blanca", "amigo"), ("paper", "version")):
                g.p.locator("#pag-ayuda input").fill(escribe)
                self.assertIn(sale, [f.get_attribute("data-tema") for f in g.p.locator(FILAS).all()], escribe)
            g.p.locator("#pag-ayuda input").fill("zzz")
            self.assertEqual(g.p.locator(FILAS).count(), 0)
            g.tocar("#pag-ayuda .vacio .btn")
            self.assertGreater(g.p.locator(FILAS).count(), 5)


if __name__ == "__main__":
    unittest.main()
