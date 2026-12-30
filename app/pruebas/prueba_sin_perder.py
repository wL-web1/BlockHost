# revisar: 120 s por prueba
"""Nada falla en silencio: lo escrito no se pierde, un guardado que falla lo dice, y un doble clic manda una sola orden."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

# lo que se pide a `ruta` tarda `ms` (la primera vez, o siempre)
TARDA = """([ruta, ms, primera]) => { const real = window.fetch; let n = 0;
  window.fetch = async (...a) => { if (String(a[0]).includes(ruta) && (!primera || !n++)) await new Promise(r => setTimeout(r, ms)); return real(...a); }; }"""


class ConPanel(pi.ConNavegador):
    def abrir(self, **panel):
        p = self.enterContext(Panel(**panel))
        return p, self.enterContext(self.navegador.abrir(p))

    def ir(self, g, lugar):
        g.p.evaluate("l => irA(l)", lugar)
        g.quieta()

    def ahora(self, g):
        """El cambio reinicia el servidor: se acepta hacerlo ya (con gente jugando pregunta cuando)."""
        g.p.locator("#modal .botones .btn:last-child").click()
        g.quieta()

    def romper(self, p, g, ruta="/api/accion", texto="El disco está lleno."):
        p.fallar(ruta, texto=texto)
        g.esperados.add(ruta)


class LoEscrito(ConPanel):
    def todos(self, g):
        self.ir(g, "ajustes/todos")
        return g.p.locator(".todos-ajustes .fila-item", has=g.p.get_by_text("max-tick-time", exact=True)).locator("input")

    def test_todos_los_ajustes_sigue_ahi_al_volver(self):
        _, g = self.abrir()
        self.todos(g).fill("12345")
        self.ir(g, "inicio")
        self.assertEqual(self.todos(g).input_value(), "12345")
        self.assertTrue(g.p.locator("[data-cat=todos] .pie-cat .btn").is_enabled())

    def test_todos_los_ajustes_sigue_ahi_si_no_se_pudo_guardar(self):
        p, g = self.abrir()
        campo = self.todos(g)
        campo.fill("12345")
        self.romper(p, g)
        g.p.locator("[data-cat=todos] .pie-cat .btn").click()
        self.ahora(g)
        self.assertEqual(campo.input_value(), "12345")
        self.assertTrue(g.p.locator("[data-cat=todos] .pie-cat .btn").is_enabled(), "parece guardado")

    def test_todos_los_ajustes_ya_guardado_se_vuelve_a_leer(self):
        p, g = self.abrir()
        self.todos(g).fill("12345")
        g.p.locator("[data-cat=todos] .pie-cat .btn").click()
        self.ahora(g)
        self.assertTrue(g.p.locator("[data-cat=todos] .pie-cat .btn").is_disabled())

    def distancia(self, g):
        self.ir(g, "ajustes/distancias")
        return g.p.locator("[data-ajuste=view-distance]:visible").first

    def test_un_grupo_de_ajustes_sigue_ahi_al_volver(self):
        _, g = self.abrir()
        self.distancia(g).fill("7")
        self.ir(g, "inicio")
        self.assertEqual(self.distancia(g).input_value(), "7")

    def test_un_grupo_de_ajustes_sigue_ahi_si_no_se_pudo_guardar(self):
        p, g = self.abrir()
        campo = self.distancia(g)
        campo.fill("7")
        self.romper(p, g)
        g.p.locator(".columna:has(> .ajustes-rejilla [data-ajuste=view-distance]) .pie-cat .btn").click()
        self.ahora(g)
        self.assertEqual(self.distancia(g).input_value(), "7")

    def test_se_puede_volver_a_como_estaba_tras_guardar_solo_una_parte(self):
        """La dificultad se guarda al instante; si el resto se cancela, devolverla a la de antes sigue siendo un cambio."""
        p, g = self.abrir()
        self.ir(g, "contenido/mundos")
        r = g.p.evaluate("""async () => {
          const e = new EditorAjustes({ estado: el("div"), salida: el("pre") }, k => ["difficulty", "view-distance"].includes(k));
          await e.cargar();
          const s = e.rejilla.querySelector("[data-clave=difficulty] select"), antes = s.value, otra = [...s.options].find(o => o.value !== antes).value;
          const usar = v => { s.value = v; s.dispatchEvent(new Event("change")); };
          usar(otra); e.cambios["view-distance"] = "7";
          const g = e.guardar(); while (!ventanaAbierta()) await new Promise(r => setTimeout(r, 20));
          $("#modal").cerrar(null); await g;
          usar(antes); return [antes, e.cambios];
        }""")
        self.assertEqual(r[1], {"difficulty": r[0], "view-distance": "7"})

    def test_el_asistente_de_la_consola_sigue_ahi_al_volver(self):
        _, g = self.abrir()
        self.ir(g, "consola")
        g.p.evaluate("() => { const c = PAGINAS.consola; c.elegir(COMANDOS.flatMap(x => x.lista).find(x => (x.campos || {}).jugador)); }")
        campo = g.p.locator("#pag-consola .asistente .fila-campos input").first
        campo.fill("Alguien_1")
        self.ir(g, "inicio")
        self.ir(g, "consola")
        self.assertEqual(campo.input_value(), "Alguien_1")
        self.assertIn("Alguien_1", g.p.locator("#pag-consola .vista-cmd").inner_text())

    def test_las_direcciones_siguen_ahi_si_no_se_pudo_guardar(self):
        p, g = self.abrir()
        g.p.evaluate("() => { PAGINAS.inicio.editarDirs(); }")
        campo = g.p.locator("#modal .editor-fila input").nth(1)
        campo.fill("mi-casa.ply.gg")
        self.romper(p, g, "/api/proyecto/guardar")
        g.p.locator("#modal .botones .btn:last-child").click()
        g.p.locator("#modal .error-campo", has_text="El disco está lleno").wait_for()
        self.assertEqual(campo.input_value(), "mi-casa.ply.gg")
        p.sanar("/api/proyecto/guardar")
        g.p.locator("#modal .botones .btn:last-child").click()
        g.p.locator("#cubiertaModal").wait_for(state="hidden")
        self.assertEqual(p.enviadas("/api/proyecto/guardar")[-1]["direcciones"][0]["direccion"], "mi-casa.ply.gg")

    def test_un_pin_equivocado_no_borra_el_nuevo(self):
        p, g = self.abrir(pin="1234")
        g.p.evaluate("() => { Pin.poner(true); }")
        campos = g.p.locator("#modal .campo-pin")
        for i, v in enumerate(("9999", "5678", "5678")):
            campos.nth(i).fill(v)
        g.esperados.add("/api/pin")
        g.p.locator("#modal .botones .btn:last-child").click()
        g.p.locator("#modal .error-campo", has_text="Ese PIN no es").wait_for()
        self.assertEqual(campos.nth(1).input_value(), "5678")
        campos.nth(0).fill("1234")
        g.p.locator("#modal .botones .btn:last-child").click()
        g.p.locator("#cubiertaModal").wait_for(state="hidden")
        self.assertEqual(p.el_pin, "5678")


class LasOrdenes(ConPanel):
    def test_prender_dos_veces_manda_una_orden(self):
        """Tambien desde dos botones distintos, y mientras la pantalla todavia dice lo de antes."""
        p, g = self.abrir(servidor="apagado")
        g.p.evaluate("() => { servicio('minecraft', 'start'); servicio('minecraft', 'start'); }")
        g.p.wait_for_timeout(500)
        g.p.evaluate("() => { servicio('minecraft', 'start'); }")
        g.quieta()
        self.assertEqual(len(p.enviadas("/api/accion")), 1)

    def test_recien_prendido_se_puede_apagar_al_momento(self):
        """El boton ya dice Apagar aunque la orden de prender siga en camino: tocarlo no puede quedar en nada."""
        p, g = self.abrir(servidor="apagado")
        g.p.evaluate("async () => { await servicio('minecraft', 'start'); servicio('minecraft', 'stop'); }")
        g.p.locator("#modal .botones .btn:last-child").click(timeout=5000)
        g.quieta()
        self.assertEqual([a["accion"] for a in p.enviadas("/api/accion")], ["start", "stop"])
        g.p.evaluate("() => { servicio('minecraft', 'start'); }")          # y prenderlo otra vez, tampoco
        g.quieta()
        self.assertEqual([a["accion"] for a in p.enviadas("/api/accion")], ["start", "stop", "start"])

    def test_si_no_se_pudo_prender_se_puede_probar_otra_vez(self):
        p, g = self.abrir(servidor="apagado")
        self.romper(p, g)
        g.p.evaluate("async () => { await servicio('minecraft', 'start'); }")
        g.p.evaluate("async () => { await servicio('minecraft', 'start'); }")
        self.assertEqual(len(p.enviadas("/api/accion")), 2)

    def test_conectando_se_puede_dejar(self):
        """La otra PC no contesta: Volver sale al momento, y lo que conteste despues no mete a nadie."""
        for como in ("entrarAgente", "entrarUltimoAgente"):
            with self.subTest(como), Panel(modo="entrada") as p, self.navegador.abrir(p) as g:
                g.p.evaluate(TARDA, ["/api/login", 1500, False])
                g.p.evaluate("f => { ({ entrarAgente, entrarUltimoAgente })[f]('abc', 'La de casa'); }", como)
                g.p.locator("#pantallaConectar .volver").click(timeout=1200)
                g.p.locator("#pantallaBienvenida").wait_for(timeout=1200)
                g.p.wait_for_timeout(1700)
                self.assertTrue(g.p.locator("#pantallaBienvenida").is_visible())
                self.assertIn({"cancelar": True}, p.enviadas("/api/logout"))

    def test_volver_deja_de_conectar_en_todas_las_pantallas(self):
        """Con la contrasena, esperando que te acepten y con la PC apagada: lo que estaba en camino tambien se cancela."""
        pantallas = {"contrasena": """() => { bvIrALogin('remoto'); $('#lHost').value = '10.0.0.9'; $('#lUser').value = 'nova'; $('#lPw').value = 'x'; $('#formLogin').requestSubmit(); }""",
                     "espera": "() => { pantallaEspera('abc', 'La de casa', volverBienvenida); }", "apagada": "() => { pantallaDormida('abc', 'La de casa', true, volverBienvenida); }"}
        for nombre, abrir in pantallas.items():
            with self.subTest(nombre), Panel(modo="entrada") as p, self.navegador.abrir(p) as g:
                g.p.evaluate(TARDA, ["/api/login", 900, False])
                g.p.evaluate(abrir)
                g.p.locator(".pantalla-login:not(.oculto) .volver:visible").first.click(timeout=1500)
                g.p.locator("#pantallaBienvenida").wait_for(timeout=1200)
                g.p.wait_for_timeout(1100)
                self.assertTrue(g.p.locator("#pantallaBienvenida").is_visible())
                self.assertIn({"cancelar": True}, p.enviadas("/api/logout"))
                self.assertTrue(g.p.evaluate("!$('#lBtn').disabled && $('#lBtn').textContent !== 'Conectando...'"))

    def test_dos_avisos_de_discord_seguidos_se_guardan_los_dos(self):
        """El segundo salia con la lista de antes del primero, y lo borraba."""
        p, g = self.abrir(discord=True)
        self.ir(g, "ajustes/avisos")
        g.p.evaluate(TARDA, ["/api/accion", 400, True])
        for x in ("apago", "respaldo"):
            g.p.locator(f"[data-aviso=discord-{x}]").check()
        g.p.wait_for_timeout(900)
        g.quieta()
        self.assertLessEqual({"apago", "respaldo"}, set(p.enviadas("/api/accion")[-1]["cuando"]))


class AlDia(ConPanel):
    def test_una_busqueda_vieja_no_tapa_la_nueva(self):
        _, g = self.abrir()
        self.ir(g, "contenido/mods")
        g.p.evaluate(TARDA, ["/api/mods/buscar", 600, True])
        g.p.evaluate("""() => { const m = PAGINAS.mods; m.q.value = 'vieja'; m.buscar(); m.q.value = 'nueva'; m.buscar(); }""")
        g.p.wait_for_timeout(300)
        g.p.evaluate("PAGINAS.mods.primera = PAGINAS.mods.resultados.firstChild; 0")
        g.p.wait_for_timeout(700)
        g.quieta()
        self.assertTrue(g.p.evaluate("PAGINAS.mods.primera === PAGINAS.mods.resultados.firstChild"), "la respuesta vieja volvio a pintar encima")

    def test_unos_roles_viejos_no_tapan_los_nuevos(self):
        _, g = self.abrir()
        self.ir(g, "jugadores/roles")
        g.p.evaluate(TARDA, ["/api/roles", 600, True])
        g.p.evaluate("() => { const j = PAGINAS.jugadores; j.cargarRoles(); j.cargarRoles(); }")
        g.p.wait_for_timeout(300)
        g.p.evaluate("PAGINAS.jugadores.primera = PAGINAS.jugadores.roles.firstChild; 0")
        g.p.wait_for_timeout(700)
        g.quieta()
        self.assertTrue(g.p.evaluate("PAGINAS.jugadores.primera === PAGINAS.jugadores.roles.firstChild"), "la respuesta vieja volvio a pintar encima")


class LosNombres(ConPanel):
    """Lo que escribio una persona no se traduce, aunque se llame como un boton."""
    NOMBRES = ("Inicio", "Guardar", "Jugadores")

    def en_ingles(self, **panel):
        p = self.enterContext(Panel(**panel))
        p.jugadores.update(operadores=["Inicio"], lista_blanca=["Inicio", "Guardar", "Jugadores"])
        return p, self.enterContext(self.navegador.abrir(p, idioma="en"))

    def test_los_jugadores(self):
        _, g = self.en_ingles()
        self.ir(g, "jugadores/lista")
        self.ir(g, "jugadores/roles")
        texto = g.p.evaluate("[...document.querySelectorAll('#pag-jugadores .carta-titulo, #pag-jugadores .chip-jug > span:not([class])')].map(x => x.textContent)")
        for n in self.NOMBRES:
            with self.subTest(n):
                self.assertIn(n, texto)

    def test_los_mods_y_las_texturas(self):
        _, g = self.en_ingles()
        self.ir(g, "contenido/mods")
        for pagina, ruta in (("mods", "/api/mods/buscar"), ("texturas", "/api/texturas/buscar")):
            with self.subTest(pagina):
                r = g.p.evaluate("""async ([pagina, ruta]) => {
                  const real = window.fetch;
                  window.fetch = async (...a) => { const r = await real(...a); if (!String(a[0]).includes(ruta)) return r;
                    const d = await r.json(); d.resultados.forEach(m => { m.titulo = "Guardar"; }); return new Response(JSON.stringify(d), { status: 200, headers: r.headers }); };
                  await PAGINAS[pagina].buscar(); await new Promise(r => setTimeout(r, 200)); window.fetch = real;
                  return [...PAGINAS[pagina].resultados.querySelectorAll(".carta-titulo")].map(x => x.textContent);
                }""", [pagina, ruta])
                self.assertEqual(set(r), {"Guardar"})


if __name__ == "__main__":
    unittest.main()
