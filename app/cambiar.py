"""Cambiar la version de Minecraft o el tipo del servidor que ya se tiene."""
import crear
from cambios import turno
from nucleo import anotar
from ordenes import _avisar, _json_de
from sesiones import SESION
from versiones import LOADER_MC_OK, TIPOS_SERVIDOR, VERSION_MC_OK


def _pedido(d):
    tipo, version = d.get("servidor"), d.get("version")
    if tipo not in TIPOS_SERVIDOR:
        raise ValueError("Elige qué tipo de servidor quieres.")
    if not (isinstance(version, str) and VERSION_MC_OK.match(version)):
        raise ValueError("Esa versión no es válida. Elige otra de la lista.")
    return tipo, version


def revisar_cambio(d):
    """Sin version: que servidor es. Con version: si se puede y que pasa con cada mod."""
    return _json_de("cambio_version.py", "revisar", *(_pedido(d) if d.get("version") else ()), timeout=300)


def cambiar_version(d):
    tipo, version = _pedido(d)
    loader = d.get("loader") or ""
    if not (isinstance(loader, str) and (not loader or LOADER_MC_OK.match(loader))):
        raise ValueError("Esa versión no es válida. Elige otra de la lista.")
    est = crear.estado_instalacion()
    if not est["instalado"]:
        raise ValueError("Todavía no hay un servidor. Crea uno primero.")
    if est["instalando"]:
        raise ValueError("Ya se está instalando. Espera a que termine.")
    _json_de("cambio_version.py", "revisar", tipo, version, timeout=300)          # bajar de version se rechaza antes del respaldo
    op = {"tipo": tipo, "version": version, "loader": loader, "cambiar": True, "reemplazar": True, "mods": []}
    with turno():                         # antes, se arregla un cambio que haya quedado cortado
        _avisar("El servidor se apaga en 10 segundos para cambiar de versión.")
        r = crear._empezar(op, True)
    anotar(f"cambio de version: {tipo} {version} en {SESION.id_servidor}")
    return r
