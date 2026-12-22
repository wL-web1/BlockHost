"""Las pruebas de la app. Al cargarse, la carpeta personal pasa a ser una temporal: ninguna prueba toca los datos de la persona.

La app calcula sus carpetas al importarse, asi que esto va antes que todo lo demas. Los procesos que abra una prueba
heredan la casa que ella les de.
"""
import atexit
import os
import shutil
import site
import tempfile

CASA, CASA_REAL = "BLOCKHOST_PRUEBAS_CASA", "BLOCKHOST_PRUEBAS_CASA_REAL"


def _aislar():
    casa = os.path.realpath(tempfile.mkdtemp(prefix="blockhost-pruebas-"))
    atexit.register(shutil.rmtree, casa, ignore_errors=True)
    os.environ.setdefault("PYTHONUSERBASE", site.getuserbase())          # en Linux, lo instalado con pip --user esta en la casa de verdad
    os.environ[CASA_REAL] = real = os.path.expanduser("~")
    guardados = os.environ.get("LOCALAPPDATA") if os.name == "nt" else os.environ.get("XDG_CACHE_HOME") or os.path.join(real, ".cache")
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(guardados or real, "ms-playwright"))          # y los navegadores de "playwright install"
    os.environ.update({k: casa for k in (CASA, "HOME", "USERPROFILE", "LOCALAPPDATA", "XDG_CONFIG_HOME")})


if CASA not in os.environ:
    _aislar()
