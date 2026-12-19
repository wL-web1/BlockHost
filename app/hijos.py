"""Entorno limpio para los programas que abre BlockHost (bash, python3 del sistema, sudo, navegador, systemctl).

En el paquete de Linux (PyInstaller), LD_LIBRARY_PATH apunta a las librerias que van dentro del paquete y
PyInstaller guarda el valor que habia antes en LD_LIBRARY_PATH_ORIG. Los programas del sistema deben usar sus
propias librerias: se devuelve el valor original, o se quita si antes no habia. No importa servidor.
"""
import os
import sys

_VARIABLES = ("LD_LIBRARY_PATH",)


def entorno_hijo(base=None):
    """Copia del entorno para un proceso hijo, sin las librerias del paquete. Fuera del paquete de Linux, igual."""
    env = dict(os.environ if base is None else base)
    if not getattr(sys, "frozen", False) or not sys.platform.startswith("linux"):
        return env
    for var in _VARIABLES:
        original = env.pop(var + "_ORIG", None)
        if original:
            env[var] = original
        else:
            env.pop(var, None)
    return env
