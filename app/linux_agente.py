"""BlockDeck en Linux: dejar esta PC lista como servidor con codigo (copia fija del paquete, agente, acceso en el menu).

La contrasena de Linux solo pasa por la entrada de `sudo` durante la accion: no se guarda, no va en argv
ni en el registro. Todo lo que toca el sistema recibe `correr` para poder simularlo en las pruebas.
"""
import getpass
import json
import os
import shutil
import socket
import subprocess
import sys
import time

import idiomas
from hijos import entorno_hijo
from nucleo import la_que_hay
from raiz_cliente import PW_MALA_SUDO

CASA_APP = la_que_hay(os.path.join(os.path.expanduser("~"), ".local", "share"))
AYUDANTE = "/usr/local/lib/blockhost/raiz_agente.py"
PYTHON = "/usr/bin/python3"
VERSION_AYUDANTE = "6"
ERROR_PW = "La contraseña no es correcta."
NO_ACTIVO = "No se pudo activar el acceso desde otras PCs. Prueba otra vez."
NO_SUDO = "No uses sudo: escribe solo  BlockDeck --servidor"
_cache_viejo = [0.0, False]


def exe_fijo():
    return os.path.join(CASA_APP, "app", "BlockDeck")


def copiar_a_fijo(base_paquete):
    """Copia la carpeta del paquete (la que tiene app/ y minipc/) a CASA_APP. Se arma en una carpeta temporal
    y se renombra: nunca queda una copia a medias. Devuelve el ejecutable fijo."""
    if os.path.realpath(base_paquete) == os.path.realpath(CASA_APP):
        return exe_fijo()
    nuevo, viejo = CASA_APP + ".nuevo", CASA_APP + ".viejo"
    os.makedirs(os.path.dirname(CASA_APP), exist_ok=True)
    for r in (nuevo, viejo):
        shutil.rmtree(r, ignore_errors=True)
    try:
        os.makedirs(nuevo)
        for nombre in ("app", "minipc"):
            shutil.copytree(os.path.join(base_paquete, nombre), os.path.join(nuevo, nombre), symlinks=True)
        for nombre in ("LEEME.txt", "LICENSE", "instalar.sh", "desinstalar.sh"):
            if os.path.isfile(os.path.join(base_paquete, nombre)):
                shutil.copy2(os.path.join(base_paquete, nombre), nuevo)
        hay_vieja = os.path.isdir(CASA_APP)
        if hay_vieja:
            os.rename(CASA_APP, viejo)
        try:
            os.rename(nuevo, CASA_APP)
        except OSError:
            if hay_vieja:
                os.rename(viejo, CASA_APP)
            raise
    finally:
        shutil.rmtree(nuevo, ignore_errors=True)
    shutil.rmtree(viejo, ignore_errors=True)
    return exe_fijo()


def ayudante_viejo(correr=subprocess.run):
    """True si el ayudante de root instalado es de una version anterior (hay que reinstalarlo)."""
    if not os.path.exists(AYUDANTE):
        return False
    try:
        r = correr(["sudo", "-n", PYTHON, "-I", AYUDANTE, "version"], capture_output=True, text=True, timeout=20,
                   env={**entorno_hijo(), "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return False
    if r.returncode == 0:
        return (r.stdout or "").strip() != VERSION_AYUDANTE
    # solo si el ayudante contesta que no conoce la orden es viejo; cualquier otro fallo de sudo = no se sabe
    return "orden no permitida" in ((r.stdout or "") + (r.stderr or "")).lower()


def olvidar_cache():
    _cache_viejo[0], _cache_viejo[1] = 0.0, False


def ayudante_viejo_cache(correr=subprocess.run, vigencia_s=120):
    """Igual que ayudante_viejo pero sin repetir sudo en cada consulta de la ventana."""
    ahora = time.time()
    if ahora - _cache_viejo[0] > vigencia_s:
        _cache_viejo[0], _cache_viejo[1] = ahora, ayudante_viejo(correr)
    return _cache_viejo[1]


def _comillas_exec(ruta):
    """Ruta como argumento de Exec= de un .desktop (entre comillas dobles; ` $ \\ \" y % se escapan)."""
    for c in ("\\", '"', "`", "$"):
        ruta = ruta.replace(c, "\\" + c)
    return '"' + ruta.replace("%", "%%") + '"'


def _escribir_acceso(nombre, texto):
    carpeta = os.path.join(os.path.expanduser("~"), ".local", "share", "applications")
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, nombre)
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())
    os.replace(ruta + ".tmp", ruta)
    return ruta


def crear_acceso_menu(exe):
    """Pone BlockDeck, y como quitarlo, en el menu de aplicaciones. Devuelve la ruta del .desktop de BlockDeck."""
    textos = idiomas.de("instalado")[idiomas.de_la_pc()]
    icono = f"Icon={os.path.join(os.path.dirname(exe), 'icono.png')}\n"
    _escribir_acceso("blockhost-desinstalar.desktop", f"[Desktop Entry]\nType=Application\nName={textos['menu']}\n"
                     f"Exec={_comillas_exec(exe)} --desinstalar --menu\n{icono}Terminal=true\nCategories=Settings;\n")
    return _escribir_acceso("blockhost.desktop", "[Desktop Entry]\nType=Application\nName=BlockDeck\n"
                            f"Comment={textos['programa']}\nExec={_comillas_exec(exe)}\n{icono}Terminal=false\nCategories=Game;Utility;\n")


def reiniciar_agente(correr=subprocess.run):
    """El agente que ya corria sigue con los archivos de antes hasta que se reinicia."""
    if os.path.exists(AYUDANTE):
        try:
            correr(["sudo", "-n", PYTHON, "-I", AYUDANTE, "servicio", "restart", "blockhost-agente"], capture_output=True, timeout=60, env=entorno_hijo())
        except (OSError, subprocess.SubprocessError):          # se reinicia solo la proxima vez que prenda la PC
            pass


def _resultado_instalador(salida):
    """Ultimo JSON que imprimio el instalador, o None."""
    for linea in reversed((salida or "").strip().splitlines()):
        try:
            j = json.loads(linea)
        except ValueError:
            continue
        if isinstance(j, dict):
            return j
    return None


def _instalar(pw, exe, correr):
    """Corre el instalador como root con la contrasena por stdin. -> None si salio bien, o el texto del error."""
    usuario = getpass.getuser()
    argv = ["sudo", "-k", "-S", "-p", "", PYTHON, "-I", os.path.join(CASA_APP, "minipc", "instalar_agente.py"),
            "--instalar", usuario, exe]
    try:
        r = correr(argv, input=pw + "\n", capture_output=True, text=True, timeout=180, env={**entorno_hijo(), "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return "Tardó demasiado. Prueba otra vez."
    except OSError:
        return "No se pudo pedir permiso: a esta PC le falta sudo."
    j = _resultado_instalador(r.stdout)
    if j is not None:
        return None if j.get("ok") and r.returncode == 0 else str(j.get("error") or NO_ACTIVO)
    if r.returncode != 0:
        return ERROR_PW if PW_MALA_SUDO.search(r.stderr or "") else NO_ACTIVO
    return NO_ACTIVO


def _verificar_pw(pw, correr):
    """Comprueba la contrasena antes de tocar nada (sudo -v). -> None si esta bien, o el texto del error."""
    try:
        r = correr(["sudo", "-k", "-S", "-p", "", "-v"], input=pw + "\n", capture_output=True, text=True, timeout=60,
                   env={**entorno_hijo(), "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return "Tardó demasiado. Prueba otra vez."
    except OSError:
        return "No se pudo pedir permiso: a esta PC le falta sudo."
    if r.returncode == 0:
        return None
    return ERROR_PW if PW_MALA_SUDO.search(r.stderr or "") else NO_ACTIVO


def _instalar_y_esperar(pw, app, correr, espera_s):
    """Contrasena buena -> copia fija -> instalador -> espera al agente. -> (agente vivo | None, error | None)."""
    error = _verificar_pw(pw, correr)
    if error:
        return None, error
    exe = copiar_a_fijo(app.RAIZ)
    error = _instalar(pw, exe, correr)
    if error:
        return None, error
    olvidar_cache()
    d = app._agente_local()
    fin = time.time() + espera_s
    while not d and time.time() < fin:
        time.sleep(0.3)
        d = app._agente_local()
    return d, None


def actualizar_ayudante(pw, app, correr=subprocess.run, espera_s=15):
    """Reinstala solo el ayudante y la unidad. No toca la sesion de la ventana ni crea codigos."""
    try:
        d, error = _instalar_y_esperar(pw, app, correr, espera_s)
        if error:
            return {"ok": False, "error": error}
        return {"ok": True} if d else {"ok": False, "error": "Esta PC no pudo prepararse. Prueba otra vez en un momento."}
    except Exception as e:
        app.anotar(f"actualizar ayudante (Linux): {type(e).__name__}")
        return {"ok": False, "error": "No se pudo actualizar BlockDeck en esta PC. Prueba otra vez."}


def _como_root():
    return hasattr(os, "geteuid") and os.geteuid() == 0


def activar(pw, app, correr=subprocess.run, espera_s=15, pedir=None):
    """Deja el agente listo en esta PC y devuelve un codigo, con la misma forma que activar_agente_windows."""
    if _como_root():      # el agente correria como root: cualquier PC emparejada tendria root
        return {"ok": False, "error": NO_SUDO}
    try:
        d = app._agente_local()
        if not (d and not ayudante_viejo(correr)):
            d, error = _instalar_y_esperar(pw, app, correr, espera_s)
            if error:
                return {"ok": False, "error": error}
        if not d:
            return {"ok": False, "error": "Esta PC no pudo prepararse. Prueba otra vez en un momento."}
        codigo = (pedir or app._pedir_codigo_local)(d)
        return {"ok": True, "codigo": codigo, "nombre": socket.gethostname(), "expira_s": 300}
    except Exception as e:
        app.anotar(f"activar agente (Linux): {type(e).__name__}")
        return {"ok": False, "error": str(e) if isinstance(e, RuntimeError) else NO_ACTIVO}


def cli(argv, app):
    """BlockDeck --servidor | --codigo --json | --version. -> codigo de salida."""
    for salida in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8", errors="replace")
    if "--version" in argv:
        print(app.VERSION)
        return 0
    if getattr(app, "SISTEMA", "linux") != "linux":
        print("Esto solo funciona en Linux.", file=sys.stderr)
        return 1
    if "--codigo" in argv:
        d = app._agente_local()
        try:
            if not d:
                raise RuntimeError("Esta PC todavía no da códigos. Escribe primero: BlockDeck --servidor")
            codigo = app._pedir_codigo_local(d)
        except Exception as e:
            print(json.dumps({"error": str(e) if isinstance(e, RuntimeError) else "No se pudo pedir el código. Prueba otra vez."}, ensure_ascii=False))
            return 1
        print(json.dumps({"codigo": codigo, "nombre": socket.gethostname(), "expira_s": 300,
                          "puerto": d["puerto"], "huella": d["huella"]}))
        return 0
    if "--servidor" in argv:
        if _como_root():
            print(NO_SUDO, file=sys.stderr)
            return 1
        pw = getpass.getpass("Contraseña de Linux (solo para instalar el acceso con código): ")
        r = activar(pw, app)
        pw = None
        if not r.get("ok"):
            print(r.get("error") or NO_ACTIVO)
            return 1
        print(f"\nTu PC: {r['nombre']}\n\n    Código:  {r['codigo']}\n\nEn la otra PC abre BlockDeck y toca Tengo una invitación")
        print(f"(El código vale {r['expira_s'] // 60} minutos.)")
        return 0
    print("Uso: BlockDeck --servidor | --codigo --json | --version", file=sys.stderr)
    return 2
