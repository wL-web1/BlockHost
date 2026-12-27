"""Modpacks de Modrinth (.mrpack): leerlos y poner en el servidor solo lo que va en el servidor.

Un .mrpack es un zip con modrinth.index.json (que archivos bajar, de donde y con que huella) y dos carpetas con lo que
trae puesto: overrides/ (para todos) y server-overrides/ (solo el servidor). Lo de client-overrides/ no se toca.
"""
import hashlib
import io
import json
import os
import re
import sys
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras  # noqa: E402
import internet  # noqa: E402

LOADERS = {"fabric-loader": "fabric", "quilt-loader": "quilt", "neoforge": "neoforge", "forge": "forge"}
SITIOS = ("cdn.modrinth.com", "github.com", "raw.githubusercontent.com", "gitlab.com")        # los que permite el formato
# lo que decide la persona en BlockDeck, o que solo sirve en el juego
NO_SE_PONEN = {"eula.txt", "whitelist.json", "ops.json", "banned-players.json", "banned-ips.json", "usercache.json", "options.txt", "servers.dat", "server-icon.png"}
SOLO_JUEGO = {"resourcepacks", "shaderpacks", "screenshots", "saves", "logs", "crash-reports", "libraries", "versions"}
PROGRAMAS = (".exe", ".bat", ".cmd", ".ps1", ".sh", ".dll", ".so", ".msi", ".vbs", ".lnk")
# de su server.properties solo se copia como se juega; nada de puertos, claves ni quien entra
AJUSTES = {"level-type": r"[\w:\\]{1,60}", "difficulty": "peaceful|easy|normal|hard", "gamemode": "survival|creative|adventure", "allow-flight": "true|false",
           "enable-command-block": "true|false", "pvp": "true|false", "spawn-protection": r"\d{1,3}", "max-tick-time": r"-?\d{1,9}", "generator-settings": r"[^\r\n]{0,500}"}
MAX_ARCHIVOS, MAX_BYTES, MAX_LISTA = 20000, 4 << 30, 32 << 20          # MAX_LISTA: lo que se lee entero en memoria
A_LA_VEZ = 6
NO_ES = "Ese archivo no es un modpack de Modrinth (.mrpack). Elige otro."


def _ruta_segura(ruta):
    """"config/a.json" o None si se sale de la carpeta del servidor o no debe ponerse."""
    if not isinstance(ruta, str) or "\\" in ruta or ":" in ruta or "\0" in ruta or len(ruta) > 240:
        return None
    partes = ruta.split("/")
    if any(p in ("", ".", "..") or p != p.rstrip(". ") for p in partes):
        return None
    primera, nombre = partes[0].lower(), partes[-1].lower()
    if primera in SOLO_JUEGO or primera.startswith(".") or nombre.endswith(PROGRAMAS) or len(partes) == 1 and nombre in NO_SE_PONEN:
        return None
    if nombre.endswith(".jar") and primera != "mods":          # nadie cambia el programa del servidor
        return None
    return "/".join(partes)


def _archivo(f):
    huella, url = (f.get("hashes") or {}).get("sha512", ""), next(iter(f.get("downloads") or []), "")
    ruta = _ruta_segura(f.get("path"))
    donde = urllib.parse.urlsplit(url)
    if not re.fullmatch(r"[0-9a-f]{128}", huella) or donde.scheme != "https" or donde.hostname not in SITIOS:
        raise ValueError("Ese modpack pide archivos de un sitio que no es de fiar. No se instaló nada.")
    env = f.get("env") or {}
    return {"ruta": ruta, "url": url, "sha512": huella, "servidor": env.get("server", "required") != "unsupported", "jugador": env.get("client", "required")}


def leer(mrpack):
    """Que trae: {nombre, version, tipo, minecraft, loader, archivos, ajustes}. ValueError con una frase si no sirve."""
    try:
        with zipfile.ZipFile(mrpack) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_BYTES or len(z.infolist()) > MAX_ARCHIVOS:
                raise ValueError("Ese modpack es demasiado grande.")
            if any(z.getinfo(n).file_size > MAX_LISTA for n in z.namelist() if n == "modrinth.index.json" or n.endswith("server.properties")):          # antes de abrirlos en memoria
                raise ValueError("Ese modpack es demasiado grande.")
            d = json.loads(z.read("modrinth.index.json").decode("utf-8"))
            nombres = set(z.namelist())
            texto = next((z.read(n).decode("utf-8", "replace") for n in ("server-overrides/server.properties", "overrides/server.properties") if n in nombres), "")
    except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError(NO_ES) from None
    piezas = d.get("dependencies") if isinstance(d, dict) else None
    if not isinstance(piezas, dict) or d.get("game") != "minecraft" or d.get("formatVersion") != 1 or not isinstance(d.get("files"), list):
        raise ValueError(NO_ES)
    pieza = next((p for p in LOADERS if p in piezas), None)
    if not pieza:
        raise ValueError("Ese modpack no dice para qué tipo de servidor es. Elige otro.")
    ajustes = {k: v.strip() for k, _, v in (linea.partition("=") for linea in texto.splitlines()) if re.fullmatch(AJUSTES.get(k, r"(?!)"), v.strip())}
    return {"nombre": str(d.get("name") or "Modpack")[:80], "version": str(d.get("versionId") or "")[:40], "tipo": LOADERS[pieza], "minecraft": str(piezas.get("minecraft", "")),
            "loader": str(piezas[pieza]), "archivos": [_archivo(f) for f in d["files"]], "ajustes": {"allow-flight": "true", **ajustes}}


def _de_modrinth(huellas):
    """Las huellas que Modrinth conoce."""
    return set(extras.pedir("/version_files", {"hashes": sorted(huellas), "algorithm": "sha512"})) if huellas else set()


def _solo_de_jugador(van, tipo):
    """Huellas que Modrinth marca como "solo del juego". Muchos modpacks no lo dicen, y en Forge uno de esos tumba el servidor."""
    if tipo not in ("forge", "neoforge") or not van:
        return set()
    de = {h: v["project_id"] for h, v in extras.pedir("/version_files", {"hashes": sorted(f["sha512"] for f in van), "algorithm": "sha512"}).items()}
    ids = sorted(set(de.values()))
    solo = {p["id"] for i in range(0, len(ids), 100) for p in extras.pedir("/projects?ids=" + urllib.parse.quote(json.dumps(ids[i:i + 100]))) if p.get("server_side") == "unsupported"}
    return {h for h, p in de.items() if p in solo}


def _dice_solo_juego(datos):
    """El propio mod de Fabric avisa que solo sirve en el juego."""
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            return json.loads(z.read("fabric.mod.json").decode("utf-8"), strict=False).get("environment") == "client"
    except (KeyError, ValueError, AttributeError, zipfile.BadZipFile):
        return False


def _escribir(carpeta, ruta, datos):
    destino = os.path.join(carpeta, *ruta.split("/"))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino + ".part", "wb") as f:
        f.write(datos)
    os.replace(destino + ".part", destino)


def _bajar(f, carpeta):
    """Lo baja, comprueba su huella y lo pone. False si resulta que solo sirve en el juego."""
    datos = internet.bajar(f["url"], maximo=extras.MAX_ARCHIVO)
    if hashlib.sha512(datos).hexdigest() != f["sha512"]:
        raise ValueError(f"{os.path.basename(f['ruta'])} llegó dañado y no se instaló. Prueba otra vez.")
    if f["ruta"].endswith(".jar") and _dice_solo_juego(datos):
        return False
    _escribir(carpeta, f["ruta"], datos)
    return True


def _de_fiar(archivos):
    """De un modpack que nadie reviso, solo los archivos que Modrinth conoce. -> (los que si, los que no)"""
    dudosos = {f["sha512"] for f in archivos if urllib.parse.urlsplit(f["url"]).hostname != SITIOS[0]}
    malos = dudosos - _de_modrinth(dudosos)
    return [f for f in archivos if f["sha512"] not in malos], [f["ruta"] for f in archivos if f["sha512"] in malos]


def _puestos_a_mano(z, conocido):
    """[(ruta, nombre en el zip)] de lo que el modpack trae dentro, y los .jar que nadie reviso y por eso no se ponen."""
    sale = {}
    for raiz in ("overrides/", "server-overrides/"):               # lo del servidor manda
        for n in z.namelist():
            ruta = _ruta_segura(n[len(raiz):]) if n.startswith(raiz) and not n.endswith("/") else None
            if ruta and ruta != "server.properties":
                sale[ruta] = n
    jars = {r: hashlib.sha512(z.read(n)).hexdigest() for r, n in sale.items() if r.lower().endswith(".jar")}
    buenos = set(jars.values()) if conocido else _de_modrinth(set(jars.values()))
    omitidos = sorted(r for r, h in jars.items() if h not in buenos)
    return [(r, n) for r, n in sale.items() if r not in omitidos], omitidos


def poner(mrpack, carpeta, avisar=lambda hechos, total: None):
    """Pone el modpack en una carpeta de servidor nueva. -> {puestos, solo_jugador, omitidos}"""
    d = leer(mrpack)
    van = [f for f in d["archivos"] if f["servidor"] and f["ruta"]]
    with open(mrpack, "rb") as f:
        conocido = bool(_de_modrinth({hashlib.sha512(f.read()).hexdigest()}))        # publicado en Modrinth: alli ya lo revisaron
    van, sin_revisar = (van, []) if conocido else _de_fiar(van)
    ajenos = _solo_de_jugador(van, d["tipo"])
    van = [f for f in van if f["sha512"] not in ajenos]
    hechos = puestos = 0
    with ThreadPoolExecutor(A_LA_VEZ) as grupo:
        tareas = [grupo.submit(_bajar, f, carpeta) for f in van]
        try:
            for t in tareas:
                puestos += t.result()
                hechos += 1
                avisar(hechos, len(van))
        except BaseException:
            for t in tareas:
                t.cancel()
            raise
    with zipfile.ZipFile(mrpack) as z:
        dentro, omitidos = _puestos_a_mano(z, conocido)
        for ruta, n in dentro:
            _escribir(carpeta, ruta, z.read(n))
    return {"puestos": puestos + sum(r.lower().endswith(".jar") for r, _ in dentro), "solo_jugador": sum(not f["servidor"] for f in d["archivos"]) + len(ajenos) + len(van) - puestos, "omitidos": sorted(sin_revisar + omitidos)}
