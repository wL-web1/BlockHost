# revisar: 240 s por prueba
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


class PruebaInvitarAyudante(pi.ConNavegador):
    ABRIR = "#pag-ayudantes .barra-pag > .btn"

    def test_en_simple_se_llega_en_dos_toques_y_sale_el_codigo(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayudantes"))
            g.tocar(self.ABRIR)
            g.tocar("[data-camino=pc]")
            g.tocar("#modal [data-permiso=ayudante]")
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#modal .codigo").wait_for()
            self.assertEqual([c[2] for c in panel.llamadas if c[1] == "/api/agente/invitar"][-1], {"permiso": "ayudante", "dura": "siempre"})

    def test_dentro_del_juego_avisa_antes_de_dar_el_permiso(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayudantes"))
            g.tocar(self.ABRIR)
            g.tocar("[data-camino=juego]")
            g.p.locator("#modal input[type=text]").fill("Primo_7")
            g.tocar("#modal .btn:not(.gris)")
            g.p.get_by_text("Primo_7 será operador").wait_for()
            self.assertEqual([a for a in [c[2] for c in panel.llamadas if c[1] == "/api/accion"] if a.get("tipo") == "rol"], [])
            g.tocar("#modal .btn:not(.gris)")
            g.p.get_by_text("Rol de Primo_7 cambiado.").wait_for()
            self.assertEqual([a for a in [c[2] for c in panel.llamadas if c[1] == "/api/accion"] if a.get("tipo") == "rol"], [{"tipo": "rol", "nombre": "Primo_7", "rol": "admin"}])

    def test_solo_el_dueno_lo_ve(self):
        for permiso in ("ayudante", "mirar"):
            with self.subTest(permiso), Panel(modo="agente", permiso=permiso) as panel, self.navegador.abrir(panel) as g:
                self.assertFalse(g.p.locator(pi.menu("ayudantes")).is_visible())
                g.p.evaluate("irA('ayudantes')")                             # aunque llegue por un atajo
                g.quieta()
                self.assertFalse(g.p.locator(self.ABRIR).is_visible())


if __name__ == "__main__":
    unittest.main()
