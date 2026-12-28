# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Fase 37 en la pantalla: el orden de Inicio se guarda, tu boton manda lo que dice y los avisos se eligen y se prueban."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import BOTONES, ajuste  # noqa: E402

CREAR = "[data-cat=botones] .btn:has-text('Crear un botón')"
FILA = "[data-zona=inicio] [data-id=%s]"
GUARDAR = "#modal .botones .btn:last-child"


class PruebaOrden(pi.ConNavegador):
    PUESTAS = "[...Tarjetas.caja.children].map(e => e.dataset.pieza.split('/')[1])"
    PRIMERO = ["entrar", "gente", "ram", "ritmo", "respaldar"]

    def test_el_orden_y_lo_escondido_se_guardan(self):
        with Panel(botones=BOTONES) as panel, self.navegador.abrir(panel) as g:
            puestas = lambda: g.p.evaluate(self.PUESTAS)
            self.assertEqual(puestas(), [*self.PRIMERO, "ir-consola", "botones", "pasos"])
            g.p.evaluate("irA('ajustes/tarjetas')")
            g.tocar(FILA % "botones" + " .nombre")
            for _ in range(6):
                g.tocar(FILA % "botones" + " .arriba")
            self.assertTrue(g.p.locator(FILA % "botones" + " .arriba").is_disabled())
            self.assertEqual(g.p.evaluate("document.activeElement.closest('li').dataset.id"), "botones")          # el foco no se pierde
            g.tocar(FILA % "ir-consola" + " .nombre")
            g.tocar(FILA % "ir-consola" + " .btn:has-text('Quitar')")
            self.assertEqual(puestas(), ["botones", *self.PRIMERO, "pasos"])
            g.tocar("[data-cat=tarjetas] .btn:has-text('Ver Inicio')")
            self.assertEqual(g.p.evaluate("actual"), "inicio")
            with g.p.expect_navigation():
                g.p.reload()
            g.p.locator(".botones-propios").wait_for()
            self.assertEqual(puestas(), ["botones", *self.PRIMERO, "pasos"])
            alto = [g.p.locator(s).bounding_box()["y"] for s in (".hero", ".botones-propios", ".tarjeta-entrar .lista-dirs")]
            self.assertEqual(alto, sorted(alto))
            g.p.evaluate("irA('ajustes/tarjetas')")
            g.tocar("[data-cat=tarjetas] .pie-cat .btn:first-child")
            self.assertEqual(puestas(), [*self.PRIMERO, "ir-consola", "botones", "pasos"])
            self.assertEqual(g.problemas(), [])

    def test_inicio_solo_tiene_lo_que_se_usa(self):
        """Editar Inicio va en Ajustes: aqui no queda ni un boton para ordenar, agregar, ocultar o crear."""
        with Panel(botones=BOTONES) as panel, self.navegador.abrir(panel) as g:
            g.quieta()
            dentro = g.p.locator("#pag-inicio")
            for texto in ("Agregar tarjeta", "Ordenar Inicio", "Crear un botón", "Cambiar"):
                self.assertEqual(dentro.locator(f".btn:text-is('{texto}')").count(), 0, texto)
            self.assertEqual(dentro.locator("[data-ocultar]").count(), 0)
            self.assertTrue(g.p.locator("#btnInvitar").is_visible())
            self.assertFalse(dentro.locator(".tarjeta-entrar .btn:has-text('Editar')").is_visible())          # guardado con las demas direcciones
            g.tocar(".tarjeta-entrar summary")
            self.assertTrue(dentro.locator(".tarjeta-entrar .btn:has-text('Editar')").is_visible())

    def test_sin_tarjetas_se_dice_donde_elegirlas(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.assertFalse(g.p.locator(".inicio-solo").is_visible())
            g.p.evaluate("Piezas.poner('inicio', [])")
            g.tocar(".inicio-solo .btn")
            self.assertTrue(g.p.locator("[data-cat=tarjetas]").is_visible())
            self.assertEqual(g.problemas(), [])

    def test_primeros_pasos_ocultos_se_vuelven_a_poner(self):
        with Panel(vacio=True) as panel, self.navegador.abrir(panel) as g:
            g.tocar(".pasos-pie .btn")
            g.p.evaluate("irA('ajustes/tarjetas')")
            self.assertEqual(g.p.locator(FILA % "pasos").count(), 0)
            g.tocar("[data-agregar=inicio]")
            g.tocar("[data-pieza-nueva=pasos]")
            g.tocar("#modal .botones .btn")
            self.assertEqual(g.p.locator(FILA % "pasos").count(), 1)
            g.p.evaluate("irA('inicio')")
            g.p.locator(".pasos").wait_for()

    def test_la_vista_previa_ensena_lo_que_va_quedando(self):
        with Panel(botones=BOTONES) as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("irA('ajustes/tarjetas')")
            previa = g.p.frame_locator("[data-cat=tarjetas] iframe")
            previa.locator(".hero").wait_for()
            self.assertEqual(previa.locator(".tarjeta-entrar .lista-dirs").count(), 1)
            self.assertEqual(previa.locator("script").count(), 0)
            g.tocar(FILA % "entrar" + " .nombre")
            g.tocar(FILA % "entrar" + " .btn:has-text('Quitar')")
            g.quieta()
            self.assertEqual(previa.locator(".tarjeta-entrar .lista-dirs").count(), 0)
            antes = previa.locator("body").evaluate("b => getComputedStyle(b).backgroundColor")
            g.p.evaluate("aplicarTema('claro')")
            g.quieta()
            self.assertNotEqual(previa.locator("body").evaluate("b => getComputedStyle(b).backgroundColor"), antes)
            g.tocar("#tab-gusto-barras")
            self.assertTrue(g.p.locator("[data-cat=barras]").is_visible())
            self.assertFalse(g.p.locator("[data-cat=tarjetas]").is_visible())
            self.assertEqual(g.problemas(), [])

    def test_una_tarjeta_sola_ocupa_el_renglon(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            pi.como_antes(g)
            ancho = lambda: g.p.locator(".inicio-tarjetas > .tarjeta-entrar").bounding_box()["width"]
            todo = g.p.locator(".inicio-tarjetas").bounding_box()["width"]
            self.assertLess(ancho(), todo * .7)
            g.p.evaluate("Piezas.quitar('inicio', 'jugando')")
            self.assertAlmostEqual(ancho(), todo, delta=1)


class PruebaBotones(pi.ConNavegador):
    def test_crear_tocar_cambiar_y_borrar(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(g.p.locator(".botones-propios").count(), 0)
            g.p.evaluate("irA('ajustes/botones')")
            g.tocar(CREAR)
            g.escribir("#modal .campo:nth-child(1) input", "Hacer de día")
            g.escribir("#modal .campo:nth-child(2) input", "time set day")
            g.tocar(GUARDAR)
            g.p.evaluate("irA('inicio')")
            g.tocar(".botones-propios .btn")
            self.assertEqual(panel.enviadas("/api/accion"), [
                {"tipo": "botones_guardar", "botones": [{"nombre": "Hacer de día", "comando": "time set day", "confirmar": False, "ayudante": False}]},
                {"tipo": "boton", "id": "00000010"}])
            g.p.locator(".aviso.bien", has_text="[time set day]").wait_for()          # lo que contesto el servidor
            g.p.evaluate("irA('ajustes/botones')")
            g.tocar("[data-cat=botones] [aria-label='Cambiar el botón']")
            g.escribir("#modal .campo:nth-child(2) input", "time set noon")
            g.tocar("#modal .interruptor >> nth=0")
            g.tocar(GUARDAR)
            self.assertEqual((panel.botones[0]["comando"], panel.botones[0]["confirmar"]), ("time set noon", True))
            g.p.evaluate("irA('inicio')")
            g.tocar(".botones-propios .btn")
            self.assertIn("time set noon", g.p.locator("#modal").inner_text())
            g.tocar("#modal .botones .btn:first-child")
            self.assertEqual(sum(d["tipo"] == "boton" for d in panel.enviadas("/api/accion")), 1)          # Cancelar no manda nada
            g.p.evaluate("irA('ajustes/botones')")
            g.tocar("[data-cat=botones] [aria-label='Borrar el botón']")
            g.tocar(GUARDAR)
            self.assertEqual((panel.botones, g.p.locator(".botones-propios").count()), ([], 0))
            self.assertEqual(g.problemas(), [])

    def test_si_no_se_guarda_no_se_pierde_lo_escrito(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.esperados.add("/api/accion")
            panel.fallar("/api/accion", 400, "Escribe el comando en una sola línea.")
            g.p.evaluate("irA('ajustes/botones')")
            g.tocar(CREAR)
            g.escribir("#modal .campo:nth-child(1) input", "Mi botón")
            g.tocar(GUARDAR)
            self.assertEqual(g.p.locator("#modal .campo:nth-child(1) input").input_value(), "Mi botón")

    def test_cada_permiso_ve_lo_suyo(self):
        for permiso, botones, crear in (("dueno", 3, True), ("ayudante", 3, False), ("mirar", 0, False)):
            with self.subTest(permiso), Panel(modo="agente", permiso=permiso, botones=BOTONES) as panel, self.navegador.abrir(panel) as g:
                g.quieta()
                self.assertEqual(g.p.locator(".botones-propios .btn:visible").count(), botones)
                g.p.evaluate("irA('ajustes/tarjetas')")
                g.quieta()
                self.assertEqual(g.p.locator(CREAR).is_visible(), crear)
                self.assertEqual(bool(panel.enviadas("/api/botones")), permiso != "mirar")
                self.assertEqual(g.problemas(), [])

    def test_si_no_se_pueden_leer_no_se_borran_los_que_habia(self):
        with Panel(botones=BOTONES) as panel, self.navegador.abrir(panel) as g:
            g.esperados.add("/api/botones")
            panel.fallar("/api/botones", 500, "La PC no contestó.")
            g.p.evaluate("irA('ajustes/botones')")
            g.quieta()
            self.assertEqual(g.p.locator("[data-cat=botones] .lista-orden [data-id]").count(), len(BOTONES))          # los que ya se leyeron siguen a la vista
            g.tocar(CREAR)
            g.escribir("#modal .campo:nth-child(1) input", "Lluvia")
            g.escribir("#modal .campo:nth-child(2) input", "weather rain")
            g.tocar(GUARDAR)
            self.assertEqual(panel.enviadas("/api/accion"), [])
            self.assertEqual(g.p.locator("#modal .campo:nth-child(1) input").input_value(), "Lluvia")          # lo escrito sigue
            panel.sanar("/api/botones")
            g.tocar(GUARDAR)
            self.assertEqual([b["nombre"] for b in panel.botones], [*(b["nombre"] for b in BOTONES), "Lluvia"])

    def test_sin_haberlos_leido_nunca_lo_dice(self):
        with Panel(botones=BOTONES) as panel:
            panel.fallar("/api/botones", 500, "La PC no contestó.")
            with self.navegador.abrir(panel) as g:
                g.esperados.add("/api/botones")
                g.p.evaluate("irA('ajustes/botones')")
                g.p.locator("[data-cat=botones] .alerta", has_text="No se pudieron leer tus botones").wait_for()
                self.assertEqual(g.p.locator("[data-cat=botones]").get_by_text("Todavía no hay botones.").count(), 0)
                panel.sanar("/api/botones")
                g.tocar("[data-cat=botones] .alerta .btn:has-text('Reintentar')")
                self.assertEqual(g.p.locator("[data-cat=botones] .lista-orden [data-id]").count(), len(BOTONES))

    def test_moverlos_se_guarda_y_si_no_se_puede_vuelven(self):
        with Panel(botones=BOTONES) as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("irA('ajustes/botones')")
            g.quieta()
            nombres = [b["nombre"] for b in BOTONES]
            vistos = lambda: g.p.evaluate("[...document.querySelectorAll('[data-cat=botones] .lista-orden [data-id] .fila-item-txt span')].map(e => e.textContent)")
            girar = lambda: g.p.evaluate("Botones.ordenar([...Botones.lista.slice(1), Botones.lista[0]])")
            g.esperados.add("/api/botones")
            panel.fallar("/api/botones", 500, "La PC no contestó.")
            girar()
            self.assertEqual((vistos(), panel.enviadas("/api/accion")), (nombres, []))
            panel.sanar("/api/botones")
            girar()
            self.assertEqual((vistos(), [b["nombre"] for b in panel.botones]), ([*nombres[1:], nombres[0]],) * 2)

    def test_lo_que_cambio_otra_pc_no_se_pisa(self):
        with Panel(botones=BOTONES) as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("irA('ajustes/botones')")
            g.quieta()
            panel.botones.append({"id": "99999999", "nombre": "De otra PC", "comando": "list", "confirmar": False, "ayudante": False})
            g.p.locator("[data-cat=botones] [aria-label='Borrar el botón']").first.click()
            g.tocar(GUARDAR)
            self.assertEqual([b["nombre"] for b in panel.botones], [*(b["nombre"] for b in BOTONES[1:]), "De otra PC"])


class PruebaAvisos(pi.ConNavegador):
    ENLACE = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 68

    def test_conectar_elegir_y_probar(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, ajuste("avisos"))
            self.assertTrue(g.p.locator("[data-aviso=discord-cayo]").is_disabled())          # sin Discord no hay nada que elegir ahi
            campo = g.p.locator("[data-cat=avisos] input[type=password]")
            campo.fill(self.ENLACE)
            g.tocar("[data-cat=avisos] .fila-enlace .btn")
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "avisos_guardar", "discord": self.ENLACE, "idioma": "es"}])
            self.assertEqual(campo.count(), 0)
            self.assertNotIn("webhooks/", g.p.content().split("<body")[1])          # ya no esta en la pantalla
            g.tocar("[data-aviso=discord-apago]")
            g.tocar("[data-aviso=pc-entro]")
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "avisos_guardar", "cuando": ["prendio", "cayo", "entro", "apago"], "idioma": "es"})
            g.tocar(".cat-panel[data-cat=avisos] .tarjeta-cab .btn:last-child")
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "avisos_probar"})
            g.tocar(".cat-panel[data-cat=avisos] .pie-cat .btn")
            self.assertEqual([d for d in panel.enviadas("/api/avisos/pc") if d], [{"cuando": ["entro"], "idioma": "es"}, {"probar": True, "idioma": "es"}])
            self.assertEqual(g.problemas(), [])

    def test_quien_no_es_dueno_solo_elige_los_de_su_pc(self):
        with Panel(modo="agente", permiso="mirar") as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, ajuste("avisos"))
            self.assertEqual((g.p.locator("[data-aviso^=discord]").count(), g.p.locator("[data-aviso^=pc]").count()), (0, 6))
            self.assertEqual(panel.enviadas("/api/avisos"), [])

    def test_con_un_blockhost_anterior_en_la_pc_del_servidor(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            g.esperados.update({"/api/avisos", "/api/botones"})
            for ruta in ("/api/avisos", "/api/botones"):
                panel.fallar(ruta, 404, "no encontrado")
            pi.andar(g, ajuste("avisos"))
            self.assertIn("Actualiza BlockDeck en esa PC", g.p.locator(".cat-panel[data-cat=avisos]").inner_text())
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
