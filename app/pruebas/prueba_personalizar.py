# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Plan 4, fases 7 a 12: Ajustes > Personalizar. El menu, Inicio, la franja, la barra, los colores y el fondo a tu gusto; guardarlo en un
archivo y traerlo en otra PC. Lo que no se puede quitar (logo y nombre, Inicio y Ajustes, los avisos) no se pierde nunca."""
import itertools
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
import prueba_apariencia as pa  # noqa: E402 (el modulo: importar su clase de prueba la correria aqui otra vez)
from prueba_apariencia import CORTADOS, MINIMA  # noqa: E402
from prueba_css import contraste, encima, rgb  # noqa: E402

TEXTO, ICONO = 4.5, 3
PERSONALIZAR = "ajustes/letra"
MENU_VISIBLE = "() => [...document.querySelectorAll('#menu button[data-pag]')].filter(b => b.checkVisibility()).map(b => b.dataset.pag)"
# lo que nunca se puede quitar: el logo y el nombre de la app, Inicio y Ajustes en el menu, el titulo
FIJO = """() => ({ logo: document.querySelector('.riel-logo[alt=BlockDeck]').checkVisibility(),
  inicio: document.querySelector('#menu [data-pag=inicio]').checkVisibility(), ajustes: document.querySelector('#menu [data-pag=ajustes]').checkVisibility(),
  titulo: document.querySelector('#tituloPag').checkVisibility(), avisos: !!document.querySelector('#avisos') })"""
GUARDADO = "() => Object.fromEntries(['tema', 'idioma', 'acento', 'letra', 'espacio', 'aero', 'estilo', 'piezas', 'gustos', 'fondoImagen'].map(k => [k, localStorage.getItem(k)]))"
# las tarjetas de Inicio llenan cada renglon: ninguna queda a medias junto a un hueco, ninguna se sale
HUECOS_INICIO = """() => { const g = document.querySelector('.inicio-tarjetas'), borde = g.getBoundingClientRect(), filas = {};
  for (const c of g.children) if (c.checkVisibility()) { const r = c.getBoundingClientRect(); (filas[Math.round(r.top)] ??= []).push(r); }
  return Object.values(filas).flatMap(f => { const der = Math.max(...f.map(r => r.right)), izq = Math.min(...f.map(r => r.left));
    return borde.right - der > 4 || izq - borde.left > 4 || der > borde.right + 1 ? ['renglon a medias: ' + f.length] : []; }); }"""
# cada dato de la franja entra entero
FRANJA_CORTA = """() => { const f = document.querySelector('#franja'), caja = f.getBoundingClientRect(), mal = [];
  if (f.scrollWidth > f.clientWidth + 1) mal.push('la franja se mueve de lado');
  for (const e of f.querySelectorAll('.franja-datos > *')) { const r = e.getBoundingClientRect();
    if (e.checkVisibility() && (r.right > caja.right + 1 || r.left < caja.left - 1 || e.scrollWidth > e.clientWidth + 1)) mal.push('no cabe: ' + e.textContent.trim().slice(0, 30)); }
  return mal; }"""
TITULO_CORTADO = "() => { const t = document.querySelector('#tituloPag'); return !t.checkVisibility() || t.scrollWidth > t.clientWidth + 1 || t.getBoundingClientRect().width < 60; }"
# el color ya calculado de cada letra (color-mix incluido): se pinta en un elemento y se lee como rgb
LETRAS = """() => ['--texto', '--suave', '--tenue'].map(t => { const e = document.createElement('span'); e.style.color = `var(${t})`; document.body.append(e);
  const c = getComputedStyle(e).color; e.remove(); return c; })"""
TODOS_FRANJA = ["gente", "ritmo", "cpu", "ram", "temp", "disco", "hace", "hora"]


def color_css(texto):
    """rgb(...) o, si salio de un color-mix, color(srgb 0-1 ...)"""
    c = rgb(texto)
    return tuple(x * 255 for x in c[:3]) + (c[3],) if texto.startswith("color(srgb") else c


def archivo(datos, nombre="mis-gustos.json"):
    texto = datos if isinstance(datos, str) else json.dumps(datos)
    return {"name": nombre, "mimeType": "application/json", "buffer": texto.encode("utf-8")}


def bueno(**cambios):
    d = {"blockhost": "personalizacion", "version": 1,
         "apariencia": {"tema": "claro", "idioma": "es", "acento": "verde", "letra": "grande", "espacio": "normal", "aero": "suave", "estilo": "cielo"},
         "inicio": {"orden": ["mundo", "pc"], "ocultas": ["pasos"], "anchos": {"pc": "media"}},
         "gustos": {"menuOrden": ["consola"], "menuOcultas": ["mundo"], "fondo": "degradado", "esquinas": "rectas", "franjaOcultas": ["disco"], "barraOcultas": ["hora"]}}
    return {**d, **cambios}



def nuevo(**cambios):
    return {"blockdeck": "tema", "version": 2, "nombre": "Uno", "piezas": {"inicio": [["mundo", 4]], "abajo": []}, "gustos": {"menuLugar": "abajo"}, **cambios}


PIXELES = """async b => { const d = Uint8Array.from(atob(b), c => c.charCodeAt(0)); const f = await createImageBitmap(new Blob([d], { type: 'image/png' }));
  const c = document.createElement('canvas'); c.width = f.width; c.height = f.height; const x = c.getContext('2d'); x.drawImage(f, 0, 0);
  const w = f.width, h = f.height;
  return [[w >> 1, h >> 1], [w >> 2, Math.floor(h / 5)], [w - 20, h - 20]].map(([px, py]) => [[px, py], Array.from(x.getImageData(px, py, 1, 1).data.slice(0, 3))]); }"""


def pixeles(pagina, png):
    """[(punto, (r, g, b))] de tres puntos de una captura: el centro, arriba a la izquierda y la esquina de abajo. Sin librerias de imagen."""
    import base64
    return [(tuple(p), tuple(c)) for p, c in pagina.evaluate(PIXELES, base64.b64encode(png).decode())]

class ConPersonalizar(pi.ConNavegador):
    def abrir_personalizar(self, g, pieza="letra"):
        g.p.evaluate("r => irA(r)", "ajustes/" + pieza)
        g.quieta()

    def traer(self, g, datos):
        g.p.locator("[data-cat=temas] input[type=file]").set_input_files(archivo(datos))
        g.quieta()

    def aceptar(self, g):
        g.tocar("#modal .botones .btn:last-child")
        g.p.locator("#avisos", has_text="Tema puesto").wait_for()
        g.quieta()


# ---------------------------------------------------------------- 7: menu
class PruebaMenu(ConPersonalizar):
    def test_orden_y_ocultas_siguen_al_recargar_y_el_buscador_llega(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir_personalizar(g, "menu")
            g.tocar("[aria-label='Mostrar en el menú: Mundo']")
            g.tocar("[data-zona=menu] [data-id=consola] .nombre")
            for _ in range(4):
                g.tocar("[data-zona=menu] [aria-label='Subir: Consola']")
            self.assertTrue(g.p.locator("[data-zona=menu] [aria-label='Subir: Consola']").is_disabled())
            g.tocar("[aria-label='Mostrar en el menú: Ayuda']")
            esperado = ["inicio", "consola", "jugadores", "contenido", "deshacer", "ayudantes", "ajustes"]
            self.assertEqual(g.p.evaluate(MENU_VISIBLE), esperado)
            with g.p.expect_navigation():
                g.p.reload()
            g.quieta()
            self.assertEqual(g.p.evaluate(MENU_VISIBLE), esperado)
            # lo oculto se sigue encontrando, y se llega
            self.assertIn("mundo", g.p.evaluate("[...new Set(Buscador.buscar('Mundo', Buscador.indice()).map(x => x.ruta.split('/')[0]))]"))
            g.p.keyboard.press("Control+k")
            g.p.locator("#modal .buscador input").fill("Mundos")
            g.p.keyboard.press("Enter")
            g.quieta()
            self.assertEqual(g.p.evaluate("actual"), "mundo")
            self.assertEqual(g.p.evaluate(FIJO), {"logo": True, "inicio": True, "ajustes": True, "titulo": True, "avisos": True})
            self.assertEqual(g.problemas(), [])

    def test_inicio_y_ajustes_no_se_ocultan_ni_a_mano(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("localStorage.setItem('gustos', JSON.stringify({ menuOcultas: ['inicio', 'ajustes'], menuOrden: ['ajustes', 'nada'] })); Gustos.aplicar()")
            self.assertEqual(g.p.evaluate(MENU_VISIBLE)[0], "inicio")
            self.assertEqual(g.p.evaluate(MENU_VISIBLE)[-1], "ajustes")
            self.assertEqual(len(g.p.evaluate(MENU_VISIBLE)), 9)

    def test_con_nombres_cabe_en_la_ventana_mas_chica_con_letra_grande(self):
        for idioma in ("es", "en", "pt"):
            with self.subTest(idioma), Panel() as p, self.navegador.abrir(p, idioma=idioma, tamano=MINIMA) as g:
                g.p.evaluate("Apariencia.poner('letra', 'enorme'); Gustos.poner({ menuNombres: 'siempre' })")
                g.quieta()
                self.assertGreater(g.p.evaluate("document.querySelector('.riel').getBoundingClientRect().width"), 120)
                self.assertEqual(g.p.evaluate(CORTADOS), [])
                self.assertFalse(g.p.evaluate(TITULO_CORTADO))
                self.assertEqual(g.problemas(), [])


# ---------------------------------------------------------------- 8: tarjetas de Inicio
class PruebaInicio(ConPersonalizar):
    def test_las_nuevas_muestran_lo_suyo_y_el_respaldo_se_hace(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Piezas.poner('inicio', [['respaldo', 4], ['mundo', 2]])")
            g.p.evaluate("TarjetasNuevas.leidas = {}; TarjetasNuevas.cargar()")
            mundo = g.p.locator(".inicio-tarjetas .tarjeta:has(h2:text-is('Mundo')) .dato-grande")
            mundo.wait_for()
            self.assertEqual(mundo.text_content(), g.p.evaluate("TarjetasNuevas.mundos.mundo_activo"))
            resp = g.p.locator(".inicio-tarjetas .tarjeta:has(h2:text-is('Último respaldo'))")
            resp.locator(".tira-dato").first.wait_for()
            resp.locator(".btn:has-text('Respaldar ahora')").click()
            g.p.locator("#avisos", has_text="Respaldo creado").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_quien_solo_mira_no_hace_respaldos_y_ayudantes_solo_el_dueno(self):
        with Panel(modo="agente", permiso="mirar") as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Piezas.poner('inicio', [['respaldo', 4], ['ayudantes', 2]])")
            self.assertFalse(g.p.locator(".inicio-tarjetas .btn:has-text('Respaldar ahora')").is_visible())
            self.assertFalse(g.p.locator(".inicio-tarjetas .tarjeta:has(h2:text-is('Ayudantes conectados'))").is_visible())
        with Panel(modo="agente") as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Piezas.poner('inicio', [['ayudantes', 2]]); TarjetasNuevas.leidas = {}; TarjetasNuevas.cargar()")
            tarjeta = g.p.locator(".inicio-tarjetas .tarjeta:has(h2:text-is('Ayudantes conectados'))")
            tarjeta.locator(".fila-item").first.wait_for()
            self.assertEqual(tarjeta.locator(".fila-item").count(), len([x for x in p.pcs if x["id"] != "local"]))
            self.assertEqual(g.problemas(), [])


# ---------------------------------------------------------------- 9 y 10: franja y barra
class PruebaFranjaYBarra(ConPersonalizar):
    def test_cada_combinacion_de_la_franja_cabe(self):
        for idioma in ("es", "en", "pt"):
            for letra in ("normal", "enorme"):
                with self.subTest(idioma=idioma, letra=letra), Panel() as p, self.navegador.abrir(p, idioma=idioma, tamano=MINIMA) as g:
                    g.p.evaluate("v => Apariencia.poner('letra', v)", letra)
                    for n in range(1, len(TODOS_FRANJA) + 1):
                        for si in itertools.combinations(TODOS_FRANJA, n):
                            g.p.evaluate("o => Piezas.poner('abajo', o)", list(si))
                            self.assertEqual(g.p.evaluate(FRANJA_CORTA), [], si)
                            self.assertEqual(g.p.locator("#franja").is_visible(), si != ("temp",))          # esta PC no dice la temperatura: sola no hay nada que mostrar
                    self.assertEqual(g.problemas(), [])

    def test_la_barra_con_todo_o_nada_no_corta_el_titulo(self):
        for idioma in ("es", "en", "pt"):
            for ocultos in ([], ["buscar", "conexion", "hora", "estado", "prender"]):
                with self.subTest(idioma=idioma, ocultos=ocultos), Panel() as p, self.navegador.abrir(p, idioma=idioma, tamano=MINIMA) as g:
                    g.p.evaluate("o => { Apariencia.poner('letra', 'enorme'); Piezas.poner('arriba', PIEZAS_NORMAL.arriba.filter(i => !o.includes(i))); }", ocultos)
                    for lugar in ("inicio", "jugadores/estadisticas", PERSONALIZAR):
                        g.p.evaluate("r => irA(r)", lugar)
                        g.quieta()
                        self.assertFalse(g.p.evaluate(TITULO_CORTADO), lugar)
                        self.assertEqual(g.p.evaluate("document.querySelectorAll('.barra-sup .por-gusto').length"), len(ocultos))
                    if ocultos:          # sin el boton, Ctrl+K abre igual
                        g.p.keyboard.press("Control+k")
                        g.p.locator("#modal .buscador input").wait_for()
                    self.assertEqual(g.problemas(), [])


# ---------------------------------------------------------------- 11: colores y fondo
class PruebaColores(ConPersonalizar):
    COLORES = ["#ffff00", "#ffffff", "#000000", "#4cb4f5", "#ff00ff", "#7f7f7f", "#003300", "#e0e0e0"]

    def medir(self, g):
        v = g.p.evaluate("() => { const s = getComputedStyle(document.body); return Object.fromEntries(['--acento', '--acento-hover', '--acento-presionado', "
                         "'--sobre-acento', '--acento-tenue', '--fondo', '--sup', '--sup2', '--sup3', '--consola-fondo', '--texto', '--suave', '--riel', '--brillo-btn']"
                         ".map(t => [t, s.getPropertyValue(t).trim()])); }")
        color = lambda t: rgb(v[t])
        acento, sobre = color("--acento"), color("--sobre-acento")
        pares = [(f"acento sobre {f}", acento, color(f), TEXTO) for f in ("--fondo", "--sup", "--sup2", "--sup3", "--consola-fondo")]
        for f in ("--sup", "--sup2"):
            tinte = encima(color("--acento-tenue"), color(f))
            pares += [(f"acento sobre su tinte en {f}", acento, tinte, TEXTO), (f"texto sobre el tinte en {f}", color("--texto"), tinte, TEXTO)]
        pares.append(("enlace con el raton encima", color("--acento-hover"), color("--sup"), TEXTO))
        brillo = pa.PruebaContraste().brillo(lambda t: v[t])
        for t in ("--acento", "--acento-hover", "--acento-presionado"):
            pares += [(f"letra sobre {t}", sobre, color(t), TEXTO), (f"letra sobre {t} con brillo", sobre, encima((255, 255, 255, brillo), color(t)), TEXTO)]
        pares.append(("icono de la seccion activa", acento, encima(acento[:3] + (.26,), color("--riel")), ICONO))
        return [f"{que}: {c:.2f}" for que, a, b, minimo in pares for c in [contraste(a, b)] if c < minimo - 0.02]

    def test_cualquier_color_propio_se_lee_en_los_dos_temas(self):
        for tema in ("claro", "oscuro"):
            with Panel() as p, self.navegador.abrir(p, tema) as g:
                for aero in ("", "nada", "suave", "mas"):          # "" = el estilo nuevo, que no tiene cielo
                    for c in self.COLORES:
                        with self.subTest(tema=tema, aero=aero, color=c):
                            g.p.evaluate("([a, c]) => { Apariencia.poner('estilo', a ? 'cielo' : 'pizarra'); Apariencia.poner('aero', a || 'suave'); Gustos.poner({ color: c }); }", [aero, c])
                            self.assertEqual(g.p.evaluate("document.body.dataset.acento"), "propio")
                            self.assertEqual(self.medir(g), [])

    def test_elegir_un_color_avisa_si_se_ajusto_y_un_color_de_la_lista_lo_quita(self):
        with Panel() as p, self.navegador.abrir(p, "claro") as g:
            self.abrir_personalizar(g)
            g.p.locator("[data-cat=letra] input[type=color]").evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('change')); }", "#ffff00")
            self.assertIn("oscurecí", g.p.locator(".nota-color").text_content())
            self.assertEqual(g.p.locator(".muestra-propia.activo").count(), 1)
            g.tocar("[data-cat=letra] .muestras button[data-valor=verde]")
            self.assertEqual(g.p.evaluate("[Gustos.de('color'), document.body.dataset.acento]"), ["", "verde"])
            self.assertEqual(g.p.locator(".nota-color").text_content(), "")

    def test_el_fondo_deja_leer_el_texto(self):
        """Se mira el fondo de verdad, ya pintado (con todo lo de encima escondido): ahi tiene que leerse el texto y lo suave."""
        poner_imagen = """async c => { const l = document.createElement('canvas'); l.width = 64; l.height = 64; const x = l.getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 64, 64);
          const b = await new Promise(r => l.toBlob(r, 'image/png')); Gustos.ponerImagen(await leerImagenFondo(new File([b], 'f.png', { type: 'image/png' }))); }"""
        for tema in ("claro", "oscuro"):
            with Panel() as p, self.navegador.abrir(p, tema) as g:
                for fondo, imagen in (("liso", None), ("degradado", None), ("imagen", "#ffffff"), ("imagen", "#000000"), ("imagen", "#ff00ff")):
                    with self.subTest(tema=tema, fondo=fondo, imagen=imagen):
                        if imagen:
                            g.p.evaluate(poner_imagen, imagen)
                        else:
                            g.p.evaluate("f => Gustos.poner({ fondo: f })", fondo)
                        self.assertEqual(g.p.evaluate("document.body.dataset.fondo"), fondo)
                        letras = [color_css(x) for x in g.p.evaluate(LETRAS)]
                        g.p.evaluate("v => document.querySelectorAll('body > *').forEach(e => { e.style.visibility = v; })", "hidden")
                        puntos = pixeles(g.p, g.p.screenshot())
                        g.p.evaluate("v => document.querySelectorAll('body > *').forEach(e => { e.style.visibility = v; })", "")
                        for punto, color in puntos:
                            detras = tuple(color) + (1.0,)
                            for letra in letras:
                                self.assertGreaterEqual(contraste(letra, detras), TEXTO, (punto, detras, letra))

    def test_sobre_una_foto_ninguna_letra_va_suelta(self):
        """Cuadros blancos y negros de fondo, lo peor que hay: detras de cada letra tiene que haber algo que tape la foto."""
        damero = """async () => { const l = document.createElement('canvas'); l.width = 640; l.height = 400; const x = l.getContext('2d');
          for (let i = 0; i < 16; i++) for (let j = 0; j < 10; j++) { x.fillStyle = (i + j) % 2 ? '#fff' : '#000'; x.fillRect(i * 40, j * 40, 40, 40); }
          const b = await new Promise(r => l.toBlob(r, 'image/png')); Gustos.ponerImagen(await leerImagenFondo(new File([b], 'f.png', { type: 'image/png' }))); }"""
        sueltas = """() => {
          const tapa = c => { const n = c.match(/[\\d.]+/g).map(Number); return c.startsWith('color(') ? (c.includes('/') ? n.at(-1) : 1) : n.length > 3 ? n[3] : 1; };
          const detras = e => { let deja = 1; for (; e && e !== document.body; e = e.parentElement) for (const s of [null, '::before']) { const c = getComputedStyle(e, s);
            if (!s || e.matches('.barra-sup')) deja *= 1 - tapa(c.backgroundColor); } return 1 - deja; };
          const w = document.createTreeWalker(document.querySelector('#app'), NodeFilter.SHOW_TEXT), malas = [];
          while (w.nextNode()) { const t = w.currentNode.data.trim(), p = w.currentNode.parentElement;
            if (t && p.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && !p.closest('.visualmente-oculto, svg, option') && p.getBoundingClientRect().width && detras(p) < .88) malas.push(t.slice(0, 60)); }
          return malas; }"""
        for tema in ("claro", "oscuro"):
            with Panel() as p, self.navegador.abrir(p, tema) as g:
                g.p.evaluate(damero)
                for lugar in ("inicio", "invitar", "mundos", "mods", "copias", "ayudantes", "consola", "ayuda", "ajustes", "ajustes/pc", "ajustes/memoria", "ajustes/temas"):
                    with self.subTest(tema=tema, lugar=lugar):
                        g.p.evaluate("s => irA(s)", lugar)
                        g.quieta()
                        self.assertEqual(g.p.evaluate(sueltas), [])
                g.p.evaluate("Gustos.poner({ dibujo: 'mineral', encabezado: 'nombre' }); irA('inicio')")
                g.quieta()
                self.assertEqual(g.p.evaluate(sueltas), [])

    def test_la_foto_del_servidor_dice_el_estado_con_su_luz(self):
        luz = "getComputedStyle(document.querySelector('.foto-srv'), '::before').boxShadow"
        with Panel() as p, self.navegador.abrir(p) as g:
            ve = lambda s: g.p.locator(s).first.is_visible()
            self.assertEqual([ve(".foto-srv img"), ve(".hero-mineral .mineral"), ve(".hero .srv-img")], [True, False, False])
            luces = [g.p.evaluate("s => { PAGINAS.inicio.dibujar(s); return " + luz + "; }", st) for st in ("linea", "iniciando", "durmiendo", "caido")]
            self.assertEqual(len(set(luces)), 4)
            g.p.evaluate("PAGINAS.inicio.dibujar('apagado')")
            self.assertIn("grayscale", g.p.evaluate("getComputedStyle(document.querySelector('.foto-srv img')).filter"))
            g.p.evaluate("Gustos.poner({ dibujo: 'mineral' })")
            self.assertEqual([ve(".foto-srv img"), ve(".hero-mineral .mineral"), ve(".hero .srv-img")], [False, True, True])
            self.assertEqual(g.p.evaluate("Temas.archivo({ nombre: 'a', datos: { gustos: { dibujo: 'mineral' } } }).version"), 4)
            self.assertEqual(g.p.evaluate("Temas.archivo({ nombre: 'a', datos: { gustos: { redondeo: 9 } } }).version"), 3)
            self.assertEqual(g.p.evaluate("Temas.archivo({ nombre: 'a', datos: { gustos: { ancho: 'amplio' } } }).version"), 2)

    def test_entrar_con_contrasena_y_no_volver_a_ponerla(self):
        for marcada in (False, True):
            with self.subTest(marcada=marcada), Panel(modo="entrada") as p, self.navegador.abrir(p) as g:
                for paso in (*pi.OTRA_PC, "#bvIP", ("#lHost", "192.168.1.60"), ("#lUser", "walter"), ("#lPw", "bien")):
                    g.p.fill(*paso) if isinstance(paso, tuple) else g.tocar(paso)
                if marcada:
                    g.p.check("#lNoPedir")
                g.tocar("#lBtn")
                g.quieta()
                self.assertEqual(len(p.enviadas("/api/agente/activar_remoto") or []), int(marcada))
                self.assertFalse(g.p.is_checked("#lNoPedir"))

    def test_desde_otro_servidor_tampoco_se_vuelve_a_pedir(self):
        """Al entrar a otro servidor la pagina se recarga: lo que se marco se hace despues, una sola vez."""
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("bvIrALogin('remoto')")
            for campo in (("#lHost", "192.168.1.60"), ("#lUser", "walter"), ("#lPw", "bien")):
                g.p.fill(*campo)
            g.p.check("#lNoPedir")
            with g.p.expect_navigation():
                g.p.click("#lBtn")
            g.quieta()
            self.assertEqual(len(p.enviadas("/api/agente/activar_remoto")), 1)
            with g.p.expect_navigation():
                g.p.reload()
            g.quieta()
            self.assertEqual(len(p.enviadas("/api/agente/activar_remoto")), 1)

    def test_teletransportar_pide_los_tres_numeros(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("() => { irA('jugadores'); }")
            g.quieta()
            g.p.evaluate("() => { PAGINAS.jugadores.elegir = async () => 'Alex_MX'; PAGINAS.jugadores.teletransportar(); }")
            g.p.select_option("#modal select >> nth=0", "coords")
            y = g.p.locator("#modal input[type=number] >> nth=1")
            y.fill("")
            g.tocar("#modal .botones .btn:last-child")
            self.assertEqual((p.enviadas("/api/accion"), y.get_attribute("aria-invalid")), ([], "true"))
            y.fill("80")
            g.tocar("#modal .botones .btn:last-child")
            self.assertEqual(p.enviadas("/api/accion")[0]["destino"]["y"], 80)

    def test_en_grande_va_el_nombre_o_si_esta_prendido(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            letra = lambda: g.p.evaluate("['.srv-nombre', '.srv-estado'].map(s => parseFloat(getComputedStyle(document.querySelector('.hero ' + s)).fontSize))")
            nombre, estado = letra()
            self.assertGreater(nombre, estado)
            self.assertEqual(g.p.locator(".hero .srv-estado .pill").inner_text(), "Prendido")
            for d in ({"enGrande": "estado"}, {"partesOcultas": ["nombre"]}):          # sin nombre a la vista, el estado vuelve a ser lo grande
                with self.subTest(d):
                    g.p.evaluate("d => { Gustos.volver('inicio'); Gustos.poner(d); }", d)
                    nombre, estado = letra()
                    self.assertGreater(estado, nombre)
                    self.assertEqual(g.p.locator(".hero .srv-estado .pill").count(), 0)

    def test_el_numero_de_version_va_donde_se_elija(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            orden = lambda: g.p.evaluate("[...document.querySelectorAll('#menu > button')].slice(-3).map(b => b.dataset.pag || b.id)")
            for menu in ("izquierda", "abajo"):
                for lugar, va in (("ajustes", ["ayuda", "ajustes", "verApp"]), ("ayuda", ["verApp", "ayuda", "ajustes"])):
                    with self.subTest(menu=menu, lugar=lugar):
                        g.p.evaluate("d => Gustos.poner(d)", {"menuLugar": menu, "versionLugar": lugar})
                        self.assertEqual((orden(), g.p.locator("#verApp").is_visible()), (va, True))
            g.p.evaluate("Gustos.poner({ versionLugar: 'oculta' })")
            self.assertFalse(g.p.locator("#verApp").is_visible())
            g.p.evaluate("Actualizacion.info = { hay: true, nueva: '9.9.9' }; Actualizacion.pintarMenu()")
            self.assertTrue(g.p.locator("#verApp").is_visible())          # que hay una nueva se dice siempre

    def test_al_abrir_con_todo_en_la_barra_el_menu_sale_entero(self):
        """Una pieza de la barra que no se pudiera hacer al arrancar dejaba el menu a medias: la version encima de Inicio y el orden propio perdido."""
        with Panel() as p, self.navegador.abrir(p) as g:
            todas = g.p.evaluate("() => { const l = Object.keys(PIEZAS).filter(i => cabePieza('arriba', i)); localStorage.setItem('piezas', JSON.stringify({ arriba: l })); localStorage.setItem('gustos', JSON.stringify({ menuOrden: ['consola', 'mundo'] })); return l; }")
            self.assertIn("sonido", todas)
            g.p.reload()
            g.quieta()
            self.assertEqual(g.errores, [])
            menu = g.p.evaluate("[...document.querySelectorAll('#menu > button')].map(b => b.dataset.pag || b.id)")
            self.assertEqual((menu[1:4], menu[-3:]), (["inicio", "consola", "mundo"], ["ayuda", "ajustes", "verApp"]))
            self.assertEqual(g.p.evaluate("[...document.querySelectorAll('.barra-sup [data-pieza^=\"arriba/\"]')].map(e => e.dataset.pieza.slice(7))"), todas)

    def test_con_el_menu_arriba_la_version_no_estorba(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.assertTrue(g.p.locator("#verApp").is_visible())
            g.p.evaluate("Gustos.poner({ menuLugar: 'arriba' })")
            self.assertFalse(g.p.locator("#verApp").is_visible())
            g.p.evaluate("Actualizacion.info = { hay: true, nueva: '9.9.9' }; Actualizacion.pintarMenu()")
            self.assertTrue(g.p.locator("#verApp").is_visible())

    def test_una_imagen_se_reduce_y_una_mala_no_entra(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir_personalizar(g, "fondo")
            campo = g.p.locator("[data-cat=fondo] input[type=file]")
            antes = g.p.evaluate(GUARDADO)
            casos = [({"name": "notas.txt", "mimeType": "text/plain", "buffer": b"hola"}, "no es una imagen"),
                     ({"name": "falsa.png", "mimeType": "image/png", "buffer": b"esto no es un png"}, "No se pudo abrir"),
                     ({"name": "enorme.png", "mimeType": "image/png", "buffer": b"\x89PNG" + b"0" * (2 * 1024 * 1024 + 10)}, "más de 2 MB")]
            for f, dice in casos:
                with self.subTest(f["name"]):
                    campo.set_input_files(f)
                    g.p.locator("[data-cat=fondo] .error-campo", has_text=dice).wait_for()
                    self.assertEqual(g.p.evaluate(GUARDADO), antes)
            # una buena, grande: se achica a 1920 y queda de fondo
            lado = g.p.evaluate("""async () => { const c = document.createElement('canvas'); c.width = 3000; c.height = 1500;
              const x = c.getContext('2d'); x.fillStyle = '#336699'; x.fillRect(0, 0, 3000, 1500); x.fillStyle = '#ffcc00'; x.fillRect(100, 100, 800, 600);
              const b = await new Promise(r => c.toBlob(r, 'image/png')); const url = await leerImagenFondo(new File([b], 'foto.png', { type: 'image/png' }));
              Gustos.ponerImagen(url); const i = new Image(); i.src = url; await i.decode(); return [i.naturalWidth, i.naturalHeight, url.slice(0, 15)]; }""")
            self.assertEqual(lado[:2], [1920, 960])
            self.assertIn(lado[2], ("data:image/webp", "data:image/jpeg"))
            self.assertEqual(g.p.evaluate("document.body.dataset.fondo"), "imagen")
            self.assertIn("url(", g.p.evaluate("document.body.style.getPropertyValue('--fondo-imagen')"))
            self.assertEqual(g.p.evaluate("document.querySelectorAll('[style]').length > 0 && !document.querySelector('style:not([data-pw])')"), True)
            g.tocar("[aria-label='Quitar la imagen']")
            self.assertEqual(g.p.evaluate("[document.body.dataset.fondo, localStorage.getItem('fondoImagen')]"), [None, None])
            self.assertEqual(g.problemas(), [])

    def test_volver_a_como_venia_en_cada_parte(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ fondo: 'liso', ancho: 'amplio', menuNombres: 'nunca', menuOcultas: ['consola'], esquinas: 'rectas', color: '#ff0000' })")
            self.abrir_personalizar(g)
            for parte in ("fondo", "barras", "letra"):
                with self.subTest(parte):
                    self.abrir_personalizar(g, parte)
                    b = g.p.locator(f"[data-cat={parte}] .pie-cat .btn").first
                    self.assertIn("como venía", b.text_content())
                    b.click()
                    g.quieta()
                    self.assertTrue(b.is_disabled())
            self.assertIsNone(g.p.evaluate("localStorage.getItem('gustos')"))


# ---------------------------------------------------------------- 12: guardar, traer y volver
class PruebaArchivo(ConPersonalizar):
    def test_guardar_y_traer_en_otra_pc(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("d => { Gustos.poner(d); Apariencia.poner('acento', 'rosa'); Piezas.poner('inicio', [['mundo', 4], ['cpu', 2]]); Piezas.poner('abajo', []); }",
                         {"menuOcultas": ["consola"], "fondo": "liso", "color": "#336699"})
            self.abrir_personalizar(g, "temas")
            g.tocar("[data-cat=temas] .btn:has-text('Guardar en un archivo')")
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#avisos", has_text="Descargas").wait_for()
            datos = p.gustos_guardados
            self.assertEqual(datos["blockdeck"], "tema")
            self.assertEqual(datos["gustos"]["menuOcultas"], ["consola"])
            esta = g.p.evaluate(GUARDADO)
        with Panel() as p, self.navegador.abrir(p) as g:          # "otra PC": sin nada guardado
            self.abrir_personalizar(g, "temas")
            self.traer(g, datos)
            self.aceptar(g)
            ahora = g.p.evaluate(GUARDADO)
            quitar = lambda d: {k: v for k, v in d.items() if k != "idioma"}
            self.assertEqual(quitar(ahora), quitar(esta))
            self.assertEqual(g.p.evaluate("Piezas.distintas(Piezas.leer())"), datos["piezas"])
            self.assertNotIn("consola", g.p.evaluate(MENU_VISIBLE))
            self.assertEqual(g.p.evaluate("[document.body.dataset.fondo, document.body.dataset.acento]"), ["liso", "propio"])
            self.assertEqual(g.problemas(), [])

    def test_un_archivo_de_la_1_6_sigue_valiendo(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir_personalizar(g, "temas")
            self.traer(g, bueno())
            self.aceptar(g)
            d = g.p.evaluate("Piezas.leer()")
            self.assertEqual(d["inicio"][:5], [["mundo", 2], ["cpu", 1], ["ram", 1], ["temp", 1], ["disco", 1]])
            self.assertNotIn("pasos", [i for i, _ in d["inicio"]])
            self.assertEqual((d["arriba"], "disco" in d["abajo"]), (["buscar", "conexion", "estado", "prender"], False))
            self.assertEqual(g.p.evaluate("Object.keys(JSON.parse(localStorage.getItem('gustos'))).sort()"), ["esquinas", "fondo", "menuOcultas", "menuOrden"])
            self.assertEqual(g.problemas(), [])

    def test_un_archivo_malo_no_cambia_nada(self):
        malos = {
            "roto": "{ esto no es",
            "otra cosa": {"hola": 1},
            "claves de mas": bueno(extra={"x": 1}),
            "clave de mas adentro": bueno(gustos={"fondo": "liso", "script": "<b>hola</b>"}),
            "color raro": bueno(apariencia={"acento": "verdeee"}),
            "quitar inicio": bueno(gustos={"menuOcultas": ["inicio"]}),
            "franja vacia": bueno(gustos={"franjaOcultas": TODOS_FRANJA}),
            "imagen que no es imagen": bueno(imagen="data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="),
            "imagen con algo mas": bueno(imagen='data:image/png;base64,AAAA") url(http://x'),
            "imagen que lo parece pero esta rota": bueno(imagen="data:image/png;base64,AAAAAAAA"),
            "clave enorme": bueno(**{"x" * 5000: 1}),
            "tarjeta que no existe": bueno(inicio={"orden": ["pc", "virus"]}),
            "ancho raro": bueno(inicio={"anchos": {"pc": "gigante"}}),
            "piezas que no son lista": {**nuevo(), "piezas": {"abajo": "cpu"}},
            "tamaño raro": {**nuevo(), "piezas": {"inicio": [["cpu", 3]]}},
            "zona rara": {**nuevo(), "piezas": {"techo": []}},
            "lo de antes en uno nuevo": {**nuevo(), "gustos": {"barraOcultas": ["hora"]}},
            "lista con numeros": bueno(gustos={"menuOrden": [1, 2]}),
            "tema raro": bueno(apariencia={"tema": "rojo"}),
            "otra version": bueno(version=99),
            "fondo de imagen sin imagen": bueno(gustos={"fondo": "imagen"}),
        }
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ fondo: 'degradado', menuOcultas: ['consola'] }); Apariencia.poner('acento', 'morado')")
            self.abrir_personalizar(g, "temas")
            antes = g.p.evaluate(GUARDADO)
            g.esperados.add("/api/gustos/revisar")
            for nombre, datos in malos.items():
                with self.subTest(nombre):
                    self.traer(g, datos)
                    g.p.locator("[data-cat=temas] .error-campo").wait_for()
                    self.assertEqual(g.p.evaluate(GUARDADO), antes)
                    self.assertLess(len(g.p.locator("[data-cat=temas] .error-campo").inner_text()), 400)
                    self.assertEqual(g.p.evaluate(FIJO), {"logo": True, "inicio": True, "ajustes": True, "titulo": True, "avisos": True})
            g.p.locator("[data-cat=temas] input[type=file]").set_input_files({"name": "g.json", "mimeType": "application/json", "buffer": b" " * (4 * 1024 * 1024 + 1)})
            g.p.locator("[data-cat=temas] .error-campo", has_text="muy grande").wait_for()
            self.assertEqual(g.p.evaluate(GUARDADO), antes)
            g.p.evaluate("localStorage.removeItem('tema')")      # el tema lo pone la prueba al abrir
            self.assertEqual(g.problemas(), [])

    def test_volver_todo_se_puede_deshacer_y_deja_tema_e_idioma(self):
        with Panel() as p, self.navegador.abrir(p, "claro") as g:
            g.p.evaluate("Gustos.poner({ fondo: 'liso' }); Apariencia.poner('acento', 'rosa'); Piezas.poner('inicio', [['mundo', 2]]); Piezas.poner('arriba', [])")
            self.abrir_personalizar(g, "temas")
            g.tocar(".tema-op:first-child .btn:has-text('Usar')")
            g.tocar("#avisos .btn:has-text('Deshacer')")
            self.assertEqual(g.p.evaluate("localStorage.getItem('acento')"), "rosa")
            g.tocar(".tema-op:first-child .btn:has-text('Usar')")
            self.assertEqual(g.p.evaluate("[localStorage.getItem('gustos'), localStorage.getItem('acento'), localStorage.getItem('piezas'), localStorage.getItem('tema')]"),
                             [None, None, None, "claro"])
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
