"""¿Se puede entrar desde afuera? Lo prueba un servicio de internet (mcsrvstat.us), que es el unico que lo ve desde otra casa.

Ese servicio ve la direccion del servidor, asi que solo se le pregunta si el dueno dijo que si, y nunca por una direccion de casa.
"""
import ipaddress
import os
import re
import socket
import urllib.error
import urllib.request

from avisos import _SinDesvios
from nucleo import DATOS, anotar, cargar, guardar
import perfil
from sesiones import SESION

SERVICIO = "https://api.mcsrvstat.us"
AFUERA_F = os.path.join(DATOS, "afuera.json")
NOMBRE = re.compile(r"(?!.{100})[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*")
DE_CASA = re.compile(r"[^.]+|.*\.(local|lan|home|internal|localhost|arpa|localdomain)")
FALTAN = "Faltan datos o están mal escritos. Revísalos y prueba otra vez."
TEXTOS = {
    "si": "Una prueba desde internet llegó a tu servidor. Tus amigos ya pueden entrar.",
    "no": "Tu servidor está prendido, pero desde internet no contestó. Si acabas de abrir la entrada, espera 5 minutos y prueba otra vez.",
    "apagado": "Tu servidor está apagado. Préndelo y prueba otra vez.",
    "consola": "Desde aquí no se sabe. Pide a un amigo que pruebe con su celular.",
    "limite": "La página que lo comprueba está ocupada. Prueba en unos minutos.",
    "servicio": "La página que lo comprueba no contestó bien. No quiere decir que tu servidor esté mal.",
    "internet": "No se pudo hablar con la página que lo comprueba. Revisa el internet de la PC del servidor.",
}


def ver_afuera():
    return {"permiso": (cargar(AFUERA_F, {}) or {}).get("permiso") is True}


def poner_permiso(d):
    if not isinstance(d.get("si"), bool):
        raise ValueError(FALTAN)
    guardar(AFUERA_F, {"permiso": d["si"]})
    anotar("comprobar desde internet: " + ("con permiso" if d["si"] else "sin permiso"))
    return 0, "Guardado."


def _resolver(nombre):
    try:
        return [x[4][0] for x in socket.getaddrinfo(nombre, None, socket.AF_INET)]
    except OSError:
        return []          # un nombre que no existe no es de casa: el servicio dira que no contesta


def _ip(texto):
    try:
        return ipaddress.IPv4Address(texto)
    except ValueError:
        return None


def _de_casa(direccion):
    ip = _ip(direccion)
    if not ip and DE_CASA.fullmatch(direccion):
        return True
    return any(not x.is_global for x in ([ip] if ip else map(ipaddress.IPv4Address, _resolver(direccion))))


def _revisada(d):
    direccion, puerto = d.get("direccion"), str(d.get("puerto") or "")
    if not isinstance(direccion, str) or not NOMBRE.fullmatch(direccion.lower()) or not (puerto == "" or puerto.isdecimal() and len(puerto) < 6 and 1 <= int(puerto) <= 65535):
        raise ValueError(FALTAN)
    if re.fullmatch(r"[\d.]+", direccion) and _ip(direccion) is None:
        raise ValueError(FALTAN)
    return direccion.lower(), puerto


def _preguntar(ruta):
    """El numero con que contesta el servicio, o 0 si no se le pudo hablar."""
    try:
        with urllib.request.build_opener(_SinDesvios).open(urllib.request.Request(SERVICIO + ruta, headers={"User-Agent": "BlockDeck"}), timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError as e:
        anotar(f"comprobar desde internet: no se pudo ({type(e).__name__})")
        return 0


def _contestar(estado, texto=""):
    return {"estado": estado, "texto": TEXTOS[texto or estado]}


def comprobar(d):
    if not ver_afuera()["permiso"]:
        raise ValueError("Primero di que sí a comprobarlo desde internet.")
    direccion, puerto = _revisada(d)
    bedrock = d.get("bedrock") is True
    if _de_casa(direccion):
        raise ValueError("Esa dirección es de tu casa. Desde otras casas no sirve.")
    mc = (SESION.json_remoto("--json").get("minecraft") or {}).get("estado") or {}
    if not mc.get("en_linea") and not mc.get("dormido"):
        return _contestar("apagado")
    puerto = puerto or (str(perfil.PUERTO_BEDROCK) if bedrock else "")
    codigo = _preguntar(("/bedrock" if bedrock else "") + "/simple/" + direccion + (f":{int(puerto)}" if bedrock or puerto not in ("", str(perfil.PUERTO)) else ""))
    anotar(f"comprobar desde internet: contesto {codigo}")
    if codigo == 200:
        return _contestar("si")
    if codigo == 404:
        # el tunel de consola y celular no siempre contesta a estas pruebas
        return _contestar("duda", "consola") if bedrock and direccion.endswith(".ply.gg") else _contestar("no")
    return _contestar("duda", "limite" if codigo == 429 else "servicio" if codigo else "internet")
