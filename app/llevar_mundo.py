"""Mundo > Mundos > Guardar en esta PC: el mundo en un .zip, en Descargas de la PC donde esta la ventana.

  empaquetar()  donde esta el servidor: lo junta (minipc/empacar.py), o borra el .zip que ya se bajo
  guardar()     en esta PC: lo pide, lo baja comprobado y lo deja en Descargas
"""
import contextlib
import json
import os
from concurrent.futures import ThreadPoolExecutor, wait

import progreso
from cambios import turno
from crear import mirar_pausa
from nucleo import MUNDO_EMPACADO_OK, MUNDO_OK, OPCION_RARA, anotar
from ordenes import _json_de
from paquete import RESERVADOS
from reporte import carpeta_descargas
from sesiones import SESION

ESPERA_S = 1800
CADA_S = 2          # cada cuanto se pregunta por donde va
MAX_IGUALES = 1000


def _valido(nombre):
    if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
        raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
    return nombre


def _archivo(texto):
    """El nombre que dio la otra punta: es parte de una ruta, asi que tiene que ser justo uno de estos."""
    if not (isinstance(texto, str) and MUNDO_EMPACADO_OK.fullmatch(texto)):
        raise RuntimeError("La PC del servidor contestó algo raro. Actualiza BlockDeck en las dos PCs.")
    return texto


def empaquetar(d):
    """-> (0, nombre del .zip), o borra el que dice `quitar`"""
    if "quitar" in d:
        if not (isinstance(d["quitar"], str) and MUNDO_EMPACADO_OK.fullmatch(d["quitar"])):
            raise ValueError(OPCION_RARA)
        _json_de("empacar.py", "quitar", d["quitar"])
        return 0, ""
    nombre = _valido(d.get("nombre"))
    with turno(), contextlib.nullcontext() if progreso.en_trabajo() else progreso.trabajo("mundo"):
        try:
            r = _json_de("empacar.py", "mundo", nombre, "--avance", timeout=ESPERA_S)
        except TimeoutError:
            mirar_pausa()
            raise
    anotar(f"mundo empaquetado '{nombre}'")
    return 0, r["archivo"]


def _con_su_avance(pedido):
    """Espera la respuesta de la otra PC y mientras tanto copia aqui por donde va: /api/avance contesta lo de esta."""
    with ThreadPoolExecutor(1) as hilo:
        respuesta = hilo.submit(pedido)
        while not wait([respuesta], timeout=CADA_S).done:
            with contextlib.suppress(Exception):          # solo es para la barra
                t = json.loads(SESION.pedir("GET", "/api/avance", timeout=10)[2])["trabajo"]
                progreso.paso("mundo", t["pct"])
        return respuesta.result()


def _pedir(datos):
    """Se lo pide a quien tiene el servidor: esta misma PC, o la otra. -> lo que contesto"""
    if SESION.modo != "agente":
        return empaquetar(datos)[1]
    abierto = getattr(SESION, "servidor", None)
    cuerpo = json.dumps({"tipo": "mundo_empaquetar", **datos}).encode("utf-8")
    codigo, _, cuerpo = _con_su_avance(lambda: SESION.pedir("POST", "/api/accion", cuerpo, timeout=ESPERA_S + 60, **({"servidor": abierto} if abierto else {})))
    try:
        r = json.loads(cuerpo)
        listo, texto = codigo == 200 and r.get("ok") is True, r.get("mensaje") or r.get("error")
    except (ValueError, AttributeError):
        return _archivo(None)
    if not listo:
        raise RuntimeError(texto if isinstance(texto, str) and texto else OPCION_RARA)
    return texto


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
    parcial, archivo = _libre(carpeta, nombre) + ".parcial", None
    try:
        with progreso.trabajo("mundo", "bajar"):
            archivo = _archivo(_pedir({"nombre": nombre}))
            progreso.paso("bajar")
            SESION.bajar(SESION.en_casa("BlockHost", archivo), parcial)
        ruta = _libre(carpeta, nombre)
        os.rename(parcial, ruta)
    finally:
        with contextlib.suppress(OSError):
            os.remove(parcial)
        if archivo:
            with contextlib.suppress(Exception):          # si no se pudo, se borra solo en unas horas (minipc/perfil.py)
                _pedir({"quitar": archivo})
    anotar(f"mundo '{nombre}' guardado en esta PC")
    return 0, f"Guardado en {ruta}. En otra PC, ábrelo con Traer mundo."
