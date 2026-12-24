"""Firma de las versiones de BlockDeck: solo se instala lo que firmo quien lo hace (ver build/firmar.py).

Cada Release trae BlockDeck-firmas.json: que archivos tiene la version y su huella, firmado con Ed25519. La llave secreta
no esta en GitHub: aunque alguien entrara ahi y cambiara los paquetes, la app no los instala.
Hay dos llaves para poder seguir publicando si se pierde una.
"""
import base64
import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ARCHIVO, PROYECTO = "BlockDeck-firmas.json", "BlockDeck"
LLAVES = (
    "8923d8c3afd9a3049d7678a6c4525047804d0455b335794dea69485c3e1daa13",
    "133cb8fe5dd1b5dde30ccc6ef8337679cb94036f7e47e1ab25459a57ec8685aa",
)
MAX_BYTES = 20000


class FirmaMala(ValueError):
    pass


def mensaje(version, huellas, proyecto=PROYECTO):
    """Lo que se firma: siempre los mismos bytes para la misma version y los mismos archivos."""
    return json.dumps({"proyecto": proyecto, "version": version, "archivos": huellas}, sort_keys=True, separators=(",", ":"))


def _firmado_por(texto, firma, llaves):
    for llave in llaves:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(llave)).verify(firma, texto.encode("utf-8"))
            return True
        except InvalidSignature:
            continue
    return False


def comprobar(datos, version, proyecto=PROYECTO):
    """{archivo: sha256} de `version` si la firma es buena; si no, FirmaMala."""
    try:
        if len(datos) > MAX_BYTES:
            raise ValueError
        d = json.loads(datos)
        texto, firma = d["mensaje"], base64.b64decode(d["firma"], validate=True)
        if not _firmado_por(texto, firma, LLAVES):
            raise ValueError
        m = json.loads(texto)
        huellas = m["archivos"]
        if m["proyecto"] != proyecto or m["version"] != version or not huellas:
            raise ValueError
        if not all(isinstance(n, str) and re.fullmatch(r"[0-9a-f]{64}", h) for n, h in huellas.items()):
            raise ValueError
        return huellas
    except (ValueError, KeyError, TypeError, AttributeError):
        raise FirmaMala("La versión nueva no tiene la firma de BlockDeck. No se instaló.") from None
