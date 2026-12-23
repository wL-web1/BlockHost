# revisar: 120 s por prueba
"""El estilo nuevo (Panel de pizarra) viene puesto, avisa una sola vez y el de antes se queda en Personalizar > Apariencia."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

AVISO = "#bannerEstilo"
ELEGIR = "[data-cat=apariencia] [data-clave=estilo] [data-valor=%s]"


class PruebaEstilo(pi.ConNavegador):
    def estilo(self, g):
        return g.p.evaluate("[document.body.dataset.estilo || 'pizarra', getComputedStyle(document.body).backgroundImage]")

    def como_antes(self, g, *visto):
        """Vuelve a abrir como quien ya usaba BlockHost: el navegador de pruebas marca el aviso como visto."""
        g.p.evaluate("v => { localStorage.clear(); v.forEach(k => localStorage.setItem(k, '1')); avisarEstilo(); }", list(visto))

    def test_el_nuevo_viene_puesto_sin_degradados(self):
        for tema in ("oscuro", "claro"):
            with self.subTest(tema), Panel() as p, self.navegador.abrir(p, tema) as g:
                self.assertEqual(self.estilo(g), ["pizarra", "none"])
                con = g.p.evaluate("""() => [...document.querySelectorAll("#app *")].filter(e => e.checkVisibility() && !e.matches("select, .hero")
                  && getComputedStyle(e).backgroundImage.includes("gradient")).map(e => e.tagName + "." + e.className)""")
                self.assertEqual(con, [])

    def test_avisa_una_sola_vez_a_quien_ya_lo_usaba_y_deja_volver(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.assertEqual(g.p.locator(AVISO).count(), 0)
            self.como_antes(g, "recorridoVisto")
            g.p.locator(AVISO).wait_for()
            self.assertEqual(g.problemas(), [])
            g.tocar(AVISO + " .btn.gris")
            self.assertEqual(g.p.locator(AVISO).count(), 0)
            self.assertEqual(self.estilo(g)[0], "cielo")
            self.assertIn("gradient", self.estilo(g)[1])
            g.p.evaluate("avisarEstilo()")
            self.assertEqual(g.p.locator(AVISO).count(), 0)

    def test_a_quien_empieza_no_se_le_avisa(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.como_antes(g)
            self.assertEqual(g.p.locator(AVISO).count(), 0)
            g.p.evaluate("localStorage.setItem('recorridoVisto', '1'); avisarEstilo()")          # la segunda vez que abre tampoco
            self.assertEqual(g.p.locator(AVISO).count(), 0)

    def test_se_elige_en_apariencia(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, pi.ajuste("apariencia"))
            brillo = g.p.locator("[data-cat=apariencia] [data-clave=aero]")
            self.assertFalse(brillo.is_visible())                 # el nuevo no tiene brillo ni cielo que cambiar
            g.tocar(ELEGIR % "cielo")
            self.assertEqual(self.estilo(g)[0], "cielo")
            self.assertTrue(brillo.is_visible())
            self.assertEqual(g.p.locator(ELEGIR % "cielo").get_attribute("aria-pressed"), "true")
            self.assertEqual(g.problemas(), [])
            g.p.reload()
            g.quieta()
            self.assertEqual(self.estilo(g)[0], "cielo")
            pi.andar(g, pi.ajuste("apariencia"))
            g.tocar(ELEGIR % "pizarra")
            self.assertEqual(self.estilo(g), ["pizarra", "none"])


if __name__ == "__main__":
    unittest.main()
