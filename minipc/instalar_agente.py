#!/usr/bin/env python3
"""
BlockHost - instala el agente (acceso desde otras PCs con codigo) como servicio en Linux, desde fuente.

Uso (como root, una vez):
  instalar_agente.py --instalar USUARIO RUTA       escribe la unidad, el sudoers y abre el firewall (ufw o firewalld)
                                                   RUTA = carpeta con servidor.py o el ejecutable BlockHost
  instalar_agente.py --quitar                      lo deshace todo
  (opcional) --raiz DIR  antepone DIR a las rutas del sistema (para pruebas)

Solo libreria estandar.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

NOMBRE = "blockhost-agente"
RUTA_UNIDAD = "/etc/systemd/system/blockhost-agente.service"
RUTA_SUDOERS = "/etc/sudoers.d/blockhost-agente"
PYTHON = "/usr/bin/python3"
SYSTEMCTL = "/usr/bin/systemctl"
DIR_LIB = "/usr/local/lib/blockhost"
AYUDANTE = DIR_LIB + "/raiz_agente.py"
COPIAS = ("raiz_agente.py", "memoria.py", "respaldo_diario.py", "horarios_systemd.py", "entrada_systemd.py", "bedrock_puertos.py")   # las unicas cosas que corre root
AQUI = os.path.dirname(os.path.abspath(__file__))
PUERTOS_TCP = "25590:25599"
PUERTO_UDP = "25591"
REDES_LAN = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
RED_PRIVADA, INTERFAZ_PRIVADA = "100.64.0.0/10", "tailscale0"          # Tailscale: con el interruptor apagado, el agente corta lo que llega por ahi
RE_USUARIO = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
# acepta espacios y letras de cualquier idioma; rechaza control (saltos de linea), comillas, \\, % y $ (systemd los interpreta) y ;
RE_RUTA = re.compile(r'^/[^\x00-\x1f\x7f"\\%$;]{1,255}\Z')
EJECUTABLES = ("BlockHost", "BlockHost.exe")


def es_ejecutable(ruta_app, raiz=""):
    """True si RUTA es el ejecutable del paquete y no una carpeta con servidor.py."""
    real = _ruta(raiz, ruta_app)
    if os.path.isdir(real):
        return False
    return os.path.isfile(real) or os.path.basename(ruta_app) in EJECUTABLES


def _inicio(ruta_app, ejecutable):
    if ejecutable:
        return f'"{ruta_app}" --agente'
    return f'{PYTHON} "{ruta_app}/servidor.py" --agente'


def unidad(usuario, ruta_app, ejecutable=False):
    return (
        "[Unit]\n"
        "Description=BlockHost agente (acceso desde otras PCs)\n"
        "After=network-online.target\n"
        "Wants=network-online.target\n"
        "\n"
        "[Service]\n"
        f"User={usuario}\n"
        f"ExecStart={_inicio(ruta_app, ejecutable)}\n"
        "Restart=always\n"
        "KillMode=process\n"
        "RestartSec=5\n"
        "PrivateTmp=yes\n"
        "\n"
        "[Install]\n"
        "WantedBy=multi-user.target\n"
    )


def sudoers(usuario):
    """Una sola regla: el ayudante de root (de root, que el usuario no puede cambiar) valida todo lo demas."""
    return f"{usuario} ALL=(root) NOPASSWD: {PYTHON} -I {AYUDANTE} *\n"


def reglas_ufw():
    """Argumentos de `ufw allow ...` (los mismos sirven con `ufw delete allow ...`)."""
    reglas = []
    for red in REDES_LAN:
        reglas.append(["from", red, "to", "any", "port", PUERTOS_TCP, "proto", "tcp"])
        reglas.append(["from", red, "to", "any", "port", PUERTO_UDP, "proto", "udp"])
    por_ella = ["in", "on", INTERFAZ_PRIVADA, "from", RED_PRIVADA, "to", "any", "port"]
    return [*reglas, [*por_ella, PUERTOS_TCP, "proto", "tcp"], [*por_ella, PUERTO_UDP, "proto", "udp"]]


def reglas_firewalld():
    """Reglas ricas permanentes (las mismas sirven con --remove-rich-rule)."""
    # esas direcciones las reparten tambien algunas companias de internet: para la red privada, la de llegada tiene que ser igual de ella
    origenes = [f'source address="{red}"' for red in REDES_LAN] + [f'source address="{RED_PRIVADA}" destination address="{RED_PRIVADA}"']
    return [f'rule family="ipv4" {de} port port="{puertos}" protocol="{proto}" accept'
            for de in origenes for puertos, proto in ((PUERTOS_TCP.replace(":", "-"), "tcp"), (PUERTO_UDP, "udp"))]


def ejecutar_real(*args, timeout=60):
    try:
        env = dict(os.environ, LC_ALL="C", LANG="C", LANGUAGE="")   # salida en ingles: "Status: active" aunque el Linux este en espanol
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)
    return r.returncode, (r.stdout + r.stderr).strip()


def visudo_real(ruta):
    rc, salida = ejecutar_real("visudo", "-cf", ruta, timeout=30)
    return rc == 0, salida


def _ruta(raiz, ruta):
    return os.path.join(raiz, ruta.lstrip("/")) if raiz else ruta


def _escribir(ruta, texto, modo):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(ruta), prefix=".bh-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, modo)
        os.replace(tmp, ruta)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


VIEJAS = ("restaurar.sh",)      # copias de versiones anteriores del instalador: se borran


def _quitar_copia(raiz, nombre):
    _quitar_archivo(_ruta(raiz, DIR_LIB + "/" + nombre))


def _quitar_archivo(ruta):
    try:
        os.chmod(ruta, 0o600)   # en Windows (pruebas) un archivo de solo lectura no se borra
        os.unlink(ruta)
    except OSError:
        pass


def _es_root():
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _uid(usuario):
    """uid del usuario en este sistema, o None si no se sabe."""
    try:
        import pwd
        return pwd.getpwnam(usuario).pw_uid
    except (ImportError, KeyError):
        return None


def _ufw_activo(ejecutar):
    rc, salida = ejecutar("ufw", "status")
    return rc == 0 and salida.lstrip().lower().startswith("status: active")


def _firewalld_activo(ejecutar):
    rc, salida = ejecutar("firewall-cmd", "--state")
    return rc == 0 and salida.strip().lower() == "running"


def _instalar_python(donde=shutil.which):
    """Mensaje para el usuario cuando falta python3, segun el gestor de paquetes de su Linux."""
    for gestor, orden in (("apt-get", "sudo apt install python3"), ("dnf", "sudo dnf install python3"),
                          ("pacman", "sudo pacman -S python"), ("zypper", "sudo zypper install python3")):
        if donde(gestor):
            return "Falta python3. Instálalo con: " + orden
    return "Falta python3. Instálalo con el gestor de paquetes de tu Linux."


def _copiar_root(origen, destino, modo, raiz):
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(origen, "rb") as f:
        datos = f.read().replace(b"\r\n", b"\n")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), prefix=".bh-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, modo)
        if not raiz:
            os.chown(tmp, 0, 0)
        _quitar_archivo(destino)
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _preparar_dir_lib(raiz):
    d = _ruta(raiz, DIR_LIB)
    os.makedirs(d, exist_ok=True)
    os.chmod(d, 0o755)
    if not raiz:
        os.chown(d, 0, 0)


def dir_seguro(ruta):
    """True si la carpeta es de root y nadie mas puede escribir en ella (ni grupo ni otros)."""
    try:
        st = os.stat(ruta)
    except OSError:
        return False
    return st.st_uid == 0 and not st.st_mode & 0o022


def _leer_previo(ruta):
    try:
        with open(ruta, "rb") as f:
            datos = f.read()
        return datos, os.stat(ruta).st_mode & 0o7777
    except OSError:
        return None


def _volver(ruta, previo):
    if previo is None:
        _quitar_archivo(ruta)
        return
    datos, modo = previo
    with open(ruta + ".bh-previo", "wb") as f:
        f.write(datos)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(ruta + ".bh-previo", modo)
    _quitar_archivo(ruta)
    os.replace(ruta + ".bh-previo", ruta)


def cmd_instalar(usuario, ruta_app, raiz="", ejecutar=ejecutar_real, validar_sudoers=visudo_real, origen=AQUI,
                 hay_python=None, donde=shutil.which):
    if not RE_USUARIO.match(usuario or ""):
        return {"ok": False, "error": "BlockHost no puede usar ese nombre de usuario de Linux."}
    if usuario == "root" or _uid(usuario) == 0:      # el agente nunca corre como root
        return {"ok": False, "error": "No uses el usuario root. Entra con tu usuario normal."}
    ruta_app = (ruta_app or "").rstrip("/")
    try:
        ruta_app.encode("utf-8")        # bytes invalidos en argv llegan como sustitutos: no se pueden escribir en la unidad
    except UnicodeError:
        return {"ok": False, "error": "BlockHost está en una carpeta con un nombre raro. Muévelo a otra."}
    if not RE_RUTA.match(ruta_app) or ".." in ruta_app.split("/"):
        return {"ok": False, "error": "BlockHost está en una carpeta con un nombre raro. Muévelo a otra."}
    if not raiz and not _es_root():
        return {"ok": False, "error": "Falta permiso de administrador. Escribe el comando con sudo."}
    if hay_python is None:
        hay_python = (lambda: os.path.exists(PYTHON)) if not raiz else (lambda: True)
    if not hay_python():
        return {"ok": False, "error": _instalar_python(donde)}
    if not raiz:
        for carpeta in ("/usr/local", "/usr/local/lib"):
            if not dir_seguro(carpeta):
                return {"ok": False, "error": f"{carpeta} no es segura: cualquiera puede escribir en ella."}
    real = not raiz or ejecutar is not ejecutar_real      # con raiz falsa y sin ejecutor propio no se toca systemd ni ufw
    lib = _ruta(raiz, DIR_LIB)
    destinos = [_ruta(raiz, DIR_LIB + "/" + n) for n in COPIAS] + [_ruta(raiz, RUTA_SUDOERS), _ruta(raiz, RUTA_UNIDAD)]
    previos = {d: _leer_previo(d) for d in destinos}      # para volver atras si algo falla a medias
    lib_existia = os.path.isdir(lib)
    deshacer = []
    estado = {"activo": False, "recargado": False, "firewall": "ninguno"}
    ejecutable = es_ejecutable(ruta_app, raiz)

    def fallar(mensaje):
        for f in reversed(deshacer):
            try:
                f()
            except Exception:
                pass
        for d, previo in previos.items():
            try:
                _volver(d, previo)
            except OSError:
                pass
        if not lib_existia:
            _rmdir(lib)
        if real and estado["recargado"]:        # ya con los archivos de antes en su sitio
            ejecutar(SYSTEMCTL, "daemon-reload")
            if estado["activo"]:
                ejecutar(SYSTEMCTL, "restart", NOMBRE + ".service")
        return {"ok": False, "error": mensaje}

    try:
        # 1) el ayudante y lo que corre root, en una carpeta de root
        _preparar_dir_lib(raiz)
        for nombre in VIEJAS:
            _quitar_copia(raiz, nombre)
        for nombre in COPIAS:
            _copiar_root(os.path.join(origen, nombre), _ruta(raiz, DIR_LIB + "/" + nombre), 0o755, raiz)
        # 2) sudoers: se valida en un archivo temporal antes de ponerlo donde sudo lo lee
        destino = _ruta(raiz, RUTA_SUDOERS)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), prefix=".bh-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(sudoers(usuario))
                f.flush()
                os.fsync(f.fileno())
            bien, salida = validar_sudoers(tmp)
            if not bien:
                return fallar("No se pudo dar el permiso de sudo: " + salida[:200])
            os.chmod(tmp, 0o440)
            _quitar_archivo(destino)    # en Windows (pruebas) no se puede reemplazar un archivo de solo lectura
            os.replace(tmp, destino)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        # 3) unidad
        _escribir(_ruta(raiz, RUTA_UNIDAD), unidad(usuario, ruta_app, ejecutable), 0o644)
        if not real:
            return {"ok": True, "firewall": "ninguno", "mensaje": "Listo: ya puedes entrar desde otras PCs."}
        # 4) firewall y servicio
        if _ufw_activo(ejecutar):
            for regla in reglas_ufw():
                rc, salida = ejecutar("ufw", "allow", *regla)
                if rc != 0:
                    return fallar("No se pudo abrir el puerto: " + salida[:200])
                if "skipping" not in salida.lower():      # si ya existia, no es nuestra: no se borra al deshacer
                    deshacer.append(lambda r=regla: ejecutar("ufw", "delete", "allow", *r))
            estado["firewall"] = "ufw"
        elif _firewalld_activo(ejecutar):
            deshacer.append(lambda: ejecutar("firewall-cmd", "--reload"))    # al deshacer corre despues de quitar las reglas
            for regla in reglas_firewalld():
                rc, salida = ejecutar("firewall-cmd", "--permanent", "--add-rich-rule=" + regla)
                if rc != 0:
                    return fallar("No se pudo abrir el puerto: " + salida[:200])
                if "already_enabled" not in salida.lower():     # si ya existia, no es nuestra: no se borra al deshacer
                    deshacer.append(lambda r=regla: ejecutar("firewall-cmd", "--permanent", "--remove-rich-rule=" + r))
            rc, salida = ejecutar("firewall-cmd", "--reload")
            if rc != 0:
                return fallar("No se pudo abrir el puerto: " + salida[:200])
            estado["firewall"] = "firewalld"
        rc, salida = ejecutar(SYSTEMCTL, "daemon-reload")
        if rc != 0:
            return fallar("No se pudo dejar lista esta PC: " + salida[:200])
        estado["recargado"] = True
        estado["activo"] = ejecutar(SYSTEMCTL, "is-active", NOMBRE + ".service")[0] == 0
        ya_activo = ejecutar(SYSTEMCTL, "is-enabled", NOMBRE + ".service")[0] == 0
        rc, salida = ejecutar(SYSTEMCTL, "enable", NOMBRE + ".service")
        if rc != 0:
            return fallar("No se pudo dejar lista esta PC: " + salida[:200])
        if not ya_activo:
            deshacer.append(lambda: ejecutar(SYSTEMCTL, "disable", "--now", NOMBRE + ".service"))
        rc, salida = ejecutar(SYSTEMCTL, "restart", NOMBRE + ".service")
        if rc != 0:
            return fallar("No se pudo dejar lista esta PC: " + salida[:200])
    except (OSError, UnicodeError) as e:
        return fallar("No se pudo dejar lista esta PC: " + str(e)[:200])
    return {"ok": True, "firewall": estado["firewall"], "mensaje": "Listo: ya puedes entrar desde otras PCs."}


def _rmdir(ruta):
    try:
        os.rmdir(ruta)
    except OSError:
        pass


def cmd_quitar(raiz="", ejecutar=ejecutar_real):
    if not raiz and not _es_root():
        return {"ok": False, "error": "Falta permiso de administrador. Escribe el comando con sudo."}
    real = not raiz or ejecutar is not ejecutar_real
    if real:
        ejecutar(SYSTEMCTL, "disable", "--now", NOMBRE + ".service")
    _quitar_archivo(_ruta(raiz, RUTA_UNIDAD))
    _quitar_archivo(_ruta(raiz, RUTA_SUDOERS))
    for nombre in COPIAS + VIEJAS:
        _quitar_copia(raiz, nombre)
    _rmdir(_ruta(raiz, DIR_LIB))     # solo si quedo vacia (el despertador puede haber dejado su propia copia)
    if real:
        ejecutar(SYSTEMCTL, "daemon-reload")
        if _ufw_activo(ejecutar):
            for regla in reglas_ufw():
                ejecutar("ufw", "delete", "allow", *regla)
        elif _firewalld_activo(ejecutar):
            for regla in reglas_firewalld():
                ejecutar("firewall-cmd", "--permanent", "--remove-rich-rule=" + regla)
            ejecutar("firewall-cmd", "--reload")
    return {"ok": True, "mensaje": "Listo: ya no se puede entrar desde otras PCs."}


def main(argv):
    raiz = ""
    if "--raiz" in argv:
        i = argv.index("--raiz")
        if i + 1 >= len(argv):
            argv = []
        else:
            raiz = argv[i + 1]
            argv = argv[:i] + argv[i + 2:]
    if len(argv) == 3 and argv[0] == "--instalar":
        r = cmd_instalar(argv[1], argv[2], raiz)
    elif argv == ["--quitar"]:
        r = cmd_quitar(raiz)
    else:
        r = {"ok": False, "error": "Uso: --instalar USUARIO RUTA_APP | --quitar [--raiz DIR]"}
    print(json.dumps(r))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
