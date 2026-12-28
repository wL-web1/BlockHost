"""Saca de app.js, js/*.js e index.html los textos que ve la persona (para revisar que todos tengan traduccion).

    cd app && python pruebas/extraer_textos.py          # lista los textos que faltan en cada idioma

No es una prueba: lo usan prueba_idiomas.py, prueba_textos.py y quien agrega textos nuevos.
"""
import glob
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(AQUI), "web")
MUESTRA = "7"          # lo que se pone en lugar de cada ${...} de una plantilla

# palabras sueltas (sin espacios) que si se ven en pantalla; el resto de palabras sueltas en minuscula son nombres internos
PALABRAS_VISIBLES = set()
# textos que no son para la persona aunque lo parezcan
IGNORAR = {
    "use strict", "Sin sesion", "sin_sesion", "sin_acceso", "X-Token", "X-Servidor", "Content-Type", "application/json",
    "ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown", "Enter", "Escape", "Tab", "Backspace", "Delete",
    "input, .salida, .cmdbox, .vista-cmd, .mono", "(prefers-reduced-motion: reduce)", "input,select",
    "carta carta-rol rol-", "carta carta-jugador", "columna detalle-mundo", "gris mini volver", "multi-user.target",
    "time set day", "time set night", "time set noon", "weather clear", "weather rain", "weather thunder",
    "whitelist list", "tick query", "time set", "effect give", "effect clear", "xp add", "whitelist add",
    "whitelist remove", "worldborder set", "locate structure", "NetworkManager", "ViaProxy", "Playit",
    "Ctrl+Z", "Ctrl+Y", "0 7 7 rgba(0, 0, 0, 7)", "audio/wav,audio/ogg,audio/mpeg,.wav,.ogg,.mp3",
    "QuotaExceededError", "image/png,image/jpeg,image/webp,image/gif,image/bmp", "button[data-pag=7]",
}
SELECTOR = r"""(?:button|input|select|textarea|summary|a\[href\]|\[[a-z-]+(?:=['"\w]+)?\])"""
IGNORAR_RE = [
    re.compile(rf"^{SELECTOR}(, {SELECTOR})*$"),      # selectores de CSS
    re.compile(r"^[/#.]"),                       # rutas, selectores
    re.compile(r"^[a-z]+(/[a-z]+)*/?$"),          # lugares de la app: servidor/ram
    re.compile(r"^(https?|minecraft):"),
    re.compile(r"^[\W\d_]*$"),                   # sin letras
    re.compile(r"^[a-z][a-zA-Z0-9_]*$"),         # identificadores, clases, iconos
    re.compile(r"^[A-Z0-9_]+$"),                 # CONSTANTES
    re.compile(r"^(--[a-z0-9-]+|-?7(px)?( 0px)*)$"),  # variables de CSS y medidas
    re.compile(r"^-?[a-z0-9]+(-[a-z0-9]*)+$"),   # atributos aria-*, data-*, claves de server.properties
    re.compile(r"^[a-z]+ 7( 7)*$"),              # clases con variables
    re.compile(r"^[a-z0-9_-]+(=|:)"),            # atributos / estilos
    re.compile(r"^(rgba?|url|var|translate|M\d)"),
    re.compile(r"^(?=.*\.)[a-z.]{16}$"),        # una fila de un icono de cuadros (iconos-color.js)
    re.compile(r"\.(js|css|png|jar|zip|json|txt|log|woff2|mrpack|tar\.gz|yml)$"),
]


def _clases_css():
    with open(os.path.join(WEB, "app.css"), encoding="utf-8") as f:
        return set(re.findall(r"\.([a-zA-Z][\w-]*)", f.read()))


# ------------------------------------------------------------ JS
REGEX_ANTES = set("(,=:[!&|?{};+-*%<>~^") | {""}
PALABRAS_REGEX = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw"}


def _js_textos(src):
    return [t for t, _ in _js_textos_pos(src)]


def _js_textos_pos(src):
    """Lista de (texto, posicion). de textos literales de un JS. Las plantilla `a ${x} b` salen como 'a 7 b'."""
    out = []
    n = len(src)
    ultimo = ""            # ultimo token significativo (para saber si / es regex)

    def leer_plantilla(j):
        partes, k = [], j + 1
        while k < n:
            c = src[k]
            if c == "\\":
                partes.append(src[k:k + 2]); k += 2; continue
            if c == "`":
                return "".join(partes), k + 1
            if c == "$" and src[k + 1:k + 2] == "{":
                fin = leer_codigo(k + 2, "}")
                partes.append(MUESTRA); k = fin + 1; continue
            partes.append(c); k += 1
        return "".join(partes), k

    def leer_codigo(j, cierre):
        nonlocal ultimo
        prof = 0
        k = j
        while k < n:
            c = src[k]
            if c in " \t\r\n":
                k += 1; continue
            if src.startswith("//", k):
                k = src.find("\n", k); k = n if k < 0 else k; continue
            if src.startswith("/*", k):
                k = src.find("*/", k) + 2; continue
            if c in "\"'":
                m = k + 1
                while m < n and src[m] != c:
                    m += 2 if src[m] == "\\" else 1
                out.append((_desescapar(src[k + 1:m]), k)); k = m + 1; ultimo = "s"; continue
            if c == "`":
                ini = k; txt, k = leer_plantilla(k); out.append((txt, ini)); ultimo = "s"; continue
            if c == "/" and (ultimo in REGEX_ANTES or ultimo in PALABRAS_REGEX):
                m, clase = k + 1, False
                while m < n:
                    if src[m] == "\\":
                        m += 2; continue
                    if src[m] == "[":
                        clase = True
                    elif src[m] == "]":
                        clase = False
                    elif src[m] == "/" and not clase:
                        break
                    m += 1
                k = m + 1
                while k < n and src[k].isalpha():
                    k += 1
                ultimo = "r"; continue
            if cierre and c in "{([":
                prof += 1
            if cierre and c in "})]":
                if prof == 0 and c == cierre:
                    return k
                prof -= 1
            m = re.match(r"[A-Za-z_$][\w$]*|\d[\w.]*", src[k:k + 64])
            if m:
                ultimo = m.group(0); k += len(ultimo); continue
            ultimo = c; k += 1
        return k

    leer_codigo(0, None)
    return out


def _desescapar(s):
    try:
        return json.loads('"' + re.sub(r'(?<!\\)"', r'\"', s.replace("\\'", "'").replace("\\`", "`")) + '"')
    except ValueError:
        return s


# ------------------------------------------------------------ HTML
class _LectorHTML(html.parser.HTMLParser):
    ATTRS = ("title", "placeholder", "aria-label", "alt")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.textos, self.pila = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in ("img", "input", "meta", "link", "br"):
            self.pila.append(tag)
        for k, v in attrs:
            if k in self.ATTRS and v:
                self.textos.append(v)

    def handle_endtag(self, tag):
        if self.pila and self.pila[-1] == tag:
            self.pila.pop()

    def handle_data(self, data):
        if self.pila and self.pila[-1] in ("script", "style", "code"):
            return
        if data.strip():
            self.textos.append(data)


def _html_textos(src):
    lector = _LectorHTML()
    lector.feed(src)
    return lector.textos


# ------------------------------------------------------------ filtro
def es_visible(t, clases):
    t = " ".join(t.split())
    if not t or t in IGNORAR or len(t) < 2:
        return False
    if any(r.search(t) for r in IGNORAR_RE):
        return t in PALABRAS_VISIBLES
    palabras = t.split()
    if all(p in clases or re.fullmatch(r"[a-z][\w-]*", p) and p in clases for p in palabras):
        return False
    if re.fullmatch(r"[a-z0-9 _-]+", t) and all(p in clases or p in _NOMBRES_INTERNOS for p in palabras):
        return False
    return bool(re.search(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]{2}", t))


_NOMBRES_INTERNOS = {"btn", "carta-mod", "carta-tienda", "mini", "gris", "rojo", "verde", "naranja", "solo", "grande", "activo", "oculto", "muted", "peq"}


def textos_por_archivo():
    """Lista de (archivo, texto) de todo lo que ve la persona en js/*.js, app.js e index.html."""
    clases, salida = _clases_css(), []
    rutas = sorted(glob.glob(os.path.join(WEB, "js", "*.js"))) + [os.path.join(WEB, "app.js"), os.path.join(WEB, "index.html")]
    for ruta in rutas:
        with open(ruta, encoding="utf-8") as f:
            fuente = f.read()
        for t in (_html_textos if ruta.endswith(".html") else _js_textos)(fuente):
            t = " ".join(t.split())
            if es_visible(t, clases):
                salida.append((os.path.basename(ruta), t))
    return salida


def textos_visibles():
    return list(dict.fromkeys(t for _, t in textos_por_archivo()))


_BOTON_JS = re.compile(r'(?:\bboton\(\s*|\{ *texto: *(?:[\w.!]+ *\? *)?)(?:"([^"]+)"|`([^`]+)`)')
_TITULO_JS = re.compile(r'(?:\b(?:h3|tarjeta)\([^,()]*,[^,()]*,\s*|\b(?:confirmar|modal|pedir)\(\s*)(?:"([^"]+)"|`([^`]+)`)')
_BOTON_HTML = re.compile(r"<button[^>]*>(.*?)</button>", re.S)


def etiquetas():
    """Lista de (archivo, texto) de los botones y titulos de la interfaz: lo que va sin punto final."""
    salida = []
    for ruta in sorted(glob.glob(os.path.join(WEB, "js", "*.js"))):
        with open(ruta, encoding="utf-8") as f:
            fuente = f.read()
        for patron in (_BOTON_JS, _TITULO_JS):
            salida += [(os.path.basename(ruta), re.sub(r"\$\{[^}]*\}", MUESTRA, a or b)) for a, b in patron.findall(fuente)]
    with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
        for dentro in _BOTON_HTML.findall(f.read()):
            salida += [("index.html", " ".join(t.split())) for t in _html_textos(dentro)]
    return salida


# ------------------------------------------------------------ diccionarios
_GRUPO = re.compile(r"\((?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*\)\??")


def claves_de(archivo):
    """Los textos en espanol de un diccionario: sus claves, y sus patrones escritos como frase (con 7 en cada variable)."""
    with open(os.path.join(WEB, "idiomas", archivo), encoding="utf-8") as f:
        fuente = f.read()
    exactas = [json.loads(c) for c in re.findall(r'^\s*("(?:[^"\\]|\\.)*")\s*:', fuente, re.M)]
    patrones = [re.sub(r"\\(.)", r"\1", _GRUPO.sub(MUESTRA, p)) for p in re.findall(r"^\s*\[/\^?(.+?)\$?/[a-z]*, *[\"(]", fuente, re.M)]
    return exactas + patrones


def lista():
    """{idioma: nombre} de la LISTA de idiomas.js: los que ofrece BlockDeck."""
    with open(os.path.join(WEB, "idiomas.js"), encoding="utf-8") as f:
        dentro = re.search(r"const LISTA = \{(.*?)\};", f.read(), re.S).group(1)
    return dict(re.findall(r'(\w+): "([^"]+)"', dentro))


def traducidos():
    """Todos menos el espanol, que es en el que esta escrito BlockDeck."""
    return [i for i in lista() if i != "es"]


def preguntar(datos, *orden):
    """Lo que contesta revisar_idiomas.js. None si no hay node."""
    node = shutil.which("node")
    if not node:
        return None
    r = subprocess.run([node, os.path.join(AQUI, "revisar_idiomas.js"), WEB, *orden], input=json.dumps(datos), capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


# palabras y letras que solo son del espanol. A cada idioma se le suman las suyas: "de" y "que" no delatan nada en portugues
_SOLO_ESPANOL = r"[ñ¿¡]|\b(el|los|las|del|y|una|con|muy|hay|ya|también|todavía|ahora|aquí|puedes?|mis|pudo|otra vez|respaldos?|jugador(?:es)?|carpeta|prender|apagado|prendido)\b|\b\w+ción\b"
_ESPANOL_EN = {"en": r"[áéíóú]|\b(de|que|la|servidor|mundo|no se|esta|otra)\b", "pt": r"\b(en|un|otr[oa]s?|tus?|sus?|sin|nada que|la|lo|su|más|está[ns]?n|cuando)\b"}
_NO_CUENTA = re.compile(r"\{\w+\}|--servidor|minecraft-server-anterior|-antes-de-restaurar-|usuario:root|mods-respaldo-\d|D:.Respaldos|ajustes/mundo|Type y |"
                        + "|".join(("Español", "English", "Português")))


def pedazos_en_espanol(texto, idioma):
    """Las palabras en espanol que quedaron en `texto`, que ya deberia estar en `idioma`."""
    todo = "|".join(filter(None, (_SOLO_ESPANOL, _ESPANOL_EN.get(idioma))))
    return [m.group(0) for m in re.finditer(todo, _NO_CUENTA.sub("", texto), re.I)]


def sin_traduccion(textos, idioma="en"):
    return preguntar(textos, idioma)


def traducir(textos, idioma):
    return preguntar(textos, idioma, "--traducir")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    todos = textos_visibles()
    if "--todos" in sys.argv:
        print("\n".join(todos)); sys.exit()
    for idioma in traducidos():
        faltan = sin_traduccion(todos, idioma) or []
        print("\n".join(f"{idioma}: {t}" for t in faltan))
        print(f"# {idioma}: {len(todos) - len(faltan)} de {len(todos)} con traduccion", file=sys.stderr)
