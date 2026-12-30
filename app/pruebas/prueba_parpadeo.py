# revisar: 120 s por prueba
"""Al cambiar de seccion nunca se ve algo a medias: se pasa de lo de antes a lo nuevo ya completo, sin "Cargando..." de por medio."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

RAPIDO, LENTO = 50, 900          # ms que tarda cada respuesta: una PC en casa, y una que casi no contesta
LUGARES = {
    "jugadores": ("jugadores/conectados", "jugadores/roles", "jugadores/estadisticas", "jugadores/invitar/pc", "jugadores/invitar/celular"),
    "mundo": ("mundo/mundos", "mundo/datapacks", "contenido/mods", "contenido/modpacks", "contenido/texturas"),
    "respaldos": ("deshacer/copias", "deshacer/lugares", "deshacer/diario", "consola", "ayudantes", "ayuda"),
    "ajustes": ("ajustes/version", "ajustes/juego", "ajustes/memoria", "ajustes/pc", "ajustes/avisos", "ajustes/acerca"),
    "avanzado": ("ajustes/loader", "ajustes/archivos", "ajustes/rendimiento", "ajustes/temas", "ajustes/colores", "ajustes/barras"),
}
# cada respuesta tarda, y se anota cada cosa distinta que se ve en la pagina: el texto y el alto
GRABAR = """tarda => {
  const real = window.fetch;
  window.fetch = async (...a) => { window.__enCurso++; try { await new Promise(r => setTimeout(r, tarda)); return await real(...a); } finally { window.__enCurso--; } };
  const g = window.__vistas = { lista: [], t0: 0, on: false };
  const ver = () => { const p = document.querySelector(".contenido > .pagina.visible");
    return p && p.id + " | " + document.querySelector(".contenido").scrollHeight + " | " + p.innerText.replace(/\\s+/g, " ").trim(); };
  const cuadro = () => { if (g.on) { const v = ver(); if (v && v !== (g.lista.at(-1) || {}).v) g.lista.push({ v, t: Math.round(performance.now() - g.t0) }); } requestAnimationFrame(cuadro); };
  requestAnimationFrame(cuadro);
  window.__ir = (...rutas) => { g.lista = [{ v: ver(), t: 0 }]; g.t0 = performance.now(); g.on = true; for (const r of rutas) irA(r); };
}"""


class AlCambiarDeSeccion(pi.ConNavegador):
    def abrir(self, tarda=RAPIDO, tema="oscuro", **panel):
        p = self.enterContext(Panel(**{"modo": "windows", **panel}))
        g = self.enterContext(self.navegador.abrir(p, tema))
        g.p.evaluate(GRABAR, tarda)
        return p, g

    def ir(self, g, *rutas):
        """Lo que se vio, en orden: lo de antes, y todo lo que salio hasta que la pantalla quedo quieta."""
        g.p.evaluate("rutas => __ir(...rutas)", list(rutas))
        g.quieta()
        return g.p.evaluate("() => { __vistas.on = false; return __vistas.lista; }")

    def a_medias(self, vistas):
        return [f"{x['t']} ms: {x['v'][:160]}" for x in vistas[1:-1]]

    def recorrer(self, zona, tema):
        _, g = self.abrir(tema=tema)
        for vuelta in ("la primera vez", "al volver"):
            for lugar in LUGARES[zona]:
                self.ir(g, "inicio")
                with self.subTest(lugar=lugar, vuelta=vuelta):
                    self.assertEqual(self.a_medias(self.ir(g, lugar)), [])
        self.assertEqual(g.errores, [])

    def test_de_una_pestana_a_otra(self):
        """Sin pasar por Inicio: las pestanas y los grupos de la misma seccion."""
        _, g = self.abrir()
        for seccion in (("jugadores/conectados", "jugadores/roles", "jugadores/invitar/pc", "jugadores/invitar/celular", "jugadores/invitar/pc", "jugadores/lista"),
                        ("mundo/mundos", "mundo/datapacks", "mundo/mundos"), ("ajustes", "ajustes/pc", "ajustes/juego", "ajustes/loader", "ajustes/archivos", "ajustes")):
            self.ir(g, seccion[0])
            for lugar in seccion[1:]:
                with self.subTest(lugar=lugar):
                    self.assertEqual(self.a_medias(self.ir(g, lugar)), [])

    def test_la_imagen_del_servidor_no_mueve_la_pantalla(self):
        """Contesta despues que lo demas: la pantalla la espera, y no crece 4 px cuando llega."""
        _, g = self.abrir()
        self.ir(g, "inicio")
        g.p.evaluate("""() => { const real = window.fetch;
          window.fetch = async (...a) => { if (String(a[0]).includes("/api/icono")) await new Promise(r => setTimeout(r, 120)); return real(...a); }; }""")
        self.assertEqual(self.a_medias(self.ir(g, "ajustes/version")), [])

    def con_lo_reciente(self, **panel):
        """Inicio ya leyo y ya adelanto lo de Mundo y Contenido; desde ahora todo tarda."""
        p, g = self.abrir(RAPIDO, **panel)
        for _ in range(80):          # wait_for_function usa eval, y la pagina no lo deja
            if g.p.evaluate("Recientes.dichas.size === Recientes.RUTAS.size"):
                break
            g.p.wait_for_timeout(100)
        else:
            self.fail("Inicio no adelanto la lectura")
        g.p.evaluate(GRABAR, LENTO)
        return p, g

    def test_con_la_red_lenta_las_secciones_salen_al_instante(self):
        """La PC del servidor en WiFi: lo que Inicio ya leyo no se espera otra vez."""
        _, g = self.con_lo_reciente()
        for lugar in ("jugadores/conectados", "mundo/mundos", "contenido/mods", "deshacer/copias"):
            with self.subTest(lugar):
                self.assertLess(self.ir(g, lugar)[1]["t"], 250)
        self.assertEqual(g.errores, [])

    def test_lo_reciente_se_pone_al_dia_solo(self):
        p, g = self.con_lo_reciente()
        g.p.evaluate("""() => { const real = window.fetch; window.fetch = async (...a) => { const r = await real(...a); if (!String(a[0]).endsWith("/api/mundos")) return r;
          const d = await r.json(); d.mundos[0].nombre = "recien-cambiado"; return new Response(JSON.stringify(d), { headers: r.headers }); }; }""")
        self.assertNotIn("recien-cambiado", self.ir(g, "mundo/mundos")[1]["v"])
        g.p.locator("#pag-mundo >> text=recien-cambiado").first.wait_for(timeout=8000)

    def test_un_cambio_borra_lo_reciente(self):
        """Tras cambiar algo no se ensena lo de antes, ni aunque la lectura vieja conteste despues."""
        _, g = self.con_lo_reciente()
        self.assertEqual(g.p.evaluate("""async () => { const vieja = Recientes.pedir("/api/mundos");
          await api("/api/accion", { tipo: "whitelist", op: "add", nombre: "Nuevo_1" }); await vieja; return Recientes.dichas.size; }"""), 0)

    def test_si_tarda_mucho_no_se_queda_en_la_de_antes(self):
        _, g = self.abrir(LENTO)
        vistas = self.ir(g, "mundo/mundos")
        self.assertTrue(vistas[1]["v"].startswith("pag-mundo"))
        self.assertLess(vistas[1]["t"], 700, "el boton parece que no sirvio")
        self.assertIn("world", vistas[-1]["v"])

    def test_en_invitar_nunca_quedan_los_datos_de_la_otra_pestana(self):
        """Modrinth y el router pueden tardar mucho: mientras, no se puede copiar la invitacion de la otra."""
        lento = "ruta => { const real = window.fetch; window.fetch = async (...a) => { if (ruta.some(r => String(a[0]).includes(r))) await new Promise(f => setTimeout(f, 2500)); return real(...a); }; }"
        puerto = "() => document.querySelectorAll('#panelInvitar .dir-puerto').length"
        with Panel(modo="windows", bedrock=pi.BEDROCK) as p, self.navegador.abrir(p) as g:
            g.p.evaluate("irA('jugadores/invitar/celular')")
            g.quieta()
            self.assertGreater(g.p.evaluate(puerto), 0)
            g.p.evaluate(lento, ["/api/para_jugar"])
            g.tocar("#tab-pc")
            g.p.wait_for_timeout(900)
            self.assertEqual(g.p.evaluate(puerto), 0)
            self.assertTrue(g.p.locator("#panelInvitar .dir-valor").first.is_visible(), "las direcciones no esperan a Modrinth")
            g.p.locator("#paraJugar .fila-dir").first.wait_for()          # lo de Modrinth sale cuando llega
            g.quieta()
            g.p.evaluate(lento, ["/api/bedrock", "/api/proyecto"])
            g.tocar("#tab-celular")
            g.p.wait_for_timeout(900)
            self.assertEqual(g.p.locator("#panelInvitar .dir-valor").count(), 0, "seguian las de PC")
            g.p.locator("#panelInvitar .dir-puerto").first.wait_for()

    def test_la_invitacion_espera_a_saber_que_mods_hacen_falta(self):
        """Modrinth tarda y la persona ya toco Copiar: sin la lista, su amigo no podria entrar."""
        with Panel(modo="windows") as p, self.navegador.abrir(p) as g:
            g.p.evaluate("""() => { const real = window.fetch;
                window.fetch = async (...a) => { if (String(a[0]).includes('/api/para_jugar')) await new Promise(f => setTimeout(f, 1500)); return real(...a); };
                navigator.clipboard.writeText = t => { window.copiado = t; return Promise.resolve(); }; irA('jugadores/invitar/pc'); }""")
            g.p.locator("#panelInvitar .btn:has-text('Copiar invitación')").click()
            g.p.locator("#paraJugar .fila-dir").first.wait_for()
            g.quieta()
            self.assertIn("modrinth.com/mod/sophisticated-backpacks", g.p.evaluate("window.copiado"))

    def test_si_se_cambia_de_idea_solo_se_ve_la_ultima(self):
        _, g = self.abrir()
        vistas = self.ir(g, "mundo", "deshacer", "jugadores/roles", "ayuda")
        self.assertFalse([x for x in vistas if x["v"].startswith(("pag-mundo", "pag-deshacer", "pag-jugadores"))])
        self.assertTrue(vistas[-1]["v"].startswith("pag-ayuda"))
        self.assertEqual(g.p.evaluate("[actual, document.querySelectorAll('.contenido > .pagina.visible').length, $('#tituloPag').textContent]"), ["ayuda", 1, "Ayuda"])

    def test_si_falla_la_lectura_la_seccion_sale_igual(self):
        p, g = self.abrir()
        p.fallar("/api/mundos")
        g.esperados.add("/api/mundos")
        self.assertTrue(self.ir(g, "mundo/mundos")[-1]["v"].startswith("pag-mundo"))
        self.assertTrue(g.p.locator("#esquina .aviso, .avisos .aviso").first.is_visible())

    def test_el_menu_contesta_al_momento_y_el_foco_no_se_pierde(self):
        _, g = self.abrir()
        self.assertEqual(g.p.evaluate("() => { irA('mundo'); return $('#menu .activo').dataset.pag; }"), "mundo")
        g.quieta()
        g.p.locator("#menu [data-pag=ajustes]").click()
        g.quieta()
        g.p.locator("#pag-ajustes .categoria[data-cat=pc]").click()
        g.quieta()
        self.assertTrue(g.p.evaluate("document.activeElement.checkVisibility() && document.activeElement !== document.body"))


# una prueba por zona y tema: asi revisar.py las reparte entre procesos y ninguna pasa del limite
for _zona in LUGARES:
    for _tema in ("oscuro", "claro"):
        setattr(AlCambiarDeSeccion, f"test_{_zona}_{_tema}", lambda self, z=_zona, t=_tema: self.recorrer(z, t))


if __name__ == "__main__":
    unittest.main()
