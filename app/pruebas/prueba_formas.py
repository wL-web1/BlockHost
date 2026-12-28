# revisar: 240 s por prueba
# revisar: 1 por proceso
"""1.9.0: dejar BlockDeck como en versiones anteriores, las formas de Inicio, los deslizadores, los sonidos y Deshacer. Oculte lo que oculte la
persona, Inicio, Ajustes y un error grave siguen a la vista."""
import io
import os
import struct
import sys
import unittest
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gustos  # noqa: E402
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_personalizar import FIJO, GUARDADO, HUECOS_INICIO  # noqa: E402

PONER_TEMA = "n => { Temas.usar(Temas.lista().find(t => t.nombre === n), { anotarlo: false }); irA('inicio'); }"
SE_VE = "s => { const e = document.querySelector(s); return !!e && e.checkVisibility(); }"
UN_APAGAR = """() => { const h = document.querySelector('.hero [data-foco=prender-apagar]'), r = h?.getBoundingClientRect();
  return !!(h && h.checkVisibility() && r.bottom <= innerHeight) !== document.querySelector('#accionSrv').checkVisibility(); }"""
ESPIAR = "() => { window.sonaron = []; Sonidos.sonar = async e => { sonaron.push(e); }; Sonidos.poner({ si: true }); }"
ESTADOS = "l => { Sonidos.visto = null; sonaron.length = 0; for (const [st, n, c] of l) Sonidos.estado(st, n, c); return sonaron.slice(); }"


def wav(segundos, hz=8000):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(struct.pack("<h", 900) * int(hz * segundos))
    return b.getvalue()


class ConFormas(pi.ConNavegador):
    def abrir(self, g, lugar):
        g.p.evaluate("r => irA('ajustes/' + r)", lugar)
        g.quieta()


class PruebaComoAntes(ConFormas):
    def test_cada_version_anterior_se_reconoce_y_se_puede_deshacer(self):
        casos = {"Como la 1.7": ("botones", False, True), "Como la 1.6": ("botones", True, True), "Como la 1.5": ("nombre", False, False)}
        for modo in ("oscuro", "claro"):
            with Panel() as p, self.navegador.abrir(p, modo) as g:
                antes = g.p.evaluate(GUARDADO)
                for nombre, (encabezado, juntas, mineral) in casos.items():
                    with self.subTest(nombre, modo=modo):
                        g.p.evaluate(PONER_TEMA, nombre)
                        g.quieta()
                        self.assertEqual(g.problemas(), [])
                        self.assertEqual(g.p.evaluate(HUECOS_INICIO), [])
                        self.assertEqual(g.p.evaluate("Temas.puesto().nombre"), nombre)
                        self.assertEqual(g.p.evaluate("[document.body.dataset.encabezado, !!document.querySelector('.medidas-juntas')]"), [encabezado, juntas])
                        self.assertEqual(g.p.evaluate(SE_VE, ".hero-mineral"), mineral)
                        self.assertEqual(g.p.locator(".hero-acciones .btn:visible").all_inner_texts(), ["", "Reiniciar", "Apagar"])
                        self.assertEqual(g.p.locator(".btn-gigante").count(), 0)
                        self.assertGreaterEqual(g.p.locator(".tarjeta-entrar .fila-dir:visible").count(), 2)
                        self.assertTrue(g.p.evaluate(SE_VE, "#franja .franja-datos"))
                        gustos.revisar(g.p.evaluate("Temas.archivo(Temas.puesto())"))
                        g.p.locator("#avisos .aviso:not(.saliendo) .btn:has-text('Deshacer')").first.click()
                        g.quieta()
                        self.assertEqual(g.p.evaluate(GUARDADO), antes)
                        self.assertEqual(g.p.locator(".btn-gigante").count(), 1)

    def test_los_botones_de_antes_hacen_lo_mismo(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate(PONER_TEMA, "Como la 1.7")
            g.quieta()
            g.tocar(".hero-acciones [aria-label='Buscar problemas']")
            self.assertTrue(p.enviadas("/api/diagnostico") is not None)
            self.assertEqual(g.p.locator(".hero [data-foco=prender-apagar]").count(), 1)


class PruebaFormasDeInicio(ConFormas):
    def test_cada_opcion_se_ve_bien(self):
        casos = [{"encabezado": e, "encabezadoLugar": lugar, "comoEntrar": c, "medidas": m, "sepasLugar": s} for e, lugar, c, m, s in (
            ("gigante", "abajo", "lista", "barra", "arriba"), ("botones", "oculto", "grande", "juntas", "oculto"), ("nombre", "arriba", "lista", "compacta", "abajo"))]
        for modo in ("oscuro", "claro"):
            with Panel() as p, self.navegador.abrir(p, modo) as g:
                for d in casos:
                    with self.subTest(modo=modo, **d):
                        g.p.evaluate("d => { Gustos.poner(d); irA('inicio'); }", d)
                        g.quieta()
                        self.assertEqual(g.problemas(), [])
                        self.assertEqual(g.p.evaluate(HUECOS_INICIO), [])
                        self.assertEqual(g.p.evaluate(SE_VE, ".hero"), d["encabezadoLugar"] != "oculto")
                        abajo = g.p.evaluate("!!(document.querySelector('.inicio-tarjetas').compareDocumentPosition(document.querySelector('.hero')) & 4)")
                        self.assertEqual(abajo, d["encabezadoLugar"] == "abajo")
                        self.assertTrue(g.p.evaluate(UN_APAGAR), "Apagar esta en el encabezado o en la barra, nunca en ninguno ni en los dos")
                        if d["encabezadoLugar"] == "abajo":
                            g.p.locator(".hero").scroll_into_view_if_needed()
                            g.p.wait_for_function("() => !document.querySelector('#accionSrv').checkVisibility()")

    def test_la_x_de_cerrar_no_parece_un_boton_con_ninguna_forma(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.locator(".btn.cerrar").first.wait_for()
            for estilo in ("pizarra", "cielo"):
                for forma in ("solido", "contorno", "relieve"):
                    with self.subTest(estilo=estilo, forma=forma):
                        g.p.evaluate("([e, f]) => { Apariencia.poner('estilo', e); Gustos.poner({ botonForma: f }); }", [estilo, forma])
                        g.quieta()
                        self.assertEqual(g.p.evaluate("(() => { const c = getComputedStyle(document.querySelector('.btn.cerrar')); return [c.backgroundImage, c.boxShadow, c.backgroundColor]; })()"),
                                         ["none", "none", "rgba(0, 0, 0, 0)"])

    def test_con_todo_oculto_un_error_grave_se_ve(self):
        with Panel(servidor="caido") as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ encabezadoLugar: 'oculto', sepasLugar: 'oculto', partesOcultas: PARTES_INICIO, menuOcultas: menuOcultables() }); Piezas.poner('inicio', []); Piezas.poner('arriba', []); irA('inicio')")
            g.quieta()
            self.assertEqual(g.p.evaluate(FIJO), {"logo": True, "inicio": True, "ajustes": True, "titulo": True, "avisos": True})
            self.assertTrue(g.p.evaluate(SE_VE, ".hero"))
            self.assertTrue(g.p.evaluate(SE_VE, ".diag.grave"))
            self.assertEqual(g.problemas(), [])

    def test_sin_conexion_sale_aunque_este_oculto(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ encabezadoLugar: 'oculto' })")
            self.assertFalse(g.p.evaluate(SE_VE, ".hero"))
            g.p.evaluate("PAGINAS.inicio.pintarSinConexion()")
            self.assertTrue(g.p.evaluate(SE_VE, ".hero .btn"))

    def test_ocultar_una_parte_desde_su_interruptor(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "tarjetas")
            g.tocar("[data-cat=tarjetas] .mas-detalles summary")
            for parte in ("mineral", "invitar"):
                g.tocar(f"[data-parte={parte}]")
            self.assertEqual(g.p.evaluate("Gustos.de('partesOcultas')"), ["mineral", "invitar"])
            g.p.evaluate("irA('inicio')")
            g.p.locator("#accionSrv").wait_for(state="hidden")          # el boton de arriba se va cuando ya se ve el grande
            self.assertEqual([g.p.evaluate(SE_VE, s) for s in (".hero-mineral", "#btnInvitar", ".srv-nombre")], [False, False, True])
            self.assertEqual(g.problemas(), [])

    def test_de_fabrica_salen_todas_las_direcciones_y_la_que_se_comparte_primero(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            filas = g.p.locator(".tarjeta-entrar .fila-dir .dir-valor").all_inner_texts()
            self.assertEqual(filas, ["los-primos.gl.joinmc.link", "192.168.1.50:25565"])
            self.assertEqual(g.p.locator(".tarjeta-entrar details").count(), 0)

    def test_la_foto_del_servidor_en_sus_tres_tamanos(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            for tamano, mide in (("grande", 96), ("enorme", 128), ("chica", 60)):
                for dibujo, donde in (("foto", ".foto-srv img"), ("mineral", ".hero-mineral > .mineral")):
                    with self.subTest(tamano=tamano, dibujo=dibujo):
                        g.p.evaluate("d => Gustos.poner(d)", {"fotoTamano": tamano, "dibujo": dibujo})
                        self.assertEqual(g.p.evaluate("s => Math.round(document.querySelector(s).getBoundingClientRect().width)", donde), mide)
                self.assertEqual(g.problemas(), [])

    def test_ocultar_partes_no_quita_editar_ni_lo_grave(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ partesOcultas: ['direcciones', 'quienes'] })")
            for como in ("grande", "lista"):
                with self.subTest(como):
                    g.p.evaluate("c => { Gustos.poner({ comoEntrar: c }); const m = PAGINAS.inicio.masDirs.querySelector('details'); if (m) m.open = true; }", como)
                    self.assertTrue(g.p.evaluate("PAGINAS.inicio.btnEditar.checkVisibility()"))
            g.p.evaluate("vaciar(PAGINAS.inicio.entranCaja, el('span', { class: 'pill critico' }, 'x'))")
            self.assertTrue(g.p.evaluate(SE_VE, ".entran .pill.critico"))

    def test_cada_parte_de_la_lista_existe_en_inicio(self):
        """Una parte sin su regla en app.css seria un interruptor que no hace nada."""
        with open(os.path.join(os.path.dirname(os.path.abspath(gustos.__file__)), "web", "app.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertEqual([p for p in gustos.PARTES if f"[data-sin~={p}]" not in css], [])


class PruebaDeslizadores(ConFormas):
    def test_se_ve_al_moverlo_y_vuelve_al_estilo(self):
        mide = "() => { const s = getComputedStyle(document.querySelector('.tarjeta-entrar')); return [s.borderRadius, s.borderTopWidth, s.boxShadow !== 'none']; }"
        with Panel() as p, self.navegador.abrir(p) as g:
            de_fabrica = g.p.evaluate(mide)
            self.abrir(g, "formas")
            for clave, v in (("redondeo", "20"), ("borde", "3"), ("sombra", "80")):
                g.p.locator(f"input[data-medida={clave}]").fill(v)
            self.assertEqual(g.p.evaluate(mide), ["20px", "3px", True])
            self.assertEqual(g.problemas(), [])
            g.tocar("[data-cat=formas] .btn:has-text('Volver a como venía')")
            self.assertEqual(g.p.evaluate(mide), de_fabrica)
            self.assertEqual(g.p.evaluate("localStorage.getItem('gustos')"), None)

    def test_con_teclado(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "formas")
            g.p.locator("input[data-medida=aire]").focus()
            g.p.keyboard.press("ArrowRight")
            self.assertEqual(g.p.evaluate("Gustos.de('aire')"), 18)

    def test_lo_nuevo_pide_la_1_9_y_lo_demas_no(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            version = "d => { localStorage.removeItem('gustos'); Gustos.poner(d); return Temas.archivo({ nombre: 'a', datos: Temas.ahora() }).version; }"
            for d, v in (({}, 2), ({"iconos": "bloques", "tipo": "pc"}, 2), ({"iconos": "minerales"}, 3), ({"iconos": "tecnico"}, 2), ({"iconos": "fichas"}, 4), ({"iconos": "color"}, 2), ({"tipo": "clara"}, 3), ({"redondeo": 0}, 3), ({"partesOcultas": ["datos"]}, 3), ({"sonido": "retro"}, 3)):
                with self.subTest(d):
                    self.assertEqual(g.p.evaluate(version, d), v)


class PruebaLetras(ConFormas):
    def test_cada_letra_viene_incluida_y_tiene_lo_que_usa_el_español(self):
        letras = {"redonda": "Nunito", "clara": "Atkinson Hyperlegible Next", "moderna": "Space Grotesk", "bloques": "Jersey 20"}
        with Panel() as p, self.navegador.abrir(p) as g:
            for tipo, nombre in letras.items():
                with self.subTest(tipo):
                    g.p.evaluate("t => Gustos.poner({ tipo: t })", tipo)
                    self.assertTrue(g.p.evaluate("async n => { await document.fonts.load(`16px \"${n}\"`, 'ñÑáéíóúü¿¡ãõç'); return document.fonts.check(`16px \"${n}\"`) && getComputedStyle(document.body).fontFamily.includes(n); }", nombre))
        carpeta = os.path.join(os.path.dirname(os.path.abspath(gustos.__file__)), "web", "fuentes")
        archivos = os.listdir(carpeta)
        for f in archivos:
            if f.endswith(".woff2"):
                with open(os.path.join(carpeta, f"LICENCIA-{f[:-6]}.txt"), encoding="utf-8") as lic:
                    self.assertIn("Open Font License", lic.read())
        self.assertLess(sum(os.path.getsize(os.path.join(carpeta, f)) for f in archivos), 1_000_000)


class PruebaDeshacer(ConFormas):
    ESPERAR = "async () => { await new Promise(r => setTimeout(r, CAMBIO_JUNTA_MS + 100)); }"

    def test_atras_y_adelante_con_botones_y_teclas(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "formas")
            atras, adelante = (g.p.locator(f".cambios-gusto .btn:has-text('{t}')") for t in ("Deshacer", "Rehacer"))
            self.assertEqual((atras.is_enabled(), adelante.is_enabled()), (False, False))
            fotos = [g.p.evaluate(GUARDADO)]
            for cambio in ("Gustos.poner({ iconos: 'bloques' })", "Apariencia.poner('acento', 'rosa')", "Piezas.quitar('inicio', 'ram')", "Temas.usar(Temas.lista().find(t => t.nombre === 'Nether'))", "aplicarTema('claro')"):
                g.p.evaluate(cambio)
                self.assertTrue(atras.is_enabled())
                g.p.evaluate(self.ESPERAR)
                fotos.append(g.p.evaluate(GUARDADO))
            self.assertEqual(g.p.evaluate("CambiosGusto.atras.length"), 5)
            for foto in reversed(fotos[1:-1]):
                atras.click()
                self.assertEqual(g.p.evaluate(GUARDADO), foto)
            g.p.keyboard.press("Control+z")
            self.assertEqual(g.p.evaluate(GUARDADO), fotos[0])
            self.assertFalse(atras.is_enabled())
            g.p.keyboard.press("Control+y")
            self.assertEqual(g.p.evaluate(GUARDADO), fotos[1])
            for foto in fotos[2:]:
                adelante.click()
                self.assertEqual(g.p.evaluate(GUARDADO), foto)
            self.assertFalse(adelante.is_enabled())
            g.quieta()
            self.assertEqual(g.problemas(), [])

    def test_arrastrar_es_un_solo_cambio_y_uno_nuevo_borra_el_rehacer(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "formas")
            g.p.evaluate("for (let i = 1; i < 20; i++) Gustos.poner({ redondeo: i })")
            g.p.evaluate(self.ESPERAR)
            self.assertEqual(g.p.evaluate("CambiosGusto.atras.length"), 1)
            g.p.evaluate("CambiosGusto.deshacer()")
            self.assertEqual(g.p.evaluate("[Gustos.de('redondeo'), CambiosGusto.adelante.length]"), ["", 1])
            g.p.evaluate("Gustos.poner({ iconos: 'bloques' }); CambiosGusto.rehacer()")
            self.assertEqual(g.p.evaluate("[Gustos.de('redondeo'), Gustos.de('iconos')]"), ["", "bloques"])

    def test_al_escribir_control_z_es_del_texto(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "formas")
            g.p.evaluate("Gustos.poner({ iconos: 'bloques' })")
            g.p.evaluate("() => { const i = document.createElement('input'); i.id = 'escribo'; document.querySelector('.contenido').append(i); i.focus(); }")
            g.p.keyboard.press("Control+z")
            self.assertEqual(g.p.evaluate("Gustos.de('iconos')"), "bloques")


class PruebaSonidos(ConFormas):
    def test_vienen_apagados_y_callados(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("() => { window.sonaron = []; Sonidos.sonar = async e => { sonaron.push(e); }; }")
            g.p.evaluate("['prender', 'fallo'].forEach(e => Sonidos.tocar(e))")
            self.assertEqual(g.p.evaluate("[sonaron, Sonidos.todo().si, Piezas.ids('arriba').includes('sonido')]"), [[], False, False])

    def test_suena_cada_cosa_una_vez_y_al_abrir_nada(self):
        casos = [([["linea", ["Ana"]]], []), ([["apagado", []], ["iniciando", []], ["linea", []]], ["prender"]), ([["linea", []], ["lento", []], ["linea", []]], []),
                 ([["linea", ["Ana"]], ["apagado", []]], ["apagar"]), ([["linea", []], ["durmiendo", []], ["apagado", []]], ["apagar"]), ([["linea", ["Ana"]], ["linea", ["Ana", "Beto"]], ["linea", ["Beto"]]], ["entra"]),
                 ([["linea", []], ["caido", []], ["caido", []]], ["fallo"]), ([["caido", []], ["apagado", []]], []), ([["apagado", []], ["linea", ["Ana"]]], ["prender"])]
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate(ESPIAR)
            for estados, suena in casos:
                with self.subTest(estados):
                    self.assertEqual(g.p.evaluate(ESTADOS, estados), suena)
            # lento no trae nombres, y con mucha gente la lista es una muestra: nadie entro
            self.assertEqual(g.p.evaluate(ESTADOS, [["linea", ["Ana"]], ["lento", []], ["linea", ["Ana"]]]), [])
            self.assertEqual(g.p.evaluate(ESTADOS, [["linea", ["Ana"], 20], ["linea", ["Beto"], 20], ["linea", ["Caro"], 21]]), ["entra"])
            self.assertEqual(g.p.evaluate("[0, 5, 5, 9].map(n => { sonaron.length = 0; if (!n) Sonidos.ultimoRespaldo = null; Sonidos.respaldo(n); return sonaron.join(); })"), ["", "respaldo", "", "respaldo"])
            g.p.evaluate("Sonidos.poner({ no: ['entra'] })")
            self.assertEqual(g.p.evaluate(ESTADOS, casos[5][0]), [])

    def test_prenderlos_pone_el_boton_que_los_calla(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "sonidos")
            g.tocar("[data-cat=sonidos] .ajustes-rejilla .interruptor")
            boton = g.p.locator(".barra-sup [data-pieza='arriba/sonido']")
            self.assertEqual(boton.get_attribute("aria-label"), "Silenciar los sonidos")
            self.assertEqual(g.problemas(), [])
            self.assertEqual(g.p.evaluate("CambiosGusto.atras.length"), 0)          # Deshacer no deja los sonidos puestos y sin su boton
            boton.click()
            self.assertEqual((g.p.evaluate("Sonidos.todo().si"), boton.get_attribute("aria-label")), (False, "Volver a oír los sonidos"))
            g.p.evaluate("Piezas.quitar('arriba', 'sonido'); PanelSonidos.ponerBoton()")          # si la persona lo quito, no vuelve solo
            self.assertEqual(boton.count(), 0)

    def test_los_tres_paquetes_suenan_de_verdad(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "sonidos")
            g.tocar("[data-evento=entra] .btn:has-text('Escuchar')")
            for paquete in gustos.OPCIONES["sonido"]:
                with self.subTest(paquete):
                    g.p.evaluate("p => Gustos.poner({ sonido: p })", paquete)
                    picos = g.p.evaluate("""async () => { const r = []; for (const [e] of EVENTOS_SONIDO) { const a = new OfflineAudioContext(1, 44100 * 1.5, 44100), v = a.createGain(); v.connect(a.destination);
                      Sonidos.notas(a, v, e); const d = (await a.startRendering()).getChannelData(0); r.push(d.reduce((m, x) => Math.max(m, Math.abs(x)), 0)); } return r; }""")
                    self.assertEqual(len(picos), 5)
                    for pico in picos:
                        self.assertTrue(.05 < pico <= 1.0, picos)          # se oye y no se satura
            self.assertEqual(g.problemas(), [])

    def test_un_sonido_propio_se_queda_en_esta_pc(self):
        poner = lambda g, nombre, datos: (g.p.locator("[data-evento=entra] input[type=file]").set_input_files({"name": nombre, "mimeType": "audio/wav", "buffer": datos}), g.quieta())
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "sonidos")
            for nombre, datos, dice in (("no.wav", b"hola", "no es un sonido"), ("largo.wav", wav(6), "5 segundos"), ("grande.wav", wav(2, 200_000), "500 KB")):
                with self.subTest(nombre):
                    poner(g, nombre, datos)
                    g.p.locator("[data-evento=entra] .error-campo", has_text=dice).wait_for()
                    self.assertEqual(g.p.evaluate("Object.keys(Sonidos.propios)"), [])
            poner(g, "timbre.wav", wav(.3))
            g.p.locator("[data-evento=entra]", has_text="timbre.wav").wait_for()
            self.assertEqual(g.problemas(), [])
            self.assertNotIn("timbre", g.p.evaluate("JSON.stringify(Temas.archivo({ nombre: 'a', datos: Temas.ahora() }))"))
            with g.p.expect_navigation():
                g.p.reload()
            g.quieta()
            g.p.wait_for_function("Sonidos.propios.entra?.nombre === 'timbre.wav'")
            self.abrir(g, "sonidos")
            g.tocar("[data-cat=sonidos] > .pie-cat .btn")
            g.p.wait_for_function("!Object.keys(Sonidos.propios).length")
            self.assertEqual(g.p.evaluate("ArchivosSonido.leer('entra').then(v => v ?? null)"), None)
            self.assertEqual([r for r in p.enviadas("/api/accion")], [])


if __name__ == "__main__":
    unittest.main()
