"""Ayudar desde otra casa por una red privada (Tailscale): nada queda abierto a internet.

BlockDeck no maneja esa red: solo pregunta al programa si esta lista, que direccion tiene esta PC y que otras hay.
Con el interruptor apagado, lo que llega por ahi se corta sin leerlo. No importa `servidor`: lo usa el agente.
"""
import ipaddress
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import pareo

ARCHIVO = "agente-privada.json"
RED = ipaddress.ip_network("100.64.0.0/10")
REVISAR_CADA_S = 15
MAX_EQUIPOS = 60
PAGINAS = {"bajar": "https://tailscale.com/download", "compartir": "https://login.tailscale.com/admin/machines"}
WINDOWS = sys.platform.startswith("win")


def programa():
    """Donde esta el programa, o None. En Windows no se busca en el PATH: ahi podria ponerlo cualquiera."""
    if WINDOWS:
        ruta = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe")
        return ruta if os.path.isfile(ruta) else None
    return shutil.which("tailscale", path="/usr/bin:/usr/local/bin:/usr/sbin:/snap/bin")


def _preguntar():
    ruta = programa()
    if not ruta:
        return None
    r = subprocess.run([ruta, "status", "--json"], capture_output=True, timeout=8, creationflags=0x08000000 if WINDOWS else 0)
    return json.loads(r.stdout.decode("utf-8", "replace"))


def _ip(equipo):
    """La IPv4 de un equipo de la red privada, o None."""
    for t in (equipo.get("TailscaleIPs") or []) if isinstance(equipo, dict) else []:
        try:
            ip = ipaddress.ip_address(t)
        except ValueError:
            continue
        if ip.version == 4 and ip in RED:
            return str(ip)
    return None


def leer(preguntar=_preguntar):
    """-> {"instalado", "conectado", "ip", "equipos": [ip de las otras PCs prendidas]}"""
    nada = {"instalado": True, "conectado": False, "ip": None, "equipos": []}
    try:
        d = preguntar()
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return nada
    if d is None:
        return {**nada, "instalado": False}
    ip = _ip(d.get("Self")) if isinstance(d, dict) and d.get("BackendState") == "Running" else None
    if not ip:
        return nada
    otros = d.get("Peer") if isinstance(d.get("Peer"), dict) else {}
    equipos = [_ip(x) for x in otros.values() if isinstance(x, dict) and x.get("Online")]
    return {"instalado": True, "conectado": True, "ip": ip, "equipos": [x for x in equipos if x][:MAX_EQUIPOS]}


def _en_red(texto):
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return False
    return (getattr(ip, "ipv4_mapped", None) or ip) in RED          # ::ffff:100.64.1.2 es la misma


class RedPrivada:
    """El interruptor "Desde otra casa" de esta PC, y si una conexion entro por la red privada."""

    def __init__(self, datos, leer=leer, ahora=time.monotonic):
        self._ruta = os.path.join(datos, ARCHIVO)
        self._leer, self._ahora = leer, ahora
        self._lock = threading.Lock()
        self._visto, self._cuando = None, None

    @property
    def activa(self):
        d = pareo._leer_json(self._ruta, None)
        return isinstance(d, dict) and d.get("activa") is True

    def poner(self, activa):
        pareo._guardar_json(self._ruta, {"version": 1, "activa": bool(activa)})

    def estado(self):
        with self._lock:
            if self._cuando is None or self._ahora() - self._cuando >= REVISAR_CADA_S:
                self._visto, self._cuando = self._leer(), self._ahora()
            return self._visto

    def es_de_ella(self, propia, remota):
        """True si la conexion llego a (o viene de) una direccion de la red privada, este prendido o no."""
        return _en_red(propia) or _en_red(remota)

    def atiende(self, propia, remota):
        """Solo con el interruptor prendido, a la direccion que el programa dice que es la de esta PC."""
        return self.activa and _en_red(remota) and propia == self.estado()["ip"]


def para_ver(red):
    """Lo que sale en la pantalla: las direcciones de las otras PCs no salen."""
    e = red.estado()
    return {"activa": red.activa, "instalado": e["instalado"], "conectado": e["conectado"], "otras": len(e["equipos"])}
