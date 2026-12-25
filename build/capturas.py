"""Las capturas de la guia (docs/guia): salen de las pantallas de prueba_interfaz.py, con datos de mentira. No se retocan a mano.

    python build/capturas.py            las hace todas otra vez
    python build/capturas.py respaldos  solo las que tengan esa palabra en el nombre

Cada una sale en los dos temas y los dos idiomas, y su medida se anota en la pagina. capturas.json guarda las palabras que se leian en cada una: con eso
prueba_guia.py avisa cuando la pantalla ya dice otra cosa.
"""
import base64, json, os, re, sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GUIA = os.path.join(RAIZ, "docs", "guia")
sys.path[:0] = [os.path.join(RAIZ, "app", "pruebas"), os.path.join(RAIZ, "app")]
import pruebas  # noqa: E402,F401  (pone una carpeta temporal en vez de los datos de verdad)
from falso.navegador import TRAMOS, Navegador  # noqa: E402
from falso.panel import Panel  # noqa: E402
from prueba_interfaz import PANTALLAS  # noqa: E402

TEMAS, IDIOMAS = ("claro", "oscuro"), ("es", "en")
CARPETA = os.path.join(GUIA, "capturas")
HUELLAS = os.path.join(CARPETA, "capturas.json")
ESCALA, CALIDAD, MARGEN = 1.5, 0.8, 14
ANGOSTA, ANCHA = (700, 2400), (1100, 580)      # angosta: la letra se lee en un celular. Muy alta: nada queda por bajar

# captura -> (pantalla de prueba_interfaz, tamano de la ventana, que se recorta; None = la ventana entera)
RECORTES = {
    "inicio": ("inicio", ANCHA, None),
    "donde": ("entrada-pregunta", ANGOSTA, ".login:has(#bvPregunta)"),
    "que-jugar": ("crear-tipo", ANGOSTA, ".inst-jugar"),
    "crear": ("crear-listo", ANGOSTA, "#pag-instalar .inst"),
    "lista-blanca": ("jugadores-lista", ANGOSTA, "#jp-lista .tarjeta"),
    "direccion": ("invitar-cerrada", ANGOSTA, "#panelInvitar > .tarjeta:first-child"),
    "celular": ("invitar-celular", ANGOSTA, "#panelInvitar > .tarjeta:first-child"),
    "entrada": ("invitar-cerrada", ANGOSTA, "#otraCasa"),
    "tunel": ("invitar-tunel", ANGOSTA, "#otraCasa"),
    "por-que": ("invitar-por-que", ANGOSTA, "#porQue"),
    "mods": ("contenido-mods-buscar", ANGOSTA, "#pag-mods .buscador, #pag-mods .tarjeta:has(.c-tienda)"),
    "respaldos": ("respaldos", ANGOSTA, "#pag-deshacer .lista-filas"),
    "codigo-dar": ("ajustes-otras-codigo", ANGOSTA, "#cubiertaModal .modal"),
    "codigo-escribir": ("entrada-codigo", ANGOSTA, "#cajaConectar"),
    "que-paso": ("inicio-apagado", ANGOSTA, "#pag-inicio .diag.grave"),
}

# la caja que cubre todo lo que se recorta, y lo que se lee adentro
MEDIR = """selector => {
  const partes = selector ? [...document.querySelectorAll(selector)].filter(e => e.checkVisibility()) : [document.body], c = partes.map(e => e.getBoundingClientRect());
  if (!partes.length) return null;
  // solo lo que sale en la foto: lo de los lectores de pantalla mide un punto, y lo de mas abajo no cabe
  const cabe = e => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2 && r.top < innerHeight && e.checkVisibility({ visibilityProperty: true, opacityProperty: true }); };
  const leido = raiz => { const t = [], w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT); while (w.nextNode()) if (cabe(w.currentNode.parentElement)) t.push(w.currentNode.data); return t.join(" "); };
  const x = Math.min(...c.map(r => r.left)), y = Math.min(...c.map(r => r.top));
  return { caja: selector ? [x, y, Math.max(...c.map(r => r.right)) - x, Math.max(...c.map(r => r.bottom)) - y] : [0, 0, innerWidth, innerHeight],
    texto: partes.map(leido).join(" ") };
}"""
A_WEBP = """async ([datos, calidad]) => {
  const i = new Image(); i.src = "data:image/png;base64," + datos; await i.decode();
  const c = document.createElement("canvas"); c.width = i.width; c.height = i.height; c.getContext("2d").drawImage(i, 0, 0);
  const url = c.toDataURL("image/webp", calidad);
  if (!url.startsWith("data:image/webp")) throw new Error("este navegador no hace WebP");
  return url.split(",")[1];
}"""


def ruta(idioma, tema, nombre):
    return os.path.join(CARPETA, idioma, f"{nombre}-{tema}.webp")


def palabras(texto):
    """Solo palabras: la hora y las fechas se escriben distinto en cada navegador."""
    return " ".join(re.findall(r"[^\W\d_]{3,}", texto))


def mirar(navegador, nombre, idioma, tema="claro", foto=False):
    """(palabras que se leen en el recorte, PNG o None)"""
    cual, tamano, recorte = RECORTES[nombre]
    pantalla = next(x for x in PANTALLAS if x.nombre == cual)
    with Panel(**pantalla.panel) as panel, navegador.abrir(panel, tema, idioma, tamano=tamano, escala=ESCALA) as g:
        pantalla.llegar(g)
        g.p.mouse.move(0, 0)
        g.quieta()
        g.p.evaluate(TRAMOS)                   # repinta todo: la misma pantalla sale igual cada vez
        m = g.p.evaluate(MEDIR, recorte)
        if m is None or g.problemas():
            raise RuntimeError(f"{nombre} ({idioma}): {g.problemas() if m else 'no se encontro ' + recorte}")
        x, y, ancho, alto = m["caja"]
        margen = MARGEN if recorte else 0
        x0, y0 = max(0, x - margen), max(0, y - margen)
        x1, y1 = min(tamano[0], x + ancho + margen), min(tamano[1], y + alto + margen)
        png = g.p.screenshot(animations="disabled", clip={"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}) if foto else None
        return palabras(m["texto"]), png


def poner_medida(idioma, nombre, png):
    """width y height en la pagina: asi el texto no brinca mientras la captura carga."""
    ancho, alto = (round(int.from_bytes(png[i:i + 4], "big") / ESCALA) for i in (16, 20))
    pagina = os.path.join(GUIA, "" if idioma == "es" else idioma, "index.html")
    with open(pagina, encoding="utf-8") as f:
        texto = f.read()
    nuevo = re.sub(rf'(<img src="[./]*capturas/{idioma}/{nombre}-claro\.webp"[^>]* width=")\d+(" height=")\d+', rf"\g<1>{ancho}\g<2>{alto}", texto)
    if nuevo != texto:
        with open(pagina, "w", encoding="utf-8", newline="\n") as f:
            f.write(nuevo)


def leer_huellas():
    with open(HUELLAS, encoding="utf-8") as f:
        return json.load(f)


def hacer(filtro=""):
    huellas = leer_huellas() if os.path.exists(HUELLAS) else {}
    huellas = {n: h for n, h in huellas.items() if n in RECORTES}
    navegador = Navegador()
    try:
        convertir = navegador.navegador.new_page()
        for nombre in (n for n in RECORTES if filtro in n):
            huellas[nombre] = {}
            for idioma in IDIOMAS:
                for tema in TEMAS:
                    huellas[nombre][idioma], png = mirar(navegador, nombre, idioma, tema, foto=True)
                    destino = ruta(idioma, tema, nombre)
                    os.makedirs(os.path.dirname(destino), exist_ok=True)
                    with open(destino, "wb") as f:
                        f.write(base64.b64decode(convertir.evaluate(A_WEBP, [base64.b64encode(png).decode(), CALIDAD])))
                    print(f"{os.path.getsize(destino) // 1024:4} KB  {os.path.relpath(destino, RAIZ)}")
                poner_medida(idioma, nombre, png)
    finally:
        navegador.cerrar()
    with open(HUELLAS, "w", encoding="utf-8", newline="\n") as f:
        json.dump({n: huellas[n] for n in RECORTES if n in huellas}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    usadas = {os.path.normcase(ruta(i, t, n)) for i in IDIOMAS for t in TEMAS for n in RECORTES}
    for carpeta, _, archivos in os.walk(CARPETA):
        for sobra in (os.path.join(carpeta, a) for a in archivos if a.endswith(".webp")):
            if os.path.normcase(sobra) not in usadas:
                os.remove(sobra)               # de una captura que la guia ya no lleva


if __name__ == "__main__":
    hacer(*sys.argv[1:2])
