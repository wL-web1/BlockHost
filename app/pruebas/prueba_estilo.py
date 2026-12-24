# revisar: 120 s por prueba
"""El estilo nuevo (Panel de pizarra) viene puesto, avisa una sola vez y el de antes es un tema mas de Personalizar > Temas."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

AVISO = "#bannerEstilo"
USAR = ".tema-op:has-text('%s') .btn:has-text('Usar')"


class PruebaEstilo(pi.ConNavegador):
    def estilo(self, g):
        return g.p.evaluate("[document.body.dataset.estilo || 'pizarra', getComputedStyle(document.body).backgroundImage]")

    def como_antes(self, g, *visto):
        """Vuelve a abrir como quien ya usaba BlockDeck: el navegador de pruebas marca el aviso como visto."""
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

    def test_es_un_tema_mas(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, pi.ajuste("letra"))
            self.assertEqual(g.p.locator("[data-clave=estilo]").count(), 0)          # no se pregunta dos veces lo mismo
            brillo = g.p.locator("[data-cat=letra] [data-clave=aero]")
            self.assertFalse(brillo.is_visible())                 # el nuevo no tiene brillo ni cielo que cambiar
            pi.andar(g, ("#tab-gusto-temas", USAR % "Cielo y pasto"))
            self.assertEqual(self.estilo(g)[0], "cielo")
            self.assertEqual(g.p.locator("[data-tema=puesto]").inner_text().strip(), "Cielo y pasto")
            g.tocar("#tab-gusto-colores")
            self.assertTrue(brillo.is_visible())
            self.assertEqual(g.problemas(), [])
            g.p.reload()
            g.quieta()
            self.assertEqual(self.estilo(g)[0], "cielo")
            pi.andar(g, (*pi.ajuste("temas"), USAR % "Como viene de fábrica"))
            self.assertEqual(self.estilo(g), ["pizarra", "none"])

    def test_las_tarjetas_que_se_tocan_se_distinguen(self):
        """Una tarjeta que es boton lleva el borde de un boton (3:1 o mas), y las cifras van todas en la misma letra."""
        for tema in ("oscuro", "claro"):
            for conf, pasos, cual in (({}, (pi.menu("ajustes"),), ".categoria"), ({"modo": "entrada"}, (), ".bv-tarjeta")):
                with self.subTest(tema, cual=cual), Panel(**conf) as p, self.navegador.abrir(p, tema) as g:
                    pi.andar(g, pasos)
                    self.assertTrue(g.p.evaluate("""c => { const x = document.createElement("i"); x.style.color = "var(--borde-capa)"; document.body.append(x);
                      const quiero = getComputedStyle(x).color; x.remove(); const t = [...document.querySelectorAll(c)].filter(e => e.checkVisibility());
                      return t.length > 1 && t.every(e => getComputedStyle(e).borderTopColor === quiero); }""", cual))
            with self.subTest(tema, cual="cifras"), Panel() as p, self.navegador.abrir(p, tema) as g:
                pi.andar(g, (pi.menu("jugadores"),))
                self.assertIn("Mono", g.p.evaluate("getComputedStyle(document.querySelector('.pagina.visible .stat-valor')).fontFamily"))


if __name__ == "__main__":
    unittest.main()
