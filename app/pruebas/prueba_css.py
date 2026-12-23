"""app.css: letra, radios, duraciones y colores salen de los tokens (docs/DISENO.md), y el texto se lee en los dos temas."""
import os, re, unittest

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.css")
BLOQUES_DE_TOKENS = (":root", "body.oscuro")
DE_APARIENCIA = re.compile(r"(\.oscuro ?)?\[data-(estilo|acento|letra|espacio|aero)=\w+\]")      # Ajustes > Apariencia: cambia tokens, nada mas
LISTAS = {"font-size": "--t-", "border-radius": "--r-"}
LIBRES = {"font-size": {"inherit"}, "border-radius": {"0", "50%", "inherit"}}      # 50% = circulo
DURACION = re.compile(r"(?<![\w.-])\d*\.?\d+m?s\b")
COLOR = re.compile(r"#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?)\(", re.I)


def leer():
    with open(RUTA, encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def declaraciones(css):
    """(selector, propiedad, valor) de todo el archivo, tambien lo que va dentro de @media y @keyframes."""
    for selector, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for d in re.split(r";(?![^(]*\))", cuerpo):
            propiedad, dos, valor = d.partition(":")
            if dos:
                yield " ".join(selector.split()), propiedad.strip(), " ".join(valor.split())


def es_token(selector, propiedad):
    if selector in BLOQUES_DE_TOKENS or selector == "@font-face":
        return True
    return propiedad.startswith("--") and all(DE_APARIENCIA.fullmatch(s.strip()) for s in selector.split(","))


def fuera_de_escala(css):
    malas = []
    for selector, p, v in declaraciones(css):
        if es_token(selector, p):
            continue
        limpio = v.replace("!important", "").strip()
        base = "border-radius" if re.fullmatch(r"border(-\w+){0,2}-radius", p) else p
        if base in LISTAS and not all(x in LIBRES[base] or re.fullmatch(rf"var\({LISTAS[base]}[\w-]+\)", x) for x in limpio.split()):
            malas.append(f"{selector} {{ {p}: {v} }}")
        elif p == "font" and limpio != "inherit":
            malas.append(f"{selector} {{ {p}: {v} }} (usa font-size y font-family)")
        elif re.match(r"(transition|animation)", p) and DURACION.search(limpio):
            malas.append(f"{selector} {{ {p}: {v} }}")
        elif COLOR.search(limpio):
            malas.append(f"{selector} {{ {p}: {v} }}")
    return malas


# ---------------------------------------------------------------- contraste (WCAG 2.1)
def rgb(texto):
    if texto.startswith("#"):
        return tuple(int(texto[i:i + 2], 16) for i in (1, 3, 5)) + (1.0,)
    n = [float(x) for x in re.findall(r"[\d.]+", texto)]
    return tuple(n[:3]) + (n[3] if len(n) > 3 else 1.0,)


def encima(color, fondo):
    a = color[3]
    return tuple(c * a + f * (1 - a) for c, f in zip(color[:3], fondo[:3])) + (1.0,)


def contraste(a, b):
    def luz(c):
        r, g, z = ((x / 255 / 12.92) if x / 255 <= 0.03928 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c[:3])
        return 0.2126 * r + 0.7152 * g + 0.0722 * z
    claro, oscuro = sorted((luz(a), luz(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def tokens(css, tema, **elegido):
    """valor(token) en ese tema. `elegido`: lo de Ajustes > Apariencia, como acento="rosa"."""
    bloques = [":root"] + ["body.oscuro"] * (tema == "oscuro")
    bloques += [f"[data-{k}={v}]" for k, v in elegido.items()] + [f".oscuro[data-{k}={v}]" for k, v in elegido.items() if tema == "oscuro"]
    t = {}
    for bloque in bloques:
        t.update({p: v for selector, p, v in declaraciones(css) if p.startswith("--") and bloque in [s.strip() for s in selector.split(",")]})

    def valor(nombre):
        v = t[nombre]
        m = re.fullmatch(r"var\((--[\w-]+)\)", v)
        return valor(m.group(1)) if m else v
    return valor


TEXTO_NORMAL = 4.5
ARRIBA_DE_LA_LETRA = 0.35       # en un boton de 32 a 44 px la letra empieza como a un tercio de la altura
SOBRE = ("--sup", "--sup2")     # donde se apoyan las pastillas y las alertas


class PruebaEscala(unittest.TestCase):
    def test_todo_sale_de_los_tokens(self):
        self.assertEqual(fuera_de_escala(leer()), [])

    def test_nota_lo_que_esta_fuera(self):
        malos = (".a { font-size: 13px }", ".a { font: 13px/1.5 Arial }", ".a { border-radius: 7px }", ".a { border-top-left-radius: 5px }",
                 ".a { border-radius: var(--r-ctl) 3px }", ".a { transition: color .2s }", "@media (x) { .a { animation: girar 700ms linear } }", ".a { color: #fff }",
                 ".a { background: linear-gradient(rgba(0, 0, 0, .1), transparent) }", ".a { font-size: var(--e-4) }",
                 "[data-letra=grande] { font-size: 20px }", "[data-letra=grande] .a { color: #fff }")
        for css in malos:
            with self.subTest(css):
                self.assertTrue(fuera_de_escala(css))
        self.assertEqual(fuera_de_escala(".a { font-size: var(--t-14); border-radius: 0 50% var(--r-chico); transition: color var(--rapido) var(--ease); color: var(--texto) }"), [])

    def test_cada_token_existe_y_se_define_una_vez(self):
        css, vistos = leer(), {}
        for selector, p, _ in declaraciones(css):
            if p.startswith("--") and selector in BLOQUES_DE_TOKENS:
                vistos[(selector, p)] = vistos.get((selector, p), 0) + 1
        self.assertEqual([k for k, n in vistos.items() if n > 1], [])
        puestos_a_mano = {"--p", "--av", "--ancho-scroll", "--escala"}        # los ponen base.js en cada barra y cada cara, barra.js y previa.js
        definidos = {p for _, p, _ in declaraciones(css) if p.startswith("--")} | puestos_a_mano
        self.assertEqual(set(re.findall(r"var\((--[\w-]+)", css)) - definidos, set())


class PruebaContraste(unittest.TestCase):
    def revisar(self, tema, **elegido):
        v = tokens(leer(), tema, **elegido)
        malos = []
        def anotar(que, letra, fondo):
            c = contraste(letra, fondo)
            if c < TEXTO_NORMAL:
                malos.append(f"{que}: {c:.2f}")
        for fondo in ("--fondo", "--sup", "--sup2"):
            for letra in ("--texto", "--suave", "--tenue", "--acento", "--ok", "--aviso", "--peligro"):
                if (letra, fondo) not in SIN_USAR:
                    anotar(f"{letra} sobre {fondo}", rgb(v(letra)), rgb(v(fondo)))
        for estado in ("--ok", "--aviso", "--peligro", "--dormido", "--acento"):
            for debajo in SOBRE:
                anotar(f"{estado} sobre su tinte en {debajo}", rgb(v(estado)), encima(rgb(v(estado + "-tenue")), rgb(v(debajo))))
        # los botones con brillo: axe no mide sobre un degradado
        brillo = re.search(r"rgba\(255, 255, 255, ([\d.]+)\), rgba\(255, 255, 255, 0\) (\d+)%", v("--brillo-btn"))
        alfa = float(brillo.group(1)) * max(0, 1 - ARRIBA_DE_LA_LETRA / (int(brillo.group(2)) / 100)) if brillo else 0
        for letra, colores in (("--sobre-acento", ("--acento", "--acento-hover")), ("--sobre-pasto", ("--pasto", "--pasto-hover"))):
            for color in colores:
                anotar(f"{letra} sobre {color} con brillo", rgb(v(letra)), encima((255, 255, 255, alfa), rgb(v(color))))
        anotar("--sobre-peligro sobre --peligro", rgb(v("--sobre-peligro")), rgb(v("--peligro")))
        self.assertEqual(malos, [])

    def test_claro(self): self.revisar("claro")
    def test_oscuro(self): self.revisar("oscuro")
    def test_claro_de_antes(self): self.revisar("claro", estilo="cielo")
    def test_oscuro_de_antes(self): self.revisar("oscuro", estilo="cielo")

    def test_el_borde_de_cada_boton_se_ve(self):
        """Antes el boton solo se distinguia por su fondo, 1.12:1 contra la tarjeta."""
        for tema in ("claro", "oscuro"):
            v = tokens(leer(), tema)
            for fondo in ("--fondo", "--sup", "--sup2"):
                for borde in ("--borde-capa", "--ctl-borde"):
                    self.assertGreaterEqual(contraste(rgb(v(borde)), rgb(v(fondo))), 3, (tema, borde, fondo))


SIN_USAR = {("--peligro", "--fondo"), ("--ok", "--fondo"), ("--aviso", "--fondo")}      # los estados siempre van en una tarjeta o en su tinte

if __name__ == "__main__":
    unittest.main()
