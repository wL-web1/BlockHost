"""Botones propios de Inicio: un nombre y el comando que manda, por servidor.

Los crea y los cambia solo el dueno. Al tocar uno llega su id, nunca el comando: quien no es dueno no puede mandar otro.
Un Ayudante solo ve y toca los que el dueno marco para el; Solo mirar, ninguno (ver permisos.py y agente.py).
"""
import os
import re
import secrets

import permisos
from nucleo import DATOS, anotar, cargar, guardar
from ordenes import _rcon, _texto
from proyecto import clave_servidor

BOTONES_F = os.path.join(DATOS, "botones.json")
MAX_BOTONES, MAX_NOMBRE, MAX_COMANDO = 24, 30, 300
ID_OK = re.compile(r"[0-9a-f]{8}")


def _todos():
    return cargar(BOTONES_F, {}).get(clave_servidor()) or []


def ver_botones(permiso=permisos.DUENO):
    if permiso == permisos.DUENO:
        return {"botones": _todos()}
    return {"botones": [{k: b[k] for k in ("id", "nombre", "confirmar")} for b in _todos() if permiso == permisos.AYUDANTE and b["ayudante"]]}


def puede_tocar(permiso, id_boton):
    return any(b["id"] == id_boton for b in ver_botones(permiso)["botones"])


def _limpio(b, usados):
    if not isinstance(b, dict):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    nombre, comando = b.get("nombre"), b.get("comando")
    if not isinstance(nombre, str) or not nombre.strip() or len(nombre.strip()) > MAX_NOMBRE or not nombre.isprintable():
        raise ValueError(f"Ponle un nombre al botón, de hasta {MAX_NOMBRE} letras.")
    if not isinstance(comando, str) or not comando.strip().lstrip("/") or not comando.isprintable():
        raise ValueError("Escribe el comando en una sola línea.")
    ident = b.get("id")
    if not (isinstance(ident, str) and ID_OK.fullmatch(ident)) or ident in usados:
        ident = secrets.token_hex(4)
    usados.add(ident)
    return {"id": ident, "nombre": nombre.strip(), "comando": _texto(comando, MAX_COMANDO).lstrip("/"),
            "ayudante": b.get("ayudante") is True, "confirmar": b.get("confirmar") is True}


def guardar_botones(d):
    lista = d.get("botones")
    if not isinstance(lista, list):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    if len(lista) > MAX_BOTONES:
        raise ValueError(f"Caben hasta {MAX_BOTONES} botones. Borra alguno.")
    usados = set()
    nuevos = [_limpio(b, usados) for b in lista]
    guardar(BOTONES_F, {**cargar(BOTONES_F, {}), clave_servidor(): nuevos})
    anotar(f"botones propios: {len(nuevos)}")
    return 0, "Guardado."


def tocar_boton(d):
    b = next((b for b in _todos() if b["id"] == d.get("id")), None)
    if not b:
        raise ValueError("Ese botón ya no existe. Vuelve a abrir Inicio.")
    anotar(f"consola: {b['comando']}")
    return 0, _rcon(b["comando"]) or "Comando mandado."
