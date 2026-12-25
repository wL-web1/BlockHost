"""Lo que usan todos los modulos de la app: version, carpetas, configuracion, validaciones y registro de acciones."""
import getpass, json, os, re, secrets, shutil, sys, threading, time
from datetime import datetime

VERSION = "1.10.0"
REPO = "wL-web1/BlockHost"          # aqui se publican las versiones nuevas (GitHub Releases)
REPOS = (REPO, "wL-web1/BlockDeck")          # si el repositorio cambia de nombre, GitHub contesta con el nuevo
ASSET_WINDOWS = "BlockDeck-windows.zip"
SISTEMA = "windows" if os.name == "nt" else "mac" if sys.platform == "darwin" else "linux"
PROTOCOLO = 1                       # cambia si el controlador y el agente dejan de entenderse

# va primero: si falta una libreria se dice cual, en vez de un error de Python
try:
    import paramiko                             # noqa: F401
    import pareo                                # noqa: F401   (usa spake2)
except ImportError as _e:
    _falta = "spake2" if "spake2" in str(_e) else "paramiko"
    _aviso = f"Falta la librería {_falta}.\n\nAbre la terminal y ejecuta:\npython -m pip install {_falta}"
    if SISTEMA == "windows":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, _aviso, "BlockDeck", 0x10)
    else:
        print("BlockDeck: " + _aviso, file=sys.stderr)
    sys.exit(1)


def la_que_hay(base, nombre="BlockDeck", antes="BlockHost"):
    """La carpeta de BlockDeck dentro de `base`. Antes se llamaba BlockHost: quien ya tiene esa sigue con ella, sin mover nada."""
    nueva, vieja = os.path.join(base, nombre), os.path.join(base, antes)
    return vieja if os.path.isdir(vieja) and not (os.path.isdir(nueva) and os.listdir(nueva)) else nueva


def _carpeta_base():
    """Donde guarda sus datos la app segun el sistema (nunca ~/BlockHost: esa es la carpeta de scripts)."""
    casa = os.path.expanduser("~")
    if SISTEMA == "windows":
        return os.environ.get("LOCALAPPDATA") or casa
    if SISTEMA == "mac":
        return os.path.join(casa, "Library", "Application Support")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(casa, ".config")
    return base if os.path.isabs(base) and os.path.normpath(base) != os.path.normpath(casa) else os.path.join(casa, ".config")


def _carpeta_copias():
    casa = os.path.expanduser("~")
    docs = next((os.path.join(casa, n) for n in ("Documents", "Documentos") if os.path.isdir(os.path.join(casa, n))), casa)
    return la_que_hay(docs, "BlockDeck respaldos", "BlockHost respaldos")


# Como programa (.exe) los archivos estan junto al ejecutable; como script, junto a este archivo.
BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
ICONO = os.path.join(BASE, "icono.ico" if SISTEMA == "windows" else "icono.png")          # el logo, para la ventana y los avisos
RAIZ = os.path.dirname(BASE)
MINIPC = os.path.join(RAIZ, "minipc")
if MINIPC not in sys.path:            # al final: lo de app/ manda
    sys.path.append(MINIPC)
_LOCAL = _carpeta_base()
DATOS = la_que_hay(_LOCAL)
if not os.path.isdir(DATOS) and os.path.isdir(os.path.join(_LOCAL, "NovaMC")):    # el primer nombre
    shutil.copytree(os.path.join(_LOCAL, "NovaMC"), DATOS, ignore=shutil.ignore_patterns("app.lock"))
os.makedirs(DATOS, exist_ok=True)
CONFIG_F = os.path.join(DATOS, "config.json")
LOCK_F = os.path.join(DATOS, "app.lock")
LOG_F = os.path.join(DATOS, "acciones.log")
KNOWN_HOSTS = os.path.join(os.path.expanduser("~"), ".ssh", "known_hosts")

TOKEN = secrets.token_urlsafe(32)
SERVICIOS = ("minecraft", "playit", "viaproxy")
NOMBRE_OK = re.compile(r"^\.?[A-Za-z0-9_]{1,16}\Z")
HOST_OK = re.compile(r"^[A-Za-z0-9.\-:]{1,100}\Z")
USER_OK = re.compile(r"^[a-z_][a-z0-9_-]{0,31}\Z")
REMOTO = "python3 ~/BlockHost/novamc.py"
ARCHIVOS_REMOTOS = ("perfil.py", "enlaces.py", "servidores.py", "avance.py", "arranques.py", "java_propio.py", "novamc.py", "respaldo.py", "lugares.py", "nube.py", "sin_secretos.py", "seguridad.sh", "instalar-respaldos.sh", "instalar_mod.py", "restaurar.sh", "mundos_mods.py", "memoria.py", "respaldo_diario.py", "horarios.py", "horarios_systemd.py", "entrada_systemd.py", "instalar_servidor.py", "reemplazo.py", "despertador.py", "alerta_discord.py", "rcon_local.py", "privado.py", "fluidez.py", "tunel.py", "internet.py", "extras.py", "modpack.py", "router.py", "traer.py", "aparte.py", "empacar.py", "cambio_version.py", "bedrock.py", "bedrock_puertos.py", "datapack.py", "archivos.py", "preparar.py")
PUEDE_LOCAL = SISTEMA == "linux" and os.path.isdir("/run/systemd/system")     # la app corre en la PC del servidor
PUEDE_WINDOWS = SISTEMA == "windows"          # el servidor corre en esta misma PC con Windows (sin Linux)
NO_WIN = "Esto todavía no funciona cuando el servidor está en Windows."
# algo que la pantalla de una version mas nueva pide y esta copia no conoce
OPCION_RARA = "BlockDeck no conoce esa opción. Actualízalo en todas tus PCs."
try:
    USUARIO_LOCAL = getpass.getuser()
except Exception:
    USUARIO_LOCAL = ""
DIMENSIONES = {"overworld": "minecraft:overworld", "nether": "minecraft:the_nether", "end": "minecraft:the_end"}
RESPALDO_OK = re.compile(r"^novamc-\d{4}-\d{2}-\d{2}_\d{4}\.tar\.gz\Z")
MUNDO_EMPACADO_OK = re.compile(r"^mundo-para-llevar-[0-9a-f]{16}\.zip\Z")          # lo hace minipc/empacar.py: un mundo entero, para bajarlo a otra PC
MAC_OK = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}\Z")
MUNDO_OK = re.compile(r"^[A-Za-z0-9_\-]{1,40}\Z")
JAR_OK = re.compile(r"^[\w.+\-]{1,120}\.jar\Z")
SLUG_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_]{1,63}\Z")
SEMILLA_OK = re.compile(r"^-?[A-Za-z0-9_ ]{0,40}\Z")
TIPOS_MUNDO = ("normal", "plano", "grandes", "amplificado")
CATEGORIAS_MODS = ("optimization", "utility", "management", "game-mechanics", "adventure", "worldgen",
                   "storage", "technology", "magic", "social", "decoration", "equipment", "food", "mobs", "economy", "minigame", "transportation")
GM = "python3 ~/BlockHost/mundos_mods.py"
AJUSTES_OK = {"motd", "difficulty", "gamemode", "force-gamemode", "pvp", "allow-flight", "hardcore", "allow-nether",
              "enable-command-block", "spawn-monsters", "spawn-animals", "spawn-npcs", "max-players",
              "spawn-protection", "view-distance", "simulation-distance", "player-idle-timeout",
              "resource-pack", "resource-pack-sha1", "require-resource-pack"}
REGLAS_OK = {"keep_inventory", "keepInventory", "mob_griefing", "mobGriefing", "advance_time", "doDaylightCycle",
             "advance_weather", "doWeatherCycle", "spawn_mobs", "doMobSpawning", "pvp", "fire_damage", "fireDamage",
             "fall_damage", "fallDamage", "immediate_respawn", "doImmediateRespawn",
             "players_sleeping_percentage", "playersSleepingPercentage"}
MODOS_JUEGO = ("survival", "creative", "adventure", "spectator")
OPERACION = threading.Lock()     # un solo cambio grande (mundo, mods, respaldo...) a la vez: se toma con diario.operacion()
COPIAS_PC = _carpeta_copias()
DEFAULT = {"host": "", "usuario": "", "nombre_mensajes": "Servidor", "modo": "remoto"}


def _con_paciencia(hacer):
    """En Windows el antivirus u otra ventana puede tener el archivo un instante: se insiste un poco."""
    for _ in range(9):
        try:
            return hacer()
        except PermissionError:
            time.sleep(0.05)
    return hacer()


NO_SE_PUEDE_LEER = "Otro programa no deja leer los datos de BlockDeck. Espera un momento y prueba otra vez."


def cargar(ruta, defecto):
    """Lo guardado, o `defecto` si no hay nada. Un archivo dañado se aparta (ruta.danado) para no escribir encima de el.
    Si existe pero no se deja leer (el antivirus, otro programa) es un error: con el defecto, el siguiente guardar lo pisaria."""
    def leer():
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    try:
        datos = _con_paciencia(leer)
        if defecto is None or isinstance(datos, type(defecto)):
            return datos
    except (FileNotFoundError, NotADirectoryError):
        return defecto
    except PermissionError as e:
        anotar(f"{os.path.basename(ruta)} no se pudo leer: {e}")
        raise PermissionError(NO_SE_PUEDE_LEER) from e
    except ValueError:
        pass
    try:
        os.replace(ruta, ruta + ".danado")
        anotar(f"{os.path.basename(ruta)} estaba dañado: se aparto como {os.path.basename(ruta)}.danado")
    except OSError as e:
        anotar(f"{os.path.basename(ruta)} esta dañado y no se pudo apartar: {e}")
    return defecto


def guardar(ruta, datos, privado=False):
    """Se escribe aparte, se manda al disco y se cambia de una vez: si se va la luz queda entero el de antes o el nuevo.
    privado: nace ya solo para este usuario (600), sin pasar un momento con los permisos de siempre."""
    tmp = f"{ruta}.{os.getpid()}-{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", opener=lambda r, fl: os.open(r, fl, 0o600)) if privado else open(tmp, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        _con_paciencia(lambda: os.replace(tmp, ruta))
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


MAX_LOG = 1_000_000


def rotar(ruta, maximo=MAX_LOG):
    """Un registro que ya paso de `maximo` bytes empieza de nuevo; se guarda solo el anterior."""
    try:
        if os.path.getsize(ruta) > maximo:
            os.replace(ruta, ruta + ".anterior")
    except OSError:                       # todavia no existe, u otro proceso lo tiene abierto: la proxima vez
        pass


def para_la_persona(e):
    """Lo que se enseña de un error. Los nuestros son frases con su punto; los del sistema ("[Errno 13]...", "'clave'") solo van al registro."""
    texto = str(e).strip()
    if texto.endswith((".", "?", "!")) and not re.search(r"Errno|WinError|urlopen|Traceback|\bat 0x", texto):
        return texto[:300]
    anotar(f"error: {type(e).__name__}: {texto[:300]}")
    return "Algo salió mal. Prueba otra vez."


def anotar(texto):
    """Registro de acciones (nunca incluye contrasenas)."""
    rotar(LOG_F)
    try:
        with open(LOG_F, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {texto}\n")
    except OSError:                       # disco lleno o registro tapado: lo que se hizo ya esta hecho, no se corta por no poder anotarlo
        pass


CONFIG = {**DEFAULT, **cargar(CONFIG_F, {})}
CONFIG_LOCK = threading.Lock()


def poner_config(quitar=(), **cambios):
    """Cambia CONFIG y lo guarda con el candado, y guarda una copia: otro hilo que lo cambie a la vez no deja un archivo a medias."""
    with CONFIG_LOCK:
        CONFIG.update(cambios)
        for clave in quitar:
            CONFIG.pop(clave, None)
        guardar(CONFIG_F, dict(CONFIG))
