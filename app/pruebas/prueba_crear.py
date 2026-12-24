# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Crear un servidor por lo que quieres jugar: pocos clics, nada elegido en silencio y solo lo que existe de verdad."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import MC, VERSIONES, Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

NUEVO = {"servidor": "sin crear", "vacio": True}
CREAR = ".inst-pie .btn.grande"
JUGAR = {"normal": ["vanilla"], "plugins": ["paper", "purpur"], "mods": ["fabric", "quilt", "forge", "neoforge"]}


def jugar(que):
    return f".inst-tarjeta[data-jugar={que}]"


class PruebaCrear(pi.ConNavegador):
    def pedido(self, panel):
        return [x for x in panel.enviadas("/api/accion") if x["tipo"] == "instalar_servidor"]

    def abrir_mas(self, g, titulo):
        g.tocar(f"#pag-instalar summary:has-text('{titulo}')")

    def test_el_primer_servidor_en_windows_sale_en_cuatro_clics(self):
        for que, tipos in JUGAR.items():
            clics = ("#bvEstaPC", jugar(que), "#instEula", CREAR)
            self.assertLessEqual(len(clics), 4)
            with self.subTest(que=que), Panel(modo="entrada", **NUEVO) as p, self.navegador.abrir(p) as g:
                pi.andar(g, clics)
                pedido, = self.pedido(p)
                self.assertEqual((pedido["servidor"], pedido["version"], pedido["eula"]), (tipos[0], VERSIONES[tipos[0]][0], True))
                g.p.locator(".barra-instalar").wait_for()
                self.assertEqual(g.problemas(), [])

    def test_se_pregunta_que_quieres_jugar(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            self.assertEqual(g.p.locator(".inst-tarjeta").evaluate_all("x => x.map(e => e.dataset.jugar)"), [*JUGAR, "modpack"])

    def test_un_modpack_de_modrinth(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            pi.andar(g, (jugar("modpack"), ".c-tienda .btn >> nth=0", "#instEula"))
            self.assertIn("Cobblemon Official", g.p.locator(".inst-resumen").inner_text())
            self.abrir_mas(g, "Cambiar la versión")
            g.p.locator("[aria-label='Versión del modpack']").select_option("VERS0001")
            self.assertIn("1.20.1", g.p.locator(".inst-resumen").inner_text())
            g.tocar(CREAR)
            pedido, = self.pedido(p)
            self.assertEqual((pedido["servidor"], pedido["version"], pedido["modpack"]), ("fabric", "1.20.1", {"version": "VERS0001", "slug": "cobblemon-fabric"}))
            self.assertEqual(g.problemas(), [])

    def test_un_modpack_de_un_archivo(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            g.tocar(jugar("modpack"))
            g.p.locator("input[type=file][accept='.mrpack']").set_input_files({"name": "aldea.mrpack", "mimeType": "application/octet-stream", "buffer": b"PK de mentira"})
            g.p.locator(".inst-pack", has_text="Aldea de Ana").wait_for()
            self.assertEqual(p.enviadas("/api/modpack/archivo"), [{"bytes": 13}])
            self.assertIn("Otros 12 son solo para quien juega", g.p.locator(".inst-resumen").inner_text())
            pi.andar(g, ("#instEula", CREAR))
            pedido, = self.pedido(p)
            self.assertEqual((pedido["servidor"], pedido["modpack"]), ("neoforge", {"archivo": True}))

    def test_un_archivo_que_no_sirve_lo_dice(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            p.fallar("/api/modpack/archivo", 400, "Ese archivo no es un modpack de Modrinth (.mrpack).")
            g.esperados.add("/api/modpack/archivo")
            g.tocar(jugar("modpack"))
            g.p.locator("input[type=file][accept='.mrpack']").set_input_files({"name": "x.mrpack", "mimeType": "application/octet-stream", "buffer": b"x"})
            g.p.locator(".alerta.AVISO", has_text="Ese archivo no sirve").wait_for()

    def test_atras_vuelve_a_elegir_el_modpack(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            pi.andar(g, (jugar("modpack"), ".c-tienda .btn >> nth=0", ".inst-pie .btn:has-text('Atrás')"))
            g.p.locator(".c-tienda").first.wait_for()
            g.tocar(".inst-pie .btn:has-text('Atrás')")
            g.p.locator(".inst-jugar").wait_for()

    def test_la_primera_pantalla_tambien_tiene_atras(self):
        atras = ".inst-pie .btn:has-text('Atrás')"
        with Panel() as p, self.navegador.abrir(p) as g:      # desde Ajustes, en una PC que solo sabe tener uno
            pi.pc_de_uno_solo(g)
            g.p.evaluate("irA('ajustes/version')")
            g.p.locator(".btn-grande:visible, button:visible", has_text="Crear otro servidor").first.click()
            pi.andar(g, (jugar("normal"), atras, atras))
            self.assertEqual(g.p.evaluate("seccionActual()"), "ajustes/version")
            self.assertEqual(p.enviadas("/api/accion"), [])
            self.assertEqual(g.problemas(), [])
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:      # el primero: no hay otro al que volver
            g.tocar(atras)
            g.p.locator(".sin-servidor").wait_for()
            self.assertEqual(p.enviadas("/api/accion"), [])
            self.assertEqual(g.problemas(), [])

    def test_la_licencia_nunca_se_acepta_sola(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            g.tocar(jugar("normal"))
            self.assertFalse(g.p.locator("#instEula").is_checked())
            self.assertTrue(g.p.locator(CREAR).is_disabled())
            g.tocar("#instEula")
            self.assertTrue(g.p.locator(CREAR).is_enabled())
            g.tocar("#instEula")
            self.assertTrue(g.p.locator(CREAR).is_disabled())
            self.assertEqual(self.pedido(p), [])

    def test_solo_se_ofrecen_versiones_que_existen_para_cada_programa(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            for que, tipos in JUGAR.items():
                g.tocar(jugar(que))
                self.abrir_mas(g, "Cambiar la versión")
                self.assertEqual(g.p.locator(".inst-tipo").evaluate_all("x => x.map(e => e.dataset.tipo)"), tipos if len(tipos) > 1 else [])
                for tipo in tipos:
                    if len(tipos) > 1:
                        g.tocar(f".inst-tipo[data-tipo={tipo}]")
                    self.assertEqual(g.p.locator(".inst-ver").evaluate_all("x => x.map(e => e.dataset.v)"), VERSIONES[tipo], tipo)
                    self.assertEqual(g.p.locator(".inst-resumen b").inner_text(), f"Minecraft {VERSIONES[tipo][0]}", tipo)
                g.tocar(".inst-pie .btn:has-text('Atrás')")
            # la que eligio la persona se queda solo si el otro programa la tiene
            g.tocar(jugar("mods"))
            self.abrir_mas(g, "Cambiar la versión")
            for tipo, elegir, queda in (("fabric", "1.20.4", "1.20.4"), ("quilt", None, "1.20.4"), ("fabric", "1.12.2", "1.12.2"), ("neoforge", None, VERSIONES["neoforge"][0])):
                if g.p.locator(f".inst-tipo[data-tipo={tipo}].elegido").count() == 0:
                    g.tocar(f".inst-tipo[data-tipo={tipo}]")
                if elegir:
                    g.tocar(f".inst-ver[data-v='{elegir}']")
                self.assertEqual(g.p.locator(".inst-resumen b").inner_text(), f"Minecraft {queda}", tipo)
            g.tocar("#instEula")
            g.tocar(CREAR)
            pedido, = self.pedido(p)
            self.assertEqual((pedido["servidor"], pedido["version"], pedido["loader"]), ("neoforge", VERSIONES["neoforge"][0], "0.16.9"))
            self.assertEqual(g.problemas(), [])

    def test_si_la_version_no_se_puede_usar_no_deja_crear(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            p.fallar("/api/instalar/detalle", 500, "HTTP 404")
            g.esperados.add("/api/instalar/detalle")
            pi.andar(g, (jugar("mods"), "#instEula"))
            g.p.locator(".inst-resumen .btn", has_text="Reintentar").wait_for()
            self.assertTrue(g.p.locator(CREAR).is_disabled())
            p.sanar("/api/instalar/detalle")
            g.tocar(".inst-resumen .btn")
            self.assertTrue(g.p.locator(CREAR).is_enabled())

    def test_lo_que_se_cambia_en_mas_opciones_llega(self):
        with Panel(**NUEVO) as p, self.navegador.abrir(p) as g:
            pi.andar(g, (jugar("plugins"), (".inst-ficha input", "La cueva"), "#instEula"))
            self.abrir_mas(g, "Más opciones")
            pi.andar(g, (("[aria-label='Máximo de jugadores']", "500"),))
            self.assertIn("de 1 a 100", g.p.locator(".inst-error").inner_text())
            self.assertTrue(g.p.locator(CREAR).is_disabled())
            pi.andar(g, (("[aria-label='Máximo de jugadores']", "8"), CREAR))
            pedido, = self.pedido(p)
            self.assertEqual((pedido["motd"], pedido["max_jugadores"], pedido["loader"]), ("La cueva", 8, "232"))

    def test_si_ya_hay_uno_se_pregunta_antes_de_guardarlo_aparte(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, (*pi.ajuste("version"), pi.pc_de_uno_solo, "[data-cat=version] .ctl-boton:nth-child(2)", jugar("normal"), "#instEula"))
            self.assertTrue(g.p.locator(CREAR).is_disabled())
            pi.andar(g, ("#instReemplazar", CREAR))
            self.assertTrue(self.pedido(p)[0]["reemplazar"])
            self.assertEqual(VERSIONES["vanilla"][0], MC)


if __name__ == "__main__":
    unittest.main()
