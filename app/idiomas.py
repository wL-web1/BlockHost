"""Lo que BlockHost dice fuera de su pantalla (avisos de Discord y Windows, instalar y desinstalar), en cada idioma.

La pantalla la traduce web/idiomas.js. Esto sale de web/idiomas/<idioma>-fuera.json: con agregar ese archivo ya hay otro idioma.
"""
import glob
import json
import os

import nucleo

SI_NO_ESTA = "en"            # para quien no habla ninguno de los que hay


def _leer():
    textos = {}
    for ruta in sorted(glob.glob(os.path.join(nucleo.WEB, "idiomas", "*-fuera.json"))):
        with open(ruta, encoding="utf-8") as f:
            textos[os.path.basename(ruta).split("-")[0]] = json.load(f)
    return textos


FUERA = _leer()


def de(parte):
    """{idioma: {clave: texto}} de "avisos" o "instalado"."""
    return {idioma: textos[parte] for idioma, textos in FUERA.items()}


def conocido(idioma):
    """`idioma` ("pt", "pt_BR.UTF-8", "es-MX"...) si lo hay; si no, ingles."""
    corto = str(idioma).lower().replace("_", "-").split("-")[0].split(".")[0]
    return corto if corto in FUERA else SI_NO_ESTA


def de_la_pc():
    return conocido(os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "")
