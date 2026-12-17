#!/usr/bin/env python3
"""
BlockHost - ayudante de root del agente (Linux).

Se instala en /usr/local/lib/blockhost/ (de root, que el usuario no puede cambiar) y es lo UNICO que el
agente puede correr con `sudo -n` sin contrasena. Acepta solo estas ordenes, las valida y nunca usa una shell:

  servicio ACCION UNIDAD       start|stop|restart|reset-failed|enable|disable  (minecraft|playit|viaproxy|blockhost-despertador)
  registro UNIDAD LINEAS       journalctl de la unidad, 1..2000 lineas
  matar PID SENAL              15|9|19|18, no a root ni al PID 1
  prioridad PID NICE           -10..19, no a root ni al PID 1
  energia reboot|poweroff      en 3 segundos
  memoria poner XMS XMX | memoria deshacer
  despertador instalar USUARIO MINUTOS | despertador desinstalar
  restaurar RUTA               /home/USUARIO/respaldos/novamc-....tar.gz (USUARIO = quien llamo con sudo)

Solo libreria estandar.
"""
import os
import re
import subprocess
import sys

DIR_LIB = "/usr/local/lib/blockhost"
PYTHON = "/usr/bin/python3"
UNIDADES = ("minecraft", "playit", "viaproxy", "blockhost-despertador")
ACCIONES = ("start", "stop", "restart", "reset-failed", "enable", "disable")
SENALES = (15, 9, 19, 18)
RE_USUARIO = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
RE_RESPALDO = re.compile(r"^/home/([a-z_][a-z0-9_-]{0,31})/respaldos/novamc-\d{4}-\d{2}-\d{2}_\d{4}\.tar\.gz$")
RE_NUM = re.compile(r"^[0-9]{1,9}$")
RE_NICE = re.compile(r"^-?[0-9]{1,2}$")
CARPETAS_BIN = ("/usr/bin", "/bin", "/usr/sbin", "/sbin")
MENSAJE_NO = "Orden no permitida."


class Rechazo(ValueError):
    pass


def ruta_bin(nombre):
    for c in CARPETAS_BIN:
        r = os.path.join(c, nombre)
        if os.path.isfile(r):
            return r
    raise Rechazo("Falta el programa " + nombre)


def uid_de(pid):
    """Dueno del proceso (lee /proc); None si no existe."""
    try:
        with open("/proc/%d/status" % pid, encoding="utf-8") as f:
            for linea in f:
                if linea.startswith("Uid:"):
                    return int(linea.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def _entero(txt, patron, minimo, maximo, que):
    if not isinstance(txt, str) or not patron.match(txt) or not minimo <= int(txt) <= maximo:
        raise Rechazo(que + " no valido.")
    return int(txt)


def _pid(txt, uid=uid_de):
    pid = _entero(txt, RE_NUM, 2, 4194304, "PID")
    dueno = uid(pid)
    if dueno is None:
        raise Rechazo("No existe ese proceso.")
    if dueno == 0:
        raise Rechazo("No se tocan procesos de root.")
    return pid


def _unidad(txt):
    if txt not in UNIDADES:
        raise Rechazo("Servicio no permitido.")
    return txt


def _usuario_que_llama(env):
    u = env.get("SUDO_USER", "")
    if not RE_USUARIO.match(u):
        raise Rechazo("No se sabe quien llama.")
    return u


def construir(argv, env=None, uid=uid_de):
    """Valida la orden y devuelve los pasos: [("run", [argv], ignorar_error) | ("kill", pid, senal)]."""
    env = os.environ if env is None else env
    if not argv:
        raise Rechazo(MENSAJE_NO)
    verbo, a = argv[0], argv[1:]
    if verbo == "servicio" and len(a) == 2:
        if a[0] not in ACCIONES:
            raise Rechazo("Accion no permitida.")
        u = _unidad(a[1])
        sc = ruta_bin("systemctl")
        pasos = []
        if a[0] in ("start", "restart", "enable"):
            pasos.append(("run", [sc, "reset-failed", u], True))
        if a[0] in ("enable", "disable"):
            pasos.append(("run", [sc, a[0], "--now", u], False))
        else:
            pasos.append(("run", [sc, a[0], u], False))
        return pasos
    if verbo == "registro" and len(a) == 2:
        u = _unidad(a[0])
        n = _entero(a[1], RE_NUM, 1, 2000, "Cantidad de lineas")
        return [("run", [ruta_bin("journalctl"), "-u", u, "-n", str(n), "--no-pager", "-o", "cat"], False)]
    if verbo == "matar" and len(a) == 2:
        pid = _pid(a[0], uid)
        senal = _entero(a[1], RE_NUM, 1, 64, "Senal")
        if senal not in SENALES:
            raise Rechazo("Senal no permitida.")
        return [("kill", pid, senal)]
    if verbo == "prioridad" and len(a) == 2:
        pid = _pid(a[0], uid)
        if not RE_NICE.match(a[1]) or not -10 <= int(a[1]) <= 19:
            raise Rechazo("Prioridad no valida.")
        return [("run", [ruta_bin("renice"), "-n", str(int(a[1])), "-p", str(pid)], False)]
    if verbo == "energia" and len(a) == 1 and a[0] in ("reboot", "poweroff"):
        return [("run", [ruta_bin("systemd-run"), "--on-active=3", ruta_bin("systemctl"), a[0]], False)]
    if verbo == "memoria":
        script = DIR_LIB + "/memoria.py"
        if a == ["deshacer"]:
            return [("run", [PYTHON, script, "deshacer"], False)]
        if len(a) == 3 and a[0] == "poner" and RE_NUM.match(a[1]) and RE_NUM.match(a[2]):
            return [("run", [PYTHON, script, "poner", str(int(a[1])), str(int(a[2]))], False)]
        raise Rechazo("Memoria no valida.")
    if verbo == "despertador":
        script = DIR_LIB + "/despertador.py"
        if a == ["desinstalar"]:
            return [("run", [PYTHON, script, "--desinstalar"], False)]
        if len(a) == 3 and a[0] == "instalar":
            if a[1] != _usuario_que_llama(env):
                raise Rechazo("Usuario no permitido.")
            minutos = _entero(a[2], RE_NUM, 5, 240, "Minutos")
            return [("run", [PYTHON, script, "--instalar", a[1], str(minutos)], False)]
        raise Rechazo("Despertador no valido.")
    if verbo == "restaurar" and len(a) == 1:
        m = RE_RESPALDO.match(a[0])
        if not m or m.group(1) != _usuario_que_llama(env):
            raise Rechazo("Respaldo no permitido.")
        return [("run", [ruta_bin("bash"), DIR_LIB + "/restaurar.sh", a[0]], False)]
    raise Rechazo(MENSAJE_NO)


def ejecutar(pasos):
    """Corre los pasos (sin shell). Devuelve (codigo, texto)."""
    texto, codigo = [], 0
    for paso in pasos:
        if paso[0] == "kill":
            try:
                os.kill(paso[1], paso[2])
                codigo = 0
            except OSError as e:
                texto.append(str(e))
                codigo = 1
            continue
        _, args, ignorar = paso
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=3600, stdin=subprocess.DEVNULL)
            salida, rc = r.stdout + r.stderr, r.returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            salida, rc = str(e), 1
        if salida:
            texto.append(salida.rstrip("\n"))
        if ignorar:
            continue
        codigo = rc
        if rc:
            break
    return codigo, "\n".join(texto)


def main(argv):
    try:
        pasos = construir(argv)
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    codigo, texto = ejecutar(pasos)
    if texto:
        print(texto)
    return codigo


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
