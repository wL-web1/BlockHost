#!/usr/bin/env python3
"""
BlockHost - instala el agente (acceso desde otras PCs con codigo) como servicio en Linux, desde fuente.

Uso (como root, una vez):
  instalar_agente.py --instalar USUARIO RUTA_APP   escribe la unidad, el sudoers y abre el firewall (ufw)
  instalar_agente.py --quitar                      lo deshace todo
  (opcional) --raiz DIR  antepone DIR a las rutas del sistema (para pruebas)

Solo libreria estandar.
"""
import json
import os
import re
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
COPIAS = ("raiz_agente.py", "memoria.py", "despertador.py", "restaurar.sh")   # las unicas cosas que corre root
AQUI = os.path.dirname(os.path.abspath(__file__))
PUERTOS_TCP = "25590:25599"
PUERTO_UDP = "25591"
REDES_LAN = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
RE_USUARIO = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
RE_RUTA = re.compile(r"^/[A-Za-z0-9_./+-]{1,255}$")


def unidad(usuario, ruta_app):
    return (
        "[Unit]\n"
        "Description=BlockHost agente (acceso desde otras PCs)\n"
        "After=network-online.target\n"
        "Wants=network-online.target\n"
        "\n"
        "[Service]\n"
        f"User={usuario}\n"
        f"ExecStart={PYTHON} {ruta_app}/servidor.py --agente\n"
        "Restart=on-failure\n"
        "RestartSec=5\n"
        "PrivateTmp=yes\n"
        "\n"
        "[Install]\n"
        "WantedBy=multi-user.target\n"
    )


def sudoers(usuario):
    """Una sola regla: el ayudante de root (de root, que el usuario no puede cambiar) valida todo lo demas."""
    return f"{usuario} ALL=(root) NOPASSWD: {PYTHON} {AYUDANTE} *\n"


def reglas_ufw():
    """Argumentos de `ufw allow ...` (los mismos sirven con `ufw delete allow ...`)."""
    reglas = []
    for red in REDES_LAN:
        reglas.append(["from", red, "to", "any", "port", PUERTOS_TCP, "proto", "tcp"])
        reglas.append(["from", red, "to", "any", "port", PUERTO_UDP, "proto", "udp"])
    return reglas


def ejecutar_real(*args, timeout=60):
    try:
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=timeout)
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
        os.chmod(tmp, modo)
        os.replace(tmp, ruta)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


RUTA_DESPERTADOR = "/etc/systemd/system/blockhost-despertador.service"


def _quitar_copia(raiz, nombre):
    """Quita una copia de DIR_LIB; la del despertador se queda si su servicio esta instalado (la usa)."""
    if nombre == "despertador.py" and os.path.exists(_ruta(raiz, RUTA_DESPERTADOR)):
        return
    _quitar_archivo(_ruta(raiz, DIR_LIB + "/" + nombre))


def _quitar_archivo(ruta):
    try:
        os.chmod(ruta, 0o600)   # en Windows (pruebas) un archivo de solo lectura no se borra
        os.unlink(ruta)
    except OSError:
        pass


def _es_root():
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _ufw_activo(ejecutar):
    rc, salida = ejecutar("ufw", "status")
    return rc == 0 and salida.lstrip().lower().startswith("status: active")


def _copiar_root(origen, destino, modo, raiz):
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(origen, "rb") as f:
        datos = f.read().replace(b"\r\n", b"\n")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), prefix=".bh-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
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


def cmd_instalar(usuario, ruta_app, raiz="", ejecutar=ejecutar_real, validar_sudoers=visudo_real, origen=AQUI):
    if not RE_USUARIO.match(usuario or ""):
        return {"ok": False, "error": "Usuario invalido."}
    ruta_app = (ruta_app or "").rstrip("/")
    if not RE_RUTA.match(ruta_app) or ".." in ruta_app.split("/"):
        return {"ok": False, "error": "Ruta de la app invalida."}
    if not raiz and not _es_root():
        return {"ok": False, "error": "Hace falta root."}
    deshacer = []       # para volver atras si algo falla a medias (se corre al reves)

    def fallar(mensaje):
        for f in reversed(deshacer):
            try:
                f()
            except Exception:
                pass
        return {"ok": False, "error": mensaje}

    try:
        # 1) el ayudante y lo que corre root, en una carpeta de root
        existia = os.path.isdir(_ruta(raiz, DIR_LIB))
        if not existia:
            deshacer.append(lambda: _rmdir(_ruta(raiz, DIR_LIB)))     # (al reves: va despues de borrar los archivos)
        _preparar_dir_lib(raiz)
        for nombre in COPIAS:
            deshacer.append(lambda n=nombre: _quitar_copia(raiz, n))
            _copiar_root(os.path.join(origen, nombre), _ruta(raiz, DIR_LIB + "/" + nombre), 0o755, raiz)
        # 2) sudoers: se valida en un archivo temporal antes de ponerlo donde sudo lo lee
        destino = _ruta(raiz, RUTA_SUDOERS)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), prefix=".bh-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(sudoers(usuario))
            bien, salida = validar_sudoers(tmp)
            if not bien:
                return fallar("El permiso de sudo no es valido: " + salida[:200])
            os.chmod(tmp, 0o440)
            _quitar_archivo(destino)    # en Windows (pruebas) no se puede reemplazar un archivo de solo lectura
            os.replace(tmp, destino)
            deshacer.append(lambda: _quitar_archivo(destino))
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        # 3) unidad
        _escribir(_ruta(raiz, RUTA_UNIDAD), unidad(usuario, ruta_app), 0o644)
        deshacer.append(lambda: _quitar_archivo(_ruta(raiz, RUTA_UNIDAD)))
        if raiz and ejecutar is ejecutar_real:      # prueba con raiz falsa: no tocar systemd ni ufw
            return {"ok": True, "mensaje": "Agente instalado."}
        # 4) firewall y servicio
        if _ufw_activo(ejecutar):
            for regla in reglas_ufw():
                rc, salida = ejecutar("ufw", "allow", *regla)
                if rc != 0:
                    return fallar("No se pudo abrir el firewall: " + salida[:200])
                deshacer.append(lambda r=regla: ejecutar("ufw", "delete", "allow", *r))
        ejecutar(SYSTEMCTL, "daemon-reload")
        deshacer.append(lambda: ejecutar(SYSTEMCTL, "daemon-reload"))
        rc, salida = ejecutar(SYSTEMCTL, "enable", NOMBRE + ".service")
        if rc != 0:
            return fallar("No se pudo habilitar: " + salida[:200])
        deshacer.append(lambda: ejecutar(SYSTEMCTL, "disable", "--now", NOMBRE + ".service"))
        rc, salida = ejecutar(SYSTEMCTL, "restart", NOMBRE + ".service")
        if rc != 0:
            return fallar("No se pudo iniciar: " + salida[:200])
    except OSError as e:
        return fallar("No se pudo instalar: " + str(e)[:200])
    return {"ok": True, "mensaje": "Agente instalado."}


def _rmdir(ruta):
    try:
        os.rmdir(ruta)
    except OSError:
        pass


def cmd_quitar(raiz="", ejecutar=ejecutar_real):
    if not raiz and not _es_root():
        return {"ok": False, "error": "Hace falta root."}
    real = not raiz or ejecutar is not ejecutar_real
    if real:
        ejecutar(SYSTEMCTL, "disable", "--now", NOMBRE + ".service")
    _quitar_archivo(_ruta(raiz, RUTA_UNIDAD))
    _quitar_archivo(_ruta(raiz, RUTA_SUDOERS))
    for nombre in COPIAS:
        _quitar_copia(raiz, nombre)
    _rmdir(_ruta(raiz, DIR_LIB))     # solo si quedo vacia (el despertador puede haber dejado su copia)
    if real:
        ejecutar(SYSTEMCTL, "daemon-reload")
        if _ufw_activo(ejecutar):
            for regla in reglas_ufw():
                ejecutar("ufw", "delete", "allow", *regla)
    return {"ok": True, "mensaje": "Agente quitado."}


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
    sys.exit(main(sys.argv[1:]))
