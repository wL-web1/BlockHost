#!/usr/bin/env python3
"""BlockDeck - renueva la entrada del router en Linux (systemd), aunque BlockDeck este cerrado. En Windows lo hace winsrv.py.

  entrada_systemd.py poner USUARIO [SERVICIO]    (root) la renueva cada media hora
  entrada_systemd.py quitar [SERVICIO]           (root) deja de renovarla

SERVICIO es el del servidor; si falta, minecraft.

router.py lo corre USUARIO, nunca root. raiz_agente.py usa una copia de este archivo que solo root puede cambiar.
"""
import os
import sys

sys.dont_write_bytecode = True          # en la carpeta de root no se deja nada mas
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from respaldo_diario import MINECRAFT, RE_CASA, RE_SERVICIO, RE_USUARIO, SYSTEMD, _escribir, _ident, _systemctl  # noqa: E402

NO_SE_PUDO = "No se pudo programar la entrada. Prueba otra vez."


def unidades(servicio=MINECRAFT):
    """-> (la que la renueva, su reloj)"""
    base = "blockhost-entrada" + ("-" + _ident(servicio) if _ident(servicio) else "")
    return base + ".service", base + ".timer"


def poner(usuario, casa, systemd=SYSTEMD, systemctl=_systemctl, servicio=MINECRAFT):
    """-> "" si quedo programado, o que fallo."""
    if not (RE_USUARIO.fullmatch(usuario) and RE_CASA.fullmatch(casa)) or usuario == "root":
        return "BlockDeck no puede usar ese nombre de usuario de Linux."
    unidad, reloj = unidades(servicio)
    de_quien = f"Environment=BLOCKHOST_SERVIDOR={_ident(servicio)}\n" if _ident(servicio) else ""
    _escribir(os.path.join(systemd, unidad), f"[Unit]\nDescription=BlockDeck - entrada para los amigos\nAfter=network-online.target\n\n[Service]\nType=oneshot\n"
                                             f"User={usuario}\n{de_quien}ExecStart=/usr/bin/python3 {casa}/BlockHost/router.py renovar\n"
                                             "TimeoutStartSec=120\nLogLevelMax=notice\n")
    _escribir(os.path.join(systemd, reloj), "[Unit]\nDescription=BlockDeck - entrada para los amigos\n\n[Timer]\nOnActiveSec=1min\nOnBootSec=2min\n"
                                            "OnUnitActiveSec=30min\n\n[Install]\nWantedBy=timers.target\n")
    return NO_SE_PUDO if systemctl("daemon-reload") or systemctl("enable", reloj) or systemctl("restart", reloj) else ""


def quitar(systemctl=_systemctl, servicio=MINECRAFT):
    return NO_SE_PUDO if systemctl("disable", "--now", unidades(servicio)[1]) else ""


def main(args):
    servicio = MINECRAFT
    if len(args) == {"quitar": 2, "poner": 3}.get(args[0] if args else ""):
        *args, servicio = args
        if not RE_SERVICIO.fullmatch(servicio):
            print("Ese servidor no es válido.")
            return 1
    if len(args) == 2 and args[0] == "poner":
        import pwd
        try:
            error = poner(args[1], pwd.getpwnam(args[1]).pw_dir, servicio=servicio)
        except KeyError:
            error = "BlockDeck no puede usar ese nombre de usuario de Linux."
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
