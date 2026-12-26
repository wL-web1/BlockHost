# revisar: 120 s por prueba
"""La version siempre a la vista y el actualizador de Ajustes > Acerca de: que dice en cada caso y que hace su unico boton."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

CAJA = "[data-cat=acerca] [data-act]"
BOTON = CAJA + " .btn"
CASOS = {  # actualizacion del Panel -> (estado, titulo, boton)
    None: ("aldia", "Tienes la versión más nueva", ["Buscar actualizaciones"]),
    "preguntar": ("nueva", "Hay una versión nueva: 1.4.0", ["Actualizar ahora"]),
    "descargando": ("bajando", "Descargando la 1.4.0", []),
    "lista": ("lista", "La 1.4.0 está lista", ["Actualizar ahora"]),
    "manual": ("manual", "Hay una versión nueva: 1.4.0", ["Descargar"]),
    "error": ("fallo", "No se pudo actualizar", ["Reintentar"]),
}


class Acerca(pi.ConNavegador):
    def abrir(self, **panel):
        p = self.enterContext(Panel(**panel))
        g = self.enterContext(self.navegador.abrir(p))
        return p, g

    def forzadas(self, p):
        return len([d for d in p.enviadas("/api/actualizacion") if d == {"forzar": "1"}])

    def en(self, g, estado):
        g.p.locator(f"[data-cat=acerca] [data-act={estado}]").wait_for(state="visible")

    def test_la_version_se_ve_siempre_al_pie_del_menu_y_lleva_a_acerca(self):
        p, g = self.abrir()
        for seccion in ("inicio", "consola", "ajustes"):
            g.p.evaluate(f"irA('{seccion}')")
            self.assertEqual(g.p.locator("#verApp").inner_text(), "v1.3.0")
        g.tocar("#verApp")
        self.en(g, "aldia")
        self.assertEqual(g.p.locator("#acercaVersion").inner_text(), "Versión 1.3.0")
        self.assertEqual(g.problemas(), [])

    def test_la_version_sale_aunque_no_se_pueda_buscar(self):
        p = self.enterContext(Panel())
        p.fallar("/api/actualizacion", 500, "No se pudo conectar")
        g = self.enterContext(self.navegador.abrir(p))
        g.esperados.add("/api/actualizacion")
        self.assertEqual(g.p.locator("#verApp").inner_text(), "v1.3.0")
        g.tocar("#verApp")
        self.en(g, "sinrevisar")
        g.tocar(BOTON)
        self.en(g, "sinred")
        self.assertEqual(g.p.locator(BOTON).all_inner_texts(), ["Buscar otra vez"])

    def test_la_version_sale_tambien_en_la_entrada(self):
        p, g = self.abrir(modo="entrada", guardados=("ip",))
        self.assertIn("1.3.0", g.p.locator("#verEntrada").inner_text())

    def test_cada_caso_dice_que_pasa_con_un_solo_boton(self):
        for caso, (estado, titulo, botones) in CASOS.items():
            with self.subTest(caso=caso), Panel(actualizacion=caso) as p, self.navegador.abrir(p) as g:
                self.assertEqual("hay-nueva" in g.p.locator("#verApp").get_attribute("class"), caso is not None)
                self.assertEqual(g.p.locator(".banner-act, .barra-sup [class*=act-]").count(), 0)          # nada tapa lo del servidor
                g.tocar("#verApp")
                self.en(g, estado)
                self.assertEqual(g.p.locator(CAJA + " .alerta-titulo").inner_text(), titulo)
                self.assertEqual([t.strip() for t in g.p.locator(BOTON).all_inner_texts()], botones)
                self.assertEqual(g.p.locator(".novedades li").count(), 2 if caso else 0)
                self.assertEqual(g.problemas(), [])

    def test_buscar_a_mano_pregunta_a_github_y_encuentra_la_nueva(self):
        p, g = self.abrir()
        g.tocar("#verApp")
        self.en(g, "aldia")
        p.actualizacion = "preguntar"
        antes = self.forzadas(p)
        g.tocar(BOTON)
        self.en(g, "nueva")
        self.assertEqual(self.forzadas(p), antes + 1)
        self.assertIn("hay-nueva", g.p.locator("#verApp").get_attribute("class"))

    def test_mientras_busca_lo_dice_y_no_se_puede_tocar_dos_veces(self):
        p, g = self.abrir()
        g.tocar("#verApp")
        g.p.evaluate("""() => { const real = window.fetch.bind(window);
          window.fetch = (u, ...a) => String(u).includes('forzar') ? new Promise(r => { window.__suelta = () => r(real(u, ...a)); }) : real(u, ...a); }""")
        g.p.locator(BOTON).click()
        self.en(g, "buscando")
        self.assertEqual(g.p.locator(BOTON).count(), 0)
        g.p.evaluate("window.__suelta()")
        self.en(g, "aldia")

    def test_actualizar_ahora_baja_con_barra_y_luego_se_instala_sola(self):
        p, g = self.abrir(actualizacion="preguntar")
        g.tocar("#verApp")
        g.tocar(BOTON)
        self.en(g, "bajando")
        self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "descargar_actualizacion"}])
        self.assertEqual(g.p.locator(CAJA + " [role=progressbar]").get_attribute("aria-valuenow"), "45")
        p.actualizacion = "lista"
        g.p.locator(".pantalla-actualizando").wait_for()
        self.assertEqual(p.enviadas("/api/accion")[-1], {"tipo": "reiniciar_actualizacion", "seccion": "ajustes/acerca"})

    def test_si_ya_se_fue_a_otra_pantalla_no_se_cierra_de_golpe(self):
        p, g = self.abrir(actualizacion="preguntar")
        g.tocar("#verApp")
        g.tocar(BOTON)
        self.en(g, "bajando")
        g.p.evaluate("irA('jugadores')")
        p.actualizacion = "lista"
        g.p.evaluate("async () => { while (Actualizacion.estado() !== 'lista') await new Promise(r => setTimeout(r, 50)); }")
        self.assertEqual(g.p.locator(".pantalla-actualizando").count(), 0)
        self.assertNotIn("reiniciar_actualizacion", [d["tipo"] for d in p.enviadas("/api/accion")])
        g.tocar("#verApp")
        self.en(g, "lista")

    def test_reintentar_vuelve_a_buscar_y_a_bajar(self):
        p, g = self.abrir(actualizacion="error")
        g.tocar("#verApp")
        antes = self.forzadas(p)
        p.actualizacion = "preguntar"
        g.tocar(BOTON)
        self.en(g, "bajando")
        self.assertEqual(self.forzadas(p), antes + 1)

    def test_un_intento_que_no_encontro_nada_no_reinicia_mas_tarde(self):
        """Reintentar sin que haya nada que bajar, y horas despues sale una version: se baja, pero no se cierra BlockDeck sin pedirlo."""
        p, g = self.abrir(actualizacion="error")
        g.tocar("#verApp")
        p.actualizacion = None
        g.tocar(BOTON)
        self.en(g, "aldia")
        p.actualizacion = "lista"
        g.p.evaluate("Actualizacion.revisar(false)")
        self.en(g, "lista")
        self.assertEqual(g.p.locator(".pantalla-actualizando").count(), 0)
        self.assertNotIn("reiniciar_actualizacion", [d["tipo"] for d in p.enviadas("/api/accion")])

    def test_las_novedades_salen_con_forma_y_nunca_como_html(self):
        p, g = self.abrir()
        t = g.p.evaluate("""() => { const n = novedades('**BlockDeck 9**\\n\\n## Nuevo\\n\\n- **Uno:** dos <img src=x onerror=alert(1)>\\n- [ver](https://x.y)\\n\\n## Cómo instalarla\\n\\n- baja el exe');
          return { texto: n.textContent, titulos: n.querySelectorAll('h4').length, puntos: n.querySelectorAll('li').length, negritas: n.querySelectorAll('b').length, raros: n.querySelectorAll('img, a').length }; }""")
        self.assertEqual((t["titulos"], t["puntos"], t["negritas"], t["raros"]), (1, 2, 2, 0))
        self.assertNotIn("instalarla", t["texto"])
        self.assertNotIn("**", t["texto"])


if __name__ == "__main__":
    unittest.main()
