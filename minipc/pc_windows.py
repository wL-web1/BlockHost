#!/usr/bin/env python3
"""BlockDeck en Windows - los programas de esta PC: verlos, cerrarlos, pausarlos y darles mas o menos turno."""
import os
import re
import socket
import time

import psutil

from foto_windows import foto

# cerrarlos apaga o rompe Windows
DE_WINDOWS = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
              "services.exe", "lsass.exe", "lsaiso.exe", "svchost.exe", "dwm.exe", "fontdrvhost.exe"}
ESTADOS = {"running": ("R", "Activo"), "stopped": ("T", "Pausado")}
_MB = 1048576
_ANTES = {}          # pid -> (segundos de CPU, leido, escrito, cuando) de la vez anterior


def _turno(clase):
    """La prioridad de Windows en los numeros de Linux: menos es mas turno."""
    p = psutil
    return {p.IDLE_PRIORITY_CLASS: 19, p.BELOW_NORMAL_PRIORITY_CLASS: 10, p.NORMAL_PRIORITY_CLASS: 0, p.ABOVE_NORMAL_PRIORITY_CLASS: -5,
            p.HIGH_PRIORITY_CLASS: -10, p.REALTIME_PRIORITY_CLASS: -20}.get(clase, 0)


DE_UNO = ["pid", "name", "username", "nice", "create_time", "cmdline"]
DE_LA_FOTO = ["ppid", "status", "cpu_times", "memory_info", "num_threads", "io_counters", "num_handles"]


def _leer(p, todos):
    try:
        d = p.as_dict(DE_UNO + ([] if p.pid in todos else DE_LA_FOTO), ad_value=None)
    except psutil.NoSuchProcess:          # se cerro mientras se miraba
        return None
    return {**d, **todos.get(p.pid, {})} if d["name"] else None


def _leer_todos():
    todos = foto()
    return [d for d in (_leer(p, todos) for p in psutil.process_iter()) if d]


def _cuenta(d, ahora):
    cpu, io = d["cpu_times"], d["io_counters"]
    return (cpu.user + cpu.system if cpu else 0, io.read_bytes if io else None, io.write_bytes if io else None, ahora)


def _ficha(d, ahora, nucleos, total):
    actual, antes = _cuenta(d, ahora), _ANTES.get(d["pid"])
    seg = ahora - antes[3] if antes else 0
    por_seg = lambda i: round((actual[i] - antes[i]) / seg / 1024, 1) if seg and actual[i] is not None and antes[i] is not None else None
    ram = d["memory_info"].rss / _MB if d["memory_info"] else 0
    letra, texto = ESTADOS.get(d["status"], ("S", "En espera"))
    usuario = (d["username"] or "Windows").split("\\")[-1]
    return {"pid": d["pid"], "ppid": d["ppid"] or 0, "nombre": re.sub(r"\.exe$", "", d["name"], flags=re.I), "usuario": usuario, "estado": letra, "estado_txt": texto,
            "cpu_pct": round(max(0.0, 100 * (actual[0] - antes[0]) / seg / nucleos), 2) if seg else 0.0, "cpu_tiempo_s": round(actual[0], 1),
            "ram_mb": round(ram, 1), "ram_pct": round(100 * ram / total, 2), "pss_mb": None, "swap_mb": 0,
            "virtual_mb": round(d["memory_info"].vms / _MB, 1) if d["memory_info"] else 0, "hilos": d["num_threads"] or 0, "nice": _turno(d["nice"]),
            "lectura_kbs": por_seg(1), "escritura_kbs": por_seg(2), "archivos_abiertos": d["num_handles"],
            "activo_s": round(time.time() - d["create_time"]) if d["create_time"] else 0, "kernel": d["pid"] in (0, 4),
            "cmd": " ".join(d["cmdline"] or [d["name"]])[:500]}, actual


def lista_procesos(memoria, intervalo=0.5):
    """Lo mismo que `novamc.py --procesos` en Linux. El uso de CPU es desde la vez anterior."""
    global _ANTES
    if not _ANTES or time.monotonic() - min(a[3] for a in _ANTES.values()) > 60:
        _ANTES = {d["pid"]: _cuenta(d, time.monotonic()) for d in _leer_todos()}
        psutil.cpu_percent(percpu=True)
        time.sleep(intervalo)
    nucleos = psutil.cpu_percent(percpu=True)
    fichas = [_ficha(d, time.monotonic(), len(nucleos) or 1, memoria["total_mb"] or 1) for d in _leer_todos() if d["pid"]]
    _ANTES = {f["pid"]: actual for f, actual in fichas}
    lista = [f for f, _ in fichas]
    hijos = {}
    for f in lista:
        hijos[f["ppid"]] = hijos.get(f["ppid"], 0) + 1
    lista = sorted(({**f, "hijos": hijos.get(f["pid"], 0)} for f in lista), key=lambda f: (f["cpu_pct"], f["ram_mb"]), reverse=True)
    return {"cpu_total_pct": round(sum(nucleos) / (len(nucleos) or 1), 1), "nucleos": nucleos, "carga": [], "memoria": memoria, "procesos": lista,
            "total_hilos": sum(f["hilos"] for f in lista)}


def _procesos(pids):
    """Los que se pueden tocar; ValueError si uno es de Windows o es BlockDeck."""
    res = []
    propios = {os.getpid(), os.getppid()}
    for pid in pids:
        try:
            p = psutil.Process(pid)
            nombre = p.name()
        except psutil.Error:
            continue          # ya se cerro
        if pid in propios:
            raise ValueError("Ese programa es BlockDeck. Ciérralo desde su ventana.")
        if pid <= 4 or nombre.lower() in DE_WINDOWS:
            raise ValueError(f"{nombre} es parte de Windows y no se puede tocar.")
        res.append(p)
    return res


def _hacer(pids, que):
    for p in _procesos(pids):
        try:
            que(p)
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied:
            raise ValueError(f"Windows no dejó tocar {p.name()}. Es de otro usuario o de Windows.") from None


def terminar(pids, senal, winsrv):
    """15 cerrar, 9 a la fuerza, 19 pausar, 18 seguir. El servidor se cierra guardando el mundo."""
    servidor = winsrv.proceso()
    suyo = getattr(servidor, "pid", None)
    if senal == 15 and suyo in pids:
        winsrv.detener()
        pids = [p for p in pids if p != suyo]
    _hacer(pids, {15: lambda p: p.terminate(), 9: lambda p: p.kill(), 19: lambda p: p.suspend(), 18: lambda p: p.resume()}[senal])


def prioridad(pids, valor):
    clase = psutil.BELOW_NORMAL_PRIORITY_CLASS if valor > 0 else psutil.ABOVE_NORMAL_PRIORITY_CLASS if valor < 0 else psutil.NORMAL_PRIORITY_CLASS
    _hacer(pids, lambda p: p.nice(clase))


# ---------------------------------------------------------------- resumen para Inicio y Rendimiento
def _procesador():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return " ".join(winreg.QueryValueEx(k, "ProcessorNameString")[0].split())
    except OSError:
        return ""


def _duracion(s):
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return f"{d}d {h}h" if d else f"{h}h {m}m" if h else f"{m}m"


def ips():
    return [a.address for n, lista in psutil.net_if_addrs().items() for a in lista
            if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254."))]


def resumen(winsrv, usada_mb):
    """{sistema, red, procesos} con la forma que da Linux."""
    p, java = winsrv.proceso(), []
    if p and p is not True:
        try:
            orden = " ".join(p.cmdline())
            opcion = lambda n: (re.search(rf"-X{n}(\S+)", orden) or [None, None])[1]
            java = [{"pid": p.pid, "es": "minecraft", "rss_mb": round(p.memory_info().rss / _MB, 1), "xmx": opcion("mx"), "xms": opcion("ms"), "hilos": p.num_threads()}]
        except psutil.Error:
            pass
    de_java = sum(j["rss_mb"] for j in java)
    prendida = int(time.time() - psutil.boot_time())
    return {"sistema": {"cpu_modelo": _procesador(), "uptime_s": prendida, "uptime": _duracion(prendida)},
            "red": {"ips": ips(), "puertos": {f"Minecraft ({winsrv._puerto_juego()})": bool(p) and winsrv.puerto_abierto(espera=0.5)}},
            "procesos": {"java": java, "java_rss_mb": de_java, "sistema_rss_mb": round(max(0, usada_mb - de_java), 1), "top": [], "cantidad": len(psutil.pids())}}
