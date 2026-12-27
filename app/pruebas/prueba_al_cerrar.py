# revisar: 120 s por prueba
"""La X de la ventana, vista desde la pagina: la pregunta de la primera vez, sus interruptores en Ajustes y volver a donde estaba.
Quien decide es segundo_plano.py (prueba_segundo_plano): aqui BlockDeck es de mentira."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

CAJA = "[data-cat=cerrar]"
BOTON = "#modal .botones .btn"


class Base(pi.ConNavegador):
    def abrir(self, extra="", pasos=(), antes=None, **panel):
        p = self.enterContext(Panel(**panel))
        if antes:
            antes(p)
        p.url += extra
        g = self.enterContext(self.navegador.abrir(p))
        g.quieta()
        pi.andar(g, pasos)
        return p, g

    def pedidos(self, p, op):
        return [d for d in p.pedidos_x if d["op"] == op]

    def esperar(self, g, condicion):
        for _ in range(100):
            if condicion():
                return
            g.p.wait_for_timeout(50)
        self.fail("no paso")


class LaPregunta(Base):
    def test_seguir_junto_al_reloj_ofrece_los_avisos_y_dice_donde_estaba(self):
        p, g = self.abrir(pasos=pi.ajuste("cerrar"))
        p.avisa_pc = ["prendio"]
        pi.tocar_la_x(g)
        g.p.locator(BOTON, has_text="Seguir junto al reloj").click()
        self.esperar(g, lambda: self.pedidos(p, "elegir"))
        self.assertEqual([(d["x"], d["seccion"]) for d in self.pedidos(p, "elegir")], [("reloj", "ajustes/pc")])
        self.assertTrue(self.pedidos(p, "contesta"))
        self.assertEqual(p.avisa_pc, ["prendio", "quiere", "cayo"])

    def test_sin_la_casilla_no_se_cambian_los_avisos(self):
        p, g = self.abrir()
        pi.tocar_la_x(g)
        g.p.locator("#modal .chk input").uncheck()
        g.p.locator(BOTON, has_text="Seguir junto al reloj").click()
        self.esperar(g, lambda: self.pedidos(p, "elegir"))
        self.assertEqual(p.avisa_pc, [])

    def test_cerrar_del_todo(self):
        p, g = self.abrir()
        pi.tocar_la_x(g)
        g.p.locator(BOTON, has_text="Cerrar del todo").click()
        self.esperar(g, lambda: self.pedidos(p, "elegir"))
        self.assertEqual((self.pedidos(p, "elegir")[0]["x"], p.avisa_pc), ("cerrar", []))

    def test_con_los_avisos_ya_puestos_no_los_ofrece(self):
        p, g = self.abrir()
        p.avisa_pc = ["quiere", "cayo"]
        pi.tocar_la_x(g)
        g.p.locator(BOTON).first.wait_for()
        self.assertEqual(g.p.locator("#modal .chk").count(), 0)

    def test_escape_deja_la_ventana_y_la_x_vuelve_a_preguntar(self):
        p, g = self.abrir()
        for _ in range(2):
            pi.tocar_la_x(g)
            g.p.locator(BOTON).first.wait_for()
            pi.tocar_la_x(g)          # insistir no abre otra
            g.p.keyboard.press("Escape")
            g.p.locator("#cubiertaModal").wait_for(state="hidden")
        self.esperar(g, lambda: len(self.pedidos(p, "contesta")) >= 4)
        self.assertEqual((self.pedidos(p, "elegir"), len(self.pedidos(p, "contesta"))), ([], 4))

    def test_con_otra_ventana_abierta_la_cambia_por_la_pregunta(self):
        p, g = self.abrir()
        g.p.evaluate("() => { window.__dijo = 'nada'; confirmar('Borrar', 'Algo', true).then(v => { window.__dijo = v; }); }")
        pi.tocar_la_x(g)
        g.p.locator(BOTON, has_text="Seguir junto al reloj").wait_for()
        self.assertIsNone(g.p.evaluate("window.__dijo"))          # lo de antes quedo cancelado, no aceptado

    def test_si_otra_ventana_tapa_la_pregunta_la_x_sigue_sirviendo(self):
        """Antes se quedaba esperando una respuesta que ya no podia llegar, y BlockDeck no se podia cerrar."""
        _, g = self.abrir()
        pi.tocar_la_x(g)
        g.p.locator(BOTON, has_text="Seguir junto al reloj").wait_for()
        g.p.evaluate("() => { confirmar('Apagar', 'Algo', true); }")
        g.p.locator("#modal", has_text="Algo").wait_for()
        g.p.keyboard.press("Escape")
        pi.tocar_la_x(g)
        g.p.locator(BOTON, has_text="Seguir junto al reloj").wait_for()

    def test_por_ip_dice_que_los_avisos_duran_poco(self):
        _, g = self.abrir()
        for modo, sale in (("remoto", 1), ("windows", 0)):
            g.p.evaluate("m => { sesionInfo.modo = m; }", modo)
            pi.tocar_la_x(g)
            g.p.locator(BOTON).first.wait_for()
            self.assertEqual(g.p.locator("#modal", has_text="20 minutos después").count(), sale, modo)
            g.p.keyboard.press("Escape")
            g.p.locator("#cubiertaModal").wait_for(state="hidden")


class ApagarDesdeElIcono(Base):
    def test_si_no_se_entro_no_se_queda_para_otro_servidor(self):
        _, g = self.abrir()
        for pantalla in ("mostrarBienvenida", "mostrarLogin"):
            g.p.evaluate("p => { sessionStorage.setItem('alAbrirHacer', 'apagar'); ({ mostrarBienvenida, mostrarLogin })[p](''); }", pantalla)
            self.assertIsNone(g.p.evaluate("sessionStorage.getItem('alAbrirHacer')"), pantalla)


class EnAjustes(Base):
    def test_se_cambia_y_queda(self):
        p, g = self.abrir(pasos=pi.ajuste("cerrar"))
        self.assertEqual(g.p.locator(f"{CAJA} .segmento.activo").count(), 0)          # todavia no elige
        g.p.locator(f"{CAJA} .muted", has_text="la próxima vez que la cierres, BlockDeck te pregunta").wait_for()
        g.p.locator(f"{CAJA} .segmento", has_text="Seguir junto al reloj").click()
        self.esperar(g, lambda: p.reloj["x"] == "reloj")
        g.p.locator(f"{CAJA} .interruptor").click()
        self.esperar(g, lambda: p.reloj["inicio"])
        self.assertEqual(g.p.locator(f"{CAJA} .segmento.activo").inner_text(), "Seguir junto al reloj")
        self.assertTrue(g.p.locator(f"{CAJA} .interruptor").is_checked())

    def test_dice_si_windows_lo_tiene_apagado(self):
        _, g = self.abrir(antes=lambda p: (p.reloj.update(inicio=True, apagado_en_windows=True), setattr(p, "inicio_apagado", True)), pasos=pi.ajuste("cerrar"))
        for pieza in ("cerrar", "pc"):
            g.p.locator(f"[data-cat={pieza}] .alerta.AVISO", has_text="Windows lo tiene apagado").wait_for()

    def no_sale(self, **como):
        p, g = self.abrir(pasos=pi.ajuste("sesion"), **como)
        self.assertFalse(g.p.locator(CAJA).is_visible())
        self.assertEqual(p.pedidos_x, [])

    def test_en_linux_no_sale(self):
        self.no_sale(modo="local")

    def test_en_el_navegador_no_sale(self):
        self.no_sale(antes=lambda p: setattr(p, "sin_reloj", True))


class DesdeElIcono(Base):
    def servicios(self, p):
        return [d["accion"] for *_, ruta, d in p.llamadas if ruta == "/api/accion" and d.get("tipo") == "servicio"]

    def test_vuelve_a_donde_estaba(self):
        _, g = self.abrir("&p=contenido/mods")
        self.assertEqual(g.p.evaluate("seccionActual()"), "contenido/mods")
        g.p.reload()
        g.quieta()
        self.assertEqual(g.p.evaluate("seccionActual()"), "inicio")          # solo vale para esa vez

    def test_apagar_con_gente_pregunta(self):
        p, g = self.abrir("&h=apagar")
        g.p.locator("#modal", has_text="Los que estén jugando saldrán del servidor.").wait_for()
        self.assertEqual(self.servicios(p), [])
        g.p.locator(BOTON).last.click()
        self.esperar(g, lambda: self.servicios(p) == ["stop"])

    def test_con_pin_espera_a_que_se_escriba(self):
        p, g = self.abrir("&p=contenido/mods&h=prender", pin="1234", servidor="apagado")
        g.p.locator("#pantallaPin").wait_for()
        self.assertEqual(self.servicios(p), [])
        g.p.fill("#pinCampo", "1234")
        g.p.keyboard.press("Enter")
        self.esperar(g, lambda: self.servicios(p) == ["start"])
        self.assertEqual(g.p.evaluate("seccionActual()"), "contenido/mods")


if __name__ == "__main__":
    unittest.main()
