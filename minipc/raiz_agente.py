#!/usr/bin/env python3
"""
BlockDeck - ayudante de root del agente (Linux).

Se instala en /usr/local/lib/blockhost/ (de root, que el usuario no puede cambiar) y es lo UNICO que el
agente puede correr con `sudo -n` sin contrasena. Acepta solo estas ordenes, las valida y nunca usa una shell:

  servicio ACCION UNIDAD       start|stop|restart|reset-failed|enable|disable  (minecraft, minecraft-ID, playit o viaproxy)
  servicio restart blockhost-agente   solo reiniciar el agente, sin esperar (nada mas con esa unidad)
  version                      imprime la version del ayudante
  registro UNIDAD LINEAS       journalctl de la unidad, 1..2000 lineas
  matar PID SENAL              15|9|19|18; solo procesos del usuario o de minecraft/playit/viaproxy
  prioridad PID NICE           -10..19; mismos procesos
  energia reboot|poweroff      en 3 segundos
  memoria poner XMS XMX [SERVICIO] | memoria deshacer [SERVICIO]
  respaldo poner HH:MM [SERVICIO] | respaldo quitar [SERVICIO]    a que hora se hace el respaldo diario (lo corre quien llamo con sudo)
  horarios poner [SERVICIO] | horarios quitar [SERVICIO]    mirar cada minuto los horarios de ese servidor (idem)
  entrada poner [SERVICIO] | entrada quitar [SERVICIO]      renovar cada media hora la entrada del router (idem)
  restaurar RUTA               /home/USUARIO/respaldos/novamc-....tar.gz (USUARIO = quien llamo con sudo), o el de otro
                               servidor suyo: /home/USUARIO/BlockHost/servidores/ID/respaldos/...

SERVICIO y ID son de un servidor de Minecraft (ver perfil.py). Root solo hace `systemctl stop/start` en restaurar; copiar y mover archivos lo hace el usuario
(el ayudante baja sus permisos), porque esas carpetas las controla el usuario.

Solo libreria estandar.
"""
import json
import os
import re
import subprocess
import sys
import threading

DIR_LIB = "/usr/local/lib/blockhost"
PYTHON = "/usr/bin/python3"
VERSION_AYUDANTE = 7
CARPETA = "minecraft-server"
ID = r"[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?"
RE_SERVICIO = re.compile("minecraft(?:-" + ID + ")?")
PUENTES = ("playit", "viaproxy")
UNIDAD_AGENTE = "blockhost-agente"
RE_CGROUP = re.compile(r"/system\.slice/(?:minecraft(?:-" + ID + r")?|playit|viaproxy)\.service(?:/.*)?")
RELOJES = {"horarios": "horarios_systemd.py", "entrada": "entrada_systemd.py"}
ACCIONES = ("start", "stop", "restart", "reset-failed", "enable", "disable")
SENALES = (15, 9, 19, 18)
RE_USUARIO = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
RE_RESPALDO = re.compile(r"/home/([a-z_][a-z0-9_-]{0,31})(?:/BlockHost/servidores/(" + ID + r"))?/respaldos/novamc-\d{4}-\d{2}-\d{2}_\d{4}\.tar\.gz")
RE_MUNDO = re.compile(r"^[A-Za-z0-9_ -]{1,64}$")
RE_HORA = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]\Z")
RE_BEDROCK = re.compile(r"19(?:13[2-9]|1[4-9][0-9])|255(?:6[5-9]|7[0-4])")      # los mismos que bedrock_puertos.py
RE_NUM = re.compile(r"^[0-9]{1,9}$")
RE_NICE = re.compile(r"^-?[0-9]{1,2}$")
LIMITE_S = 3600
CARPETAS_BIN = ("/usr/bin", "/bin", "/usr/sbin", "/sbin")
ENTORNO = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"}
MENSAJE_NO = "Orden no permitida."
MODO_USUARIO = "--como-usuario-restaurar"


class Rechazo(ValueError):
    pass


class Sistema:
    """Lo que se pregunta al sistema (se cambia en las pruebas)."""

    def uids_de(self, pid):
        """(real, efectivo, guardado) del proceso (lee /proc); None si no existe."""
        try:
            with open("/proc/%d/status" % pid, encoding="utf-8") as f:
                for linea in f:
                    if linea.startswith("Uid:"):
                        r, e, g = (int(x) for x in linea.split()[1:4])
                        return r, e, g
        except (OSError, ValueError):
            pass
        return None

    def cgroup_de(self, pid):
        try:
            with open("/proc/%d/cgroup" % pid, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def usuario(self, nombre):
        """(uid, gid, casa) o None."""
        try:
            import pwd
            p = pwd.getpwnam(nombre)
        except (ImportError, KeyError):
            return None
        return p.pw_uid, p.pw_gid, p.pw_dir


def ruta_bin(nombre):
    for c in CARPETAS_BIN:
        r = os.path.join(c, nombre)
        if os.path.isfile(r):
            return r
    raise Rechazo("A esta PC le falta el programa " + nombre)


def _entero(txt, patron, minimo, maximo, que):
    if not isinstance(txt, str) or not patron.match(txt) or not minimo <= int(txt) <= maximo:
        raise Rechazo("Ese número no es válido: " + que + ".")
    return int(txt)


def _quien_llama(env, sis):
    """(nombre, uid, gid, casa) del usuario que corrio sudo; nunca root."""
    u = env.get("SUDO_USER", "")
    info = sis.usuario(u) if RE_USUARIO.match(u) else None
    if not info or info[0] == 0:
        raise Rechazo("No se sabe qué usuario lo pide. Usa tu usuario normal, no root.")
    return (u, *info)


def _en_servicio_permitido(texto):
    """True si algun cgroup es exactamente /system.slice/<unidad>.service (o algo dentro de ella)."""
    for linea in texto.splitlines():
        if RE_CGROUP.fullmatch(linea.split(":", 2)[-1].strip()):
            return True
    return False


def _pid(txt, env, sis):
    """PID permitido: con los tres UID (real, efectivo y guardado) del usuario que llamo, o de un servicio de BlockDeck. Nunca el 1 ni procesos de root ajenos."""
    pid = _entero(txt, RE_NUM, 2, 4194304, "programa")
    uids = sis.uids_de(pid)
    if uids is None:
        raise Rechazo("Ese programa ya se cerró.")
    _, uid, _, _ = _quien_llama(env, sis)
    if set(uids) == {uid} or _en_servicio_permitido(sis.cgroup_de(pid)):
        return pid
    raise Rechazo("Ese programa no es tuyo ni de BlockDeck.")


def _unidad(txt):
    if txt not in PUENTES and not RE_SERVICIO.fullmatch(txt):
        raise Rechazo("Ese programa no se puede tocar desde aquí.")
    return txt


def _servicio(a):
    """Lo que sobra de la orden: el servicio de otro servidor, o nada."""
    if len(a) > 1 or a and not RE_SERVICIO.fullmatch(a[0]):
        raise Rechazo("Ese servidor no es válido.")
    return a


def construir(argv, env=None, sis=None):
    """Valida la orden y devuelve los pasos: [("texto", salida) | ("run", [argv], ignorar_error) | ("kill", pid, senal) | ("user", [argv], usuario)]."""
    env = os.environ if env is None else env
    sis = sis or Sistema()
    if not argv:
        raise Rechazo(MENSAJE_NO)
    verbo, a = argv[0], argv[1:]
    if verbo == "version" and not a:
        return [("texto", str(VERSION_AYUDANTE))]
    if verbo == "servicio" and len(a) == 2 and a[1] == UNIDAD_AGENTE:
        if a[0] != "restart":
            raise Rechazo("Eso no se puede hacer desde aquí.")
        return [("run", [ruta_bin("systemctl"), "--no-block", "restart", UNIDAD_AGENTE], False)]
    if verbo == "servicio" and len(a) == 2:
        if a[0] not in ACCIONES:
            raise Rechazo("Eso no se puede hacer desde aquí.")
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
        n = _entero(a[1], RE_NUM, 1, 2000, "cantidad de líneas")
        return [("run", [ruta_bin("journalctl"), "-u", u, "-n", str(n), "--no-pager", "-o", "cat"], False)]
    if verbo == "matar" and len(a) == 2:
        pid = _pid(a[0], env, sis)
        senal = _entero(a[1], RE_NUM, 1, 64, "señal")
        if senal not in SENALES:
            raise Rechazo("Eso no se puede hacer desde aquí.")
        return [("kill", pid, senal)]
    if verbo == "prioridad" and len(a) == 2:
        pid = _pid(a[0], env, sis)
        if not RE_NICE.match(a[1]) or not -10 <= int(a[1]) <= 19:
            raise Rechazo("Esa prioridad no existe. Elige otra de la lista.")
        return [("run", [ruta_bin("renice"), "-n", str(int(a[1])), "-p", str(pid)], False)]
    if verbo == "energia" and len(a) == 1 and a[0] in ("reboot", "poweroff"):
        return [("run", [ruta_bin("systemd-run"), "--on-active=3", ruta_bin("systemctl"), a[0]], False)]
    if verbo == "memoria":
        script = DIR_LIB + "/memoria.py"
        if a[:1] == ["deshacer"]:
            return [("run", [PYTHON, "-I", script, "deshacer", *_servicio(a[1:])], False)]
        if len(a) >= 3 and a[0] == "poner" and RE_NUM.match(a[1]) and RE_NUM.match(a[2]):
            return [("run", [PYTHON, "-I", script, "poner", str(int(a[1])), str(int(a[2])), *_servicio(a[3:])], False)]
        raise Rechazo("La RAM tiene que ser un número.")
    if verbo == "respaldo":
        script = DIR_LIB + "/respaldo_diario.py"
        if a[:1] == ["quitar"]:
            return [("run", [PYTHON, "-I", script, "quitar", *_servicio(a[1:])], False)]
        if len(a) >= 2 and a[0] == "poner" and RE_HORA.match(a[1]):
            return [("run", [PYTHON, "-I", script, "poner", _quien_llama(env, sis)[0], a[1], *_servicio(a[2:])], False)]
        raise Rechazo("Esa hora no es válida. Escríbela así: 04:00.")
    if verbo in RELOJES and a[:1] in (["poner"], ["quitar"]):
        quien = [_quien_llama(env, sis)[0]] if a[0] == "poner" else []
        return [("run", [PYTHON, "-I", DIR_LIB + "/" + RELOJES[verbo], a[0], *quien, *_servicio(a[1:])], False)]
    if verbo == "bedrock" and len(a) == 2 and a[0] in ("abrir", "cerrar") and RE_BEDROCK.fullmatch(a[1]):
        return [("run", [PYTHON, "-I", DIR_LIB + "/bedrock_puertos.py", *a], False)]
    if verbo == "restaurar" and len(a) == 1:
        m = RE_RESPALDO.fullmatch(a[0])
        nombre, uid, gid, casa = _quien_llama(env, sis)
        if not m or m.group(1) != nombre or not a[0].startswith(casa + "/"):
            raise Rechazo("Ese respaldo no es válido. Elige otro de la lista.")
        sc, servicio = ruta_bin("systemctl"), "minecraft-" + m.group(2) if m.group(2) else "minecraft"
        # root solo para y prende el servicio; lo demas lo hace el usuario
        return [("run", [sc, "stop", servicio], False),
                ("user", [PYTHON, "-I", DIR_LIB + "/raiz_agente.py", MODO_USUARIO, a[0]], nombre),
                ("run", [sc, "reset-failed", servicio], True),
                ("run", [sc, "start", servicio], "siempre")]
    raise Rechazo(MENSAJE_NO)


# ------------------------------------------------------------------ restaurar (corre COMO EL USUARIO)
MARCA = "@@AVANCE "              # la misma de avance.py, que aqui no se puede importar: este archivo va solo y es de root


def _decir(texto):
    print(texto, flush=True)          # sin flush, por un tubo llegaria todo al final


def _avance(paso, pct=None, salida=_decir):
    salida(MARCA + json.dumps({"paso": paso, "pct": pct, "pasos": ["revisar", "apagar", "sacar", "cambiar", "prender"]}))


class _Leido:
    """El respaldo abierto, que dice cada vez que se lee otro 1 %."""

    def __init__(self, f, salida):
        self.f, self.salida, self.total, self.dicho = f, salida, os.fstat(f.fileno()).st_size, None

    def read(self, n=-1):
        datos = self.f.read(n)
        pct = min(100, self.f.tell() * 100 // self.total) if self.total else None
        if pct != self.dicho:
            self.dicho = pct
            _avance("sacar", pct, self.salida)
        return datos

    def __getattr__(self, nombre):
        return getattr(self.f, nombre)


APARTADO = "-antes-de-restaurar-"          # como en respaldo.py: el mundo de antes se queda en la PC


def _candado_respaldo(casa):
    """El mismo candado que respaldo.py (~/BlockHost/respaldo.lock): nunca se restaura a mitad de un respaldo.
    Devuelve el archivo abierto (el candado dura mientras siga abierto), o None donde no hay flock."""
    try:
        import fcntl
    except ImportError:
        return None
    carpeta = os.path.join(casa, "BlockHost")
    os.makedirs(carpeta, exist_ok=True)
    fd = os.open(os.path.join(carpeta, "respaldo.lock"), os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise Rechazo("Ya se está haciendo un respaldo. Espera a que termine.")
    return fd


def _quitar_apartados_viejos(srv, nombres):
    """Quedan el mas nuevo y los de esta semana, como en respaldo.py."""
    import shutil
    import time
    limite = time.strftime("%Y%m%d-%H%M%S", time.localtime(time.time() - 7 * 86400))
    for nombre in nombres:
        viejos = sorted(n for n in os.listdir(srv) if n.startswith(nombre + APARTADO))[:-1]
        for n in viejos:
            ruta = os.path.join(srv, n)
            if n[len(nombre + APARTADO):] < limite and not os.path.islink(ruta):
                shutil.rmtree(ruta, ignore_errors=True)


def restaurar_como_usuario(archivo, casa, uid, fecha=None, salida=_decir):
    """Cambia el mundo por el del respaldo. Se llama con los permisos del usuario, nunca como root."""
    candado = _candado_respaldo(casa)
    try:
        _restaurar_como_usuario(archivo, casa, uid, fecha, salida)
    finally:
        if candado is not None:
            os.close(candado)


def _restaurar_como_usuario(archivo, casa, uid, fecha, salida):
    import shutil
    import tarfile
    import tempfile
    import time
    srv = os.path.join(casa, CARPETA)
    try:
        st = os.lstat(srv)
    except OSError:
        raise Rechazo("No se encontró la carpeta del servidor.")
    if os.path.islink(srv) or not os.path.isdir(srv) or st.st_uid != uid:
        raise Rechazo("La carpeta del servidor no es tuya o es un enlace. No se cambió nada.")
    mundo = "world"
    try:
        with open(os.path.join(srv, "server.properties"), encoding="utf-8", errors="replace") as f:
            for linea in f:
                if linea.startswith("level-name="):
                    mundo = linea.split("=", 1)[1].strip() or "world"
                    break
    except OSError:
        pass
    if not RE_MUNDO.match(mundo):
        raise Rechazo("El nombre del mundo no es válido.")
    if os.path.islink(archivo) or not os.path.isfile(archivo):
        raise Rechazo("Ese respaldo ya no está: " + archivo)
    nombres = [mundo, mundo + "_nether", mundo + "_the_end"]          # en Paper el Nether y el End van aparte
    if any(os.path.islink(os.path.join(srv, n)) for n in nombres):
        raise Rechazo("La carpeta del mundo es un enlace. No se cambió nada.")
    prefijos = [CARPETA + "/" + n for n in nombres]
    tmp = tempfile.mkdtemp(prefix=".restaurar-", dir=casa)
    try:
        salida("1/3 Revisando el respaldo...")
        with open(archivo, "rb") as f, tarfile.open(fileobj=_Leido(f, salida), mode="r:gz") as tf:
            for m in tf:                # de una pasada: todo va a la carpeta temporal, que se borra si algo no cuadra
                n = m.name.rstrip("/")
                if not any(n == p or n.startswith(p + "/") for p in prefijos):
                    continue
                if os.path.isabs(n) or ".." in n.split("/") or not (m.isreg() or m.isdir()):
                    raise Rechazo("El respaldo tiene archivos raros. No se cambió nada.")
                m.mode &= 0o777
                try:
                    tf.extract(m, tmp, filter="data")
                except TypeError:           # Python sin filtros de tar: ya revisamos cada miembro arriba
                    tf.extract(m, tmp)
        if not os.path.isfile(os.path.join(tmp, CARPETA, mundo, "level.dat")):
            raise Rechazo("El respaldo no tiene un mundo. No se cambió nada.")
        fecha = fecha or time.strftime("%Y%m%d-%H%M%S")
        _avance("cambiar", salida=salida)
        salida("2/3 Cambiando el mundo (el actual se guarda como %s-antes-de-restaurar-%s)..." % (mundo, fecha))
        hechos = []          # (destino, apartado o None): para volver a como estaba si algo falla
        try:
            for n in nombres:
                nuevo, destino = os.path.join(tmp, CARPETA, n), os.path.join(srv, n)
                if not os.path.isdir(nuevo):
                    continue          # ese respaldo no lo trae: se queda el que hay
                antes = destino + APARTADO + fecha if os.path.lexists(destino) else None
                if antes:
                    os.rename(destino, antes)
                hechos.append((destino, antes))
                os.rename(nuevo, destino)
        except OSError:
            for destino, antes in reversed(hechos):          # volver a como estaba
                if antes and os.path.lexists(antes):
                    if os.path.lexists(destino):
                        shutil.rmtree(destino, ignore_errors=True)
                    os.rename(antes, destino)
            raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    _quitar_apartados_viejos(srv, nombres)
    _avance("prender", salida=salida)          # eso lo hace root en cuanto esto termine
    salida("Mundo restaurado desde %s." % os.path.basename(archivo))


# ------------------------------------------------------------------ ejecutar
def _preparar_usuario(sis, nombre):
    uid, gid, casa = sis.usuario(nombre)
    try:
        grupos = os.getgrouplist(nombre, gid)
    except (AttributeError, OSError):
        grupos = [gid]
    return uid, gid, casa, grupos


def _correr(args, **kw):
    """-> (lo que dijo, codigo). Las lineas de avance salen en cuanto llegan."""
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", **kw) as p:
        reloj = threading.Timer(LIMITE_S, p.kill)
        reloj.start()
        dicho = []
        try:
            for linea in p.stdout:
                print(linea, end="", flush=True) if linea.startswith(MARCA) else dicho.append(linea)
        finally:
            reloj.cancel()
    return "".join(dicho), p.returncode


def ejecutar(pasos, sis=None):
    """Corre los pasos (sin shell, con entorno limpio y cwd=/). Devuelve (codigo, texto)."""
    sis = sis or Sistema()
    texto, codigo = [], 0
    for i, paso in enumerate(pasos):
        if paso[0] == "texto":
            texto.append(paso[1])
            continue
        if paso[0] == "kill":
            try:
                os.kill(paso[1], paso[2])
                codigo = 0
            except OSError as e:
                texto.append(str(e))
                codigo = 1
                break
            continue
        tipo, args, extra = paso
        kw = {}
        entorno = dict(ENTORNO)
        if tipo == "user":
            uid, gid, casa, grupos = _preparar_usuario(sis, extra)
            kw = {"user": uid, "group": gid, "extra_groups": grupos}
            entorno.update(HOME=casa, USER=extra, LOGNAME=extra)
        try:
            salida, rc = _correr(args, cwd="/", env=entorno, **kw)
        except OSError as e:
            salida, rc = str(e), 1
        if salida:
            texto.append(salida.rstrip("\n"))
        if extra is True and tipo == "run":
            continue                    # ignorar_error
        if extra == "siempre" and tipo == "run":
            codigo = codigo or rc       # corre aunque lo anterior fallo (volver a prender Minecraft)
            continue
        if rc:
            codigo = rc
            siguientes = [p for p in pasos[i + 1:] if p[0] == "run" and p[2] in (True, "siempre")]
            if siguientes:
                c2, t2 = ejecutar(siguientes, sis)
                if t2:
                    texto.append(t2)
            break
        codigo = 0
    return codigo, "\n".join(texto)


def main(argv):
    if argv[:1] == [MODO_USUARIO]:
        # solo lo llama el ayudante, ya con los permisos del usuario; con root se rechaza
        if len(argv) != 2 or not hasattr(os, "geteuid") or os.geteuid() == 0:
            print(MENSAJE_NO, file=sys.stderr)
            return 2
        try:
            if not RE_RESPALDO.fullmatch(argv[1]) or not argv[1].startswith(os.environ.get("HOME", "?") + "/"):
                raise Rechazo("Ese respaldo no es válido. Elige otro de la lista.")
            restaurar_como_usuario(argv[1], os.path.dirname(os.path.dirname(argv[1])), os.geteuid())
        except (Rechazo, OSError, ValueError) as e:
            print(str(e), file=sys.stderr)
            return 1
        return 0
    try:
        pasos = construir(argv)
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    if argv[0] == "restaurar":
        _avance("apagar")
    codigo, texto = ejecutar(pasos)
    if texto:
        print(texto)
    return codigo


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
