# revisar: 120 s por prueba
"""La consola: cada linea con su hora, lo que salio mal en rojo, y no te baja sola si subiste a leer."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import menu  # noqa: E402

SALIDA, NUEVAS = ".consola-salida", ".consola-nuevas"
LLENAR = "n => { for (let i = 0; i < n; i++) PAGINAS.consola.escribir('list ' + i, 'respuesta ' + i); }"
ABAJO = "() => { const s = document.querySelector('.consola-salida'); return s.scrollHeight - s.clientHeight - s.scrollTop < 4; }"


class PruebaConsola(pi.ConNavegador):
    def test_cada_linea_dice_su_hora_y_quien_la_escribio(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.tocar(menu("consola"))
            g.p.locator(".consola-entrada input").fill("/list")
            g.p.keyboard.press("Enter")
            g.p.locator(SALIDA + " .con-tuya").wait_for()
            self.assertEqual(g.p.locator(SALIDA + " .con-tuya .con-txt").inner_text(), "/list")
            self.assertGreaterEqual(g.p.locator(SALIDA + " .con-linea:not(.con-tuya)").count(), 1)
            for hora in g.p.locator(SALIDA + " .con-hora").all_inner_texts():
                self.assertRegex(hora, r"^\d\d:\d\d:\d\d$")
            self.assertIn("Mono", g.p.evaluate("getComputedStyle(document.querySelector('.con-txt')).fontFamily"))
            self.assertEqual(g.problemas(), [])

    def test_lo_que_salio_mal_se_distingue(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.tocar(menu("consola"))
            g.p.evaluate("PAGINAS.consola.escribir('gamemode creatvie Ana', 'Unknown game mode: creatvie'); PAGINAS.consola.escribir('list', 'There are 0 players')")
            self.assertEqual(g.p.locator(SALIDA + " .con-mal").all_inner_texts()[0].split("\n")[-1], "Unknown game mode: creatvie")
            self.assertEqual(g.p.locator(SALIDA + " .con-mal").count(), 1)

    def test_si_subiste_a_leer_no_te_baja(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.tocar(menu("consola"))
            g.p.evaluate(LLENAR, 40)
            self.assertTrue(g.p.evaluate(ABAJO))
            self.assertFalse(g.p.locator(NUEVAS).is_visible())
            g.p.evaluate("document.querySelector('.consola-salida').scrollTop = 0")
            g.p.wait_for_timeout(80)
            g.p.evaluate(LLENAR, 3)
            self.assertEqual(g.p.evaluate("document.querySelector('.consola-salida').scrollTop"), 0)
            self.assertEqual(g.p.locator(NUEVAS).inner_text().strip(), "3 respuestas nuevas")
            self.assertEqual(g.problemas(), [])
            g.tocar(NUEVAS)
            g.p.wait_for_function(ABAJO)
            self.assertFalse(g.p.locator(NUEVAS).is_visible())
            self.assertEqual(g.p.evaluate("document.activeElement.className"), g.p.evaluate("document.querySelector('.consola-salida').className"))          # el foco no se pierde

    def test_no_guarda_lineas_sin_fin(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.tocar(menu("consola"))
            g.p.evaluate(LLENAR, 700)
            self.assertLessEqual(g.p.locator(SALIDA + " .con-linea").count(), 1000)

    def test_cabe_en_la_ventana_y_limpiar_la_vacia(self):
        with Panel() as p, self.navegador.abrir(p, tamano=(1280, 800)) as g:
            g.tocar(menu("consola"))
            g.p.evaluate(LLENAR, 40)
            g.p.evaluate("Piezas.poner('abajo', ['ram'])")
            caja, franja = g.p.locator(".consola-entrada").bounding_box(), g.p.locator(".franja").bounding_box()
            self.assertLessEqual(caja["y"] + caja["height"], franja["y"])          # donde se escribe, siempre a la vista
            g.tocar(".consola .acciones .btn")
            self.assertEqual(g.p.locator(SALIDA + " .con-linea").count(), 0)
            self.assertIn("Aquí sale la respuesta", g.p.locator(SALIDA).inner_text())


if __name__ == "__main__":
    unittest.main()
