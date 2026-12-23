"""Que mods necesita cada amigo en su juego: obligatorio, opcional, no hace falta o sin comprobar.

Lo dice Modrinth; si no sabe, el propio archivo del mod. Lo que nadie puede asegurar queda "sin comprobar" en vez de adivinarse, y el dueño lo
corrige. Lo corregido se guarda por servidor y por mod (no por archivo), asi que sigue valiendo al actualizarlo.
"""
import os

from nucleo import DATOS, anotar, cargar, guardar
from ordenes import _gm
from proyecto import clave_servidor

CORREGIDOS_F = os.path.join(DATOS, "mods_jugador.json")
ELEGIBLES = ("obligatorio", "opcional", "no")
DE_MODRINTH = {"required": "obligatorio", "optional": "opcional", "unsupported": "no"}
DEL_ARCHIVO = {"server": "no", "client": "opcional"}
MAX_CAMBIOS = 1000


def clave_mod(m):
    return str(m.get("id") or m.get("archivo"))


def corregidos():
    d = cargar(CORREGIDOS_F, {})
    suyos = d.get(clave_servidor()) if isinstance(d, dict) else None
    return {k: v for k, v in suyos.items() if v in ELEGIBLES} if isinstance(suyos, dict) else {}


def _solo(m, proyecto, dueno):
    """(que, segun quien) de un mod, sin mirar a los demas."""
    if clave_mod(m) in dueno:
        return dueno[clave_mod(m)], "dueno"
    if m.get("entorno") == "server":
        return "no", "archivo"
    if proyecto.get("client_side") in DE_MODRINTH:
        return DE_MODRINTH[proyecto["client_side"]], "modrinth"
    return (DEL_ARCHIVO[m["entorno"]], "archivo") if m.get("entorno") in DEL_ARCHIVO else ("sin_comprobar", "")


def clasificar(mods, jars, versiones, proyectos, dueno):
    """[{id, archivo, nombre, necesita, segun, proyecto, slug, titulo}] de cada mod puesto. `segun`: "otro" = se lo pide uno obligatorio."""
    res, pide = [], {}
    for m in mods:
        v = versiones.get(jars.get(m["archivo"])) or {}
        p = proyectos.get(v.get("project_id")) or {}
        necesita, segun = _solo(m, p, dueno)
        res.append({"id": clave_mod(m), "archivo": m["archivo"], "nombre": str(m.get("nombre") or m["archivo"])[:80], "necesita": necesita, "segun": segun,
                    "proyecto": v.get("project_id"), "slug": p.get("slug") or "", "titulo": str(p.get("title") or m.get("nombre") or m["archivo"])[:80]})
        pide[m["archivo"]] = {x.get("project_id") for x in v.get("dependencies") or [] if x.get("dependency_type") == "required"}
    faltan = [m for m in res if m["necesita"] == "obligatorio"]
    while faltan:          # lo que piden los obligatorios tambien lo es
        for m in [x for x in res if x["proyecto"] and x["proyecto"] in pide[faltan[0]["archivo"]] and x["segun"] != "dueno" and x["necesita"] in ("opcional", "sin_comprobar")]:
            m.update(necesita="obligatorio", segun="otro")
            faltan.append(m)
        faltan.pop(0)
    return res


def corregir(d):
    """`cambios`: {id del mod: "obligatorio" | "opcional" | "no" | "" (automatico)}"""
    cambios = d.get("cambios")
    if not isinstance(cambios, dict) or not 0 < len(cambios) <= MAX_CAMBIOS or any(not isinstance(v, str) or v not in ("", *ELEGIBLES) for v in cambios.values()):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    puestos = {clave_mod(m) for m in _gm("info").get("mods") or []}
    if not set(cambios) <= puestos:
        raise ValueError("Uno de esos mods ya no está. Vuelve a abrir la lista.")
    todo = cargar(CORREGIDOS_F, {})
    nuevos = {k: v for k, v in {**corregidos(), **cambios}.items() if v and k in puestos}
    guardar(CORREGIDOS_F, {**(todo if isinstance(todo, dict) else {}), clave_servidor(): nuevos})
    anotar(f"mods de los amigos: {len(cambios)} corregidos")
    return 0, "Guardado."
