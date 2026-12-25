"""Mundo > Mundos > Guardar en esta PC: el mundo en un .zip, en Descargas de la PC donde esta la ventana.

  empaquetar()  donde esta el servidor: lo junta (minipc/empacar.py), o borra el .zip que ya se bajo
  guardar()     en esta PC: lo pide, lo baja comprobado y lo deja en Descargas
"""
import contextlib
import json
import os

import progreso
from cambios import turno
from crear import mirar_pausa
from nucleo import MUNDO_EMPACADO, MUNDO_OK, OPCION_RARA, anotar
from ordenes import _json_de
from paquete import RESERVADOS
from reporte import carpeta_descargas
from sesiones import SESION

ESPERA_S = 1800
MAX_IGUALES = 1000


def _valido(nombre):
    if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
        raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
    return nombre


def empaquetar(d):
    if d.get("quitar") is True:
        _json_de("empacar.py", "quitar")
        return 0, ""
    nombre = _valido(d.get("nombre"))
    with turno(), contextlib.nullcontext() if progreso.en_trabajo() else progreso.trabajo("mundo"):
        try:
            _json_de("empacar.py", "mundo", nombre, "--avance", timeout=ESPERA_S)
        except TimeoutError:
            mirar_pausa()
            raise
    anotar(f"mundo empaquetado '{nombre}'")
    return 0, "Listo."


def _pedir(datos):
    """Se lo pide a quien tiene el servidor: esta misma PC, o la otra."""
    if SESION.modo != "agente":
        return empaquetar(datos)
    abierto = getattr(SESION, "servidor", None)
    codigo, _, cuerpo = SESION.pedir("POST", "/api/accion", json.dumps({"tipo": "mundo_empaquetar", **datos}).encode("utf-8"), timeout=ESPERA_S + 60, **({"servidor": abierto} if abierto else {}))
    try:
        r = json.loads(cuerpo)
        listo, texto = codigo == 200 and r.get("ok") is True, r.get("mensaje") or r.get("error")
    except (ValueError, AttributeError):
        raise RuntimeError("La PC del servidor contestó algo raro. Actualiza BlockDeck en las dos PCs.") from None
    if not listo:
        raise RuntimeError(texto if isinstance(texto, str) and texto else OPCION_RARA)
    return 0, texto


def _libre(carpeta, nombre):
    """Un nombre que no esta en esa carpeta: lo que ya guardo la persona no se toca."""
    nombre = "mundo " + nombre if RESERVADOS.fullmatch(nombre) else nombre
    for i in range(1, MAX_IGUALES):
        ruta = os.path.join(carpeta, nombre + (f" ({i})" if i > 1 else "") + ".zip")
        if not os.path.lexists(ruta):
            return ruta
    raise RuntimeError("Ya hay muchos mundos con ese nombre en tu carpeta de Descargas. Borra los viejos.")


def guardar(d):
    nombre, carpeta = _valido(d.get("nombre")), carpeta_descargas()
    parcial = _libre(carpeta, nombre) + ".parcial"
    try:
        with progreso.trabajo("mundo", "bajar"):
            _pedir({"nombre": nombre})
            progreso.paso("bajar")
            SESION.bajar(SESION.en_casa("BlockHost", MUNDO_EMPACADO), parcial)
        ruta = _libre(carpeta, nombre)
        os.rename(parcial, ruta)
    finally:
        with contextlib.suppress(OSError):
            os.remove(parcial)
        with contextlib.suppress(Exception):          # si no se pudo, lo borra la proxima vez
            _pedir({"quitar": True})
    anotar(f"mundo '{nombre}' guardado en esta PC")
    return 0, f"Guardado en {ruta}. En otra PC, ábrelo con Traer mundo."
