"""Datapacks de cada mundo: recibir el .zip de la persona y pedirle lo demas a minipc/datapack.py, en la PC del servidor."""
import hashlib
import os

import datapack
import diario
import modpacks
import perfil
from nucleo import DATOS, MUNDO_OK, OPCION_RARA, anotar
from ordenes import _json_de
from sesiones import SESION

SUBIDO = os.path.join(DATOS, "datapack.zip")
ELIGE = "Elige otra vez el archivo del datapack."


def _mundo(v):
    if not (isinstance(v, str) and MUNDO_OK.match(v)):
        raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
    return v


def _archivo(v):
    """Tambien los que alguien copio a mano, con espacios o acentos; el programa comprueba que esten en la carpeta."""
    if not isinstance(v, str) or not 0 < len(v) <= 200 or v in (".", "..") or any(c in "/\\" or ord(c) < 32 for c in v):
        raise ValueError("Ese datapack no es válido. Elige otro de la lista.")
    return v


def ver_datapacks(d):
    return _json_de("datapack.py", "ver", _mundo(d.get("nombre")))


def _huella():
    try:
        with open(SUBIDO, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ""


def limpiar_datapack():
    for ruta in (SUBIDO, SUBIDO + ".part"):
        try:
            os.remove(ruta)
        except OSError:
            pass


def recibir_datapack(flujo, largo):
    """Guarda el .zip, lo revisa y dice que es. Todavia no se agrega a ningun mundo."""
    if not 0 < largo <= datapack.MAX_ZIP:
        raise ValueError(f"Ese archivo pasa de {datapack.MAX_ZIP >> 20} MB. Un datapack pesa mucho menos: elige otro." if largo else "Ese archivo está vacío. Elige otro.")
    limpiar_datapack()
    try:
        modpacks.guardar_flujo(flujo, largo, SUBIDO + ".part")
        info = datapack.leer(SUBIDO + ".part")
        srv = _json_de("datapack.py", "formato")
        os.replace(SUBIDO + ".part", SUBIDO)
    except (ValueError, OSError, RuntimeError):
        limpiar_datapack()
        raise
    return {"ok": True, "huella": _huella(), "descripcion": info["descripcion"], "version": srv["version"], "otra_version": datapack.para_otra(info["rango"], srv["formato"])}


def _agregar(mundo, d):
    huella = d.get("huella")
    if not isinstance(huella, str) or not huella or huella != _huella():          # otra ventana subio otro mientras tanto
        raise ValueError(ELIGE)
    archivo = datapack.nombre_limpio(d.get("archivo"))
    donde = SUBIDO
    if SESION.modo == "remoto":
        SESION.subir(SUBIDO, SESION.en_casa(perfil.DATOS, "datapack.zip"))
        donde = "-"
    try:
        return archivo, _json_de("datapack.py", "agregar", mundo, archivo, donde, timeout=300)
    finally:
        limpiar_datapack()


def accion_datapack(tipo, d):
    mundo = _mundo(d.get("mundo"))
    with diario.operacion():
        if tipo == "datapack_agregar":
            archivo, r = _agregar(mundo, d)
        elif tipo == "datapack_estado" and isinstance(d.get("activo"), bool):
            archivo = _archivo(d.get("archivo"))
            r = _json_de("datapack.py", "estado", mundo, archivo, "si" if d["activo"] else "no")
        elif tipo == "datapack_quitar":
            archivo = _archivo(d.get("archivo"))
            r = _json_de("datapack.py", "quitar", mundo, archivo)
        else:
            raise ValueError(OPCION_RARA)
    anotar(f"{tipo} '{archivo}' en '{mundo}'")
    return 0, r["mensaje"]
