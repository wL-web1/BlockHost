"""En que red esta esta PC. El control desde otras PCs solo funciona en las redes de la persona (su casa).

Una red se reconoce por la direccion MAC de su router: el nombre del wifi y la IP (192.168.1.x) se repiten en todos lados.
No importa `servidor`: lo usa el agente.
"""
import hashlib
import os
import re
import socket
import struct
import sys
import threading
import time

import pareo

ARCHIVO = "agente-redes.json"
REVISAR_CADA_S = 20
MAX_REDES = 20
SIN_MAC = "00:00:00:00:00:00"


def _routers_windows():
    import ctypes
    from ctypes import wintypes
    api = ctypes.WinDLL("iphlpapi")
    largo = wintypes.ULONG(0)
    api.GetIpForwardTable(None, ctypes.byref(largo), False)
    memoria = ctypes.create_string_buffer(largo.value + 4096)
    largo = wintypes.ULONG(len(memoria))
    if api.GetIpForwardTable(memoria, ctypes.byref(largo), False):
        return []
    cuantas = struct.unpack_from("<I", memoria, 0)[0]
    macs = []
    for i in range(cuantas):              # MIB_IPFORWARDROW: 14 numeros de 32 bits (destino, mascara, _, siguiente salto...)
        destino, mascara, _, salto = struct.unpack_from("<4I", memoria, 4 + i * 56)
        if destino or mascara or not salto:
            continue
        mac, n = ctypes.create_string_buffer(8), wintypes.ULONG(6)
        if api.SendARP(wintypes.DWORD(salto), 0, mac, ctypes.byref(n)) == 0 and n.value == 6:
            macs.append(mac.raw[:6].hex(":"))
    return macs


def _routers_linux(rutas="/proc/net/route", vecinos="/proc/net/arp", saludar=None):
    saltos = set()
    with open(rutas) as f:
        for linea in f.read().splitlines()[1:]:
            c = linea.split()
            if len(c) > 7 and c[1] == "00000000" and c[7] == "00000000" and c[2] != "00000000":
                saltos.add(socket.inet_ntoa(struct.pack("<I", int(c[2], 16))))
    macs = []
    for salto in saltos:
        for intento in range(2):
            with open(vecinos) as f:
                mac = next((c[3].lower() for c in map(str.split, f.read().splitlines()[1:]) if len(c) > 3 and c[0] == salto and c[3] != SIN_MAC), None)
            if mac:
                macs.append(mac)
                break
            if not intento:               # Linux olvida al router si no le habla: un paquete vacio lo hace preguntar
                (saludar or _saludar)(salto)
    return macs


def _saludar(ip):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(b"", (ip, 9))
    time.sleep(0.3)


def routers():
    """MAC de los routers por los que esta PC sale a internet. [] si no hay red o no se pudo saber."""
    try:
        macs = _routers_windows() if sys.platform.startswith("win") else _routers_linux()
    except (OSError, ValueError, AttributeError, struct.error):
        return []
    return sorted({m for m in macs if re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", m) and m != SIN_MAC})


def es_portatil():
    try:
        import psutil
        return psutil.sensors_battery() is not None
    except Exception:
        return False


class RedDeCasa:
    """Las redes de la persona. La primera vez, la red de ese momento es la suya (ahi activo el acceso).
    En una PC fija una red nueva es que cambiaron el router: se acepta sola, para no dejar a nadie afuera de su servidor."""

    def __init__(self, datos, leer=routers, portatil=es_portatil, anotar=None, ahora=time.monotonic):
        self._ruta = os.path.join(datos, ARCHIVO)
        self._leer, self._portatil, self._anotar, self._ahora = leer, portatil, anotar or (lambda t: None), ahora
        self._lock = threading.Lock()
        self._visto, self._cuando = None, None        # ultimos routers vistos y a que hora

    @staticmethod
    def _id(mac):
        return hashlib.sha256(("blockhost:" + mac).encode("ascii")).hexdigest()[:32]      # la MAC no se guarda

    def _redes(self):
        d = pareo._leer_json(self._ruta, None)
        redes = d.get("redes") if isinstance(d, dict) else None
        return [r for r in redes if isinstance(r, str)] if isinstance(redes, list) else None

    def _agregar(self, ids):
        redes = [r for r in self._redes() or [] if r not in ids] + ids
        pareo._guardar_json(self._ruta, {"version": 1, "redes": redes[-MAX_REDES:]})

    def _actual(self):
        if self._cuando is None or self._ahora() - self._cuando >= REVISAR_CADA_S:
            self._visto, self._cuando = [self._id(m) for m in self._leer()], self._ahora()
        return self._visto

    def en_casa(self):
        with self._lock:
            ids = self._actual()
            redes = self._redes()
            if redes and any(i in redes for i in ids):
                return True
            if not ids:                   # sin router a la vista no se sabe donde esta: una portatil se queda en pausa
                return not self._portatil()
            if redes is None or not self._portatil():
                self._agregar(ids)
                self._anotar("agente: esta red queda como red de casa")
                return True
            return False

    def es_mia(self):
        """La persona dice, en esta misma PC, que esta red tambien es suya. False si no se pudo reconocer la red."""
        with self._lock:
            self._cuando = None
            ids = self._actual()
            if not ids:
                return False
            self._agregar(ids)
        self._anotar("agente: la persona agrego esta red")
        return True
