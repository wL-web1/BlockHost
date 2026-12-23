"""Que tiene que instalar cada amigo en su PC para entrar: el modpack, o los mods que el juego tambien necesita."""
import json
import re
import urllib.parse

from crear import estado_instalacion
from imagenes import _huellas_mods, _modrinth_json
from mods_jugador import clasificar, corregidos
from nucleo import SLUG_OK, anotar
from ordenes import _gm

CON_MODS = ("fabric", "quilt", "forge", "neoforge")
PROYECTO_OK = re.compile(r"[A-Za-z0-9]{4,16}")
DE_UNA_VEZ = 40          # mods por pregunta: la respuesta trae las notas de cada version y pesa
RECORDADO = {}          # huellas de los mods puestos -> la respuesta


def de_modrinth(huellas):
    """Lo que Modrinth sabe de esos archivos: ({huella: su version}, {proyecto: sus datos})."""
    versiones, proyectos = {}, []
    for i in range(0, len(huellas), DE_UNA_VEZ):
        versiones.update(_modrinth_json("version_files", {"hashes": huellas[i:i + DE_UNA_VEZ], "algorithm": "sha1"}))
    versiones = {h: v for h, v in versiones.items() if isinstance(v, dict) and PROYECTO_OK.fullmatch(str(v.get("project_id")))}
    ids = sorted({v["project_id"] for v in versiones.values()})
    for i in range(0, len(ids), DE_UNA_VEZ):
        proyectos += _modrinth_json("projects?ids=" + urllib.parse.quote(json.dumps(ids[i:i + DE_UNA_VEZ])))
    return versiones, {p["id"]: p for p in proyectos}


def _lo_que_se_sabe(huellas):
    """Lo de Modrinth para esos archivos. Se recuerda: solo se pregunta otra vez cuando cambian los mods."""
    if huellas not in RECORDADO:
        sabe = de_modrinth(list(huellas)) if huellas else ({}, {})
        RECORDADO.clear()
        RECORDADO[huellas] = sabe
    return RECORDADO[huellas]


def para_jugar():
    s = estado_instalacion()["servidor"] or {}
    res = {"tipo": s.get("tipo"), "minecraft": s.get("version"), "modpack": None, "mods": [], "lista": []}
    if isinstance(s.get("modpack"), dict):
        return {**res, "modpack": {k: str(s["modpack"].get(k) or "")[:80] for k in ("nombre", "version", "slug")}}
    if s.get("tipo") not in CON_MODS:
        return res
    jars = _huellas_mods(("mods",))
    if not jars:
        return res
    try:
        versiones, proyectos = _lo_que_se_sabe(tuple(sorted(set(jars.values()))))
    except (OSError, ValueError, AttributeError, TypeError, KeyError) as e:
        anotar(f"mods para los amigos: {type(e).__name__}")
        return res          # sin internet no se sabe: se pregunta la proxima vez
    lista = clasificar(_gm("info").get("mods") or [], jars, versiones, proyectos, corregidos())
    van = sorted((m for m in lista if m["necesita"] == "obligatorio"), key=lambda m: m["titulo"].lower())
    return {**res, "mods": [{"titulo": m["titulo"], "slug": m["slug"] if SLUG_OK.match(m["slug"]) else ""} for m in van],
            "lista": [{k: m[k] for k in ("id", "nombre", "necesita", "segun")} for m in lista]}
