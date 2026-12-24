#!/usr/bin/env python3
"""BlockDeck - traer un servidor o un mundo que ya existe: una carpeta, un .zip (de Aternos, de Realms, de un jugador...) o un respaldo de BlockDeck (.tar.gz).

  mirar RUTA             que es: servidor o mundo, de que version, que trae (JSON)
  mundo RUTA NOMBRE      pone ese mundo en el servidor como uno mas (JSON); RUTA "-" es BlockHost/traer.zip, y luego se borra

Solo se copia lo que hace falta: mundos, mods o plugins, su configuracion y las listas de jugadores. Nunca programas ni
el .jar del servidor (BlockDeck baja el oficial). Lo que se trajo se queda intacto donde estaba.
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras  # noqa: E402
import perfil  # noqa: E402
from modpack import PROGRAMAS, _de_modrinth  # noqa: E402

MAX_ARCHIVOS, MAX_NIVEL, MAX_LEER = 300000, 64 << 20, 16 << 20
RESERVA = 2 << 30          # lo que tiene que quedar libre en el disco
VERSION = re.compile(r"\d{1,3}\.\d{1,2}(\.\d{1,2})?")
CARPETAS = {"config", "defaultconfigs", "kubejs", "scripts", "mods", "plugins"}
ARCHIVOS = {"whitelist.json", "ops.json", "banned-players.json", "banned-ips.json", "usercache.json", "server-icon.png",
            "bukkit.yml", "spigot.yml", "paper.yml", "purpur.yml", "commands.yml", "permissions.yml", "help.yml"}
# de server.properties: esto lo decide BlockDeck (puertos, claves y quien entra)
NO_AJUSTES = re.compile(r"server-port|server-ip|query\..*|enable-query|rcon\..*|enable-rcon|broadcast-.*|online-mode|white-list|enforce-whitelist|level-name|level-seed|management-.*|enable-jmx.*|eula|debug")
DIMENSIONES = {"_nether": "DIM-1", "_the_end": "DIM1"}          # Paper guarda cada dimension en su propia carpeta
NO_ES = "Ahí no hay un servidor ni un mundo de Minecraft Java. Elige otro."
DANADO = "Ese archivo está dañado. Descárgalo otra vez o elige otro."
ROTO = (zipfile.BadZipFile, tarfile.TarError, zlib.error, EOFError, NotImplementedError)
RESERVADOS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)


# ---------------------------------------------------------------- de donde sale
def _ruta_ok(ruta):
    """"a/b.dat", o None si ese archivo no se puede copiar sin riesgo."""
    ruta = ruta.replace("\\", "/")
    partes = ruta.split("/")
    if ruta.startswith("/") or re.match(r"[A-Za-z]:", ruta) or ".." in partes:
        raise ValueError("Ese archivo no es seguro: quiere escribir fuera de su carpeta. No se copió nada.")
    if any(p in ("", ".") or p != p.rstrip(". ") or RESERVADOS.fullmatch(p) or re.search(r'[:*?"<>|\x00-\x1f]', p) for p in partes):
        return None
    return ruta


class Carpeta:
    def __init__(self, ruta):
        self.ruta, self.archivos = ruta, {}
        for raiz, _, nombres in os.walk(ruta):          # no sigue enlaces
            for n in nombres:
                completa = os.path.join(raiz, n)
                r = _ruta_ok(os.path.relpath(completa, ruta).replace(os.sep, "/"))
                if r and not os.path.islink(completa) and os.path.isfile(completa):
                    self.archivos[r] = os.path.getsize(completa)
            if len(self.archivos) > MAX_ARCHIVOS:
                raise ValueError("Ahí hay demasiados archivos. Elige solo la carpeta del servidor o del mundo.")

    def __enter__(self): return self
    def __exit__(self, *_): return None

    def abrir(self, ruta):
        return open(os.path.join(self.ruta, *ruta.split("/")), "rb")


class Zip:
    def __init__(self, ruta):
        try:
            self.z = zipfile.ZipFile(ruta)
        except (OSError, zipfile.BadZipFile):
            raise ValueError("Ese archivo no es un .zip o está dañado. Descárgalo otra vez.") from None
        self.archivos, self.de = {}, {}
        try:
            self._mirar()
        except ValueError:          # si no se cierra, en Windows ya no se puede borrar
            self.z.close()
            raise

    def _mirar(self):
        for i in self.z.infolist():
            if i.is_dir() or i.external_attr >> 16 & 0o170000 == 0o120000:          # un enlace no se sigue
                continue
            if i.flag_bits & 1:
                raise ValueError("Ese .zip tiene contraseña. Quítasela y prueba otra vez.")
            r = _ruta_ok(i.filename)
            if r:
                self.archivos[r], self.de[r] = i.file_size, i
        if len(self.archivos) > MAX_ARCHIVOS:
            raise ValueError("Ahí hay demasiados archivos. Elige solo la carpeta del servidor o del mundo.")

    def __enter__(self): return self
    def __exit__(self, *_): self.z.close()

    def abrir(self, ruta):
        return self.z.open(self.de[ruta])


class Tar:
    """Un respaldo de BlockDeck. Los archivos quedan en el orden en que estan dentro: leerlos en otro orden es descomprimirlo todo cada vez."""

    def __init__(self, ruta):
        self.archivos, self.de = {}, {}
        try:
            self.t = tarfile.open(ruta, "r:gz")
            for m in self.t:
                r = _ruta_ok(m.name) if m.isfile() else None          # ni enlaces ni carpetas
                if r:
                    self.archivos[r], self.de[r] = m.size, m
                if len(self.archivos) > MAX_ARCHIVOS:
                    raise ValueError("Ahí hay demasiados archivos. Elige solo la carpeta del servidor o del mundo.")
        except (*ROTO, OSError):
            raise ValueError(DANADO) from None

    def __enter__(self): return self
    def __exit__(self, *_): self.t.close()

    def abrir(self, ruta):
        return self.t.extractfile(self.de[ruta])


def fuente(ruta):
    if os.path.isdir(ruta):
        return Carpeta(ruta)
    try:
        with open(ruta, "rb") as f:          # por lo que es, no por su nombre: lo que se sube se llama traer.zip
            es_tar = f.read(2) == b"\x1f\x8b"
    except OSError:
        es_tar = False
    return Tar(ruta) if es_tar else Zip(ruta)


def _en_orden(f, lista, cual):
    orden = {r: i for i, r in enumerate(f.archivos)}
    return sorted(lista, key=lambda x: orden[cual(x)])


def _leer(f, ruta, maximo=MAX_LEER):
    if f.archivos.get(ruta, maximo + 1) > maximo:
        return b""
    with f.abrir(ruta) as a:
        return a.read(maximo)


def _bajo(f, base):
    """{ruta desde base: ruta completa}"""
    pre = base + "/" if base else ""
    return {r[len(pre):]: r for r in f.archivos if r.startswith(pre)}


# ---------------------------------------------------------------- que es
def _padres(f, nombre):
    """Las carpetas menos hondas que tienen ese archivo."""
    hay = [r[:-len(nombre)].rstrip("/") for r in f.archivos if r == nombre or r.endswith("/" + nombre)]
    hondo = lambda b: b.count("/") + 1 if b else 0
    return [b for b in hay if hondo(b) == min(map(hondo, hay))], min(map(hondo, hay), default=99)


def _sin_dimension(nombre):
    return next((nombre[:-len(s)] for s in DIMENSIONES if nombre.endswith(s)), nombre)


def _raiz(f):
    """("servidor" o "mundo", su carpeta)"""
    srv, hondo_srv = _padres(f, "server.properties")
    mundos, hondo_mundo = _padres(f, "level.dat")
    if srv and hondo_srv <= hondo_mundo:
        if len(srv) > 1:
            raise ValueError("Ahí hay varios servidores. Elige solo la carpeta de uno.")
        return "servidor", srv[0]
    if not mundos:
        raise ValueError(NO_ES)
    principales = [m for m in mundos if _sin_dimension(m) == m or _sin_dimension(m) not in mundos]
    if len(principales) > 1:
        raise ValueError("Ahí hay varios mundos. Elige solo la carpeta de uno.")
    return "mundo", principales[0]


def _nivel(f, base):
    import mundos_mods
    datos = _leer(f, (base + "/" if base else "") + "level.dat", MAX_NIVEL)
    try:
        d = zlib.decompressobj(47).decompress(datos, MAX_NIVEL) if datos[:2] == b"\x1f\x8b" else datos
        nivel = mundos_mods._nbt(d).get("Data")
        if isinstance(nivel, dict):
            return nivel
    except Exception:          # el formato lo dice el archivo: cualquier cosa puede fallar al leerlo
        pass
    if any(r.startswith("db/") for r in _bajo(f, base)):
        raise ValueError("Ese mundo es de Bedrock. BlockDeck solo puede traer mundos de Minecraft Java.")
    raise ValueError("Ese mundo está dañado: no se pudo leer su level.dat.")


def version_de_nivel(nivel):
    v = nivel.get("Version")
    return str(v.get("Name") or "") if isinstance(v, dict) else ""


def tupla(v):
    n = tuple(int(x) for x in re.findall(r"\d+", v)[:3])
    return n + (0,) * (3 - len(n))


def _tipo(rel, marcas=""):
    """Con que programa corria, por los archivos que deja."""
    def hay(patron):
        return any(re.match(patron, r) for r in rel)
    for tipo, pista in (("quilt", r"quilt-server|\.quilt/|libraries/org/quiltmc/"), ("fabric", r"fabric-server|\.fabric/|libraries/net/fabricmc/"),
                        ("neoforge", r"libraries/net/neoforged/|neoforge-"), ("forge", r"libraries/net/minecraftforge/|forge-"), ("purpur", r"purpur\.yml$|config/purpur|purpur-"),
                        ("paper", r"paper|config/paper-|spigot\.yml$|bukkit\.yml$|plugins/[^/]+\.jar$")):
        if hay(pista):
            return tipo
    if hay(r"mods/[^/]+\.jar$"):          # un respaldo no trae el programa: lo dice el mundo
        return next((t for t in ("neoforge", "forge", "quilt") if t in marcas), "fabric")
    return "vanilla"


def _version_y_cargador(f, rel):
    """(version de Minecraft, version del cargador) segun los archivos del programa; "" lo que no se sepa."""
    for r in rel:
        m = re.match(r"libraries/net/minecraftforge/forge/(\d[\d.]*)-(\d[\d.]*)/", r)
        if m:
            return m.group(1), m.group(2)
    neo = next((m.group(1) for r in rel if (m := re.match(r"libraries/net/neoforged/neoforge/(\d[\w.\-]*)/", r))), "")
    if neo:          # 21.1.77 es para Minecraft 1.21.1
        a, b = tupla(neo)[:2]
        return (f"1.{a}" + (f".{b}" if b else "") if a < 26 else ""), neo
    if "version_history.json" in rel:
        m = re.search(r"MC: (" + VERSION.pattern + r")\)", _leer(f, rel["version_history.json"]).decode("utf-8", "replace"))
        if m:
            return m.group(1), ""
    if ".novamc-version" in rel:
        v = _leer(f, rel[".novamc-version"]).decode("utf-8", "replace").strip()
        if VERSION.fullmatch(v):
            return v, ""
    vistas = {m.group(1) for r in rel if (m := re.match(r"(?:versions/|(?:paper|purpur|spigot|minecraft_server|fabric-server-mc|server)[-.])(" + VERSION.pattern + r")(?=[/\-.])", r))}
    return max(vistas, key=tupla, default=""), ""


def _texto_de_props(datos):
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos.decode("latin-1")


def _props(f, rel):
    texto = _texto_de_props(_leer(f, rel["server.properties"], 1 << 20)) if "server.properties" in rel else ""
    return {k.strip(): v.strip() for k, sep, v in (l.partition("=") for l in texto.splitlines()) if sep and not k.startswith("#")}


def escapar(v):
    """Minecraft lee los acentos de server.properties en cualquier version si van como \\u00e9."""
    return "".join(c if " " <= c <= "~" else "".join(f"\\u{x:04x}" for x in _utf16(c)) for c in v if c not in "\r\n")


def _utf16(c):
    b = c.encode("utf-16-be", "replace")
    return [b[i] << 8 | b[i + 1] for i in range(0, len(b), 2)]


def _limpio(nombre):
    """El texto que ve la persona: sin codigos de color ni barras."""
    import mundos_mods
    return re.sub(r"\s+", " ", re.sub("§.", "", mundos_mods.texto_de_java(nombre).replace("\n", " "))).strip()


def nombre_de_carpeta(nombre, usados=()):
    """Un nombre que sirve en BlockDeck, parecido al que tenia."""
    import unicodedata
    n = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    n = re.sub(r"[^A-Za-z0-9_-]+", "_", n).strip("_-")[:36] or "mundo"
    if n.lower() in CARPETAS | {"logs", "libraries", "versions", "cache"}:
        n = "mundo_" + n
    base, i = n, 2
    while n.lower() in {u.lower() for u in usados}:
        n, i = f"{base}_{i}", i + 1
    return n


def _mundos(f, clase, raiz, props):
    """[(carpeta completa, nombre en BlockDeck)], el que se juega primero."""
    rel = _bajo(f, raiz)
    if clase == "mundo":
        padre, _, propio = raiz.rpartition("/")
        res = [(raiz, "world")]
        if propio:
            res += [(raiz + s, "world" + s) for s in DIMENSIONES if (raiz + s) + "/level.dat" in f.archivos]
        return res
    carpetas = sorted({r.split("/")[0] for r in rel if re.fullmatch(r"[^/]+/level\.dat", r)})
    import mundos_mods
    activo = mundos_mods.texto_de_java(props.get("level-name") or "world").strip("./\\")
    if activo not in carpetas and carpetas:
        activo = next((c for c in carpetas if _sin_dimension(c) == c), carpetas[0])
    res, usados = [], []
    for c in sorted(carpetas, key=lambda c: (_sin_dimension(c) != activo, _sin_dimension(c) != c, c)):
        base = _sin_dimension(c)
        ya = next((n for r, n in res if r.rpartition("/")[2] == base), None) if base != c else None
        nombre = ya + c[len(base):] if ya else nombre_de_carpeta(c, usados)
        usados.append(nombre)
        res.append(((raiz + "/" if raiz else "") + c, nombre))
    return res


def _jars(f, raiz, tipo):
    """{ruta desde la raiz: sha512} de los mods o plugins."""
    usa = extras.que_usa(tipo)
    res = {}
    for r, completa in _en_orden(f, _bajo(f, raiz).items(), lambda x: x[1]):
        if usa and re.fullmatch(usa + r"/[^/]+\.jar", r):
            h = hashlib.sha512()
            with f.abrir(completa) as a:
                for trozo in iter(lambda: a.read(1 << 20), b""):
                    h.update(trozo)
            res[r] = h.hexdigest()
    return res


def _que_es(f, ruta):
    clase, raiz = _raiz(f)
    rel = _bajo(f, raiz)
    props = _props(f, rel) if clase == "servidor" else {}
    mundos = _mundos(f, clase, raiz, props)
    niveles = [_nivel(f, m) for m, n in mundos if _sin_dimension(n) == n]
    marcas = " ".join(str(x) for n in niveles[:1] for x in (n.get("ServerBrands") or [])).lower()
    tipo = _tipo(rel, marcas) if clase == "servidor" else next((t for t in ("neoforge", "forge", "quilt", "fabric") if t in marcas), "vanilla")
    version, loader = _version_y_cargador(f, rel) if clase == "servidor" else ("", "")
    del_mundo = max((version_de_nivel(n) for n in niveles), key=tupla, default="")
    if del_mundo and not VERSION.fullmatch(del_mundo):
        raise ValueError(f"Ese mundo es de una versión de prueba de Minecraft ({del_mundo[:30]}). BlockDeck solo puede traer versiones terminadas.")
    if version and tupla(del_mundo) > tupla(version):          # un mundo no se puede bajar de version
        version, loader = del_mundo, ""
    version = version or del_mundo
    if not VERSION.fullmatch(version):
        raise ValueError("Ese mundo es de una versión muy vieja y no dice cuál. Ábrelo una vez en tu Minecraft, guárdalo y prueba otra vez.")
    nombre = _limpio(props.get("motd", "")) if clase == "servidor" else _limpio(str(niveles[0].get("LevelName") or ""))
    return {"clase": clase, "raiz": raiz, "nombre": nombre[:59] or os.path.splitext(os.path.basename(ruta.rstrip("/\\")))[0][:59], "tipo": tipo, "version": version, "loader": loader,
            "version_mundo": del_mundo, "mundos": mundos, "props": props}


def mirar(ruta):
    """Lo que hay que ensenar antes de traerlo."""
    with fuente(ruta) as f:
        d = _que_es(f, ruta)
        jars = _jars(f, d["raiz"], d["tipo"]) if d["clase"] == "servidor" else {}
        buenos = _de_modrinth(set(jars.values()))
        van = [c for r, c, _ in _lo_que_va(f, d, set())]
        return {"ok": True, **{k: d[k] for k in ("clase", "nombre", "tipo", "version", "loader", "version_mundo")},
                "mundos": [n for _, n in d["mundos"] if _sin_dimension(n) == n], "mods": len(jars), "sin_revisar": sorted(os.path.basename(r) for r, h in jars.items() if h not in buenos),
                "mb": round(sum(f.archivos[c] for c in van) / 1048576, 1), "sin_cuenta": d["props"].get("online-mode") == "false",
                "abierto": d["clase"] == "servidor" and d["props"].get("white-list") != "true"}


# ---------------------------------------------------------------- copiar
def _lo_que_va(f, d, apartados):
    """[(destino, ruta en la fuente, es de un mundo)]"""
    res = []
    for carpeta, nombre in d["mundos"]:
        for r, completa in _bajo(f, carpeta).items():
            if r != "session.lock" and not r.lower().endswith((*PROGRAMAS, ".jar")):
                res.append((f"{nombre}/{r}", completa, True))
    if d["clase"] == "mundo":
        return res
    usa = extras.que_usa(d["tipo"])
    for r, completa in _bajo(f, d["raiz"]).items():
        primera, _, resto = r.partition("/")
        if r.lower().endswith(PROGRAMAS) or (primera not in CARPETAS if resto else r not in ARCHIVOS):
            continue
        if r.lower().endswith(".jar"):
            if primera != usa or "/" in resto:
                continue
            r = f"{usa}-desactivados/{resto}" if r in apartados else r
        res.append((r, completa, False))
    return res


def _copiar(f, van, carpeta, avisar):
    total, hecho, ultimo = sum(f.archivos[c] for _, c, _ in van) or 1, 0, -1
    if shutil.disk_usage(carpeta).free < total + RESERVA:
        raise ValueError(f"No hay espacio para copiarlo. Se necesitan {(total + RESERVA) / (1 << 30):.1f} GB libres.")
    for r, completa, _ in _en_orden(f, van, lambda x: x[1]):
        destino = os.path.join(carpeta, *r.split("/"))
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        quedan = f.archivos[completa]
        try:
            with f.abrir(completa) as a, open(destino, "wb") as s:
                while trozo := a.read(1 << 20):
                    quedan -= len(trozo)
                    if quedan < 0:          # el .zip dice que ocupa menos de lo que ocupa
                        raise ValueError(DANADO)
                    s.write(trozo)
        except ROTO:
            raise ValueError(DANADO) from None
        hecho += f.archivos[completa]
        if hecho * 100 // total != ultimo:
            ultimo = hecho * 100 // total
            avisar(ultimo)


def _juntar_dimensiones(carpeta, tipo):
    """Un mundo de Paper que ahora va a correr sin Paper: el Nether y el End vuelven a estar dentro del mundo."""
    if tipo in extras.DE_PLUGINS:
        return
    for n in os.listdir(carpeta):
        base = _sin_dimension(n)
        dim = DIMENSIONES.get(n[len(base):])
        origen, destino = os.path.join(carpeta, n), os.path.join(carpeta, base)
        if not dim or not os.path.isdir(os.path.join(origen, dim)) or not os.path.isfile(os.path.join(destino, "level.dat")):
            continue
        if not os.path.exists(os.path.join(destino, dim)):
            shutil.move(os.path.join(origen, dim), os.path.join(destino, dim))
            shutil.rmtree(origen)


def ajustes(props):
    """Las lineas de server.properties que se quedan como estaban."""
    return {k: escapar(v) for k, v in props.items() if re.fullmatch(r"[a-z0-9.\-]{2,60}", k) and not NO_AJUSTES.fullmatch(k)}


def comprobar_version(d, version):
    if tupla(d["version_mundo"]) > tupla(version):
        raise ValueError(f"Ese mundo es de Minecraft {d['version_mundo']} y no se puede abrir en {version}. Un mundo no se puede bajar de versión.")


def poner(ruta, carpeta, tipo, version, confio=False, avisar=lambda pct: None):
    """Lo copia en una carpeta de servidor nueva. -> {mundo, ajustes, apartados}"""
    with fuente(ruta) as f:
        d = _que_es(f, ruta)
        comprobar_version(d, version)
        apartados = set()
        if d["clase"] == "servidor" and not confio:
            jars = _jars(f, d["raiz"], d["tipo"])
            apartados = {r for r, h in jars.items() if h not in _de_modrinth(set(jars.values()))} if jars else set()
        _copiar(f, _lo_que_va(f, d, apartados), carpeta, avisar)
    _juntar_dimensiones(carpeta, tipo)
    return {"clase": d["clase"], "nombre": d["nombre"], "mundo": d["mundos"][0][1] if d["mundos"] else "world", "ajustes": ajustes(d["props"]), "apartados": sorted(os.path.basename(a) for a in apartados)}


def poner_mundo(ruta, nombre):
    """Un mundo mas en el servidor de siempre. No lo prende ni lo activa."""
    import mundos_mods as mm
    if not mm.MUNDO_OK.match(nombre or ""):
        raise ValueError("Ese nombre no sirve. Usa letras, números, - o _, sin espacios ni acentos.")
    if any(os.path.exists(os.path.join(mm.SRV, nombre + s)) for s in ("", *DIMENSIONES)):
        raise ValueError(f"Ya existe algo llamado '{nombre}'.")
    nuevo = os.path.join(mm.SRV, ".trayendo")
    shutil.rmtree(nuevo, ignore_errors=True)          # de una vez que se corto
    os.makedirs(nuevo)
    try:
        with fuente(ruta) as f:
            d = _que_es(f, ruta)
            comprobar_version(d, mm.VERSION_MC)
            principal = d["mundos"][0][1] if d["mundos"] else ""
            if not principal:
                raise ValueError(NO_ES)
            van = [(nombre + r[len(principal):], c, m) for r, c, m in _lo_que_va(f, d, set()) if m and _sin_dimension(r.split("/")[0]) == principal]
            _copiar(f, van, nuevo, lambda pct: None)
        _juntar_dimensiones(nuevo, mm.TIPO)
        for n in sorted(os.listdir(nuevo), reverse=True):          # el mundo, al final: si falta, no hay mundo a medias en la lista
            os.rename(os.path.join(nuevo, n), os.path.join(mm.SRV, n))
    finally:
        shutil.rmtree(nuevo, ignore_errors=True)
    viejo = d["version_mundo"] and tupla(d["version_mundo"]) < tupla(mm.VERSION_MC)
    return {"ok": True, "mensaje": f"Mundo '{nombre}' listo." + (f" Es de Minecraft {d['version_mundo']}: al jugarlo pasa a la {mm.VERSION_MC} y ya no se puede abrir en la de antes." if viejo else " Toca Jugar para abrirlo.")}


def main(args):
    if len(args) == 2 and args[0] == "mirar":
        return mirar(args[1])
    if len(args) == 3 and args[0] == "mundo":
        if args[1] != "-":
            return poner_mundo(args[1], args[2])
        ruta = os.path.join(perfil.actual().datos, "traer.zip")
        try:
            return poner_mundo(ruta, args[2])
        finally:
            os.remove(ruta)
    raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except (ValueError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e) if type(e) is ValueError or type(e).__name__ == "SinInternet" else f"No se pudo copiar: {e}"}, ensure_ascii=False))
        sys.exit(1)
