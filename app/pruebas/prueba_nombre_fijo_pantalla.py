# revisar: 240 s por prueba
# revisar: 1 por proceso
"""La direccion de internet de la casa cambio: el aviso trae la nueva, y con un nombre fijo no vuelve a pasar."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

BANNER, VIEJA, NUEVA = "#bannerCambio", "203.0.113.5", "203.0.113.9"
COPIAR = "navigator.clipboard.writeText = t => { window.copiado = t; return Promise.resolve(); }"


class PruebaCambio(pi.ConNavegador):
    def revisar(self, g):
        g.p.evaluate("Paso.revisar()")
        g.quieta()

    def dirs(self, panel):
        return [d["direccion"] for d in panel.proyecto["direcciones"]]

    def test_con_otra_direccion_sale_el_aviso_con_la_correcta(self):
        with Panel(paso="abierto", casa_antes=VIEJA) as panel, self.navegador.abrir(panel) as g:
            g.p.locator(BANNER).wait_for()
            self.assertEqual(g.p.locator(BANNER + " .dir-valor").all_inner_texts(), [NUEVA])
            self.assertIn(NUEVA, self.dirs(panel))
            self.assertNotIn(VIEJA, self.dirs(panel))
            g.p.evaluate(COPIAR)
            g.tocar(BANNER + " .btn:has-text('Copiar')")
            self.assertEqual(g.p.evaluate("window.copiado"), NUEVA)
            self.revisar(g)
            self.assertEqual(g.p.locator(BANNER).count(), 1)                    # sigue hasta que se cierra
            g.tocar(BANNER + " .btn:has-text('Cerrar')")
            self.revisar(g)
            self.assertEqual(g.p.locator(BANNER).count(), 0)
            panel.casa = "203.0.113.77"
            self.revisar(g)
            self.assertEqual(g.p.locator(BANNER + " .dir-valor").all_inner_texts(), ["203.0.113.77"])
            self.assertEqual(g.problemas(), [])

    def test_la_escrita_a_mano_no_se_toca_pero_se_avisa(self):
        with Panel(vacio=True) as panel, self.navegador.abrir(panel) as g:
            panel.proyecto["direcciones"].append({"para": "Amigos", "direccion": NUEVA, "puerto": "25570", "nota": "mi router"})
            self.revisar(g)
            antes = [dict(d) for d in panel.proyecto["direcciones"]]
            panel.casa = "203.0.113.77"
            self.revisar(g)
            self.assertEqual(panel.proyecto["direcciones"], antes)
            self.assertEqual(g.p.locator(BANNER + " .dir-valor").all_inner_texts(), ["203.0.113.77:25570"])
            self.assertIn("a mano", g.p.locator(BANNER).inner_text())
            self.assertEqual(g.problemas(), [])

    def test_con_tunel_o_nombre_propio_no_hay_aviso(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:          # la suya es un nombre de playit
            self.revisar(g)
            panel.casa = "203.0.113.77"
            self.revisar(g)
            self.assertEqual(g.p.locator(BANNER).count(), 0)

    def test_quien_no_es_dueno_ve_la_nueva_pero_no_pone_el_nombre(self):
        with Panel(modo="agente", permiso="ayudante", paso="abierto", casa_antes=VIEJA) as panel, self.navegador.abrir(panel) as g:
            g.p.locator(BANNER).wait_for()
            self.assertEqual(g.p.locator(BANNER + " .btn:has-text('nombre fijo')").count(), 0)
            g.tocar(pi.INVITAR)
            g.p.locator("#otraCasa .camino.entera").wait_for()
            self.assertEqual(g.p.locator("#otraCasa .mas-detalles").count(), 0)

    def test_poner_el_nombre_fijo_desde_el_aviso_y_quitarlo(self):
        with Panel(paso="abierto", casa_antes=VIEJA) as panel, self.navegador.abrir(panel) as g:
            g.tocar(BANNER + " .btn:has-text('nombre fijo')")
            g.p.locator("#pasosFijo .fila-tunel").wait_for(state="visible")
            g.tocar("#pasosFijo .btn:has-text('Abrir DuckDNS')")
            guardar, campos = "#pasosFijo .fila-tunel .btn", g.p.locator("#pasosFijo input")
            g.tocar(guardar)
            g.p.locator("#pasosFijo .error-campo").wait_for()
            campos.nth(0).fill("primos.duckdns.org")
            campos.nth(1).fill("malo")
            g.tocar(guardar)
            self.assertEqual(g.p.locator("#pasosFijo").count(), 1)
            campos.nth(1).fill("un-codigo-largo")
            g.tocar(guardar)
            g.p.locator("#otraCasa .alerta:has-text('primos.duckdns.org')").wait_for()
            self.assertEqual([a for a in panel.enviadas("/api/accion") if a["tipo"] != "nombre_fijo"], [{"tipo": "abrir_nombre_fijo", "pagina": "duckdns"}])
            self.assertIn("primos.duckdns.org", self.dirs(panel))
            self.assertNotIn(NUEVA, self.dirs(panel))
            self.assertEqual(g.p.locator(BANNER).count(), 0)
            panel.casa = "203.0.113.77"                                          # cambia otra vez: los amigos no se enteran
            self.revisar(g)
            self.assertEqual(g.p.locator(BANNER).count(), 0)
            self.assertNotIn("un-codigo-largo", g.p.content() + g.p.evaluate("JSON.stringify(localStorage)"))
            g.tocar("#otraCasa .alerta .btn:has-text('Quitar')")
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#otraCasa .mas-detalles").wait_for()
            self.assertIn("203.0.113.77", self.dirs(panel))
            self.assertNotIn("primos.duckdns.org", self.dirs(panel))


if __name__ == "__main__":
    unittest.main()
