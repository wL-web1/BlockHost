# revisar: 120 s por prueba
"""La ayuda que abre las pantallas nunca espera para siempre."""
import os, sys, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.navegador import ESPERAR_QUIETA  # noqa: E402
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402


class LaEspera(pi.ConNavegador):
    def test_si_el_navegador_deja_de_dibujar_no_se_queda_esperando(self):
        """Un Chrome sin ventana puede dejar de pintar cuadros: esperar uno sin limite colgaba la prueba entera."""
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("""() => { window.requestAnimationFrame = () => 0; window.__quieta = false; }""")
            antes = time.monotonic()
            g.p.evaluate("limite => { const esperar = " + ESPERAR_QUIETA + "; esperar(limite).then(() => { window.__quieta = true; }); }", 5000)
            while not g.p.evaluate("window.__quieta") and time.monotonic() - antes < 10:
                g.p.wait_for_timeout(100)
            self.assertTrue(g.p.evaluate("window.__quieta"))


if __name__ == "__main__":
    unittest.main()
