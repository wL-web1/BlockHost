# revisar: 120 s por prueba
"""Lo que se queda trabajando despues de cambiar de pantalla: nada que ya no se ve sigue preguntando ni guardando memoria."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

# los temporizadores del tunel se guardan aqui en vez de esperar 5 segundos cada uno
GUARDAR_VUELTAS = """() => { const deVerdad = window.setTimeout; window.vueltas = [];
  window.setTimeout = (f, ms, ...a) => ms === 5000 ? window.vueltas.push(f) : deVerdad(f, ms, ...a); }"""
UNA_VUELTA = "async () => { const v = window.vueltas; window.vueltas = []; for (const f of v) await f(); return window.vueltas.length; }"


class PruebaTunel(pi.ConNavegador):
    def test_una_guia_que_nunca_se_vio_deja_de_preguntar(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate(GUARDAR_VUELTAS)
            g.p.evaluate("() => { Tunel.guia(false, {}); }")          # se armo, pero la persona ya se habia ido
            self.assertEqual([g.p.evaluate(UNA_VUELTA) for _ in range(3)][-1], 0)

    def test_la_que_se_ve_sigue_hasta_que_se_quita(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate(GUARDAR_VUELTAS)
            g.p.evaluate("() => { window.guia = Tunel.guia(false, {}); document.querySelector('#pag-inicio').append(window.guia); }")
            self.assertEqual([g.p.evaluate(UNA_VUELTA) for _ in range(4)], [1] * 4)
            g.p.evaluate("window.guia.remove()")
            self.assertEqual(g.p.evaluate(UNA_VUELTA), 0)


class PruebaProgramas(pi.ConNavegador):
    def test_suprimir_cierra_el_programa_elegido_y_solo_donde_se_ve(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            pi.andar(g, (*pi.ajuste("rendimiento"), "#pag-rendimiento tbody tr"))
            g.p.keyboard.press("Delete")
            g.p.locator("#modal .botones .btn").first.wait_for()          # pregunta antes de cerrarlo
            g.p.keyboard.press("Escape")
            g.p.evaluate("irA('ajustes/ram')")
            g.quieta()
            g.p.evaluate("document.activeElement.blur()")
            g.p.keyboard.press("Delete")
            g.quieta()
            self.assertFalse(g.p.locator("#modal .botones .btn").first.is_visible())


if __name__ == "__main__":
    unittest.main()
