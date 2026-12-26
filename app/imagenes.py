"""Iconos de mods y cabezas de jugadores, descargados y guardados en esta PC (la interfaz no carga nada de fuera)."""
import base64
import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from nucleo import DATOS, JAR_OK, NOMBRE_OK, cargar, guardar
import internet
from ordenes import archivo_servidor
from sesiones import SESION


IMAGENES = {}


class _SoloModrinth(urllib.request.HTTPRedirectHandler):
    """Un icono solo puede mandar a otro de cdn.modrinth.com por https: nunca a otro sitio ni a la red de casa."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destino = urllib.parse.urlsplit(newurl)
        if destino.scheme != "https" or destino.hostname != "cdn.modrinth.com":
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _ABRIR(req, timeout):
    return internet.abrir(req, timeout, _SoloModrinth())


def imagen_modrinth(url):
    """Descarga (y guarda en memoria) un icono de cdn.modrinth.com y lo devuelve como data: URL."""
    if not (isinstance(url, str) and len(url) < 300 and re.fullmatch(r"https://cdn\.modrinth\.com/data/[A-Za-z0-9]+/[\w./-]+\.(png|jpg|jpeg|webp|gif)", url)):
        return ""
    if url in IMAGENES:
        return IMAGENES[url]
    tipos = {b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg", b"RIFF": "image/webp", b"GIF8": "image/gif"}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BlockDeck/2.0"})
        with _ABRIR(req, timeout=15) as r:
            datos = r.read(400001)
        tipo = next((t for m, t in tipos.items() if datos.startswith(m)), None)
        res = f"data:{tipo};base64," + base64.b64encode(datos).decode() if tipo and len(datos) <= 400000 else ""
    except Exception:
        res = ""
    if len(IMAGENES) > 300:
        IMAGENES.clear()
    IMAGENES[url] = res
    return res


ICONOS_MODS_F = os.path.join(DATOS, "iconos-mods.json")
ICONOS_HASH = {}            # sha1 -> icon_url, SIN_ICONO, o "" = no esta en Modrinth
SIN_ICONO = "-"
ICONOS_LOCK = threading.Lock()
CARPETAS_MODS = ("mods", "mods-desactivados", "plugins", "plugins-desactivados")
SHA1_OK = re.compile(r"^[0-9a-f]{40}$")
_MODRINTH_API = "https://api.modrinth.com/v2/"


def _modrinth_json(ruta, datos=None, timeout=8):
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    req = urllib.request.Request(_MODRINTH_API + ruta, data=cuerpo,
                                 headers={"User-Agent": "BlockDeck/2.0", "Content-Type": "application/json"})
    with internet.abrir(req, timeout) as r:
        return json.loads(r.read(2_000_000))


MAX_ICONO = 100000


def _huellas_mods(carpetas=CARPETAS_MODS):
    """{archivo.jar: sha1} de los mods instalados."""
    if SESION.modo == "windows":
        archivos = {}
        for carpeta in carpetas:
            ruta = SESION._ruta(SESION.en_servidor(carpeta))
            for archivo in sorted(os.listdir(ruta)) if os.path.isdir(ruta) else []:
                if JAR_OK.match(archivo):
                    with open(os.path.join(ruta, archivo), "rb") as f:
                        archivos[archivo] = hashlib.file_digest(f, "sha1").hexdigest()
        return archivos
    _, out, _ = SESION.ejecutar(f"cd {SESION.sh(SESION.en_servidor())} && sha1sum " + " ".join(c + "/*.jar" for c in carpetas) + " 2>/dev/null")
    archivos = {}
    for linea in out.splitlines()[:600]:
        partes = linea.strip().split(None, 1)
        if len(partes) != 2:
            continue
        h, ruta = partes[0].lower(), partes[1].lstrip("*")
        carpeta, _, archivo = ruta.partition("/")
        if SHA1_OK.match(h) and carpeta in carpetas and JAR_OK.match(archivo):
            archivos[archivo] = h
    return archivos


def iconos_mods():
    """Icono de Modrinth de cada mod instalado (busca cada jar por su sha1) y cuales no salieron de ahi, que son los que nadie reviso.
    Sin internet devuelve vacio."""
    archivos = _huellas_mods()
    with ICONOS_LOCK:
        if not ICONOS_HASH:
            guardado = cargar(ICONOS_MODS_F, {})
            if isinstance(guardado, dict):
                ICONOS_HASH.update({k: v for k, v in guardado.items()
                                    if isinstance(k, str) and SHA1_OK.match(k) and isinstance(v, str) and 0 < len(v) < 300})      # "" se vuelve a preguntar: pudo publicarse despues
        faltan = sorted({h for h in archivos.values() if h not in ICONOS_HASH})
    if faltan:
        try:
            versiones = _modrinth_json("version_files", {"hashes": faltan, "algorithm": "sha1"})
            proyectos = {}
            for h, v in (versiones.items() if isinstance(versiones, dict) else []):
                pid = v.get("project_id") if isinstance(v, dict) else None
                if isinstance(pid, str) and re.fullmatch(r"[A-Za-z0-9]{4,16}", pid):
                    proyectos.setdefault(pid, []).append(h.lower())
            urls = {h: SIN_ICONO for hashes in proyectos.values() for h in hashes}
            if proyectos:
                ids = urllib.parse.quote(json.dumps(sorted(proyectos)))
                for p in _modrinth_json("projects?ids=" + ids) or []:
                    if isinstance(p, dict) and p.get("id") in proyectos:
                        for h in proyectos[p["id"]]:
                            urls[h] = p.get("icon_url") if isinstance(p.get("icon_url"), str) and p["icon_url"] else SIN_ICONO
            with ICONOS_LOCK:
                for h in faltan:
                    ICONOS_HASH[h] = urls.get(h, "")
                guardar(ICONOS_MODS_F, dict(ICONOS_HASH))
        except Exception:
            pass                      # sin internet o Modrinth caido: se reintenta la proxima vez
    urls = {a: ICONOS_HASH[h] for a, h in archivos.items() if ICONOS_HASH.get(h, SIN_ICONO) not in ("", SIN_ICONO)}
    sin_verificar = sorted(a for a, h in archivos.items() if ICONOS_HASH.get(h) == "")
    with ThreadPoolExecutor(max_workers=6) as grupo:
        imagenes = dict(zip(urls, grupo.map(imagen_modrinth, urls.values())))
    return {"iconos": {a: img for a, img in imagenes.items() if img}, "sin_verificar": sin_verificar}


CABEZAS = {}                    # nombre en minusculas -> (hora, data url)
CABEZAS_DIR = os.path.join(DATOS, "cabezas")


def icono_servidor():
    try:
        return {"png": archivo_servidor("leer", "server-icon.png", MAX_ICONO)["datos"]}
    except RuntimeError:
        return {"png": ""}


def cabeza_jugador(nombre):
    """Cabeza de la skin de un jugador Java (mc-heads.net) como data: URL. Bedrock o sin internet: ''."""
    if not (isinstance(nombre, str) and NOMBRE_OK.match(nombre)) or nombre.startswith("."):
        return ""
    clave = nombre.lower()
    ahora = time.time()
    if clave in CABEZAS and ahora - CABEZAS[clave][0] < 86400:
        return CABEZAS[clave][1]
    archivo = os.path.join(CABEZAS_DIR, clave + ".png")
    datos = None
    try:
        if ahora - os.path.getmtime(archivo) < 86400:
            with open(archivo, "rb") as f:
                datos = f.read(100001)
    except OSError:
        pass
    if datos is None:
        try:
            req = urllib.request.Request(f"https://mc-heads.net/avatar/{nombre}/64", headers={"User-Agent": "BlockDeck/2.0"})
            with internet.abrir(req, 8) as r:
                datos = r.read(100001)
            if datos.startswith(b"\x89PNG") and len(datos) <= 100000:
                os.makedirs(CABEZAS_DIR, exist_ok=True)
                with open(archivo + ".tmp", "wb") as f:
                    f.write(datos)
                os.replace(archivo + ".tmp", archivo)
        except Exception:
            return ""                 # no se guarda en memoria: se reintenta luego
    res = "data:image/png;base64," + base64.b64encode(datos).decode() if datos.startswith(b"\x89PNG") and len(datos) <= 100000 else ""
    if len(CABEZAS) > 500:
        CABEZAS.clear()
    CABEZAS[clave] = (ahora, res)
    return res
