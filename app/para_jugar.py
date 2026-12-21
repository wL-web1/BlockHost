"""Que tiene que instalar cada amigo en su PC para entrar: el modpack, o los mods que el juego tambien necesita."""
import json
import re
import urllib.parse

from crear import estado_instalacion
from imagenes import _huellas_mods, _modrinth_json
from nucleo import SLUG_OK, anotar

CON_MODS = ("fabric", "quilt", "forge", "neoforge")
PROYECTO_OK = re.compile(r"[A-Za-z0-9]{4,16}")
RECORDADO = {}          # huellas de los mods puestos -> la respuesta


def _que_pide_el_juego(huellas):
    versiones = _modrinth_json("version_files", {"hashes": huellas, "algorithm": "sha1"})
    ids = sorted({v["project_id"] for v in versiones.values() if isinstance(v, dict) and PROYECTO_OK.fullmatch(str(v.get("project_id")))})
    if not ids:
        return []
    proyectos = _modrinth_json("projects?ids=" + urllib.parse.quote(json.dumps(ids)))
    return sorted(({"titulo": str(p.get("title") or p["slug"])[:80], "slug": p["slug"]} for p in proyectos
                   if p.get("client_side") == "required" and SLUG_OK.match(p.get("slug") or "")), key=lambda m: m["titulo"].lower())


def para_jugar():
    s = estado_instalacion()["servidor"] or {}
    res = {"tipo": s.get("tipo"), "minecraft": s.get("version"), "modpack": None, "mods": []}
    if isinstance(s.get("modpack"), dict):
        return {**res, "modpack": {k: str(s["modpack"].get(k) or "")[:80] for k in ("nombre", "version", "slug")}}
    if s.get("tipo") not in CON_MODS:
        return res
    huellas = tuple(sorted(set(_huellas_mods(("mods",)).values())))
    if huellas and huellas not in RECORDADO:
        try:
            mods = _que_pide_el_juego(list(huellas))
        except (OSError, ValueError, AttributeError, TypeError, KeyError) as e:
            anotar(f"mods para los amigos: {type(e).__name__}")
            return res          # sin internet no se sabe: se pregunta la proxima vez
        RECORDADO.clear()
        RECORDADO[huellas] = mods
    return {**res, "mods": RECORDADO.get(huellas, [])}
