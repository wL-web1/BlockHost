"""Ajustes > Personalizar > Temas: un tema en un archivo .blocktheme, que se puede compartir.

Un tema solo lleva valores de una lista cerrada (js/opciones.js): nada de CSS, HTML, enlaces ni codigo. La ventana lo revisa (js/temas.js) y aqui se
revisa otra vez, al guardarlo y al traerlo. Una pieza desconocida no es un error (puede ser de una version mas nueva): la ventana la ignora y lo dice. La imagen se mide sin abrirla, para que una enorme no llene la memoria.
"""
import base64
import json
import os
import re

from nucleo import WEB, anotar
from reporte import carpeta_descargas

MAX_BYTES = 4 * 1024 * 1024          # con la imagen de fondo ya reducida cabe de sobra
MAX_CUERPO = MAX_BYTES + 200_000     # lo que puede medir la llamada entera (servidor.py)
MAX_NOMBRE, MAX_AUTOR, MAX_BOTONES, MAX_BOTON, MAX_COMANDO, MAX_PIEZAS = 40, 30, 24, 30, 300, 60
MAX_IMAGEN = 3_200_000               # letras: IMAGEN_MAX en js/personalizar.js
VACIAS = set("\u115f\u1160\u2800\u3164\uffa0")          # letras que no dibujan nada: un nombre hecho de ellas parece vacio
MAX_LADO = 1920                      # px: la ventana ya la reduce a esto
CLAVES = {"blockdeck", "blockhost", "version", "nombre", "autor", "apariencia", "gustos", "piezas", "imagen", "botones"}
IMAGEN_OK = re.compile(r"data:image/(webp|jpeg|png);base64,([A-Za-z0-9+/]+=*)\Z")          # la misma que IMAGEN_FONDO en js/personalizar.js
COLOR = re.compile(r"#[0-9a-f]{6}\Z")
PIEZA = re.compile(r"[a-z0-9-]{1,40}\Z")


def _la_lista():
    """js/opciones.js: la misma lista que usa la ventana. Es JSON entre la primera llave y la ultima."""
    with open(os.path.join(WEB, "js", "opciones.js"), encoding="utf-8") as f:
        texto = f.read()
    texto = texto[texto.index("LISTA_OPCIONES"):]
    return json.loads(texto[texto.index("{"):texto.rindex("}") + 1])


LISTA = _la_lista()
VERSION, VERSIONES = LISTA["version"], tuple(LISTA["versiones"])
APARIENCIA, OPCIONES = ({k: tuple(v for v, _ in lista) for k, lista in LISTA[parte].items()} for parte in ("apariencia", "gustos"))
DESLIZADORES = {k: (minimo, maximo) for k, (_, minimo, maximo, _, _) in LISTA["deslizadores"].items()}
PARTES = tuple(p for p, _ in LISTA["partes"])
MENU, ROLES, ZONAS, TAMANOS = (tuple(LISTA[k]) for k in ("menu", "roles", "zonas", "tamanos"))
NO_VALEN = {"CON", "PRN", "AUX", "NUL", *(f"{x}{i}" for x in ("COM", "LPT") for i in range(1, 10))}          # nombres que Windows no deja usar


def _es(v, tipo):
    return type(v) is tipo          # exacto: True no vale como 1


def _entero(v):
    """Para la ventana 2 y 2.0 son lo mismo: aqui tambien."""
    return _es(v, int) or _es(v, float) and v.is_integer()


def _linea(v, maximo):
    return _es(v, str) and bool(v.strip()) and len(v) <= maximo and v.isprintable() and not VACIAS & set(v)


def _lista(v, validos):
    return _es(v, list) and all(_es(x, str) and x in validos for x in v) and len(set(v)) == len(v)


def _colores(v):
    return _es(v, dict) and all(t in ("oscuro", "claro") and _es(c, dict) and all(r in ROLES and _es(x, str) and COLOR.match(x) for r, x in c.items()) for t, c in v.items())


def _gusto(clave, v):
    if clave in OPCIONES:
        return _es(v, str) and v in OPCIONES[clave]
    if clave in DESLIZADORES:
        return v == "" or _entero(v) and DESLIZADORES[clave][0] <= v <= DESLIZADORES[clave][1]
    if clave == "color":
        return _es(v, str) and (v == "" or bool(COLOR.match(v)))
    return {"colores": _colores, "menuOrden": lambda x: _lista(x, MENU), "menuOcultas": lambda x: _lista(x, (*MENU, "ayuda")), "partesOcultas": lambda x: _lista(x, PARTES)}.get(clave, lambda x: False)(v)


def _piezas(zona, v):
    if zona not in ZONAS or not _es(v, list) or len(v) > MAX_PIEZAS:
        return False
    if zona != "inicio":
        return all(_es(x, str) and PIEZA.match(x) for x in v)
    return all(_es(x, list) and len(x) == 2 and _es(x[0], str) and PIEZA.match(x[0]) and _entero(x[1]) and x[1] in TAMANOS for x in v)


def _boton(b):
    return (_es(b, dict) and set(b) <= {"nombre", "comando", "confirmar"} and _linea(b.get("nombre"), MAX_BOTON) and _linea(b.get("comando"), MAX_COMANDO)
            and bool(b["comando"].strip().lstrip("/").strip()) and _es(b.get("confirmar", False), bool))


def medidas(formato, d):
    """(ancho, alto) leidos de la cabecera, sin abrir la imagen. None si no es de ese formato."""
    entero = lambda a, b, orden="little": int.from_bytes(d[a:b], orden)
    if formato == "png":
        return (entero(16, 20, "big"), entero(20, 24, "big")) if d[:8] == b"\x89PNG\r\n\x1a\n" and d[12:16] == b"IHDR" and len(d) >= 24 else None
    if formato == "webp":
        if d[:4] != b"RIFF" or d[8:12] != b"WEBP" or len(d) < 30:
            return None
        if d[12:16] == b"VP8X":
            return entero(24, 27) + 1, entero(27, 30) + 1
        if d[12:16] == b"VP8L" and d[20] == 0x2F:
            n = entero(21, 25)
            return (n & 0x3FFF) + 1, (n >> 14 & 0x3FFF) + 1
        return (entero(26, 28) & 0x3FFF, entero(28, 30) & 0x3FFF) if d[12:16] == b"VP8 " and d[23:26] == b"\x9d\x01\x2a" else None
    if d[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 <= len(d) and d[i] == 0xFF:          # los bloques de un jpeg: marca, largo, datos
        if d[i + 1] in range(0xC0, 0xD0) and d[i + 1] not in (0xC4, 0xC8, 0xCC):
            return entero(i + 7, i + 9, "big"), entero(i + 5, i + 7, "big")
        largo = entero(i + 2, i + 4, "big")
        if largo < 2:
            return None
        i += 2 + largo
    return None


def _imagen(v):
    m = IMAGEN_OK.match(v) if _es(v, str) and len(v) <= MAX_IMAGEN else None
    try:
        mide = m and medidas(m[1], base64.b64decode(m[2], validate=True))
    except ValueError:
        return False
    return bool(mide) and all(0 < x <= MAX_LADO for x in mide)


def _partes(d, clave, sirve):
    """Cada valor de d[clave] tiene que servir; si no, se dice cual."""
    parte = d.get(clave, {})
    if not _es(parte, dict):
        raise ValueError(f"El tema trae algo que no se permite: {clave}.")
    for k, v in parte.items():
        if not sirve(k, v):
            raise ValueError(f"El tema trae algo que no se permite: {str(k)[:40]}.")


def revisar(d):
    """ValueError si no es un tema, o si trae algo fuera de la lista."""
    if not _es(d, dict) or (d.get("blockdeck") or d.get("blockhost")) != "tema":
        raise ValueError("Ese archivo no es un tema de BlockDeck.")
    if not _entero(d.get("version")) or d["version"] not in VERSIONES:
        raise ValueError("Ese tema es de otra versión de BlockDeck.")
    sobra = sorted(set(d) - CLAVES)
    if sobra:
        raise ValueError(f"El tema trae algo que no se permite: {sobra[0][:40]}.")
    if not _linea(d.get("nombre"), MAX_NOMBRE) or "autor" in d and not _linea(d["autor"], MAX_AUTOR):
        raise ValueError("El nombre del tema o de quien lo hizo no se puede leer.")
    _partes(d, "apariencia", lambda k, v: k in APARIENCIA and _es(v, str) and v in APARIENCIA[k])
    _partes(d, "gustos", _gusto)
    _partes(d, "piezas", _piezas)
    if "imagen" in d and not _imagen(d["imagen"]) or d.get("gustos", {}).get("fondo") == "imagen" and "imagen" not in d:
        raise ValueError("La imagen de fondo del tema no es una imagen, o es enorme.")
    botones = d.get("botones", [])
    if not _es(botones, list) or len(botones) > MAX_BOTONES or not all(_boton(b) for b in botones):
        raise ValueError("Los botones del tema no se pueden leer.")


def _archivo(nombre):
    """El nombre del tema, como nombre de archivo que sirve en Windows y en Linux."""
    limpio = " ".join("".join(c for c in nombre if c.isalnum() or c in " -_").split())
    return "Tema" if not limpio else f"Tema {limpio}" if limpio.upper() in NO_VALEN else limpio


def guardar(datos, carpeta=None):
    """Escribe el tema en <nombre>.blocktheme, en Descargas. Devuelve {"ruta", "archivo"}; ValueError si no es un tema."""
    revisar(datos)
    texto = json.dumps(datos, ensure_ascii=False, indent=1)
    if len(texto.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Tu tema es muy grande para guardarlo. Quita la imagen de fondo y prueba otra vez.")
    carpeta, base = carpeta or carpeta_descargas(), _archivo(datos["nombre"])
    for i in range(1, 1000):
        ruta = os.path.join(carpeta, base + (f" ({i})" if i > 1 else "") + ".blocktheme")
        try:
            with open(ruta, "x", encoding="utf-8") as f:
                f.write(texto)
        except FileExistsError:
            continue
        anotar("tema guardado en un archivo")
        return {"ruta": ruta, "archivo": os.path.basename(ruta)}
    raise RuntimeError("Ya hay muchos temas con ese nombre en tu carpeta de Descargas. Borra los viejos.")
