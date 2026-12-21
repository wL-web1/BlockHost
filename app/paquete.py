"""El paquete para los amigos: un .mrpack (formato de Modrinth) con los mods que su juego necesita para entrar.

Dentro solo va una lista: cada mod con sus huellas y su enlace oficial. El launcher del amigo los baja y los comprueba.
  armar()    en la PC del servidor: que lleva, y que mods se quedan aparte porque no se pueden comprobar
  guardar()  en esta PC: revisa otra vez esa lista y escribe el archivo en Descargas
"""
import json
import os
import re
import zipfile

from crear import estado_instalacion
from imagenes import SHA1_OK, _huellas_mods
from nucleo import JAR_OK, anotar
from ordenes import _gm
from para_jugar import CON_MODS, de_modrinth
from proyecto import proyecto
from reporte import carpeta_descargas
from sesiones import SESION

PIEZA = {"fabric": "fabric-loader", "quilt": "quilt-loader", "forge": "forge", "neoforge": "neoforge"}
ENLACE_OK = re.compile(r"https://cdn\.modrinth\.com/data/[A-Za-z0-9]{4,16}/versions/[A-Za-z0-9]{4,16}/[^\s\"\\/?#]{1,300}\.jar")
SHA512_OK = re.compile(r"[0-9a-f]{128}")
PIEZA_OK = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+\-_]{0,60}")
SIN_NADA = "Tus mods no piden nada en el juego de tus amigos. Pueden entrar sin instalar nada."
RESERVADOS = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)")          # Windows no deja usarlos
MAX_MODS = 1000


def _archivo(nombre, sha1, version):
    """La linea de ese mod en la lista, o None si Modrinth no da su enlace oficial y sus dos huellas."""
    for f in version.get("files") or []:
        huellas = f.get("hashes") or {}
        if huellas.get("sha1") == sha1:
            linea = {"path": "mods/" + nombre, "hashes": {"sha1": sha1, "sha512": huellas.get("sha512")}, "env": {"client": "required", "server": "required"},
                     "downloads": [f.get("url")], "fileSize": f.get("size")}
            return linea if _linea_ok(linea) else None
    return None


def _linea_ok(a):
    huellas, enlaces, partes = a.get("hashes") or {}, a.get("downloads") or [], str(a.get("path")).split("/")
    return (len(partes) == 2 and partes[0] == "mods" and bool(JAR_OK.match(partes[1])) and bool(SHA1_OK.match(str(huellas.get("sha1"))))
            and bool(SHA512_OK.fullmatch(str(huellas.get("sha512")))) and len(enlaces) == 1 and bool(ENLACE_OK.fullmatch(str(enlaces[0])))
            and type(a.get("fileSize")) is int and a["fileSize"] > 0)


def _los_del_juego(versiones, proyectos):
    """Los proyectos que pide el juego, mas los puestos que esos necesitan."""
    pide = {}
    for v in versiones.values():
        pide[v["project_id"]] = {x.get("project_id") for x in v.get("dependencies") or [] if x.get("dependency_type") == "required"}
    van, faltan = set(), [p for p in pide if proyectos.get(p, {}).get("client_side") == "required"]
    while faltan:
        p = faltan.pop()
        if p not in van:
            van.add(p)
            faltan += [x for x in pide[p] if x in pide and proyectos.get(x, {}).get("client_side") != "unsupported"]
    return van


def armar():
    s = estado_instalacion()["servidor"] or {}
    if s.get("tipo") not in CON_MODS or s.get("modpack"):
        raise ValueError(SIN_NADA if not s.get("modpack") else "Tu servidor usa un modpack: tus amigos instalan ese mismo.")
    jars, info = _huellas_mods(("mods",)), _gm("info")
    try:
        versiones, proyectos = de_modrinth(sorted(set(jars.values())))
    except (OSError, ValueError, AttributeError, TypeError, KeyError) as e:
        anotar(f"paquete para los amigos: {type(e).__name__}")
        raise RuntimeError("No se pudo preguntar a Modrinth por tus mods. Revisa el internet de la PC del servidor y prueba otra vez.") from None
    van, archivos, aparte = _los_del_juego(versiones, proyectos), [], []
    for m in info.get("mods") or []:
        jar = m["archivo"]
        v = versiones.get(jars.get(jar))
        linea = v and v["project_id"] in van and _archivo(jar, jars[jar], v)
        lado = proyectos.get(v["project_id"], {}).get("client_side", "unknown") if v else "unknown"
        if linea:
            archivos.append(linea)
        elif (lado == "unknown" or v["project_id"] in van) and m.get("entorno") != "server":
            aparte.append(str(m.get("nombre") or jar)[:80])
    if not archivos:
        raise ValueError(SIN_NADA if not aparte else "BlockHost no pudo comprobar los mods que necesitan tus amigos, así que no hay paquete.")
    loader = str(info.get("loader") or s.get("loader") or "")
    if not PIEZA_OK.fullmatch(loader) or not PIEZA_OK.fullmatch(str(s.get("version"))):
        raise RuntimeError("BlockHost no sabe qué versión de los mods usa tu servidor, así que no pudo hacer el paquete.")
    return {"indice": {"dependencies": {"minecraft": s["version"], PIEZA[s["tipo"]]: loader}, "files": sorted(archivos, key=lambda a: a["path"])}, "aparte": sorted(aparte)}


def _pedir():
    """La lista la hace la PC del servidor: con codigo, su BlockHost; si no, se lee desde aqui."""
    if SESION.modo != "agente":
        return armar()
    codigo, _, cuerpo = SESION.pedir("GET", "/api/paquete", timeout=90)
    if codigo == 404:
        raise RuntimeError("Actualiza BlockHost en la PC del servidor para poder hacer el paquete.")
    r = json.loads(cuerpo)
    if codigo != 200:
        raise RuntimeError(str(r["error"]) if isinstance(r, dict) and r.get("error") else "No se pudo hacer. Prueba otra vez.")
    return r


def _revisar(r):
    """Lo que contesto la PC del servidor, solo con lo que se espera."""
    indice = r.get("indice") if isinstance(r, dict) else None
    piezas, archivos = (indice.get("dependencies"), indice.get("files")) if isinstance(indice, dict) else (None, None)
    if not isinstance(piezas, dict) or not isinstance(archivos, list) or not 0 < len(archivos) <= MAX_MODS or not all(isinstance(a, dict) and _linea_ok(a) for a in archivos) \
            or "minecraft" not in piezas or len(piezas) != 2 or not set(piezas) <= {"minecraft", *PIEZA.values()} or not all(PIEZA_OK.fullmatch(str(v)) for v in piezas.values()):
        raise RuntimeError("La PC del servidor mandó una lista de mods rara, así que no se guardó. Actualiza BlockHost en las dos PCs.")
    limpios = [{"path": a["path"], "hashes": {k: a["hashes"][k] for k in ("sha1", "sha512")}, "env": {"client": "required", "server": "required"},
                "downloads": [a["downloads"][0]], "fileSize": a["fileSize"]} for a in archivos]
    return piezas, limpios, [str(x)[:80] for x in r.get("aparte") or []][:MAX_MODS]


def _nombre():
    """El del servidor, si sirve como nombre de archivo."""
    nombre = " ".join(re.sub(r"[^\w\- ]", " ", proyecto()["nombre"]).split())[:50]
    if not nombre or nombre == "Mi servidor":
        return "Mods de mi servidor"
    return nombre + " mods" if RESERVADOS.fullmatch(nombre) else nombre


def guardar():
    piezas, archivos, aparte = _revisar(_pedir())
    nombre, carpeta = _nombre(), carpeta_descargas()
    indice = {"formatVersion": 1, "game": "minecraft", "versionId": "1", "name": nombre, "files": archivos, "dependencies": piezas}
    for i in range(1, 1000):
        ruta = os.path.join(carpeta, nombre + (f" ({i})" if i > 1 else "") + ".mrpack")
        try:
            with zipfile.ZipFile(ruta, "x", zipfile.ZIP_DEFLATED) as z:
                z.writestr("modrinth.index.json", json.dumps(indice, ensure_ascii=False, indent=1))
        except FileExistsError:
            continue
        anotar(f"paquete para los amigos guardado ({len(archivos)} mods, {len(aparte)} aparte)")
        return {"ruta": ruta, "archivo": os.path.basename(ruta), "mods": len(archivos), "aparte": aparte}
    raise RuntimeError("Ya hay muchos paquetes en tu carpeta de Descargas. Borra los viejos.")
