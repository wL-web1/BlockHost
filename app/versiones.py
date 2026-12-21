"""Que versiones y tipos de servidor hay para elegir."""
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse

from nucleo import DATOS, anotar, cargar, guardar
import internet          # de minipc/: nucleo pone esa carpeta en la ruta

TIPOS_SERVIDOR = ("vanilla", "paper", "purpur", "fabric", "quilt", "forge", "neoforge")
MODS_FABRIC = ("fabric-api", "lithium", "ferrite-core")      # se instalan solos en un servidor Fabric nuevo
VERSION_MC_OK = re.compile(r"^[0-9a-z][0-9a-z.\-_]{0,40}$")
LOADER_MC_OK = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+\-_]{0,60}$")
EULA_URL = "https://aka.ms/MinecraftEULA"
_CACHE_RED = {}      # url -> (hora, datos, hora de la copia o None): las listas de versiones se guardan 1 hora
_CAIDAS = {}         # pagina -> (hora, error): la que acaba de fallar
_USADA = threading.local()       # .hora: la copia mas vieja que se uso para contestar esta peticion
LISTAS = os.path.join(DATOS, "listas")
MAX_LISTAS = 80
_CACHE_LOCK = threading.Lock()


def _copia(url):
    return os.path.join(LISTAS, hashlib.sha256(url.encode()).hexdigest()[:24] + ".json")


def _guardar_copia(url, datos):
    """La ultima lista buena queda en el disco para cuando no haya internet. Se guardan las MAX_LISTAS mas nuevas."""
    try:
        os.makedirs(LISTAS, exist_ok=True)
        guardar(_copia(url), {"url": url, "hora": time.time(), "datos": datos})
        viejas = sorted((os.path.join(LISTAS, f) for f in os.listdir(LISTAS)), key=os.path.getmtime, reverse=True)[MAX_LISTAS:]
        for f in viejas:
            os.remove(f)
    except OSError as e:
        anotar(f"listas de versiones: no se pudo guardar la copia ({e})")


def _leer_copia(url):
    c = cargar(_copia(url), None)
    return c if isinstance(c, dict) and c.get("url") == url and "datos" in c and isinstance(c.get("hora"), (int, float)) else None


def _red(url, crudo=False, ttl=3600):
    """GET con cache de 1 h (JSON salvo crudo=True). Si la pagina no contesta, sirve la ultima copia guardada."""
    with _CACHE_LOCK:
        c = _CACHE_RED.get(url)
        if c and time.time() - c[0] < ttl:
            _anotar_copia(c[2])
            return c[1]
    host = urllib.parse.urlsplit(url).hostname
    try:
        if time.time() - _CAIDAS.get(host, (0,))[0] < 60:        # hace nada no contestaba: no se hace esperar otra vez
            raise _CAIDAS[host][1]
        datos = internet.leer(url, timeout=10, intentos=2)
        datos = datos.decode("utf-8", "replace") if crudo else json.loads(datos)
    except (internet.SinInternet, json.JSONDecodeError) as e:
        error = e if isinstance(e, internet.SinInternet) else internet.SinInternet("La página de versiones contestó algo raro. Prueba otra vez.")
        _CAIDAS[host] = (time.time(), error)
        copia = _leer_copia(url)
        if copia is None:
            raise error
        with _CACHE_LOCK:
            _CACHE_RED[url] = (time.time() - ttl + 60, copia["datos"], copia["hora"])       # en un minuto se vuelve a probar
        _anotar_copia(copia["hora"])
        return copia["datos"]
    _CAIDAS.pop(host, None)
    with _CACHE_LOCK:
        _CACHE_RED[url] = (time.time(), datos, None)
    _guardar_copia(url, datos)
    return datos


def _anotar_copia(hora):
    if hora is not None:
        _USADA.hora = min(hora, getattr(_USADA, "hora", None) or hora)


def _tupla_v(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:5])


def _mojang():
    """Manifiesto oficial: {id: (posicion, es_release, url)} con la mas nueva en posicion 0."""
    m = _red("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json")
    return {v["id"]: (i, v["type"] == "release", v["url"]) for i, v in enumerate(m["versions"])}, m["latest"]["release"]


def _ordenar(ids, moj):
    """La mas nueva primero: por la fecha de Mojang; las que Mojang no conoce, por numero."""
    conocidas = sorted((v for v in ids if v in moj), key=lambda v: moj[v][0])
    otras = sorted((v for v in ids if v not in moj), key=_tupla_v, reverse=True)
    res = []
    for v in conocidas:              # cada desconocida entra antes de la primera conocida con numero menor
        while otras and _tupla_v(otras[0]) > _tupla_v(v):
            res.append(otras.pop(0))
        res.append(v)
    return res + otras


def _es_snapshot(v, moj):
    if v in moj:
        return not moj[v][1]
    return bool(re.search(r"[a-z]", v))


def _mc_de_neoforge(v):
    p = v.split("-")[0].split(".")
    if not all(x.isdigit() for x in p) or len(p) < 3:
        return None
    if int(p[0]) >= 26:
        return f"{p[0]}.{p[1]}" + (f".{p[2]}" if p[2] != "0" else "")
    return f"1.{p[0]}" + (f".{p[1]}" if p[1] != "0" else "")


def _forge_versiones():
    xml = _red("https://maven.minecraftforge.net/net/minecraftforge/forge/maven-metadata.xml", crudo=True)
    res = {}
    for v in re.findall(r"<version>([^<]+)</version>", xml):
        mc, _, fv = v.partition("-")
        if fv and VERSION_MC_OK.match(mc) and LOADER_MC_OK.match(fv):
            res.setdefault(mc, []).append(fv)
    return res


def _paper_builds(v):
    return _red(f"https://fill.papermc.io/v3/projects/paper/versions/{v}/builds")


def versiones_minecraft(tipo="vanilla", snapshots=False):
    """Versiones de Minecraft para un tipo de servidor, la mas nueva primero, con la recomendada marcada."""
    if tipo not in TIPOS_SERVIDOR:
        raise ValueError("Elige qué tipo de servidor quieres.")
    _USADA.hora = None
    moj, ultima_release = _mojang()
    recomendada = None
    if tipo == "vanilla":
        ids = list(moj)
        recomendada = ultima_release
    elif tipo == "paper":
        p = _red("https://fill.papermc.io/v3/projects/paper")
        ids = [v for grupo in p["versions"].values() for v in grupo]
        for v in [x for x in _ordenar(ids, moj) if not _es_snapshot(x, moj)][:6]:
            try:
                if any(b.get("channel") == "STABLE" for b in _paper_builds(v)):
                    recomendada = v
                    break
            except Exception:
                pass
    elif tipo == "purpur":
        p = _red("https://api.purpurmc.org/v2/purpur")
        ids = list(p["versions"])
        recomendada = p.get("metadata", {}).get("current")
    elif tipo in ("fabric", "quilt"):
        url = "https://meta.fabricmc.net/v2/versions/game" if tipo == "fabric" else "https://meta.quiltmc.org/v3/versions/game"
        lista = _red(url)
        ids = [x["version"] for x in lista]
        recomendada = next((x["version"] for x in lista if x.get("stable")), None)
        estables = {x["version"] for x in lista if x.get("stable")}
        moj = {**moj, **{v: (moj.get(v, (10 ** 6,))[0], v in estables, "") for v in ids}}
    elif tipo == "forge":
        ids = list(_forge_versiones())
        promos = _red("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")["promos"]
        recomendada = next((v for v in _ordenar(ids, moj) if f"{v}-recommended" in promos), None)
    else:
        todas = _red("https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge")["versions"]
        por_mc = {}
        for v in todas:
            mc = _mc_de_neoforge(v)
            if mc:
                por_mc.setdefault(mc, []).append(v)
        ids = list(por_mc)
        recomendada = next((v for v in _ordenar(ids, moj) if not _es_snapshot(v, moj)
                            and any("beta" not in x for x in por_mc[v])), None)
    ids = [v for v in dict.fromkeys(ids) if isinstance(v, str) and VERSION_MC_OK.match(v)]
    orden = _ordenar(ids, moj)
    if recomendada not in orden:
        recomendada = next((v for v in orden if not _es_snapshot(v, moj)), orden[0] if orden else None)
    lista = [{"id": v, "snapshot": _es_snapshot(v, moj), "recomendada": v == recomendada}
             for v in orden if snapshots or not _es_snapshot(v, moj) or v == recomendada]
    return {"tipo": tipo, "versiones": lista, "recomendada": recomendada, "snapshots": bool(snapshots), "guardada": _USADA.hora}


def _java_de(version):
    """Java que pide Mojang para esa version (campo javaVersion.majorVersion)."""
    try:
        moj, _ = _mojang()
        if version in moj:
            return int(_red(moj[version][2]).get("javaVersion", {}).get("majorVersion") or 8), True
    except Exception:
        pass
    t = _tupla_v(version)
    n = 25 if t and t[0] >= 26 else 21 if t >= (1, 20, 5) else 17 if t >= (1, 18) else 16 if t >= (1, 17) else 8
    return n, False


def _red_o_vacio(url, vacio):
    """Como _red, pero si la API dice 404 (no hay nada para esa version) devuelve vacio."""
    try:
        return _red(url)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return vacio
        raise


def detalle_version(tipo, version):
    """Lo que hace falta saber de una version: Java, versiones del loader (o build) y la recomendada."""
    if tipo not in TIPOS_SERVIDOR:
        raise ValueError("Elige qué tipo de servidor quieres.")
    if not (isinstance(version, str) and VERSION_MC_OK.match(version)):
        raise ValueError("Esa versión no es válida. Elige otra de la lista.")
    java, de_mojang = _java_de(version)
    loaders, rec, aviso, build = [], None, "", None
    if tipo == "fabric":
        lista = _red_o_vacio(f"https://meta.fabricmc.net/v2/versions/loader/{version}", [])
        loaders = [{"version": x["loader"]["version"], "estable": bool(x["loader"].get("stable"))} for x in lista][:40]
    elif tipo == "quilt":
        vs = sorted({x["loader"]["version"] for x in _red_o_vacio(f"https://meta.quiltmc.org/v3/versions/loader/{version}", [])}, key=_tupla_v, reverse=True)
        loaders = [{"version": v, "estable": "-" not in v} for v in vs][:40]
    elif tipo == "forge":
        promos = _red("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")["promos"]
        buena = promos.get(f"{version}-recommended")
        vs = sorted(_forge_versiones().get(version, []), key=_tupla_v, reverse=True)
        loaders = [{"version": v, "estable": v == buena} for v in vs][:40]
        rec = buena or (vs[0] if vs else None)
    elif tipo == "neoforge":
        todas = _red("https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge")["versions"]
        vs = sorted((v for v in todas if _mc_de_neoforge(v) == version), key=_tupla_v, reverse=True)
        loaders = [{"version": v, "estable": "beta" not in v} for v in vs][:40]
    elif tipo == "paper":
        bs = _red_o_vacio(f"https://fill.papermc.io/v3/projects/paper/versions/{version}/builds", [])
        b = next((x for x in bs if x.get("channel") == "STABLE"), bs[0] if bs else None)
        if b:
            build = {"id": str(b["id"]), "estable": b.get("channel") == "STABLE"}
            if not build["estable"]:
                aviso = "Esta versión de Paper todavía es experimental."
        try:
            minimo = int(_red(f"https://fill.papermc.io/v3/projects/paper/versions/{version}")["version"]["java"]["version"]["minimum"])
            java = max(java, minimo)
        except Exception:
            pass
    elif tipo == "purpur":
        b = _red_o_vacio(f"https://api.purpurmc.org/v2/purpur/{version}/latest", {})
        build = {"id": str(b.get("build", "")), "estable": (b.get("metadata") or {}).get("type") != "experimental"} if b else None
        if build and not build["estable"]:
            aviso = "Esta versión de Purpur todavía es experimental."
    if loaders and not rec:
        rec = next((x["version"] for x in loaders if x["estable"]), loaders[0]["version"])
    if tipo in ("fabric", "quilt", "forge", "neoforge") and not loaders:
        aviso = f"{tipo.capitalize() if tipo != 'neoforge' else 'NeoForge'} todavía no funciona con esta versión. Elige otra."
    if tipo in ("paper", "purpur") and not build:
        aviso = "No hay ninguna descarga para esta versión. Elige otra."
    if java == 16:
        java = 17
    return {"tipo": tipo, "version": version, "java": java, "java_de_mojang": de_mojang, "loaders": loaders,
            "loader": rec, "build": build, "aviso": aviso}
