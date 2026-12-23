# revisar: 240 s por prueba
# revisar: 1 por proceso
"""El recorrido de primera vez: sale solo una vez, se salta, se repite desde Ayuda y sirve con teclado y en ventana angosta."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.navegador import TAMANO  # noqa: E402
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import ANGOSTA, ajuste, menu  # noqa: E402

SALTAR, SEGUIR = "#recorrido .btn:has-text('Saltar')", "#recorrido .rec-pie .btn:last-child"
# el cuadro cabe en la ventana, no tapa lo que senala, el marco lo rodea y el foco esta adentro
MEDIR = """() => { const r = s => document.querySelector(s).getBoundingClientRect(), c = r(".rec-caja"), m = r(".rec-marco");
  const encima = !(c.right <= m.left || c.left >= m.right || c.bottom <= m.top || c.top >= m.bottom);
  const [donde] = Recorrido.paradas[Recorrido.n], o = visible(donde).getBoundingClientRect();
  return { titulo: document.querySelector(".rec-caja h2").textContent, encima, cabe: c.left >= 0 && c.top >= 0 && c.right <= innerWidth && c.bottom <= innerHeight,
    rodea: m.left <= o.left && m.right >= o.right && m.top <= o.top && m.bottom >= o.bottom, a_la_vista: o.bottom > 0 && o.top < innerHeight,
    foco: document.querySelector(".rec-caja").contains(document.activeElement) && document.activeElement.checkVisibility() }; }"""


class PruebaRecorrido(pi.ConNavegador):
    def sale(self, g):
        return g.p.locator("#recorrido").count() == 1

    def test_sale_solo_la_primera_vez_y_saltar_lo_cierra(self):
        with Panel() as p, self.navegador.abrir(p, primera_vez=True) as g:
            g.p.locator("#recorrido").wait_for()
            g.tocar(SALTAR)
            self.assertFalse(self.sale(g))
            g.p.reload()
            g.quieta()
            g.tocar(menu("jugadores"))
            g.tocar(menu("inicio"))
            self.assertFalse(self.sale(g))
            pi.andar(g, ajuste("recorrido"))
            g.p.locator("#recorrido").wait_for()                              # "Ver el recorrido" lo abre de nuevo
            self.assertEqual(g.problemas(), [])

    def test_senala_cada_boton_solo_con_el_teclado(self):
        for tamano in (TAMANO, ANGOSTA):
            for panel in ({}, {"vacio": True}):
                with self.subTest(tamano=tamano, panel=panel), Panel(**panel) as p, self.navegador.abrir(p, tamano=tamano, primera_vez=True) as g:
                    g.p.locator("#recorrido").wait_for()
                    vistos = []
                    while self.sale(g) and len(vistos) < 20:
                        medida = g.p.evaluate(MEDIR)
                        vistos.append(medida.pop("titulo"))
                        self.assertEqual(medida, {"encima": False, "cabe": True, "rodea": True, "a_la_vista": True, "foco": True}, vistos[-1])
                        g.p.keyboard.press("Tab")
                        g.p.keyboard.press("Shift+Tab")
                        self.assertTrue(g.p.evaluate(MEDIR)["foco"])
                        g.p.keyboard.press("Enter")
                    self.assertEqual(vistos, ["Tu servidor", "Prender y apagar", "Cómo entrar", "Invitar", "Jugadores", "Mundo", "Contenido", "Respaldos", "Consola", "Ayudantes", "Ayuda", "Ajustes"])
                    self.assertEqual(g.p.evaluate("document.activeElement.dataset.pag"), "inicio")
                    self.assertEqual(g.problemas(), [])

    def test_atras_y_escape(self):
        with Panel() as p, self.navegador.abrir(p, primera_vez=True) as g:
            g.p.locator("#recorrido").wait_for()
            for tecla, titulo in (("ArrowRight", "Prender y apagar"), ("ArrowRight", "Cómo entrar"), ("ArrowLeft", "Prender y apagar"), ("ArrowLeft", "Tu servidor"), ("ArrowLeft", "Tu servidor")):
                g.p.keyboard.press(tecla)
                self.assertEqual(g.p.locator(".rec-caja h2").inner_text(), titulo)
                self.assertTrue(g.p.evaluate(MEDIR)["foco"])
            g.p.keyboard.press("Escape")
            self.assertFalse(self.sale(g))
            g.tocar(menu("jugadores"))                                        # lo de atras se vuelve a poder tocar

    def test_sin_servidor_espera_a_que_exista(self):
        with Panel(servidor="sin crear", vacio=True) as p, self.navegador.abrir(p, primera_vez=True) as g:
            g.p.locator(".inst-jugar").wait_for()
            g.tocar(menu("inicio"))
            self.assertFalse(self.sale(g))
            p.servidor = "apagado"
            g.p.clock.set_fixed_time(g.p.evaluate("Date.now() + 6000"))
            g.tocar(menu("jugadores"))
            g.tocar(menu("inicio"))
            g.p.locator("#recorrido").wait_for()

    def test_solo_senala_lo_que_se_puede_usar(self):
        with Panel(modo="agente", permiso="ayudante") as p, self.navegador.abrir(p, primera_vez=True) as g:
            g.p.locator("#recorrido").wait_for()
            self.assertNotIn("Consola", g.p.evaluate("Recorrido.paradas.map(x => x[1])"))


class PruebaSinQueSigue(pi.ConNavegador):
    def test_la_tarjeta_que_sigue_ya_no_esta(self):
        for panel in ({}, {"vacio": True}, {"servidor": "apagado"}):
            with self.subTest(panel=panel), Panel(**panel) as p, self.navegador.abrir(p) as g:
                self.assertEqual(g.p.locator("text=¿Qué sigue?").count(), 0)

    def test_si_la_pc_no_responde_se_dice_y_hay_boton(self):
        for modo, boton in (("remoto", "Prender la PC"), ("windows", "Reintentar")):
            with self.subTest(modo=modo), Panel(modo=modo) as p:
                p.fallar("/api/estado", 500, "roto")
                with self.navegador.abrir(p) as g:
                    g.esperados.add("/api/estado")
                    g.p.locator("#pag-inicio .alerta.CRITICO .btn", has_text=boton).wait_for()


if __name__ == "__main__":
    unittest.main()
