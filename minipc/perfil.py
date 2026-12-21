#!/usr/bin/env python3
"""BlockHost - de cual servidor se trata: donde vive y como se llama su servicio. Es el unico sitio con los nombres fijos.

Cada servidor tiene una casa con lo mismo adentro:
  CASA/minecraft-server   el servidor     CASA/BlockHost   sus datos     CASA/respaldos   sus respaldos
La casa del primero es la carpeta personal. La de los demas es ~/BlockHost/servidores/ID, o la que diga
~/BlockHost/servidores.json: {"version": 1, "servidores": [{"id", "nombre", "casa"}]}
Los programas de BlockHost y Java son de todos y estan en ~/BlockHost.

Que servidor es lo dice BLOCKHOST_SERVIDOR=ID; sin eso, el primero. Los puertos los dice su server.properties.
"""
import json
import os
import re
from typing import NamedTuple

CARPETA, DATOS, RESPALDOS = "minecraft-server", "BlockHost", "respaldos"
SERVICIO, PRINCIPAL = "minecraft", "principal"
PUERTO, PUERTO_RCON, PUERTO_BEDROCK = 25565, 25575, 19132
VARIABLE = "BLOCKHOST_SERVIDOR"
ID_OK = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?")
SERVICIO_OK = re.compile(r"minecraft(?:-[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?)?")
VERSION = 1


class Perfil(NamedTuple):
    id: str
    nombre: str
    casa: str
    servicio: str

    @property
    def carpeta(self):
        return os.environ.get("NOVAMC_DIR") or os.path.join(self.casa, CARPETA)

    @property
    def datos(self):
        return os.path.join(self.casa, DATOS)

    @property
    def respaldos(self):
        return os.path.join(self.casa, RESPALDOS)


def comun(hogar=None):
    """~/BlockHost: los programas, Java y la lista de servidores."""
    return os.path.join(hogar or os.path.expanduser("~"), DATOS)


def registro(hogar=None):
    return os.path.join(comun(hogar), "servidores.json")


def casa_normal(ident, hogar=None):
    return (hogar or os.path.expanduser("~")) if ident == PRINCIPAL else os.path.join(comun(hogar), "servidores", ident)


def servicio_de(ident):
    return SERVICIO if ident == PRINCIPAL else f"{SERVICIO}-{ident}"


def leer_registro(hogar=None):
    """Las fichas validas de servidores.json. Sin archivo, o si esta danado, solo el primero."""
    try:
        with open(registro(hogar), encoding="utf-8") as f:
            fichas = json.load(f)["servidores"]
        return [f for f in fichas if isinstance(f, dict) and isinstance(f.get("id"), str) and ID_OK.fullmatch(f["id"])]
    except (OSError, ValueError, KeyError, TypeError):
        return [{"id": PRINCIPAL}]


def _de_ficha(ficha, hogar):
    ident, casa = ficha["id"], ficha.get("casa")
    return Perfil(ident, str(ficha.get("nombre") or ""), casa if isinstance(casa, str) and os.path.isabs(casa) else casa_normal(ident, hogar), servicio_de(ident))


def todos(hogar=None):
    return [_de_ficha(f, hogar) for f in leer_registro(hogar)]


def actual(hogar=None, ident=None):
    """El servidor que se pide. Uno que no esta en la lista es un error: nunca se toca otro por equivocacion."""
    ident = ident or os.environ.get(VARIABLE) or PRINCIPAL
    p = next((p for p in todos(hogar) if p.id == ident), None)
    if p:
        return p
    if ident == PRINCIPAL:
        return _de_ficha({"id": PRINCIPAL}, hogar)
    raise ValueError("Ese servidor ya no está en la lista.")


def leer_props(carpeta):
    try:
        with open(os.path.join(carpeta, "server.properties"), encoding="utf-8", errors="replace") as f:
            return {k.strip(): v.strip() for k, _, v in (l.partition("=") for l in f if "=" in l and l[0] not in "#!")}
    except OSError:
        return {}


def puerto(props, clave="server-port", normal=PUERTO):
    """El puerto que dice server.properties, o el normal si falta o no es un puerto."""
    v = (props.get(clave) or "").strip()
    return int(v) if v.isdigit() and 0 < int(v) < 65536 else normal


def puerto_rcon(props):
    return puerto(props, "rcon.port", PUERTO_RCON)


def puertos_para(ident, hogar=None):
    """(juego, consola) para un servidor nuevo: los de siempre, o los primeros que no usa otro servidor de la lista."""
    prueba = os.environ.get("BLOCKHOST_PRUEBA_PUERTO") or ""          # build/probar_minecraft.py: que no choque con un servidor de esta PC
    if prueba.isdigit():
        return int(prueba), int(prueba) + 1
    usados = set()
    for p in todos(hogar):
        if p.id != ident:
            props = leer_props(p.carpeta)
            usados |= {puerto(props), puerto_rcon(props)} if props else set()
    juego = next(n for n in range(PUERTO, 65536) if n not in usados and n != PUERTO_RCON)
    return juego, next(n for n in range(PUERTO_RCON, 65536) if n not in usados and n != juego)
