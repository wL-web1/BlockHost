# revisar: 240 s por prueba
# revisar: 1 por proceso
"""La guia (docs/guia): ningun enlace roto, cada captura sale de una pantalla de prueba_interfaz.py y sigue diciendo lo mismo,
los botones que nombra existen en la app, y se lee bien en un celular, con teclado y en los dos temas. No sale a internet."""
import difflib, functools, http.server, os, re, sys, threading, unittest
from html.parser import HTMLParser
from unittest import mock
from urllib.parse import urldefrag, urlsplit

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
sys.path[:0] = [AQUI, os.path.join(RAIZ, "build")]
import capturas  # noqa: E402
import prueba_textos  # noqa: E402
import servidor as S  # noqa: E402
import ventanas  # noqa: E402
from falso.navegador import DESBORDES  # noqa: E402
from falso.panel import Panel  # noqa: E402
from prueba_accesible import FOCO, REVISAR, con_axe  # noqa: E402
from prueba_interfaz import PANTALLAS, ConNavegador, menu  # noqa: E402

DOCS, GUIA = os.path.join(RAIZ, "docs"), capturas.GUIA
PAGINAS = {"es": os.path.join(GUIA, "index.html"), "en": os.path.join(GUIA, "en", "index.html")}
AFUERA = {"https://github.com/wL-web1/BlockHost", "https://github.com/wL-web1/BlockHost/releases/latest", "https://playit.gg/download", "https://aka.ms/MinecraftEULA"}
REHACER = "Corre: python build/capturas.py"
BLOQUES = {"p", "li", "h1", "h2", "h3", "dt", "dd", "summary", "title", "a", "figcaption"}
KB_MAXIMO_CAPTURA, KB_MAXIMO_PAGINA = 90, 60


class Lector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.etiquetas, self.ids, self.botones, self.bloques, self._abiertas = [], [], [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.etiquetas.append((tag, a))
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "b":
            self.botones.append("")
        if tag in BLOQUES | {"b"}:
            self._abiertas.append((tag, []))

    def handle_data(self, datos):
        for _, trozos in self._abiertas:
            trozos.append(datos)

    def handle_endtag(self, tag):
        if self._abiertas and self._abiertas[-1][0] == tag:
            texto = " ".join("".join(self._abiertas.pop()[1]).split())
            if tag == "b":
                self.botones[-1] = texto
            else:
                self.bloques.append((tag, texto))

    def de(self, tag):
        return [a for t, a in self.etiquetas if t == tag]


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()
    lector = Lector()
    lector.feed(texto)
    return lector, texto


def enlace_malo(ruta, destino):
    """Por que no sirve `destino`, escrito en el archivo `ruta`; "" si esta bien."""
    partes = urlsplit(destino)
    if partes.scheme or partes.netloc:
        return "" if destino in AFUERA else "no esta en la lista corta de paginas de afuera (o no es https)"
    camino, ancla = urldefrag(destino)
    final = os.path.normpath(os.path.join(os.path.dirname(ruta), camino)) if camino else ruta
    if os.path.isdir(final):
        final = os.path.join(final, "index.html")
    if os.path.commonpath([final, GUIA]) != GUIA:
        return "sale de la carpeta de la guia"
    if not os.path.isfile(final):
        return "no existe ese archivo"
    return "" if not ancla or ancla in leer(final)[0].ids else "no existe ese lugar en la pagina"


def traducciones():
    pares = {}
    for n in ("en-servidor.js", "en.js"):
        with open(os.path.join(RAIZ, "app", "web", "idiomas", n), encoding="utf-8") as f:
            pares.update(re.findall(r'^\s*"((?:[^"\\]|\\.)+)":\s*"((?:[^"\\]|\\.)+)"', f.read(), re.M))
    return pares


class PruebaEnlaces(unittest.TestCase):
    def test_ningun_enlace_roto(self):
        for idioma, ruta in PAGINAS.items():
            lector, _ = leer(ruta)
            destinos = [a[c] for _, a in lector.etiquetas for c in ("href", "src") if c in a] + [x.split()[0] for a in lector.de("source") for x in a["srcset"].split(",")]
            self.assertGreater(len(destinos), 20)
            self.assertEqual([f"{idioma}: {d}: {enlace_malo(ruta, d)}" for d in destinos if enlace_malo(ruta, d)], [])

    def test_se_da_cuenta_de_los_rotos(self):
        for malo in ("no-existe.html", "#no-existe", "en/#no-existe", "http://playit.gg/download", "https://example.com/", "//example.com/a.js", "../TEXTOS.md", "javascript:alert(1)"):
            self.assertTrue(enlace_malo(PAGINAS["es"], malo), malo)
        for bueno in ("en/", "guia.css", "#crear", "en/index.html#crear", "https://playit.gg/download"):
            self.assertEqual(enlace_malo(PAGINAS["es"], bueno), "", bueno)

    def test_nada_de_otros_sitios_ni_programas(self):
        with open(os.path.join(GUIA, "guia.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertNotRegex(css, r"https?:|//|@import")
        for u in re.findall(r"url\(\"?([^)\"]+)", css):
            self.assertTrue(os.path.isfile(os.path.join(GUIA, u)), u)
        for ruta in PAGINAS.values():
            lector, texto = leer(ruta)
            self.assertEqual({t for t, _ in lector.etiquetas} & {"script", "style", "iframe", "form", "object", "embed"}, set())
            self.assertEqual([a for _, a in lector.etiquetas if any(c == "style" or c.startswith("on") for c in a)], [])
            self.assertLess(len(texto.encode()) + len(css.encode()), KB_MAXIMO_PAGINA * 1024)


class PruebaTexto(unittest.TestCase):
    def test_los_dos_idiomas_dicen_lo_mismo(self):
        es, en = (leer(PAGINAS[i])[0] for i in ("es", "en"))
        self.assertEqual((es.de("html")[0]["lang"], en.de("html")[0]["lang"]), ("es", "en"))
        self.assertEqual(es.ids, en.ids)
        self.assertEqual(len(es.ids), len(set(es.ids)))
        self.assertEqual([t for t, _ in es.etiquetas], [t for t, _ in en.etiquetas])

    def test_los_botones_que_nombra_existen_en_la_app(self):
        """<b> es siempre un nombre de la app, escrito igual; en ingles, el que sale con la app en ingles."""
        es, en, pares = leer(PAGINAS["es"])[0].botones, leer(PAGINAS["en"])[0].botones, traducciones()
        self.assertEqual([x for x in es if x not in pares], [])
        self.assertEqual([(x, y, pares[x]) for x, y in zip(es, en) if pares[x] != y], [])

    def test_sigue_las_reglas_de_textos(self):
        lector, _ = leer(PAGINAS["es"])
        textos = lector.bloques + [("p", a["alt"]) for a in lector.de("img") if a.get("alt")]
        self.assertEqual([(t, m) for tag, t in textos for m in [prueba_textos.problemas(t, etiqueta=tag in ("h1", "h2", "h3", "dt", "summary"))] if m], [])


class PruebaCapturas(ConNavegador):
    def test_cada_captura_existe_y_sale_de_una_pantalla_de_la_app(self):
        pantallas, usadas = {x.nombre for x in PANTALLAS}, set()
        self.assertEqual({cual for cual, *_ in capturas.RECORTES.values()} - pantallas, set())
        for idioma, ruta in PAGINAS.items():
            lector, _ = leer(ruta)
            en_pagina = [os.path.normpath(os.path.join(os.path.dirname(ruta), x)) for x in
                         [a["src"] for a in lector.de("img")] + [a["srcset"] for a in lector.de("source")] if "capturas/" in x]
            usadas |= set(en_pagina)
            self.assertEqual(set(en_pagina), {capturas.ruta(idioma, t, n) for t in capturas.TEMAS for n in capturas.RECORTES}, "sobra o falta una captura en la pagina")
        self.assertEqual([x for x in usadas if not os.path.isfile(x)], [], REHACER)
        self.assertEqual([x for x in usadas if os.path.getsize(x) > KB_MAXIMO_CAPTURA * 1024], [])
        en_disco = {os.path.join(c, a) for c, _, aa in os.walk(capturas.CARPETA) for a in aa if a != "capturas.json"}
        self.assertEqual(en_disco, usadas)

    def test_toda_imagen_tiene_texto_alternativo(self):
        for ruta in PAGINAS.values():
            for a in leer(ruta)[0].de("img"):
                self.assertIn("alt", a, a["src"])
                if "capturas/" in a["src"]:
                    self.assertGreater(len(a["alt"]), 15, a["src"])

    def al_dia(self, idioma):
        huellas, viejas = capturas.leer_huellas(), []
        for nombre in capturas.RECORTES:
            antes, ahora = huellas.get(nombre, {}).get(idioma, "").split(), capturas.mirar(self.navegador, nombre, idioma)[0].split()
            if antes != ahora:
                cambios = [x for x in difflib.ndiff(antes, ahora) if x[0] in "+-"]
                viejas.append(f"{nombre}: {' '.join(cambios[:20])}")
        self.assertEqual(viejas, [], f"Estas pantallas ya no dicen lo mismo que su captura en la guia. {REHACER}")

    def test_ninguna_captura_es_vieja_es(self): self.al_dia("es")
    def test_ninguna_captura_es_vieja_en(self): self.al_dia("en")


class PruebaPagina(ConNavegador):
    """La pagina abierta de verdad, en una carpeta como la que usa GitHub Pages."""

    def setUp(self):
        super().setUp()
        callado = type("Callado", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *_: None,
                       "extensions_map": {**http.server.SimpleHTTPRequestHandler.extensions_map, ".webp": "image/webp", ".woff2": "font/woff2"}})
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(callado, directory=DOCS))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.url = f"http://127.0.0.1:{srv.server_address[1]}/"

    def abrir(self, idioma, tema, ancho):
        contexto = self.navegador.navegador.new_context(viewport={"width": ancho, "height": 800}, color_scheme="dark" if tema == "oscuro" else "light", reduced_motion="reduce")
        self.addCleanup(contexto.close)
        p, malos = contexto.new_page(), []
        p.on("console", lambda m: malos.append(m.text) if m.type in ("error", "warning") else None)
        p.on("request", lambda r: None if r.url.startswith(self.url) else malos.append("pidio " + r.url))
        p.on("response", lambda r: malos.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        p.goto(self.url + ("guia/en/" if idioma == "en" else "guia/"))
        p.evaluate("""async () => { for (const i of document.images) { i.loading = "eager"; await i.decode(); } await document.fonts.ready; }""")
        return p, malos

    def revisar_pagina(self, idioma, tema):
        for ancho in (360, 1280):
            with self.subTest(ancho=ancho):
                p, malos = self.abrir(idioma, tema, ancho)
                p.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")
                self.assertEqual(p.evaluate(DESBORDES), [])
                self.assertEqual(p.evaluate("""() => [...document.images].filter(i => Math.abs(i.naturalWidth / i.naturalHeight - i.getAttribute("width") / i.getAttribute("height")) > .02)
                  .map(i => i.currentSrc)"""), [], REHACER)
                self.assertEqual({x.rsplit("-", 1)[-1] for x in p.evaluate("[...document.images].map(i => i.currentSrc)") if "/capturas/" in x}, {f"{tema}.webp"})
                self.assertTrue(p.evaluate("document.fonts.check('16px Onest')"))
                p.evaluate(con_axe() + "\n;0")
                self.assertEqual(p.evaluate(REVISAR), [])
                self.assertEqual(malos, [])

    def test_claro_es(self): self.revisar_pagina("es", "claro")
    def test_oscuro_es(self): self.revisar_pagina("es", "oscuro")
    def test_claro_en(self): self.revisar_pagina("en", "claro")
    def test_oscuro_en(self): self.revisar_pagina("en", "oscuro")

    def test_se_usa_con_el_teclado(self):
        p, _ = self.abrir("es", "claro", 1280)
        p.keyboard.press("Tab")
        p.keyboard.press("Enter")                 # el primero salta al contenido
        self.assertTrue(p.url.endswith("#contenido"))
        p, _ = self.abrir("es", "claro", 1280)
        p.evaluate("() => { window.alcanzables = [...document.querySelectorAll('a[href], summary')].filter(e => e.checkVisibility()); }")
        cuantos = p.evaluate("alcanzables.length")
        self.assertGreater(cuantos, 20)
        vistos = set()
        for _ in range(cuantos):
            p.keyboard.press("Tab")
            f = p.evaluate(FOCO)
            self.assertTrue(f["seVe"] and f["aLaVista"], f)
            vistos.add(p.evaluate("alcanzables.indexOf(document.activeElement)"))
        self.assertEqual(vistos, set(range(cuantos)))


class PruebaBoton(ConNavegador):
    """En Ayuda: solo sale si la guia ya esta publicada en algun lado."""

    def test_la_direccion_es_la_del_proyecto_o_ninguna(self):
        self.assertRegex(ventanas.GUIA_URL, r"\A(https://[\w.-]+/(\S+/)?)?\Z")

    def test_sin_direccion_no_hay_boton(self):
        for guia in (False, True):
            with self.subTest(guia=guia), Panel(guia=guia) as panel, self.navegador.abrir(panel) as g:
                g.tocar(menu("ayuda"))
                self.assertEqual(g.p.locator("#abrirGuia").is_visible(), guia)
                if guia:
                    g.tocar("#abrirGuia")
                    self.assertEqual(panel.enviadas("/api/abrir_guia"), [{"idioma": "es"}])
                self.assertEqual(g.problemas(), [])

    def test_abre_la_de_su_idioma(self):
        with mock.patch.object(S, "abrir_url") as abrir:
            with mock.patch.object(S, "GUIA_URL", ""):
                self.assertFalse(S.abrir_guia({"idioma": "es"})["ok"])
            abrir.assert_not_called()
            with mock.patch.object(S, "GUIA_URL", "https://ejemplo.test/guia/"):
                for idioma, url in (("es", "https://ejemplo.test/guia/"), ("en", "https://ejemplo.test/guia/en/"), ("https://otro.test", "https://ejemplo.test/guia/")):
                    self.assertTrue(S.abrir_guia({"idioma": idioma})["ok"])
                    abrir.assert_called_with(url)


if __name__ == "__main__":
    unittest.main()
