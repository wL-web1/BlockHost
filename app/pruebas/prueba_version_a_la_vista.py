"""Fases 13, 14 y 15 del plan 2: cada tipo con su dibujo, las versiones como botones, y Fabric se actualiza sin ser experto."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pruebas.prueba_interfaz as pi  # noqa: E402
from pruebas.falso.panel import Panel  # noqa: E402

import mundos_mods as M  # noqa: E402

TIPOS = {"vanilla", "paper", "purpur", "fabric", "quilt", "forge", "neoforge"}
CAMBIAR = (*pi.ajuste("version"), "[data-cat=version] .ctl-boton", ".inst-ver.elegido")


class PruebaVersiones(pi.ConNavegador):
    def abrir(self, g, *pasos):
        for paso in pasos:
            g.tocar(paso)

    def test_cada_tipo_tiene_su_dibujo_y_todos_miden_igual(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.abrir(g, *CAMBIAR)
            dibujos = {b.get_attribute("data-tipo"): b.locator("svg.dibujo-tipo").bounding_box() for b in g.p.locator(".inst-tipo").all()}
            self.assertEqual(set(dibujos), TIPOS)
            self.assertEqual({(c["width"], c["height"]) for c in dibujos.values()}, {(48, 48)})
            formas = g.p.evaluate("Object.keys(TIPOS_DIBUJO).map(t => dibujoTipo(t).innerHTML)")
            self.assertEqual(len(set(formas)), len(TIPOS))
            sueltos = g.p.evaluate("Object.values(TIPOS_DIBUJO).flat().join('').split('').filter(c => c !== '.' && !COLOR_DIBUJO[c])")
            self.assertEqual(sueltos, [])
            self.assertEqual([r for r in panel.llamadas if r[1] == "/api/imagen"], [])      # no se piden a internet

    def test_la_lista_se_camina_con_flechas_y_marca_la_tuya(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.abrir(g, *CAMBIAR)
            suya = g.p.locator(".inst-ver", has_text="La que tienes")
            self.assertEqual(suya.count(), 1)
            self.assertEqual(g.p.locator(".inst-ver[tabindex='0']").count(), 1)
            elegida = g.p.locator(".inst-ver.elegido")
            antes = elegida.get_attribute("data-v")
            elegida.focus()
            g.p.keyboard.press("ArrowDown")
            otra = g.p.evaluate("document.activeElement.dataset.v")
            self.assertNotEqual(otra, antes)
            self.assertEqual(elegida.get_attribute("data-v"), antes)      # caminar no elige
            g.p.keyboard.press("Enter")
            g.p.locator(f".inst-ver.elegido[data-v='{otra}']").wait_for()
            g.p.keyboard.press("End")
            g.p.keyboard.press("ArrowDown")
            self.assertEqual(g.p.evaluate("document.activeElement.dataset.v"), g.p.locator(".inst-ver").last.get_attribute("data-v"))
            g.p.keyboard.press("Home")
            self.assertEqual(g.p.evaluate("document.activeElement.dataset.v"), g.p.locator(".inst-ver").first.get_attribute("data-v"))
            g.tocar("[data-tipo=paper]")
            g.p.locator(".inst-ver.elegido").wait_for()
            self.assertEqual(suya.count(), 0)          # la misma version en otro tipo no es la suya


class PruebaFabric(pi.ConNavegador):
    AVISO = "#pag-inicio .alerta.INFO"

    def pedidos(self, panel):
        return [d for _, ruta, d in panel.llamadas if ruta == "/api/accion" and d.get("tipo") == "loader_actualizar"]

    def test_inicio_avisa_y_se_actualiza_en_modo_simple(self):
        with Panel(fabric_viejo=True, servidor="apagado") as panel, self.navegador.abrir(panel, experto=False) as g:
            aviso = g.p.locator(self.AVISO, has_text="Fabric")
            aviso.wait_for()
            self.assertIn("simple", g.p.evaluate("document.body.className"))
            aviso.locator(".btn").first.click()
            for _ in range(40):
                if self.pedidos(panel):
                    break
                boton = g.p.locator("#modal .btn:not(.gris)")
                if boton.is_visible():
                    boton.click()
                g.p.wait_for_timeout(100)
            self.assertEqual([p["version"] for p in self.pedidos(panel)], ["0.16.14"])

    def test_ocultar_dura_hasta_que_salga_otro(self):
        with Panel(fabric_viejo=True) as panel, self.navegador.abrir(panel) as g:
            aviso = g.p.locator(self.AVISO, has_text="Fabric")
            aviso.wait_for()
            aviso.locator("[aria-label=Ocultar]").click()
            aviso.wait_for(state="detached")
            g.p.evaluate("Cargador.enInicio(PAGINAS.inicio.fabric)")
            self.assertEqual(aviso.count(), 0)
            g.p.evaluate("Cargador.d.ultima = '0.17.0'; Cargador.enInicio(PAGINAS.inicio.fabric)")
            aviso.wait_for()
            g.p.evaluate("localStorage.removeItem('fabricOculto')")      # la pestana se comparte con otras pruebas

    def test_no_avisa_a_quien_no_puede_ni_si_no_es_fabric(self):
        for casos in ({"fabric_viejo": False}, {"tipo": "paper", "fabric_viejo": True}, {"fabric_viejo": True, "modo": "agente", "permiso": "ayudante"}):
            with self.subTest(casos), Panel(**casos) as panel, self.navegador.abrir(panel) as g:
                g.p.evaluate("Cargador.enInicio(PAGINAS.inicio.fabric)")
                self.assertEqual(g.p.locator(self.AVISO, has_text="Fabric").count(), 0)

    def test_el_boton_esta_en_cambiar_la_version(self):
        with Panel(fabric_viejo=True) as panel, self.navegador.abrir(panel) as g:
            for paso in CAMBIAR:
                g.tocar(paso)
            g.p.locator(".version-ahora .btn").wait_for()
            self.assertEqual(g.problemas(), [])


class PruebaCargador(unittest.TestCase):
    def ver(self, tipo):
        salida = io.StringIO()
        lista = json.dumps([{"loader": {"version": "0.17.0-beta.1", "stable": False}}, {"loader": {"version": "0.16.14", "stable": True}}])
        with mock.patch.object(M, "TIPO", tipo), mock.patch.object(M, "version_loader", return_value="0.16.9"), \
                mock.patch.object(M, "_url", return_value=lista) as red, redirect_stdout(salida), self.assertRaises(SystemExit):
            M.loader()
        return json.loads(salida.getvalue()), red.call_count

    def test_avisa_solo_si_el_servidor_es_fabric(self):
        r, pedidas = self.ver("fabric")
        self.assertEqual((r["actual"], r["ultima"], r["desactualizado"], pedidas), ("0.16.9", "0.16.14", True, 1))
        r, pedidas = self.ver("paper")          # las librerias de cuando era Fabric siguen en la carpeta
        self.assertEqual((r["actual"], r["desactualizado"], pedidas), (None, False, 0))


if __name__ == "__main__":
    unittest.main()
