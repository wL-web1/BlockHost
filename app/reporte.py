""""Reportar un problema": un archivo de texto con lo que hace falta para ayudar y sin datos privados.

No se manda a ningun lado: queda en Descargas y la persona decide con quien compartirlo.
"""
import json
import os
import platform
import socket
import subprocess
from datetime import datetime

import privacidad
from diagnostico import diagnostico
from hijos import entorno_hijo
from nucleo import CONFIG, LOG_F, SISTEMA, USUARIO_LOCAL, VERSION, anotar
from sesiones import SESION

LINEAS_ACCIONES = 150
QUE_ES = """Reporte de BlockDeck
Sin direcciones IP, nombres de jugadores, usuarios, carpetas personales, contraseñas ni chat.
Léelo antes de compartirlo: nadie lo recibe hasta que tú lo mandes.
"""


def _del_servidor(ruta, propia):
    """Lo que contesta la PC del servidor: por codigo se le pide a su BlockDeck; si no, se lee desde aqui."""
    if SESION.modo != "agente":
        return propia()
    codigo, _, cuerpo = SESION.pedir("GET", ruta, timeout=40)
    if codigo != 200:
        raise RuntimeError(f"La PC del servidor contestó {codigo}")
    return json.loads(cuerpo)


def _conocidos():
    """Nombres que la app sabe que son privados."""
    d = {USUARIO_LOCAL: "[usuario]", socket.gethostname(): "[esta PC]", CONFIG.get("host") or "": "[PC del servidor]"}
    for dato, por in ((SESION.usuario, "[usuario]"), (getattr(SESION, "nombre", ""), "[PC del servidor]"), (SESION.host, "[PC del servidor]"),
                      (CONFIG.get("usuario"), "[usuario]"), (CONFIG.get("nombre_mensajes"), "[servidor]")):
        d.setdefault(str(dato or ""), por)
    genericos = {"", "servidor", "minecraft", "root", "user", "admin", "localhost", "127.0.0.1"}
    return {k: v for k, v in d.items() if k.lower() not in genericos}


def _resumen_servidor(e):
    mc = e.get("minecraft") or {}
    est, log = mc.get("estado") or {}, mc.get("log") or {}
    mem = e.get("memoria") or {}
    return "\n".join((
        f"Versión: {est.get('version') or 'no contesta'}", f"Jugadores dentro: {est.get('en_linea', '-')}",
        f"Mods: {len(mc.get('mods') or [])}", *("  " + str(m) for m in mc.get("mods") or []),
        f"Errores en el registro: {log.get('errores', '-')}. Atrasos: {log.get('cant_keep_up', '-')}", f"Memoria: {json.dumps(mem, ensure_ascii=False)[:600]}"))


def _acciones():
    try:
        with open(LOG_F, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-LINEAS_ACCIONES:])
    except OSError:
        return ""


def armar():
    """Texto del reporte. Si una parte no se puede leer, se dice y se sigue con las demas."""
    def parte(titulo, leer):
        try:
            texto = str(leer() or "(nada)")
        except Exception as e:
            texto = f"(no se pudo leer: {type(e).__name__}: {str(e)[:200]})"
        return f"\n===== {titulo}\n{texto.strip()}\n"

    diag = {}

    def problemas():
        diag.update(_del_servidor("/api/diagnostico", diagnostico))
        return "\n".join(f"- {p.get('titulo')}. {p.get('texto')}" for p in diag.get("problemas") or []) or "Ninguno conocido."

    partes = [
        parte("BlockDeck", lambda: f"Version {VERSION}, {platform.platform()}, modo {SESION.modo}, {'conectado' if SESION.conectado else 'sin conectar'}"),
        parte("Problemas encontrados", problemas) if SESION.conectado else "",
        parte("Servidor", lambda: _resumen_servidor(_del_servidor("/api/estado", lambda: SESION.json_remoto("--json")))) if SESION.conectado else "",
        parte("Lo último que se hizo en BlockDeck", _acciones),
        parte("Registro del servidor", lambda: diag.get("registro")) if SESION.conectado else "",
    ]
    return QUE_ES + privacidad.limpiar("".join(partes), _conocidos())


def carpeta_descargas():
    casa = os.path.expanduser("~")
    if SISTEMA == "linux":
        try:
            r = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5, env=entorno_hijo())
            if os.path.isdir(r.stdout.strip()):
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return next((r for r in (os.path.join(casa, n) for n in ("Downloads", "Descargas")) if os.path.isdir(r)), casa)


def guardar_reporte(texto):
    """Escribe exactamente el texto que la persona ya vio. Devuelve la ruta."""
    ruta = os.path.join(carpeta_descargas(), f"BlockDeck-reporte-{datetime.now():%Y-%m-%d_%H%M%S}.txt")
    with open(ruta, "w", encoding="utf-8-sig") as f:       # con BOM: el Bloc de notas muestra bien los acentos
        f.write(texto)
    anotar("reporte de un problema guardado")
    return ruta
