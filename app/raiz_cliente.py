"""Traduce los comandos de root que manda servidor.py a ordenes del ayudante de root del agente (Linux).

No importa servidor. Todo lo que no este en la tabla se rechaza con un aviso: se hace en la PC del servidor.
"""
import re
import shlex

AYUDANTE = "/usr/local/lib/blockhost/raiz_agente.py"
PYTHON = "/usr/bin/python3"
NO_REMOTO = "Esto no se puede hacer desde otra PC. Hazlo en la PC del servidor."

PIDE_PW = "Escribe la contraseña de Linux para hacer esto."
PW_MALA = "La contraseña no es correcta."
# solo las lineas del propio sudo (con LC_ALL=C): un "try again" de apt o curl no es una contrasena mala
PW_MALA_SUDO = re.compile(r"^(?:Sorry, try again\.?|sudo: (?:\d+ incorrect password attempts?|no password was provided"
                          r"|a password is required))\s*$", re.M)

_PREVIO = re.compile(r"^systemctl reset-failed (\S+) 2>/dev/null; (.*)$", re.S)
_SCRIPT = r"/home/[a-z_][a-z0-9_-]{0,31}/BlockHost/"


def _desenvolver(comando):
    """`sh -c '...'` -> lo de adentro, sin el `reset-failed` previo (el ayudante ya lo hace al prender)."""
    t = shlex.split(comando)
    if t[:2] == ["sh", "-c"] and len(t) == 3:
        m = _PREVIO.match(t[2])
        return shlex.split(m.group(2) if m else t[2])
    return t


def traducir(comando):
    """Lista de ordenes (cada una es la lista de argumentos del ayudante), o None si no se puede."""
    try:
        t = _desenvolver(comando)
    except ValueError:
        return None
    if not t:
        return None
    if t[0] == "systemctl":
        if len(t) == 3 and t[1] in ("start", "stop", "restart", "reset-failed"):
            return [["servicio", t[1], t[2]]]
        if len(t) == 4 and t[1] in ("enable", "disable") and t[2] == "--now":
            return [["servicio", t[1], t[3]]]
        return None
    if t[0] == "journalctl" and len(t) == 8 and t[1] == "-u" and t[3] == "-n" and t[5:] == ["--no-pager", "-o", "cat"]:
        return [["registro", t[2], t[4]]]
    if t[0] == "kill" and len(t) >= 3 and re.fullmatch(r"-\d+", t[1]):
        return [["matar", p, t[1][1:]] for p in t[2:]]
    if t[0] == "renice" and len(t) >= 5 and t[1] == "-n" and t[3] == "-p":
        return [["prioridad", p, t[2]] for p in t[4:]]
    if t[0] == "systemd-run" and len(t) == 4 and t[1] == "--on-active=3" and t[2] == "/bin/systemctl" and t[3] in ("reboot", "poweroff"):
        return [["energia", t[3]]]
    if t[0] == "bash" and len(t) == 3 and re.fullmatch(_SCRIPT + "restaurar.sh", t[1]):
        return [["restaurar", t[2]]]
    if t[0] == "python3" and len(t) >= 3:
        if re.fullmatch(_SCRIPT + "memoria.py", t[1]) and t[2] in ("poner", "deshacer"):
            return [["memoria", *t[2:]]]
        if re.fullmatch(_SCRIPT + "respaldo_diario.py", t[1]):
            if t[2] == "poner" and len(t) in (5, 6):
                return [["respaldo", "poner", *t[4:]]]          # el usuario lo pone el ayudante: siempre es quien lo llama
            if t[2] == "quitar" and len(t) in (3, 4):
                return [["respaldo", *t[2:]]]
        reloj = re.fullmatch(_SCRIPT + "(horarios|entrada)_systemd.py", t[1])
        if reloj:
            if t[2] == "poner" and len(t) in (4, 5):
                return [[reloj.group(1), "poner", *t[4:]]]
            if t[2] == "quitar" and len(t) in (3, 4):
                return [[reloj.group(1), *t[2:]]]
        if re.fullmatch(_SCRIPT + "bedrock_puertos.py", t[1]) and len(t) == 4 and t[2] in ("abrir", "cerrar"):
            return [["bedrock", *t[2:]]]
    return None


def comando_sudo(orden):
    return "sudo -n " + " ".join(shlex.quote(x) for x in (PYTHON, "-I", AYUDANTE, *orden))
