"""Preparar el mundo por adelantado. Lo lleva minipc/preparar.py en la PC del servidor; en Windows, con el vigilante."""
from nucleo import OPCION_RARA, anotar
from ordenes import _json_de
from sesiones import SESION, _winsrv

TAMANOS = ("pequeno", "mediano", "grande")


def _que_haya_vigilante():
    if SESION.modo == "windows":
        _winsrv().lanzar_guardian()


def ver_preparar(d):
    r = _json_de("preparar.py", "ver")
    if (r["trabajo"] or {}).get("pedido") == "correr":
        _que_haya_vigilante()
    return r


def accion_preparar(d):
    que, tamano = d.get("que"), d.get("tamano")
    if que == "empezar" and tamano in TAMANOS:
        orden = (que, tamano)
    elif que in ("pausar", "seguir", "cancelar"):
        orden = (que,)
    else:
        raise ValueError(OPCION_RARA)
    r = _json_de("preparar.py", *orden)
    if que in ("empezar", "seguir"):
        _que_haya_vigilante()
    anotar("preparar el mundo: " + " ".join(orden))
    return 0, r["mensaje"]
