# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Las ocho tareas de todos los dias, de principio a fin, solo con teclas: sin raton y sin poner el foco desde la prueba.

En cada tecla se revisa que el foco se vea, que no se salga de una ventana abierta y que no se pierda despues de usar algo.
"""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
from prueba_accesible import FOCO  # noqa: E402
from prueba_interfaz import VENTANA, ConNavegador  # noqa: E402

MAX_TABS = 60          # mas que esto para llegar a algo, y nadie lo usaria con el teclado


class Teclado:
    """Las manos de quien no usa raton."""

    def __init__(self, prueba, g):
        self.t, self.g = prueba, g

    def foco(self):
        return self.g.p.evaluate(FOCO)

    def en(self, selector):
        return self.g.p.locator(selector).evaluate_all("es => es.includes(document.activeElement)")

    def ver(self, tras):
        f = self.foco()
        self.t.assertFalse(f["cuerpo"], f"el foco se perdio despues de {tras}")
        self.t.assertTrue(f["aLaVista"] and f["seVe"], f"no se ve donde esta el foco despues de {tras}: {f}")
        if self.g.p.locator(VENTANA).is_visible():
            self.t.assertTrue(f["enVentana"], f"el foco esta detras de la ventana despues de {tras}: {f}")
        return f

    def tecla(self, *teclas):
        for t in teclas:
            self.g.p.keyboard.press(t)
        self.g.quieta()
        return self.ver(" ".join(teclas))

    def ir(self, selector, tecla="Tab"):
        """Con Tab hasta `selector`. Al dar la vuelta sale un momento de la pagina, como en el navegador (con la PC cargada, dos teclas)."""
        paso, vueltas, afuera = [], 0, False
        for _ in range(MAX_TABS):
            if self.en(selector):
                return self
            self.g.p.keyboard.press(tecla)
            f = self.foco()
            if f["cuerpo"]:
                vueltas, afuera = vueltas + (not afuera), True
                self.t.assertLess(vueltas, 2, f"con Tab no se llega a {selector}: {paso}")
                continue
            afuera = False
            paso.append(self.ver(f"Tab ({selector})")["que"])
        self.t.fail(f"{selector} queda a mas de {MAX_TABS} teclas: {paso}")

    def usar(self, selector, tecla="Enter"):
        self.ir(selector)
        self.tecla(tecla)
        return self

    def escribir(self, selector, texto):
        self.ir(selector)
        self.g.p.keyboard.press("Control+a")
        self.g.p.keyboard.type(texto)
        self.g.quieta()
        return self

    def seccion(self, pag):
        return self.usar(f"#menu [data-pag={pag}]")


class PruebaSoloTeclado(ConNavegador):
    def abrir(self, **conf):
        panel = self.enterContext(Panel(**conf))
        g = self.enterContext(self.navegador.abrir(panel))
        return panel, g, Teclado(self, g)

    def pedido(self, panel):
        return panel.enviadas("/api/accion")[-1]

    def dice(self, g, texto):
        g.p.locator(".aviso.bien", has_text=texto).first.wait_for()
        self.assertEqual(g.problemas(), [])

    def test_1_crear_un_servidor(self):
        panel, g, t = self.abrir(servidor="sin crear", vacio=True)
        t.usar("[data-jugar=plugins]")
        t.escribir(".inst-ficha input", "Los primos").usar("#instEula", "Space").usar(".inst-pie .btn.grande")
        d = self.pedido(panel)
        self.assertEqual((d["tipo"], d["servidor"], d["motd"], d["eula"]), ("instalar_servidor", "paper", "Los primos", True))
        g.p.locator("[role=progressbar]").wait_for()
        t.ver("empezar a crear")
        panel.servidor = "prendido"
        g.p.evaluate("programar()")
        g.quieta()
        t.ver("terminar de crear")

    def test_2_prender_y_apagar(self):
        panel, g, t = self.abrir(servidor="apagado")
        t.usar(".hero [data-foco=prender-apagar]")
        self.assertEqual(self.pedido(panel)["accion"], "start")
        self.dice(g, "")
        g.p.locator(".hero [data-foco=prender-apagar]", has_text="Apagar").wait_for()
        t.ver("prender")          # el boton cambio a Apagar debajo del dedo
        t.usar(".hero [data-foco=prender-apagar]").tecla("Escape")
        self.assertEqual(self.pedido(panel)["accion"], "start")
        t.usar(".hero [data-foco=prender-apagar]").usar("#modal .botones .btn:last-child")
        self.assertEqual(self.pedido(panel)["accion"], "stop")

    def test_3_invitar_a_un_amigo(self):
        panel, g, t = self.abrir()
        g.p.context.grant_permissions(["clipboard-read", "clipboard-write"])
        t.usar("#btnInvitar").usar("#panelInvitar .btn:has-text('Copiar invitación')")
        self.assertIn("los-primos.gl.joinmc.link", g.p.evaluate("navigator.clipboard.readText()"))
        self.dice(g, "Invitación copiada")
        self.assertTrue(g.p.locator("#menu [data-pag=jugadores][aria-current=page]").is_visible())

    def test_4_lista_blanca(self):
        panel, g, t = self.abrir()
        t.seccion("jugadores").ir("#tab-conectados").tecla("ArrowRight")
        t.usar("#jp-lista .acciones .btn:last-child").escribir("#modal input[type=text]", "Beto_99").tecla("Enter")
        self.assertEqual(self.pedido(panel), {"tipo": "whitelist", "op": "add", "nombre": "Beto_99"})
        g.p.locator(".chip-jug", has_text="Beto_99").wait_for()
        t.usar("[aria-label='Quitar a Beto_99 de la lista blanca']").usar("#modal .botones .btn:last-child")
        self.assertEqual(self.pedido(panel)["op"], "remove")
        g.p.locator(".chip-jug", has_text="Beto_99").wait_for(state="detached")
        t.ver("quitar a alguien")

    def test_5_buscar_e_instalar_un_mod(self):
        panel, g, t = self.abrir()
        t.seccion("contenido").escribir("#pag-mods .buscador input", "ferrite").tecla("Enter")
        t.usar(".c-tienda .carta-acciones .btn")
        t.usar("#modal .opcion:nth-child(1)").usar("#modal .botones .btn:last-child")
        d = self.pedido(panel)
        self.assertEqual((d["tipo"], d["cuando"]), ("mod_instalar", "ahora"))
        t.ver("instalar un mod")
        self.assertEqual(g.problemas(), [])

    def test_6_hacer_un_respaldo(self):
        panel, g, t = self.abrir()
        antes = len(panel.respaldos)
        t.seccion("deshacer").usar("#pag-deshacer .barra-pag .btn")
        self.assertEqual((self.pedido(panel), len(panel.respaldos)), ({"tipo": "respaldo_ahora"}, antes + 1))
        self.dice(g, "Respaldo creado.")

    def test_7_restaurar_un_respaldo(self):
        panel, g, t = self.abrir()
        t.seccion("deshacer").usar("#pag-deshacer .fila-item .btn")
        t.escribir("#modal input", "restaurar").tecla("Escape")
        self.assertEqual(panel.enviadas("/api/accion"), [])
        t.usar("#pag-deshacer .fila-item .btn").escribir("#modal input", "RESTAURAR").usar("#modal .botones .btn:last-child")
        self.assertEqual(self.pedido(panel), {"tipo": "restaurar", "archivo": panel.respaldos[0]["archivo"]})
        self.dice(g, "Mundo restaurado.")

    def test_8_cambiar_un_ajuste(self):
        panel, g, t = self.abrir()
        t.seccion("ajustes").usar("#pag-ajustes .categoria[data-cat=juego]")
        t.escribir("#pag-reglas [aria-label='Máximo de jugadores']", "15").usar("#pag-reglas .pie-cat .btn:last-child")
        t.usar("#modal .botones .btn:last-child")
        d = self.pedido(panel)
        self.assertEqual((d["tipo"], d["cambios"], d["cuando"]), ("ajustes_servidor", {"max-players": "15"}, "ahora"))
        t.ver("guardar los ajustes")
        t.tecla("Escape")
        t.usar(".categoria[data-cat=memoria]").tecla("Escape")
        self.assertTrue(t.en(".categoria[data-cat=memoria]"), "al volver, el foco no esta en el grupo")


if __name__ == "__main__":
    unittest.main()
