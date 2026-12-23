# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Fase 11: si nadie juega el cambio se aplica sin preguntar, con gente se pregunta una vez, y los trabajos largos dicen por donde van."""
import os, sys, threading, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

BUSCAR, INSTALAR = "#pag-mods .buscador .btn", ".c-tienda .carta-acciones .btn"
CONFIRMAR = "#modal .botones .btn:last-child"
VENTANA = "#cubiertaModal"


class PruebaPreguntas(pi.ConNavegador):
    def abrir(self, solo=True, **panel):
        p = Panel(**panel)
        self.addCleanup(p.cerrar)
        if solo:
            p.jugadores["conectados"] = []
        return p

    def instalar(self, g):
        for paso in (pi.menu("contenido"), BUSCAR, INSTALAR):
            g.tocar(paso)

    def test_sin_jugadores_un_mod_se_instala_en_dos_clics(self):
        for datos in ({}, {"solo": False, "servidor": "apagado"}):
            panel = self.abrir(**datos)
            with self.subTest(datos), self.navegador.abrir(panel) as g:
                g.tocar(pi.menu("contenido"))
                g.p.evaluate("() => { window.clics = 0; addEventListener('click', () => { window.clics++; }, true); }")
                g.tocar(BUSCAR)
                g.tocar(INSTALAR)
                self.assertFalse(g.p.locator(VENTANA).is_visible())
                self.assertEqual([(d["tipo"], d["slug"], d["cuando"]) for d in panel.enviadas("/api/accion")], [("mod_instalar", "ferrite-core", "ahora")])
                self.assertEqual(g.p.evaluate("window.clics"), 2)
                self.assertEqual(g.problemas(), [])

    def test_con_gente_una_sola_pregunta(self):
        panel = self.abrir(solo=False)
        with self.navegador.abrir(panel) as g:
            self.instalar(g)
            self.assertIn("¿Cuándo lo aplico?", g.p.locator("#modal").inner_text())
            self.assertEqual(panel.enviadas("/api/accion"), [])
            g.tocar("#modal .opcion:nth-child(2)")
            g.tocar(CONFIRMAR)
            self.assertFalse(g.p.locator(VENTANA).is_visible())
            self.assertEqual([d["cuando"] for d in panel.enviadas("/api/accion")], ["vacio"])

    def test_si_no_se_sabe_quien_juega_se_pregunta(self):
        panel = self.abrir()
        with self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("contenido"))
            g.tocar(BUSCAR)
            g.esperados.add("/api/estado")
            panel.fallar("/api/estado")
            g.tocar(INSTALAR)
            self.assertTrue(g.p.locator(VENTANA).is_visible())
            self.assertEqual(panel.enviadas("/api/accion"), [])

    def test_lo_que_puede_perder_datos_pregunta_siempre(self):
        panel = self.abrir()
        with self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("contenido"))
            g.tocar(".c-mod .interruptor")          # quitar un mod se lleva sus bloques del mundo
            self.assertIn("desaparecen del mundo", g.p.locator("#modal").inner_text())
            self.assertFalse(g.p.locator("#modal .opcion").count())          # nadie juega: no hay cuando que elegir
            self.assertEqual(panel.enviadas("/api/accion"), [])
            g.tocar(CONFIRMAR)
            self.assertEqual([(d["tipo"], d["cuando"]) for d in panel.enviadas("/api/accion")], [("mod_estado", "ahora")])
            g.tocar(pi.menu("deshacer"))
            g.tocar("#pag-deshacer .fila-item .btn")
            self.assertIn("RESTAURAR", g.p.locator("#modal").inner_text())
            self.assertEqual(len(panel.enviadas("/api/accion")), 1)

    def test_los_pendientes_y_reiniciar_solo_preguntan_si_hay_gente(self):
        for solo in (True, False):
            panel = self.abrir(solo, pendientes=pi.PENDIENTES)
            with self.subTest(solo=solo), self.navegador.abrir(panel) as g:
                g.tocar(".pend-caja .btn.mini:not(.gris)")
                self.assertEqual(g.p.locator(VENTANA).is_visible(), not solo)
                if not solo:
                    g.tocar(CONFIRMAR)
                self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "pendientes_aplicar"}])


class PruebaAvance(pi.ConNavegador):
    def esperar(self, g, texto):
        g.p.locator(".avance [role=progressbar]", has_text=texto).wait_for()

    def trabajar(self, empezar, primero, segundo):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("deshacer"))
            panel.pausa, panel.trabajo = threading.Event(), primero
            self.addCleanup(panel.pausa.set)
            empezar(g)
            self.esperar(g, f"{primero['pct']}%")
            self.assertEqual(g.p.locator(".avance-pasos .ahora").inner_text().split("\n")[-1], primero["pasos"][primero["paso"] - 1])
            panel.trabajo = segundo
            self.esperar(g, f"{segundo['pct']}%")
            self.assertEqual(g.p.locator(".avance-pasos .hecho").count(), segundo["paso"] - 1)
            self.assertEqual(g.p.locator(".avance [role=progressbar]").get_attribute("aria-valuenow"), str(segundo["pct"]))
            panel.pausa.set()
            g.p.locator(".avance").wait_for(state="detached")
            g.quieta()
            self.assertEqual(g.problemas(), [])
            return panel.enviadas("/api/accion")

    def test_respaldar_muestra_lo_que_dice_el_programa(self):
        pasos = ["Guardar el mundo", "Copiar el servidor", "Comprobar el respaldo"]
        enviadas = self.trabajar(lambda g: g.p.locator("#pag-deshacer .barra-pag .btn", has_text="Crear respaldo").click(),
                                 {"pasos": pasos, "paso": 2, "pct": 37}, {"pasos": pasos, "paso": 3, "pct": 64})
        self.assertEqual(enviadas, [{"tipo": "respaldo_ahora"}])

    def test_restaurar_tambien(self):
        def restaurar(g):
            g.p.locator("#pag-deshacer .fila-item .btn").first.click()
            g.p.locator("#modal input").fill("RESTAURAR")
            g.p.locator(CONFIRMAR).click()
        pasos = ["Revisar el respaldo", "Sacar el mundo del respaldo", "Apagar el servidor", "Cambiar el mundo", "Prender el servidor"]
        enviadas = self.trabajar(restaurar, {"pasos": pasos, "paso": 1, "pct": 12}, {"pasos": pasos, "paso": 2, "pct": 88})
        self.assertEqual([d["tipo"] for d in enviadas], ["restaurar"])

    def test_sin_medida_no_hay_barra(self):
        pasos = ["Apagar el servidor", "Hacer los cambios", "Prender el servidor"]
        with Panel(trabajo={"pasos": pasos, "paso": 3, "pct": None}) as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("deshacer"))
            pi.RESPALDANDO(g)
            self.assertEqual((g.p.locator(".avance [role=progressbar]").count(), g.p.locator(".avance-pasos .ahora").inner_text().split("\n")[-1]), (0, pasos[2]))

    def test_una_pc_con_un_blockhost_anterior_solo_muestra_el_titulo(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.esperados.add("/api/avance")
            panel.fallar("/api/avance", 404, "no encontrado")
            g.tocar(pi.menu("deshacer"))
            g.tocar("#pag-deshacer .barra-pag .btn:last-child")
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "respaldo_ahora"}])
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
