#!/usr/bin/env python3
"""
BlockDeck - la consola interna de Minecraft (RCON) solo se puede usar desde la misma PC.

Minecraft abre RCON en todas las redes y no tiene un ajuste para evitarlo (solo Paper). Aqui se corta con el
firewall del sistema antes de que el servidor prenda: un drop-in de systemd que pone la regla cada vez.

Uso (root):
  rcon_local.py --proteger CARPETA [SERVICIO]    pone la proteccion y la aplica ya
  rcon_local.py --quitar [SERVICIO]

Solo libreria estandar, Python 3.8+.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perfil  # noqa: E402

SYSTEMD = "/etc/systemd/system"
ARCHIVO = "blockhost-rcon.conf"
PUERTO_DEFECTO = 25575
MINECRAFT = "minecraft"
RE_SERVICIO = re.compile(r"^(?:minecraft|mc)(?:-[a-z0-9_-]{1,32})?$")


def puerto_rcon(carpeta):
    try:
        with open(os.path.join(carpeta, "server.properties"), encoding="utf-8", errors="replace") as f:
            for linea in f:
                if linea.startswith("rcon.port="):
                    n = int(linea.split("=", 1)[1].strip())
                    return n if 0 < n < 65536 else PUERTO_DEFECTO
    except (OSError, ValueError):
        pass
    return PUERTO_DEFECTO


def regla(puerto):
    """Corta lo que llegue a RCON desde fuera de esta PC (IPv4 e IPv6). Se puede correr muchas veces."""
    r = "INPUT ! -i lo -p tcp --dport %d -j DROP" % puerto
    return "for t in iptables ip6tables; do $t -C %s 2>/dev/null || $t -I %s; done" % (r, r)


def dropin(puerto):
    # "+" = con permisos de administrador; "-" = si no hay iptables el servidor prende igual; $$ = un $ para sh
    return ("# BlockDeck: la consola interna (RCON) solo desde esta PC\n[Service]\n"
            "ExecStartPre=-+/bin/sh -c '%s'\n" % regla(puerto).replace("$", "$$"))


def _correr(orden):
    return subprocess.run(orden, capture_output=True, text=True, timeout=60).returncode


def proteger(carpeta, servicio=MINECRAFT, systemd=SYSTEMD, correr=_correr):
    """Escribe el drop-in y aplica la regla ya. True si la regla quedo puesta."""
    if not RE_SERVICIO.fullmatch(servicio):
        raise ValueError("Ese nombre de servidor no es válido.")
    puerto = puerto_rcon(carpeta)
    destino = os.path.join(systemd, servicio + ".service.d")
    os.makedirs(destino, exist_ok=True)
    perfil.escribir_texto(os.path.join(destino, ARCHIVO), dropin(puerto), 0o644)
    correr(["systemctl", "daemon-reload"])
    return correr(["/bin/sh", "-c", regla(puerto)]) == 0


def quitar(servicio=MINECRAFT, systemd=SYSTEMD, correr=_correr):
    if not RE_SERVICIO.fullmatch(servicio):
        raise ValueError("Ese nombre de servidor no es válido.")
    try:
        os.remove(os.path.join(systemd, servicio + ".service.d", ARCHIVO))
    except FileNotFoundError:
        pass
    correr(["systemctl", "daemon-reload"])


def main(args):
    try:
        if args[:1] == ["--proteger"] and len(args) in (2, 3):
            if proteger(args[1], *args[2:]):
                print("Listo: la consola interna solo se puede usar desde esta PC.")
                return 0
            print("No se pudo cerrar la consola a otras PCs: a esta le falta iptables.", file=sys.stderr)
            return 1
        if args[:1] == ["--quitar"] and len(args) in (1, 2):
            quitar(*args[1:])
            return 0
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
