"""La red de casa: esta PC, buscar otras y prenderlas."""
import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor, wait

from nucleo import CONFIG
from sesiones import SESION


def _wol(macs, host):
    """Manda el 'paquete magico' a cada MAC (por broadcast general y al de la red de host). -> cuantos se enviaron."""
    enviados = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        partes = (host or "").split(".")
        destinos = ["255.255.255.255"] + ([".".join(partes[:3] + ["255"])] if len(partes) == 4 else [])
        for m in macs:
            paquete = b"\xff" * 6 + bytes.fromhex(m["mac"].replace(":", "")) * 16
            for d in destinos:
                for puerto in (9, 7):
                    try:
                        s.sendto(paquete, (d, puerto))
                        enviados += 1
                    except OSError:
                        pass
    return enviados


def red_casa():
    """Red local (x.y.z.0/24) de la IP con la que se entro al servidor (en modo local, la IP de este equipo).
    None si no es una IP de casa."""
    try:
        ip = ipaddress.IPv4Address((ip_local() if SESION.modo == "local" else CONFIG.get("host")) or "")
    except ValueError:
        return None
    return str(ipaddress.IPv4Network(f"{ip}/24", strict=False)) if ip.is_private and not ip.is_loopback else None


def ip_local():
    """IP de esta computadora en la red de casa (no se envia nada: solo se elige la ruta). None si no hay red."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


def _probar_ssh(ip, abiertos, nombres):
    """Mira si la IP tiene el puerto 22 abierto y, si lo tiene, busca su nombre (DNS inverso)."""
    try:
        with socket.create_connection((ip, 22), timeout=0.4):
            pass
    except OSError:
        return
    abiertos.add(ip)
    try:
        nombre = socket.gethostbyaddr(ip)[0]
        if re.fullmatch(r"[A-Za-z0-9.\-_]{1,100}", nombre):
            nombres[ip] = nombre
    except (OSError, UnicodeError):
        pass


def buscar_pcs(espera=3.5):
    """Busca en la red de casa (/24) equipos con SSH abierto. Lo que no conteste a tiempo se ignora."""
    propia = ip_local()
    try:
        ip = ipaddress.IPv4Address(propia or "")
    except ValueError:
        return []
    if not ip.is_private or ip.is_loopback or ip.is_link_local:
        return []
    abiertos, nombres = set(), {}
    pool = ThreadPoolExecutor(64)
    try:
        tareas = [pool.submit(_probar_ssh, str(h), abiertos, nombres)
                  for h in ipaddress.IPv4Network(f"{ip}/24", strict=False).hosts()]
        wait(tareas, timeout=espera)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return [{"ip": x, "nombre": nombres.get(x, ""), "propia": x == propia}
            for x in sorted(set(abiertos), key=ipaddress.IPv4Address)]
