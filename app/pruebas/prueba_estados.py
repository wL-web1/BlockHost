# revisar: 120 s por prueba
"""Inicio dice la verdad: "Se cayó" no es "Apagado", y sin conexión no queda ningún número de antes."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

HERO = "#pag-inicio .hero"
LEER = "PAGINAS.inicio.cargar().catch(() => {})"


class PruebaEstados(pi.ConNavegador):
    def pastillas(self, g):
        return [g.p.locator(HERO + " .srv-estado").inner_text(), g.p.locator("#estadoSrv").text_content()]

    def test_se_cayo_no_es_apagado(self):
        for servidor, texto, prender in (("apagado", "Apagado", "Prender"), ("caido", "Se cayó", "Prender de todos modos")):
            with self.subTest(servidor), Panel(servidor=servidor) as p, self.navegador.abrir(p) as g:
                self.assertEqual(self.pastillas(g), [texto, texto])
                self.assertEqual(g.p.locator(HERO + " [data-foco=prender-apagar]").inner_text().strip(), prender)
                # apagarlo es normal; que se caiga, no
                self.assertEqual(g.p.locator("#estadoSrv .pill.critico").count(), 1 if servidor == "caido" else 0)
                self.assertEqual("Se cerró solo" in g.p.locator(HERO).inner_text(), servidor == "caido")
                self.assertEqual(g.problemas(), [])

    def test_si_vuelve_a_prenderse_solo_lo_dice(self):
        with Panel(modo="remoto", servidor="caido") as p, self.navegador.abrir(p) as g:
            p.volviendo = True
            g.p.evaluate(LEER)
            g.p.locator(HERO, has_text="lo está prendiendo otra vez").wait_for()
            self.assertEqual(self.pastillas(g), ["Se cayó", "Se cayó"])

    def test_sin_conexion_no_queda_ningun_numero(self):
        for modo in ("remoto", "agente"):
            with self.subTest(modo), Panel(modo=modo) as p, self.navegador.abrir(p) as g:
                pi.como_antes(g)
                self.assertIn("23%", g.p.locator("#pag-inicio").inner_text())
                g.p.locator("#jugandoAhora .chip-jug").first.wait_for()
                g.esperados.add("/api/estado")
                p.fallar("/api/estado", 502, "sin conexion")
                g.p.evaluate(LEER)
                g.p.locator(HERO + " .srv-estado", has_text="Sin conexión").wait_for()
                self.assertEqual(self.pastillas(g), ["Sin conexión", "Sin conexión"])
                self.assertEqual(g.p.locator("#pag-inicio .stat-valor").all_inner_texts(), ["—"] * 4)
                self.assertNotIn("%", g.p.locator("#pag-inicio .inicio-tarjetas").inner_text())
                self.assertEqual(g.p.locator("#jugandoAhora .chip-jug").count(), 0)
                self.assertNotIn("/ 10", g.p.locator(HERO).inner_text())
                self.assertEqual(g.p.locator(HERO + " [data-foco=prender-apagar], #accionSrv .btn").count(), 0)
                self.assertGreater(g.p.locator("#pag-inicio .fila-dir").count(), 0)          # las direcciones no dependen de esa PC
                # algo que termina tarde no vuelve a pintar lo de antes
                g.p.evaluate("PAGINAS.inicio.instHora = 0; PAGINAS.inicio.despHora = 0; PAGINAS.inicio.datosGuia()")
                g.quieta()
                self.assertEqual(self.pastillas(g), ["Sin conexión", "Sin conexión"])
                self.assertEqual(g.problemas(), [])
                p.sanar("/api/estado")
                g.p.evaluate(LEER)
                g.p.locator(HERO + " .srv-estado", has_text="Prendido").wait_for()
                self.assertIn("23%", g.p.locator("#pag-inicio .inicio-tarjetas").inner_text())

    def test_en_memoria_y_rendimiento_tampoco(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            pi.andar(g, pi.ajuste("rendimiento"))
            g.p.locator("#pag-rendimiento tbody tr").first.wait_for()
            g.esperados.update(("/api/estado", "/api/procesos"))
            for ruta in ("/api/estado", "/api/procesos"):
                p.fallar(ruta, 502, "sin conexion")
            g.p.evaluate("PAGINAS.rendimiento.estHora = 0; PAGINAS.rendimiento.cargar().catch(() => {})")
            g.p.locator("#pag-rendimiento .stat-valor", has_text="—").nth(3).wait_for()
            self.assertEqual(g.p.locator("#pag-rendimiento tbody tr").count(), 0)
            self.assertNotRegex(g.p.locator("#pag-rendimiento").inner_text(), r"\d (MB|GB)|\d%")


if __name__ == "__main__":
    unittest.main()
