# revisar: 180 s por prueba
"""Inicio en una sola vista: el estado con su boton grande, la direccion para copiar, tres datos y dos botones rapidos."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

INICIO = "#pag-inicio"
SIN_PASOS = "localStorage.setItem(Guia.clave('guiaPasosOcultos'), '1'); Guia.firma = null; Guia.pintar(PAGINAS.inicio)"
SIN_AVISOS = "(async () => { const i = PAGINAS.inicio; i.d = await api('/api/diagnostico'); for (const p of i.visibles()) i.ocultar(p); i.pintarDiag(); })()"
SOBRA = "() => { const c = document.querySelector('.contenido'); return c.scrollHeight - c.clientHeight; }"
MINERAL = {"prendido": "linea", "durmiendo": "durmiendo", "apagado": "apagado", "caido": "caido"}


class PruebaUnaVista(pi.ConNavegador):
    def test_cabe_sin_bajar(self):
        for idioma in ("es", "en", "pt"):
            for servidor in ("prendido", "durmiendo"):
                with self.subTest(idioma=idioma, servidor=servidor), Panel(servidor=servidor) as p, self.navegador.abrir(p, idioma=idioma, tamano=(1280, 800)) as g:
                    g.p.evaluate(SIN_PASOS)
                    g.p.evaluate(SIN_AVISOS)          # un aviso si puede empujar lo de abajo
                    g.p.locator(INICIO + " [data-pieza='inicio/respaldar']").wait_for()
                    self.assertLessEqual(g.p.evaluate(SOBRA), 0)
                    self.assertEqual(g.problemas(), [])

    def test_el_orden_es_el_de_la_maqueta(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            y = [g.p.locator(INICIO + " " + s).first.bounding_box()["y"] for s in (".srv-estado", ".tarjeta-entrar .lista-dirs", ".entran", ".stat", "[data-pieza='inicio/respaldar']")]
            self.assertEqual(y, sorted(y))
            self.assertEqual(g.p.locator(INICIO + " .stat-cab").all_inner_texts(), ["Jugadores", "Memoria", "Rendimiento"])
            self.assertEqual(g.p.locator(INICIO + " .inicio-tarjetas > .ctl-boton b").all_inner_texts(), ["Respaldar ahora", "Consola"])
            g.p.evaluate("Gustos.poner({ comoEntrar: 'grande' })")
            for boton in (".btn-gigante", ".hero-acciones .btn.gris", ".copiar-ip"):          # todos de la misma altura
                self.assertEqual(g.p.locator(boton).first.bounding_box()["height"], 40, boton)

    def test_el_mineral_dice_el_estado_y_el_logo_no_cambia(self):
        for servidor, mineral in MINERAL.items():
            with self.subTest(servidor), Panel(servidor=servidor) as p, self.navegador.abrir(p) as g:
                self.assertEqual(g.p.locator(".mineral").count(), 1)          # solo ahi: la identidad es el logo
                self.assertEqual(g.p.locator(".hero .mineral").get_attribute("data-estado"), mineral)
                self.assertEqual(g.p.locator(".riel-logo").get_attribute("src"), "/icono.png")
                self.assertTrue(g.p.locator(".riel-logo").is_visible())

    def test_cada_medida_lleva_su_grafica(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            pi.como_antes(g)
            g.p.evaluate("PAGINAS.inicio.cargar()")
            g.quieta()
            self.assertEqual(g.p.locator(INICIO + " .stat").count(), 4)
            for i in range(3):
                barras = g.p.locator(f"{INICIO} .stat >> nth={i}").locator("rect")
                self.assertGreaterEqual(barras.count(), 2)
                self.assertEqual(g.p.locator(f"{INICIO} .stat >> nth={i}").locator("rect.ya").count(), 1)
            self.assertEqual(g.p.locator(INICIO + " .stat .barra-p:visible").count(), 1)          # el disco casi no cambia: una barra

    def test_si_se_cayo_lo_primero_es_arreglarlo(self):
        with Panel(servidor="caido") as p, self.navegador.abrir(p) as g:
            g.p.locator(INICIO + " .diag.grave").wait_for()
            self.assertEqual(g.p.locator(".tarjeta-entrar:visible").count(), 0)
            self.assertLess(g.p.locator(INICIO + " .diag").bounding_box()["y"], g.p.locator(INICIO + " .stat").first.bounding_box()["y"])

    def test_sin_conexion_ofrece_reintentar_y_prender_la_pc(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            g.esperados.add("/api/estado")
            p.fallar("/api/estado", 502, "sin conexion")
            g.p.evaluate("PAGINAS.inicio.cargar().catch(() => {})")
            g.p.locator(".hero", has_text="no contesta desde").wait_for()
            self.assertEqual([t.strip() for t in g.p.locator(".hero-acciones .btn").all_inner_texts()], ["Reintentar", "Prender la PC"])
            self.assertEqual(g.p.locator(".hero .mineral").get_attribute("data-estado"), "sinconexion")
            self.assertTrue(g.p.locator(INICIO + " .ctl-boton.pide-respaldos").is_disabled())
            self.assertEqual(g.problemas(), [])
            p.sanar("/api/estado")
            g.tocar(".hero-acciones .btn:has-text('Reintentar')")
            g.p.locator(".srv-estado", has_text="Prendido").wait_for()
            self.assertFalse(g.p.locator(INICIO + " .ctl-boton.pide-respaldos").is_disabled())


if __name__ == "__main__":
    unittest.main()
