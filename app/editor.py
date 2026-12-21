"""Los archivos de configuracion del servidor, a mano (modo experto). Cuales, y si se puede guardar, lo decide minipc/archivos.py en la PC del servidor."""
import json

import diario
from nucleo import anotar
from ordenes import _json_de

MAX_LETRAS = 1 << 20
FALTAN = "Faltan datos o están mal escritos. Revísalos y prueba otra vez."


def _texto(d, clave, maximo=400):
    v = d.get(clave)
    if not isinstance(v, str) or not 0 < len(v) <= maximo or "\0" in v:
        raise ValueError(FALTAN)
    return v


def ver_archivos(d):
    return _json_de("archivos.py", "lista")


def leer_archivo(d):
    return _json_de("archivos.py", "leer", _texto(d, "ruta"))


def guardar_archivo(d):
    ruta, huella, texto = _texto(d, "ruta"), _texto(d, "huella", 64), d.get("texto")
    if not isinstance(texto, str) or len(texto) > MAX_LETRAS:
        raise ValueError(FALTAN)
    with diario.operacion():
        r = _json_de("archivos.py", "guardar", entrada=json.dumps({"ruta": ruta, "texto": texto, "huella": huella}))
    anotar(f"archivo_guardar '{ruta}'")
    return 0, r["mensaje"]


def deshacer_archivo(d):
    ruta, huella = _texto(d, "ruta"), _texto(d, "huella", 64)
    with diario.operacion():
        r = _json_de("archivos.py", "deshacer", ruta, huella)
    anotar(f"archivo_deshacer '{ruta}'")
    return 0, r["mensaje"]
