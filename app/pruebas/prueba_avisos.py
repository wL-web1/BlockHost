# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Botones y avisos claros: cada error dice que hacer y nada tecnico, los avisos no se tapan, y ningun boton de confirmar es generico."""
import contextlib, glob, os, re, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import extraer_textos  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import REPORTAR, ajuste, menu  # noqa: E402

# lo que manda Python cuando algo truena de verdad
TRUENO = "No se pudo leer level.dat: [Errno 5] Input/output error (OSError)"
SOLO_TECNICO = "KeyError: 'procesos'"
TECNICO = re.compile(r"Errno|\w+Error\b|Exception|Traceback|HTTP \d|respuesta \d|\.py\b|Input/output")
QUE_HACER = re.compile(r"\b(prueba otra vez|revis[ae]|vuelve a|espera|elige|escribe|reporte)\b", re.I)
GENERICOS = {"aceptar", "ok", "sí", "si", "continuar", "siguiente", "confirmar", "hecho", "listo", "enviar datos", "adelante"}
REINTENTAR = ".btn:has-text('Reintentar'):visible"
TIENDA = "#pag-{} .buscador .btn"

# (nombre, ruta que falla, como se llega, con que panel): lo que se lee al abrir cada pantalla. Todas ofrecen Reintentar.
PANTALLAS_ROTAS = (
    ("inicio", "/api/estado", (menu("ayuda"), menu("inicio")), {}),
    ("jugadores", "/api/jugadores", (menu("jugadores"),), {}),
    ("roles", "/api/roles", (menu("jugadores"), "#tab-roles"), {}),
    ("mods", "/api/mundos", (menu("contenido"),), {}),
    ("buscar mods", "/api/mods/buscar", (menu("contenido"), TIENDA.format("mods")), {}),
    ("texturas", "/api/mundos", (menu("contenido"), "#tab-texturas"), {}),
    ("buscar texturas", "/api/texturas/buscar", (menu("contenido"), "#tab-texturas", TIENDA.format("texturas")), {}),
    ("mundos", "/api/mundos", (menu("mundo"),), {}),
    ("reglas del mundo", "/api/reglas", ajuste("mundo"), {}),
    ("modpack puesto", "/api/para_jugar", (menu("contenido"), "#tab-modpacks"), {}),
    ("como se ve en Minecraft", "/api/mundos", ajuste("identidad"), {}),
    ("hasta donde se ve", "/api/mundos", ajuste("distancias"), {}),
    ("invitar amigos", "/api/paso", (pi.INVITAR,), {}),
    ("por que no entra", "/api/amigo", (pi.INVITAR, "#porQue .btn"), {}),
    ("respaldos", "/api/respaldos", (menu("deshacer"),), {}),
    ("servidor dormido", "/api/despertador", ajuste("dormido"), {"modo": "remoto"}),
    ("horarios", "/api/horarios", ajuste("horarios"), {}),
    ("consola y celular", "/api/bedrock", ajuste("bedrock"), {}),
    ("memoria", "/api/memoria", ajuste("ram"), {}),
    ("ajustes del servidor", "/api/mundos", ajuste("mundo"), {}),
    ("todos los ajustes", "/api/ajustes_todos", ajuste("todos"), {}),
    ("fabric loader", "/api/loader", ajuste("loader"), {"modo": "remoto"}),
    ("rendimiento", "/api/procesos", ajuste("rendimiento"), {"modo": "remoto"}),
    ("seguridad", "/api/seguridad", ajuste("seguridad"), {"modo": "remoto"}),
    ("archivos", "/api/archivos", ajuste("archivos"), {}),
    ("cambiar la version", "/api/version/revisar", (*ajuste("version"), "[data-cat=version] .ctl-boton"), {}),
    ("esta PC", "/api/windows", ajuste("pc"), {}),
    ("avisos", "/api/avisos", ajuste("avisos"), {}),
    ("avisos de esta PC", "/api/avisos/pc", ajuste("avisos"), {}),
    ("otras PCs", "/api/agente/pcs", ajuste("otras"), {"modo": "agente"}),
    ("quien hizo que", "/api/agente/bitacora", ajuste("otras"), {"modo": "agente"}),
    ("versiones", "/api/instalar/versiones", pi.CON_PLUGINS, {"servidor": "sin crear", "vacio": True}),
    ("una version", "/api/instalar/detalle", pi.CON_PLUGINS, {"servidor": "sin crear", "vacio": True}),
)
# lo que la persona toca y no sale: el aviso dice que hacer (el boton para repetirlo ya esta ahi)
ACCIONES_ROTAS = (
    ("apagar", "/api/accion", (".hero [data-foco=prender-apagar]", "#modal .botones .btn:last-child"), {}),
    ("reporte", "/api/reporte", (menu("ayuda"), *REPORTAR), {}),
    ("paquete para amigos", "/api/paquete/guardar", (pi.INVITAR, "#paqueteAmigos .btn"), {}),
    ("datos de un mundo", "/api/mundos/detalle", (menu("mundo"), ".c-mundo .carta-acciones .btn.gris", "#modal .ctl-boton"), {}),
    ("elegir texturas", "/api/texturas/elegir", (menu("contenido"), "#tab-texturas", TIENDA.format("texturas"), "#pag-texturas .c-tienda .carta-acciones .btn"), {}),
    ("invitar", "/api/agente/invitar", (*ajuste("otras"), "[data-cat=otras] .pie-cat .btn:last-child", "#modal .botones .btn:last-child"), {"modo": "agente"}),
    ("probar Discord", "/api/accion", (*ajuste("avisos"), ".cat-panel[data-cat=avisos] .tarjeta-cab .btn:last-child"), {"discord": True}),
    ("crear el servidor", "/api/accion", (*pi.CON_PLUGINS, "#instEula", ".inst-pie .btn.grande"), {"servidor": "sin crear", "vacio": True}),
    ("entrar con codigo", "/api/agente/emparejar", (*pi.CON_CODIGO, pi.codigo("111111"), "#cajaConectar .btn.grande"), {"modo": "entrada"}),
    ("entrar a una PC guardada", "/api/login", (".bv-entrar",), {"modo": "entrada", "guardados": ("a1b2",)}),
    ("entrar con IP", "/api/login", (*pi.OTRA_PC, "#bvIP", ("#lHost", "192.168.1.60"), ("#lUser", "walter"), ("#lPw", "x"), "#lBtn"), {"modo": "entrada"}),
    ("buscar actualizaciones", "/api/actualizacion", (*ajuste("acerca"), "[data-act=aldia] .btn"), {}),
    ("buscar en la red", "/api/buscar", (*pi.OTRA_PC, "#bvIP", "#btnBuscar"), {"modo": "entrada"}),
)
# los que estan a la vista: avisos, alertas y el error de un formulario
MENSAJES = """() => [...document.querySelectorAll(".aviso.mal, .alerta.AVISO, .alerta.CRITICO, .error, .nota-caida, #resBuscar")]
  .filter(e => e.checkVisibility() && e.innerText.trim()).map(e => e.innerText.replace(/\\s+/g, " "))"""


class PruebaErrores(pi.ConNavegador):
    maxDiff = None

    @contextlib.contextmanager
    def romper(self, ruta, pasos, panel, texto):
        """La app abierta con `ruta` rota, despues de tocar `pasos`."""
        with Panel(**panel) as p, self.navegador.abrir(p) as g:
            p.fallar(ruta, 500, texto)
            g.esperados.add(ruta)
            pi.andar(g, pasos)
            yield p, g

    def claro(self, g):
        mensajes = g.p.evaluate(MENSAJES)
        self.assertTrue(mensajes, "no se ve ningun mensaje de error")
        for m in mensajes:
            self.assertNotRegex(m, TECNICO)
        self.assertNotRegex(g.p.locator("body").inner_text(), r"Errno|OSError|KeyError|Traceback")
        self.assertEqual(g.problemas(), [])
        return mensajes

    def pantallas_rotas(self, cuales, texto=TRUENO):
        for nombre, ruta, pasos, panel in cuales:
            with self.subTest(pantalla=nombre), self.romper(ruta, pasos, panel, texto) as (p, g):
                self.claro(g)
                self.assertGreater(g.p.locator(REINTENTAR).count(), 0, "falta Reintentar")
                p.sanar(ruta)
                g.p.locator(REINTENTAR).first.click()
                g.quieta()
                g.p.locator(REINTENTAR).first.wait_for(state="hidden")
                self.assertEqual(g.p.evaluate("document.querySelectorAll('.aviso.mal:not(.saliendo)').length"), 0)

    def test_cada_pantalla_1(self): self.pantallas_rotas(PANTALLAS_ROTAS[::4])
    def test_cada_pantalla_2(self): self.pantallas_rotas(PANTALLAS_ROTAS[1::4])
    def test_cada_pantalla_3(self): self.pantallas_rotas(PANTALLAS_ROTAS[2::4])
    def test_cada_pantalla_4(self): self.pantallas_rotas(PANTALLAS_ROTAS[3::4], SOLO_TECNICO)

    def acciones_rotas(self, cuales, texto=TRUENO):
        for nombre, ruta, pasos, panel in cuales:
            with self.subTest(accion=nombre), self.romper(ruta, pasos, panel, texto) as (_, g):
                mensajes = self.claro(g)
                self.assertTrue(g.p.locator(REINTENTAR).count() or any(QUE_HACER.search(m) for m in mensajes), mensajes)

    def test_cada_accion_1(self): self.acciones_rotas(ACCIONES_ROTAS[::2])
    def test_cada_accion_2(self): self.acciones_rotas(ACCIONES_ROTAS[1::2], SOLO_TECNICO)

    def test_todas_las_secciones_tienen_su_error(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            secciones = set(g.p.evaluate("Object.keys(TITULOS)")) - {"consola", "ayuda", "ajustes"}      # esas no leen nada al abrirse
            grupos = g.p.evaluate("Object.entries(GRUPOS).flatMap(([s, gs]) => gs.map(x => [s, x[0]]))")
        pasos = " ".join(str(x) for fila in PANTALLAS_ROTAS for x in fila[2])
        self.assertIn(pi.INVITAR, pasos)
        for s in secciones - {"instalar", "invitar"}:                    # a estas no se llega por el menu
            self.assertIn(f"data-pag={s}]", pasos)
        for seccion, grupo in grupos:
            if grupo not in ("apariencia", "sesion", "consola", "acerca"):      # esos tampoco leen nada; el de "acerca" sale al buscar (ACCIONES_ROTAS)
                self.assertIn(f"#pag-{seccion} .categoria[data-cat={grupo}]", pasos)


class PruebaAvisos(pi.ConNavegador):
    def test_los_malos_se_quedan_y_los_buenos_se_van(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("""() => { const real = window.setTimeout; window.setTimeout = (f, ms) => real(f, ms / 40);     // 40 veces mas rapido
              aviso("Guardado."); aviso("No se pudo guardar. Prueba otra vez.", "mal"); }""")
            g.p.locator(".aviso.bien").wait_for(state="detached")
            g.p.wait_for_timeout(500)                                            # como 20 segundos
            malo = g.p.locator(".aviso.mal")
            self.assertEqual((malo.count(), malo.get_attribute("role")), (1, "alert"))
            malo.locator("button[aria-label='Cerrar aviso']").focus()
            g.p.keyboard.press("Enter")
            malo.wait_for(state="detached")

    def test_varios_a_la_vez_no_se_tapan_ni_tapan_el_banner(self):
        for tamano in (None, pi.ANGOSTA):
            with self.subTest(tamano=tamano), Panel(quieren=("Leo_22",)) as panel, \
                    self.navegador.abrir(panel, **({"tamano": tamano} if tamano else {})) as g:
                g.p.locator("#bannerQuieren").wait_for(state="visible")
                g.p.evaluate("""() => { PCNueva.avisar({ pc: "PC-DE-ANA" }); aviso("Guardado.");
                  for (const n of [1, 2, 3]) aviso(`No se pudo guardar la copia ${n}. Prueba otra vez.`, "mal"); }""")
                cajas = g.p.evaluate("[...document.querySelectorAll('.aviso, .banner-act')].map(e => { const c = e.getBoundingClientRect(); return [c.top, c.bottom, c.right]; })")
                self.assertEqual(len(cajas), 6)
                cajas.sort()
                for (_, abajo, _), (arriba, _, _) in zip(cajas, cajas[1:]):
                    self.assertGreater(arriba, abajo)
                self.assertEqual(g.problemas(), [])

    def test_con_muchos_se_puede_llegar_a_todos(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("for (let n = 0; n < 20; n++) aviso(`No se pudo borrar el respaldo ${n}. Prueba otra vez.`, 'mal')")
            for n in (0, 19):
                g.p.locator(".aviso.mal", has_text=f"respaldo {n}.").locator("button[aria-label='Cerrar aviso']").click()
            g.p.locator(".aviso.mal").nth(17).wait_for()

    def test_el_mismo_error_no_se_amontona(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            panel.fallar("/api/jugadores", 500, "No se pudo leer el disco")
            g.esperados.add("/api/jugadores")
            g.tocar(menu("jugadores"))
            for _ in range(3):
                g.p.evaluate("programar()")
                g.quieta()
            self.assertEqual(g.p.locator(".aviso.mal").count(), 1)
            g.tocar(".aviso.mal button[aria-label='Cerrar aviso']")
            g.p.evaluate("programar()")                                          # el refresco solo no lo vuelve a sacar
            g.quieta()
            self.assertEqual(g.p.locator(".aviso.mal:not(.saliendo)").count(), 0)

    def test_al_cerrar_con_el_teclado_el_foco_no_se_pierde(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.locator(menu("inicio")).focus()
            g.p.evaluate("aviso('No se pudo guardar. Prueba otra vez.', 'mal')")
            self.assertEqual(g.p.evaluate("document.activeElement.dataset.pag"), "inicio")      # el aviso no roba el foco
            g.p.locator(".aviso.mal button").first.focus()
            g.p.keyboard.press("Escape")
            g.p.locator(".aviso.mal").wait_for(state="detached")
            self.assertEqual(g.p.evaluate("document.activeElement.dataset.pag"), "inicio")

    def test_que_hacer_segun_el_mensaje(self):
        casos = (
            ("No se pudo leer el disco", "No se pudo leer el disco. Prueba otra vez."),
            ("Ese respaldo ya no está. Elige otro de la lista.", "Ese respaldo ya no está. Elige otro de la lista."),
            ("Ese programa ya se cerró.", "Ese programa ya se cerró. Revísalo y prueba otra vez."),
            ("La PC del servidor no pudo contestar (código 7). Prueba otra vez.", "La PC del servidor no pudo contestar. Prueba otra vez."),
            (TRUENO, "No se pudo leer level.dat. Prueba otra vez."),
            ("<urlopen error [Errno 11001] getaddrinfo failed>", "Algo salió mal. Prueba otra vez. Si sigue igual, arma un reporte en Ayuda."),
            ("", "Algo salió mal. Prueba otra vez. Si sigue igual, arma un reporte en Ayuda."),
        )
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for mensaje, dice in casos:
                with self.subTest(mensaje=mensaje):
                    self.assertEqual(g.p.evaluate("m => explicarError(m).join(' ')", mensaje), dice)
        with Panel() as panel, self.navegador.abrir(panel, idioma="en") as g:
            self.assertNotRegex(g.p.evaluate("m => explicarError(m).map(tr).join(' ')", TRUENO), r"pudo|Prueba|Errno")


class PruebaBotones(pi.ConNavegador):
    def test_ningun_boton_de_confirmar_es_generico(self):
        ventana = re.compile(r'\{ *texto: *"([^"]+)"')
        accion = re.compile(r'\bconfirmar\(\s*"([^"]+)"')
        malos, vistos = [], 0
        for ruta in glob.glob(os.path.join(extraer_textos.WEB, "js", "*.js")):
            with open(ruta, encoding="utf-8") as f:
                fuente = f.read()
            for t in ventana.findall(fuente) + accion.findall(fuente):
                vistos += 1
                if t.lower().strip(" .!…") in GENERICOS:
                    malos.append(f"{os.path.basename(ruta)}: {t}")
        self.assertGreater(vistos, 60)
        self.assertEqual(malos, [])

    def test_el_boton_dice_cuando_se_aplica(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in pi.ajuste("ram"):
                g.tocar(paso)
            g.escribir(".ram-numero", "3.5")
            g.tocar("[data-cat=ram] .pie-cat .btn:last-child")
            dichos = []
            for n in (1, 2, 3):
                g.tocar(f"#modal .opcion:nth-child({n})")
                dichos.append(g.p.locator("#modal .botones .btn").last.inner_text())
            self.assertEqual(dichos, ["Aplicar ahora", "Aplicar cuando no haya nadie", "Dejar para más tarde"])

    def test_la_memoria_se_ve_en_la_unidad_que_se_elige(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in pi.ajuste("ram"):
                g.tocar(paso)
            datos = g.p.locator("[data-cat=ram] .ctl-dato")
            self.assertTrue(all(t.endswith(" GB") for t in datos.all_inner_texts()), datos.all_inner_texts())
            antes = float(g.p.input_value(".ram-numero"))
            g.p.select_option(".ram-unidad", "mb")
            self.assertTrue(all(t.endswith(" MB") for t in datos.all_inner_texts()), datos.all_inner_texts())
            self.assertEqual(float(g.p.input_value(".ram-numero")), antes * 1024)

    def test_el_boton_que_abre_una_ventana_no_gira_detras(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(".hero [data-foco=prender-apagar]")
            g.p.wait_for_timeout(250)
            self.assertEqual(g.p.locator(".btn.ocupado").count(), 0)
            # al confirmar si gira, mientras el programa trabaja
            g.p.evaluate("() => { const real = window.api; window.api = async (r, c) => { if (r === '/api/accion') await new Promise(x => { window.__seguir = x; }); return real(r, c); }; }")
            g.p.locator("#modal .botones .btn:last-child").click()
            g.p.locator(".hero [data-foco=prender-apagar].ocupado").wait_for()
            g.p.evaluate("() => document.querySelector('.hero [data-foco=prender-apagar]').click()")      # otra vez no hace nada
            self.assertFalse(g.p.locator("#cubiertaModal").is_visible())
            g.p.evaluate("window.__seguir()")
            g.p.locator(".btn.ocupado").wait_for(state="detached")
            self.assertEqual(len(panel.enviadas("/api/accion")), 1)

    def test_sin_servidor_no_se_ofrece_prender(self):
        prender = "#app .btn:has-text('Prender'):visible"
        with Panel(servidor="sin crear", vacio=True) as panel, self.navegador.abrir(panel) as g:
            for pagina in ("instalar", "inicio", "jugadores"):
                g.tocar(menu(pagina))
                self.assertEqual(g.p.locator(prender).count(), 0, pagina)
                self.assertIn("Sin servidor", g.p.locator("#estadoSrv").inner_text())
            panel.servidor = "apagado"                                            # ya se creo; seis segundos despues ya se sabe
            g.p.clock.set_fixed_time(g.p.evaluate("Date.now() + 6000"))
            g.tocar(menu("inicio"))
            g.p.locator(".hero [data-foco=prender-apagar]:has-text('Prender')").wait_for()


if __name__ == "__main__":
    unittest.main()
