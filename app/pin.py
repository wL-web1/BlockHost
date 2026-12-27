"""Bloqueo con PIN (opcional): nadie maneja el servidor desde esta PC sin escribirlo.

El PIN no se guarda: solo su huella lenta (scrypt). Los intentos fallidos se guardan, para que cerrar y abrir no los borre.
Protege de quien usa esta PC; quien puede borrar archivos de tu usuario tambien puede borrar pin.json.
"""
import hashlib
import hmac
import os
import re
import secrets
import threading
import time

from nucleo import DATOS, anotar, cargar, guardar

PIN_F = os.path.join(DATOS, "pin.json")
PIN_OK = re.compile(r"^[0-9]{4,8}$")
INTENTOS_LIBRES = 5
ESPERA_S, ESPERA_MAX_S = 60, 3600
RUTAS_SIN_PIN = {"/api/pin", "/api/ping", "/api/segundo_plano"}          # la ultima revisa ella misma que se puede sin el
_CANDADO = threading.Lock()


def _leer():
    d = cargar(PIN_F, None)
    return d if isinstance(d, dict) and isinstance(d.get("huella"), str) and isinstance(d.get("sal"), str) else None


_bloqueada = [_leer() is not None]        # al abrir la app, si hay PIN, hay que escribirlo


def _huella(pin, sal):
    return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(sal), n=2 ** 14, r=8, p=1).hex()


def bloqueada():
    return _bloqueada[0]


def estado_pin():
    return {"hay": _leer() is not None, "bloqueada": _bloqueada[0]}


def _comprobar(pin, ahora):
    """Lanza ValueError con una frase clara si el PIN no es; cuenta los fallos y hace esperar."""
    d = _leer()
    falta = int(d.get("espera", 0) - ahora)
    if 0 < falta <= ESPERA_MAX_S:         # si alguien movio el reloj hacia atras no se queda fuera para siempre
        raise ValueError(f"Demasiados intentos. Espera {falta // 60 + 1} min y prueba otra vez.")
    if isinstance(pin, str) and PIN_OK.match(pin) and hmac.compare_digest(_huella(pin, d["sal"]), d["huella"]):
        if d.get("fallos"):
            guardar(PIN_F, {**d, "fallos": 0, "espera": 0})
        return
    fallos = d.get("fallos", 0) + 1
    espera = min(ESPERA_MAX_S, ESPERA_S * 2 ** (fallos - INTENTOS_LIBRES)) if fallos >= INTENTOS_LIBRES else 0
    guardar(PIN_F, {**d, "fallos": fallos, "espera": ahora + espera if espera else 0})
    anotar(f"PIN equivocado ({fallos})")
    raise ValueError("Ese PIN no es. Prueba otra vez.")


def usar_pin(d, ahora=None):
    """op: abrir {pin} | bloquear | ver | poner {nuevo, pin si ya habia} | quitar {pin}. Devuelve el estado."""
    op, ahora = d.get("op"), time.time() if ahora is None else ahora
    with _CANDADO:
        hay = _leer() is not None
        if op == "ver":
            return estado_pin()
        if op == "bloquear":
            _bloqueada[0] = hay
        elif op == "abrir":
            if hay:
                _comprobar(d.get("pin"), ahora)
            _bloqueada[0] = False
        elif op == "poner":
            if not (isinstance(d.get("nuevo"), str) and PIN_OK.match(d["nuevo"])):
                raise ValueError("El PIN lleva de 4 a 8 números.")
            if hay:
                _comprobar(d.get("pin"), ahora)
            sal = secrets.token_hex(16)
            guardar(PIN_F, {"sal": sal, "huella": _huella(d["nuevo"], sal), "fallos": 0, "espera": 0})
            _bloqueada[0] = False
            anotar("PIN puesto")
        elif op == "quitar":
            if hay:
                _comprobar(d.get("pin"), ahora)
                os.remove(PIN_F)
                anotar("PIN quitado")
            _bloqueada[0] = False
        else:
            raise ValueError("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")
        return estado_pin()
