"""Los respaldos: la lista, como salio el ultimo, las opciones (cuantos, a que hora) y los otros lugares donde se copian.

Todo lo contesta respaldo.py en la PC del servidor, que es donde estan los respaldos y los discos.
"""
import contextlib
import json
import re

import progreso
from nucleo import OPCION_RARA, RESPALDO_OK, anotar
from ordenes import de_servicio
from sesiones import SESION, _winsrv

HORA_OK = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
DEL_DIARIO = {"respaldo_diario", "hora_respaldo"}


def ver_respaldos():
    codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/respaldo.py --lista")
    try:
        d = json.loads(out)
        d["respaldos"] = [r for r in d["respaldos"] if RESPALDO_OK.match(r.get("archivo", ""))]
    except (ValueError, KeyError, TypeError, AttributeError):
        anotar(f"no se pudo leer la lista de respaldos: {(err or out).strip()[-200:]}")
        raise RuntimeError("No se pudo leer la lista de respaldos. Prueba otra vez.") from None
    if SESION.modo == "windows":
        d["diario"] = {k: v for k, v in _winsrv().opciones().items() if k in DEL_DIARIO}
    return d


def poner_opciones(d):
    cambios = d.get("cambios")
    if not isinstance(cambios, dict) or not cambios:
        raise ValueError("No hay nada que cambiar.")
    diario = {k: v for k, v in cambios.items() if k in DEL_DIARIO}
    otras = {k: v for k, v in cambios.items() if k not in DEL_DIARIO}
    if otras:
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/respaldo.py --opciones", entrada=json.dumps(otras))
        if codigo:
            return codigo, (out or err).strip()[-300:]
    if diario:
        codigo, texto = _programar(diario)
        if codigo:
            return codigo, texto
    anotar("opciones de los respaldos: " + ", ".join(sorted(cambios)))
    return 0, "Guardado."


LUGAR_OK = re.compile(r"[0-9a-f]{8}")
OPERACIONES = {"poner": "lugar", "quitar": "id", "copiar": "id", "fijar": "archivo", "candado": "clave"}


def cambiar_lugares(d):
    """Agregar o quitar un lugar, copiar ahi ahora, o fijar un respaldo. Lo comprueba y lo guarda respaldo.py."""
    op = d.get("op")
    if op not in OPERACIONES or OPERACIONES[op] not in d:
        raise ValueError(OPCION_RARA)
    pedido = {k: d[k] for k in ("op", "id", "lugar", "archivo", "si", "clave") if k in d}
    with progreso.trabajo("segunda") if op == "copiar" else progreso.trabajo("probar") if op == "candado" or op == "poner" and isinstance(d["lugar"], dict) and d["lugar"].get("clase") else contextlib.nullcontext():
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/respaldo.py --lugares" + (" --avance" if op == "copiar" else ""),
                                           entrada=json.dumps(pedido), timeout={"copiar": 1800, "poner": 400, "candado": 400}.get(op, 60))
    anotar(f"lugares de los respaldos: {op} -> {'ok' if codigo == 0 else 'error'}")
    return codigo, (out or err).strip()[-400:]


def traer_de(lugar, archivo):
    """Trae a la PC del servidor un respaldo que esta en otro lugar, comprobado."""
    if not (isinstance(lugar, str) and LUGAR_OK.fullmatch(lugar)):
        raise ValueError(OPCION_RARA)
    return SESION.ejecutar(f"python3 ~/BlockHost/respaldo.py --traer {lugar} {archivo} --avance", timeout=1800)


def _programar(cambios):
    """Lo que no viene se queda como estaba: cambiar solo la hora no vuelve a prender un respaldo diario apagado."""
    activo, hora = cambios.get("respaldo_diario"), cambios.get("hora_respaldo")
    if activo is not None and not isinstance(activo, bool) or hora is not None and not isinstance(hora, str):
        raise ValueError(OPCION_RARA)
    if hora is not None and not HORA_OK.fullmatch(hora):
        raise ValueError("Esa hora no es válida. Escríbela así: 04:00.")
    if activo is None or activo and hora is None:          # falta algo que hace falta: lo que ya tenia
        guardado = ver_respaldos().get("diario") or {}
        activo = guardado.get("respaldo_diario") is not False if activo is None else activo
        if hora is None:
            hora = guardado.get("hora_respaldo") if HORA_OK.fullmatch(str(guardado.get("hora_respaldo"))) else "04:00"
    if SESION.modo == "windows":
        _winsrv().guardar_opciones(cambios)
        return 0, ""
    u = SESION.usuario
    codigo, out, err = SESION.root(f"python3 /home/{u}/BlockHost/respaldo_diario.py " + " ".join(["poner", u, hora] if activo else ["quitar"]) + "".join(" " + s for s in de_servicio()))
    return codigo, (out or err).strip()[-300:]
