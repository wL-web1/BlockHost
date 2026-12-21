"""Que entren desde consola y celular (Bedrock). Las piezas las instala minipc/bedrock.py; aqui se pide, se abre su puerto y se cuenta.

En Linux el puerto lo abre root con minipc/bedrock_puertos.py; en Windows, el permiso de siempre (winsrv.abrir_firewall).
"""
import json

from nucleo import OPCION_RARA, anotar
from paso import ROUTER_YA
from proyecto import proyecto
from sesiones import SESION, _winsrv

GUIA_URL = "https://geysermc.org/wiki/geyser/using-geyser-with-consoles/"
SIN_LEER = "No se pudo revisar si pueden entrar desde consola y celular. Prueba otra vez."


def _bedrock(*orden, timeout=60):
    return SESION.ejecutar("python3 ~/BlockHost/bedrock.py " + " ".join(orden), timeout=timeout)


def _ultima(out):
    return json.loads(out.strip().splitlines()[-1])


def ver_bedrock():
    codigo, out, err = _bedrock("--ver", timeout=120)
    try:
        d = _ultima(out)
        puerto = d["puerto"]
    except (ValueError, KeyError, TypeError, IndexError):
        anotar(f"consola y celular: {(err or out).strip()[-200:]}")
        raise RuntimeError(SIN_LEER) from None
    if SESION.modo == "windows":
        d["abierto"] = puerto not in _winsrv().estado_firewall()["faltan"]
    casa = next((x["direccion"] for x in proyecto()["sugeridas"]), "")
    return {**d, "casa": casa, "windows": SESION.modo == "windows"}


def se_puede():
    """"" si se puede, o por que no."""
    codigo, out, err = _bedrock("--revisar", timeout=120)
    return "" if not codigo else ((err or out).strip().splitlines() or [SIN_LEER])[-1]


def cambiar_piezas(activo, copia):
    """Pone o quita Geyser y Floodgate. -> {puerto, abierto, chat}"""
    codigo, out, err = _bedrock("--poner" if activo else "--quitar", "--copia", copia, timeout=900)
    if codigo:
        raise RuntimeError(((err or out).strip().splitlines() or [SIN_LEER])[-1][-300:])
    ROUTER_YA.set()                                  # si la entrada del router esta abierta, se abre o se cierra tambien la suya
    return _ultima(out)


def abrir_puerto(puerto, abrir):
    """El firewall de Linux. Si no se puede, el cambio sigue: el panel ofrece abrirlo otra vez. -> True si quedo."""
    if SESION.modo == "windows":
        return False
    try:
        codigo, out, err = SESION.root(f"python3 /home/{SESION.usuario}/BlockHost/bedrock_puertos.py {'abrir' if abrir else 'cerrar'} {int(puerto)}")
    except Exception as e:
        codigo, out, err = 1, "", str(e)
    if codigo:
        anotar(f"puerto de consola y celular sin cambiar: {(err or out).strip()[-200:]}")
        return False
    return _bedrock("--abierto", "si" if abrir else "no")[0] == 0


def accion_puerto():
    """El boton "Abrir el puerto" cuando no se pudo abrir solo."""
    if SESION.modo == "windows":
        raise ValueError(OPCION_RARA)
    d = ver_bedrock()
    if not d["puesto"]:
        raise ValueError(OPCION_RARA)
    if abrir_puerto(d["puerto"], True):
        return 0, "Puerto abierto. Ya pueden entrar desde consola y celular."
    return 1, "No se pudo abrir el puerto. Prueba otra vez."
