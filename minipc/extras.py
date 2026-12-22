"""
BlockHost - lo que cada tipo de servidor puede usar: mods (Fabric, Quilt, Forge, NeoForge) o plugins (Paper, Purpur).
Que carpeta es, que se busca en Modrinth, y como se lee cada .jar. Solo la biblioteca estandar.
"""
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import urllib.parse
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import enlaces  # noqa: E402
import internet  # noqa: E402
import perfil  # noqa: E402

API = "https://api.modrinth.com/v2"
SLUG_OK = re.compile(r"[A-Za-z0-9\-_]{2,64}")
ARCHIVO_OK = re.compile(r"[\w.+\-]{1,120}\.jar")
MAX_ARCHIVO = 256 << 20          # un mod, plugin o paquete mas grande que esto no existe: no se baja entero a la memoria
NOMBRES = {"vanilla": "Vanilla", "paper": "Paper", "purpur": "Purpur", "fabric": "Fabric", "quilt": "Quilt", "forge": "Forge", "neoforge": "NeoForge"}
# de lo mas propio a lo que tambien le sirve
LOADERS = {"paper": ("paper", "spigot", "bukkit"), "purpur": ("purpur", "paper", "spigot", "bukkit"), "fabric": ("fabric",),
           "quilt": ("quilt", "fabric"), "forge": ("forge",), "neoforge": ("neoforge",)}
DE_PLUGINS = ("paper", "purpur")
# no son otro mod: los pone el propio servidor
DEL_SERVIDOR = {"minecraft", "java", "fabricloader", "fabric", "quilt_loader", "quilt_base", "forge", "neoforge", "javafml", "lowcodefml"}


def tipo_servidor(srv, nova=None):
    """Lo que anoto el instalador; en un servidor hecho a mano, por sus archivos."""
    try:
        with open(os.path.join(nova or perfil.actual().datos, "config.json"), encoding="utf-8") as f:
            tipo = (json.load(f).get("servidor") or {}).get("tipo")
        if tipo in NOMBRES:
            return tipo
    except (OSError, ValueError, AttributeError):
        pass
    hay = lambda *p: os.path.exists(os.path.join(srv, *p))
    for tipo, pista in (("fabric", ("fabric-server-launch.jar",)), ("quilt", ("quilt-server-launch.jar",)), ("neoforge", ("libraries", "net", "neoforged")),
                        ("forge", ("libraries", "net", "minecraftforge")), ("purpur", ("purpur.yml",)), ("paper", ("config", "paper-global.yml")), ("paper", ("paper.yml",))):
        if hay(*pista):
            return tipo
    return "fabric" if hay("mods") else "paper" if hay("plugins") else "vanilla"


def que_usa(tipo):
    """"plugins", "mods" o "" (Vanilla no usa nada)."""
    return "plugins" if tipo in DE_PLUGINS else "mods" if tipo in LOADERS else ""


def carpetas(srv, tipo):
    """(la de los activos, la de los desactivados)"""
    usa = que_usa(tipo) or "mods"
    return os.path.join(srv, usa), os.path.join(srv, usa + "-desactivados")


# ---------------------------------------------------------------- copias
# Un plugin guarda sus datos junto a su .jar (dinero, permisos, terrenos...): la copia lleva solo los .jar,
# para que volver a ella no le quite nada a los jugadores.
def jars(carpeta):
    def es(ruta):
        return os.path.isfile(ruta) and not enlaces.es_enlace(ruta)
    return sorted(n for n in os.listdir(carpeta) if n.endswith(".jar") and es(os.path.join(carpeta, n))) if os.path.isdir(carpeta) else []


# La carpeta del servidor la escriben tambien los mods, que corren encerrados; estas copias no. Un mod puede dejar ahi un enlace a algo
# que el no alcanza (las llaves de la persona): si se siguiera, se lo traeriamos nosotros, o escribiriamos afuera por el.
def _no_enlace(ruta, malo=None):
    if enlaces.es_enlace(ruta) if malo is None else malo:
        raise OSError(f"'{os.path.basename(ruta)}' no es un archivo o carpeta normal. No se copió.")


def copiar_archivo(de, a):
    """Como shutil.copy2, pero ni lee ni escribe a traves de un enlace. `a` cambia de golpe: nunca queda a medias."""
    sin_enlaces = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    parcial = os.fspath(a) + ".copiando"
    _no_enlace(de)
    with open(os.open(de, os.O_RDONLY | sin_enlaces | getattr(os, "O_NONBLOCK", 0)), "rb") as f:
        st = os.fstat(f.fileno())
        _no_enlace(de, malo=not stat.S_ISREG(st.st_mode))
        if os.path.lexists(parcial):
            os.remove(parcial)
        try:
            with open(os.open(parcial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | sin_enlaces, 0o600), "wb") as g:
                shutil.copyfileobj(f, g, 1 << 20)
                if hasattr(os, "fchmod"):
                    os.fchmod(g.fileno(), st.st_mode & 0o777)
            os.utime(parcial, ns=(st.st_atime_ns, st.st_mtime_ns), **({"follow_symlinks": False} if os.utime in os.supports_follow_symlinks else {}))
            os.replace(parcial, a)
        except BaseException:
            if os.path.lexists(parcial):
                os.remove(parcial)
            raise


def copiar_carpeta(de, a, copiar=copiar_archivo, **mas):
    """Una carpeta entera; los enlaces de adentro se copian como enlaces, sin traer lo que hay al otro lado."""
    _no_enlace(de)
    for raiz, dirs, _ in os.walk(de):          # copytree si entraria en una union de carpetas de Windows
        for n in dirs:
            ruta = os.path.join(raiz, n)
            _no_enlace(ruta, malo=not os.path.islink(ruta) and enlaces.es_enlace(ruta))
    shutil.copytree(de, a, symlinks=True, copy_function=copiar, **mas)


def guardar_copia(carpeta, copia):
    """La copia solo existe con su nombre cuando esta entera: media copia seria perder mods al deshacer."""
    _no_enlace(carpeta)
    parcial = copia + ".copiando"
    shutil.rmtree(parcial, ignore_errors=True)
    if os.path.basename(carpeta) == "plugins":
        os.makedirs(parcial)
        for n in jars(carpeta):
            copiar_archivo(os.path.join(carpeta, n), os.path.join(parcial, n))
    else:
        os.makedirs(carpeta, exist_ok=True)
        copiar_carpeta(carpeta, parcial)
    os.rename(parcial, copia)


def poner_plugins(copia, carpeta):
    """Deja en plugins/ los .jar de la copia y no toca los datos. Se puede repetir si se corto a mitad."""
    _no_enlace(carpeta)
    _no_enlace(copia)
    os.makedirs(carpeta, exist_ok=True)
    for n in jars(copia):
        copiar_archivo(os.path.join(copia, n), os.path.join(carpeta, n))
    for n in set(jars(carpeta)) - set(jars(copia)):
        os.remove(os.path.join(carpeta, n))


# ---------------------------------------------------------------- leer un .jar
def _toml(texto):
    """Lo poco que hace falta de mods.toml (tomllib no esta en Python 3.8)."""
    texto = re.sub(r"(?m)^\s*#.*$", "", texto)
    dato = lambda trozo, k: next((a or b or c for a, b, c in re.findall(rf"(?ms)^\s*{k}\s*=\s*(?:'''\s*(.*?)'''|\"([^\"\n]*)\"|'([^'\n]*)')", trozo)), "")
    mods = re.split(r"(?m)^\s*\[\[mods\]\]", texto)
    uno = re.split(r"(?m)^\s*\[", mods[1])[0] if len(mods) > 1 else ""
    faltan = []
    for trozo in re.split(r"(?m)^\s*\[\[dependencies\.[^\]]+\]\]", texto)[1:]:
        trozo = re.split(r"(?m)^\s*\[", trozo)[0]
        obligatorio = re.search(r"(?m)^\s*mandatory\s*=\s*true", trozo) or dato(trozo, "type") == "required"
        if obligatorio:
            faltan.append(dato(trozo, "modId"))
    return {"id": dato(uno, "modId"), "nombre": dato(uno, "displayName"), "version": dato(uno, "version"), "descripcion": dato(uno, "description").strip(),
            "autores": dato(uno, "authors") or dato(texto, "authors"), "depende": faltan}


def _yml(texto):
    """Lo poco que hace falta de plugin.yml: pares de primer nivel y listas [a, b] o con guiones."""
    def dato(k):
        m = re.search(rf"(?m)^{k}:[ \t]*(.*)$", texto)
        return re.sub(r"\s+#.*$", "", m.group(1)).strip().strip("'\"") if m else ""

    def lista(k):
        v = dato(k)
        if v:
            return [x.strip().strip("'\"") for x in v.strip("[]").split(",") if x.strip()]
        m = re.search(rf"(?m)^{k}:[ \t]*\n((?:[ \t]*-[^\n]*\n?)+)", texto + "\n")
        return [x.strip(" -\t'\"") for x in m.group(1).splitlines()] if m else []
    # paper-plugin.yml: "dependencies: server: Otro: required: true" (sin "required" tambien es obligatorio)
    nuevas = re.search(r"(?m)^dependencies:[ \t]*\n((?:[ \t]+[^\n]*\n?)+)", texto + "\n")
    servidor = re.search(r"(?m)^  server:[ \t]*\n((?:    [^\n]*\n?)+)", nuevas.group(1)) if nuevas else None
    piden = [n for n, cuerpo in re.findall(r"(?m)^    ([\w\-]+):[^\n]*\n?((?:      [^\n]*\n?)*)", servidor.group(1)) if not re.search(r"required:\s*false", cuerpo)] if servidor else []
    return {"id": dato("name"), "nombre": dato("name"), "version": dato("version"), "descripcion": dato("description"),
            "autores": ", ".join(lista("authors")) or dato("author"), "depende": lista("depend") + piden, "provee": lista("provides")}


def _fabric(m):
    autores = m.get("authors") or []
    return {"id": m.get("id"), "nombre": m.get("name") or m.get("id"), "version": str(m.get("version", "")), "descripcion": m.get("description") or "",
            "autores": ", ".join(a if isinstance(a, str) else a.get("name", "") for a in autores), "entorno": m.get("environment", "*"),
            "provee": [p for p in (m.get("provides") or []) if isinstance(p, str)], "pide_loader": (m.get("depends") or {}).get("fabricloader"), "depende": list(m.get("depends") or {})}


def _quilt(m):
    q = m.get("quilt_loader") or {}
    datos = q.get("metadata") or {}
    piden = [d if isinstance(d, str) else d.get("id", "") for d in q.get("depends") or [] if isinstance(d, str) or isinstance(d, dict) and not d.get("optional")]
    return {"id": q.get("id"), "nombre": datos.get("name") or q.get("id"), "version": str(q.get("version", "")), "descripcion": datos.get("description") or "",
            "autores": ", ".join(datos.get("contributors") or {}), "provee": [p if isinstance(p, str) else p.get("id", "") for p in q.get("provides") or []],
            "depende": [d.split(":")[-1] for d in piden]}


_LECTORES = {"fabric.mod.json": lambda t: _fabric(json.loads(t, strict=False)), "quilt.mod.json": lambda t: _quilt(json.loads(t, strict=False)),
             "META-INF/neoforge.mods.toml": _toml, "META-INF/mods.toml": _toml, "paper-plugin.yml": _yml, "plugin.yml": _yml}
_ORDEN = {"quilt": ("quilt.mod.json", "fabric.mod.json"), "forge": ("META-INF/mods.toml",), "neoforge": ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"),
          "paper": ("paper-plugin.yml", "plugin.yml"), "purpur": ("paper-plugin.yml", "plugin.yml")}


def leer_jar(jar, tipo="fabric"):
    """Lo que dice de si mismo un mod o plugin. `jar`: ruta o archivo abierto. None si no se entiende."""
    try:
        with zipfile.ZipFile(jar) as z:
            dentro = set(z.namelist())
            nombre = next(n for n in (*_ORDEN.get(tipo, ("fabric.mod.json",)), *_LECTORES) if n in dentro)
            d = _LECTORES[nombre](z.read(nombre).decode("utf-8", "replace"))
            if "$" in d["version"]:                 # Forge: "${file.jarVersion}" esta en el manifiesto
                m = re.search(r"(?m)^Implementation-Version:\s*(\S+)", z.read("META-INF/MANIFEST.MF").decode("utf-8", "replace")) if "META-INF/MANIFEST.MF" in dentro else None
                d["version"] = m.group(1) if m else ""
    except Exception:
        return None
    d = {"entorno": "*", "provee": [], "pide_loader": None, **d}
    return {**d, "descripcion": d["descripcion"][:220], "autores": d["autores"][:80], "depende": sorted({x for x in d["depende"] if x and x.lower() not in DEL_SERVIDOR})}


def dentro(jar, tipo):
    """Los ids de lo que un mod trae metido dentro (librerias): para no decir que falta algo que ya viene."""
    ids = set()
    try:
        with zipfile.ZipFile(jar) as z:
            for n in z.namelist():
                if re.fullmatch(r"META-INF/(jars|jarjar)/[^/]+\.jar", n):
                    d = leer_jar(io.BytesIO(z.read(n)), tipo)
                    ids |= {d["id"], *d["provee"]} if d else set()
    except (OSError, zipfile.BadZipFile):
        pass
    return ids


# ---------------------------------------------------------------- Modrinth
def pedir(ruta, datos=None):
    cuerpo = {"datos": json.dumps(datos).encode(), "cabeceras": {"Content-Type": "application/json"}} if datos is not None else {}
    return json.loads(internet.leer(API + ruta, timeout=30, **cuerpo))


def facetas(tipo, version):
    """Lo que sirve en este servidor. Los plugins de Modrinth son proyectos "mod" con categoria paper, spigot..."""
    return [[f"categories:{x}" for x in LOADERS[tipo]], [f"versions:{version}"],
            ["project_type:plugin", "project_type:mod"] if tipo in DE_PLUGINS else ["project_type:mod"], ["server_side:required", "server_side:optional", "server_side:unknown"]]


def version_para(proyecto, tipo, version):
    """La mas nueva que sirve en este servidor, primero las terminadas. None si no hay."""
    q = urllib.parse.urlencode({"loaders": json.dumps(LOADERS[tipo]), "game_versions": json.dumps([version])})
    todas = pedir(f"/project/{proyecto}/version?{q}")
    return next((v for v in todas if v.get("version_type") == "release"), todas[0] if todas else None)


def archivo_de(v):
    """El .jar de esa version: {url, filename, sha512}. ValueError si no es de fiar."""
    f = next((f for f in v.get("files") or [] if f.get("primary")), (v.get("files") or [{}])[0])
    huella = (f.get("hashes") or {}).get("sha512", "")
    nombre = re.sub(r"[^\w.+\-]", "_", f.get("filename", ""))          # hay plugins con espacios o corchetes en el nombre
    if not str(f.get("url", "")).startswith("https://cdn.modrinth.com/") or not re.fullmatch(r"[0-9a-f]{128}", huella) or not ARCHIVO_OK.fullmatch(nombre):
        raise ValueError("Ese archivo no es de fiar y no se instaló. Elige otro.")
    return {"url": f["url"], "archivo": nombre, "sha512": huella}


def cadena(proyecto, tipo, version, puestos=(), visto=None):
    """[(id del proyecto, version)] en orden de instalacion: primero lo que se necesita. Se salta lo ya puesto."""
    visto = set() if visto is None else visto
    v = proyecto if isinstance(proyecto, dict) else version_para(proyecto, tipo, version)
    if not v:
        raise LookupError(proyecto)
    if v["project_id"] in visto or v["project_id"] in puestos:
        return []
    visto.add(v["project_id"])
    res = []
    for d in v.get("dependencies") or []:
        if d.get("dependency_type") != "required" or not (d.get("project_id") or d.get("version_id")):
            continue
        if d.get("project_id") in visto or d.get("project_id") in puestos:
            continue
        # la version exacta solo si no se sabe el proyecto: la mas nueva para este servidor es mejor apuesta
        res += cadena(d["project_id"] if d.get("project_id") else pedir(f"/version/{d['version_id']}"), tipo, version, puestos, visto)
    return [*res, v]


def huellas(carpeta):
    """{sha512: archivo} de los .jar de una carpeta."""
    res = {}
    for n in sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []:
        if n.endswith(".jar"):
            h = hashlib.sha512()
            with open(os.path.join(carpeta, n), "rb") as f:
                for trozo in iter(lambda: f.read(1 << 20), b""):
                    h.update(trozo)
            res[h.hexdigest()] = n
    return res


def ya_puestos(*carpetas):
    """{id del proyecto en Modrinth: archivo} de lo que hay, por la huella de cada archivo (el nombre engaña)."""
    hay = {h: n for c in carpetas for h, n in huellas(c).items()}
    return {v["project_id"]: hay[h] for h, v in pedir("/version_files", {"hashes": list(hay), "algorithm": "sha512"}).items()} if hay else {}


def novedades(carpeta, tipo, version):
    """Lo que tiene una version mas nueva para este servidor: [{archivo, version (de Modrinth)}]."""
    hay = huellas(carpeta)
    if not hay:
        return []
    cuerpo = {"hashes": list(hay), "algorithm": "sha512", "loaders": list(LOADERS[tipo]), "game_versions": [version]}
    ahora, nuevas = pedir("/version_files", {"hashes": list(hay), "algorithm": "sha512"}), pedir("/version_files/update", cuerpo)
    res = []
    for h, v in nuevas.items():
        antes = ahora.get(h) or {}
        # quien usa una beta sigue con betas; quien usa una terminada no pasa a una beta. Nunca a una mas vieja
        peor = antes.get("version_type") == "release" and v.get("version_type") != "release"
        if h in hay and v.get("id") != antes.get("id") and not peor and str(v.get("date_published", "")) > str(antes.get("date_published", "")):
            res.append({"archivo": hay[h], "de": antes.get("version_number", ""), "a": v.get("version_number", ""), "version": v})
    return res


def bajar(v, carpeta):
    """Baja ese archivo a `carpeta` comprobando su huella. Devuelve (nombre, KB)."""
    f = archivo_de(v)
    datos = internet.leer(f["url"], timeout=60, maximo=MAX_ARCHIVO)          # si se corta, la huella no coincide
    if hashlib.sha512(datos).hexdigest() != f["sha512"]:
        raise ValueError(f"{f['archivo']} llegó dañado y no se instaló. Prueba otra vez.")
    enlaces.escribir(f["archivo"], datos, carpeta)
    return f["archivo"], len(datos) // 1024
