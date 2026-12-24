"""Traer un servidor o un mundo que ya existe: elegirlo en esta PC, ver que es y mandarlo a la PC del servidor."""
import os
import shutil
import zipfile

import diario
import modpacks
import perfil
import traer
from nucleo import DATOS, MUNDO_OK, anotar
from ordenes import _json_de
from sesiones import SESION
from ventanas import elegir_carpeta

SUBIDO = os.path.join(DATOS, "traer.zip")
ELEGIDO = [None]          # {"ruta", "info"}: la ruta nunca sale de la pagina, siempre de lo que eligio la persona
ELIGE = "Elige otra vez el archivo o la carpeta."


def limpiar():
    """Lo que se subio ocupa mucho: al abrir BlockDeck ya no hace falta."""
    ELEGIDO[0] = None
    for ruta in (SUBIDO, SUBIDO + ".part"):
        try:
            os.remove(ruta)
        except OSError:
            pass


def _ver(ruta):
    ELEGIDO[0] = None
    info = traer.mirar(ruta)
    ELEGIDO[0] = {"ruta": ruta, "info": info}
    return info


def recibir(flujo, largo):
    """El .zip que eligio la persona llega tal cual."""
    limpiar()
    if largo <= 0:
        raise ValueError("Ese archivo está vacío. Elige otro.")
    if shutil.disk_usage(DATOS).free < largo + traer.RESERVA:
        raise ValueError("No hay espacio en esta PC para abrir ese archivo. Borra algo y prueba otra vez.")
    try:
        modpacks.guardar_flujo(flujo, largo, SUBIDO + ".part")
        os.replace(SUBIDO + ".part", SUBIDO)
        return _ver(SUBIDO)
    except (ValueError, OSError):
        limpiar()
        raise


def carpeta():
    """Abre la ventana del sistema para elegir una carpeta. {"cancelado": True} si se cerro sin elegir."""
    ruta = elegir_carpeta()
    return _ver(ruta) if ruta else {"ok": True, "cancelado": True}


def validar(d):
    """Lo que se le pide al instalador, o None si es un servidor nuevo. Comprueba antes de tocar nada."""
    pedido = d.get("traer")
    if pedido is None:
        return None
    if not isinstance(pedido, dict) or not ELEGIDO[0] or not os.path.exists(ELEGIDO[0]["ruta"]):
        raise ValueError(ELIGE)
    info = ELEGIDO[0]["info"]
    traer.comprobar_version(info, d["version"])
    if info["clase"] == "servidor" and d.get("servidor") != info["tipo"]:
        raise ValueError(ELIGE)
    return {"confio": pedido.get("confio") is True}


def mandar():
    """Deja lo elegido donde lo lea la PC del servidor. -> la ruta alla ("" = traer.zip en su carpeta de BlockDeck)"""
    ruta = ELEGIDO[0]["ruta"]
    if SESION.modo != "remoto":
        return ruta
    envio = ruta if os.path.isfile(ruta) else _comprimir(ruta)
    SESION.subir(envio, SESION.en_casa(perfil.DATOS, "traer.zip"))
    if envio != ruta:
        os.remove(envio)
    return ""


def _comprimir(ruta):
    with traer.fuente(ruta) as f, zipfile.ZipFile(SUBIDO, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as z:
        for r in f.archivos:
            z.write(os.path.join(ruta, *r.split("/")), r)
    return SUBIDO


def traer_mundo(d):
    """El mundo elegido pasa a ser uno mas del servidor."""
    nombre = d.get("nombre")
    if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
        raise ValueError("Ese nombre no sirve. Usa letras, números, - o _, sin espacios ni acentos.")
    if SESION.modo == "agente" or not ELEGIDO[0] or not os.path.exists(ELEGIDO[0]["ruta"]):
        raise ValueError(ELIGE)
    with diario.operacion():
        r = _json_de("traer.py", "mundo", mandar() or "-", nombre, timeout=3600)
    limpiar()
    anotar(f"mundo traido '{nombre}'")
    return 0, r["mensaje"]
