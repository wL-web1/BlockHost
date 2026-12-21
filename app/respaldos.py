"""Los respaldos: la lista, como salio el ultimo y las opciones (cuantos, a que hora y la segunda carpeta).

Todo lo contesta respaldo.py en la PC del servidor, que es donde estan los respaldos y los discos.
"""
import json
import re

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


def _programar(cambios):
    activo, hora = cambios.get("respaldo_diario", True), cambios.get("hora_respaldo", "04:00")
    if not isinstance(activo, bool) or not isinstance(hora, str):
        raise ValueError(OPCION_RARA)
    if not HORA_OK.fullmatch(hora):
        raise ValueError("Esa hora no es válida. Escríbela así: 04:00.")
    if SESION.modo == "windows":
        _winsrv().guardar_opciones(cambios)
        return 0, ""
    u = SESION.usuario
    codigo, out, err = SESION.root(f"python3 /home/{u}/BlockHost/respaldo_diario.py " + " ".join(["poner", u, hora] if activo else ["quitar"]) + "".join(" " + s for s in de_servicio()))
    return codigo, (out or err).strip()[-300:]
