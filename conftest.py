"""Para `python -m pytest`: lo mismo que prepara build/revisar.py antes de correr las pruebas."""
import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path += [os.path.join(RAIZ, "app"), os.path.join(RAIZ, "build")]
import pruebas  # noqa: E402,F401   desde aqui la carpeta personal es una de mentira (ver app/pruebas/__init__.py)
import revisar  # noqa: E402


def pytest_collection_modifyitems(items):
    """Un archivo que recorre muchas pantallas pide mas tiempo en su primera linea: "# revisar: 240 s por prueba"."""
    propios = {}
    for item in items:
        ruta = str(item.path)
        if ruta not in propios:
            propios[ruta] = revisar._pide(ruta, "s por prueba")
        if propios[ruta]:
            item.add_marker(pytest.mark.timeout(propios[ruta]))
