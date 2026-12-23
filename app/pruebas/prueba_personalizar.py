# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Plan 4, fases 7 a 12: Ajustes > Personalizar. El menu, Inicio, la franja, la barra, los colores y el fondo a tu gusto; guardarlo en un
archivo y traerlo en otra PC. Lo que no se puede quitar (logo y nombre, Inicio y Ajustes, los avisos) no se pierde nunca."""
import itertools
import json
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
import prueba_apariencia as pa  # noqa: E402 (el modulo: importar su clase de prueba la correria aqui otra vez)
from prueba_apariencia import CORTADOS, MINIMA  # noqa: E402
from prueba_css import contraste, encima, rgb  # noqa: E402

TEXTO, ICONO = 4.5, 3
PERSONALIZAR = "ajustes/apariencia"
MENU_VISIBLE = "() => [...document.querySelectorAll('#menu button[data-pag]')].filter(b => b.checkVisibility()).map(b => b.dataset.pag)"
# lo que nunca se puede quitar: el logo y el nombre de la app, Inicio y Ajustes en el menu, el titulo
FIJO = """() => ({ logo: document.querySelector('.riel-logo[alt=BlockHost]').checkVisibility(),
  inicio: document.querySelector('#menu [data-pag=inicio]').checkVisibility(), ajustes: document.querySelector('#menu [data-pag=ajustes]').checkVisibility(),
  titulo: document.querySelector('#tituloPag').checkVisibility(), avisos: !!document.querySelector('#avisos') })"""
GUARDADO = "() => Object.fromEntries(['tema', 'idioma', 'acento', 'letra', 'espacio', 'aero', 'estilo', 'inicioTarjetas', 'gustos', 'fondoImagen'].map(k => [k, localStorage.getItem(k)]))"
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
TODOS_FRANJA = ["jugadores", "estado", "procesador", "memoria", "disco", "respaldo"]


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



PIXELES = """async b => { const d = Uint8Array.from(atob(b), c => c.charCodeAt(0)); const f = await createImageBitmap(new Blob([d], { type: 'image/png' }));
  const c = document.createElement('canvas'); c.width = f.width; c.height = f.height; const x = c.getContext('2d'); x.drawImage(f, 0, 0);
  const w = f.width, h = f.height;
  return [[w >> 1, h >> 1], [w >> 2, Math.floor(h / 5)], [w - 20, h - 20]].map(([px, py]) => [[px, py], Array.from(x.getImageData(px, py, 1, 1).data.slice(0, 3))]); }"""


def pixeles(pagina, png):
    """[(punto, (r, g, b))] de tres puntos de una captura: el centro, arriba a la izquierda y la esquina de abajo. Sin librerias de imagen."""
    import base64
    return [(tuple(p), tuple(c)) for p, c in pagina.evaluate(PIXELES, base64.b64encode(png).decode())]

class ConPersonalizar(pi.ConNavegador):
    def abrir_personalizar(self, g, pieza="apariencia"):
        g.p.evaluate("r => irA(r)", "ajustes/" + pieza)
        g.quieta()

    def traer(self, g, datos):
        g.p.locator("[data-cat=copia] input[type=file]").set_input_files(archivo(datos))
        g.quieta()


# ---------------------------------------------------------------- 7: menu
class PruebaMenu(ConPersonalizar):
    def test_orden_y_ocultas_siguen_al_recargar_y_el_buscador_llega(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir_personalizar(g, "menu")
            g.tocar("[aria-label='Mostrar en el menú: Mundo']")
            for _ in range(4):
                g.tocar("[data-cat=menu] [aria-label='Subir: Consola']")
            self.assertTrue(g.p.locator("[data-cat=menu] [aria-label='Subir: Consola']").is_disabled())
            g.tocar("[aria-label='Ayuda en el menú']")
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
    def test_cualquier_orden_y_ancho_sin_huecos(self):
        azar = random.Random(4)
        ids = ["pc", "entrar", "jugando", "botones", "respaldo", "mundo"]          # Primeros pasos ya hechos: esa no tiene nada que mostrar
        for tamano in (MINIMA, pi.ANGOSTA):
            with Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p, tamano=tamano) as g:
                for vuelta in range(8):
                    orden = azar.sample(ids, len(ids))
                    anchos = {i: azar.choice(["entera", "media"]) for i in ids}
                    ocultas = azar.sample(ids, azar.randint(0, 3))
                    with self.subTest(tamano=tamano, vuelta=vuelta, orden=orden, anchos=anchos, ocultas=ocultas):
                        g.p.evaluate("d => Tarjetas.guardar(d)", {"orden": orden, "ocultas": ocultas, "anchos": anchos})
                        g.quieta()
                        vistas = g.p.evaluate("() => [...document.querySelector('.inicio-tarjetas').children].filter(c => c.checkVisibility()).length")
                        self.assertEqual(vistas, len(ids) - len(ocultas))
                        self.assertEqual(g.p.evaluate(HUECOS_INICIO), [])
                        self.assertEqual(g.problemas(), [])

    def test_las_nuevas_muestran_lo_suyo_y_el_respaldo_se_hace(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Tarjetas.guardar({ orden: ['respaldo', 'mundo'], ocultas: [], anchos: {} })")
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
            g.p.evaluate("Tarjetas.guardar({ orden: ['respaldo', 'ayudantes'], ocultas: [], anchos: {} })")
            self.assertFalse(g.p.locator(".inicio-tarjetas .btn:has-text('Respaldar ahora')").is_visible())
            self.assertFalse(g.p.locator(".inicio-tarjetas .tarjeta:has(h2:text-is('Ayudantes conectados'))").is_visible())
        with Panel(modo="agente") as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Tarjetas.guardar({ orden: ['ayudantes'], ocultas: [], anchos: {} }); TarjetasNuevas.leidas = {}; TarjetasNuevas.cargar()")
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
                    g.p.locator("#franja .franja-datos").wait_for()
                    for n in range(1, len(TODOS_FRANJA) + 1):
                        for si in itertools.combinations(TODOS_FRANJA, n):
                            g.p.evaluate("o => Gustos.poner({ franjaOcultas: o })", [x for x in TODOS_FRANJA if x not in si])
                            self.assertEqual(g.p.evaluate(FRANJA_CORTA), [], si)
                            self.assertEqual(g.p.evaluate("document.querySelectorAll('#franja .franja-datos > :not(.espacio)').length") >= 1, True)
                    self.assertEqual(g.problemas(), [])

    def test_la_franja_nunca_queda_vacia(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("localStorage.setItem('gustos', JSON.stringify({ franjaOcultas: ['jugadores', 'estado', 'procesador', 'memoria', 'disco', 'respaldo'] })); Gustos.aplicar()")
            self.assertEqual(g.p.evaluate("Gustos.franja().length"), 6)       # dato imposible: queda como venia
            self.abrir_personalizar(g, "franja")
            for nombre in ("Jugadores", "Cómo va el juego", "Procesador", "Memoria", "Disco"):
                g.tocar(f"[aria-label='Mostrar abajo: {nombre}']")
            self.assertTrue(g.p.locator("[aria-label='Mostrar abajo: Último respaldo']").is_disabled())
            self.assertEqual(g.p.evaluate("Gustos.franja()"), ["respaldo"])

    def test_la_barra_con_todo_o_nada_no_corta_el_titulo(self):
        for idioma in ("es", "en", "pt"):
            for ocultos in ([], ["buscar", "conexion", "hora", "estado", "prender"]):
                with self.subTest(idioma=idioma, ocultos=ocultos), Panel() as p, self.navegador.abrir(p, idioma=idioma, tamano=MINIMA) as g:
                    g.p.evaluate("o => { Apariencia.poner('letra', 'enorme'); Gustos.poner({ barraOcultas: o }); }", ocultos)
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
            g.p.locator("[data-cat=apariencia] input[type=color]").evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('change')); }", "#ffff00")
            self.assertIn("oscurecí", g.p.locator(".nota-color").text_content())
            self.assertEqual(g.p.locator(".muestra-propia.activo").count(), 1)
            g.tocar("[data-cat=apariencia] .muestras button[data-valor=verde]")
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

    def test_una_imagen_se_reduce_y_una_mala_no_entra(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir_personalizar(g)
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
            g.p.evaluate("Gustos.poner({ fondo: 'liso', ancho: 'amplio', menuNombres: 'nunca', menuOcultas: ['consola'], franjaOcultas: ['disco'], barraOcultas: ['hora'], esquinas: 'rectas', color: '#ff0000' })")
            self.abrir_personalizar(g)
            for parte in ("fondo", "menu", "franja", "barra", "apariencia"):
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
            g.p.evaluate("d => { Gustos.poner(d); Apariencia.poner('acento', 'rosa'); Tarjetas.guardar({ orden: ['mundo'], ocultas: ['entrar'], anchos: { pc: 'media' } }); }",
                         {"menuOcultas": ["consola"], "fondo": "liso", "color": "#336699"})
            self.abrir_personalizar(g, "copia")
            g.tocar("[data-cat=copia] .btn:has-text('Guardar en un archivo')")
            g.p.locator("#avisos", has_text="Descargas").wait_for()
            datos = p.gustos_guardados
            self.assertEqual(datos["blockhost"], "personalizacion")
            self.assertEqual(datos["gustos"]["menuOcultas"], ["consola"])
            esta = g.p.evaluate(GUARDADO)
        with Panel() as p, self.navegador.abrir(p) as g:          # "otra PC": sin nada guardado
            self.abrir_personalizar(g, "copia")
            self.traer(g, datos)
            g.p.locator("#avisos", has_text="trajiste").wait_for()
            ahora = g.p.evaluate(GUARDADO)
            quitar = lambda d: {k: v for k, v in d.items() if k not in ("idioma", "inicioTarjetas")}
            self.assertEqual(quitar(ahora), quitar(esta))
            self.assertEqual(g.p.evaluate("Tarjetas.leer()"), datos["inicio"])
            self.assertNotIn("consola", g.p.evaluate(MENU_VISIBLE))
            self.assertEqual(g.p.evaluate("[document.body.dataset.fondo, document.body.dataset.acento]"), ["liso", "propio"])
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
            "lista con numeros": bueno(gustos={"menuOrden": [1, 2]}),
            "tema raro": bueno(apariencia={"tema": "rojo"}),
            "otra version": bueno(version=99),
            "fondo de imagen sin imagen": bueno(gustos={"fondo": "imagen"}),
        }
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ fondo: 'degradado', menuOcultas: ['consola'] }); Apariencia.poner('acento', 'morado')")
            self.abrir_personalizar(g, "copia")
            antes = g.p.evaluate(GUARDADO)
            for nombre, datos in malos.items():
                with self.subTest(nombre):
                    self.traer(g, datos)
                    g.p.locator("[data-cat=copia] .error-campo").wait_for()
                    self.assertEqual(g.p.evaluate(GUARDADO), antes)
                    self.assertLess(len(g.p.locator("[data-cat=copia] .error-campo").inner_text()), 400)
                    self.assertEqual(g.p.evaluate(FIJO), {"logo": True, "inicio": True, "ajustes": True, "titulo": True, "avisos": True})
            g.p.locator("[data-cat=copia] input[type=file]").set_input_files({"name": "g.json", "mimeType": "application/json", "buffer": b" " * (4 * 1024 * 1024 + 1)})
            g.p.locator("[data-cat=copia] .error-campo", has_text="muy grande").wait_for()
            self.assertEqual(g.p.evaluate(GUARDADO), antes)
            g.p.evaluate("localStorage.removeItem('tema')")      # el tema lo pone la prueba al abrir
            self.assertEqual(g.problemas(), [])

    def test_volver_todo_pregunta_y_deja_tema_e_idioma(self):
        with Panel() as p, self.navegador.abrir(p, "claro") as g:
            g.p.evaluate("Gustos.poner({ fondo: 'liso', barraOcultas: ['hora'] }); Apariencia.poner('acento', 'rosa'); Tarjetas.guardar({ orden: ['mundo'], ocultas: [], anchos: {} })")
            self.abrir_personalizar(g, "copia")
            g.tocar("[data-cat=copia] .btn:has-text('Volver todo a como venía')")
            g.p.locator("#modal").wait_for()
            g.tocar("#modal .btn:has-text('Cancelar')")
            self.assertEqual(g.p.evaluate("localStorage.getItem('acento')"), "rosa")
            g.tocar("[data-cat=copia] .btn:has-text('Volver todo a como venía')")
            g.tocar("#modal .botones .btn:has-text('Volver a como venía')")
            self.assertEqual(g.p.evaluate("[localStorage.getItem('gustos'), localStorage.getItem('acento'), localStorage.getItem('inicioTarjetas'), localStorage.getItem('tema')]"),
                             [None, None, None, "claro"])
            self.assertEqual(g.problemas(), [])


# ---------------------------------------------------------------- el archivo en la carpeta de Descargas (gustos.py)
class PruebaGuardarArchivo(unittest.TestCase):
    def setUp(self):
        import gustos
        self.gustos = gustos
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(lambda: [os.remove(os.path.join(self.carpeta, f)) for f in os.listdir(self.carpeta)] and os.rmdir(self.carpeta))

    def test_se_guarda_sin_pisar_otro(self):
        with mock.patch.object(self.gustos, "anotar"):
            a = self.gustos.guardar(bueno(), self.carpeta)
            b = self.gustos.guardar(bueno(), self.carpeta)
        self.assertNotEqual(a["ruta"], b["ruta"])
        self.assertTrue(b["archivo"].endswith(" (2).json"))
        with open(a["ruta"], encoding="utf-8") as f:
            self.assertEqual(json.load(f), bueno())

    def test_lo_que_no_es_una_personalizacion_no_se_guarda(self):
        for malo in (None, [], "hola", {"blockhost": "otra"}, bueno(version=2), bueno(extra=1), bueno(imagen="x" * (4 * 1024 * 1024 + 1)),
                     bueno(imagen="data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="), bueno(imagen=["no"])):
            with self.subTest(str(malo)[:40]), self.assertRaises(ValueError):
                self.gustos.guardar(malo, self.carpeta)
        self.assertEqual(os.listdir(self.carpeta), [])

    def test_la_ventana_lo_guarda_por_el_servidor_de_verdad(self):
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        import servidor as S
        srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Manejador)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        puerto = mock.patch.object(S, "PUERTO", [srv.server_address[1]])
        puerto.start()
        self.addCleanup(puerto.stop)

        def llamar(cuerpo):
            con = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
            try:
                con.request("POST", "/api/gustos/guardar", body=json.dumps(cuerpo).encode("utf-8"), headers={"X-Token": S.TOKEN, "Content-Type": "application/json"})
                r = con.getresponse()
                return r.status, json.loads(r.read() or b"{}")
            finally:
                con.close()
        grande = bueno(imagen="data:image/webp;base64," + "A" * 300_000)          # mas que una llamada comun: la imagen viaja dentro
        with mock.patch.object(self.gustos, "carpeta_descargas", return_value=self.carpeta), mock.patch.object(self.gustos, "anotar"):
            st, r = llamar({"datos": grande})
            self.assertEqual(st, 200, r)
            self.assertTrue(os.path.isfile(r["ruta"]))
            self.assertEqual(llamar({"datos": {"hola": 1}})[0], 400)
        self.assertEqual(len(os.listdir(self.carpeta)), 1)

    def test_la_ruta_es_solo_de_la_ventana_de_esta_pc(self):
        import permisos
        import servidor
        self.assertIn("/api/gustos/guardar", servidor.RUTAS_LOCALES)
        self.assertIn("/api/gustos/guardar", set().union(*permisos.RUTAS.values()))


if __name__ == "__main__":
    unittest.main()
