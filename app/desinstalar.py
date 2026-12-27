"""Que se quita y que se queda al desinstalar BlockDeck de esta PC (lo usa instalado.py).

Los mundos y respaldos se quedan siempre, salvo que la persona diga que no. Con ellos se quedan los ajustes de cada servidor:
si se vuelve a instalar BlockDeck, siguen ahi. Lo que no es de BlockDeck, o no se sabe que es, no se toca nunca.
"""
import glob
import os
import shutil
import stat
import subprocess
import sys
import time

import diario
import nucleo
import lugares
import perfil
from hijos import entorno_hijo
from sesiones import _winsrv

RESPALDO = "novamc-????-??-??_????.tar.gz"
A_MEDIO_HACER = "novamc-*.parcial"
# de la carpeta de datos de un servidor: lo que BlockDeck vuelve a crear solo
SE_REHACE = ("java", "sin-systemd", "app", "minipc", "__pycache__", "*.py", "*.sh", "*.log", "*.log.anterior", "*.pid", "*.lock", "*.turno", "*.tmp",
             "*.nuevo", "java-*.zip", "parado", "caidas.json", "arranques.json", "cambiando.json", "instalacion.json", "opciones-instalacion.json",
             "modpack.mrpack", "arranque.json.reemplazado", "despertador-estado.json", "despierto-hasta.json", "dormido.json", "soltar-puerto", "horario-en-marcha", "cambio-en-curso", "guardado-en-pausa", "pc.id", "horarios-estado.json", "encierro.json", "temporal", ".temporales", "bajando-*", "fabric-*", "LEEME.txt", "LICENSE")
APAGAR_S = 180
INTENTOS, PAUSA_S = 20, 0.5          # al cerrar un programa, Windows tarda un poco en soltar sus archivos
SYSTEMD = "/etc/systemd/system"
PYTHON = "/usr/bin/python3"


class NoSePudo(Exception):
    """str() es la clave del texto para la persona (ver TEXTOS en instalado.py)."""


# ---------------------------------------------------------------- que hay
def _perfiles():
    """Los servidores de la lista, y los que tengan carpeta aunque ya no esten en ella."""
    lista = perfil.todos()
    casas = {os.path.normcase(p.casa) for p in lista}
    sueltas = [c for c in sorted(glob.glob(os.path.join(glob.escape(perfil.comun()), "servidores", "*"))) if os.path.isdir(c) and os.path.normcase(c) not in casas]
    return [*lista, *(perfil.Perfil(os.path.basename(c), "", c, perfil.servicio_de(os.path.basename(c))) for c in sueltas)]


def _respaldos_en(carpeta):
    return sorted(glob.glob(os.path.join(glob.escape(carpeta), RESPALDO)))


def _servidores(p):
    """La carpeta del servidor, y las de los que se apartaron al crear otro encima."""
    carpetas = [p.carpeta, *sorted(glob.glob(glob.escape(p.carpeta) + "-anterior-*"))]
    return [c for c in carpetas if os.path.isdir(c) and os.listdir(c)]


def mundos_y_respaldos():
    """Las carpetas de esta PC que tienen mundos o respaldos de BlockDeck."""
    rutas = []
    for p in _perfiles():
        rutas += _servidores(p) + ([p.respaldos] if _respaldos_en(p.respaldos) else [])
    return tuple(dict.fromkeys(rutas))


def otras_copias():
    """Los otros lugares que eligio la persona y los respaldos que se bajo: nunca se borran."""
    rutas = [nucleo.COPIAS_PC]
    for p in _perfiles():
        otros = lugares.Lugares(p)
        for x in otros.todos():
            rutas += [x["ruta"], os.path.join(x["ruta"], lugares.SEGUNDA), otros.carpeta_de(x)]
    return tuple(dict.fromkeys(r for r in rutas if _respaldos_en(r)))


def quedo_a_medias():
    """Un cambio que se corto: BlockDeck lo arregla al abrirse, asi que antes de quitarlo hay que abrirlo."""
    marcas = glob.glob(os.path.join(glob.escape(nucleo.DATOS), "cambio_en_curso*.json"))          # uno por servidor (diario.marca)
    marcas += [os.path.join(p.datos, "reemplazo.json") for p in _perfiles()]
    return any(os.path.exists(m) for m in marcas)


# ---------------------------------------------------------------- que se borra
def _que_se_rehace(datos):
    return [r for patron in SE_REHACE for r in glob.glob(os.path.join(glob.escape(datos), patron))]


def que_borrar(conservar):
    """Las rutas que se borran enteras. Nunca una que tenga adentro algo que se queda."""
    comun = perfil.comun()
    borrar = [nucleo.DATOS, *_del_programa(), *_que_se_rehace(comun), *([] if conservar else [comun])]
    for p in _perfiles():
        borrar += [os.path.join(p.casa, ".novamc"), p.carpeta + "-restaurando", *glob.glob(os.path.join(glob.escape(p.respaldos), A_MEDIO_HACER))]
        borrar += [*_que_se_rehace(p.datos), *([] if conservar else [*_servidores(p), *_respaldos_en(p.respaldos), p.datos])]
    quedan = [*otras_copias(), *(mundos_y_respaldos() if conservar else ())]
    borrar = sorted({os.path.normpath(r) for r in borrar if os.path.lexists(r) and not any(_contiene(r, q) for q in quedan)})
    return [r for r in borrar if not any(r != otra and _contiene(otra, r) for otra in borrar)]


def _contiene(carpeta, ruta):
    carpeta, ruta = (os.path.normcase(os.path.abspath(r)).rstrip(os.sep) + os.sep for r in (carpeta, ruta))
    return ruta.startswith(carpeta)


def _del_programa():
    """Linux: la copia fija y sus accesos. En Windows eso lo quita el desinstalador."""
    if nucleo.SISTEMA != "linux":
        return []
    compartido = os.path.join(os.path.expanduser("~"), ".local", "share")
    return [*(os.path.join(compartido, n) for n in ("BlockDeck", "BlockHost")), *(os.path.join(compartido, "applications", n) for n in ("blockhost.desktop", "blockhost-desinstalar.desktop"))]


def _con_permiso(quitar, ruta, _):
    os.chmod(ruta, stat.S_IWRITE)
    quitar(ruta)


def _borrar_de_verdad(ruta):
    """El unico sitio que borra. Un acceso a otra carpeta se quita sin tocar lo que hay al otro lado."""
    if os.path.islink(ruta) or not os.path.isdir(ruta):
        os.remove(ruta)
    elif getattr(os.path, "isjunction", lambda _: False)(ruta):
        os.rmdir(ruta)
    else:
        shutil.rmtree(ruta, onerror=_con_permiso)


def intocable(ruta):
    """La carpeta personal, y las que la contienen (el disco entero)."""
    return _contiene(os.path.realpath(ruta), os.path.realpath(os.path.expanduser("~")))


def borrar_ruta(ruta):
    """True si ya no esta."""
    if intocable(ruta):
        return False
    larga = "\\\\?\\" + os.path.abspath(ruta) if os.name == "nt" else ruta          # Windows: rutas de mas de 260 letras
    for intento in range(INTENTOS):
        if intento:
            time.sleep(PAUSA_S)
        try:
            _borrar_de_verdad(larga)
        except OSError:                    # otro programa lo tiene abierto un momento, o ya no esta
            pass
        if not os.path.lexists(larga):
            return True
    return False


def _quitar_vacias(perfiles):
    for p in perfiles:
        for carpeta in (p.respaldos, *([p.casa] if p.id != perfil.PRINCIPAL else [])):
            try:
                os.rmdir(carpeta)          # solo si quedo vacia
            except OSError:
                pass


# ---------------------------------------------------------------- apagar y soltar
def procesos():
    """Los demas BlockDeck de esta persona que estan corriendo (ventana, agente, vigilante), de cualquier carpeta."""
    import psutil
    casa = "USERPROFILE" if os.name == "nt" else "HOME"
    yo = psutil.Process()
    mios = {yo.pid, *(p.pid for p in yo.parents())}
    res = []
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() in ("blockdeck", "blockdeck.exe", "blockhost", "blockhost.exe") and p.pid not in mios and p.environ().get(casa) == os.environ.get(casa):
                res.append(p)
        except (psutil.Error, OSError):    # de otra persona
            pass
    return res


def cerrar_procesos():
    import psutil
    vivos = procesos()
    for p in vivos:
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(vivos, timeout=10)


def instalando():
    """Hay un servidor creandose: va en su propio proceso."""
    import psutil
    return any(os.path.basename(x) == "instalar_servidor.py" for p in psutil.process_iter(["cmdline"]) for x in p.info["cmdline"] or [])


def _cada_servidor():
    """winsrv, puesto en cada servidor de esta PC."""
    w = _winsrv()
    for p in perfil.todos():
        w.usar(p)
        yield w


def soltar():
    """Cierra el agente y el vigilante para poder cambiar sus archivos. El servidor de Minecraft sigue prendido."""
    try:
        with diario.operacion():           # ni la ventana ni el agente estan cambiando nada
            cerrar_procesos()
            if nucleo.SISTEMA == "windows":
                for w in _cada_servidor():
                    w.parar_guardian()
    except ValueError:
        raise NoSePudo("cambio") from None


def volver(abrir=True):
    """Lo que se prende solo queda apuntando a esta copia de BlockDeck, y corre otra vez lo que hacia falta (Windows).
    abrir=False: junto al reloj no, de eso se encarga quien llama (instalado.py)."""
    w = _winsrv()
    if w.inicio_agente_activado():
        w.poner_inicio_agente(True)
        w.lanzar_agente()
    if w.inicio_ventana_activado():
        w.poner_inicio_ventana(True)
        if abrir and not w.apagado_en_windows(w.RUN_VENTANA):
            w.lanzar_ventana()
    for w in _cada_servidor():
        w.poner_inicio(w.inicio_activado())          # apagado, se queda solo si hace falta para los horarios
        w.renovar_tarea()
        if w.proceso():
            w.lanzar_guardian()


def lanzar_junto_al_reloj():
    _winsrv().lanzar_ventana()


def _apagar_windows():
    for w in _cada_servidor():
        w.parar_guardian()                 # todos antes que nada: si no, los volverian a prender
    if not all([w.detener(APAGAR_S) for w in _cada_servidor()]):
        volver(abrir=False)
        raise NoSePudo("no_apago")


def _con_permiso_de_windows():
    return tuple(dict.fromkeys(orden for w in _cada_servidor() for orden in w.con_permiso_de_windows()))


def _quitar_de_windows():
    import encierro
    for w in _cada_servidor():
        w.quitar_inicio()
        encierro.quitar(w)
    w = _winsrv()
    w.poner_inicio_agente(False)
    w.poner_inicio_ventana(False)
    ordenes = _con_permiso_de_windows()
    if ordenes:
        w.quitar_con_permiso(ordenes)


def hay_en_linux(systemd=SYSTEMD):
    """Lo que solo root puede quitar."""
    patrones = ("blockhost-*.service", "novamc-respaldo*", *(p.servicio + ".service" for p in perfil.todos()))
    return any(glob.glob(os.path.join(systemd, patron)) for patron in patrones)


def va_a_pedir_permiso():
    """"puertos" o "permiso" (textos de instalado.py) si Windows o Linux le van a preguntar algo a la persona; si no, ""."""
    if nucleo.SISTEMA == "windows":
        return "puertos" if _con_permiso_de_windows() else ""
    return "permiso" if hay_en_linux() else ""


def _quitar_de_linux(conservar, correr=subprocess.run):
    if not hay_en_linux():
        return
    orden = ["sudo", PYTHON, "-I", os.path.join(nucleo.MINIPC, "quitar_linux.py"), nucleo.USUARIO_LOCAL]
    try:
        codigo = correr(orden + ([] if conservar else ["--borrar"]), env=entorno_hijo()).returncode
    except OSError:
        codigo = 1
    if codigo:
        raise NoSePudo("no_apago")


def _cerrar_entradas(perfiles):
    """La entrada que se abrio en el router no caduca sola. -> False si alguna puede seguir abierta."""
    import router
    return all([router.olvidar_de(p) for p in perfiles])


def quitar(conservar, avisar=lambda clave: None):
    """Apaga, quita lo que se prende solo y borra. -> lo que no se pudo borrar. NoSePudo: no se borro nada.

    avisar("router"): el router no contesto y la entrada puede seguir abierta; se sigue igual."""
    if instalando() or (conservar and quedo_a_medias()):
        raise NoSePudo("cambio" if instalando() else "a_medias")
    try:
        with diario.operacion():           # ni la ventana ni el agente estan cambiando nada
            cerrar_procesos()
            if nucleo.SISTEMA == "windows":
                _apagar_windows()
                _quitar_de_windows()
            else:
                _quitar_de_linux(conservar)
                cerrar_procesos()
    except ValueError:
        raise NoSePudo("cambio") from None
    perfiles = _perfiles()
    if not _cerrar_entradas(perfiles):
        avisar("router")
    en_orden = sorted(que_borrar(conservar), key=lambda r: _contiene(r, nucleo.BASE))      # el programa que esta corriendo, al final
    mal = [r for r in en_orden if not borrar_ruta(r)]
    _quitar_vacias(perfiles)
    return mal


def instalado_en_windows():
    return getattr(sys, "frozen", False) and os.path.exists(os.path.join(nucleo.RAIZ, "unins000.exe"))
