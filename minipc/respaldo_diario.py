#!/usr/bin/env python3
"""BlockHost - a que hora se hace el respaldo diario en Linux (systemd). En Windows lo hace winsrv.py.

  respaldo_diario.py ver [SERVICIO]                    {"respaldo_diario": true, "hora_respaldo": "04:00"}
  respaldo_diario.py poner USUARIO HH:MM [SERVICIO]    (root) lo programa y lo activa
  respaldo_diario.py quitar [SERVICIO]                 (root) lo desactiva

SERVICIO es el del servidor; si falta, minecraft.

El respaldo lo corre USUARIO, nunca root. raiz_agente.py usa una copia de este archivo que solo root puede cambiar.
"""
import json
import os
import re
import subprocess
import sys

SYSTEMD = "/etc/systemd/system"
MINECRAFT = "minecraft"
RE_SERVICIO = re.compile(r"minecraft(?:-([a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?))?")
HORA_NORMAL = "04:00"
RE_HORA = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
RE_USUARIO = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
RE_CASA = re.compile(r"/[A-Za-z0-9._/-]{1,200}")


def _ident(servicio):
    """"minecraft" -> "";  "minecraft-amigos" -> "amigos"."""
    m = RE_SERVICIO.fullmatch(servicio)
    if not m:
        raise ValueError("Ese servidor no es válido.")
    return m.group(1) or ""


def unidades(servicio=MINECRAFT):
    """-> (la que respalda, su reloj)"""
    base = "novamc-respaldo" + ("-" + _ident(servicio) if _ident(servicio) else "")
    return base + ".service", base + ".timer"


def programado(systemd=SYSTEMD, servicio=MINECRAFT):
    return os.path.isfile(os.path.join(systemd, unidades(servicio)[1]))


def estado(systemd=SYSTEMD, servicio=MINECRAFT):
    reloj = unidades(servicio)[1]
    try:
        with open(os.path.join(systemd, reloj), encoding="utf-8") as f:
            m = re.search(r"^OnCalendar=.*?(\d\d:\d\d)(?::\d\d)?\s*$", f.read(), re.M)
    except OSError:
        m = None
    return {"respaldo_diario": os.path.lexists(os.path.join(systemd, "timers.target.wants", reloj)), "hora_respaldo": m.group(1) if m else HORA_NORMAL}


def _escribir(ruta, texto):
    with open(ruta + ".nuevo", "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(ruta + ".nuevo", 0o644)
    os.replace(ruta + ".nuevo", ruta)


def _systemctl(*args):
    return subprocess.run(["systemctl", *args], capture_output=True, encoding="utf-8", errors="replace").returncode


def poner(usuario, casa, hora, systemd=SYSTEMD, systemctl=_systemctl, servicio=MINECRAFT):
    """-> "" si quedo programado, o que fallo."""
    if not (RE_USUARIO.fullmatch(usuario) and RE_CASA.fullmatch(casa)) or usuario == "root":
        return "BlockHost no puede usar ese nombre de usuario de Linux."
    if not RE_HORA.fullmatch(hora):
        return "Esa hora no es válida. Escríbela así: 04:00."
    unidad, reloj = unidades(servicio)
    de_quien = f"Environment=BLOCKHOST_SERVIDOR={_ident(servicio)}\n" if _ident(servicio) else ""
    _escribir(os.path.join(systemd, unidad), f"[Unit]\nDescription=BlockHost - respaldo del mundo\nAfter={servicio}.service\n\n[Service]\nType=oneshot\n"
                                             f"User={usuario}\n{de_quien}ExecStart=/usr/bin/python3 {casa}/BlockHost/respaldo.py --diario\n")
    _escribir(os.path.join(systemd, reloj), f"[Unit]\nDescription=BlockHost - respaldo diario\n\n[Timer]\nOnCalendar=*-*-* {hora}:00\nPersistent=true\n\n"
                                            "[Install]\nWantedBy=timers.target\n")
    # restart: un reloj que ya corria seguiria con la hora de antes
    mal = systemctl("daemon-reload") or systemctl("enable", reloj) or systemctl("restart", reloj)
    return "No se pudo programar el respaldo diario. Prueba otra vez." if mal else ""


def quitar(systemctl=_systemctl, servicio=MINECRAFT):
    return "No se pudo quitar el respaldo diario. Prueba otra vez." if systemctl("disable", "--now", unidades(servicio)[1]) else ""


def main(args):
    servicio = MINECRAFT
    if len(args) == {"ver": 2, "quitar": 2, "poner": 4}.get(args[0] if args else ""):
        *args, servicio = args
        if not RE_SERVICIO.fullmatch(servicio):
            print("Ese servidor no es válido.")
            return 1
    if args == ["ver"]:
        print(json.dumps(estado(servicio=servicio)))
        return 0
    if len(args) == 3 and args[0] == "poner":
        import pwd
        try:
            error = poner(args[1], pwd.getpwnam(args[1]).pw_dir, args[2], servicio=servicio)
        except KeyError:
            error = "BlockHost no puede usar ese nombre de usuario de Linux."
    elif args == ["quitar"]:
        error = quitar(servicio=servicio)
    else:
        error = __doc__
    print(error or "Guardado.")
    return 1 if error else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
