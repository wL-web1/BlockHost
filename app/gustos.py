"""Ajustes > Personalizar > Guardar y traer: la personalizacion de esta PC, en un archivo de la carpeta de Descargas.

Lo arma la ventana (js/personalizar-panel.js); aqui solo se revisa que sea eso y que no sea enorme, y se escribe sin pisar otro archivo.
Al traerlo en otra PC, la ventana lo revisa clave por clave antes de cambiar nada.
"""
import json
import os
import re
from datetime import datetime

from nucleo import anotar
from reporte import carpeta_descargas

MAX_BYTES = 4 * 1024 * 1024          # con la imagen de fondo ya reducida cabe de sobra
MAX_CUERPO = MAX_BYTES + 200_000     # lo que puede medir la llamada entera (servidor.py)
CLAVES = {"blockhost", "version", "apariencia", "inicio", "piezas", "gustos", "imagen"}
IMAGEN_OK = re.compile(r"data:image/(webp|jpeg|png);base64,[A-Za-z0-9+/]+=*\Z")          # la misma que IMAGEN_FONDO en js/personalizar.js


def guardar(datos, carpeta=None):
    """Escribe `datos` en BlockHost-personalizacion-<fecha>.json. Devuelve {"ruta", "archivo"}; ValueError si no es una personalizacion."""
    if not isinstance(datos, dict) or datos.get("blockhost") != "personalizacion" or datos.get("version") not in (1, 2) or not set(datos) <= CLAVES:
        raise ValueError("Eso no es una personalización de BlockHost.")
    if "imagen" in datos and not (isinstance(datos["imagen"], str) and IMAGEN_OK.match(datos["imagen"])):
        raise ValueError("Eso no es una personalización de BlockHost.")
    texto = json.dumps(datos, ensure_ascii=False, indent=1)
    if len(texto.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Tu personalización es muy grande para guardarla. Quita la imagen de fondo y prueba otra vez.")
    carpeta = carpeta or carpeta_descargas()
    base = f"BlockHost-personalizacion-{datetime.now():%Y-%m-%d}"
    for i in range(1, 1000):
        ruta = os.path.join(carpeta, base + (f" ({i})" if i > 1 else "") + ".json")
        try:
            with open(ruta, "x", encoding="utf-8") as f:
                f.write(texto)
        except FileExistsError:
            continue
        anotar("personalizacion guardada en un archivo")
        return {"ruta": ruta, "archivo": os.path.basename(ruta)}
    raise RuntimeError("Ya hay muchos archivos de personalización en tu carpeta de Descargas. Borra los viejos.")
