# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Lo que hace una persona, de principio a fin, en un navegador de verdad: toca botones y se mira que llega al programa."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import permisos  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import ajuste  # noqa: E402

CONFIRMAR = "#modal .botones .btn:last-child"
INVITAR = "/api/agente/invitar"


class PruebaFlujos(pi.ConNavegador):
    def test_apagar_la_actualizacion_automatica_y_descargar_a_mano(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in ajuste("acerca"):
                g.tocar(paso)
            g.tocar("[data-cat=acerca] .interruptor")
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "actualizar_solo", "activo": False}])
            g.p.evaluate("Actualizacion.revisar(true)")
            self.assertEqual(panel.actualizacion, "preguntar")                 # no la baja sin permiso
            g.tocar("[data-act=nueva] .btn")
            g.p.locator("[data-act=bajando]").wait_for(state="visible")
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "descargar_actualizacion"})
            self.assertEqual(g.problemas(), [])

    def test_agregar_apagar_y_quitar_un_datapack(self):
        """Con codigo desde otra PC, que es donde los demas archivos no se pueden mandar."""
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            hecho = lambda: panel.enviadas("/api/accion")[-1]
            for paso in (pi.menu("mundo"), "#tab-datapacks"):
                g.tocar(paso)
            pi.archivo(b"x" * 200)(g)
            g.tocar(CONFIRMAR)
            self.assertEqual(hecho(), {"tipo": "datapack_agregar", "mundo": "world", "archivo": "mas-cofres.zip", "huella": "a" * 64})
            suya = "#pag-datapacks .carta:has-text('mas-cofres')"
            g.tocar(suya + " .interruptor")
            self.assertEqual(hecho(), {"tipo": "datapack_estado", "mundo": "world", "archivo": "mas-cofres.zip", "activo": False})
            g.p.locator(suya + " .pill.gris").wait_for()
            g.tocar(suya + " .btn.rojo")
            g.tocar(CONFIRMAR)
            self.assertEqual(hecho()["tipo"], "datapack_quitar")
            g.p.locator(suya).wait_for(state="detached")
            self.assertEqual(g.problemas(), [])

    def test_preparar_el_mundo_pausar_y_cancelar(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            hecho = lambda: panel.enviadas("/api/accion")[-1]
            caja = "#prepararMundo "
            for paso in (pi.menu("mundo"), caja + ".grupo-btn .btn", "#tamanosPreparar .opcion:nth-child(2)"):
                g.tocar(paso)
            self.assertTrue(g.p.locator("#tamanosPreparar .opcion:nth-child(3)").is_disabled())          # el que no cabe
            g.tocar(CONFIRMAR)
            self.assertEqual(hecho(), {"tipo": "preparar_mundo", "que": "empezar", "tamano": "mediano"})
            g.p.locator(caja + ".barra-instalar").wait_for()
            g.tocar(caja + ".grupo-btn .btn:has-text('Pausar')")
            self.assertEqual(hecho()["que"], "pausar")
            g.tocar(caja + ".grupo-btn .btn:has-text('Seguir')")
            self.assertEqual(hecho()["que"], "seguir")
            g.tocar(caja + ".grupo-btn .btn:has-text('Cancelar')")
            g.tocar(CONFIRMAR)
            self.assertEqual(hecho()["que"], "cancelar")
            g.p.locator(caja + ".barra-instalar").wait_for(state="detached")
            self.assertEqual(g.problemas(), [])

    def test_cambiar_un_archivo_a_mano_y_deshacerlo(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in (*ajuste("archivos"), "[data-cat=archivos] .fila-item .btn"):
                g.tocar(paso)
            antes = g.p.locator(".editor-archivo").input_value()
            self.assertIn("•••1•••", antes)
            guardar, deshacer = (g.p.locator(f"[data-cat=archivos] .pie-cat .btn:nth-of-type({n})") for n in (2, 1))
            self.assertTrue(guardar.is_disabled() and deshacer.is_disabled())
            g.escribir(".editor-archivo", antes + "difficulty=hard")
            panel.errores["/api/accion"] = (400, "La línea 6 está mal escrita. No se guardó nada: revísala y prueba otra vez.")
            g.esperados.add("/api/accion")
            guardar.click()
            g.p.locator("[data-cat=archivos] .alerta:has-text('línea 6')").wait_for()
            self.assertEqual(g.p.locator(".editor-archivo").input_value(), antes + "difficulty=hard")          # lo escrito no se pierde
            panel.errores.clear()
            guardar.click()
            g.p.locator("[data-cat=archivos] .alerta:has-text('reiniciar')").wait_for()
            self.assertEqual(panel.enviadas("/api/accion")[-1]["texto"], antes + "difficulty=hard")
            deshacer.click()
            g.tocar(CONFIRMAR)
            g.p.wait_for_function("t => document.querySelector('.editor-archivo').value === t", arg=antes)
            g.escribir(".editor-archivo", "otra cosa")
            g.tocar("[data-cat=archivos] .fila-enlace .btn")
            self.assertIn("se pierde", g.p.locator("#modal").inner_text())
            g.tocar(CONFIRMAR)
            g.p.locator("[data-cat=archivos] .fila-item").first.wait_for(state="visible")
            self.assertEqual(g.problemas(), [])

    def test_reportar_un_problema_se_ve_antes_de_guardarse(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayuda"))
            for paso in pi.REPORTAR:
                g.tocar(paso)
            self.assertIn("Reporte de BlockDeck", g.p.locator("#modal pre").inner_text())
            self.assertEqual(panel.enviadas("/api/reporte"), [{}])             # todavia no se guardo nada
            g.tocar(CONFIRMAR)
            self.assertEqual(panel.enviadas("/api/reporte"), [{}, {"guardar": True}])
            self.assertIn("BlockDeck-reporte", g.p.locator("#modal").inner_text())
            self.assertEqual(g.problemas(), [])

    def test_en_otra_red_no_se_da_un_codigo_sin_confirmar(self):
        with Panel(modo="agente", otra_red=True) as panel, self.navegador.abrir(panel) as g:
            confiadas = lambda: [c for c in panel.enviadas("/api/agente/red") if c is not None]      # None = solo pregunto
            for paso in (*ajuste("otras"), "[data-cat=otras] .pie-cat .btn:last-child"):
                g.tocar(paso)
            self.assertEqual((confiadas(), panel.codigo), ([], None))
            g.tocar(CONFIRMAR)
            self.assertEqual((confiadas(), panel.codigo), ([{}], None))
            g.tocar(CONFIRMAR)
            g.p.locator("#modal .codigo").wait_for(state="visible")
            self.assertEqual(g.problemas(), [])

    def test_dar_un_codigo_con_permiso_y_cambiarlo_despues(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            for paso in (*ajuste("otras"), "[data-cat=otras] .pie-cat .btn:last-child", "#modal .segmento[data-permiso=mirar]"):
                g.tocar(paso)
            g.p.locator("#modal #durAcceso").select_option("semana")
            self.assertEqual(panel.enviadas(INVITAR), [])         # sin elegir todavia no hay codigo
            g.tocar(CONFIRMAR)
            self.assertEqual(panel.enviadas(INVITAR), [{"permiso": "mirar", "dura": "semana"}])
            g.tocar(CONFIRMAR)
            g.p.locator("[data-cat=otras] .fila-item select").first.select_option("mirar")
            g.quieta()
            self.assertEqual(panel.enviadas("/api/agente/permiso")[-1]["permiso"], "mirar")
            self.assertEqual(g.problemas(), [])

    def test_nadie_entra_hasta_que_el_dueno_acepta(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            for paso in (*ajuste("otras"), "[data-cat=otras] .pie-cat .btn:last-child", CONFIRMAR):
                g.tocar(paso)
            g.p.locator("#modal .codigo").wait_for()
            panel.pedir_entrar("<b>PC</b> de Ana")
            g.p.locator("#modal .fila-item", has_text="<b>PC</b> de Ana quiere entrar").wait_for()
            self.assertEqual(panel.enviadas("/api/agente/aceptar"), [])
            g.tocar("#modal .btn:has-text('Dejar entrar')")
            self.assertEqual(panel.enviadas("/api/agente/aceptar"), [{"id": "p1", "si": True}])
            g.p.locator("#modal .alerta.OK").wait_for()
            self.assertEqual(g.p.locator("[data-pc=c3]").count(), 1)
            self.assertEqual(g.p.locator("#bannerPide").count(), 0)
            self.assertEqual(g.problemas(), [])

    def test_con_la_ventana_cerrada_se_pregunta_en_la_esquina(self):
        with Panel(modo="agente", pide=True) as panel, self.navegador.abrir(panel) as g:
            g.tocar("#bannerPide .btn:has-text('Rechazar')")
            self.assertEqual(panel.enviadas("/api/agente/aceptar"), [{"id": "p1", "si": False}])
            g.p.locator("#bannerPide").wait_for(state="detached")
            self.assertEqual(len(panel.pcs), 2)

    def test_desde_otra_casa_se_prende_y_dice_que_falta(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayudantes"))
            self.assertEqual(g.p.locator("#pasosOtraCasa").count(), 0)             # los pasos no estorban
            g.tocar("#otraCasaSw")
            self.assertEqual(panel.enviadas("/api/agente/privada")[-1] or panel.privada["activa"], True)
            self.assertEqual(g.p.locator("#pasosOtraCasa .pill.aviso").count(), 2)
            panel.privada.update(instalado=True, conectado=True)
            g.p.locator("#pasosOtraCasa .pill.ok").nth(1).wait_for(timeout=9000)
            g.tocar("#pasosOtraCasa .btn:has-text('Ver mis PCs')")
            self.assertEqual(panel.enviadas("/api/abrir_privada"), [{"pagina": "compartir"}])
            g.tocar("#pasosOtraCasa .btn:has-text('Agregar otra PC')")
            g.p.locator("#modal #durAcceso").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_un_codigo_quemado_se_dice_y_se_hace_otro(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            for paso in (*ajuste("otras"), "[data-cat=otras] .pie-cat .btn:last-child", CONFIRMAR):
                g.tocar(paso)
            panel.codigo, panel.fin = None, "quemado"
            g.p.locator("#modal p", has_text="Se equivocaron 3 veces").wait_for()
            g.tocar("#modal .btn:has-text('Otra invitación')")
            g.p.locator("#modal .codigo").wait_for()
            self.assertEqual(len(panel.enviadas(INVITAR)), 2)

    def test_con_una_invitacion_se_espera_y_luego_se_entra_solo(self):
        with Panel(modo="entrada") as panel, self.navegador.abrir(panel) as g:
            g.esperados.add("/api/login")
            for paso in ("#bvInvitacion", pi.codigo("222222"), "#cajaConectar .btn.grande"):
                paso(g) if callable(paso) else g.tocar(paso)
            g.p.locator("#cajaConectar h1", has_text="Falta que te acepten").wait_for()
            panel.espera = False
            g.p.locator("#app").wait_for(state="visible", timeout=10000)

    def test_pausar_reanudar_y_ver_quien_hizo_que_de_una_persona(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayudantes"))
            for texto, pausada in (("Pausar", True), ("Reanudar", False)):
                g.tocar(f"[data-pc=b2] .btn:has-text('{texto}')")
                self.assertEqual(panel.enviadas("/api/agente/pausar")[-1], {"id": "b2", "pausada": pausada})
            self.assertEqual(g.p.locator("[data-pc=local] .btn").count(), 1)          # la PC que se esta usando no se pausa
            self.assertEqual(g.p.locator("#bitacora .fila-item").count(), 3)
            g.p.locator("[aria-label='De quién']").select_option("local")
            g.quieta()
            self.assertEqual(g.p.locator("#bitacora .fila-item").count(), 1)
            self.assertEqual(g.problemas(), [])

    def test_quien_ayuda_puede_dejarlo_solo(self):
        with Panel(modo="agente", permiso="mirar") as panel, self.navegador.abrir(panel) as g:
            for paso in (*ajuste("sesion"), "#miAcceso .btn", CONFIRMAR):
                g.tocar(paso)
            g.p.locator("#pantallaBienvenida .alerta.OK").wait_for()
            self.assertEqual((panel.enviadas("/api/agente/salir"), panel.enviadas("/api/agente/olvidar")), ([{}], [{"id": "a1b2"}]))
            self.assertEqual(g.problemas(), [])

    def test_solo_mirar_no_ve_los_botones_que_cambian_algo(self):
        with Panel(modo="agente", permiso="mirar") as panel, self.navegador.abrir(panel) as g:
            for paso, ocultos in ((pi.menu("inicio"), (".hero [data-foco=prender-apagar]", "#menu button[data-pag=ayudantes]")),
                                  (pi.menu("deshacer"), ("#pag-deshacer .btn.solo-dueno", "#pag-deshacer .btn.pide-respaldos"))):
                g.tocar(paso)
                for selector in ocultos:
                    self.assertGreater(g.p.locator(selector).count(), 0, selector)
                    self.assertEqual(g.p.locator(selector + ":visible").count(), 0, selector)

    def test_copiar_un_respaldo_es_solo_del_dueno(self):
        """El respaldo entero lleva la clave de la consola: un Ayudante hace respaldos pero no se los lleva a su PC."""
        for permiso, ve in (("ayudante", 0), ("dueno", 1)):
            with self.subTest(permiso), Panel(modo="agente", permiso=permiso) as panel, self.navegador.abrir(panel) as g:
                g.tocar(pi.menu("deshacer"))
                opciones = g.p.locator("#pag-deshacer .btn[aria-label^=Opciones]")
                self.assertGreater(opciones.count(), 0)
                self.assertEqual((opciones.first.is_visible(), g.p.locator("#pag-deshacer .btn.pide-respaldos:visible").count() > 0), (bool(ve), True))
                if ve:
                    opciones.first.click()
                    self.assertTrue(g.p.locator("#modal .ctl-boton", has_text="Copiar a esta PC").is_visible())

    def test_como_va_la_pc_a_fondo_segun_el_permiso(self):
        """Solo mirar no lo ve ni lo pide; un Ayudante lo ve, pero prender y apagar es solo Minecraft."""
        for permiso, ve, botones in (("mirar", 0, 0), ("ayudante", 1, 1), ("dueno", 1, 2)):
            with self.subTest(permiso), Panel(modo="agente", permiso=permiso) as panel, self.navegador.abrir(panel) as g:
                g.p.evaluate("() => irA('ajustes/rendimiento')")          # va plegado en "Más opciones": llegar ahi lo abre
                g.quieta()
                g.p.evaluate("() => PAGINAS.rendimiento.pintarEstado({ servicios: { minecraft: { activo: true }, playit: { activo: true } } })")
                self.assertEqual(g.p.locator("[data-cat=rendimiento]:visible").count(), ve)
                self.assertEqual(g.p.locator("[data-cat=rendimiento] .item .grupo-btn:visible").count(), botones)
                self.assertEqual(g.problemas(), [])

    def test_a_medida_se_elige_con_interruptores_y_avisa_lo_peligroso(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("ayudantes"))
            g.p.locator("[data-pc=b2] select").select_option("medida")
            ojo = g.p.locator("#modal .etiqueta-peligro:visible")
            self.assertEqual(ojo.count(), 1)                                   # un Ayudante ya cambia mods
            self.assertIn("puede hacer de todo en la PC", ojo.inner_text())
            g.tocar("#modal [data-puede=consola]")
            self.assertIn("cualquier cosa en el juego", ojo.first.inner_text())
            for quitar in ("contenido", "mundos", "ajustes"):
                g.tocar(f"#modal [data-puede={quitar}]")
            g.tocar(CONFIRMAR)
            self.assertEqual(panel.enviadas("/api/agente/permiso"), [{"id": "b2", "permiso": "medida", "puede": ["prender", "jugadores", "respaldos", "consola"]}])
            self.assertIn("Consola", g.p.locator("[data-pc=b2]").inner_text())
            g.tocar("[data-pc=b2] .btn[aria-label^='Cambiar lo que puede']")       # y se vuelve a cambiar desde ahi
            self.assertTrue(g.p.locator("#modal [data-puede=consola]").is_checked())
            g.tocar("#modal .botones .btn.gris")
            self.assertEqual((len(panel.enviadas("/api/agente/permiso")), g.problemas()), (1, []))

    def test_cada_interruptor_ensena_lo_suyo_y_nada_mas(self):
        """La PC falsa contesta 403 como la de verdad (permisos.py): ninguna pantalla pide ni ofrece lo que esa persona no puede."""
        for uno in permisos.INTERRUPTORES:
            with self.subTest(uno), Panel(modo="agente", permiso="medida", medida=[uno]) as panel, self.navegador.abrir(panel) as g:
                visto = set()
                for pagina in ("inicio", "jugadores/conectados", "jugadores/lista", "jugadores/roles", "jugadores/invitar", "mundo/mundos", "mundo/reglas", "contenido/mods",
                               "contenido/texturas", "deshacer", "ajustes/horarios", "ajustes/identidad"):
                    g.p.evaluate("p => irA(p)", pagina)
                    g.quieta()
                    visto |= set(g.p.evaluate("""() => [...document.querySelectorAll('[class*=pide-]')].filter(e => e.checkVisibility())
                        .flatMap(e => [...e.classList].filter(c => c.startsWith('pide-')))"""))
                self.assertEqual(visto, {"pide-" + uno})
                self.assertEqual(g.problemas(), [])

    def test_elegir_como_se_hacen_los_respaldos(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            pedidos = lambda: [{k: v for k, v in c.items() if k != "tipo"} for c in panel.enviadas("/api/accion")]
            g.tocar(pi.menu("deshacer"))
            g.tocar("#pag-copias .alerta .btn")                       # el aviso lleva a Lugares
            self.assertIn("No encontré la USB E:", g.p.locator("#pag-lugares").inner_text())
            g.tocar("#pag-lugares .barra-pag .btn.solo-dueno")
            g.tocar("#modal .ctl-boton:has-text('F:')")               # lo que ya esta no se ofrece otra vez
            self.assertEqual(pedidos()[-1], {"op": "poner", "lugar": {"ruta": "F:\\"}})
            g.tocar("#pag-lugares .barra-pag .btn.solo-dueno")
            self.assertEqual([t.split("\n")[0] for t in g.p.locator("#modal .ctl-boton:visible").all_inner_texts()[-2:]], ["Otra carpeta o disco de red", "Nextcloud, SFTP o S3"])
            g.tocar("#modal .ctl-boton:has-text('Otra carpeta')")
            g.p.locator("#modal input").fill("\\\\NAS\\mundos")
            g.tocar(CONFIRMAR)
            self.assertEqual(pedidos()[-1], {"op": "poner", "lugar": {"ruta": "\\\\NAS\\mundos"}})
            g.tocar("#pag-lugares .fila-item:first-child .btn")       # cuantos en la PC del servidor
            g.p.locator("#modal input").first.fill("0")
            g.tocar(CONFIRMAR)
            self.assertTrue(g.p.locator("#modal").is_visible())       # cero no se puede
            g.p.locator("#modal input").first.fill("12")
            g.tocar(CONFIRMAR)
            self.assertEqual(pedidos()[-1], {"cambios": {"guardar": {"ultimos": 12, "semanas": 4, "meses": 3}}})
            g.tocar("#pag-lugares [data-lugar=aaaaaaa2] .btn.rojo")
            g.tocar(CONFIRMAR)
            self.assertEqual(pedidos()[-1], {"op": "quitar", "id": "aaaaaaa2"})
            g.tocar("#tab-diario")
            g.p.locator("[aria-label='Hora del respaldo diario']").fill("21:30")
            g.p.keyboard.press("Tab")
            g.quieta()
            self.assertEqual(pedidos()[-1], {"cambios": {"respaldo_diario": True, "hora_respaldo": "21:30"}})
            self.assertEqual(g.problemas(), [])

    def test_agregar_un_servidor_propio(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, (pi.menu("deshacer"), "#tab-lugares", "#pag-lugares .barra-pag .btn.solo-dueno", "#modal .ctl-boton[data-que=remoto]"))
            campo = lambda n: g.p.locator("#modal input:visible").nth(n)
            campo(0).fill("https://nube.ejemplo.com")
            campo(1).fill("ana")
            campo(2).fill("mala")
            g.tocar(CONFIRMAR)
            self.assertEqual((campo(0).input_value(), campo(1).input_value()), ("https://nube.ejemplo.com", "ana"))          # con un error no se pierde lo escrito
            campo(2).fill("la buena")
            g.tocar(CONFIRMAR)
            self.assertIn("nube.ejemplo.com", g.p.locator("#pag-lugares").inner_text())
            g.tocar("#pag-lugares [aria-label='Ponerle contraseña']")
            campo(0).fill("una frase larga")
            campo(1).fill("otra cosa")
            g.tocar(CONFIRMAR)
            self.assertTrue(g.p.locator("#modal").is_visible())
            campo(1).fill("una frase larga")
            g.tocar(CONFIRMAR)
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "lugares_respaldos", "op": "candado", "id": "aaaaaaa1", "clave": "una frase larga"})
            self.assertIn("Con contraseña", g.p.locator("[data-lugar=aaaaaaa1]").inner_text())

    def test_restaurar_uno_que_solo_esta_en_la_nube(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("deshacer"))
            fila = "#pag-copias .fila-item:last-child "
            self.assertNotIn("En la PC del servidor", g.p.locator(fila).inner_text())
            g.tocar(fila + ".btn")
            self.assertIn("Google Drive", g.p.locator("#modal").inner_text())
            g.p.locator("#modal input").fill("RESTAURAR")
            g.tocar(CONFIRMAR)
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "restaurar", "archivo": "novamc-2025-12-28_0400.tar.gz", "lugar": "aaaaaaa1"}])
            g.tocar("#pag-copias .fila-item:nth-child(4) .btn[aria-label^=Opciones]")
            g.tocar("#modal .ctl-boton:has-text('Dejar que se borre solo')")
            self.assertEqual(panel.fijados, [])
            self.assertEqual(g.problemas(), [])

    def test_actualizar_los_plugins_de_una_vez(self):
        with Panel(tipo="paper", novedades=pi.NUEVAS) as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.menu("contenido"))
            self.assertEqual(g.p.locator("#tab-mods").inner_text(), "Plugins")
            self.assertEqual(g.p.locator("#pag-mods .btn", has_text="Cargador de mods").and_(g.p.locator(":visible")).count(), 0)
            g.tocar("#pag-mods .btn:has-text('Actualizar todo')")
            g.tocar(CONFIRMAR)
            g.p.locator("#pag-mods h3", has_text="actualizaciones").wait_for(state="detached")
            enviado = panel.enviadas("/api/accion")[-1]
            self.assertEqual((enviado["tipo"], enviado["archivos"], enviado["clase"]), ("mods_actualizar", [n["archivo"] for n in pi.NUEVAS], "plugin"))
            self.assertEqual(g.problemas(), [])

    def test_avisa_cuando_entra_una_pc_nueva(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(g.p.locator("#bannerPC").count(), 0)               # la de antes no se avisa
            nueva = {**panel.bitacora[2], "hora": panel.bitacora[0]["hora"] + 60, "id": "c3", "pc": "PC-DE-ANA"}
            panel.bitacora.insert(0, nueva)
            g.p.evaluate("PCNueva.mirar()")
            g.p.locator("#bannerPC", has_text="PC-DE-ANA").wait_for(state="visible")
            g.tocar("#bannerPC .btn.mini:not(.gris)")
            g.p.locator("[data-cat=otras] .fila-item").first.wait_for(state="visible")

    def test_va_justo_y_se_arregla_con_un_boton(self):
        with Panel(fluidez="justo") as panel, self.navegador.abrir(panel) as g:
            g.tocar("#pag-inicio .alerta.AVISO .btn.mini:not(.gris)")
            g.tocar(CONFIRMAR)
            self.assertEqual(panel.enviadas("/api/accion")[0], {"tipo": "ajustes_servidor", "cambios": {"view-distance": "8"}, "cuando": "ahora"})
            self.assertEqual(g.problemas(), [])

    def test_abrir_la_entrada_y_que_quede_la_direccion(self):
        with Panel(vacio=True) as panel, self.navegador.abrir(panel) as g:
            for paso in (pi.INVITAR, "#otraCasa .btn:has-text('Abrir la entrada')"):
                g.tocar(paso)
            g.p.locator("#otraCasa .camino.entera").wait_for()
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "paso", "abrir": True}])
            self.assertIn("203.0.113.9", g.p.locator("#pag-invitar .dir-valor").all_inner_texts())
            self.assertIn("203.0.113.9", [d["direccion"] for d in panel.proyecto["direcciones"]])
            self.assertTrue(g.p.locator("#desdeAfuera").is_visible(), "con la direccion nueva ya se puede comprobar")
            g.tocar("#otraCasa .btn:has-text('Cerrar la entrada')")
            g.tocar(CONFIRMAR)
            g.p.locator("#otraCasa .camino.entera").wait_for(state="detached")
            self.assertNotIn("203.0.113.9", [d["direccion"] for d in panel.proyecto["direcciones"]])      # la que no sirve no se queda
            self.assertEqual(g.problemas(), [])

    def test_la_invitacion_dice_que_hay_que_instalar(self):
        for datos, espera in (({"con_modpack": True}, "https://modrinth.com/modpack/cobblemon-fabric"), ({}, "https://modrinth.com/mod/sophisticated-backpacks")):
            with self.subTest(datos=datos), Panel(**datos) as panel, self.navegador.abrir(panel) as g:
                g.p.evaluate("navigator.clipboard.writeText = t => { window.copiado = t; return Promise.resolve(); }")
                g.tocar(pi.INVITAR)
                g.p.locator("#paraJugar .fila-dir").first.wait_for()
                g.tocar("#panelInvitar .btn:has-text('Copiar invitación')")
                self.assertIn(espera, g.p.evaluate("window.copiado"))
                self.assertEqual(g.problemas(), [])

    def test_guardar_la_direccion_del_tunel(self):
        with Panel(paso="proveedor", vacio=True) as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.INVITAR)
            g.tocar(pi.USAR_TUNEL)
            for texto, guardadas in (("192.168.1.50", []), ("mis primos", []), (" Primos.gl.joinmc.link:4021 ", [("primos.gl.joinmc.link", "4021")])):
                g.p.locator(".pasos-tunel input").fill(texto)
                g.tocar(".pasos-tunel .fila-tunel .btn")
                self.assertEqual([(d["direccion"], d["puerto"]) for d in panel.proyecto["direcciones"]], guardadas)
            self.assertEqual(g.problemas(), [])

    def test_un_tunel_para_pc_y_otro_para_celular(self):
        with Panel(paso="proveedor", vacio=True, bedrock=pi.BEDROCK) as panel, self.navegador.abrir(panel) as g:
            def guardar(texto):
                g.p.locator(".pasos-tunel input").fill(texto)
                g.tocar(".pasos-tunel .fila-tunel .btn")

            def guardadas():
                return {(d["para"], d["direccion"], d["puerto"]) for d in panel.proyecto["direcciones"]}

            def a_la_vista():
                return g.p.locator("#panelInvitar .dir-valor").all_inner_texts()
            g.tocar(pi.INVITAR)
            g.tocar(pi.USAR_TUNEL)
            guardar("primos.joinmc.link")
            g.tocar("#tab-celular")
            self.assertEqual(a_la_vista(), ["192.168.1.50"])               # la de Java no sale aqui
            g.tocar(pi.USAR_TUNEL)
            guardar("primos.tun.ply.gg")
            de_pc, de_celular = ("Java (por internet)", "primos.joinmc.link", ""), ("Bedrock (por internet)", "primos.tun.ply.gg", "19132")
            self.assertEqual(guardadas(), {de_pc, de_celular})
            self.assertEqual(a_la_vista(), ["primos.tun.ply.gg", "192.168.1.50"])
            g.tocar("#tab-pc")
            self.assertEqual(a_la_vista(), ["primos.joinmc.link", "192.168.1.50"])
            g.tocar("#otraCasa summary")                                    # otro tunel de PC cambia el de PC y deja el otro
            guardar("nuevo.joinmc.link")
            self.assertEqual(guardadas(), {("Java (por internet)", "nuevo.joinmc.link", ""), de_celular})
            self.assertEqual(g.problemas(), [])

    def test_probar_la_direccion_del_tunel(self):
        with Panel(paso="sin_router") as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.INVITAR)
            for contesta, nivel in ((False, "AVISO"), (True, "OK")):
                panel.tunel_contesta = contesta
                g.tocar("#otraCasa .btn:has-text('Probar')")
                g.p.locator(f"#otraCasa .alerta.{nivel}").wait_for()
            self.assertEqual(panel.enviadas("/api/tunel/probar")[0], {"direccion": "los-primos.gl.joinmc.link", "puerto": "", "bedrock": False})
            self.assertEqual(g.problemas(), [])

    def test_los_pasos_del_tunel_se_marcan_solos(self):
        for tunel, hechos in (({}, 0), ({"puesto": True}, 1), ({"puesto": True, "prendido": True, "unido": True}, 3), ({"puesto": True, "unido": None}, 1)):
            with self.subTest(tunel), Panel(paso="sin_router", vacio=True) as panel, self.navegador.abrir(panel) as g:
                panel.tunel = {"puesto": False, "prendido": False, "unido": False, **tunel}
                g.tocar(pi.INVITAR)
                g.tocar(pi.USAR_TUNEL)
                g.p.locator(".pasos-tunel").wait_for()
                self.assertEqual(g.p.locator(".paso-tunel.hecho").count(), hechos)

    def test_el_qr_es_para_celular_y_lleva_su_puerto(self):
        with Panel(bedrock={**pi.BEDROCK, "puerto": 19140}) as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("navigator.clipboard.writeText = t => { window.copiado = t; return Promise.resolve(); }")
            g.p.evaluate("() => { const f = dibujoQR; window.dibujoQR = (t, e) => { window.enQR = t; return f(t, e); }; }")
            g.tocar(pi.INVITAR)
            self.assertEqual(g.p.locator("#panelInvitar .qr").count(), 0)          # un celular no juega Java
            g.tocar("#tab-celular")
            g.p.locator("#panelInvitar .qr").wait_for()
            self.assertEqual(g.p.evaluate("window.enQR"), "minecraft://?addExternalServer=Los%20primos|192.168.1.50:19140")
            g.tocar("#panelInvitar .btn:has-text('Copiar invitación')")
            self.assertIn("Dirección: 192.168.1.50\nPuerto: 19140", g.p.evaluate("window.copiado"))
            self.assertNotIn("joinmc", g.p.evaluate("window.copiado"))

    def test_si_no_se_puede_copiar_lo_dice(self):
        """El sistema puede negar el portapapeles: entonces se avisa en vez de quedarse callado (o decir Copiado)."""
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(new Error('negado')); }")
            g.tocar(pi.INVITAR)
            g.tocar("#panelInvitar .btn:has-text('Copiar invitación')")
            g.p.locator("#avisos .aviso.mal", has_text="No se pudo copiar").wait_for(timeout=3000)
            self.assertEqual(g.p.locator("#avisos .aviso.bien", has_text="copiada").count(), 0)
            g.p.evaluate("() => { delete navigator.clipboard; Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true }); }")
            self.assertFalse(g.p.evaluate("alPortapapeles('x', 'Copiado.')"))         # sin portapapeles tampoco revienta

    def test_sin_consola_y_celular_no_hay_qr_y_se_activa_desde_ahi(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in pi.CELULAR:
                g.tocar(paso)
            self.assertEqual(g.p.locator("#panelInvitar .qr").count(), 0)
            g.p.locator("[data-cat=bedrock] .opcion-pc input").wait_for()                  # se activa ahi mismo

    def test_por_que_no_entra_y_arreglarlo(self):
        with Panel(paso="abierto") as panel, self.navegador.abrir(panel) as g:
            g.tocar(pi.INVITAR)
            g.p.locator("#porQue input").fill("Beto_99")
            g.tocar("#porQue .btn")
            g.tocar("#pag-invitar .alerta.AVISO .btn")                    # Dejar entrar a Beto_99
            self.assertIn("Beto_99", panel.jugadores["lista_blanca"])
            g.p.locator("#pag-invitar .alerta.OK", has_text="Tu servidor está bien").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_seguridad_se_arregla_con_su_boton(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in pi.ajuste("seguridad"):
                g.tocar(paso)
            g.tocar("#pag-seguridad .alerta.AVISO .btn")
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "arreglar", "id": "firewall_prender"})
            g.p.locator("#pag-seguridad .alerta.OK", has_text="Firewall de Windows").wait_for(state="attached")
            self.assertEqual(g.problemas(), [])

    def test_poner_el_pin_bloquear_y_abrir(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in pi.ajuste("seguridad"):
                g.tocar(paso)
            g.tocar("#cajaPin .btn")
            for campo in g.p.locator("#modal .campo-pin").all():
                campo.fill("4821")
            g.tocar(CONFIRMAR)
            g.tocar("#cajaPin .btn:has-text('Bloquear ahora')")
            g.p.locator("#formPin").wait_for()
            g.esperados.add("/api/pin")            # el PIN equivocado contesta con error
            self.assertFalse(g.p.locator("#app").is_visible())
            g.p.locator("#pinCampo").fill("0000")
            g.tocar("#pinBtn")
            g.p.locator("#pinError", has_text="no es").wait_for()
            g.p.locator("#pinCampo").fill("4821")
            with g.p.expect_navigation():          # la pagina empieza de nuevo, ya sin tapar
                g.p.locator("#pinBtn").click()
            g.p.locator("#app").wait_for()
            g.quieta()
            self.assertEqual(panel.el_pin, "4821")
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
