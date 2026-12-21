#!/usr/bin/env python3
"""BlockHost - el reloj de los horarios en Linux (systemd). En Windows lo hace winsrv.py.

  horarios_systemd.py poner USUARIO [SERVICIO]    (root) mira los horarios cada minuto
  horarios_systemd.py quitar [SERVICIO]           (root) deja de mirarlos

SERVICIO es el del servidor; si falta, minecraft.

horarios.py lo corre USUARIO, nunca root: solo contesta un numero. Root no lee nada del usuario; segun el numero prende,
apaga o reinicia ese servicio y nada mas. raiz_agente.py usa una copia de este archivo que solo root puede cambiar.
"""
import os
import sys

sys.dont_write_bytecode = True          # en la carpeta de root no se deja nada mas
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from respaldo_diario import MINECRAFT, RE_CASA, RE_SERVICIO, RE_USUARIO, SYSTEMD, _escribir, _ident, _systemctl  # noqa: E402

# el despertador (servidor dormido) contesta en lugar de Minecraft: con esta bandera suelta el puerto y queda apagado de verdad
DESPERTADOR = "/run/blockhost-despertador"
USUARIO_MALO = "BlockHost no puede usar ese nombre de usuario de Linux."


def unidades(servicio=MINECRAFT):
    """-> (la que mira los horarios, su reloj)"""
    base = "blockhost-horarios" + ("-" + _ident(servicio) if _ident(servicio) else "")
    return base + ".service", base + ".timer"


def programado(systemd=SYSTEMD, servicio=MINECRAFT):
    return os.path.lexists(os.path.join(systemd, "timers.target.wants", unidades(servicio)[1]))


def _ordenes(servicio):
    """Lo unico que hace root. Los numeros son los de horarios.CODIGOS."""
    def arranca(que):
        return f"systemctl reset-failed {servicio}; systemctl --no-block {que} {servicio}"
    despertador = DESPERTADOR + ("-" + _ident(servicio) if _ident(servicio) else "")
    para = f"systemctl --no-block stop {servicio}; test -e {despertador}.json && touch {despertador}.soltar"
    return f"40) {arranca('start')};; 41) {para};; 42) {arranca('restart')};;"


def _unidad(usuario, casa, servicio):
    de_quien = f"Environment=BLOCKHOST_SERVIDOR={_ident(servicio)}\n" if _ident(servicio) else ""
    return (f"[Unit]\nDescription=BlockHost - horarios del servidor\n\n[Service]\nType=oneshot\nUser={usuario}\n{de_quien}"
            f"ExecStart=/usr/bin/python3 {casa}/BlockHost/horarios.py --paso\nSuccessExitStatus=40 41 42\n"
            f"ExecStopPost=+/bin/sh -c 'case \"$$EXIT_STATUS\" in {_ordenes(servicio)} esac'\nTimeoutStartSec=120\nLogLevelMax=notice\n")


def poner(usuario, casa, systemd=SYSTEMD, systemctl=_systemctl, servicio=MINECRAFT):
    """-> "" si quedo programado, o que fallo."""
    if not (RE_USUARIO.fullmatch(usuario) and RE_CASA.fullmatch(casa)) or usuario == "root":
        return USUARIO_MALO
    unidad, reloj = unidades(servicio)
    _escribir(os.path.join(systemd, unidad), _unidad(usuario, casa, servicio))
    _escribir(os.path.join(systemd, reloj), "[Unit]\nDescription=BlockHost - horarios del servidor\n\n[Timer]\nOnCalendar=*-*-* *:*:00\n"
                                            "AccuracySec=1s\n\n[Install]\nWantedBy=timers.target\n")
    mal = systemctl("daemon-reload") or systemctl("enable", reloj) or systemctl("restart", reloj)
    return "No se pudieron programar los horarios. Prueba otra vez." if mal else ""


def quitar(systemctl=_systemctl, servicio=MINECRAFT):
    return "No se pudieron quitar los horarios. Prueba otra vez." if systemctl("disable", "--now", unidades(servicio)[1]) else ""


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
            error = USUARIO_MALO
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
