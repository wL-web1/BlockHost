"""Buscar modpacks y recibir un .mrpack de la persona."""
import json
import os
import re
import urllib.parse

import modpack
from nucleo import DATOS, SLUG_OK
from versiones import _red

SUBIDO = os.path.join(DATOS, "modpack.mrpack")
MAX_SUBIDO = 1 << 30
TROZO = 1 << 20
ID_OK = re.compile(r"[A-Za-z0-9]{4,16}")
API = "https://api.modrinth.com/v2"
SIRVEN = ("fabric", "quilt", "neoforge", "forge")


def buscar_modpacks(texto):
    if not isinstance(texto, str) or len(texto) > 60 or "\n" in texto:
        raise ValueError("Busca con menos palabras (hasta 60 letras).")
    facetas = [["project_type:modpack"], [f"categories:{x}" for x in SIRVEN], ["server_side:required", "server_side:optional"]]
    q = urllib.parse.urlencode({"query": texto.strip(), "limit": 20, "index": "relevance" if texto.strip() else "downloads", "facets": json.dumps(facetas)})
    return {"ok": True, "resultados": [
        {"slug": h["slug"], "titulo": str(h.get("title") or h["slug"])[:80], "descripcion": str(h.get("description") or "")[:240], "descargas": h.get("downloads", 0),
         "autor": str(h.get("author") or "")[:40], "icono": h["icon_url"] if str(h.get("icon_url") or "").startswith("https://cdn.modrinth.com/") else ""}
        for h in _red(f"{API}/search?{q}", ttl=600).get("hits", []) if SLUG_OK.match(h.get("slug") or "")]}


def versiones_modpack(slug):
    """Las ultimas que sirven, la recomendada (la terminada mas nueva) primero."""
    if not (isinstance(slug, str) and SLUG_OK.match(slug)):
        raise ValueError("Ese modpack no es válido. Elige otro de la lista.")
    res = []
    for v in _red(f"{API}/project/{slug}/version", ttl=600):
        tipo = next((x for x in SIRVEN if x in (v.get("loaders") or [])), None)
        if tipo and v.get("game_versions") and ID_OK.fullmatch(str(v.get("id"))):
            res.append({"id": v["id"], "nombre": str(v.get("version_number") or v.get("name"))[:60], "tipo": tipo, "minecraft": v["game_versions"][-1],
                        "terminada": v.get("version_type") == "release"})
    if not res:
        raise ValueError("Ese modpack no tiene ninguna versión que sirva en un servidor. Elige otro.")
    return {"ok": True, "versiones": sorted(res, key=lambda v: not v["terminada"])[:25]}


def guardar_flujo(flujo, largo, ruta):
    with open(ruta, "wb") as f:
        while largo:
            trozo = flujo.read(min(largo, TROZO))
            if not trozo:
                raise ValueError("El archivo no llegó completo. Prueba otra vez.")
            f.write(trozo)
            largo -= len(trozo)


def recibir(flujo, largo):
    """Guarda el .mrpack que eligio la persona y dice que trae."""
    if not 0 < largo <= MAX_SUBIDO:
        raise ValueError("Ese archivo es demasiado grande para ser un modpack.")
    parcial = SUBIDO + ".part"
    try:
        guardar_flujo(flujo, largo, parcial)
        d = modpack.leer(parcial)
    except (ValueError, OSError):
        if os.path.exists(parcial):
            os.remove(parcial)
        raise
    os.replace(parcial, SUBIDO)
    return {"ok": True, **{k: d[k] for k in ("nombre", "version", "tipo", "minecraft", "loader")},
            "mods": sum(f["servidor"] for f in d["archivos"]), "solo_jugador": sum(not f["servidor"] for f in d["archivos"])}


def validar(d):
    """Lo que se manda al instalador: {"version": id} de Modrinth, o {"archivo": True}. None si no es un modpack."""
    m = d.get("modpack")
    if m is None:
        return None
    if isinstance(m, dict) and m.get("archivo") is True:
        if not os.path.isfile(SUBIDO):
            raise ValueError("Elige otra vez el archivo del modpack.")
        return {"archivo": True}
    if isinstance(m, dict) and isinstance(m.get("version"), str) and ID_OK.fullmatch(m["version"]) and isinstance(m.get("slug"), str) and SLUG_OK.match(m["slug"]):
        return {"version": m["version"], "slug": m["slug"]}
    raise ValueError("Ese modpack no es válido. Elige otro de la lista.")
