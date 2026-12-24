#!/usr/bin/env python3
"""Memoria (RAM) del servidor de Minecraft.

  memoria.py ver [SERVICIO]                 RAM de la maquina, lo que usa Java ahora y lo recomendado (JSON)
  memoria.py poner XMS XMX [SERVICIO]       (root) cambia -Xms/-Xmx en el servicio (MB). Guarda copia.
  memoria.py deshacer [SERVICIO]            (root) vuelve a la copia anterior

SERVICIO es el del servidor; si falta, minecraft. Este archivo no importa nada de BlockDeck: root usa una copia suelta.
"""
import json
import os
import re
import shutil
import subprocess
import sys

SERVICIO = "minecraft"
SERVICIO_OK = re.compile(r"minecraft(?:-[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?)?")


def salir(d):
    print(json.dumps(d))
    sys.exit(0)


def error(t):
    salir({"ok": False, "error": t})


def mb(texto):
    """'2G' / '2500M' / '2048m' -> MB"""
    m = re.fullmatch(r"(\d+)([gGmMkK]?)", texto or "")
    if not m:
        return None
    n, u = int(m.group(1)), m.group(2).lower()
    return n * 1024 if u == "g" else n // 1024 if u == "k" else n


def ram_total():
    with open("/proc/meminfo") as f:
        for l in f:
            if l.startswith("MemTotal:"):
                return int(l.split()[1]) // 1024
    return 0


def swap_total():
    with open("/proc/meminfo") as f:
        for l in f:
            if l.startswith("SwapTotal:"):
                return int(l.split()[1]) // 1024
    return 0


def archivos_servicio():
    """Archivos del servicio (principal + drop-ins) que tienen la linea ExecStart con java."""
    p = subprocess.run(["systemctl", "show", SERVICIO, "-p", "FragmentPath", "-p", "DropInPaths", "--value"],
                       capture_output=True, text=True).stdout.split()
    res = []
    for f in p:
        if os.path.isfile(f):
            with open(f) as h:
                if re.search(r"^\s*ExecStart=.*java", h.read(), re.M):
                    res.append(f)
    return res


def linea_java():
    for f in archivos_servicio():
        with open(f) as h:
            for l in h:
                if re.match(r"\s*ExecStart=.*java", l):
                    return f, l.strip()
    return None, None


def recomendado(total, otros, swap=0):
    """Lo que conviene darle a Minecraft: lo que queda tras Linux y los otros programas,
    menos lo que Java usa fuera del 'heap' (~20%). Redondeado a 256 MB."""
    sistema = 700 if swap >= 1000 else 900       # con zram/swap el sistema aguanta con menos
    rec = int((total - sistema - otros) / 1.2) // 256 * 256
    rec = max(1024, min(rec, 10240))             # mas de 10 GB no ayuda a un servidor pequeno
    maximo = max(1024, (total - 400 - otros) // 256 * 256)
    return rec, maximo


def otros_java():
    """Memoria maxima de otros programas Java (ej. ViaProxy para Bedrock)."""
    total = 0
    out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
    for l in out.splitlines():
        if "java" in l and "fabric-server-launch" not in l and "server.jar" not in l and "-Xmx" in l:
            m = re.search(r"-Xmx(\S+)", l)
            total += (mb(m.group(1)) or 0) + 120
    return total


def ver():
    f, l = linea_java()
    total, otros = ram_total(), otros_java()
    rec, maximo = recomendado(total, otros, swap_total())
    xmx = re.search(r"-Xmx(\S+)", l or "")
    xms = re.search(r"-Xms(\S+)", l or "")
    salir({"ok": True, "total_mb": total, "swap_mb": swap_total(), "otros_mb": otros,
           "xmx_mb": mb(xmx.group(1)) if xmx else None, "xms_mb": mb(xms.group(1)) if xms else None,
           "recomendado_mb": rec, "maximo_mb": maximo, "archivo": f,
           "hay_copia": bool(f and os.path.isfile(f + ".novamc-anterior"))})


def _copiar(de, a):
    """Queda entero o como estaba: con medio archivo de servicio el servidor no volveria a prender. (Va solo y es de root: no importa perfil.)"""
    shutil.copy2(de, a + ".nuevo")
    with open(a + ".nuevo", "r+b") as h:
        os.fsync(h.fileno())
    os.replace(a + ".nuevo", a)


def poner(xms, xmx):
    if os.geteuid() != 0:
        error("Falta permiso de administrador en la PC del servidor.")
    if not (xms.isdigit() and xmx.isdigit()):
        error("La RAM tiene que ser un número.")
    xms, xmx = int(xms), int(xmx)
    total = ram_total()
    if not (512 <= xmx <= total - 400 and 256 <= xms <= xmx):
        error(f"Esa RAM no sirve. Elige entre 512 y {total - 400} MB.")
    f, l = linea_java()
    if not f:
        error("No encontré cómo se prende Minecraft en esta PC, así que no cambié la RAM.")
    with open(f) as h:
        texto = h.read()

    def cambiar(m):
        linea = m.group(0)
        linea = re.sub(r"\s-Xmx\S+", "", linea)
        linea = re.sub(r"\s-Xms\S+", "", linea)
        return re.sub(r"(java\S*)", rf"\1 -Xms{xms}M -Xmx{xmx}M", linea, count=1)

    nuevo = re.sub(r"^\s*ExecStart=.*java.*$", cambiar, texto, count=1, flags=re.M)
    _copiar(f, f + ".novamc-anterior")
    # se cambia de una vez: con medio archivo de servicio el servidor no volveria a prender
    with open(f + ".nuevo", "w") as h:
        h.write(nuevo)
        h.flush()
        os.fsync(h.fileno())
    shutil.copymode(f, f + ".nuevo")
    os.replace(f + ".nuevo", f)
    subprocess.run(["systemctl", "daemon-reload"], check=False)
    salir({"ok": True, "mensaje": f"RAM de Minecraft: mínimo {xms} MB, máximo {xmx} MB."})


def deshacer():
    if os.geteuid() != 0:
        error("Falta permiso de administrador en la PC del servidor.")
    for f in archivos_servicio() + [f for f in subprocess.run(["systemctl", "show", SERVICIO, "-p", "FragmentPath", "--value"],
                                                              capture_output=True, text=True).stdout.split()]:
        if os.path.isfile(f + ".novamc-anterior"):
            _copiar(f + ".novamc-anterior", f)
            subprocess.run(["systemctl", "daemon-reload"], check=False)
            salir({"ok": True, "mensaje": "El servidor volvió a la RAM de antes."})
    error("No hay una RAM anterior a la que volver.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:]
    if len(a) == {"ver": 2, "deshacer": 2, "poner": 4}.get(a[0] if a else ""):
        SERVICIO = a.pop()
        if not SERVICIO_OK.fullmatch(SERVICIO):
            error("Ese servidor no es válido.")
    if a == ["ver"]:
        ver()
    elif len(a) == 3 and a[0] == "poner":
        poner(a[1], a[2])
    elif a == ["deshacer"]:
        deshacer()
    else:
        error(__doc__)
