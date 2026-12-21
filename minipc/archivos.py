#!/usr/bin/env python3
"""BlockHost - ver y cambiar a mano los archivos de configuracion de la carpeta del servidor (modo experto).

  lista                  los que se pueden abrir (JSON)
  leer RUTA              su texto, con las contrasenas tapadas, y su huella
  guardar                por la entrada {"ruta", "texto", "huella"}: solo si nadie lo cambio desde que se leyo
  deshacer RUTA HUELLA   lo que habia antes del ultimo cambio hecho aqui

Solo texto de configuracion, de hasta 1 MB y dentro de la carpeta del servidor: nada de enlaces, programas ni la EULA.
Antes de guardar queda una copia en BlockHost/archivos-copias (las ultimas 10 de cada uno).
Una contrasena nunca sale de esta PC: en su lugar va una marca, y al guardar vuelve la de verdad.
"""
import hashlib
import json
import os
import re
import stat
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perfil  # noqa: E402
from traer import RESERVADOS  # noqa: E402

try:
    import tomllib
except ImportError:                          # Python 3.10 o menos: los .toml se guardan sin revisar
    tomllib = None

EXTENSIONES = (".properties", ".yml", ".yaml", ".json", ".toml", ".txt", ".conf", ".cfg")
MAX_BYTES, MAX_COPIAS, MAX_LISTA = 1 << 20, 10, 3000
DE_PROGRAMAS = {"libraries", "versions", "cache", "logs", "crash-reports", "bundler", "debug"}         # nada de esto se configura
DEL_MUNDO = {"serverconfig"}                 # dentro de un mundo solo esto y lo suelto: lo demas es la partida
LISTAS = {"whitelist.json", "ops.json", "banned-players.json", "banned-ips.json", "usercache.json"}     # Minecraft las vuelve a escribir cuando quiere
DE_BLOCKHOST = re.compile(r"level-name|server-(port|ip)|query\.port|enable-rcon|rcon\..*|management-server-.*")
NO_SE_PUEDE = "Ese archivo no se puede abrir aquí. Elige otro de la lista."
CAMBIO = "Ese archivo cambió mientras lo tenías abierto. No se guardó nada: copia lo que escribiste, vuelve a abrirlo y cámbialo ahí."


# ---------------------------------------------------------------- cuales
def _es_mundo(carpeta):
    return os.path.isfile(os.path.join(carpeta, "level.dat"))


def _carpeta_sirve(srv, partes):
    """`partes`: las carpetas hasta el archivo."""
    if any(p.startswith(".") for p in partes) or (partes and partes[0].lower() in DE_PROGRAMAS):
        return False
    for i in range(len(partes)):
        if _es_mundo(os.path.join(srv, *partes[:i + 1])):
            return len(partes) == i + 1 or partes[i + 1].lower() in DEL_MUNDO
    return True


def _nombre_sirve(nombre):
    n = nombre.lower()
    return n.endswith(EXTENSIONES) and not n.startswith(".") and n != "eula.txt" and not n.endswith("_args.txt")          # esos ultimos son ordenes para Java


def _archivo(srv, ruta):
    """La ruta completa de "plugins/X/config.yml". Los nombres se miran uno por uno, y al final que de verdad este ahi: un enlace lleva a otro lado."""
    partes = ruta.split("/") if isinstance(ruta, str) and len(ruta) <= 400 else [""]
    if any(p in ("", ".", "..") or p != p.rstrip(". ") or RESERVADOS.fullmatch(p) or re.search(r'[\\:*?"<>|\x00-\x1f]', p) for p in partes):
        raise ValueError(NO_SE_PUEDE)
    if partes[-1].lower() == "eula.txt":
        raise ValueError("Las reglas de uso de Minecraft no se aceptan aquí. BlockHost te las muestra al prender el servidor.")
    completa = os.path.join(srv, *partes)
    if not _nombre_sirve(partes[-1]) or not _carpeta_sirve(srv, partes[:-1]):
        raise ValueError(NO_SE_PUEDE)
    if os.path.normcase(os.path.realpath(completa)) != os.path.normcase(os.path.join(os.path.realpath(srv), *partes)):
        raise ValueError(NO_SE_PUEDE)
    try:
        s = os.lstat(completa)
    except OSError:
        raise ValueError("Ese archivo ya no está. Actualiza la lista.") from None
    if not stat.S_ISREG(s.st_mode):
        raise ValueError(NO_SE_PUEDE)
    if s.st_size > MAX_BYTES:
        raise ValueError("Ese archivo pasa de 1 MB: es demasiado grande para abrirlo aquí.")
    return completa


def lista(srv):
    res = []
    for raiz, carpetas, nombres in os.walk(srv):
        partes = [] if raiz == srv else os.path.relpath(raiz, srv).split(os.sep)
        carpetas[:] = sorted(c for c in carpetas if _carpeta_sirve(srv, [*partes, c]) and not _es_enlace(os.path.join(raiz, c)))
        for n in sorted(filter(_nombre_sirve, nombres), key=str.lower):
            s = os.lstat(os.path.join(raiz, n))
            if stat.S_ISREG(s.st_mode) and s.st_size <= MAX_BYTES:
                res.append({"ruta": "/".join([*partes, n]), "bytes": s.st_size})
        if len(res) >= MAX_LISTA:
            break
    return {"archivos": res[:MAX_LISTA], "hay_mas": len(res) >= MAX_LISTA}


def _es_enlace(ruta):
    """Tambien las uniones de carpetas de Windows, que no son enlaces simbolicos."""
    return os.path.normcase(os.path.realpath(ruta)) != os.path.normcase(os.path.join(os.path.realpath(os.path.dirname(ruta)), os.path.basename(ruta)))


# ---------------------------------------------------------------- las contrasenas
SECRETO = re.compile(r"passw|passphrase|secret|token|webhook|credential|contrase|(^|[\W_])(pass|pwd|clave)($|[\W_])|(api|access|private|license|auth|encryption)[-_. ]?key", re.I)
MARCA = "•••{}•••"
MARCA_RE = re.compile(r"•••(\d{1,6})•••")
CON_COMILLAS = re.compile(r"""(["'])((?:(?!\1)[^\n\\]|\\.)*)\1[ \t]*[:=][ \t]*""")
DE_LINEA = re.compile(r"(?m)(?:^[ \t]*(?:(?:[#;]+|//)[ \t]*)?(?:-[ \t]+)?|[{,][ \t]*)(?:[A-Z]:)?([\w.\-][\w.\- ]{0,119}?)[ \t]*[:=][ \t]*")
SUELTOS = (re.compile(r"://[^\s/:@]*:([^\s@/]+)@"), re.compile(r"/api/webhooks/\d+/([\w-]+)"), re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----(.+?)-----END", re.S))
SIN_SECRETO = {"", "true", "false", "null", "none", "~", "[]", "{}"}


def _cierre(t, pos):
    """Donde termina la lista o el grupo que se abre en `pos`, sin contar lo que va entre comillas. Si no se cierra, hasta el final."""
    hondo = 0
    for m in re.compile(r'"(?:\\.|[^"\\])*"|\'[^\'\n]*\'|[\[{\]}]').finditer(t, pos):
        hondo += {"[": 1, "{": 1, "]": -1, "}": -1}.get(m.group(), 0)
        if hondo == 0:
            return m.end()
    return len(t)


def _bloque(t, pos, fin_linea):
    """YAML: el valor va en las lineas de abajo, mas adentro que su nombre (o con guion)."""
    ini = t.rfind("\n", 0, pos) + 1
    sangria = len(re.match(r"[ \t]*", t[ini:pos]).group())
    fin = fin_linea
    for m in re.compile(r"(?m)^([ \t]*)(.*)\n?").finditer(t, fin_linea + 1):
        adentro = len(m.group(1)) > sangria or (len(m.group(1)) == sangria and re.match(r"-[ \t]", m.group(2)))
        if m.start() == len(t) or (m.group(2).strip() and not adentro):
            break
        fin = m.end() - m.group().endswith("\n")
    return (fin_linea + 1, fin) if t[fin_linea + 1:fin].strip() else None


def _valor(t, pos, clase, hasta_coma):
    """(donde empieza, donde termina) el valor que empieza en `pos`, sin sus comillas. None si no hay nada que tapar."""
    fin_linea = t.find("\n", pos)
    fin_linea = len(t) if fin_linea < 0 else fin_linea
    if clase == ".properties":
        while t[pos:fin_linea].endswith("\\") and fin_linea < len(t):
            fin_linea = (t.find("\n", fin_linea + 1) + 1 or len(t) + 1) - 1
        return pos, fin_linea
    if t[pos:pos + 3] in ('"""', "'''"):
        fin = t.find(t[pos:pos + 3], pos + 3)
        return pos + 3, len(t) if fin < 0 else fin
    if t[pos:pos + 1] in ('"', "'"):
        m = re.compile(r'"((?:\\.|[^"\\])*)"|\'((?:\'\'|[^\'])*)\'', re.S).match(t, pos)
        return (m.start() + 1, m.end() - 1) if m else (pos, fin_linea)
    if t[pos:pos + 1] in ("[", "{"):
        return pos, _cierre(t, pos)
    if clase in (".yml", ".yaml") and re.fullmatch(r"([|>][+\-\d]*)?[ \t]*(#.*)?", t[pos:fin_linea]):
        return _bloque(t, pos, fin_linea)
    if hasta_coma:
        fin_linea = min([fin_linea, *(i for i in (t.find(c, pos, fin_linea) for c in ",}]") if i >= 0)])
    return pos, fin_linea


def tapar(t, clase):
    """(texto con marcas, lo que habia en cada una)"""
    if MARCA_RE.search(t):
        raise ValueError(NO_SE_PUEDE)
    vistos = [(m.start(1), 0, m) for r in SUELTOS for m in r.finditer(t)]
    vistos += [(m.end(), 1, m) for m in CON_COMILLAS.finditer(t) if SECRETO.search(m.group(2))]
    vistos += [(m.end(), 2, m) for m in DE_LINEA.finditer(t) if SECRETO.search(m.group(1))]
    partes, secretos, donde = [], [], 0
    for pos, como, m in sorted(vistos, key=lambda v: v[:2]):
        tramo = None if pos < donde else m.span(1) if como == 0 else _valor(t, pos, clase, como == 1)
        if not tramo:                         # ya va dentro de otro, o no hay nada
            continue
        ini, fin = tramo[0], tramo[0] + len(t[tramo[0]:tramo[1]].rstrip())
        if t[ini:fin].strip().lower().rstrip(",") in SIN_SECRETO:
            continue
        secretos.append(t[ini:fin])
        partes += [t[donde:ini], MARCA.format(len(secretos))]
        donde = fin
    return "".join([*partes, t[donde:]]), secretos


def destapar(t, secretos):
    def poner(m):
        n = int(m.group(1))
        if not 0 < n <= len(secretos):
            raise ValueError("Hay una contraseña tapada que no era de este archivo. Vuelve a abrirlo y cámbialo otra vez.")
        return secretos[n - 1]
    return MARCA_RE.sub(poner, t)


# ---------------------------------------------------------------- leer y escribir sin perder acentos ni saltos de linea
class Texto:
    def __init__(self, crudo):
        if b"\0" in crudo:
            raise ValueError("Ese archivo no es de texto y no se puede cambiar aquí.")
        try:
            self.letras, t = "utf-8", crudo.decode("utf-8")
        except UnicodeDecodeError:
            self.letras, t = "latin-1", crudo.decode("latin-1")
        self.marca_inicio = t.startswith("\ufeff")
        self.salto = "\r\n" if "\r\n" in t else "\n"
        self.texto = t.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")

    def bytes_de(self, t):
        try:
            return (("\ufeff" if self.marca_inicio else "") + t.replace("\n", self.salto)).encode(self.letras)
        except UnicodeEncodeError:
            raise ValueError("Ese archivo no acepta alguna de las letras o dibujos que escribiste. Quítalos y prueba otra vez.") from None


def huella(crudo):
    return hashlib.sha256(crudo).hexdigest()


def _leer(ruta):
    with open(ruta, "rb") as f:
        return f.read(MAX_BYTES + 1)


def _escribir(ruta, crudo, modo=None):
    tmp = ruta + ".nuevo"
    try:
        with open(tmp, "wb") as f:
            f.write(crudo)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, os.stat(ruta).st_mode & 0o777 if modo is None else modo)
        os.replace(tmp, ruta)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ---------------------------------------------------------------- que este bien escrito
def _linea_mala(n):
    raise ValueError(f"La línea {n} está mal escrita. No se guardó nada: revísala y prueba otra vez.")


def _revisar_json(t):
    try:
        json.loads(t)
    except json.JSONDecodeError as e:
        _linea_mala(e.lineno)
    except RecursionError:
        _linea_mala(1)


def _revisar_toml(t):
    if tomllib is None:
        return
    try:
        tomllib.loads(t)
    except tomllib.TOMLDecodeError as e:
        m = re.search(r"line (\d+)", str(e))
        _linea_mala(m.group(1) if m else t.count("\n") + 1)


def _revisar_props(t):
    sigue = False
    for n, l in enumerate(t.split("\n"), 1):
        suelta = not sigue and l.strip() and l.lstrip()[0] not in "#!" and not re.search(r"[=:]", l)
        if suelta or re.search(r"(?<!\\)(\\\\)*\\u(?![0-9a-fA-F]{4})", l):
            _linea_mala(n)
        sigue = (len(l) - len(l.rstrip("\\"))) % 2 == 1


def _revisar_yaml(t):
    """Sin una libreria solo se ve lo mas comun: YAML no deja usar tabuladores para meter una linea adentro."""
    for n, l in enumerate(t.split("\n"), 1):
        if re.match(r" *\t[ \t]*[^\s#]", l):
            _linea_mala(n)


REVISAR = {".json": _revisar_json, ".toml": _revisar_toml, ".properties": _revisar_props, ".yml": _revisar_yaml, ".yaml": _revisar_yaml}


def _bien_escrito(revisar, t):
    try:
        revisar(t)
        return True
    except ValueError:
        return False


def _revisar(clase, antes, ahora):
    """Uno que ya venia asi (JSON con comentarios, que algunos mods aceptan) no se rechaza."""
    revisar = REVISAR.get(clase)
    if revisar and _bien_escrito(revisar, antes):
        revisar(ahora)


def _props(t):
    pares = (re.match(r"\s*([^=:\s]+)\s*[=:]?\s*(.*)", l) for l in t.split("\n") if l.strip() and l.lstrip()[0] not in "#!")
    return {m.group(1).replace("\\", ""): m.group(2).strip() for m in pares if m}


def _sin_tocar_lo_de_blockhost(antes, ahora):
    a, b = _props(antes), _props(ahora)
    for k in sorted({*a, *b}):
        if DE_BLOCKHOST.fullmatch(k) and a.get(k) != b.get(k):
            raise ValueError(f"BlockHost usa {k} para manejar el servidor. Déjalo como estaba y prueba otra vez.")


# ---------------------------------------------------------------- copias para deshacer
def _carpeta_copias(datos, ruta):
    return os.path.join(datos, "archivos-copias", hashlib.sha1(os.path.normcase(ruta).encode("utf-8", "surrogateescape")).hexdigest())


def _copias(datos, ruta):
    """De la mas vieja a la mas nueva."""
    c = _carpeta_copias(datos, ruta)
    return [os.path.join(c, n) for n in sorted(os.listdir(c)) if re.fullmatch(r"\d{20}\.copia", n)] if os.path.isdir(c) else []


def _apartar(datos, ruta, crudo):
    c = _carpeta_copias(datos, ruta)
    os.makedirs(c, mode=0o700, exist_ok=True)
    nueva = os.path.join(c, f"{time.time_ns():020}.copia")
    fd = os.open(nueva, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)          # lleva las contrasenas de verdad
    with os.fdopen(fd, "wb") as f:
        f.write(crudo)
    for vieja in _copias(datos, ruta)[:-MAX_COPIAS]:
        os.remove(vieja)


# ---------------------------------------------------------------- lo que pide la pantalla
def _nota(ruta):
    return "listas" if ruta.lower() in LISTAS else "reinicio"


def _abrir(p, ruta, visto=None):
    """(ruta completa, bytes, Texto). Con `visto`, solo si sigue igual que cuando se leyo."""
    completa = _archivo(p.carpeta, ruta)
    crudo = _leer(completa)
    if visto is not None and huella(crudo) != visto:
        raise ValueError(CAMBIO)
    return completa, crudo, Texto(crudo)


def _clase(ruta):
    return os.path.splitext(ruta)[1].lower()


def leer(p, ruta):
    _, crudo, t = _abrir(p, ruta)
    texto, secretos = tapar(t.texto, _clase(ruta))
    return {"ruta": ruta, "texto": texto, "huella": huella(crudo), "tapados": len(secretos), "copias": len(_copias(p.datos, ruta)), "nota": _nota(ruta)}


def guardar(p, d):
    ruta, texto, visto = d.get("ruta"), d.get("texto"), d.get("huella")
    if not isinstance(texto, str) or not isinstance(visto, str) or "\0" in texto:
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    completa, crudo, antes = _abrir(p, ruta, visto)
    clase = _clase(ruta)
    nuevo = destapar(texto.replace("\r\n", "\n"), tapar(antes.texto, clase)[1])
    if nuevo == antes.texto:
        return {"mensaje": "No había nada que guardar."}
    escrito = antes.bytes_de(nuevo)
    if len(escrito) > MAX_BYTES:
        raise ValueError("Ese archivo pasa de 1 MB: es demasiado grande para abrirlo aquí.")
    _revisar(clase, antes.texto, nuevo)
    if ruta.lower() == "server.properties":
        _sin_tocar_lo_de_blockhost(antes.texto, nuevo)
    _apartar(p.datos, ruta, crudo)
    _escribir(completa, escrito)
    return {"mensaje": "Guardado."}


def deshacer(p, ruta, visto):
    completa, _, antes = _abrir(p, ruta, visto)
    copias = _copias(p.datos, ruta)
    if not copias:
        raise ValueError("No hay nada que deshacer en ese archivo.")
    crudo = _leer(copias[-1])
    if ruta.lower() == "server.properties":          # si el puerto o el mundo cambiaron desde entonces, esa copia ya no sirve
        _sin_tocar_lo_de_blockhost(antes.texto, Texto(crudo).texto)
    _escribir(completa, crudo)
    os.remove(copias[-1])
    return {"mensaje": "Listo, volvió a como estaba antes."}


def main(a):
    p = perfil.actual()
    if a == ["lista"]:
        return lista(p.carpeta)
    if len(a) == 2 and a[0] == "leer":
        return leer(p, a[1])
    if a == ["guardar"]:
        d = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        return guardar(p, d if isinstance(d, dict) else {})
    if len(a) == 3 and a[0] == "deshacer":
        return deshacer(p, a[1], a[2])
    raise ValueError("BlockHost no conoce esa opción. Actualízalo en todas tus PCs.")


if __name__ == "__main__":
    try:
        print(json.dumps({"ok": True, **main(sys.argv[1:])}))          # en ASCII: asi ninguna letra rara parte la linea
    except (ValueError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e) if type(e) is ValueError else "Otro programa está usando ese archivo. Ciérralo y prueba otra vez."}))
        sys.exit(1)
