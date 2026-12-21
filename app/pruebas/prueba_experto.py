"""Modo simple y modo experto, y la pantalla "Todos los ajustes". (Que en simple no salga nada tecnico lo revisa prueba_interfaz.py;
que el archivo no pierda nada, minipc/pruebas/prueba_mundos_mods.py.)

    cd app && python -m unittest pruebas.prueba_experto
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
from prueba_interfaz import ConNavegador, ajuste, andar, menu  # noqa: E402
from prueba_textos import palabras_tecnicas  # noqa: E402

CONSOLA = "#pag-servidor .categoria[data-cat=consola]"
TODOS = ".categoria[data-cat=todos]"


class PruebaModo(ConNavegador):
    def ve(self, g, selector):
        return g.p.locator(selector).first.is_visible()

    def test_el_que_llega_empieza_simple_y_puede_pasar_a_experto(self):
        with Panel() as panel, self.navegador.abrir(panel, experto=None) as g:
            g.tocar(menu("servidor"))
            self.assertFalse(self.ve(g, TODOS) or self.ve(g, CONSOLA))
            andar(g, (menu("ajustes"), ".modo-ver [data-valor=experto]", menu("servidor")))
            self.assertTrue(self.ve(g, TODOS) and self.ve(g, CONSOLA))
            g.p.reload()
            g.quieta()
            g.tocar(menu("servidor"))
            self.assertTrue(self.ve(g, CONSOLA), "se le olvido al abrir otra vez")
            andar(g, (menu("ajustes"), ".modo-ver [data-valor=simple]", menu("servidor")))
            self.assertFalse(self.ve(g, TODOS) or self.ve(g, CONSOLA))

    def test_quien_ya_lo_usaba_no_pierde_la_consola(self):
        with Panel() as panel, self.navegador.abrir(panel, experto=None) as g:
            g.p.evaluate("localStorage.removeItem('modo'); localStorage.setItem('bienvenidaVista', '1')")
            g.p.reload()
            g.quieta()
            g.tocar(menu("servidor"))
            self.assertTrue(self.ve(g, CONSOLA))

    def test_un_ayudante_no_ve_todos_los_ajustes(self):
        with Panel(modo="agente", permiso="ayudante") as panel, self.navegador.abrir(panel) as g:
            g.tocar(menu("servidor"))
            self.assertFalse(self.ve(g, TODOS))

    def test_palabras_tecnicas(self):
        self.assertEqual(palabras_tecnicas("Va a 20 TPS\nFirewall de Windows\nLa IP y la RAM\nel chunk"), ["Va a 20 TPS", "el chunk"])


class PruebaTodos(ConNavegador):
    def abrir_todos(self, panel):
        g = self.navegador.abrir(panel)
        andar(g, ajuste("todos"))
        g.p.locator(".todos-ajustes .fila-item").first.wait_for()
        return g

    def visibles(self, g):
        return [t for t in g.p.locator(".todos-ajustes .fila-item:visible code").all_inner_texts()]

    def test_buscar_por_nombre_o_por_lo_que_dice(self):
        with Panel() as panel, self.abrir_todos(panel) as g:
            for busca, esperado in (("tick", ["max-tick-time"]), ("DIFICULTAD", ["difficulty"]), ("spawn mon", ["spawn-monsters"]), ("nadanada", [])):
                with self.subTest(busca=busca):
                    g.escribir("[data-cat=todos] input[type=search]", busca)
                    self.assertEqual(self.visibles(g), esperado)
            self.assertTrue(g.p.get_by_text("Ningún ajuste se llama así.").is_visible())

    def test_solo_manda_lo_que_cambio(self):
        with Panel() as panel, self.abrir_todos(panel) as g:
            guardar = g.p.locator("[data-cat=todos] .pie-cat .btn")
            self.assertTrue(guardar.is_disabled())
            fila = g.p.locator(".todos-ajustes .fila-item", has=g.p.get_by_text("max-tick-time", exact=True))
            fila.locator("input").fill("")
            guardar.click()
            self.assertEqual(panel.enviadas("/api/accion"), [])          # falta el numero
            fila.locator("input").fill("-1")
            g.p.locator(".todos-ajustes .fila-item", has=g.p.get_by_text("online-mode", exact=True)).locator("input").uncheck()
            guardar.click()
            g.p.locator("#modal .btn", has_text="ahora").first.click()
            g.quieta()
            enviado = panel.enviadas("/api/accion")[0]
            self.assertEqual((enviado["tipo"], enviado["cambios"]), ("ajustes_todos", {"max-tick-time": "-1", "online-mode": "false"}))

    def test_los_que_lleva_blockhost_no_se_tocan(self):
        with Panel() as panel, self.abrir_todos(panel) as g:
            for clave in ("level-name", "server-port", "rcon.password"):
                fila = g.p.locator(".todos-ajustes .fila-item", has=g.p.get_by_text(clave, exact=True))
                self.assertEqual(fila.locator("input, select").count(), 0, clave)


if __name__ == "__main__":
    unittest.main()
