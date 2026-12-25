# revisar: 600 s por prueba
# revisar: 1 por proceso
"""Ajustes > Apariencia: cada color se lee en los dos temas, con letra grande nada se corta, y lo elegido se guarda."""
import base64, os, re, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extraer_textos  # noqa: E402
import gustos  # noqa: E402
from falso.panel import Panel, S  # noqa: E402
from prueba_css import contraste, encima, leer, rgb, tokens  # noqa: E402
from prueba_interfaz import MAS_IDIOMAS, PANTALLAS, ConNavegador, ajuste, andar  # noqa: E402

JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "js", "apariencia.js")
MINIMA = (1040, 700)            # lo mas chica que puede ser la ventana (min_size en ventanas.py)
TEXTO, ICONO = 4.5, 3
ARRIBA_DE_LA_LETRA = 0.35       # en un boton la letra empieza como a un tercio de la altura
CLAVES = ("acento", "letra", "espacio", "aero", "estilo")


def opciones(clave):
    """Las que ofrece la pantalla: [["celeste", "Celeste"], ...] -> ["celeste", ...]"""
    if clave in gustos.APARIENCIA:
        return list(gustos.APARIENCIA[clave])
    with open(JS, encoding="utf-8") as f:
        lista = re.search(rf"{clave}: \[(.+?)\]\]", f.read(), re.S).group(1)
    return re.findall(r'\["(\w+)", "', lista)


# ---------------------------------------------------------------- contraste de cada color
class PruebaContraste(unittest.TestCase):
    """Todo sitio donde el acento es letra, o tiene letra encima."""

    def medir(self, tema, **elegido):
        v = tokens(leer(), tema, **elegido)
        color = lambda t: rgb(v(t))
        acento, sobre = color("--acento"), color("--sobre-acento")
        pares = [(f"acento sobre {f}", acento, color(f), TEXTO) for f in ("--fondo", "--sup", "--sup2", "--sup3", "--consola-fondo")]
        for f in ("--sup", "--sup2"):
            tinte = encima(color("--acento-tenue"), color(f))
            pares += [(f"acento sobre su tinte en {f}", acento, tinte, TEXTO), (f"texto sobre el tinte en {f}", color("--texto"), tinte, TEXTO),
                      (f"suave sobre el tinte en {f}", color("--suave"), tinte, TEXTO)]
        # "¿Qué sigue?" y parecidas: 9% de acento encima de la tarjeta
        pares.append(("acento sobre la tarjeta de la guia", acento, encima(acento[:3] + (.09,), color("--sup")), TEXTO))
        pares.append(("enlace con el raton encima", color("--acento-hover"), color("--sup"), TEXTO))
        for t in ("--acento", "--acento-hover", "--acento-presionado"):
            pares += [(f"letra sobre {t}", sobre, color(t), TEXTO), (f"letra sobre {t} con brillo", sobre, encima((255, 255, 255, self.brillo(v)), color(t)), TEXTO)]
        pares.append(("icono de la seccion activa", acento, encima(acento[:3] + (.26,), color("--riel")), ICONO))
        return [f"{que}: {c:.2f}" for que, a, b, minimo in pares for c in [contraste(a, b)] if c < minimo]

    def brillo(self, v):
        """Cuanto blanco del brillo del boton llega a donde empieza la letra."""
        m = re.search(r"rgba\(255, 255, 255, ([\d.]+)\), rgba\(255, 255, 255, 0\) (\d+)%", v("--brillo-btn"))
        return float(m.group(1)) * max(0, 1 - ARRIBA_DE_LA_LETRA / (int(m.group(2)) / 100)) if m else 0

    def test_cada_color_se_lee(self):
        for acento in opciones("acento"):
            for tema in ("claro", "oscuro"):
                with self.subTest(acento=acento, tema=tema):
                    self.assertEqual(self.medir(tema, acento=acento), [])
                for aero in opciones("aero"):
                    with self.subTest(acento=acento, tema=tema, aero=aero):
                        self.assertEqual(self.medir(tema, estilo="cielo", acento=acento, aero=aero), [])

    def test_nota_un_color_que_no_se_lee(self):
        self.assertTrue(contraste(rgb("#4cb4f5"), rgb("#ffffff")) < TEXTO)

    def test_todos_los_colores_estan_en_los_dos_temas(self):
        css = leer()
        self.assertGreaterEqual(len(opciones("acento")), 5)
        for acento in opciones("acento"):
            for selector in (f"[data-acento={acento}]", f".oscuro[data-acento={acento}]", f".oscuro [data-acento={acento}]"):
                self.assertIn(selector, css)

    def test_lo_normal_es_lo_de_siempre(self):
        for tema in ("claro", "oscuro"):
            antes, ahora = tokens(leer(), tema), tokens(leer(), tema, acento="celeste")
            for t in ("--acento", "--acento-hover", "--acento-presionado", "--sobre-acento", "--acento-tenue", "--acento-linea"):
                self.assertEqual(antes(t), ahora(t), f"{t} en {tema}")


# ---------------------------------------------------------------- letra grande
# texto que no cabe: recortado por su caja (o por una de arriba), o que se sale del boton o la pastilla donde va
CORTADOS = """() => {
  const nombre = e => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className ? "." + e.className.trim().replace(/\\s+/g, ".") : "");
  const malos = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const e = n.parentElement;
    if (!n.nodeValue.trim() || !e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) || e.closest(".visualmente-oculto, svg, option, .tip")) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    const c = r.getBoundingClientRect(), dice = nombre(e) + ': "' + n.nodeValue.trim().slice(0, 40) + '"';
    for (let p = e; p && p !== document.body; p = p.parentElement) {
      const s = getComputedStyle(p), k = p.getBoundingClientRect();
      if (/auto|scroll/.test(s.overflowX + s.overflowY)) {              // aqui se llega bajando; de lado solo en tablas y consola
        if (p.scrollWidth > p.clientWidth + 1 && !p.matches(".tabla-caja, .consola, pre")) malos.add(nombre(p) + " se mueve de lado");
        break;
      }
      const cortaX = /hidden|clip/.test(s.overflowX), cortaY = /hidden|clip/.test(s.overflowY), caja = p.matches("button, .pill, .chip, .chip-jug, .segmento, .tarjeta, .ctl, .categoria");
      if ((cortaX || caja) && (c.right > k.right + 1 || c.left < k.left - 1)) malos.add(dice + " no cabe a lo ancho en " + nombre(p));
      if ((cortaY || caja) && (c.bottom > k.bottom + 2 || c.top < k.top - 2)) malos.add(dice + " no cabe a lo alto en " + nombre(p));
    }
  }
  for (const e of document.querySelectorAll("select, input:not([type=checkbox])")) if (e.checkVisibility() && e.clientHeight < parseFloat(getComputedStyle(e).fontSize) * 1.2)
    malos.add(nombre(e) + " es mas bajo que su letra");
  return [...malos].slice(0, 12);
}"""


class PruebaLetraGrande(ConNavegador):
    def zona(self, zona, idioma="es"):
        mayor = opciones("letra")[-1]
        for x in (x for x in PANTALLAS if x.zona == zona):
            with self.subTest(x.nombre, idioma=idioma), Panel(**x.panel) as panel, self.navegador.abrir(panel, idioma=idioma, tamano=MINIMA) as g:
                g.p.evaluate("v => Apariencia.poner('letra', v)", mayor)
                x.llegar(g)
                self.assertEqual(g.p.evaluate("document.body.dataset.letra"), mayor)
                self.assertEqual(g.p.evaluate(CORTADOS), [])
                self.assertEqual(g.problemas(), [])

    def mas(self, zona):
        for idioma in MAS_IDIOMAS:
            self.zona(zona, idioma)

    def test_entrada(self): self.zona("entrada")
    def test_inicio(self): self.zona("inicio")
    def test_contenido(self): self.zona("contenido")
    def test_ajustes(self): self.zona("ajustes")
    def test_crear(self): self.zona("crear")
    def test_invitar(self): self.zona("invitar")
    def test_en_inicio(self): self.zona("inicio", "en")
    def test_en_contenido(self): self.zona("contenido", "en")
    def test_en_ajustes(self): self.zona("ajustes", "en")
    def test_en_crear(self): self.zona("crear", "en")
    def test_mas_idiomas_entrada(self): self.mas("entrada")
    def test_mas_idiomas_inicio(self): self.mas("inicio")
    def test_mas_idiomas_contenido(self): self.mas("contenido")
    def test_mas_idiomas_ajustes(self): self.mas("ajustes")
    def test_mas_idiomas_crear(self): self.mas("crear")
    def test_mas_idiomas_invitar(self): self.mas("invitar")

    def test_todas_las_zonas_se_revisan(self):
        for zona in {x.zona for x in PANTALLAS}:
            self.assertTrue(hasattr(self, f"test_{zona}"), f"falta test_{zona}")

    def test_nota_un_texto_cortado(self):
        with Panel() as panel, self.navegador.abrir(panel, tamano=MINIMA) as g:
            g.p.evaluate("""() => { const d = document.createElement("div"); d.className = "suelto"; d.textContent = "Un texto bastante largo";
              d.style.cssText = "width: 60px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis"; document.querySelector("#pag-inicio").append(d); }""")
            self.assertIn("suelto", " ".join(g.p.evaluate(CORTADOS)))


# ---------------------------------------------------------------- la pantalla
def elegir(clave, valor):
    return f"[data-cat=letra] [data-clave={clave}] [data-valor={valor}]"


class PruebaPantalla(ConNavegador):
    def puesto(self, g):
        return g.p.evaluate("cs => cs.map(c => document.body.getAttribute('data-' + c))", list(CLAVES))

    def test_se_aplica_al_instante_se_guarda_y_se_puede_volver(self):
        with Panel() as panel, self.navegador.abrir(panel, tamano=MINIMA) as g:
            self.assertEqual(self.puesto(g), [None] * 5)                  # sin tocar nada, se ve como siempre
            andar(g, ajuste("letra"))
            antes = g.p.evaluate("getComputedStyle(document.querySelector('.sub-cab .btn')).fontSize")
            andar(g, [elegir("acento", "rosa"), elegir("letra", "grande"), elegir("espacio", "amplio")])
            g.p.evaluate("Apariencia.poner('estilo', 'cielo')")            # el estilo lo pone un tema; el brillo es solo del de antes
            andar(g, [elegir("aero", "nada")])
            self.assertEqual(self.puesto(g), ["rosa", "grande", "amplio", "nada", "cielo"])
            self.assertNotEqual(g.p.evaluate("getComputedStyle(document.querySelector('.sub-cab .btn')).fontSize"), antes)
            self.assertEqual(g.p.locator(elegir("acento", "rosa")).get_attribute("aria-pressed"), "true")
            self.assertEqual(panel.enviadas("/api/accion"), [])           # es de esta PC: al servidor no le llega nada
            g.p.reload()
            g.quieta()
            self.assertEqual(self.puesto(g), ["rosa", "grande", "amplio", "nada", "cielo"])
            andar(g, (*ajuste("letra"), "[data-cat=letra] .pie-cat .btn"))
            self.assertEqual(self.puesto(g), [None] * 4 + ["cielo"])       # el estilo se queda: se cambia en Temas
            self.assertEqual(g.p.evaluate("cs => cs.filter(c => localStorage.getItem(c))", list(CLAVES)), ["estilo"])
            self.assertEqual(g.p.locator(elegir("acento", "celeste")).get_attribute("aria-pressed"), "true")
            self.assertTrue(g.p.locator("[data-cat=letra] .pie-cat .btn").is_disabled())
            self.assertEqual(g.problemas(), [])

    def test_un_valor_raro_guardado_no_rompe_nada(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("localStorage.setItem('letra', 'gigante'); localStorage.setItem('acento', '\"><b>')")
            g.p.reload()
            g.quieta()
            self.assertEqual(self.puesto(g), [None] * 5)

    def pixeles(self, g):
        foto = "data:image/png;base64," + base64.b64encode(g.p.screenshot()).decode()
        vistos = g.p.evaluate("""async foto => { const i = new Image(); i.src = foto; await i.decode();
          const c = document.createElement("canvas"), x = c.getContext("2d"); c.width = i.width; c.height = i.height; x.drawImage(i, 0, 0);
          const d = x.getImageData(0, 0, c.width, c.height).data, vistos = new Set();
          for (let n = 0; n < d.length; n += 4 * 97) vistos.add(d[n] + "," + d[n + 1] + "," + d[n + 2]);
          return [...vistos]; }""", foto)
        return [tuple(map(int, c.split(","))) + (1.0,) for c in vistos]

    def test_el_texto_suelto_se_lee_sobre_cualquier_cielo(self):
        """El cielo es un degradado: se mide pintado, en su punto mas claro y en el mas oscuro."""
        for tema in ("claro", "oscuro"):
            for aero in ("nada", "mas"):
                with self.subTest(tema=tema, aero=aero), Panel() as panel, self.navegador.abrir(panel, tema, tamano=MINIMA) as g:
                    g.p.evaluate("v => { Apariencia.poner('estilo', 'cielo'); Apariencia.poner('aero', v); document.querySelector('#app').style.visibility = 'hidden'; }", aero)
                    g.quieta()
                    colores = self.pixeles(g)
                    v = tokens(leer(), tema, estilo="cielo", aero=aero)
                    for letra in ("--texto", "--suave", "--tenue"):
                        peor = min(contraste(rgb(v(letra)), c) for c in colores)
                        self.assertGreaterEqual(round(peor, 2), TEXTO, letra)


class PruebaElegirIdioma(ConNavegador):
    def nombres(self, g, caja):
        return g.p.locator(f"{caja} .segmentos[aria-label=Idioma] .segmento, {caja} .segmentos[aria-label=Language] .segmento").all_inner_texts()

    def test_la_primera_vez_usa_el_de_la_pc(self):
        for idioma, dice in (("es", "Esta PC"), ("en", "This PC"), ("pt", "Este PC")):
            with self.subTest(idioma), Panel() as panel, self.navegador.abrir(panel, idioma=idioma) as g:
                g.p.evaluate("localStorage.setItem('idioma', 'auto')")          # igual que sin guardar nada
                g.p.reload()
                g.quieta()
                self.assertEqual(g.p.evaluate("[IDIOMAS.preferido, IDIOMAS.actual, document.documentElement.lang]"), ["auto", idioma, idioma])
                self.assertEqual(g.p.locator("#infoConexion").inner_text().strip(), dice)

    def test_se_cambia_en_la_entrada(self):
        with Panel(modo="entrada") as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(g.p.locator("#btnIdiomaBv").inner_text().strip(), "Español")
            g.tocar("#btnIdiomaBv")
            self.assertEqual(self.nombres(g, "#modal"), ["Automático", *extraer_textos.lista().values()])
            g.tocar("#modal .segmento[lang=pt]")
            g.p.locator("#bvPregunta", has_text="Onde está").wait_for()
            g.quieta()
            self.assertEqual(g.p.locator("#btnIdiomaBv").inner_text().strip(), "Português (Brasil)")
            self.assertEqual(g.problemas(), [])

    def test_se_cambia_en_ajustes(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("letra"))
            self.assertEqual(self.nombres(g, "[data-cat=letra]"), ["Automático", *extraer_textos.lista().values()])
            g.tocar("[data-cat=letra] .segmento[lang=pt]")
            g.p.wait_for_function("typeof IDIOMAS !== 'undefined' && IDIOMAS.actual === 'pt'")          # la pagina se vuelve a cargar
            g.quieta()
            self.assertEqual(g.p.locator("[data-cat=letra] .segmento[lang=pt]").get_attribute("aria-pressed"), "true")
            self.assertEqual(g.problemas(), [])


class PruebaPuerto(unittest.TestCase):
    """El navegador guarda lo elegido por direccion, con todo y puerto: si el puerto cambiara cada vez, se olvidaria."""

    def test_la_ventana_usa_siempre_el_mismo_puerto(self):
        a = S.abrir_puerto()
        try:
            b = S.abrir_puerto()                 # ocupado: usa otro, nunca el mismo
            self.assertNotEqual(b.server_address[1], a.server_address[1])
            b.server_close()
        finally:
            a.server_close()
        c = S.abrir_puerto()
        c.server_close()
        self.assertEqual(c.server_address[1], a.server_address[1])


if __name__ == "__main__":
    unittest.main()
