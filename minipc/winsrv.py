#!/usr/bin/env python3
"""
BlockDeck en Windows: el servidor de Minecraft corre en esta misma PC como un proceso de Java
(sin Linux ni systemd). Lo usan el instalador (--windows) y la app.

Cada servidor tiene sus carpetas (ver perfil.py) y su vigilante. En la de datos (~/BlockHost en el primero):
  ~/BlockHost/arranque.json     como prenderlo: {"java", "xms", "xmx", "args"}
  ~/BlockHost/servidor.pid      {"pid", "inicio"} del Java que esta corriendo
  ~/BlockHost/arranques.json    los ultimos arranques: cuando empezo y termino cada uno, con que codigo y por que (ver arranques.py)
  ~/BlockHost/parado            existe si el usuario lo apago a proposito (no es una caida)
  ~/BlockHost/cambiando.json    {"pid", "inicio"} de quien esta cambiando el servidor: el vigilante no lo prende mientras
  ~/BlockHost/caidas.json       horas de las ultimas caidas (freno: 4 en 5 minutos)
  ~/BlockHost/opciones-windows.json  {"inicio", "sin_sesion", "no_dormir", "respaldo_diario", "hora_respaldo", "encerrado"}
  ~/BlockHost/guardian.pid      el vigilante en segundo plano (winsrv.py guardian)
  ~/BlockHost/prendiendo.lock y guardian.lock   candados: un solo Java y un solo vigilante por servidor
  ~/BlockHost/respaldo-diario.log  lo que dijo el ultimo respaldo diario

El vigilante (guardian) corre aparte de la ventana de BlockDeck: vuelve a prender el servidor si se cae
(con freno), evita que la PC se duerma mientras hay jugadores, hace el respaldo diario y apaga el servidor si nadie juega
(dormir_windows.py). Con "sin_sesion" lo lanza una tarea de Windows al prender la PC, antes de entrar al usuario.
"""
import contextlib
import json
import os
import re
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arranques  # noqa: E402
import enlaces  # noqa: E402
import java_propio  # noqa: E402
import perfil  # noqa: E402

HOME = os.path.expanduser("~")


def usar(p):
    """Desde aqui todo lo de este archivo es del servidor `p` (un perfil.Perfil)."""
    global PERFIL, DIR, NOVA, ARRANQUE, PID_F, PARADO_F, CAIDAS_F, CAMBIANDO_F, CONSOLA, OPCIONES_F, GUARDIAN_F, REGLA_FW, REGLA_FW_RCON, RUN_SERVIDOR
    global PRENDIENDO_F, CANDADO_GUARDIAN_F, RESPALDO_LOG
    PERFIL, DIR, NOVA = p, p.carpeta, p.datos
    ARRANQUE, PID_F, PARADO_F, CAIDAS_F, CAMBIANDO_F, OPCIONES_F, GUARDIAN_F, PRENDIENDO_F, CANDADO_GUARDIAN_F, RESPALDO_LOG = (os.path.join(NOVA, n) for n in (
        "arranque.json", "servidor.pid", "parado", "caidas.json", "cambiando.json", "opciones-windows.json", "guardian.pid",
        "prendiendo.lock", "guardian.lock", "respaldo-diario.log"))
    CONSOLA = os.path.join(DIR, "logs", "blockhost-consola.log")
    cual = "" if p.id == perfil.PRINCIPAL else p.id       # en Windows (reglas y arranque) cada servidor tiene lo suyo
    REGLA_FW, REGLA_FW_RCON = (n + (" " + cual if cual else "") for n in ("BlockHost Minecraft", "BlockHost consola interna"))
    RUN_SERVIDOR = "BlockHost" + ("-" + cual if cual else "")


usar(perfil.actual())
OTRO_RESPALDO_S = 3600            # si el diario falla (disco lleno, servidor apagandose), se prueba cada hora
OPCIONES_DEF = {"inicio": False, "no_dormir": True, "respaldo_diario": True, "hora_respaldo": "04:00", "nunca_dormir": False, "sin_sesion": False, "encerrado": True}
REGLA_FW_AGENTE = "BlockHost Agente"
REGLA_FW_PRIVADA, RED_PRIVADA = "BlockHost otra casa", "100.64.0.0/10"          # Tailscale: con el interruptor apagado, el agente corta lo que llega por ahi
AGENTE_TCP = "25590-25599"          # el agente usa 25590 (o el primero libre hasta 25599)
AGENTE_UDP = 25591                  # descubrimiento en la red local
RUN_AGENTE = "BlockHostAgente"
RUN_VENTANA = "BlockDeckVentana"          # abrir BlockDeck junto al reloj al prender la PC
JUNTO_AL_RELOJ = "--junto-al-reloj"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APROBADO_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"          # lo que la persona apago en Windows
# el Java sigue vivo aunque se cierre BlockDeck, y no abre ventana negra
FLAGS = (0x00000008 | 0x00000200 | 0x08000000) if os.name == "nt" else 0     # DETACHED | NEW_PROCESS_GROUP | NO_WINDOW
FRENO_CAIDAS, FRENO_SEGUNDOS, FRENO_A_MEDIAS_S = 4, 300, 3600
MARCA_PRENDER = b"===== BlockHost: prendiendo"
RENOVAR_S = 30 * 60                 # cada cuanto se renueva la entrada del router
VUELTA_S = 15                       # cada cuanto da una vuelta el vigilante
PASO_APAGADO_S = 1                  # cada cuanto se mira si ya se apago (las pruebas lo bajan)
SIGUE_GUARDANDO_S = 30              # al apagar: si sigue escribiendo en su registro (guarda el mundo), se le da este tiempo mas
APAGADO_MAX_S = 300                 # ...pero nunca mas que esto en total antes de cerrarlo a la fuerza
ESPERA_PRENDER_S = 120              # cuanto se espera a otro que esta prendiendo este mismo servidor
RESPALDO_MAX_S = 3 * 3600           # un respaldo diario que tarda mas que esto se da por colgado
MARCA_FORZADO = b"===== BlockHost: no se apago a tiempo y se cerro a la fuerza"

try:
    import psutil
except ImportError:          # el instalador corre sin psutil en algunos casos: se usa la API de Windows
    psutil = None


def _leer_json(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def _guardar_json(ruta, datos):
    perfil.escribir_json(ruta, datos)          # si se va la luz queda el archivo de antes o el nuevo, nunca medio


def _candado(ruta):
    """Abre `ruta` y la deja cerrada para los demas (otros procesos u otro hilo). Windows y Linux la sueltan solos si
    el proceso muere, asi que nunca queda un candado viejo. None si otro la tiene."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    f = open(ruta, "a+b")
    try:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def _soltar_candado(f):
    try:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    f.close()


@contextlib.contextmanager
def _prendiendo(espera=None):
    """Solo uno a la vez prende este servidor: el vigilante, la app y el que lo despierta no lanzan dos Java sobre el mismo mundo."""
    fin = time.monotonic() + (ESPERA_PRENDER_S if espera is None else espera)
    while (f := _candado(PRENDIENDO_F)) is None:
        if time.monotonic() >= fin:
            raise RuntimeError("Otro programa está prendiendo este servidor. Prueba otra vez en un momento.")
        time.sleep(0.2)
    try:
        yield
    finally:
        _soltar_candado(f)


def leer_arranque():
    a = _leer_json(ARRANQUE)
    return a if isinstance(a, dict) and a.get("java") and isinstance(a.get("args"), list) else None


def _vivo_win(pid):
    """Sin psutil: OpenProcess + GetExitCodeProcess (259 = sigue corriendo)."""
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        codigo = ctypes.c_ulong()
        return bool(k.GetExitCodeProcess(h, ctypes.byref(codigo))) and codigo.value == 259
    finally:
        k.CloseHandle(h)


_SEGUIDO = {}          # {"pid", "asa"} del Java de ahora: con el asa abierta, Windows todavia dice con que codigo termino


def _seguir(pid):
    """Desde que se ve prendido, para saber despues como termino. Solo lo sabe quien lo seguia: la app o el vigilante."""
    if os.name != "nt" or _SEGUIDO.get("pid") == pid:
        return
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    if _SEGUIDO.get("asa"):
        k.CloseHandle(ctypes.c_void_p(_SEGUIDO["asa"]))
    _SEGUIDO.clear()
    _SEGUIDO.update(pid=pid, asa=k.OpenProcess(0x1000, False, pid))        # PROCESS_QUERY_LIMITED_INFORMATION


def _como_termino(pid):
    """(cuando, codigo) de ese proceso, o (None, None) si nadie lo seguia o todavia no termina."""
    if os.name != "nt" or _SEGUIDO.get("pid") != pid or not _SEGUIDO.get("asa"):
        return None, None
    import ctypes
    k, asa = ctypes.windll.kernel32, ctypes.c_void_p(_SEGUIDO["asa"])
    codigo, tiempos = ctypes.c_ulong(), [ctypes.c_ulonglong() for _ in range(4)]          # nacio, termino, y dos que no se usan
    if not k.GetExitCodeProcess(asa, ctypes.byref(codigo)) or not k.GetProcessTimes(asa, *map(ctypes.byref, tiempos)) or not tiempos[1].value:
        return None, None
    return tiempos[1].value / 1e7 - 11644473600, codigo.value          # Windows cuenta desde el año 1601


def _anotar_final():
    """El servidor no esta corriendo: que su arranque diga cuando y como termino."""
    d = _leer_json(PID_F)
    if not isinstance(d, dict) or not isinstance(d.get("pid"), int):
        return
    fin, codigo = _como_termino(d["pid"])
    if fin is None:
        try:
            fin = os.path.getmtime(CONSOLA)          # lo ultimo que escribio
        except OSError:
            fin = time.time()
    arranques.termino(PERFIL, d["pid"], fin, codigo)


def proceso():
    """El psutil.Process del servidor (o True sin psutil) si esta corriendo; si no, None."""
    d = _leer_json(PID_F)
    if not isinstance(d, dict) or not isinstance(d.get("pid"), int):
        return None
    pid = d["pid"]
    if psutil is None:
        return True if _vivo_win(pid) else None
    try:
        p = psutil.Process(pid)
        # que sea el mismo proceso (Windows reutiliza los numeros) y que sea Java
        if abs(p.create_time() - float(d.get("inicio") or 0)) > 5 or "java" not in p.name().lower():
            return None
        return p if p.is_running() and p.status() != psutil.STATUS_ZOMBIE else None
    except (psutil.Error, ValueError):
        return None


def entorno():
    """Para que un programa de BlockDeck trabaje con este mismo servidor."""
    return {**os.environ, perfil.VARIABLE: PERFIL.id}


def _yo():
    inicio = time.time()
    if psutil is not None:
        try:
            inicio = psutil.Process(os.getpid()).create_time()
        except psutil.Error:
            pass
    return {"pid": os.getpid(), "inicio": inicio}


def _duenio_vivo(ruta):
    """El pid anotado en `ruta` ({"pid", "inicio"}) si ese mismo proceso sigue vivo; si no, None."""
    d = _leer_json(ruta)
    if not isinstance(d, dict) or not isinstance(d.get("pid"), int):
        return None
    if psutil is None:
        return d["pid"] if _vivo_win(d["pid"]) else None
    try:
        # que sea el mismo proceso: Windows reutiliza los numeros
        return d["pid"] if abs(psutil.Process(d["pid"]).create_time() - float(d.get("inicio") or 0)) <= 5 else None
    except (psutil.Error, ValueError):
        return None


def marcar_cambio(empieza):
    """BlockDeck avisa que esta cambiando el servidor. Si se cierra a mitad la marca deja de valer sola."""
    if empieza:
        _guardar_json(CAMBIANDO_F, _yo())
    elif os.path.exists(CAMBIANDO_F):
        os.remove(CAMBIANDO_F)


def cambiando():
    return _duenio_vivo(CAMBIANDO_F) is not None


def puerto_abierto(puerto=None, espera=1.5):
    if puerto is None:
        puerto = _puerto_juego()
    with socket.socket() as s:
        s.settimeout(espera)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


def _props():
    return perfil.leer_props(DIR)


def _puerto_rcon():
    return perfil.puerto_rcon(_props())


def _puerto_juego():
    return perfil.puerto(_props())


def _ya_no_parado():
    if os.path.exists(PARADO_F):
        os.remove(PARADO_F)


DORMILON = None          # en el vigilante: quien contesta mientras el servidor duerme


def _soltar_puerto():
    """El servidor dormido tiene ocupado el puerto del juego: que lo suelte antes de prender."""
    if DORMILON is not None:
        DORMILON.cerrar_escucha()
    import dormir_windows
    dormir_windows.soltar_puerto(sys.modules[__name__])


def _revisar_java(ruta):
    """El Java que bajo BlockDeck: si falta (al desinstalar se quita y el servidor se queda) o esta danado, se baja otra vez."""
    n = java_propio.de_blockhost(ruta)
    if n is None:
        return
    try:
        java_propio.asegurar(n)
    except java_propio.NoSePudo as e:
        if not os.path.isfile(ruta):
            raise RuntimeError(str(e)) from e
        _anotar(f"Java {n} parece dañado y no se pudo cambiar ({e}); se prueba con el que hay")


def prender():
    """Prende el servidor (si no esta prendido). Devuelve el PID."""
    with _prendiendo():          # mirar si ya corre y lanzarlo, sin que otro se meta en medio
        return _prender()


def _prender():
    p = proceso()
    if p:
        _ya_no_parado()
        return p.pid if p is not True else _leer_json(PID_F, {}).get("pid")
    a = leer_arranque()
    if not a:
        raise RuntimeError("No hay un servidor creado en esta PC.")
    _anotar_final()
    _revisar_java(a["java"])
    if not os.path.isfile(a["java"]):
        raise RuntimeError("No se encontró Java (" + a["java"] + "). Crea el servidor otra vez para descargarlo.")
    try:
        xmx = int(a.get("xmx") or 2048)
        xms = int(a.get("xms") or max(512, xmx // 2))
    except (TypeError, ValueError):
        xmx, xms = 2048, 1024
    try:
        if os.path.getsize(CONSOLA) > 5_000_000:          # que no crezca sin fin
            enlaces.mover(CONSOLA, CONSOLA + ".anterior", DIR)
    except OSError:
        pass
    _soltar_puerto()
    import encierro
    encierro.como_fue(sys.modules[__name__])
    salida = _abrir_consola()
    salida.write(b"\n" + MARCA_PRENDER + f" {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n".encode())
    salida.flush()
    cmd = [a["java"], f"-Xms{xms}M", f"-Xmx{xmx}M"] + [str(x) for x in a["args"]]
    try:
        pid = encierro.prender(sys.modules[__name__], cmd, salida)
        if pid is None:
            pid = subprocess.Popen(cmd, cwd=DIR, stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT, creationflags=FLAGS, close_fds=True).pid
    finally:
        salida.close()
    inicio = time.time()
    if psutil is not None:
        try:
            inicio = psutil.Process(pid).create_time()
        except psutil.Error:
            pass
    _guardar_json(PID_F, {"pid": pid, "inicio": inicio})
    _seguir(pid)
    arranques.empezo(PERFIL, pid, inicio)
    _ya_no_parado()
    return pid


def _abrir_consola():
    """El registro esta en la carpeta del servidor: si un mod puso ahi un enlace, se quita. Minecraft escribiria afuera por esta salida."""
    try:
        try:
            return enlaces.anexar(CONSOLA, DIR)
        except enlaces.Enlace:
            enlaces.borrar(CONSOLA, DIR)
            return enlaces.anexar(CONSOLA, DIR)
    except enlaces.Enlace as e:
        raise RuntimeError(str(e)) from None


def _dicho_al_prender(veces=1):
    """Lo que Minecraft escribio desde la ultima vez que se prendio (o las ultimas `veces`)."""
    try:
        return b"".join(enlaces.final(CONSOLA, DIR, 1_000_000).split(MARCA_PRENDER)[-veces:])
    except OSError:
        return b""


def termino_de_prender():
    """True si Minecraft ya escribio "Done (" (antes de eso todavia puede caerse)."""
    return b"Done (" in _dicho_al_prender()


def cuanto_carga():
    """El porcentaje que dice Minecraft al preparar el mundo, o None si todavia no lo dice."""
    dichos = re.findall(rb"Preparing spawn area: (\d+)%", _dicho_al_prender())
    return int(dichos[-1]) if dichos else None


def _rcon(cmd):
    import novamc
    novamc.CONFIG["server_dir"] = DIR
    return novamc.ejecutar_rcon(cmd)


def detener(espera=90, a_proposito=True):
    """Apaga el servidor guardando el mundo (comando stop). Si no responde, lo cierra a la fuerza."""
    if a_proposito and os.path.isdir(NOVA):          # sin carpeta nunca se creo un servidor: no hay nada que marcar
        with open(PARADO_F, "w") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S"))
    p = proceso()
    if not p:
        return True
    arranques.anotar_motivo(PERFIL, "apagado")
    try:
        _rcon("stop")
    except Exception as ex:          # sin consola no hay parada limpia: se espera igual, por si ya se estaba apagando
        _anotar(f"apagar: la consola no contestó ({type(ex).__name__}: {ex})")
    desde = time.time()
    if _esperar_apagado(espera):
        return True
    _anotar(f"apagar: no se apagó solo en {round(time.time() - desde)} s; se cierra a la fuerza (puede perder lo último)")
    _marcar_consola(MARCA_FORZADO)
    arranques.anotar_motivo(PERFIL, "forzado")
    pid = _leer_json(PID_F, {}).get("pid")
    if psutil is not None and p is not True:
        try:
            for h in p.children(recursive=True):
                h.kill()
            p.kill()
        except psutil.Error:
            pass
    elif pid:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=0x08000000)
    time.sleep(PASO_APAGADO_S)
    return not proceso()


def _tam_consola():
    try:
        return os.path.getsize(CONSOLA)
    except OSError:
        return -1


def _esperar_apagado(espera):
    """True si se apago solo. Mientras siga escribiendo en su registro (guarda el mundo) se le da mas tiempo, hasta APAGADO_MAX_S."""
    inicio = time.time()
    limite, tope, tam = inicio + espera, inicio + max(espera, APAGADO_MAX_S), _tam_consola()
    while time.time() < limite:
        if not proceso():
            return True
        time.sleep(PASO_APAGADO_S)
        ahora = _tam_consola()
        if ahora != tam:
            tam, limite = ahora, min(tope, max(limite, time.time() + SIGUE_GUARDANDO_S))
    return not proceso()


def _marcar_consola(marca):
    try:
        with enlaces.anexar(CONSOLA, DIR) as f:
            f.write(b"\n" + marca + f" {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n".encode())
    except OSError:
        pass


def caidas_recientes():
    """[cuando, si se cayo antes de terminar de prender]. Un modpack puede tardar minutos en caerse: esas cuentan durante mas tiempo."""
    ahora, bien = time.time(), []
    for c in _leer_json(CAIDAS_F, []) or []:
        cuando, a_medias = c if isinstance(c, list) and len(c) == 2 else (c, False)          # hasta la 1.6.0 solo se guardaba cuando
        if isinstance(cuando, (int, float)) and ahora - cuando < (FRENO_A_MEDIAS_S if a_medias else FRENO_SEGUNDOS):
            bien.append([cuando, a_medias is True])
    return bien


def anotar_caida():
    c = caidas_recientes() + [[time.time(), not termino_de_prender()]]
    _guardar_json(CAIDAS_F, c)
    return len(c)


def frenado():
    return len(caidas_recientes()) >= FRENO_CAIDAS


def quitar_freno():
    try:
        os.remove(CAIDAS_F)
    except OSError:
        pass


def estado():
    """Lo mismo que daria systemd: activo, desde cuando, memoria, y si se cayo o lo apagaron."""
    p = proceso()
    if p:
        _seguir(_leer_json(PID_F, {}).get("pid"))
    else:
        _anotar_final()
    hay = leer_arranque() is not None
    r = {"instalado": hay, "activo": bool(p), "pid": None, "activo_s": None, "memoria_mb": None,
         "parado": os.path.exists(PARADO_F), "frenado": frenado(), "caidas": len(caidas_recientes())}
    if p and p is not True:
        try:
            r.update(pid=p.pid, activo_s=int(time.time() - p.create_time()),
                     memoria_mb=round(p.memory_info().rss / 1048576, 1))
        except psutil.Error:
            pass
    r["caido"] = hay and not p and not r["parado"] and os.path.exists(PID_F) and not _termino_sin_caerse()
    return r


def _termino_sin_caerse():
    """Alguien escribio stop, o se apago la PC con el servidor prendido: no es una caida y no hay que volver a prenderlo."""
    u = (arranques.leer(PERFIL) or [None])[-1]
    if not u or u["pid"] != _leer_json(PID_F, {}).get("pid"):
        return False
    if psutil is not None and u["inicio"] < psutil.boot_time() - 5:
        return True
    return u.get("motivo") == "cerro" and not _informe_desde(u["inicio"])


def _informe_desde(cuando):
    """Hay un informe de error de Minecraft de ese arranque: algunas caidas terminan con codigo 0."""
    carpeta = os.path.join(DIR, "crash-reports")
    try:
        return any(os.path.getmtime(os.path.join(carpeta, n)) >= cuando for n in os.listdir(carpeta))
    except OSError:
        return False


# ------------------------------------------------------------------ opciones de esta computadora
def opciones():
    o = dict(OPCIONES_DEF)
    guardadas = _leer_json(OPCIONES_F, {})
    if isinstance(guardadas, dict):
        o.update({k: v for k, v in guardadas.items() if k in OPCIONES_DEF and type(v) is type(OPCIONES_DEF[k])})
    o["inicio"] = inicio_activado()           # la verdad esta en el registro de Windows
    return o


def guardar_opciones(cambios):
    o = opciones()
    for k, v in cambios.items():
        if k not in OPCIONES_DEF or type(v) is not type(OPCIONES_DEF[k]):
            raise ValueError("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")
        if k == "hora_respaldo" and not (len(v) == 5 and v[2] == ":" and v[:2].isdigit() and v[3:].isdigit()
                                         and int(v[:2]) < 24 and int(v[3:]) < 60):
            raise ValueError("Esa hora no es válida. Escríbela así: 04:00.")
        o[k] = v
    if "inicio" in cambios:
        poner_inicio(o["inicio"])
    if "sin_sesion" in cambios:
        poner_tarea(o["sin_sesion"])
    if cambios.get("encerrado"):
        import encierro
        encierro.otra_vez(sys.modules[__name__])
    _guardar_json(OPCIONES_F, {k: o[k] for k in OPCIONES_DEF})
    return opciones()


def comando_guardian(ident=None):
    """Como se lanza el vigilante: con el .exe (BlockDeck.exe --script winsrv.py guardian) o con pythonw."""
    ident = ident or PERFIL.id
    cual = [] if ident == perfil.PRINCIPAL else ["--servidor", ident]
    if getattr(sys, "frozen", False):
        return [sys.executable, "--script", "winsrv.py", "guardian", *cual]
    py = sys.executable
    sinconsola = os.path.join(os.path.dirname(py), "pythonw.exe")
    return [sinconsola if os.path.isfile(sinconsola) else py, os.path.abspath(__file__), "guardian", *cual]


def comando_agente():
    """Como se lanza el agente (sin ventana): BlockDeck.exe --agente, o servidor.py --agente desde el codigo fuente."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--agente"]
    py = sys.executable
    sinconsola = os.path.join(os.path.dirname(py), "pythonw.exe")
    servidor = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "servidor.py")
    return [sinconsola if os.path.isfile(sinconsola) else py, servidor, "--agente"]


def _linea_comando(partes):
    return subprocess.list2cmdline(partes)


def inicio_activado():
    """Si el servidor se prende con Windows. Sin --prender esta solo el vigilante, que cumple los horarios."""
    return os.name == "nt" and "--prender" in (_run_leer(RUN_SERVIDOR) or "")


def poner_inicio(activo):
    """Al iniciar sesion en Windows: prender el servidor y el vigilante (sin abrir ventanas). Con horarios, el vigilante va siempre."""
    import horarios
    partes = [*comando_guardian(), "--prender"] if activo else comando_guardian() if horarios.hay(NOVA) else None
    _run_escribir(RUN_SERVIDOR, _linea_comando(partes) if partes else None)


def quitar_inicio():
    """Nada de este servidor vuelve a prenderse con Windows, ni para sus horarios (al borrarlo o desinstalar)."""
    _run_escribir(RUN_SERVIDOR, None)


def tarea_activada():
    return subprocess.run(["schtasks", "/query", "/tn", RUN_SERVIDOR], capture_output=True, creationflags=0x08000000).returncode == 0


def _ps_tarea(activo):
    """La tarea que lanza el vigilante al prender la PC, con el usuario de siempre y sin guardar su contrasena (S4U)."""
    if not activo:
        return f"Unregister-ScheduledTask -TaskName {_ps_texto(RUN_SERVIDOR)} -Confirm:$false"
    programa, *resto = comando_guardian() + ["--prender"]
    usuario = "\\".join(x for x in (os.environ.get("USERDOMAIN"), os.environ.get("USERNAME")) if x)
    return (f"$a = New-ScheduledTaskAction -Execute {_ps_texto(programa)} -Argument {_ps_texto(_linea_comando(resto))} -WorkingDirectory {_ps_texto(NOVA)}; "
            f"$p = New-ScheduledTaskPrincipal -UserId {_ps_texto(usuario)} -LogonType S4U -RunLevel Limited; "
            "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero); "
            f"Register-ScheduledTask -TaskName {_ps_texto(RUN_SERVIDOR)} -Action $a -Principal $p -Settings $s -Trigger (New-ScheduledTaskTrigger -AtStartup) -Force")


def poner_tarea(activo):
    """El servidor y su vigilante funcionan desde que se prende la PC, aunque nadie entre a su usuario. Windows pide permiso."""
    if tarea_activada() == activo:
        return
    _como_administrador(_ps_tarea(activo))
    if tarea_activada() != activo:
        raise RuntimeError("Windows no lo guardó. Toca \"Sí\" cuando Windows pida permiso.")


def renovar_tarea():
    """Si BlockDeck cambio de carpeta, la tarea tiene que lanzar el de ahora. Windows pide permiso."""
    import html
    r = subprocess.run(["schtasks", "/query", "/tn", RUN_SERVIDOR, "/xml"], capture_output=True, creationflags=0x08000000)

    def plano(texto):          # segun el idioma de Windows, los acentos de una ruta llegan de otra forma
        return re.sub(r"[^\x20-\x7e]+", "?", texto).lower()
    if r.returncode == 0 and plano(html.escape(comando_guardian()[0], quote=False)) not in plano(r.stdout.decode("utf-8", "replace")):
        _como_administrador(_ps_tarea(True))


def _run_leer(nombre):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, nombre)[0]
    except OSError:
        return None


def _run_escribir(nombre, valor):
    """valor=None borra la entrada."""
    import winreg
    if valor is None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, nombre)
        except FileNotFoundError:          # no estaba, o en este Windows nada se prende solo todavia
            pass
        return
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, nombre, 0, winreg.REG_SZ, valor)


def inicio_agente_activado(leer=None):
    if leer is None:
        if os.name != "nt":
            return False
        leer = _run_leer
    return leer(RUN_AGENTE) is not None


def poner_inicio_agente(activo, escribir=None):
    """Al iniciar sesion en Windows: arrancar el agente (BlockDeck --agente, sin ventana)."""
    (escribir or _run_escribir)(RUN_AGENTE, _linea_comando(comando_agente()) if activo else None)


def comando_ventana():
    """Como se abre BlockDeck para quedarse junto al reloj."""
    return [*comando_agente()[:-1], JUNTO_AL_RELOJ]


def inicio_ventana_activado(leer=None):
    if leer is None:
        if os.name != "nt":
            return False
        leer = _run_leer
    return leer(RUN_VENTANA) is not None


def poner_inicio_ventana(activo, escribir=None):
    """Al iniciar sesion en Windows: BlockDeck junto al reloj, sin abrir la ventana."""
    (escribir or _run_escribir)(RUN_VENTANA, _linea_comando(comando_ventana()) if activo else None)


def _aprobado_leer(nombre):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APROBADO_KEY) as k:
            return winreg.QueryValueEx(k, nombre)[0]
    except OSError:
        return None


def apagado_en_windows(nombre, leer=None):
    """True si la persona lo apago en Configuracion > Aplicaciones > Inicio (o en el Administrador de tareas): Windows no lo abre aunque
    siga anotado. Nunca se cambia desde aqui: es su decision. El primer byte es par si se puede e impar si no; sin nada, se puede."""
    if leer is None:
        if os.name != "nt":
            return False
        leer = _aprobado_leer
    dato = leer(nombre)
    return bool(isinstance(dato, bytes) and dato and dato[0] & 1)


def lanzar_agente():
    """Arranca el agente como proceso separado y sin ventana: sigue vivo aunque se cierre la app."""
    _lanzar(comando_agente())


def lanzar_ventana():
    """BlockDeck junto al reloj, sin abrir la ventana."""
    _lanzar(comando_ventana())


def _lanzar(comando):
    subprocess.Popen(comando, cwd=HOME, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=FLAGS, close_fds=True)


# ------------------------------------------------------------------ firewall
def _puerto_bedrock():
    """Si hay Geyser (plugin o mod), su puerto; si no, None."""
    import bedrock
    return bedrock.puerto_puesto(DIR)


def _expandir_puertos(texto):
    puertos = set()
    for x in texto.split(","):
        a, _, b = x.strip().partition("-")
        if a.isdigit() and (not b or b.isdigit()):
            puertos.update(range(int(a), int(b or a) + 1))
    return puertos


def reglas_firewall(nombres=None):
    """Que puertos tienen ya regla de entrada de BlockDeck: las del juego y las del agente (no necesita administrador)."""
    import re
    puertos = set()
    for nombre in (nombres or (REGLA_FW, REGLA_FW_AGENTE)):
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={nombre}", "verbose"],
                           capture_output=True, creationflags=0x08000000)
        texto = r.stdout.decode("utf-8", "replace") + r.stdout.decode("cp850", "replace")
        for m in re.finditer(r"(?:LocalPort|Puerto local)\s*:\s*([\d,\-]+)", texto, re.I):
            puertos |= _expandir_puertos(m.group(1))
    return puertos


def estado_firewall():
    juego, bedrock = _puerto_juego(), _puerto_bedrock()
    tiene = reglas_firewall()
    faltan = [p for p in (juego, bedrock) if p and p not in tiene]
    return {"abierto": not faltan, "puertos": [p for p in (juego, bedrock) if p], "faltan": faltan}


def _ps_texto(s):
    """Texto entre comillas simples para PowerShell (sin expandir $ ni `)."""
    return "'" + str(s).replace("'", "''") + "'"


def programa_agente():
    """El .exe que escucha como agente (BlockDeck.exe, o pythonw.exe desde el codigo fuente)."""
    return comando_agente()[0]


# reglas de entrada que bloquean el programa (Windows las crea si se cancela su aviso; Block gana a Allow)
_PS_BLOQUEOS = ("Get-NetFirewallApplicationFilter -Program $exe -ErrorAction SilentlyContinue | Get-NetFirewallRule | "
                "Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' }")


def revisar_firewall_agente(programa=None):
    """-> (regla_del_programa, bloqueos). La regla cuenta si permite la entrada al .exe tambien en red Publica.
    No necesita administrador. None si no se pudo leer."""
    ps = (f"$exe = {_ps_texto(programa or programa_agente())}; "
          f"$p = @(Get-NetFirewallRule -DisplayName {_ps_texto(REGLA_FW_AGENTE)} -ErrorAction SilentlyContinue | "
          "Where-Object { $_.Enabled -eq 'True' -and $_.Action -eq 'Allow' -and $_.Direction -eq 'Inbound' -and "
          "([int]$_.Profile -eq 0 -or ([int]$_.Profile -band 4)) } | Get-NetFirewallApplicationFilter | "
          "Where-Object { $_.Program -eq $exe }).Count; "
          f"$b = @({_PS_BLOQUEOS} | Where-Object {{ $_.Enabled -eq 'True' }}).Count; "
          "Write-Output \"$p $b\"")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=0x08000000, timeout=60)
        p, b = r.stdout.decode("utf-8", "replace").split()[-2:]
        return int(p) > 0, int(b)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def firewall_agente_ok():
    """El agente se puede alcanzar desde la red: puertos abiertos, regla del programa y sin reglas que lo bloqueen."""
    if not {25590, AGENTE_UDP} <= reglas_firewall():
        return False
    r = revisar_firewall_agente()
    return r is None or (r[0] and r[1] == 0)          # si no se pudo leer, no se insiste con el permiso


def _como_administrador(ps):
    """Corre `ps` en PowerShell con el permiso que Windows le pide a la persona. Devuelve lo que salio mal, si algo."""
    import base64
    interno = base64.b64encode(ps.encode("utf-16-le")).decode()
    orden = ("Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
             "'-NoProfile','-EncodedCommand','" + interno + "'")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", orden], capture_output=True, creationflags=0x08000000, timeout=180)
    return r.stderr.decode("utf-8", "replace").strip()


_PERFILES_FW = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"


def firewall_encendido():
    """True si el firewall de Windows esta prendido en casa y en redes publicas; None si no se pudo leer."""
    import winreg
    try:
        for red in ("StandardProfile", "PublicProfile"):
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _PERFILES_FW + "\\" + red) as k:
                if not winreg.QueryValueEx(k, "EnableFirewall")[0]:
                    return False
        return True
    except OSError:
        return None


def prender_firewall():
    _como_administrador("netsh advfirewall set allprofiles state on")
    if firewall_encendido() is False:
        raise RuntimeError("Windows no lo prendió. Toca \"Sí\" cuando Windows pida permiso.")


def consola_cerrada():
    """True si nadie de la red llega a la consola interna (RCON)."""
    p = _props()
    if p.get("enable-rcon") != "true":
        return True
    tipo = ((_leer_json(os.path.join(NOVA, "config.json"), {}) or {}).get("servidor") or {}).get("tipo")
    if tipo in ("paper", "purpur") and p.get("rcon.ip") == "127.0.0.1":
        return True
    return _puerto_rcon() in reglas_firewall((REGLA_FW_RCON,))


def cerrar_consola():
    _como_administrador(f'netsh advfirewall firewall delete rule name="{REGLA_FW_RCON}" >$null; '
                        f'netsh advfirewall firewall add rule name="{REGLA_FW_RCON}" dir=in action=block protocol=TCP localport={_puerto_rcon()} profile=any')
    if not consola_cerrada():
        raise RuntimeError("No se pudo cerrar. Toca \"Sí\" cuando Windows pida permiso.")


def abrir_firewall():
    """Crea las reglas (TCP+UDP del puerto del juego y del de Bedrock, si hay Geyser) y deja pasar al agente
    (sus puertos y su .exe, en red privada y publica, quitando bloqueos viejos). Windows pide permiso una vez."""
    juego, bedrock = _puerto_juego(), _puerto_bedrock()
    base = f'netsh advfirewall firewall delete rule name="{REGLA_FW}" >$null; '
    cmds = [f'netsh advfirewall firewall add rule name="{REGLA_FW}" dir=in action=allow protocol={pr} localport={p} profile=any'
            for p, pr in ((juego, "TCP"), (juego, "UDP")) + (((bedrock, "UDP"), (bedrock, "TCP")) if bedrock else ())]
    base += f'$exe = {_ps_texto(programa_agente())}; netsh advfirewall firewall delete rule name="{REGLA_FW_AGENTE}" >$null; '
    cmds += [f'netsh advfirewall firewall add rule name="{REGLA_FW_AGENTE}" dir=in action=allow protocol={pr} localport={p} remoteip=LocalSubnet profile=private,public'
             for p, pr in ((AGENTE_TCP, "TCP"), (AGENTE_UDP, "UDP"))]
    cmds.append(f'netsh advfirewall firewall add rule name="{REGLA_FW_AGENTE}" dir=in action=allow "program=$exe" enable=yes remoteip=LocalSubnet profile=private,public')
    # desde otra casa: de una PC de Tailscale a la direccion de Tailscale de esta, y solo al agente
    base += f'netsh advfirewall firewall delete rule name="{REGLA_FW_PRIVADA}" >$null; '
    cmds += [f'netsh advfirewall firewall add rule name="{REGLA_FW_PRIVADA}" dir=in action=allow protocol={pr} localport={p} localip={RED_PRIVADA} remoteip={RED_PRIVADA} profile=any'
             for p, pr in ((AGENTE_TCP, "TCP"), (AGENTE_UDP, "UDP"))]
    # la consola interna (RCON): nadie de la red, aunque Windows haya dejado pasar a Java. Desde esta PC sigue funcionando
    base += f'netsh advfirewall firewall delete rule name="{REGLA_FW_RCON}" >$null; '
    cmds.append(f'netsh advfirewall firewall add rule name="{REGLA_FW_RCON}" dir=in action=block protocol=TCP localport={_puerto_rcon()} profile=any')
    cmds.append(f"{_PS_BLOQUEOS} | Remove-NetFirewallRule")
    detalle = _como_administrador(base + "; ".join(cmds))
    e = estado_firewall()
    if not e["abierto"]:
        raise RuntimeError("No se abrió el puerto. Toca \"Sí\" cuando Windows pida permiso."
                           + (" (" + detalle[-150:] + ")" if detalle and "cancel" not in detalle.lower() else ""))
    return e


def con_permiso_de_windows():
    """Lo que hay de este servidor que solo se quita con permiso de administrador: sus puertos y su tarea (ordenes de PowerShell)."""
    return ([f'netsh advfirewall firewall delete rule name="{r}"' for r in (REGLA_FW, REGLA_FW_AGENTE, REGLA_FW_PRIVADA, REGLA_FW_RCON) if reglas_firewall((r,))]
            + ([_ps_tarea(False)] if tarea_activada() else []))


def quitar_con_permiso(ordenes):
    """Al desinstalar: todo con una sola pregunta de Windows. Si la persona dice que no, se quedan."""
    _como_administrador("; ".join(ordenes))


# ------------------------------------------------------------------ vigilante en segundo plano
SE_APAGA_LA_PC = [False]


def guardian_vivo():
    return _duenio_vivo(GUARDIAN_F)


def lanzar_guardian(p=None):
    """Si el vigilante de ese servidor no esta corriendo, lo arranca (separado: sigue aunque se cierre la ventana)."""
    p = p or PERFIL
    if _duenio_vivo(os.path.join(p.datos, "guardian.pid")) or not os.path.isfile(os.path.join(p.datos, "arranque.json")):
        return False
    subprocess.Popen(comando_guardian(p.id), cwd=p.datos, env={**os.environ, perfil.VARIABLE: p.id}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=FLAGS, close_fds=True)
    return True


def parar_guardian(p=None):
    ruta = os.path.join((p or PERFIL).datos, "guardian.pid")
    pid = _duenio_vivo(ruta)
    if not pid:
        return
    try:
        if psutil is not None:
            psutil.Process(pid).kill()
        else:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=0x08000000)
    except Exception:
        pass
    try:
        os.remove(ruta)
    except OSError:
        pass


def _mantener_despierta(si):
    """Le dice a Windows que no se duerma (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) o que ya puede."""
    if os.name != "nt":
        return
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if si else 0))


def jugadores_conectados():
    """Cuantos juegan: lo dice la consola o, si no contesta, el ping del juego. None si no se sabe."""
    try:
        m = re.search(r"(\d+)\s*(?:of|de|/)\s*(?:a max of\s*)?\d+", _rcon("list") or "")
        if m:
            return int(m.group(1))
    except Exception:
        pass
    try:
        import novamc
        r = novamc.ping_minecraft("127.0.0.1", _puerto_juego(), timeout=3, intentos=1)
    except Exception:
        return None
    n = r.get("jugadores")
    return n if r.get("en_linea") and isinstance(n, int) and not isinstance(n, bool) else None


def _quiza_juegan():
    """Si no se sabe cuantos juegan, se cuenta como que juegan: mejor despierta de mas que dormir a alguien jugando."""
    n = jugadores_conectados()
    return n is None or n > 0


def vigilar_paso(estado_previo):
    """Una vuelta del vigilante. Devuelve el estado a guardar para la siguiente vuelta."""
    if SE_APAGA_LA_PC[0]:
        return estado_previo
    if cambiando():          # apagado o caido a mitad de un cambio: de prenderlo se encarga quien lo esta cambiando
        return estado_previo
    _horarios()
    renovar_entrada(estado_previo)
    preparando = _preparar_mundo()
    e = estado()
    if e["caido"] and not e["frenado"]:
        n = anotar_caida()
        _anotar(f"servidor caido, caida {n} en 5 min")
        if not frenado():
            prender()
    o = opciones()
    despierta = bool(o["nunca_dormir"] or (o["no_dormir"] and e["activo"] and (preparando or _quiza_juegan())))
    if despierta != estado_previo.get("despierta"):
        _mantener_despierta(despierta)
    hoy = time.strftime("%Y-%m-%d")
    if not estado_previo.get("respaldando") and os.path.exists(os.path.join(NOVA, "guardado-en-pausa")):
        _correr_respaldo("--reanudar")          # uno se corto a la fuerza; si es de otro que sigue, no hace nada
    if estado_previo.get("respaldando"):
        _revisar_respaldo(estado_previo)
    elif (o["respaldo_diario"] and e["instalado"] and time.strftime("%H:%M") >= o["hora_respaldo"]
            and estado_previo.get("respaldo") != hoy and _ultimo_respaldo_dia() != hoy and time.time() >= estado_previo.get("otro_intento", 0)):
        proc = _respaldar()
        if proc:               # corre aparte: el vigilante sigue levantando caidas y atendiendo a quien quiere entrar
            estado_previo["respaldando"] = {"proc": proc, "dia": hoy, "desde": time.time()}
        else:
            estado_previo["otro_intento"] = time.time() + OTRO_RESPALDO_S
    estado_previo["despierta"] = despierta
    return estado_previo


def _horarios():
    import horarios
    try:
        horarios.en_windows(sys.modules[__name__])
    except Exception as ex:
        _anotar(f"horarios -> error: {ex}")


def _preparar_mundo():
    import preparar
    try:
        preparar.paso(PERFIL)
        return preparar.avanza(PERFIL)
    except Exception as ex:
        _anotar(f"preparar el mundo -> error: {ex}")
        return False


def _ultimo_respaldo_dia():
    import glob
    archivos = glob.glob(os.path.join(PERFIL.respaldos, "novamc-*.tar.gz"))
    return time.strftime("%Y-%m-%d", time.localtime(max(map(os.path.getmtime, archivos)))) if archivos else None


def _orden_script(script, que):
    if getattr(sys, "frozen", False):
        return [sys.executable, "--script", script, que]
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), script), que]


def _orden_respaldo(que):
    return _orden_script("respaldo.py", que)


def renovar_entrada(estado_previo):
    """La entrada del router sigue a esta PC aunque BlockDeck este cerrado. Va aparte: un router lento no para al vigilante."""
    antes = estado_previo.get("entrada") or {}
    if abs(time.time() - antes.get("desde", 0)) < RENOVAR_S or not os.path.isfile(os.path.join(NOVA, "router.json")):
        return
    if antes.get("proc") and antes["proc"].poll() is None:
        return
    estado_previo["entrada"] = {"desde": time.time(), "proc": None}
    try:
        estado_previo["entrada"]["proc"] = subprocess.Popen(_orden_script("router.py", "renovar"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                            stderr=subprocess.DEVNULL, creationflags=0x08000000, cwd=HOME, env=entorno())
    except OSError as ex:
        _anotar(f"entrada del router -> error: {ex}")


def _correr_respaldo(que):
    try:
        subprocess.run(_orden_respaldo(que), stdin=subprocess.DEVNULL, capture_output=True, creationflags=0x08000000, cwd=HOME, env=entorno(), timeout=60)
    except (OSError, subprocess.SubprocessError) as ex:
        _anotar(f"respaldo {que} -> error: {ex}")


def _respaldar():
    """Lanza el respaldo diario aparte y devuelve su proceso (None si no se pudo lanzar). Lo que dice va a RESPALDO_LOG."""
    cmd = _orden_respaldo("--diario")
    try:
        os.makedirs(NOVA, exist_ok=True)
        with open(RESPALDO_LOG, "wb") as salida:
            return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT,
                                    creationflags=0x08000000, cwd=HOME, env=entorno())
    except Exception as ex:
        _anotar(f"respaldo diario -> error: {ex}")
        return None


def _revisar_respaldo(estado_previo):
    """Una vuelta con el respaldo diario corriendo: si termino, anota como le fue; si se colgo, lo cierra."""
    r = estado_previo["respaldando"]
    codigo = r["proc"].poll()
    if codigo is None and time.time() - r["desde"] < RESPALDO_MAX_S:
        return
    if codigo is None:
        try:
            r["proc"].kill()
            r["proc"].wait(10)
        except Exception:
            pass
        _anotar(f"respaldo diario -> error: tardó más de {RESPALDO_MAX_S // 3600} h y se cerró")
    else:
        try:
            with open(RESPALDO_LOG, "rb") as f:
                dicho = f.read()[-200:].decode("utf-8", "replace")
        except OSError:
            dicho = ""
        _anotar("respaldo diario -> " + ("ok" if codigo == 0 else "error: " + dicho))
    del estado_previo["respaldando"]
    if codigo == 0:
        estado_previo["respaldo"] = r["dia"]
    else:
        estado_previo["otro_intento"] = time.time() + OTRO_RESPALDO_S


def _anotar(msg):
    ruta = os.path.join(NOVA, "guardian.log")
    try:
        if os.path.isfile(ruta) and os.path.getsize(ruta) > 1_000_000:       # que no crezca sin fin
            os.replace(ruta, ruta + ".anterior")
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except OSError:
        pass


def guardian(prender_al_inicio=False):
    candado = _candado(CANDADO_GUARDIAN_F)          # lo tiene mientras viva: dos vigilantes no se lanzan a la vez
    if candado is None:
        return
    try:
        if not guardian_vivo():          # uno de una version de antes, sin candado
            _vigilar(prender_al_inicio)
    finally:
        _soltar_candado(candado)


def _apagar_con_la_pc():
    """La PC se apaga: guarda y cierra. Sin la marca de "a proposito": al volver la PC, el servidor se comporta como siempre."""
    SE_APAGA_LA_PC[0] = True          # que la otra parte del vigilante no lo vuelva a prender en estos segundos
    return detener(a_proposito=False)


def _cuidar_al_apagar():
    if os.name != "nt":
        return None
    import al_apagar
    a = al_apagar.AlApagar(lambda: bool(proceso()), _apagar_con_la_pc, _anotar)
    a.empezar()
    return a


def _vigilar(prender_al_inicio):
    _guardar_json(GUARDIAN_F, _yo())
    _anotar("vigilante iniciado")
    if prender_al_inicio and leer_arranque():
        try:
            prender()
        except Exception as ex:
            _anotar(f"no se pudo prender al iniciar: {ex}")
    global DORMILON
    import dormir_windows
    DORMILON = dormir_windows.Dormilon(sys.modules[__name__])
    previo = {}
    al_apagar = _cuidar_al_apagar()
    while True:
        if not leer_arranque():          # se borro el servidor: ya no hay nada que vigilar
            _anotar("no hay servidor; el vigilante se cierra")
            break
        try:
            previo = vigilar_paso(previo)
        except Exception as ex:
            _anotar(f"error: {ex}")
        try:
            DORMILON.turno(VUELTA_S)
        except Exception as ex:
            _anotar(f"dormir solo: {type(ex).__name__}: {ex}")
            time.sleep(VUELTA_S)
    if al_apagar:
        al_apagar.terminar()
    DORMILON.cerrar_escucha()
    _mantener_despierta(False)
    try:
        os.remove(GUARDIAN_F)
    except OSError:
        pass


if __name__ == "__main__":          # winsrv.py estado|prender|detener|guardian [--prender] [--servidor ID]
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    if "--servidor" in sys.argv[2:-1]:        # el arranque de Windows no puede dar variables
        os.environ[perfil.VARIABLE] = sys.argv[sys.argv.index("--servidor") + 1]
        usar(perfil.actual())
    orden = sys.argv[1] if len(sys.argv) > 1 else "estado"
    if orden == "prender":
        print(prender())
    elif orden == "detener":
        print(detener())
    elif orden == "guardian":
        guardian("--prender" in sys.argv[2:])
    else:
        print(json.dumps(estado(), indent=2))
