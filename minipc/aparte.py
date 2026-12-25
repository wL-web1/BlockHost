"""BlockDeck - en Paper y Purpur el Nether y el End de un mundo viven en su propia carpeta, al lado: mundo, mundo_nether, mundo_the_end.

Para la persona son un solo mundo: lo que se le hace a uno (copiar, renombrar, borrar, recuperar, llevar) se le hace a los tres.
"""
import os

import enlaces
import extras

DIMENSIONES = {"_nether": "DIM-1", "_the_end": "DIM1"}          # como termina su carpeta: lo que tiene adentro


def terminaciones(donde, nombre, tipo):
    """Las de ese mundo que estan en la carpeta `donde`: [] si no usa carpetas aparte."""
    if tipo not in extras.DE_PLUGINS:
        return []
    return [s for s, dim in DIMENSIONES.items()
            if os.path.isdir(os.path.join(donde, nombre + s, dim)) and not enlaces.es_enlace(os.path.join(donde, nombre + s))]


def ocupado(donde, nombre):
    """Lo primero con ese nombre que ya esta en la carpeta, sin distinguir mayusculas (Windows no las distingue). None si esta libre."""
    quiere = {(nombre + s).lower() for s in ("", *DIMENSIONES)}
    return next((n for n in sorted(os.listdir(donde)) if n.lower() in quiere), None)


def mover(pares):
    """Cambia el nombre de todas, o de ninguna. `pares`: [(de, a)]"""
    hechos = []
    try:
        for de, a in pares:
            os.rename(de, a)
            hechos.append((de, a))
    except OSError:
        for de, a in reversed(hechos):
            os.rename(a, de)
        raise
