# revisar: 240 s por prueba
"""Ya no hay modo simple ni experto: lo que se usa poco va plegado en "Más opciones" al final de su grupo, y la consola
esta en el menu. Tambien la pantalla "Todos los ajustes". (Que fuera de "Más opciones" no salga nada tecnico lo revisa
prueba_interfaz.py; que el archivo no pierda nada, minipc/pruebas/prueba_mundos_mods.py.)

    cd app && python -m unittest pruebas.prueba_experto
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
from prueba_interfaz import AVANZADAS, ConNavegador, ajuste, andar, menu  # noqa: E402
from prueba_textos import palabras_tecnicas  # noqa: E402

TODOS = "[data-cat=todos]"


class PruebaMasOpciones(ConNavegador):
    def ve(self, g, selector):
        return g.p.locator(selector).first.is_visible()

    def test_no_queda_selector_de_modo(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(menu("ajustes"))
            self.assertEqual(g.p.locator(".modo-ver, [data-valor=experto], [data-valor=simple]").count(), 0)
            self.assertEqual(g.p.evaluate("document.body.classList.contains('simple')"), False)

    def test_lo_poco_usado_esta_plegado_y_se_abre(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("todos")[:2])
            self.assertFalse(self.ve(g, TODOS))
            g.tocar("#pag-ajustes [data-grupo=version] .mas-opciones > summary")
            self.assertTrue(self.ve(g, TODOS))

    def test_cada_pieza_avanzada_se_alcanza(self):
        with Panel(modo="remoto", fabric_viejo=True) as panel, self.navegador.abrir(panel) as g:
            for pieza in sorted(AVANZADAS):
                with self.subTest(pieza):
                    g.p.evaluate("p => irA('ajustes/' + p)", pieza)
                    g.quieta()
                    self.assertTrue(self.ve(g, f".cat-panel[data-cat={pieza}]"), pieza)

    def test_quien_tenia_guardado_el_modo_no_ve_nada_raro(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("localStorage.setItem('modo', 'simple')")
            g.p.reload()
            g.quieta()
            self.assertIsNone(g.p.evaluate("localStorage.getItem('modo')"))
            self.assertTrue(self.ve(g, menu("consola")))

    def test_la_consola_esta_en_el_menu_si_puede_usarla(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(menu("consola"))
            g.p.locator(".consola").first.wait_for()
        with Panel(modo="agente", permiso="mirar") as panel, self.navegador.abrir(panel) as g:
            self.assertFalse(self.ve(g, menu("consola")))

    def test_un_ayudante_no_ve_todos_los_ajustes(self):
        with Panel(modo="agente", permiso="ayudante") as panel, self.navegador.abrir(panel) as g:
            g.tocar(menu("ajustes"))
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
