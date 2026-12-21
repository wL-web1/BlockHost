"""
BlockHost - servidor local de la app (Windows, Linux o Mac).

Abre una ventana tipo app (Edge/Chrome en modo --app) con la interfaz web de ./web
y habla con la PC del servidor por SSH (modo remoto) o directamente si la app corre
en la propia PC del servidor (modo local). Todo se queda en esta computadora:

  * Solo escucha en 127.0.0.1 (nadie de la red puede entrar).
  * Cada sesion tiene un token aleatorio; sin el token la API no responde.
  * Se revisa el encabezado Host/Origin (protege contra paginas web maliciosas).
  * La contrasena de la PC del servidor solo vive en memoria; nunca se guarda en disco.
  * La llave SSH de la PC del servidor se verifica (known_hosts); si cambia, no se conecta.
  * Todas las acciones validan sus datos y quedan anotadas en acciones.log.
"""
import base64, getpass, hashlib, ipaddress, struct, hmac, json, os, re, secrets, shlex, shutil, socket, subprocess, sys, threading, time
import http.client, ssl, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.3.0"
REPO = "wL-web1/BlockHost"          # aqui se publican las versiones nuevas (GitHub Releases)
ASSET_WINDOWS = "BlockHost-windows.zip"
SISTEMA = "windows" if os.name == "nt" else "mac" if sys.platform == "darwin" else "linux"
PROTOCOLO = 1                       # cambia si el controlador y el agente dejan de entenderse

try:
    import paramiko
    import activar_remoto, descubrir, pareo     # no importan servidor (ver agente.py); pareo usa spake2
    from hijos import entorno_hijo              # los programas del sistema no usan las librerias del paquete
except ImportError as _e:
    _falta = "spake2" if "spake2" in str(_e) else "paramiko"
    _aviso = f"Falta la libreria {_falta}.\n\nAbre la terminal y ejecuta:\npython -m pip install {_falta}"
    if SISTEMA == "windows":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, _aviso, "BlockHost", 0x10)
    else:
        print("BlockHost: " + _aviso, file=sys.stderr)
    sys.exit(1)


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
    return os.path.join(docs, "BlockHost respaldos")


# Como programa (.exe) los archivos estan junto al ejecutable; como script, junto a este archivo.
BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
RAIZ = os.path.dirname(BASE)
MINIPC = os.path.join(RAIZ, "minipc")
_LOCAL = _carpeta_base()
DATOS = os.path.join(_LOCAL, "BlockHost")
if not os.path.isdir(DATOS) and os.path.isdir(os.path.join(_LOCAL, "NovaMC")):    # antes se llamaba NovaMC
    shutil.copytree(os.path.join(_LOCAL, "NovaMC"), DATOS, ignore=shutil.ignore_patterns("app.lock"))
os.makedirs(DATOS, exist_ok=True)
CONFIG_F = os.path.join(DATOS, "config.json")
TAREAS_F = os.path.join(DATOS, "tareas.json")
LOCK_F = os.path.join(DATOS, "app.lock")
LOG_F = os.path.join(DATOS, "acciones.log")
KNOWN_HOSTS = os.path.join(os.path.expanduser("~"), ".ssh", "known_hosts")

TOKEN = secrets.token_urlsafe(32)
SERVICIOS = ("minecraft", "playit", "viaproxy")
NOMBRE_OK = re.compile(r"^\.?[A-Za-z0-9_]{1,16}$")
HOST_OK = re.compile(r"^[A-Za-z0-9.\-:]{1,100}$")
USER_OK = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
REMOTO = "python3 ~/BlockHost/novamc.py"
ARCHIVOS_REMOTOS = ("novamc.py", "respaldo.py", "seguridad.sh", "instalar-respaldos.sh", "instalar_mod.py", "restaurar.sh", "mundos_mods.py", "memoria.py", "instalar_servidor.py", "despertador.py", "alerta_discord.py", "rcon_local.py")
PUEDE_LOCAL = SISTEMA == "linux" and os.path.isdir("/run/systemd/system")     # la app corre en la PC del servidor
PUEDE_WINDOWS = SISTEMA == "windows"          # el servidor corre en esta misma PC con Windows (sin Linux)
NO_WIN = "Esto todavia no esta disponible cuando el servidor corre en Windows."
try:
    USUARIO_LOCAL = getpass.getuser()
except Exception:
    USUARIO_LOCAL = ""
DIMENSIONES = {"overworld": "minecraft:overworld", "nether": "minecraft:the_nether", "end": "minecraft:the_end"}
ACCIONES_LEDGER = ("block-break", "block-place", "block-change", "item-insert", "item-remove", "entity-killed")
TIEMPO_OK = re.compile(r"^(\d{1,4}[smhdw]){1,4}$")
RESPALDO_OK = re.compile(r"^novamc-\d{4}-\d{2}-\d{2}_\d{4}\.tar\.gz$")
MAC_OK = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
MUNDO_OK = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")
JAR_OK = re.compile(r"^[\w.+\-]{1,120}\.jar$")
SLUG_OK = re.compile(r"^[a-z0-9\-]{2,40}$")
SEMILLA_OK = re.compile(r"^-?[A-Za-z0-9_ ]{0,40}$")
TIPOS_MUNDO = ("normal", "plano", "grandes", "amplificado")
CATEGORIAS_MODS = ("optimization", "utility", "management", "game-mechanics", "adventure", "worldgen",
                   "storage", "technology", "magic", "social", "decoration", "equipment", "food", "mobs")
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
OPERACION = threading.Lock()     # un solo cambio grande (mundo o mods) a la vez
COPIAS_PC = _carpeta_copias()
DEFAULT = {"host": "", "usuario": "", "nombre_mensajes": "Servidor", "modo": "remoto"}


def cargar(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def guardar(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
    os.replace(tmp, ruta)


CONFIG = {**DEFAULT, **cargar(CONFIG_F, {})}


def anotar(texto):
    """Registro de acciones (nunca incluye contrasenas)."""
    with open(LOG_F, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {texto}\n")


# ---------------------------------------------------------------- SSH
class HuellaNueva(Exception):
    def __init__(self, huella):
        self.huella = huella


class Politica(paramiko.MissingHostKeyPolicy):
    """Equipo desconocido: solo se acepta si el usuario confirmo esa huella exacta."""
    def __init__(self, aceptada):
        self.aceptada = aceptada

    def missing_host_key(self, client, hostname, key):
        huella = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        if not self.aceptada or not hmac.compare_digest(self.aceptada, huella):
            raise HuellaNueva(huella)
        client.get_host_keys().add(hostname, key.get_name(), key)
        os.makedirs(os.path.dirname(KNOWN_HOSTS), exist_ok=True)
        with open(KNOWN_HOSTS, "a", encoding="utf-8") as f:
            f.write(f"{hostname} {key.get_name()} {key.get_base64()}\n")


class _Comun:
    """Lo que hacen igual la sesion remota (SSH) y la local: todo pasa por ejecutar()."""
    modo = None

    def root(self, comando, extra=""):
        """sudo -k obliga a pedir la contrasena siempre (asi stdin es predecible)."""
        return self.ejecutar(f"sudo -k -S -p '' {comando}", entrada=self._pw + "\n" + extra)

    def json_remoto(self, args):
        codigo, out, err = self.ejecutar(f"{REMOTO} {args}")
        try:
            return json.loads(out)
        except ValueError:
            raise RuntimeError((err or out or f"codigo {codigo}").strip()[:300])

    def sincronizar(self):
        """Copia a ~/BlockHost de la PC del servidor la version actual de los scripts si cambiaron."""
        _, out, _ = self.ejecutar("if [ -d ~/NovaMC ] && [ ! -L ~/NovaMC ] && [ ! -e ~/BlockHost ]; then mv ~/NovaMC ~/BlockHost && ln -s BlockHost ~/NovaMC; fi; "
                                  "mkdir -p ~/BlockHost && cd ~/BlockHost && sha256sum " + " ".join(ARCHIVOS_REMOTOS) + " 2>/dev/null")
        remotos = {l.split()[1].lstrip("*"): l.split()[0] for l in out.splitlines() if len(l.split()) == 2}
        subidos = []
        for nombre in ARCHIVOS_REMOTOS:
            local = os.path.join(MINIPC, nombre)
            if not os.path.exists(local):
                continue
            with open(local, "rb") as f:
                datos = f.read().replace(b"\r\n", b"\n")
            if hashlib.sha256(datos).hexdigest() != remotos.get(nombre):
                self.escribir_bytes(f"BlockHost/{nombre}", datos, 0o755)
                subidos.append(nombre)
        if subidos:
            anotar(f"sincronizado en la PC del servidor: {', '.join(subidos)}")
        return subidos

    def guardar_macs(self):
        """Anota las direcciones MAC de la PC del servidor para poder prenderla con Wake-on-LAN."""
        _, out, _ = self.ejecutar("for i in /sys/class/net/*; do n=${i##*/}; [ \"$n\" = lo ] || "
                                  "echo \"$n $(cat $i/address) $(cat $i/operstate)\"; done")
        macs = []
        for l in out.splitlines():
            p = l.split()
            if len(p) == 3 and MAC_OK.match(p[1]) and p[1] != "00:00:00:00:00:00":
                macs.append({"interfaz": p[0], "mac": p[1], "activa": p[2] == "up",
                             "wifi": p[0].startswith(("wl", "wlan"))})
        if macs:
            CONFIG["macs"] = macs
            CONFIG["macs_de"] = CONFIG.get("host")      # de que servidor son (para "Como entrar")
            guardar(CONFIG_F, CONFIG)

    def cambiar_pw(self, nueva):
        self._pw = nueva


class Sesion(_Comun):
    """Modo remoto: la app corre en otra computadora y entra por SSH."""
    modo = "remoto"

    def __init__(self):
        self.cli = None
        self.host = self.usuario = self._pw = None
        self.lock = threading.Lock()

    @property
    def conectado(self):
        return self.cli is not None and self.cli.get_transport() is not None and self.cli.get_transport().is_active()

    def conectar(self, host, usuario, pw, huella=None):
        cli = paramiko.SSHClient()
        if os.path.exists(KNOWN_HOSTS):
            cli.load_host_keys(KNOWN_HOSTS)
        cli.set_missing_host_key_policy(Politica(huella))
        cli.connect(host, username=usuario, password=pw, timeout=10, look_for_keys=False, allow_agent=False)
        self.cerrar()
        self.cli, self.host, self.usuario, self._pw = cli, host, usuario, pw

    def cerrar(self):
        if self.cli:
            try:
                self.cli.close()
            except Exception:
                pass
        self.cli, self._pw = None, None

    def ejecutar(self, comando, entrada=None, timeout=60):
        if not self._pw:
            raise PermissionError("No hay sesion")
        with self.lock:
            for intento in range(2):
                try:
                    if not self.conectado:
                        self.conectar(self.host, self.usuario, self._pw)
                    i, o, e = self.cli.exec_command(comando, timeout=timeout)
                    if entrada is not None:
                        i.write(entrada)
                        i.flush()
                    i.channel.shutdown_write()
                    salida = o.read().decode("utf-8", "replace")
                    error = e.read().decode("utf-8", "replace")
                    return o.channel.recv_exit_status(), salida, error
                except (paramiko.SSHException, OSError, EOFError):
                    self.cli = None
                    if intento:
                        raise

    def _con_sftp(self, hacer):
        """Abre SFTP, ejecuta hacer(sftp, casa) y lo cierra. Las rutas relativas son desde la carpeta personal."""
        self.ejecutar("true")      # asegura que la conexion este viva
        with self.lock:
            sftp = self.cli.open_sftp()
            try:
                return hacer(sftp, sftp.normalize("."))
            finally:
                sftp.close()

    @staticmethod
    def _ruta(casa, ruta):
        return ruta if ruta.startswith("/") else f"{casa}/{ruta}"

    def bajar(self, ruta, destino_local):
        self._con_sftp(lambda s, casa: s.get(self._ruta(casa, ruta), destino_local))

    def leer_bytes(self, ruta):
        def leer(s, casa):
            with s.file(self._ruta(casa, ruta), "rb") as f:
                return f.read()
        return self._con_sftp(leer)

    def escribir_bytes(self, ruta, datos, modo=None):
        def escribir(s, casa):
            destino = self._ruta(casa, ruta)
            with s.file(destino, "wb") as f:
                f.write(datos)
            if modo is not None:
                s.chmod(destino, modo)
        self._con_sftp(escribir)


class SesionLocal(_Comun):
    """Modo local: la app corre EN la PC Linux del servidor. Sin SSH: bash -c y sudo con la contrasena."""
    modo = "local"

    def __init__(self):
        self.cli = None
        self.host, self.usuario, self._pw = "127.0.0.1", USUARIO_LOCAL, None
        self.casa = os.path.expanduser("~")
        self.lock = threading.Lock()

    @property
    def conectado(self):
        return self._pw is not None

    def conectar(self, pw):
        """Comprueba la contrasena de Linux del usuario actual con sudo."""
        try:
            r = subprocess.run(["sudo", "-k", "-S", "-p", "", "true"], input=(pw + "\n").encode("utf-8"),
                               capture_output=True, timeout=30, cwd=self.casa, env=entorno_hijo())
        except FileNotFoundError:
            raise PermissionError("Este equipo no tiene sudo.")
        if r.returncode:
            if b"sudoers" in r.stderr:
                raise PermissionError(f"El usuario {self.usuario} no puede usar sudo (no es administrador).")
            raise PermissionError("Contrasena incorrecta")
        self._pw = pw

    def cerrar(self):
        self._pw = None

    def ejecutar(self, comando, entrada=None, timeout=60):
        if not self._pw:
            raise PermissionError("No hay sesion")
        try:
            r = subprocess.run(["bash", "-c", comando], input=(entrada or "").encode("utf-8"),
                               capture_output=True, timeout=timeout, cwd=self.casa, env=entorno_hijo())
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"El comando tardo mas de {timeout} s")
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def _ruta(self, ruta):
        return ruta if os.path.isabs(ruta) else os.path.join(self.casa, ruta)

    def bajar(self, ruta, destino_local):
        shutil.copyfile(self._ruta(ruta), destino_local)

    def leer_bytes(self, ruta):
        with open(self._ruta(ruta), "rb") as f:
            return f.read()

    def escribir_bytes(self, ruta, datos, modo=None):
        destino = self._ruta(ruta)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino + ".nuevo", "wb") as f:
            f.write(datos)
        if modo is not None:
            os.chmod(destino + ".nuevo", modo)
        os.replace(destino + ".nuevo", destino)


def script_cmd(nombre, *args):
    """Comando para correr un script de minipc/ en esta PC (en el .exe: BlockHost.exe --script nombre)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--script", nombre, *args]
    return [sys.executable, os.path.join(MINIPC, nombre), *args]


def _winsrv():
    """Modulos de minipc/ que manejan el servidor en Windows (prender, apagar, RCON, informes)."""
    if MINIPC not in sys.path:
        sys.path.insert(0, MINIPC)
    import winsrv
    import novamc
    novamc.CONFIG["server_dir"] = winsrv.DIR
    novamc.CONFIG["puerto_java"] = winsrv._puerto_juego()      # si no es 25565, Inicio decia que no estaba en linea
    return winsrv


AGENTE_LOCAL_F = os.path.join(DATOS, "agente-local.json")


def _agente_local():
    """Datos para hablar con el agente de esta PC ({"puerto","huella","credencial"}) si esta vivo; si no, None."""
    try:
        with open(AGENTE_LOCAL_F, encoding="utf-8") as f:
            d = json.load(f)
        if not (isinstance(d, dict) and isinstance(d.get("puerto"), int) and d.get("huella") and d.get("credencial")):
            return None
        socket.create_connection(("127.0.0.1", d["puerto"]), timeout=1).close()
        return d
    except (OSError, ValueError):
        return None


HUELLA_OK = re.compile(r"^[0-9a-f]{64}$")


def _huella_normal(h):
    """Huella guardada en hex (sha256 del certificado) o None si no es valida."""
    h = str(h or "").replace(":", "").lower()
    return h if HUELLA_OK.match(h) else None


def _misma_huella(vista, guardada):
    return guardada is not None and hmac.compare_digest(vista.encode("ascii"), guardada.encode("ascii"))


def _tls_agente(ip, puerto, timeout=10):
    """Conexion TLS con un agente (certificado propio: no se valida la cadena, se devuelve su huella para
    compararla a mano ANTES de mandar nada). -> (conexion abierta, huella hex). Errores de red: OSError."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    con = http.client.HTTPSConnection(ip, puerto, context=ctx, timeout=timeout)
    try:
        con.connect()
        return con, hashlib.sha256(con.sock.getpeercert(binary_form=True)).hexdigest()
    except BaseException:
        con.close()
        raise


REINICIAR_AGENTE = "Cierra BlockHost por completo (tambien el icono junto al reloj) y vuelve a abrirlo."


def _post_codigo(d):
    """Un POST /api/agente/codigo al agente por 127.0.0.1. -> (status, cuerpo dict). Huella distinta: RuntimeError."""
    con, huella = _tls_agente("127.0.0.1", d["puerto"])
    try:
        if not _misma_huella(huella, _huella_normal(d["huella"])):
            raise RuntimeError("El programa que contesto no es el agente de BlockHost. " + REINICIAR_AGENTE)
        con.request("POST", "/api/agente/codigo", body=b"{}",
                    headers={CABECERA_AGENTE: d["credencial"], "Content-Type": "application/json"})
        r = con.getresponse()
        try:
            cuerpo = json.loads(r.read().decode("utf-8") or "{}")
        except ValueError:
            cuerpo = {}
        return r.status, cuerpo if isinstance(cuerpo, dict) else {}
    finally:
        con.close()


def _pedir_codigo_local(d, releer=None):
    """Pide un codigo al agente de esta PC, comprobando que el certificado es el suyo (huella).
    Si no acepta la credencial (401) se vuelve a leer agente-local.json una vez: el agente pudo reescribirlo."""
    st, cuerpo = _post_codigo(d)
    if st == 401:
        nuevo = (releer or _agente_local)()
        if nuevo and nuevo.get("credencial") != d.get("credencial"):
            st, cuerpo = _post_codigo(nuevo)
    if st == 200 and cuerpo.get("codigo"):
        return str(cuerpo["codigo"])
    if st == 401:
        raise RuntimeError("El agente de esta PC no reconoce a esta ventana (quedo uno viejo abierto). " + REINICIAR_AGENTE)
    if st == 200:
        raise RuntimeError("El agente de esta PC contesto sin codigo (puede ser una version vieja). " + REINICIAR_AGENTE)
    raise RuntimeError(f"El agente de esta PC dio un error ({st}) al crear el codigo. Prueba otra vez; si sigue, "
                       + REINICIAR_AGENTE[0].lower() + REINICIAR_AGENTE[1:])


def activar_agente_windows(w=None, pedir=None, espera_s=15):
    """Deja el agente listo en esta PC (arranca con Windows, firewall, en marcha) y devuelve un codigo para emparejar otra PC."""
    try:
        w = w or _winsrv()
        if not w.firewall_agente_ok():          # si ya esta todo bien no se pide permiso; si algo falta o lo bloquea, se arregla
            try:
                w.abrir_firewall()
            except RuntimeError as e:
                return {"ok": False, "error": str(e)}
            if not w.firewall_agente_ok():
                return {"ok": False, "error": "Windows no dejo abrir la conexion. Acepta el permiso e intenta otra vez."}
        w.poner_inicio_agente(True)             # solo con el firewall listo (si no, cada inicio traeria el aviso y los bloqueos)
        d = _agente_local()
        if not d:
            try:
                os.remove(AGENTE_LOCAL_F)          # datos viejos de un agente que ya no esta
            except OSError:
                pass
            w.lanzar_agente()
            fin = time.time() + espera_s
            while not d and time.time() < fin:
                time.sleep(0.3)
                d = _agente_local()
        if not d:
            return {"ok": False, "error": "El agente no arranco. Prueba otra vez en un momento."}
        codigo = (pedir or _pedir_codigo_local)(d)
        return {"ok": True, "codigo": codigo, "nombre": socket.gethostname(), "expira_s": 300}
    except OSError as e:                         # el agente no contesto bien por la red local (cerrado a medias, colgado)
        anotar(f"activar agente: sin respuesta del agente local ({type(e).__name__}: {e})")
        return {"ok": False, "error": "No se pudo hablar con el agente de esta PC. " + REINICIAR_AGENTE}
    except Exception as e:
        anotar(f"activar agente: {e}")
        return {"ok": False, "error": str(e) if isinstance(e, RuntimeError) else "No se pudo activar el acceso desde otras PCs."}


class SesionWindows(_Comun):
    """Modo Windows: el servidor corre en esta PC como un proceso de Java. No hay bash ni sudo:
    los scripts de BlockHost se corren directo y lo demas responde 'todavia no disponible'."""
    modo = "windows"

    def __init__(self):
        self.cli = None
        self.host, self.usuario, self._pw = "127.0.0.1", USUARIO_LOCAL, ""
        self.casa = os.path.expanduser("~")
        self.lock = threading.Lock()

    @property
    def conectado(self):
        return self._pw is not None

    def conectar(self, pw=None):
        self._pw = ""

    def cerrar(self):
        self._pw = None

    def sincronizar(self):
        return []           # los scripts se usan directo desde minipc/

    def guardar_macs(self):
        pass

    def ejecutar(self, comando, entrada=None, timeout=60):
        if self._pw is None:
            raise PermissionError("No hay sesion")
        m = re.match(r"^python3 ~/BlockHost/([A-Za-z0-9_]+\.py)((?:\s.*)?)$", comando.strip(), re.S)
        if not m or not os.path.isfile(os.path.join(MINIPC, m.group(1))):
            return 1, "", NO_WIN
        try:
            r = subprocess.run(script_cmd(m.group(1), *shlex.split(m.group(2) or "")), input=(entrada or "").encode("utf-8"),
                               capture_output=True, timeout=timeout, cwd=self.casa, creationflags=0x08000000,
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})      # sin esto los acentos llegan rotos
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"El comando tardo mas de {timeout} s")
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def root(self, comando, extra=""):
        return 1, "", NO_WIN

    def json_remoto(self, args):
        if args == "--json":
            return estado_windows()
        if args == "--jugadores --json":
            _winsrv()
            import novamc
            return novamc.info_jugadores()
        raise RuntimeError(NO_WIN)

    def _ruta(self, ruta):
        ruta = ruta[2:] if ruta.startswith("~/") else ruta
        return ruta if os.path.isabs(ruta) else os.path.join(self.casa, ruta)

    def bajar(self, ruta, destino_local):
        shutil.copyfile(self._ruta(ruta), destino_local)

    def leer_bytes(self, ruta):
        with open(self._ruta(ruta), "rb") as f:
            return f.read()

    def escribir_bytes(self, ruta, datos, modo=None):
        destino = self._ruta(ruta)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino + ".nuevo", "wb") as f:
            f.write(datos)
        os.replace(destino + ".nuevo", destino)


class HuellaCambiada(Exception):
    """El certificado de la PC del servidor no es el que se guardo al emparejar (como la llave SSH cambiada)."""
    def __init__(self, huella):
        super().__init__("la huella cambio")
        self.huella = huella


CABECERA_AGENTE = "X-BlockHost-Credencial"
NO_AGENTE = "Esto se hace en la PC del servidor."
CONOCIDOS = pareo.ServidoresConocidos(os.path.join(DATOS, "servidores-agente.json"))


class SesionAgente(_Comun):
    """Modo agente: la PC del servidor tiene BlockHost en segundo plano y esta app le reenvia las /api/*
    por TLS (certificado fijado por su huella) con la credencial que dio al emparejar."""
    modo = "agente"

    def __init__(self, info):
        self.cli = None
        self.id, self.nombre = info["id"], info.get("nombre") or ""
        self.ip, self.puerto = info["ip"], int(info["puerto"])
        self.huella = _huella_normal(info.get("huella"))      # None (no valida) -> nunca conecta
        self._credencial = info["credencial"]
        self.macs = info.get("macs") or []
        self.host, self.usuario, self._pw = self.ip, "", None
        self.modo_real = None
        self.protocolo = None

    @property
    def conectado(self):
        return self._pw is not None

    def _conexion(self, timeout):
        """Conexion TLS ya comprobada: la huella se compara ANTES de mandar la credencial."""
        try:
            con, vista = _tls_agente(self.ip, self.puerto, timeout=5)
        except (OSError, ValueError) as e:
            raise ConnectionError(f"No se pudo conectar con {self.ip}: {e}") from e
        if not _misma_huella(vista, self.huella):
            con.close()
            raise HuellaCambiada(vista)
        con.sock.settimeout(timeout)
        return con

    def pedir(self, metodo, ruta, cuerpo=None, timeout=60):
        """-> (codigo, tipo, cuerpo) tal cual los da el agente."""
        r = self._pedir(metodo, ruta, cuerpo, timeout)
        if self.id == "local" and self.sin_acceso(r[0], r[2]) and self._releer_local():
            r = self._pedir(metodo, ruta, cuerpo, timeout)         # el agente de esta PC se reinicio: una vez mas
        return r

    def _releer_local(self):
        """Toma la credencial nueva de agente-local.json (misma huella). -> True si cambio."""
        nueva = sesion_agente_local()
        if nueva is None or nueva.huella != self.huella or nueva._credencial == self._credencial:
            return False
        self._credencial, self.puerto = nueva._credencial, nueva.puerto
        return True

    def _pedir(self, metodo, ruta, cuerpo, timeout):
        con = self._conexion(timeout)
        try:
            cab = {CABECERA_AGENTE: self._credencial}
            if metodo == "POST":
                cab["Content-Type"] = "application/json"
            con.request(metodo, ruta, body=(cuerpo or b"{}") if metodo == "POST" else None, headers=cab)
            r = con.getresponse()
            return r.status, r.getheader("Content-Type") or "application/json; charset=utf-8", r.read()
        except (OSError, http.client.HTTPException) as e:
            raise ConnectionError(f"La PC del servidor no contesto: {e}") from e
        finally:
            con.close()

    @staticmethod
    def sin_acceso(codigo, cuerpo):
        """401 {"error":"sin_acceso"} = le quitaron el acceso a esta PC (sin_sesion es otra cosa)."""
        if codigo != 401:
            return False
        try:
            return json.loads(cuerpo).get("error") == "sin_acceso"
        except (ValueError, AttributeError):
            return False

    def conectar(self):
        codigo, _, cuerpo = self.pedir("GET", "/api/sesion", timeout=15)
        if self.sin_acceso(codigo, cuerpo):
            raise PermissionError("sin_acceso")
        if codigo != 200:
            raise ConnectionError(f"La PC del servidor respondio con error {codigo}")
        try:
            info = json.loads(cuerpo)
            self.modo_real, self.protocolo = info.get("modo"), info.get("protocolo")
        except (ValueError, AttributeError):
            raise ConnectionError("La PC del servidor dio una respuesta rara")
        self._pw = ""                            # los chequeos de siempre (SESION._pw is None) pasan

    def cerrar(self):
        self._pw = None

    def bajar(self, ruta, destino_local):
        archivo = ruta.rsplit("/", 1)[-1]
        con = self._conexion(1800)
        try:
            con.request("GET", "/api/agente/bajar?archivo=" + urllib.parse.quote(archivo),
                        headers={CABECERA_AGENTE: self._credencial})
            r = con.getresponse()
            if r.status != 200:
                cuerpo = r.read(4000)
                if self.sin_acceso(r.status, cuerpo):
                    self.cerrar()
                    raise PermissionError("Ya no tienes acceso a esta PC.")
                try:
                    error = json.loads(cuerpo).get("error")
                except (ValueError, AttributeError):
                    error = None
                raise RuntimeError(error or f"No se pudo copiar el respaldo (error {r.status}).")
            with open(destino_local, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
        finally:
            con.close()

    # lo demas lo hace el agente (las rutas se le reenvian); aqui solo responde "no"
    def sincronizar(self):
        return []

    def guardar_macs(self):
        pass

    def ejecutar(self, comando, entrada=None, timeout=60):
        if self._pw is None:
            raise PermissionError("No hay sesion")
        return 1, "", NO_AGENTE

    def json_remoto(self, args):
        raise RuntimeError(NO_AGENTE)

    def leer_bytes(self, ruta):
        raise RuntimeError(NO_AGENTE)

    def escribir_bytes(self, ruta, datos, modo=None):
        raise RuntimeError(NO_AGENTE)


def sesion_agente_local():
    """SesionAgente con el agente de esta misma PC (agente-local.json), sin conectar; None si no esta vivo."""
    d = _agente_local()
    if not d:
        return None
    return SesionAgente({"id": "local", "nombre": socket.gethostname(), "ip": "127.0.0.1", "puerto": d["puerto"],
                         "huella": d["huella"], "credencial": d["credencial"]})


def elegir_sesion_inicial():
    """Un solo cerebro: si el agente de esta PC vive, la ventana lo usa a el (nunca abre una sesion propia).
    -> SesionAgente conectada, o None si no hay agente local."""
    try:
        s = sesion_agente_local()
        if s is None:
            return None
        s.conectar()
        return s
    except Exception as e:                # huella no valida o cambiada, sin acceso, sin red: nunca tumbar main()
        try:
            anotar(f"agente de esta PC: no se pudo usar ({type(e).__name__})")
        except OSError:
            pass
        return None


def buscar_agentes():
    """PCs con BlockHost en la red (descubrimiento UDP), sin el agente de esta misma PC."""
    propio = cargar(os.path.join(DATOS, "agente.json"), {})
    propio = propio.get("id") if isinstance(propio, dict) else None
    return [a for a in descubrir.buscar() if a.get("id") != propio]


def _id_pc():
    """Id fijo de esta PC para que el agente la reconozca (no es secreto)."""
    if not (isinstance(CONFIG.get("id_pc"), str) and re.fullmatch(r"[0-9a-f]{32}", CONFIG["id_pc"])):
        CONFIG["id_pc"] = secrets.token_hex(16)
        guardar(CONFIG_F, CONFIG)
    return CONFIG["id_pc"]


def _emparejar_con(ip, puerto, codigo, id_esperado=None):
    """SPAKE2 con el agente en ip:puerto, ligado a la huella de ESTA conexion TLS. -> dict de respuesta."""
    sin_red = {"error": "No se pudo conectar con esa PC. Revisa que las dos esten prendidas y en la misma red."}
    huella_vista = [None]

    def llamar(ruta, datos):
        con, vista = _tls_agente(ip, puerto)
        try:
            if huella_vista[0] is None:
                huella_vista[0] = vista
            elif not _misma_huella(vista, huella_vista[0]):      # otro equipo a mitad del emparejamiento
                raise HuellaCambiada(vista)
            con.request("POST", ruta, body=json.dumps(datos).encode("utf-8"), headers={"Content-Type": "application/json"})
            r = con.getresponse()
            try:
                return r.status, json.loads(r.read(20000) or b"{}")
            except ValueError:
                return r.status, {}
        finally:
            con.close()

    pc = pareo.PareoControlador(codigo)
    try:
        st, r = llamar("/pareo/inicio", {"id_pc": _id_pc(), "nombre_pc": socket.gethostname()[:64] or "PC",
                                         "msg": base64.b64encode(pc.paso1()).decode("ascii")})
        if st == 409:
            return {"error": "Esa PC no tiene un codigo abierto o ya vencio. Pide uno nuevo."}
        if st == 429:
            return {"error": "Fallaste el código varias veces. Espera 10 minutos y pide uno nuevo."}
        if st != 200:
            return {"error": "Esa PC no quiso emparejarse. Pide un codigo nuevo e intenta otra vez."}
        prueba_c = pc.paso2(base64.b64decode(r["msg"]), huella_vista[0])
        st, r = llamar("/pareo/confirmar", {"sesion": r["sesion"], "prueba": base64.b64encode(prueba_c).decode("ascii")})
    except HuellaCambiada:
        anotar(f"ALERTA: el certificado de {ip} cambio a mitad del emparejamiento; cancelado")
        return {"error": "PELIGRO: otro equipo contesto a mitad del emparejamiento. No se conecto.", "huella": True}
    except (OSError, http.client.HTTPException):
        return sin_red
    except (KeyError, TypeError, ValueError):
        return {"error": "Esa PC dio una respuesta rara. No se conecto."}
    if st == 403:
        return {"error": "El codigo no es correcto. Revisa los numeros."}
    if st == 409:
        return {"error": "Esa PC no tiene un codigo abierto o ya vencio. Pide uno nuevo."}
    try:
        if st != 200 or not pc.verificar(base64.b64decode(r["prueba"])):
            raise ValueError
        datos = json.loads(pc.descifrar(base64.b64decode(r["datos"])))
        id_ag, cred = datos["id"], datos["credencial"]
        if not (isinstance(id_ag, str) and re.fullmatch(r"[A-Za-z0-9_\-]{1,64}", id_ag) and isinstance(cred, str) and cred):
            raise ValueError
    except Exception:
        anotar(f"ALERTA: no se pudo comprobar la PC {ip} al emparejar; cancelado")
        return {"error": "No se pudo comprobar que sea la PC correcta. No se conecto."}
    if id_esperado and id_ag != id_esperado:
        return {"error": "Contesto otra PC distinta a la elegida. No se conecto."}
    nombre = "".join(c for c in str(datos.get("nombre") or "") if c.isprintable()).strip()[:64] or ip
    macs = [m for m in datos.get("macs") or [] if isinstance(m, dict) and MAC_OK.match(str(m.get("mac", "")))]
    CONOCIDOS.guardar({"id": id_ag, "nombre": nombre, "huella": huella_vista[0], "ip": ip, "puerto": puerto,
                       "credencial": cred, "macs": macs})
    anotar(f"emparejada con la PC {nombre} ({ip})")
    return {"ok": True, "id": id_ag, "nombre": nombre}


def emparejar_agente(d):
    """POST /api/agente/emparejar {"codigo", "id"?, "ip"?, "puerto"?} -> (codigo_http, respuesta)."""
    codigo = pareo.normalizar_codigo(d.get("codigo")) if isinstance(d.get("codigo"), str) else None
    if codigo is None:
        return 400, {"error": "El código son 6 números"}
    id_ag, ip = d.get("id"), d.get("ip")
    if id_ag is not None and not isinstance(id_ag, str):
        return 400, {"error": "Datos no validos"}
    if ip:
        puerto = d.get("puerto", descubrir.PUERTO_TLS)
        if not (isinstance(ip, str) and HOST_OK.match(ip) and isinstance(puerto, int) and 0 < puerto < 65536):
            return 400, {"error": "Revisa la IP."}
        return 200, _emparejar_con(ip, puerto, codigo, id_ag)
    abiertos = [a for a in buscar_agentes() if a.get("codigo_abierto") and (not id_ag or a["id"] == id_ag)]
    if not abiertos:
        return 200, {"error": "No encontre ninguna PC con un codigo abierto. Revisa que las dos esten en la misma red."}
    if len(abiertos) > 1 and not id_ag:
        return 200, {"elegir": [{"id": a["id"], "nombre": a.get("nombre") or a["ip"]} for a in abiertos]}
    a = abiertos[0]
    return 200, _emparejar_con(a["ip"], int(a.get("puerto") or descubrir.PUERTO_TLS), codigo, a["id"])


def _olvidar_ultimo(id_ag=None):
    """La proxima vez no se entra sola a esa PC (salio a proposito, la olvido o le quitaron el acceso)."""
    if CONFIG.get("ultimo_agente") and (id_ag is None or CONFIG["ultimo_agente"] == id_ag):
        CONFIG.pop("ultimo_agente", None)
        guardar(CONFIG_F, CONFIG)


def entrar_agente(id_ag):
    """POST /api/login {"modo":"agente","id"} -> (codigo_http, respuesta). Si la IP guardada no contesta, se busca por id."""
    s = sesion_agente_local() if id_ag == "local" else None
    if s is None:
        info = CONOCIDOS.obtener(id_ag) if isinstance(id_ag, str) else None
        if not info:
            return 400, {"error": "No conozco esa PC. Emparejala otra vez con un codigo."}
        s = SesionAgente(info)
    peligro = (200, {"error": "PELIGRO: la PC del servidor no es la misma de antes (su huella cambio). Podria ser "
                              "otro equipo haciendose pasar por ella. No se conecto.", "huella": True})
    dormida = (200, {"error": "La PC del servidor esta apagada o en otra red.", "dormida": True, "puede_prender": bool(s.macs)})
    try:
        s.conectar()
    except HuellaCambiada:
        anotar(f"ALERTA: el certificado de la PC {s.nombre} ({s.ip}) cambio; conexion rechazada")
        return peligro
    except PermissionError:
        _olvidar_ultimo(s.id)
        return 401, {"error": "sin_acceso"}
    except ConnectionError:
        if s.id == "local":
            return dormida
        # en la red puede contestar mas de una PC con ese id (una podria ser falsa): se prueban todas
        vistos = [(a["ip"], int(a.get("puerto") or descubrir.PUERTO_TLS)) for a in buscar_agentes() if a.get("id") == s.id]
        vistos = [v for v in dict.fromkeys(vistos) if v != (s.ip, s.puerto)]
        falsa = False
        for ip, puerto in vistos:
            s.ip, s.host, s.puerto = ip, ip, puerto
            try:
                s.conectar()
                break
            except HuellaCambiada:
                anotar(f"ALERTA: {ip} contesto como la PC {s.nombre} pero su certificado no es el suyo; se ignoro")
                falsa = True
            except PermissionError:
                _olvidar_ultimo(s.id)
                return 401, {"error": "sin_acceso"}
            except ConnectionError:
                pass
        else:
            return peligro if falsa else dormida
    if s.id != "local":
        guardado = CONOCIDOS.obtener(s.id) or {}
        if (guardado.get("ip"), guardado.get("puerto")) != (s.ip, s.puerto):
            CONOCIDOS.actualizar_ip(s.id, s.ip, s.puerto)
            anotar(f"la PC {s.nombre} cambio de IP: ahora {s.ip}")
        if CONFIG.get("ultimo_agente") != s.id:          # la proxima vez entra sola a esta PC
            CONFIG["ultimo_agente"] = s.id
            guardar(CONFIG_F, CONFIG)
    SESION.usar(s)
    anotar(f"sesion iniciada en la PC {s.nombre} ({s.ip}) por codigo")
    return 200, None


def _aviso_ayudante_viejo():
    """{"ayudante_viejo": True} en Linux si el ayudante de root instalado es de una version anterior."""
    if SISTEMA != "linux":
        return {}
    try:
        import linux_agente
        return {"ayudante_viejo": True} if linux_agente.ayudante_viejo_cache() else {}
    except Exception:
        return {}


def _preparar_linux():
    """Linux empaquetado, primera vez: copia fija del paquete y acceso en el menu de aplicaciones."""
    if SISTEMA != "linux" or not getattr(sys, "frozen", False) or CONFIG.get("acceso_menu"):
        return
    try:
        import linux_agente
        linux_agente.crear_acceso_menu(linux_agente.copiar_a_fijo(RAIZ))
        CONFIG["acceso_menu"] = True
        guardar(CONFIG_F, CONFIG)
    except Exception as e:
        anotar(f"acceso en el menu: {type(e).__name__}")


def activar_agente(d):
    """POST /api/agente/activar: esta PC sera el servidor y se controla desde otra."""
    if SISTEMA == "windows":
        r = activar_agente_windows()
        if r.get("ok"):
            s = elegir_sesion_inicial()          # la ventana pasa a usar el agente (para ver cuando se conecta la otra PC)
            if s:
                SESION.usar(s)
        return r
    if SISTEMA == "linux":
        pw = d.pop("pw", None)
        if not pw:
            return {"pide_pw": True}
        import linux_agente
        if d.get("solo_ayudante"):          # reinstala el ayudante viejo: sin tocar la sesion ni crear codigo
            return linux_agente.actualizar_ayudante(pw, sys.modules[__name__])
        r = linux_agente.activar(pw, sys.modules[__name__])
        if r.get("ok"):
            s = elegir_sesion_inicial()
            if s:
                SESION.usar(s)
        return r
    return {"ok": False, "error": "Esto todavia no esta disponible en este sistema."}


def activar_remoto_ssh():
    """POST /api/agente/activar_remoto: deja listo el Linux al que estamos conectados por SSH y da su codigo."""
    if SESION.modo != "remoto" or not SESION.conectado:
        return {"ok": False, "error": "Esto solo se puede hacer conectado a otra PC Linux por SSH."}
    r = activar_remoto.activar(SESION, VERSION, REPO, emparejar=_emparejar_con, anotar=anotar)
    anotar("conectar con codigo: " + ("activado en " + str(SESION.host) if r.get("ok") else "no se pudo (" + r.get("error", "") + ")"))
    return r


def _wol(macs, host):
    """Manda el 'paquete magico' a cada MAC (por broadcast general y al de la red de host). -> cuantos se enviaron."""
    enviados = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        partes = (host or "").split(".")
        destinos = ["255.255.255.255"] + ([".".join(partes[:3] + ["255"])] if len(partes) == 4 else [])
        for m in macs:
            paquete = b"\xff" * 6 + bytes.fromhex(m["mac"].replace(":", "")) * 16
            for d in destinos:
                for puerto in (9, 7):
                    try:
                        s.sendto(paquete, (d, puerto))
                        enviados += 1
                    except OSError:
                        pass
    return enviados


def prender_agente(id_ag):
    info = CONOCIDOS.obtener(id_ag) if isinstance(id_ag, str) else None
    macs = [m for m in (info or {}).get("macs") or [] if MAC_OK.match(str(m.get("mac", "")))]
    if not macs:
        return {"ok": False, "mensaje": "No conozco la direccion de red de esa PC, asi que no se puede prender desde aqui."}
    enviados = _wol(macs, info.get("ip"))
    anotar(f"senal de encendido (Wake-on-LAN) enviada a {info.get('nombre')}")
    solo_wifi = all(m.get("wifi") for m in macs)
    return {"ok": enviados > 0, "mensaje": "Senal de encendido enviada. Si en 2 minutos no prende, revisa que este enchufada."
            + (" Ojo: esa PC esta conectada por WiFi, y casi ninguna prende por WiFi." if solo_wifi else "")}


def estado_windows():
    """El mismo informe que novamc.py --json, hecho con psutil (lo que usa la pagina Inicio)."""
    import psutil
    w = _winsrv()
    import novamc
    e = w.estado()
    vm, sw = psutil.virtual_memory(), psutil.swap_memory()
    casa = os.path.expanduser("~")
    d = psutil.disk_usage(casa)
    mc = novamc.info_minecraft()
    estado_txt = "active (running)" if e["activo"] else "failed (failed)" if e["frenado"] or e["caido"] else "inactive (dead)"
    srv = {"activo": e["activo"], "estado": estado_txt, "arranque_auto": False, "reinicios": e["caidas"],
           "memoria_mb": e["memoria_mb"], "activo_s": e["activo_s"], "pid": e["pid"]}
    r = {"fecha": datetime.now().isoformat(timespec="seconds"),
         "sistema": {"hostname": socket.gethostname(), "os": "Windows", "nucleos": psutil.cpu_count(), "carga": [0, 0, 0],
                     "modo_arranque": ""},
         "cpu": {"uso_pct": psutil.cpu_percent(interval=0.4)},
         "memoria": {"total_mb": round(vm.total / 1048576, 1), "disponible_mb": round(vm.available / 1048576, 1),
                     "usada_mb": round((vm.total - vm.available) / 1048576, 1), "usada_pct": vm.percent,
                     "swap_total_mb": round(sw.total / 1048576, 1), "swap_usada_mb": round(sw.used / 1048576, 1), "swap_pct": sw.percent},
         "temperatura": {"sensores": {}, "max_c": None},
         "disco": {"total_gb": round(d.total / 1e9, 1), "libre_gb": round(d.free / 1e9, 1), "usado_pct": d.percent},
         "servicios": {"minecraft": srv}, "minecraft": mc, "respaldos": novamc.respaldos()}
    a = []
    if e["frenado"]:
        a.append({"nivel": "CRITICO", "mensaje": "El servidor se cayo varias veces seguidas y se dejo apagado. Mira 'Que paso'."})
    elif e["caido"]:
        a.append({"nivel": "CRITICO", "mensaje": "El servidor se cerro solo. BlockHost lo vuelve a prender."})
    log = mc.get("log") or {}
    if log.get("cant_keep_up", 0) > 5:
        a.append({"nivel": "AVISO", "mensaje": f"{log['cant_keep_up']} avisos de lag en el registro (peor: {log.get('peor_lag_ms')} ms)"})
    if d.percent > 90:
        a.append({"nivel": "CRITICO", "mensaje": f"Disco al {d.percent:.0f}%"})
    r["alertas"] = a
    r["salud"] = "CRITICO" if any(x["nivel"] == "CRITICO" for x in a) else "AVISO" if a else "OK"
    return r


def vigilar_windows():
    """Mientras BlockHost esta abierto en Windows se asegura de que el vigilante (winsrv.py guardian) este corriendo.
    El vigilante va aparte: vuelve a prender el servidor si se cae (con freno: 4 caidas en 5 minutos),
    evita que la PC se duerma con jugadores y hace el respaldo diario, aunque se cierre esta ventana."""
    while True:
        try:
            _winsrv().lanzar_guardian()
        except Exception:
            pass
        time.sleep(30)


class _Activa:
    """La sesion en uso (remota o local). Todo el codigo usa SESION.algo y esto lo pasa a la sesion actual."""
    def __init__(self, sesion):
        object.__setattr__(self, "_actual", sesion)

    def usar(self, sesion):
        vieja = self._actual
        if vieja is not sesion:
            try:
                vieja.cerrar()
            except Exception:
                pass
        object.__setattr__(self, "_actual", sesion)

    def __getattr__(self, nombre):
        return getattr(self._actual, nombre)

    def __setattr__(self, nombre, valor):
        setattr(self._actual, nombre, valor)


REMOTA = Sesion()
SESION = _Activa(REMOTA)


# ---------------------------------------------------------------- acciones (todas validadas)
def _ints(lista, minimo=2):
    if not isinstance(lista, list) or not 0 < len(lista) <= 50:
        raise ValueError("Lista de procesos no valida")
    res = []
    for x in lista:
        if not isinstance(x, int) or x < minimo:
            raise ValueError("PID no valido")
        res.append(x)
    return res


def _texto(v, maximo):
    if not isinstance(v, str) or not v.strip() or len(v) > maximo or "\n" in v or "\r" in v:
        raise ValueError("Texto no valido")
    return v.strip()


RCON_APAGADO = "El servidor esta apagado o dormido: prendelo y vuelve a intentar."


def _error_rcon(texto):
    """Traduce el error de la consola (RCON) a algo que se entienda; nunca devuelve vacio."""
    t = (texto or "").strip()
    if re.search(r"Connection refused|ConnectionRefused|timed out|TimeoutError|No route|cerro la conexion|conexion cerrada", t, re.I):
        return RCON_APAGADO
    if "contrasena RCON incorrecta" in t:
        return "La contrasena de la consola (RCON) no coincide. Reinicia el servidor e intenta otra vez."
    if "RCON no esta activado" in t:
        return "La consola (RCON) esta apagada en server.properties (enable-rcon=true la prende)."
    ultima = t.splitlines()[-1] if t else ""
    return ("La consola del servidor dio un error: " + ultima[-250:]) if ultima else "La consola del servidor no contesto."


def _rcon(cmd):
    if SESION.modo == "windows":
        try:
            return (_winsrv()._rcon(cmd) or "").strip()
        except Exception as e:
            raise RuntimeError(_error_rcon(f"{type(e).__name__}: {e}")) from e
    codigo, out, err = SESION.ejecutar(f"{REMOTO} --rcon {shlex.quote(cmd)}")
    if codigo:
        raise RuntimeError(_error_rcon(err or out))
    return out.strip()


def _lista_blanca_activa(activa):
    """Prende/apaga la lista blanca. Con el servidor prendido va por la consola; ademas se escribe en
    server.properties, asi vale aunque este apagado o dormido (lo lee al prender)."""
    valor = "true" if activa else "false"
    try:
        _rcon("whitelist on" if activa else "whitelist off")
        fallo = None
    except Exception as e:
        fallo = str(e) or RCON_APAGADO
    if SESION.modo == "windows":
        ruta = os.path.join(_winsrv().DIR, "server.properties")
        # surrogateescape: un motd con acentos en latin-1 no rompe la lectura; los bytes vuelven tal cual
        with open(ruta, encoding="utf-8", errors="surrogateescape", newline="") as f:
            texto = f.read()
        nuevo, n = re.subn(r"(?m)^white-list=[^\r\n]*", f"white-list={valor}", texto)
        if not n:
            fin = "\r\n" if "\r\n" in texto else "\n"
            nuevo = texto + ("" if not texto or texto.endswith("\n") else fin) + f"white-list={valor}{fin}"
        temporal = ruta + ".blockhost-tmp"
        with open(temporal, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(nuevo)
        os.replace(temporal, ruta)
    else:
        codigo, out, err = SESION.ejecutar(
            "cd ~/minecraft-server && if grep -q '^white-list=' server.properties; "
            f"then sed -i 's/^white-list=.*/white-list={valor}/' server.properties; "
            f"else printf '\\nwhite-list={valor}\\n' >> server.properties; fi")
        if codigo:
            raise RuntimeError("No se pudo guardar el cambio en server.properties: " + ((err or out).strip()[-200:] or "sin detalle"))
    estado = "prendida" if activa else "apagada"
    if fallo is None:
        return f"Lista blanca {estado}."
    if fallo == RCON_APAGADO:
        return f"Lista blanca {estado}. El servidor esta apagado o dormido: se aplica al prender."
    # prendido pero la consola fallo (contrasena, RCON apagado...): quedo guardado, pero Minecraft no lo sabe todavia
    return f"Lista blanca {estado} en la configuracion, pero la consola no respondio ({fallo}) Se aplica al reiniciar el servidor."


def _lista_agregar(nombre):
    """whitelist add; Minecraft contesta sin error aunque el jugador no exista, asi que se revisa la respuesta."""
    r = _rcon(f"whitelist add {nombre}")
    if re.search(r"does not exist|Unknown player|No player was found|Incorrect argument", r, re.I):
        return 1, (f"Minecraft no encontro la cuenta '{nombre}'. Revisa el nombre exacto; si es de Bedrock, "
                   "ponle un punto antes (ej. .Steve123) y que entre una vez con la lista apagada.")
    return 0, r


def _lista_quitar(nombre):
    """Quita editando el archivo: 'whitelist remove' falla si Minecraft ya no encuentra al jugador."""
    _gm("lista-quitar", nombre)
    try:
        _rcon("whitelist reload")
    except Exception:
        pass            # servidor apagado o dormido: lo lee al prender


ARREGLOS = {
    "ssh_lan": ("SSH solo desde la red de casa",
                "sh -c 'ufw allow from {RED} to any port 22 proto tcp comment \"SSH LAN\" >/dev/null"
                " && (ufw delete allow 22/tcp >/dev/null 2>&1; true)'", True),
    "ssh_ajustes": ("Ajustes seguros de SSH",
                    "sh -c 'printf \"PermitRootLogin no\\nX11Forwarding no\\nMaxAuthTries 3\\nLoginGraceTime 30\\n\""
                    " > /etc/ssh/sshd_config.d/10-novamc.conf && sshd -t && systemctl reload ssh'", True),
    "auto_updates": ("Actualizaciones automaticas",
                     "sh -c 'DEBIAN_FRONTEND=noninteractive apt-get install -y -qq unattended-upgrades >/dev/null"
                     " && printf \"APT::Periodic::Update-Package-Lists \\\"1\\\";\\nAPT::Periodic::Unattended-Upgrade"
                     " \\\"1\\\";\\nAPT::Periodic::AutocleanInterval \\\"7\\\";\\n\" > /etc/apt/apt.conf.d/20auto-upgrades'", True),
    "caidas": ("Reinicio automatico con freno",
               "sh -c 'mkdir -p /etc/systemd/system/minecraft.service.d && printf \"[Unit]\\nStartLimitIntervalSec=300\\nStartLimitBurst=4\\n"
               "\\n[Service]\\nRestart=on-failure\\nRestartSec=15\\n\" > /etc/systemd/system/minecraft.service.d/blockhost-caidas.conf"
               " && systemctl daemon-reload'", True),
    "rcon_local": ("Consola interna solo desde la PC del servidor",
                   "python3 {CASA}/BlockHost/rcon_local.py --proteger {CASA}/minecraft-server", True),
    "permisos": ("Proteger archivos con claves",
                 "cd ~ && chmod 600 minecraft-server/server.properties .config/playit_gg/playit.toml"
                 " viaproxy/plugins/Geyser/key.pem minecraft-server/config/floodgate/key.pem 2>/dev/null;"
                 " chmod 700 .config/playit_gg 2>/dev/null; true", False),
}


def _num(v, minimo, maximo):
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not minimo <= v <= maximo:
        raise ValueError("Numero fuera de rango")
    return v


def _jugador(v):
    if not (isinstance(v, str) and NOMBRE_OK.match(v)):
        raise ValueError("Jugador no valido")
    return v


def _lugar(area):
    """Prefijo 'execute ...' para dar una posicion a Ledger (rango alrededor de algo)."""
    if not isinstance(area, dict) or area.get("tipo") == "global":
        return "", "range:@global"
    radio = int(_num(area.get("radio"), 2, 300))
    if area.get("tipo") == "jugador":
        j = _jugador(area.get("jugador"))
        return f"execute as {j} at {j} run ", f"range:{radio}"
    if area.get("tipo") == "coords":
        dim = DIMENSIONES.get(area.get("dim"))
        if not dim:
            raise ValueError("Dimension no valida")
        x, y, z = (int(_num(area.get(k), -30000000, 30000000)) for k in ("x", "y", "z"))
        return f"execute in {dim} positioned {x} {y} {z} run ", f"range:{radio}"
    raise ValueError("Area no valida")


def comando_ledger(d):
    op = d.get("op")
    if op not in ("search", "rollback", "restore"):
        raise ValueError("Operacion no valida")
    partes = []
    if d.get("jugador"):
        partes.append("source:" + _jugador(d["jugador"]))
    tiempo = d.get("desde") or "1h"
    if not TIEMPO_OK.match(tiempo):
        raise ValueError("Tiempo no valido (ejemplos: 10m, 2h, 1d)")
    partes.append("after:" + tiempo)
    acciones = d.get("acciones") or []
    if not isinstance(acciones, list) or any(a not in ACCIONES_LEDGER for a in acciones):
        raise ValueError("Tipo de accion no valido")
    partes += ["action:" + a for a in acciones]
    prefijo, rango = _lugar(d.get("area"))
    partes.insert(0, rango)
    return prefijo + f"ledger {op} " + " ".join(partes)


# cada cuanto se mira si ya prendio y cuanto se espera tras avisar a los jugadores (las pruebas los bajan)
PASO_ARRANQUE_WIN_S, PASO_ARRANQUE_S, AVISO_S = 4, 8, 10


def servidor_arranca(espera=420):
    """Espera a que Minecraft abra su puerto despues de reiniciar (la PC del servidor tarda 1-3 min).
    Devuelve False en cuanto systemd ve que el servidor se cayo."""
    limite = time.time() + espera
    if SESION.modo == "windows":
        w = _winsrv()
        while time.time() < limite:
            time.sleep(PASO_ARRANQUE_WIN_S)
            if not w.proceso():
                return False
            if w.puerto_abierto():
                return True
        return False
    while time.time() < limite:
        time.sleep(PASO_ARRANQUE_S)
        _, out, _ = SESION.ejecutar("systemctl show minecraft -p ActiveState -p SubState --value; "
                                    "p=$(sed -n 's/^server-port=//p' ~/minecraft-server/server.properties 2>/dev/null | tr -dc 0-9); "
                                    "ss -ltn \"sport = :${p:-25565}\" | grep -c LISTEN")
        lineas = out.split()
        if len(lineas) >= 2 and (lineas[0] in ("failed", "inactive") or lineas[1] == "auto-restart"):
            return False
        if len(lineas) >= 3 and lineas[-1].isdigit() and int(lineas[-1]) > 0:
            return True
    return False


def _gm(*args, timeout=120):
    codigo, out, err = SESION.ejecutar(GM + " " + " ".join(shlex.quote(str(a)) for a in args), timeout=timeout)
    try:
        r = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError((err or out or f"codigo {codigo}").strip()[-300:])
    if not r.get("ok"):
        raise RuntimeError(r.get("error") or "Error")
    return r


def _avisar(texto):
    """Avisa a los jugadores conectados antes de reiniciar (si el servidor no responde, sigue igual)."""
    try:
        _rcon("tellraw @a " + json.dumps({"text": f"[{CONFIG.get('nombre_mensajes') or 'Servidor'}] {texto}", "color": "gold"}))
        time.sleep(AVISO_S)
    except Exception:
        pass


def _mc_windows(accion):
    w = _winsrv()
    if accion in ("stop", "restart"):
        if not w.detener():
            raise RuntimeError("El servidor no se pudo apagar.")
    if accion in ("start", "restart"):
        w.quitar_freno()
        w.prender()


def _mc(accion_systemd):
    if SESION.modo == "windows":
        return _mc_windows(accion_systemd)
    previo = "systemctl reset-failed minecraft 2>/dev/null; " if accion_systemd in ("start", "restart") else ""
    codigo, out, err = SESION.root(f"sh -c '{previo}systemctl {accion_systemd} minecraft'")
    if codigo:
        raise RuntimeError(f"No se pudo hacer '{accion_systemd}' del servidor: " + (out + err).strip()[-200:])


def _errores_log():
    """Lineas que explican por que el servidor no prendio (del log de Minecraft y del registro del sistema)."""
    try:
        lineas = _gm("errores")["lineas"]
    except Exception:
        lineas = []
    try:
        _, out, _ = SESION.root("journalctl -u minecraft -n 150 --no-pager -o cat")
        claves = re.compile(r"(Incompatible|requires|missing|wrong version|potential solution|Install |Replace |Remove |"
                            r"Mod resolution failed|Caused by|FATAL)", re.I)
        for l in out.splitlines():
            l = l.strip()[:300]
            if claves.search(l) and not l.startswith("at ") and l not in lineas:
                lineas.append(l)
    except Exception:
        pass
    return lineas[-25:]


def _texto_errores(lineas):
    return ("\n\nLo que dijo el servidor:\n" + "\n".join(lineas[-12:])) if lineas else ""


# ---------------------------------------------------------------- diagnostico: errores explicados en espanol
# Cada regla: (id, nivel, expresion, funcion(m) -> (titulo, texto, arreglo o None)).
# arreglo = {"ir": pagina} | {"accion": {...para /api/accion}, "texto": boton, "confirmar": pregunta}
def _java_de_clase(n):
    try:
        return int(float(n)) - 44
    except ValueError:
        return "?"


REGLAS_DIAG = [
    ("java_vieja", "mal", re.compile(r"class file version (\d+(?:\.\d+)?)\)?, this version of the Java Runtime only recognizes class file versions up to (\d+(?:\.\d+)?)"),
     lambda m: ("Java es muy viejo para este servidor",
                f"El servidor necesita Java {_java_de_clase(m.group(1))} y la computadora tiene Java {_java_de_clase(m.group(2))}. "
                f"Instala el nuevo: en la PC del servidor escribe  sudo apt install openjdk-{_java_de_clase(m.group(1))}-jre-headless", None)),
    ("sin_java", "mal", re.compile(r"(java: (?:command )?not found|status=203/EXEC|Failed to locate executable \S*java)"),
     lambda m: ("No se encuentra Java", "La computadora del servidor no tiene Java instalado (o se movio). Sin Java, Minecraft no puede prender. "
                "Instalalo con  sudo apt install openjdk-21-jre-headless  (o la version que pida tu Minecraft).", None)),
    ("eula", "mal", re.compile(r"You need to agree to the EULA"),
     lambda m: ("Falta aceptar la licencia de Minecraft (EULA)", "Mojang pide aceptar su licencia antes de prender un servidor. Leela y, si estas de acuerdo, aceptala.",
                {"accion": {"tipo": "aceptar_eula"}, "texto": "Leer y aceptar",
                 "confirmar": "Al aceptar, confirmas que leiste y aceptas la licencia de Minecraft (EULA) de Mojang: https://aka.ms/MinecraftEULA . El servidor se prendera despues."})),
    ("puerto", "mal", re.compile(r"(FAILED TO BIND TO PORT|Address already in use|java\.net\.BindException)"),
     lambda m: ("El puerto del servidor ya esta ocupado", "Otro programa esta usando el puerto de Minecraft (normalmente 25565). Casi siempre es una copia del servidor que se quedo abierta. "
                "Reiniciar la computadora del servidor lo arregla.", {"ir": "ajustes", "texto": "Ir a Energia"})),
    ("ram_config", "mal", re.compile(r"(Could not reserve enough space for object heap|Invalid (?:maximum|initial) heap size|Initial heap size set to a larger value than the maximum)"),
     lambda m: ("La memoria RAM esta mal configurada", "Le diste al servidor mas RAM de la que la computadora puede darle, o un numero no valido. Bajala un poco en Ajustes > Memoria RAM.",
                {"ir": "ajustes", "texto": "Cambiar la RAM"})),
    ("sin_ram", "mal", re.compile(r"java\.lang\.OutOfMemoryError"),
     lambda m: ("El servidor se quedo sin memoria", "Minecraft uso toda la RAM que tenia. Dale un poco mas en Ajustes > Memoria RAM, baja la distancia de vision o quita mods pesados.",
                {"ir": "ajustes", "texto": "Cambiar la RAM"})),
    ("oom_linux", "mal", re.compile(r"(oom-kill|Out of memory: Killed process|status=9/KILL|code=killed, signal=KILL)"),
     lambda m: ("Linux cerro el servidor por falta de memoria", "La computadora entera se quedo sin RAM y Linux cerro Minecraft a la fuerza. Dale MENOS RAM al servidor "
                "(deja al menos 1 GB libre para el sistema) o cierra otros programas.", {"ir": "ajustes", "texto": "Cambiar la RAM"})),
    ("mod_falta", "mal", re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? requires [^\n]*?of '?([^',\n]+?)'? ?(?:\(([\w\-.]+)\))?, which is missing"),
     lambda m: ("Falta un mod que otro necesita", f"El mod {m.group(1)} necesita {m.group(3).strip()} para funcionar y no esta instalado. "
                f"Buscalo en Contenido e instalalo, o desactiva {m.group(1)}.", {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mod_version", "mal", re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? requires [^\n]*?of (?:'Minecraft'|minecraft)[^\n]*?, but only the wrong version is present"),
     lambda m: ("Un mod es para otra version de Minecraft", f"El mod {m.group(1)} no es para la version de tu servidor. Desactivalo o instala la version correcta desde Contenido.",
                {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mod_conflicto", "mal", re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? (?:is incompatible with|breaks) [^\n]*?'([^']+)'"),
     lambda m: ("Dos mods no se llevan bien", f"{m.group(1)} no funciona junto con {m.group(3)}. Desactiva uno de los dos en Contenido.", {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mod_cliente", "mal", re.compile(r"(attempted to load class net/minecraft/client|Environment type CLIENT|EnvType\.CLIENT|net/minecraft/client/[\w/$]+|is a client-only mod)"),
     lambda m: ("Hay un mod que es solo para el juego, no para servidores", "Algun mod instalado solo sirve en el Minecraft de los jugadores (por ejemplo minimapas, shaders o menus) y hace que el servidor no prenda. "
                "Quitalo en Contenido.", {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mods_incompatibles", "mal", re.compile(r"(Incompatible mods? found|Mod resolution failed|Mod discovery failed)"),
     lambda m: ("Los mods no son compatibles", "Hay mods que no funcionan juntos o con esta version. Abajo esta lo que dijo el servidor. Desactiva el ultimo mod que instalaste o vuelve a una copia de los mods.",
                {"ir": "contenido", "texto": "Ir a Mods"})),
    ("jar", "mal", re.compile(r"(Unable to access jarfile|Could not find or load main class|Error: Invalid or corrupt jarfile)"),
     lambda m: ("Falta el archivo del servidor", "No se encontro el programa del servidor (el archivo .jar). Pudo borrarse o moverse. Puedes restaurar una copia o crear el servidor de nuevo.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    ("disco", "mal", re.compile(r"No space left on device"),
     lambda m: ("El disco esta lleno", "No queda espacio en el disco de la computadora del servidor y no puede guardar el mundo. Borra respaldos viejos o mundos que ya no uses.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    ("mundo_danado", "mal", re.compile(r"(Failed to load level|Failed to load world data|Exception reading \S*level\.dat|Failed to read level data|Couldn't load world data)"),
     lambda m: ("El mundo parece danado", "El servidor no pudo leer los datos del mundo (puede pasar si la computadora se apago de golpe). Lo mas seguro es restaurar el ultimo respaldo.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    ("trabado", "aviso", re.compile(r"(A single server tick took [\d.]+ seconds|The server has stopped responding|Considering it to be crashed)"),
     lambda m: ("El servidor se trabo", "Minecraft dejo de responder por mucho tiempo y se cerro solo. Suele ser un mod con problemas, demasiadas cosas en una zona (granjas, animales) o poca RAM.", None)),
    ("no_lista", "info", re.compile(r"(?:name=|\]: (?:Disconnecting )?)(?!Disconnecting\b)(\w{3,16})(?![\w.@])[^\n]*?You are not white-?listed"),
     lambda m: (f"{m.group(1)} intento entrar y no esta en la lista blanca", f"{m.group(1)} no pudo entrar porque solo pueden jugar los de la lista. Si es tu amigo, agregalo.",
                {"accion": {"tipo": "whitelist", "op": "add", "nombre": m.group(1)}, "texto": f"Dejar entrar a {m.group(1)}"})),
    ("version_distinta", "info", re.compile(r"(\w{3,16}) lost connection: (?:Outdated (client|server)|Incompatible client)[^\n]*"),
     lambda m: (f"{m.group(1)} tiene otra version de Minecraft", f"{m.group(1)} no pudo entrar porque su juego y el servidor tienen versiones distintas. "
                "Debe abrir Minecraft en la misma version que el servidor (se elige en el launcher).", None)),
    ("cuenta", "info", re.compile(r"(\w{3,16})[^\n]*?lost connection: Failed to verify username"),
     lambda m: (f"No se pudo verificar la cuenta de {m.group(1)}", "Los servidores de Microsoft no confirmaron su cuenta. Suele ser temporal: que lo intente en unos minutos y que abra Minecraft con su cuenta oficial.", None)),
]


def _limpiar_registro(texto):
    """Quita datos privados antes de mostrar o copiar un registro para pedir ayuda."""
    texto = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b", "[IP]", texto)
    texto = re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "[UUID]", texto, flags=re.I)
    texto = re.sub(r"(?i)\b(rcon\.password|password|contrasena|token|secret|key)\s*[=:]\s*\S+", r"\1=[oculto]", texto)
    texto = re.sub(r"/home/[^/\s]+", "/home/[usuario]", texto)
    return texto


def explicar_errores(texto, resultado=""):
    """Busca problemas conocidos en el texto del registro y los explica en espanol."""
    problemas, vistos = [], set()
    if resultado == "start-limit-hit":
        problemas.append({"id": "freno", "nivel": "mal", "titulo": "El servidor se cayo varias veces seguidas y se detuvo",
                          "texto": "Para no quedarse prendiendo y cayendo sin parar, se dejo apagado. Abajo esta la causa probable. Cuando la arregles, pulsa Prender."})
        vistos.add("freno")
    for id_, nivel, rx, hacer in REGLAS_DIAG:
        for m in rx.finditer(texto):
            clave = id_ + ":" + (m.group(1) if id_ in ("no_lista", "version_distinta", "cuenta", "mod_falta", "mod_version") and m.groups() else "")
            if clave in vistos:
                continue
            vistos.add(clave)
            titulo, explicacion, arreglo = hacer(m)
            p = {"id": id_, "nivel": nivel, "titulo": titulo, "texto": explicacion, "linea": _limpiar_registro(m.group(0).strip())[:240]}
            if arreglo:
                p["arreglo"] = arreglo
            problemas.append(p)
            if id_ not in ("no_lista", "version_distinta", "cuenta"):
                break      # una vez basta para los errores del servidor
    if any(p["id"] in ("mod_falta", "mod_version", "mod_conflicto", "mod_cliente") for p in problemas):
        problemas = [p for p in problemas if p["id"] != "mods_incompatibles"]      # ya hay una explicacion mas concreta
    lag = len(re.findall(r"Can't keep up!", texto))
    if lag >= 5:
        problemas.append({"id": "lag", "nivel": "aviso", "titulo": "El servidor va lento",
                          "texto": f"Se atraso {lag} veces en el registro actual. Prueba bajar la distancia de vision, darle mas RAM o pregenerar el mundo."})
    orden = {"mal": 0, "aviso": 1, "info": 2}
    problemas.sort(key=lambda p: orden.get(p["nivel"], 3))
    return problemas[:8]


def _diag_windows():
    """Lo mismo que diagnostico() pero leyendo los archivos de esta PC (servidor en Windows)."""
    import glob as _glob
    w = _winsrv()
    e = w.estado()
    def cola(ruta, n):
        try:
            with open(ruta, encoding="utf-8", errors="replace") as f:
                return "\n".join(f.read().splitlines()[-n:])
        except OSError:
            return ""
    log = cola(os.path.join(w.DIR, "logs", "latest.log"), 800)
    consola = cola(w.CONSOLA, 120)       # errores de Java antes de que Minecraft abra su registro
    crash = ""
    reportes = sorted(_glob.glob(os.path.join(w.DIR, "crash-reports", "*.txt")), key=os.path.getmtime)
    if reportes and time.time() - os.path.getmtime(reportes[-1]) < 86400:
        with open(reportes[-1], encoding="utf-8", errors="replace") as f:
            crash = os.path.basename(reportes[-1]) + "\n" + f.read(30000)
    estado = {"activo": "active" if e["activo"] else "failed" if (e["frenado"] or e["caido"]) else "inactive",
              "sub": "running" if e["activo"] else "dead", "resultado": "start-limit-hit" if e["frenado"] else "success",
              "reinicios": e["caidas"]}
    return estado, log, crash, consola


def diagnostico():
    if SESION.modo == "windows":
        est, log, crash, journal = _diag_windows()
        return _armar_diagnostico(est["activo"], est["sub"], est["resultado"], str(est["reinicios"]), log, crash, journal)
    _, out, _ = SESION.ejecutar(
        "systemctl show minecraft -p ActiveState -p SubState -p Result -p NRestarts 2>/dev/null; echo '@@BH@@'; "
        "cd ~/minecraft-server 2>/dev/null && { tail -n 800 logs/latest.log 2>/dev/null; echo '@@BH@@'; "
        "f=$(ls -t crash-reports/*.txt 2>/dev/null | head -n 1); "
        "if [ -n \"$f\" ] && [ $(( $(date +%s) - $(stat -c %Y \"$f\") )) -lt 86400 ]; then basename \"$f\"; head -c 30000 \"$f\"; fi; }", timeout=40)
    partes = (out.split("@@BH@@") + ["", "", ""])[:3]
    est = dict(l.split("=", 1) for l in partes[0].splitlines() if "=" in l)
    activo, sub, resultado, reinicios = (est.get(k, "") for k in ("ActiveState", "SubState", "Result", "NRestarts"))
    log, crash = partes[1], partes[2].strip()
    try:
        _, journal, _ = SESION.root("journalctl -u minecraft -n 120 --no-pager -o cat")
    except Exception:
        journal = ""
    return _armar_diagnostico(activo, sub, resultado, reinicios, log, crash, journal)


def _armar_diagnostico(activo, sub, resultado, reinicios, log, crash, journal):
    crash_nombre = crash.splitlines()[0] if crash else ""
    texto = "\n".join((crash, log, journal))
    problemas = explicar_errores(texto, resultado)
    if crash_nombre and not any(p["nivel"] == "mal" for p in problemas):
        desc = re.search(r"^Description: (.+)$", crash, re.M)
        bloque = re.search(r"Suspected Mods?:([^\n]*(?:\n[ \t]{2,}[^\n]+)*)", crash)
        sosp = [n.strip() for n, _ in re.findall(r"([^\n\t,:]+?) \(([\w\-.]+)\)", bloque.group(1))][:3] if bloque else []
        problemas.insert(0, {"id": "crash", "nivel": "mal", "titulo": "El servidor tuvo un fallo (crash)",
                             "texto": "Minecraft se cerro por un error" + (f": \"{desc.group(1).strip()[:120]}\"." if desc else ".") +
                                      (" Mods sospechosos: " + ", ".join(s.strip() for s in sosp) + "." if sosp else
                                       " Si pasa seguido, desactiva el ultimo mod que instalaste."),
                             "arreglo": {"ir": "contenido", "texto": "Ir a Mods"} if sosp else None})
    # lo que se copia para pedir ayuda: lo importante del crash + el final del registro, sin datos privados
    registro = _limpiar_registro(((crash[:6000] + "\n...\n") if crash else "") + "\n".join(log.splitlines()[-120:]))
    return {"servicio": {"activo": activo, "sub": sub, "resultado": resultado, "reinicios": int(reinicios) if reinicios.isdigit() else 0},
            "problemas": problemas, "crash": crash_nombre, "registro": registro[-15000:]}


# ---------------------------------------------------------------- cambios que necesitan reiniciar el servidor
# Se pueden aplicar ahora, cuando no haya nadie conectado, o dejarlos pendientes hasta que se pulse un boton.
# Varios cambios pendientes se aplican juntos con UN solo reinicio. Si el servidor no prende, se deshace todo.
PENDIENTES_F = os.path.join(DATOS, "pendientes.json")
PEND_LOCK = threading.Lock()
CON_REINICIO = ("mundo_crear", "mundo_cambiar", "mundo_renombrar_activo", "ajustes_servidor",
                "mod_estado", "mod_instalar", "mods_restaurar", "loader_actualizar", "icono_servidor", "memoria_servidor")
# cambios que pueden impedir que el servidor prenda: si falla el arranque, se prueba sin ellos
RIESGOSOS = ("mod_estado", "mod_instalar", "mods_restaurar", "loader_actualizar", "memoria_servidor")
ESTADO_CAMBIOS = {"aplicando": None, "ultimo": None}


def _nombre_mundo(v, que="Nombre"):
    if not (isinstance(v, str) and MUNDO_OK.match(v)):
        raise ValueError(f"{que} no valido: usa letras, numeros, - o _ (sin espacios ni acentos).")
    return v


def validar_cambio(tipo, d):
    """Revisa los datos y devuelve (datos limpios, descripcion para la lista de pendientes)."""
    if tipo == "mundo_crear":
        nombre = _nombre_mundo(d.get("nombre"))
        tipo_m, semilla = d.get("tipo_mundo") or "normal", (d.get("semilla") or "").strip()
        lista = d.get("lista") or "copiar"
        if tipo_m not in TIPOS_MUNDO or not (isinstance(semilla, str) and SEMILLA_OK.match(semilla)) or lista not in ("copiar", "vacia"):
            raise ValueError("Tipo de mundo, semilla o lista no valida.")
        return {"nombre": nombre, "tipo_mundo": tipo_m, "semilla": semilla, "lista": lista}, f"Crear el mundo '{nombre}' y jugarlo"
    if tipo == "mundo_cambiar":
        nombre = _nombre_mundo(d.get("nombre"), "Mundo")
        return {"nombre": nombre}, f"Cambiar al mundo '{nombre}'"
    if tipo == "mundo_renombrar_activo":
        a, b = _nombre_mundo(d.get("nombre")), _nombre_mundo(d.get("nuevo"))
        return {"nombre": a, "nuevo": b}, f"Cambiar el nombre del mundo '{a}' a '{b}'"
    if tipo == "ajustes_servidor":
        cambios = d.get("cambios")
        if not isinstance(cambios, dict) or not 0 < len(cambios) <= 20:
            raise ValueError("No hay cambios")
        for k, v in cambios.items():
            limite = 500 if k == "resource-pack" else 60
            if k not in AJUSTES_OK or not isinstance(v, str) or len(v) > limite or "\n" in v or "\r" in v:
                raise ValueError(f"Ajuste no valido: {k}")
        if "resource-pack" in cambios:
            titulo = d.get("titulo") if isinstance(d.get("titulo"), str) and len(d.get("titulo")) <= 80 else ""
            desc = f"Poner el paquete de texturas {titulo}".strip() if cambios["resource-pack"] else "Quitar el paquete de texturas"
            return {"cambios": cambios}, desc
        return {"cambios": cambios}, "Ajustes: " + ", ".join(f"{k}={v}" for k, v in cambios.items())
    if tipo == "mod_estado":
        archivo, acc = d.get("archivo"), d.get("accion")
        if not (isinstance(archivo, str) and JAR_OK.match(archivo)) or acc not in ("activar", "desactivar"):
            raise ValueError("Mod no valido")
        return {"archivo": archivo, "accion": acc}, f"{acc.capitalize()} el mod {archivo}"
    if tipo == "mod_instalar":
        slug = d.get("slug")
        if not (isinstance(slug, str) and SLUG_OK.match(slug)):
            raise ValueError("Ese mod no se puede instalar desde aqui (nombre no valido).")
        titulo = d.get("titulo") if isinstance(d.get("titulo"), str) and len(d.get("titulo")) <= 80 else slug
        return {"slug": slug}, f"Instalar el mod {titulo}"
    if tipo == "mods_restaurar":
        carpeta = d.get("carpeta")
        if not (isinstance(carpeta, str) and re.fullmatch(r"mods-respaldo-\d{8}-\d{4}", carpeta)):
            raise ValueError("Copia no valida")
        return {"carpeta": carpeta}, f"Volver los mods a la copia {carpeta}"
    if tipo == "loader_actualizar":
        v = d.get("version")
        if not (isinstance(v, str) and re.fullmatch(r"\d+\.\d+\.\d+", v)):
            raise ValueError("Version no valida")
        return {"version": v}, f"Actualizar Fabric Loader a {v}"
    if tipo == "memoria_servidor":
        xmx = d.get("xmx")
        if not (isinstance(xmx, int) and not isinstance(xmx, bool) and 512 <= xmx <= 65536):
            raise ValueError("Memoria no valida")
        xms = min(xmx, max(512, xmx // 2 // 64 * 64))
        return {"xms": xms, "xmx": xmx}, f"Darle {xmx / 1024:.2f} GB de RAM a Minecraft".replace(".00", "")
    if tipo == "icono_servidor":
        b64 = d.get("png")
        if not isinstance(b64, str) or len(b64) > 140000:
            raise ValueError("Imagen demasiado grande")
        try:
            datos = base64.b64decode(b64, validate=True)
        except ValueError:
            raise ValueError("Imagen no valida")
        if datos[:8] != b"\x89PNG\r\n\x1a\n" or datos[12:16] != b"IHDR" or struct.unpack(">II", datos[16:24]) != (64, 64):
            raise ValueError("La imagen debe ser PNG de 64x64 (el programa la convierte sola).")
        return {"png": b64}, "Cambiar la imagen del servidor"
    raise ValueError("Accion no valida")


def _poner_props(cambios):
    antes = _gm("props", *[f"{k}={v}" for k, v in cambios.items()])["antes"]
    # el valor de antes vuelve tal cual, sin validarlo: pudo ponerlo Minecraft (motd=\u00a1Hola\!) o alguien a mano
    return lambda: _gm("props-volver", json.dumps(antes))


def _entrar_a_mundo(nombre, extra_props, lista):
    """Guarda la lista blanca del mundo que sale, cambia level-name y carga la lista del que entra."""
    actual = _gm("info")["mundo_activo"]
    try:
        _gm("lista-guardar", actual)
    except Exception:
        actual = None          # el mundo actual no existe (todavia): no hay lista que guardar
    deshacer_props = _poner_props({"level-name": nombre, **extra_props})
    try:
        _gm("lista-cargar", nombre, lista)
    except Exception:
        deshacer_props()
        raise

    def deshacer():
        deshacer_props()
        if actual:
            _gm("lista-cargar", actual, "copiar")
    return deshacer


def aplicar_paso(tipo, d):
    """Aplica UN cambio con el servidor apagado. Devuelve la funcion que lo deshace."""
    if tipo == "mundo_crear":
        info = _gm("info")
        if any(m["nombre"].lower() == d["nombre"].lower() for m in info["mundos"]):
            raise ValueError(f"Ya existe un mundo llamado '{d['nombre']}'.")
        if d["nombre"].lower() in (c.lower() for c in info["carpetas"]):       # "mods", "logs"...: no es sitio para un mundo
            raise ValueError(f"Ya existe algo llamado '{d['nombre']}'.")
        if info["disco_libre_mb"] < 1500:
            raise ValueError("Queda muy poco espacio en el disco (menos de 1.5 GB).")
        actual = info["mundo_activo"]
        try:
            _gm("lista-guardar", actual)
        except Exception:
            actual = None
        deshacer_props = _poner_props({"level-name": d["nombre"], "level-seed": d["semilla"], "level-type": d["tipo_mundo"]})
        # el mundo nuevo aun no existe: su lista se crea al arrancar (ver _lista_mundo_nuevo)
        PEND_MUNDO_NUEVO[d["nombre"]] = d["lista"]

        def deshacer():
            PEND_MUNDO_NUEVO.pop(d["nombre"], None)
            deshacer_props()
            if actual:
                _gm("lista-cargar", actual, "copiar")
            # el arranque fallido pudo dejarlo a medias; si se queda, no se puede volver a crear con ese nombre
            if d["nombre"] in _gm("info")["carpetas"]:
                _gm("borrar-mundo", d["nombre"])
        if d["lista"] == "vacia" and SESION.modo == "windows":     # en Windows no hay shell para printf
            SESION.escribir_bytes("minecraft-server/whitelist.json", b"[]")
        elif d["lista"] == "vacia":
            SESION.ejecutar("cd ~/minecraft-server && printf '[]' > whitelist.json")
        return deshacer
    if tipo == "mundo_cambiar":
        info = _gm("info")
        if not any(m["nombre"] == d["nombre"] for m in info["mundos"]):
            raise ValueError(f"El mundo '{d['nombre']}' no existe.")
        if info["mundo_activo"] == d["nombre"]:
            return lambda: None
        return _entrar_a_mundo(d["nombre"], {}, "copiar")
    if tipo == "mundo_renombrar_activo":
        a, b = d["nombre"], d["nuevo"]
        era_activo = _gm("info")["mundo_activo"] == a
        _gm("renombrar", a, b)
        if not era_activo:
            return lambda: _gm("renombrar", b, a)
        try:
            deshacer_props = _poner_props({"level-name": b})
        except Exception:
            _gm("renombrar", b, a)
            raise

        def deshacer():
            deshacer_props()
            _gm("renombrar", b, a)
        return deshacer
    if tipo == "ajustes_servidor":
        return _poner_props(d["cambios"])
    if tipo == "mod_estado":
        _gm("mod", d["archivo"], d["accion"])
        contrario = "desactivar" if d["accion"] == "activar" else "activar"
        return lambda: _gm("mod", d["archivo"], contrario)
    if tipo == "mod_instalar":
        codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/instalar_mod.py {d['slug']}", timeout=400)
        texto = (out + err).strip()
        m = re.search(r"Copia de la carpeta mods en \S*/(mods-respaldo-\d{8}-\d{4})", texto)
        copia = m.group(1) if m else None
        if codigo:
            if copia and "+ instalado" in texto:
                _gm("restaurar-mods", copia)
            raise RuntimeError("No se pudo instalar: " + texto[-300:])
        if "+ instalado" not in texto or not copia:
            return lambda: None
        return lambda: _gm("restaurar-mods", copia)
    if tipo == "loader_actualizar":
        _gm("loader-actualizar", d["version"], timeout=900)
        return lambda: _gm("loader-deshacer")
    if tipo == "memoria_servidor":
        r = _memoria("poner", str(d["xms"]), str(d["xmx"]))
        if not r.get("ok"):
            raise RuntimeError(r.get("error", "No se pudo cambiar la memoria"))
        return lambda: _memoria("deshacer")
    if tipo == "icono_servidor":
        _, out, _ = SESION.ejecutar("cd ~/minecraft-server && if [ -f server-icon.png ]; then cp -p server-icon.png server-icon.png.anterior "
                                    "&& echo HABIA; fi; base64 -d > server-icon.png.nuevo && mv server-icon.png.nuevo server-icon.png "
                                    "&& echo LISTO", entrada=d["png"])
        if "LISTO" not in out:
            raise RuntimeError("No se pudo guardar la imagen en la PC del servidor.")
        if "HABIA" in out:
            return lambda: SESION.ejecutar("cd ~/minecraft-server && mv server-icon.png.anterior server-icon.png")
        return lambda: SESION.ejecutar("rm -f ~/minecraft-server/server-icon.png")
    if tipo == "mods_restaurar":
        fallido = _gm("restaurar-mods", d["carpeta"])["fallido"]
        return lambda: _gm("mods-volver", fallido)
    raise ValueError("Accion no valida")


PEND_MUNDO_NUEVO = {}


def _lista_mundo_nuevo():
    """Despues de que el servidor crea un mundo nuevo, guarda su lista blanca dentro de el."""
    for nombre in list(PEND_MUNDO_NUEVO):
        try:
            _gm("lista-guardar", nombre)
        except Exception:
            pass
        PEND_MUNDO_NUEVO.pop(nombre, None)


def _aplicar_lista(items):
    deshacer, hechos, fallidos = [], [], []
    for it in items:
        try:
            deshacer.append(aplicar_paso(it["tipo"], it["datos"]))
            hechos.append(it)
        except Exception as e:
            fallidos.append((it, str(e)[:300]))
    return deshacer, hechos, fallidos


def _deshacer_todo(deshacer):
    for f in reversed(deshacer):
        try:
            f()
        except Exception:
            pass
    PEND_MUNDO_NUEVO.clear()


def _resumen(hechos, fallidos):
    partes = []
    if hechos:
        partes.append("Se aplico:\n- " + "\n- ".join(it["desc"] for it in hechos))
    if fallidos:
        partes.append("NO se aplico:\n- " + "\n- ".join(f"{it['desc']}: {motivo}" for it, motivo in fallidos))
    return "\n\n".join(partes) or "No habia nada que aplicar."


def ejecutar_cambios(items):
    """Apaga el servidor, aplica los cambios, prende y comprueba.
    - Si un cambio no se puede aplicar, se salta y se aplican los demas.
    - Si el servidor no prende, se deshace todo y se vuelve a probar SIN los mods/loader (lo que suele fallar).
    - Si aun asi no prende, se deja todo como estaba."""
    ESTADO_CAMBIOS["aplicando"] = [it["desc"] for it in items]
    try:
        _avisar("El servidor se reinicia en 10 segundos para aplicar cambios.")
        _mc("stop")
        deshacer, hechos, fallidos = _aplicar_lista(items)
        _mc("start")
        if servidor_arranca(600):
            _lista_mundo_nuevo()
            return (0 if not fallidos else 1), ("Listo, el servidor ya prendio.\n\n" + _resumen(hechos, fallidos))
        errores = _errores_log()
        _mc("stop")
        _deshacer_todo(deshacer)
        seguros = [it for it in hechos if it["tipo"] not in RIESGOSOS]
        riesgosos = [it for it in hechos if it["tipo"] in RIESGOSOS]
        if seguros and riesgosos:
            deshacer2, hechos2, fallidos2 = _aplicar_lista(seguros)
            _mc("start")
            if servidor_arranca(600):
                _lista_mundo_nuevo()
                fallidos += fallidos2 + [(it, "el servidor no prendio con este cambio, asi que se quito") for it in riesgosos]
                return 1, "El servidor prendio, pero sin algunos cambios.\n\n" + _resumen(hechos2, fallidos) + _texto_errores(errores)
            _mc("stop")
            _deshacer_todo(deshacer2)
        _mc("start")
        extra = "Se dejo todo como estaba y el servidor volvio a prender." if servidor_arranca() else \
                "Se dejo todo como estaba pero el servidor sigue sin prender: revisa el Inicio."
        return 1, "El servidor NO prendio con los cambios. " + extra + "\n\n" + \
            _resumen([], fallidos + [(it, "se deshizo") for it in hechos]) + _texto_errores(errores)
    finally:
        ESTADO_CAMBIOS["aplicando"] = None


def _pendientes():
    return cargar(PENDIENTES_F, [])


def aplicar_pendientes(filtro=None):
    """Aplica los pendientes (todos o los que cumplan el filtro). Quita de la lista los que se intentaron."""
    if not OPERACION.acquire(blocking=False):
        raise ValueError("Ya se estan aplicando cambios. Espera a que termine.")
    try:
        with PEND_LOCK:
            lista = _pendientes()
            elegidos = [p for p in lista if filtro is None or filtro(p)]
            if not elegidos:
                return 0, "No hay cambios pendientes."
            guardar(PENDIENTES_F, [p for p in lista if p not in elegidos])
        codigo, msg = ejecutar_cambios(elegidos)
        anotar(f"cambios aplicados ({len(elegidos)}): {'; '.join(p['desc'] for p in elegidos)} -> {'ok' if codigo == 0 else 'error (deshecho)'}")
        ESTADO_CAMBIOS["ultimo"] = {"ok": codigo == 0, "mensaje": msg, "hora": int(time.time())}
        return codigo, msg
    finally:
        OPERACION.release()


def aplicar_si_vacio():
    """Una vuelta de vigilar_pendientes: aplica los cambios de 'cuando no haya nadie' si no hay nadie."""
    if SESION._pw is None or SESION.modo == "agente" or OPERACION.locked() or not any(p.get("cuando") == "vacio" for p in _pendientes()):
        return
    # si la consola no responde (servidor apagado o dormido por el auto-apagado) no se aplica todavia
    m = re.search(r"There are (\d+)", _rcon("list"))
    if m and int(m.group(1)) == 0:
        aplicar_pendientes(lambda p: p.get("cuando") == "vacio")


def vigilar_pendientes():
    """Si hay cambios para 'cuando no haya nadie', los aplica en cuanto el servidor se queda vacio."""
    while True:
        time.sleep(30)
        try:
            aplicar_si_vacio()
        except Exception:
            pass


def _memoria_windows(orden, xms=None, xmx=None):
    """RAM del servidor en Windows: esta en ~/BlockHost/arranque.json (se aplica al reiniciar)."""
    import psutil
    w = _winsrv()
    a = w.leer_arranque()
    if not a:
        return {"ok": False, "error": "No hay un servidor creado en esta computadora."}
    total = psutil.virtual_memory().total // 1048576
    anterior = w.ARRANQUE + ".anterior"
    if orden == "ver":
        rec = max(1024, min(4096, total // 2 // 256 * 256))
        return {"ok": True, "total_mb": total, "swap_mb": psutil.swap_memory().total // 1048576, "otros_mb": 0,
                "xmx_mb": int(a.get("xmx") or 0), "xms_mb": int(a.get("xms") or 0), "recomendado_mb": rec,
                "maximo_mb": max(1024, total - 2048), "archivo": w.ARRANQUE, "hay_copia": os.path.isfile(anterior)}
    if orden == "deshacer":
        if os.path.isfile(anterior):
            os.replace(anterior, w.ARRANQUE)
        return {"ok": True}
    xms, xmx = int(xms), int(xmx)
    if not 512 <= xmx <= max(1024, total - 1024) or not 256 <= xms <= xmx:
        return {"ok": False, "error": f"Esa cantidad no cabe: esta PC tiene {total} MB y Windows necesita al menos 1 GB."}
    shutil.copyfile(w.ARRANQUE, anterior)
    a.update(xms=xms, xmx=xmx)
    with open(w.ARRANQUE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(a, f, indent=2)
    os.replace(w.ARRANQUE + ".tmp", w.ARRANQUE)
    return {"ok": True}


def _memoria(*args):
    """memoria.py en la PC del servidor ('ver' como usuario; 'poner'/'deshacer' como root)."""
    if SESION.modo == "windows":
        return _memoria_windows(*args)
    ruta = f"/home/{SESION.usuario}/BlockHost/memoria.py"
    cmd = "python3 " + shlex.quote(ruta) + " " + " ".join(shlex.quote(a) for a in args)
    _, out, err = SESION.ejecutar(cmd) if args[0] == "ver" else SESION.root(cmd)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError((err or out or "sin respuesta").strip()[-300:])


IMAGENES = {}


def imagen_modrinth(url):
    """Descarga (y guarda en memoria) un icono de cdn.modrinth.com y lo devuelve como data: URL."""
    if not (isinstance(url, str) and len(url) < 300 and re.fullmatch(r"https://cdn\.modrinth\.com/data/[A-Za-z0-9]+/[\w./-]+\.(png|jpg|jpeg|webp|gif)", url)):
        return ""
    if url in IMAGENES:
        return IMAGENES[url]
    tipos = {b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg", b"RIFF": "image/webp", b"GIF8": "image/gif"}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BlockHost/2.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            datos = r.read(400001)
        tipo = next((t for m, t in tipos.items() if datos.startswith(m)), None)
        res = f"data:{tipo};base64," + base64.b64encode(datos).decode() if tipo and len(datos) <= 400000 else ""
    except Exception:
        res = ""
    if len(IMAGENES) > 300:
        IMAGENES.clear()
    IMAGENES[url] = res
    return res


ICONOS_MODS_F = os.path.join(DATOS, "iconos-mods.json")
ICONOS_HASH = {}            # sha1 -> icon_url ("" = no esta en Modrinth)
ICONOS_LOCK = threading.Lock()
SHA1_OK = re.compile(r"^[0-9a-f]{40}$")
_MODRINTH_API = "https://api.modrinth.com/v2/"


def _modrinth_json(ruta, datos=None, timeout=8):
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    req = urllib.request.Request(_MODRINTH_API + ruta, data=cuerpo,
                                 headers={"User-Agent": "BlockHost/2.0", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(2_000_000))


def iconos_mods():
    """Icono de Modrinth de cada mod instalado (busca cada jar por su sha1). Sin internet devuelve vacio."""
    _, out, _ = SESION.ejecutar("cd ~/minecraft-server && sha1sum mods/*.jar mods-desactivados/*.jar 2>/dev/null")
    archivos = {}                     # archivo.jar -> sha1
    for linea in out.splitlines()[:600]:
        partes = linea.strip().split(None, 1)
        if len(partes) != 2:
            continue
        h, ruta = partes[0].lower(), partes[1].lstrip("*")
        carpeta, _, archivo = ruta.partition("/")
        if SHA1_OK.match(h) and carpeta in ("mods", "mods-desactivados") and JAR_OK.match(archivo):
            archivos[archivo] = h
    with ICONOS_LOCK:
        if not ICONOS_HASH:
            guardado = cargar(ICONOS_MODS_F, {})
            if isinstance(guardado, dict):
                ICONOS_HASH.update({k: v for k, v in guardado.items()
                                    if isinstance(k, str) and SHA1_OK.match(k) and isinstance(v, str) and len(v) < 300})
        faltan = sorted({h for h in archivos.values() if h not in ICONOS_HASH})
    if faltan:
        try:
            versiones = _modrinth_json("version_files", {"hashes": faltan, "algorithm": "sha1"})
            proyectos = {}
            for h, v in (versiones.items() if isinstance(versiones, dict) else []):
                pid = v.get("project_id") if isinstance(v, dict) else None
                if isinstance(pid, str) and re.fullmatch(r"[A-Za-z0-9]{4,16}", pid):
                    proyectos.setdefault(pid, []).append(h.lower())
            urls = {}
            if proyectos:
                ids = urllib.parse.quote(json.dumps(sorted(proyectos)))
                for p in _modrinth_json("projects?ids=" + ids) or []:
                    if isinstance(p, dict) and p.get("id") in proyectos:
                        for h in proyectos[p["id"]]:
                            urls[h] = p.get("icon_url") if isinstance(p.get("icon_url"), str) else ""
            with ICONOS_LOCK:
                for h in faltan:
                    ICONOS_HASH[h] = urls.get(h, "")
                guardar(ICONOS_MODS_F, dict(ICONOS_HASH))
        except Exception:
            pass                      # sin internet o Modrinth caido: se reintenta la proxima vez
    urls = {a: ICONOS_HASH.get(h) for a, h in archivos.items() if ICONOS_HASH.get(h)}
    with ThreadPoolExecutor(max_workers=6) as grupo:
        imagenes = dict(zip(urls, grupo.map(imagen_modrinth, urls.values())))
    return {"iconos": {a: img for a, img in imagenes.items() if img}}


CABEZAS = {}                    # nombre en minusculas -> (hora, data url)
CABEZAS_DIR = os.path.join(DATOS, "cabezas")


def cabeza_jugador(nombre):
    """Cabeza de la skin de un jugador Java (mc-heads.net) como data: URL. Bedrock o sin internet: ''."""
    if not (isinstance(nombre, str) and NOMBRE_OK.match(nombre)) or nombre.startswith("."):
        return ""
    clave = nombre.lower()
    ahora = time.time()
    if clave in CABEZAS and ahora - CABEZAS[clave][0] < 86400:
        return CABEZAS[clave][1]
    archivo = os.path.join(CABEZAS_DIR, clave + ".png")
    datos = None
    try:
        if ahora - os.path.getmtime(archivo) < 86400:
            with open(archivo, "rb") as f:
                datos = f.read(100001)
    except OSError:
        pass
    if datos is None:
        try:
            req = urllib.request.Request(f"https://mc-heads.net/avatar/{nombre}/64", headers={"User-Agent": "BlockHost/2.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                datos = r.read(100001)
            if datos.startswith(b"\x89PNG") and len(datos) <= 100000:
                os.makedirs(CABEZAS_DIR, exist_ok=True)
                with open(archivo + ".tmp", "wb") as f:
                    f.write(datos)
                os.replace(archivo + ".tmp", archivo)
        except Exception:
            return ""                 # no se guarda en memoria: se reintenta luego
    res = "data:image/png;base64," + base64.b64encode(datos).decode() if datos.startswith(b"\x89PNG") and len(datos) <= 100000 else ""
    if len(CABEZAS) > 500:
        CABEZAS.clear()
    CABEZAS[clave] = (ahora, res)
    return res


# ajustes que Minecraft deja cambiar con un comando, sin reiniciar
EN_VIVO = {
    "difficulty": (lambda v: v in ("peaceful", "easy", "normal", "hard"), "difficulty {}"),
    "gamemode": (lambda v: v in MODOS_JUEGO, "defaultgamemode {}"),
    "player-idle-timeout": (lambda v: v.isdigit() and int(v) <= 1440, "setidletimeout {}"),
}


def ajustes_en_vivo(cambios):
    if not isinstance(cambios, dict) or not cambios or any(k not in EN_VIVO or not isinstance(v, str) or not EN_VIVO[k][0](v) for k, v in cambios.items()):
        raise ValueError("Ajuste no valido")
    _poner_props(cambios)          # queda guardado para cuando el servidor se reinicie
    salida = []
    for k, v in cambios.items():
        try:
            salida.append(_rcon(EN_VIVO[k][1].format(v)) or "ok")
        except Exception as e:
            salida.append(f"(se aplicara al prender el servidor: {str(e)[:80]})")
    anotar("ajustes sin reiniciar: " + ", ".join(f"{k}={v}" for k, v in cambios.items()))
    return 0, "Listo, sin reiniciar.\n" + "\n".join(salida)


def cambio_con_reinicio(tipo, d):
    datos, desc = validar_cambio(tipo, d)
    if tipo == "mod_instalar":      # revisar ya si se puede instalar (version de Fabric Loader, Java...)
        codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/instalar_mod.py {datos['slug']} --revisar", timeout=300)
        if codigo:
            texto = (err or out).strip().splitlines()[-1] if (err or out).strip() else "error desconocido"
            return 1, texto.replace("FALTA_LOADER|", "")
    cuando = d.get("cuando") or "ahora"
    if cuando not in ("ahora", "vacio", "manual"):
        raise ValueError("Opcion no valida")
    if cuando == "ahora":
        if not OPERACION.acquire(blocking=False):
            raise ValueError("Ya se estan aplicando cambios. Espera a que termine.")
        try:
            codigo, msg = ejecutar_cambios([{"tipo": tipo, "datos": datos, "desc": desc}])
        finally:
            OPERACION.release()
        anotar(f"{desc} -> {'ok' if codigo == 0 else 'error (deshecho)'}")
        return codigo, msg
    with PEND_LOCK:
        lista = _pendientes()
        if len(lista) >= 30:
            raise ValueError("Hay demasiados cambios pendientes. Aplicalos o quita algunos.")
        lista.append({"id": secrets.token_hex(4), "tipo": tipo, "datos": datos, "desc": desc, "cuando": cuando,
                      "creado": int(time.time())})
        guardar(PENDIENTES_F, lista)
    anotar(f"pendiente ({cuando}): {desc}")
    return 0, (f"Guardado. Se aplicara cuando no haya nadie conectado (deja el programa abierto): {desc}" if cuando == "vacio"
               else f"Guardado como pendiente. Aplicalo cuando quieras con el boton 'Aplicar ahora': {desc}")


def accion_mundos_mods(tipo, d):
    if tipo == "mundo_renombrar":
        a, b = _nombre_mundo(d.get("nombre")), _nombre_mundo(d.get("nuevo"))
        if _gm("info")["mundo_activo"] == a:
            return cambio_con_reinicio("mundo_renombrar_activo", d)
        r = _gm("renombrar", a, b)
        anotar(f"mundo renombrado '{a}' -> '{b}'")
        return 0, r["mensaje"]
    if tipo == "ajustes_vivo":
        return ajustes_en_vivo(d.get("cambios"))
    if tipo in CON_REINICIO:
        return cambio_con_reinicio(tipo, d)
    if tipo == "pendientes_aplicar":
        return aplicar_pendientes()
    if tipo == "pendientes_quitar":
        pid = d.get("id")
        with PEND_LOCK:
            lista = _pendientes()
            nueva = [p for p in lista if p["id"] != pid] if pid != "todos" else []
            guardar(PENDIENTES_F, nueva)
        anotar("pendientes descartados" if pid == "todos" else f"pendiente descartado {pid}")
        return 0, "Cambio descartado." if pid != "todos" else "Se descartaron todos los cambios pendientes."
    if tipo == "lista_mundo":
        nombre = _nombre_mundo(d.get("nombre"), "Mundo")
        jugadores = d.get("jugadores")
        if not isinstance(jugadores, list) or len(jugadores) > 200 or not all(isinstance(j, str) and NOMBRE_OK.match(j) for j in jugadores):
            raise ValueError("Lista no valida")
        info = _gm("info")
        if info["mundo_activo"] == nombre:      # mundo activo: en vivo por la consola
            actual = set(_gm("lista-ver", nombre)["jugadores"])
            nuevos = set(jugadores)
            quitar = {j.lower() for j in actual} - {j.lower() for j in nuevos}
            agregar = {j.lower(): j for j in nuevos if j.lower() not in {a.lower() for a in actual}}
            for j in sorted(a for a in actual if a.lower() in quitar):
                _lista_quitar(j)
            sin_cuenta = [j for j in sorted(agregar.values()) if _lista_agregar(j)[0]]
            anotar(f"lista blanca de '{nombre}': +{sorted(agregar.values())} -{sorted(quitar)}")
            if sin_cuenta:
                return 1, f"Lista blanca actualizada, menos {', '.join(sin_cuenta)}: Minecraft no encontro esa cuenta."
            return 0, "Lista blanca actualizada."
        r = _gm("lista-poner", nombre, ",".join(jugadores))
        anotar(f"lista blanca de '{nombre}' -> {r['jugadores']}")
        extra = f" No se pudo agregar a {', '.join(r['sin_datos'])}: nunca ha entrado al servidor; agregalo cuando ese mundo este activo." if r["sin_datos"] else ""
        return 0, "Lista guardada." + extra
    return accion_mundos_mods_simple(tipo, d)


def accion_mundos_mods_simple(tipo, d):
    if tipo == "mundo_borrar":
        nombre = d.get("nombre")
        if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
            raise ValueError("Mundo no valido")
        r = _gm("borrar-mundo", nombre, timeout=300)
        anotar(f"MUNDO BORRADO '{nombre}'")
        return 0, r["mensaje"]
    if tipo == "mundo_duplicar":
        origen, destino = d.get("origen"), d.get("destino")
        if not all(isinstance(x, str) and MUNDO_OK.match(x) for x in (origen, destino)):
            raise ValueError("Nombre no valido: usa letras, numeros, - o _ (sin espacios ni acentos).")
        activo = _gm("info")["mundo_activo"] == origen
        if activo:   # que el servidor no escriba el mundo mientras se copia
            try:
                _rcon("save-off"); _rcon("save-all flush")
            except Exception:
                activo = False
        try:
            r = _gm("duplicar", origen, destino, timeout=1200)
        finally:
            if activo:
                try:
                    _rcon("save-on")
                except Exception:
                    pass
        anotar(f"mundo duplicado '{origen}' -> '{destino}'")
        return 0, r["mensaje"]
    if tipo == "mod_borrar":
        archivo = d.get("archivo")
        if not (isinstance(archivo, str) and JAR_OK.match(archivo)):
            raise ValueError("Mod no valido")
        r = _gm("borrar-mod", archivo)
        anotar(f"mod borrado {archivo}")
        return 0, r["mensaje"]
    return None


# ------------------------------------------------------------ crear un servidor nuevo (asistente)
TIPOS_SERVIDOR = ("vanilla", "paper", "purpur", "fabric", "quilt", "forge", "neoforge")
MODS_FABRIC = ("fabric-api", "lithium", "ferrite-core")      # se instalan solos en un servidor Fabric nuevo
VERSION_MC_OK = re.compile(r"^[0-9a-z][0-9a-z.\-_]{0,40}$")
LOADER_MC_OK = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+\-_]{0,60}$")
EULA_URL = "https://aka.ms/MinecraftEULA"
_CACHE_RED = {}      # url -> (hora, datos): las listas de versiones se guardan 1 hora
_CACHE_LOCK = threading.Lock()


def _red(url, crudo=False, ttl=3600):
    """GET con cache de 1 h (JSON salvo crudo=True)."""
    with _CACHE_LOCK:
        c = _CACHE_RED.get(url)
        if c and time.time() - c[0] < ttl:
            return c[1]
    req = urllib.request.Request(url, headers={"User-Agent": "BlockHost/2.0 (https://github.com/blockhost)"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            datos = r.read()
    except urllib.error.URLError as e:
        # algunos Windows no tienen la raiz nueva de Let's Encrypt (pasa con Quilt): se reintenta con la lista
        # de certificados de certifi si esta instalada. La verificacion nunca se apaga.
        if "CERTIFICATE_VERIFY_FAILED" not in str(e):
            raise
        try:
            import ssl, certifi
        except ImportError:
            raise e
        with urllib.request.urlopen(req, timeout=25, context=ssl.create_default_context(cafile=certifi.where())) as r:
            datos = r.read()
    datos = datos.decode("utf-8", "replace") if crudo else json.loads(datos)
    with _CACHE_LOCK:
        _CACHE_RED[url] = (time.time(), datos)
    return datos


def _tupla_v(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:5])


def _mojang():
    """Manifiesto oficial: {id: (posicion, es_release, url)} con la mas nueva en posicion 0."""
    m = _red("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json")
    return {v["id"]: (i, v["type"] == "release", v["url"]) for i, v in enumerate(m["versions"])}, m["latest"]["release"]


def _ordenar(ids, moj):
    """La mas nueva primero: por la fecha de Mojang; las que Mojang no conoce, por numero."""
    conocidas = sorted((v for v in ids if v in moj), key=lambda v: moj[v][0])
    otras = sorted((v for v in ids if v not in moj), key=_tupla_v, reverse=True)
    res = []
    for v in conocidas:              # cada desconocida entra antes de la primera conocida con numero menor
        while otras and _tupla_v(otras[0]) > _tupla_v(v):
            res.append(otras.pop(0))
        res.append(v)
    return res + otras


def _es_snapshot(v, moj):
    if v in moj:
        return not moj[v][1]
    return bool(re.search(r"[a-z]", v))


def _mc_de_neoforge(v):
    p = v.split("-")[0].split(".")
    if not all(x.isdigit() for x in p) or len(p) < 3:
        return None
    if int(p[0]) >= 26:
        return f"{p[0]}.{p[1]}" + (f".{p[2]}" if p[2] != "0" else "")
    return f"1.{p[0]}" + (f".{p[1]}" if p[1] != "0" else "")


def _forge_versiones():
    xml = _red("https://maven.minecraftforge.net/net/minecraftforge/forge/maven-metadata.xml", crudo=True)
    res = {}
    for v in re.findall(r"<version>([^<]+)</version>", xml):
        mc, _, fv = v.partition("-")
        if fv and VERSION_MC_OK.match(mc) and LOADER_MC_OK.match(fv):
            res.setdefault(mc, []).append(fv)
    return res


def _paper_builds(v):
    return _red(f"https://fill.papermc.io/v3/projects/paper/versions/{v}/builds")


def versiones_minecraft(tipo="vanilla", snapshots=False):
    """Versiones de Minecraft para un tipo de servidor, la mas nueva primero, con la recomendada marcada."""
    if tipo not in TIPOS_SERVIDOR:
        raise ValueError("Tipo de servidor no valido")
    moj, ultima_release = _mojang()
    recomendada = None
    if tipo == "vanilla":
        ids = list(moj)
        recomendada = ultima_release
    elif tipo == "paper":
        p = _red("https://fill.papermc.io/v3/projects/paper")
        ids = [v for grupo in p["versions"].values() for v in grupo]
        for v in [x for x in _ordenar(ids, moj) if not _es_snapshot(x, moj)][:6]:
            try:
                if any(b.get("channel") == "STABLE" for b in _paper_builds(v)):
                    recomendada = v
                    break
            except Exception:
                pass
    elif tipo == "purpur":
        p = _red("https://api.purpurmc.org/v2/purpur")
        ids = list(p["versions"])
        recomendada = p.get("metadata", {}).get("current")
    elif tipo in ("fabric", "quilt"):
        url = "https://meta.fabricmc.net/v2/versions/game" if tipo == "fabric" else "https://meta.quiltmc.org/v3/versions/game"
        lista = _red(url)
        ids = [x["version"] for x in lista]
        recomendada = next((x["version"] for x in lista if x.get("stable")), None)
        estables = {x["version"] for x in lista if x.get("stable")}
        moj = {**moj, **{v: (moj.get(v, (10 ** 6,))[0], v in estables, "") for v in ids}}
    elif tipo == "forge":
        ids = list(_forge_versiones())
        promos = _red("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")["promos"]
        recomendada = next((v for v in _ordenar(ids, moj) if f"{v}-recommended" in promos), None)
    else:
        todas = _red("https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge")["versions"]
        por_mc = {}
        for v in todas:
            mc = _mc_de_neoforge(v)
            if mc:
                por_mc.setdefault(mc, []).append(v)
        ids = list(por_mc)
        recomendada = next((v for v in _ordenar(ids, moj) if not _es_snapshot(v, moj)
                            and any("beta" not in x for x in por_mc[v])), None)
    ids = [v for v in dict.fromkeys(ids) if isinstance(v, str) and VERSION_MC_OK.match(v)]
    orden = _ordenar(ids, moj)
    if recomendada not in orden:
        recomendada = next((v for v in orden if not _es_snapshot(v, moj)), orden[0] if orden else None)
    lista = [{"id": v, "snapshot": _es_snapshot(v, moj), "recomendada": v == recomendada}
             for v in orden if snapshots or not _es_snapshot(v, moj) or v == recomendada]
    return {"tipo": tipo, "versiones": lista, "recomendada": recomendada, "snapshots": bool(snapshots)}


def _java_de(version):
    """Java que pide Mojang para esa version (campo javaVersion.majorVersion)."""
    try:
        moj, _ = _mojang()
        if version in moj:
            return int(_red(moj[version][2]).get("javaVersion", {}).get("majorVersion") or 8), True
    except Exception:
        pass
    t = _tupla_v(version)
    n = 25 if t and t[0] >= 26 else 21 if t >= (1, 20, 5) else 17 if t >= (1, 18) else 16 if t >= (1, 17) else 8
    return n, False


def _red_o_vacio(url, vacio):
    """Como _red, pero si la API dice 404 (no hay nada para esa version) devuelve vacio."""
    try:
        return _red(url)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return vacio
        raise


def detalle_version(tipo, version):
    """Lo que hace falta saber de una version: Java, versiones del loader (o build) y la recomendada."""
    if tipo not in TIPOS_SERVIDOR:
        raise ValueError("Tipo de servidor no valido")
    if not (isinstance(version, str) and VERSION_MC_OK.match(version)):
        raise ValueError("Version no valida")
    java, de_mojang = _java_de(version)
    loaders, rec, aviso, build = [], None, "", None
    if tipo == "fabric":
        lista = _red_o_vacio(f"https://meta.fabricmc.net/v2/versions/loader/{version}", [])
        loaders = [{"version": x["loader"]["version"], "estable": bool(x["loader"].get("stable"))} for x in lista][:40]
    elif tipo == "quilt":
        vs = sorted({x["loader"]["version"] for x in _red_o_vacio(f"https://meta.quiltmc.org/v3/versions/loader/{version}", [])}, key=_tupla_v, reverse=True)
        loaders = [{"version": v, "estable": "-" not in v} for v in vs][:40]
    elif tipo == "forge":
        promos = _red("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")["promos"]
        buena = promos.get(f"{version}-recommended")
        vs = sorted(_forge_versiones().get(version, []), key=_tupla_v, reverse=True)
        loaders = [{"version": v, "estable": v == buena} for v in vs][:40]
        rec = buena or (vs[0] if vs else None)
    elif tipo == "neoforge":
        todas = _red("https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge")["versions"]
        vs = sorted((v for v in todas if _mc_de_neoforge(v) == version), key=_tupla_v, reverse=True)
        loaders = [{"version": v, "estable": "beta" not in v} for v in vs][:40]
    elif tipo == "paper":
        bs = _red_o_vacio(f"https://fill.papermc.io/v3/projects/paper/versions/{version}/builds", [])
        b = next((x for x in bs if x.get("channel") == "STABLE"), bs[0] if bs else None)
        if b:
            build = {"id": str(b["id"]), "estable": b.get("channel") == "STABLE"}
            if not build["estable"]:
                aviso = "Esta version de Paper todavia es experimental."
        try:
            minimo = int(_red(f"https://fill.papermc.io/v3/projects/paper/versions/{version}")["version"]["java"]["version"]["minimum"])
            java = max(java, minimo)
        except Exception:
            pass
    elif tipo == "purpur":
        b = _red_o_vacio(f"https://api.purpurmc.org/v2/purpur/{version}/latest", {})
        build = {"id": str(b.get("build", "")), "estable": (b.get("metadata") or {}).get("type") != "experimental"} if b else None
        if build and not build["estable"]:
            aviso = "Esta version de Purpur todavia es experimental."
    if loaders and not rec:
        rec = next((x["version"] for x in loaders if x["estable"]), loaders[0]["version"])
    if tipo in ("fabric", "quilt", "forge", "neoforge") and not loaders:
        aviso = f"{tipo.capitalize() if tipo != 'neoforge' else 'NeoForge'} todavia no tiene soporte para esta version. Elige otra."
    if tipo in ("paper", "purpur") and not build:
        aviso = "No hay ninguna descarga para esta version. Elige otra."
    if java == 16:
        java = 17
    return {"tipo": tipo, "version": version, "java": java, "java_de_mojang": de_mojang, "loaders": loaders,
            "loader": rec, "build": build, "aviso": aviso}


INSTALADOR = [None]       # en Windows: el proceso del instalador


def estado_instalacion():
    if SESION.modo == "windows":
        w = _winsrv()
        nova = w.NOVA
        progreso = cargar(os.path.join(nova, "instalacion.json"), None)
        cfg = cargar(os.path.join(nova, "config.json"), {}) or {}
        carpeta = os.path.isdir(w.DIR) and bool(os.listdir(w.DIR))
        servicio = w.leer_arranque() is not None
        instalando = INSTALADOR[0] is not None and INSTALADOR[0].poll() is None
        return {"instalado": carpeta and servicio, "carpeta": carpeta, "servicio": servicio, "instalando": instalando,
                "apt": True, "windows": True, "progreso": progreso if isinstance(progreso, dict) else None,
                "servidor": cfg.get("servidor") if isinstance(cfg.get("servidor"), dict) else None}
    _, out, _ = SESION.ejecutar("test -n \"$(ls -A ~/minecraft-server 2>/dev/null)\" && echo CARPETA; "
                                "systemctl cat minecraft >/dev/null 2>&1 && echo SERVICIO; "
                                "pgrep -f '[i]nstalar_servidor[.]py' >/dev/null && echo INSTALANDO; "     # [i]: que no se encuentre a si mismo
                                "command -v apt-get >/dev/null && echo APT; echo @@CFG; cat ~/BlockHost/config.json 2>/dev/null; "
                                "echo; echo @@EST; cat ~/BlockHost/instalacion.json 2>/dev/null")
    marcas, _, resto = out.partition("@@CFG")
    cfg_txt, _, js = resto.partition("@@EST")
    try:
        progreso = json.loads(js) if js.strip() else None
    except ValueError:
        progreso = None
    try:
        servidor = (json.loads(cfg_txt) or {}).get("servidor") if cfg_txt.strip() else None
    except (ValueError, AttributeError):
        servidor = None
    return {"instalado": "CARPETA" in marcas and "SERVICIO" in marcas, "carpeta": "CARPETA" in marcas,
            "servicio": "SERVICIO" in marcas, "instalando": "INSTALANDO" in marcas, "apt": "APT" in marcas,
            "progreso": progreso, "servidor": servidor if isinstance(servidor, dict) else None}


def instalar_servidor(d):
    tipo, ver, loader = d.get("servidor") or "fabric", d.get("version"), d.get("loader") or ""     # d["tipo"] es la accion
    if tipo not in TIPOS_SERVIDOR:
        raise ValueError("Tipo de servidor no valido")
    if not (isinstance(ver, str) and VERSION_MC_OK.match(ver)):
        raise ValueError("Version no valida")
    if not (isinstance(loader, str) and (not loader or LOADER_MC_OK.match(loader))):
        raise ValueError("Version del loader no valida")
    if d.get("eula") is not True:
        raise ValueError("Hay que aceptar la licencia de Minecraft (EULA).")
    jugador = d.get("jugador") or ""
    if not isinstance(jugador, str) or jugador and not re.fullmatch(r"[A-Za-z0-9_]{3,16}", jugador):
        raise ValueError("Tu nombre de jugador de Minecraft Java debe tener de 3 a 16 letras, numeros o _.")
    try:
        maximo = int(d.get("max_jugadores") or 10)
        ram = int(d.get("ram_mb") or 0)
    except (TypeError, ValueError):
        raise ValueError("Numero no valido")
    if ram and not 512 <= ram <= 262144:
        raise ValueError("RAM fuera de rango")
    op = {"tipo": tipo, "version": ver, "loader": loader, "eula": True, "jugador": jugador,
          "motd": _texto(d.get("motd") or "Mi servidor de Minecraft", 59),
          "dificultad": d.get("dificultad") if d.get("dificultad") in ("peaceful", "easy", "normal", "hard") else "easy",
          "modo": d.get("modo") if d.get("modo") in ("survival", "creative", "adventure") else "survival",
          "max_jugadores": max(1, min(maximo, 100)), "ram_mb": ram,
          "mods": list(MODS_FABRIC) if tipo == "fabric" else [], "reemplazar": d.get("reemplazar") is True}
    est = estado_instalacion()
    if (est["carpeta"] or est["servicio"]) and not op["reemplazar"]:
        raise ValueError("Ya hay un servidor en esta computadora. Marca la casilla para guardarlo aparte y crear uno nuevo.")
    if est["instalando"]:
        raise ValueError("Ya se esta instalando.")
    if not est["apt"]:
        raise ValueError("El instalador solo funciona en Linux con apt (Debian, Ubuntu, Linux Mint).")
    if est["carpeta"] and op["reemplazar"]:
        # un mundo no se puede bajar de version: antes de cambiar de version o de tipo, siempre una copia
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/respaldo.py", timeout=1800)
        anotar(f"respaldo antes de crear otro servidor -> {'ok' if codigo == 0 else 'error'}")
        if codigo:
            raise RuntimeError("No se pudo hacer la copia de seguridad del servidor actual, asi que no se cambio nada. "
                               + ((out + err).strip()[-200:] or ""))
    if SESION.modo == "windows":
        return _instalar_windows(op)
    _, casa, _ = SESION.ejecutar('printf %s "$HOME"')
    casa = casa.strip()
    if not re.fullmatch(r"/[A-Za-z0-9._/\-]{1,200}", casa):
        raise RuntimeError("No se pudo saber la carpeta personal del usuario.")
    u = SESION.usuario
    codigo, _, err = SESION.ejecutar("mkdir -p ~/BlockHost && rm -f ~/BlockHost/instalacion.json ~/BlockHost/instalacion.log && "
                                     "umask 077 && cat > ~/BlockHost/opciones-instalacion.json", entrada=json.dumps(op))
    if codigo:
        raise RuntimeError(err.strip()[-200:] or "No se pudo preparar la instalacion")
    q = shlex.quote
    bh = casa + "/BlockHost/"
    interno = f"python3 {q(bh + 'instalar_servidor.py')} {q(u)} {q(bh + 'opciones-instalacion.json')} </dev/null >>{q(bh + 'instalacion.log')} 2>&1 &"
    codigo, out, err = SESION.root("setsid sh -c " + q(interno))
    if codigo:
        raise RuntimeError((err or out).strip()[-200:] or "No se pudo empezar (revisa que tu usuario pueda usar sudo)")
    anotar(f"creacion de servidor iniciada: {tipo} {ver} {loader}".strip() + (" (el anterior se guarda aparte)" if op["reemplazar"] else ""))
    return 0, "Instalacion iniciada."


def _instalar_windows(op):
    w = _winsrv()
    os.makedirs(w.NOVA, exist_ok=True)
    for f in ("instalacion.json", "instalacion.log"):
        try:
            os.remove(os.path.join(w.NOVA, f))
        except OSError:
            pass
    opciones = os.path.join(w.NOVA, "opciones-instalacion.json")
    with open(opciones, "w", encoding="utf-8") as f:
        json.dump(op, f)
    log = open(os.path.join(w.NOVA, "instalacion.log"), "ab")
    INSTALADOR[0] = subprocess.Popen(script_cmd("instalar_servidor.py", "--windows", opciones), cwd=w.NOVA,
                                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=0x08000000)
    log.close()
    anotar(f"creacion de servidor iniciada en Windows: {op['tipo']} {op['version']} {op['loader']}".strip())
    return 0, "Instalacion iniciada."


# ---------------------------------------------------------------- actualizaciones (GitHub Releases)
_ACT = {"hora": 0, "info": None}


def _version_tupla(v):
    nums = re.findall(r"\d+", str(v or ""))[:3]
    return tuple(int(x) for x in nums) + (0,) * (3 - len(nums))


def _github(url, binario=False, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "BlockHost/" + VERSION, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read() if binario else json.loads(r.read().decode("utf-8"))


def _paquete_linux():
    """Nombre del paquete de esta PC Linux, o None si la arquitectura no esta soportada."""
    import actualizar_linux
    try:
        return actualizar_linux.nombre_paquete()
    except ValueError:
        return None


def buscar_actualizacion(forzar=False):
    """{"actual", "nueva", "hay", "notas", "url", "puede_instalar"}. Revisa GitHub como mucho cada 6 horas."""
    if not forzar and _ACT["info"] and time.time() - _ACT["hora"] < 6 * 3600:
        return _ACT["info"]
    info = {"actual": VERSION, "nueva": None, "hay": False, "notas": "", "url": f"https://github.com/{REPO}/releases/latest",
            "puede_instalar": False, "error": None}
    try:
        rel = _github(f"https://api.github.com/repos/{REPO}/releases/latest")
        nueva = str(rel.get("tag_name") or "").lstrip("vV")
        info.update(nueva=nueva, notas=str(rel.get("body") or "")[:2000])
        if str(rel.get("html_url") or "").startswith(f"https://github.com/{REPO}/"):
            info["url"] = rel["html_url"]
        info["hay"] = bool(nueva) and _version_tupla(nueva) > _version_tupla(VERSION)
        assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets") or [] if isinstance(a, dict)}
        paquete = ASSET_WINDOWS if SISTEMA == "windows" else _paquete_linux() if SISTEMA == "linux" else None
        info["puede_instalar"] = bool(paquete and getattr(sys, "frozen", False)
                                      and assets.get(paquete) and assets.get(paquete + ".sha256")
                                      and _se_puede_escribir())     # carpeta protegida: "Descargar" abre la pagina
        _ACT["assets"] = assets
        info["assets"] = assets           # la descarga usa los de esta misma version (no los de una revision posterior)
    except Exception as e:
        info["error"] = "No se pudo revisar si hay version nueva (" + str(e)[:80] + ")"
    _ACT.update(hora=time.time(), info=info)
    return info


def _script_actualizar(pid, raiz_nueva, base, raiz, exe, relanzar=None, agente_vivo=False, log=None):
    """Texto del .ps1 que cambia los archivos cuando BlockHost se cierra y lo vuelve a abrir."""
    q = lambda t: "'" + str(t).replace("'", "''") + "'"
    # todo BlockHost.exe de esta carpeta (agente, vigilante, otra ventana) tiene los archivos abiertos: se cierra
    parar = (f"Get-CimInstance Win32_Process -Filter \"Name='BlockHost.exe'\" | Where-Object {{ $_.ExecutablePath -eq {q(exe)} }}"
             " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }\nStart-Sleep -Seconds 1\n")
    # relanzar: argumentos del agente (--agente) o de la ventana (--seccion x); agente_vivo: tambien se vuelve a abrir el agente
    if relanzar:
        abrir = f"Start-Process -FilePath {q(exe)} -ArgumentList @(" + ", ".join(q(a) for a in relanzar) + ")\n"
    else:
        abrir = f"Start-Process -FilePath {q(exe)}\n"
    if agente_vivo:
        abrir += f"Start-Process -FilePath {q(exe)} -ArgumentList @('--agente')\n"
    # robocopy: 8 o mas = fallo; con archivos mezclados no se vuelve a abrir
    fallo = (f"if ($r1 -ge 8 -or $r2 -ge 8) {{\n"
             f"  Add-Content -LiteralPath {q(log or LOG_F)} -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + "
             f"\"  la actualizacion fallo (robocopy $r1/$r2): BlockHost quedo a medias, reinstalalo\")\n"
             f"  exit 1\n}}\n")
    return f"""$ErrorActionPreference = 'SilentlyContinue'
Wait-Process -Id {pid} -Timeout 60
Start-Sleep -Seconds 1
{parar}robocopy {q(os.path.join(raiz_nueva, 'app', '_internal'))} {q(os.path.join(base, '_internal'))} /MIR /R:10 /W:1 /NFL /NDL /NJH /NJS | Out-Null
$r1 = $LASTEXITCODE
robocopy {q(raiz_nueva)} {q(raiz)} /E /XD _internal /R:10 /W:1 /NFL /NDL /NJH /NJS | Out-Null
$r2 = $LASTEXITCODE
{fallo}{abrir}"""


# La ventana baja la version nueva sola (segundo plano) y la deja en DATOS/actualizacion con listo.json.
# Se aplica con "Reiniciar para actualizar" o la proxima vez que se abre BlockHost. El agente sigue con
# instalar_actualizacion (usa el paquete ya bajado si es el mismo). Un cerrojo evita que dos procesos lo toquen a la vez.
_DESC = {"descargando": False, "lista": False, "error": None, "intentado": None}
_DESC_LOCK = threading.Lock()
ES_VENTANA = [False]                  # True solo en el proceso de la ventana (no en el agente)
CERROJO_VENCE_S = 600
SECCION_OK = re.compile(r"[a-z]{1,20}(/[a-z]{1,20})?")


def _carpeta_act():
    return os.path.join(DATOS, "actualizacion")


def _tomar_cerrojo_act():
    """True si este proceso puede tocar DATOS/actualizacion (nadie mas la esta bajando o aplicando)."""
    ruta = os.path.join(DATOS, "actualizacion.lock")
    try:
        if time.time() - os.path.getmtime(ruta) > CERROJO_VENCE_S or _cerrojo_huerfano(ruta):
            os.remove(ruta)
    except OSError:
        pass
    try:
        fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:
        return False
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    return True


def _cerrojo_huerfano(ruta):
    """True si el cerrojo es de otro proceso que ya no existe (p. ej. la version vieja que aplico la
    actualizacion y salio sin soltarlo). Si no se puede leer el pid, se respeta hasta que vence."""
    try:
        import psutil
        with open(ruta, encoding="ascii") as f:
            pid = int(f.read().strip())
        return pid != os.getpid() and not psutil.pid_exists(pid)
    except (OSError, ValueError, ImportError):
        return False


def _mantener_cerrojo_act(cada_s=60):
    """Renueva la hora del cerrojo cada minuto hasta que se active el Event devuelto."""
    parar = threading.Event()

    def renovar():
        while not parar.wait(cada_s):
            try:
                os.utime(os.path.join(DATOS, "actualizacion.lock"))
            except OSError:
                pass
    threading.Thread(target=renovar, daemon=True).start()
    return parar


def _fallo_antes(version):
    """True si ya se intento pasar de esta version a `version` y se volvio a abrir la misma: ese paquete no se reusa."""
    intento = cargar(os.path.join(_carpeta_act(), "intento.json"), None)
    return isinstance(intento, dict) and intento.get("desde") == VERSION and intento.get("hacia") == version


def _soltar_cerrojo_act():
    try:
        os.remove(os.path.join(DATOS, "actualizacion.lock"))
    except OSError:
        pass


def _paquete_actual():
    return _paquete_linux() if SISTEMA == "linux" else ASSET_WINDOWS


def _se_puede_escribir():
    """Hay que poder escribir donde esta instalado BlockHost (en Linux se cambia la carpeta entera)."""
    try:
        destino = _destino_linux() if SISTEMA == "linux" else RAIZ
        prueba = os.path.join(destino, ".blockhost-prueba")
        open(prueba, "w").close()
        os.remove(prueba)
        return SISTEMA != "linux" or os.access(os.path.dirname(destino), os.W_OK)
    except OSError:
        return False


def _sha_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def _paquete_listo():
    """{"version","paquete","sha256","sistema","ruta"} si hay un paquete bajado, de este sistema y con la huella bien."""
    try:
        with open(os.path.join(_carpeta_act(), "listo.json"), encoding="utf-8") as f:
            d = json.load(f)
        paquete = str(d.get("paquete") or "")
        if d.get("sistema") != SISTEMA or paquete != _paquete_actual() or not re.fullmatch(r"[0-9a-f]{64}", str(d.get("sha256"))):
            return None
        ruta = os.path.join(_carpeta_act(), paquete)
        if _sha_archivo(ruta) != d["sha256"]:
            return None
        return {"version": str(d.get("version") or ""), "paquete": paquete, "sha256": d["sha256"], "sistema": SISTEMA, "ruta": ruta}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _descargar_paquete(info):
    """Baja el paquete de `info["nueva"]` y su huella; lo deja en DATOS/actualizacion solo si la huella coincide."""
    assets = info.get("assets") or _ACT.get("assets") or {}
    paquete = _paquete_actual()
    url, url_sha = assets.get(paquete), assets.get(str(paquete) + ".sha256")
    if not all(str(u).startswith(f"https://github.com/{REPO}/releases/download/") for u in (url, url_sha)):
        raise RuntimeError("Enlace de descarga no valido")
    carpeta = _carpeta_act()
    shutil.rmtree(carpeta, ignore_errors=True)
    os.makedirs(carpeta)
    esperado = _github(url_sha, binario=True).decode("ascii", "replace").split()[0].lower()
    parar = _mantener_cerrojo_act()       # una descarga lenta no debe parecer un cerrojo abandonado
    try:
        datos = _github(url, binario=True, timeout=300)
    finally:
        parar.set()
    if not re.fullmatch(r"[0-9a-f]{64}", esperado) or hashlib.sha256(datos).hexdigest() != esperado:
        shutil.rmtree(carpeta, ignore_errors=True)
        raise RuntimeError("La descarga llego danada (la huella no coincide). Prueba otra vez mas tarde.")
    ruta = os.path.join(carpeta, paquete)
    with open(ruta + ".parte", "wb") as f:
        f.write(datos)
    os.replace(ruta + ".parte", ruta)
    listo = {"version": info["nueva"], "paquete": paquete, "sha256": esperado, "sistema": SISTEMA}
    with open(os.path.join(carpeta, "listo.json"), "w", encoding="utf-8") as f:
        json.dump(listo, f)
    return {**listo, "ruta": ruta}


def _estado_actualizacion():
    with _DESC_LOCK:
        return {"descargando": _DESC["descargando"], "lista": _DESC["lista"], "error": _DESC["error"]}


def descargar_en_fondo(info, iniciar=None):
    """Si hay version nueva que se instala sola, la baja una vez en segundo plano (solo la ventana). True si empezo."""
    if not (ES_VENTANA[0] and info.get("hay") and info.get("puede_instalar") and info.get("nueva")):
        return False
    nueva = info["nueva"]
    with _DESC_LOCK:
        if _DESC["descargando"] or _DESC["intentado"] == nueva:
            return False
        _DESC.update(descargando=True, intentado=nueva, error=None)

    def bajar():
        lista, error = False, None
        if not _tomar_cerrojo_act():             # el agente (u otra ventana) la esta tocando: se reintenta despues
            with _DESC_LOCK:
                _DESC.update(descargando=False, intentado=None)
            return
        try:
            listo = _paquete_listo()
            if not (listo and listo["version"] == nueva) or _fallo_antes(nueva):
                _descargar_paquete(info)
            lista = True
            anotar(f"actualizacion {nueva} descargada")
        except Exception as e:
            error = "No se pudo descargar la actualización."
            anotar(f"no se pudo descargar la actualizacion {nueva}: {str(e)[:150]}")
        finally:
            _soltar_cerrojo_act()
        with _DESC_LOCK:
            _DESC.update(descargando=False, lista=lista, error=error)

    (iniciar or (lambda f: threading.Thread(target=f, daemon=True).start()))(bajar)
    return True


def info_actualizacion(forzar):
    """/api/actualizacion: lo de buscar_actualizacion + estado de la descarga. "Reintentar" (forzar) vuelve a probar."""
    info = buscar_actualizacion(forzar)
    if forzar:
        with _DESC_LOCK:
            if _DESC["error"] and not _DESC["descargando"]:
                _DESC.update(error=None, intentado=None)
    descargar_en_fondo(info)
    est = _estado_actualizacion()
    publico = {k: v for k, v in info.items() if k != "assets"}
    return {**publico, **est, "error": info.get("error") or est["error"]}


def instalar_actualizacion(relanzar=None):
    """Baja la version nueva (o usa la ya bajada), comprueba su huella (sha256) y cierra BlockHost para cambiar los archivos."""
    info = buscar_actualizacion(forzar=True)
    if not info["hay"]:
        raise ValueError("Ya tienes la version mas nueva.")
    if not info["puede_instalar"]:
        raise ValueError("Esta version se actualiza a mano: descargala desde la pagina de BlockHost.")
    if not _se_puede_escribir():
        raise RuntimeError("BlockHost esta en una carpeta protegida y no se puede actualizar solo. Descarga la version nueva a mano.")
    if not _tomar_cerrojo_act():
        raise RuntimeError("Ya se esta preparando una actualizacion. Prueba otra vez en unos minutos.")
    try:
        listo = _paquete_listo()
        if not (listo and listo["version"] == info["nueva"]) or _fallo_antes(info["nueva"]):
            listo = _descargar_paquete(info)
        return _aplicar_paquete(listo, relanzar)
    except Exception:
        _soltar_cerrojo_act()
        raise


def reiniciar_actualizacion(seccion=None):
    """"Reiniciar para actualizar": aplica el paquete ya bajado y vuelve a abrir la ventana en `seccion`."""
    if not ES_VENTANA[0]:
        raise ValueError("Esto se hace en tu computadora.")
    listo = _paquete_listo()
    if not listo or _version_tupla(listo["version"]) <= _version_tupla(VERSION):
        raise ValueError("La actualizacion todavia no esta lista.")
    if not _tomar_cerrojo_act():
        raise RuntimeError("Ya se esta preparando una actualizacion. Prueba otra vez en unos minutos.")
    seccion = seccion if isinstance(seccion, str) and SECCION_OK.fullmatch(seccion) else None
    try:
        return _aplicar_paquete(listo, seccion=seccion)
    except Exception:
        _soltar_cerrojo_act()
        raise


def aplicar_al_abrir():
    """Al abrir la ventana: si hay un paquete listo de una version mayor, se aplica (True: hay que salir sin abrir nada)."""
    listo = _paquete_listo()
    carpeta = _carpeta_act()
    if not listo:
        if os.path.isdir(carpeta) and _tomar_cerrojo_act():     # restos de una descarga a medias o vieja
            shutil.rmtree(carpeta, ignore_errors=True)
            _soltar_cerrojo_act()
        return False
    ya_fallo = _fallo_antes(listo["version"])
    if ya_fallo:                          # aviso y sin reintento sola, aunque el cerrojo siga tomado
        anotar(f"la actualizacion a {listo['version']} no se aplico; sigue la {VERSION}")
        with _DESC_LOCK:
            _DESC.update(error=f"No se pudo actualizar. Sigues con la versión {VERSION}.", intentado=listo["version"])
    if _version_tupla(listo["version"]) <= _version_tupla(VERSION) or ya_fallo:
        if _tomar_cerrojo_act():          # se borra solo si nadie mas lo esta usando
            shutil.rmtree(carpeta, ignore_errors=True)
            _soltar_cerrojo_act()
        return False
    if not _se_puede_escribir() or not _tomar_cerrojo_act():
        return False
    try:
        _aplicar_paquete(listo, al_abrir=True)
        return True
    except Exception as e:
        _soltar_cerrojo_act()
        anotar(f"no se pudo aplicar la actualizacion al abrir: {str(e)[:150]}")
        return False


def _preparar_windows(listo, relanzar, args_ventana):
    """Descomprime el zip ya verificado y escribe actualizar.ps1. Devuelve la ruta del script."""
    import zipfile
    carpeta = os.path.dirname(listo["ruta"])
    nuevo = os.path.join(carpeta, "nuevo")
    shutil.rmtree(nuevo, ignore_errors=True)
    with zipfile.ZipFile(listo["ruta"]) as z:
        for n in z.namelist():
            destino = os.path.normpath(os.path.join(nuevo, n))
            if not destino.startswith(os.path.normpath(nuevo) + os.sep):
                raise RuntimeError("El archivo de la actualizacion no es valido")
        z.extractall(nuevo)
    raiz_nueva = next((os.path.join(nuevo, d) for d in [""] + os.listdir(nuevo)
                       if os.path.isfile(os.path.join(nuevo, d, "app", "BlockHost.exe"))), None)
    if not raiz_nueva:
        raise RuntimeError("La actualizacion no trae BlockHost.exe")
    exe = os.path.join(BASE, "BlockHost.exe")
    script = os.path.join(carpeta, "actualizar.ps1")
    agente_vivo = relanzar is None and _agente_local() is not None
    with open(script, "w", encoding="utf-8-sig") as f:
        f.write(_script_actualizar(os.getpid(), raiz_nueva, BASE, RAIZ, exe, relanzar if relanzar is not None else args_ventana,
                                   agente_vivo, LOG_F))
    return script


def _aplicar_paquete(listo, relanzar=None, seccion=None, al_abrir=False):
    """Lanza el script que cambia los archivos con el paquete `listo` (ya verificado) y cierra este BlockHost.
    relanzar: argumentos del agente (None = es la ventana). al_abrir: la ventana aun no se abrio; quien llama sale."""
    args_ventana = ["--seccion", seccion] if seccion else []
    guardar(os.path.join(os.path.dirname(listo["ruta"]), "intento.json"), {"desde": VERSION, "hacia": listo["version"]})
    if SISTEMA == "linux":
        return _instalar_linux(listo["ruta"], listo["sha256"], listo["version"], relanzar, args_ventana, al_abrir)
    script = _preparar_windows(listo, relanzar, args_ventana)
    anotar(f"actualizando BlockHost {VERSION} -> {listo['version']}")
    try:
        _winsrv().parar_guardian()        # usa BlockHost.exe: hay que soltarlo para poder cambiarlo
    except Exception:
        pass
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", script],
                     creationflags=0x00000008 | 0x00000200 | 0x08000000, close_fds=True)
    if not al_abrir:
        _salir_pronto(relanzar)
    return 0, f"Actualizando a la version {listo['version']}. BlockHost se cierra y se vuelve a abrir solo."


def _salir_pronto(relanzar):
    def salir():
        SESION.cerrar()
        if relanzar is None:              # app.lock es de la ventana: el agente no lo borra
            try:
                os.remove(LOCK_F)
            except OSError:
                pass
        os._exit(0)
    threading.Timer(1.5, salir).start()


def _destino_linux():
    """Carpeta que se actualiza: la copia fija (~/.local/share/BlockHost) si existe; si no, donde corre BlockHost."""
    import actualizar_linux
    return actualizar_linux.CASA_APP if os.path.isdir(actualizar_linux.CASA_APP) else RAIZ


def _instalar_linux(tar, sha, nueva, relanzar, args_ventana=(), al_abrir=False):
    """Linux: un script sh cambia la carpeta del programa (ver actualizar_linux.py) y esta copia se cierra."""
    import actualizar_linux
    agente = relanzar is not None or _agente_local() is not None    # el agente se reinicia como servicio
    script = os.path.join(os.path.dirname(tar), "actualizar.sh")
    with open(script, "w", encoding="utf-8", newline="\n") as f:
        f.write(actualizar_linux.script(tar, sha, _destino_linux(), relanzar is None, agente, LOG_F, args_ventana))
    anotar(f"actualizando BlockHost {VERSION} -> {nueva}")
    if not actualizar_linux.lanzar(script):
        anotar("no se pudo iniciar el script de actualizacion")
        raise RuntimeError("No se pudo iniciar la actualizacion. Prueba otra vez mas tarde.")
    if not al_abrir:
        _salir_pronto(relanzar)
    return 0, f"Actualizando a la version {nueva}. BlockHost se cierra y se vuelve a abrir solo."


def abrir_eula():
    abrir_url(EULA_URL)
    return {"ok": True}


def accion(d):
    tipo = d.get("tipo")
    if tipo == "instalar_servidor":
        return instalar_servidor(d)
    if tipo == "actualizar_blockhost":
        return instalar_actualizacion()
    if tipo == "reiniciar_actualizacion":
        return reiniciar_actualizacion(d.get("seccion"))
    if tipo == "abrir_pagina_blockhost":
        abrir_url(buscar_actualizacion()["url"])
        return 0, "Abriendo la pagina de BlockHost..."
    if tipo == "opciones_windows":
        if SESION.modo != "windows":
            raise ValueError("Solo cuando el servidor esta en esta computadora")
        cambios = d.get("cambios")
        if not isinstance(cambios, dict) or not cambios:
            raise ValueError("Nada que cambiar")
        o = _winsrv().guardar_opciones(cambios)
        anotar(f"opciones de esta computadora: {cambios}")
        return 0, "Guardado." if o else "Guardado."
    if tipo == "firewall_windows":
        if SESION.modo != "windows":
            raise ValueError("Solo cuando el servidor esta en esta computadora")
        e = _winsrv().abrir_firewall()
        anotar(f"firewall: puertos {e['puertos']} abiertos")
        return 0, "Listo: el puerto " + ", ".join(map(str, e["puertos"])) + " esta abierto para tus amigos."
    if tipo.startswith(("mundo_", "mod_", "mods_", "ajustes_", "pendientes_", "lista_mundo", "loader_", "icono_", "memoria_")) if isinstance(tipo, str) else False:
        if tipo in ("mundo_borrar", "mundo_duplicar", "mod_borrar") and OPERACION.locked():
            raise ValueError("Se estan aplicando cambios al servidor. Espera a que termine.")
        r = accion_mundos_mods(tipo, d)
        if r is None:
            raise ValueError("Accion no valida")
        return r
    if tipo == "despertador":
        return despertador_poner(d)
    if tipo == "aceptar_eula":
        if d.get("acepto") is not True:
            raise ValueError("Hay que aceptar la licencia de Minecraft (EULA).")
        codigo, out, err = SESION.ejecutar("cd ~/minecraft-server && printf '%s\\n' '# Aceptada en BlockHost (https://aka.ms/MinecraftEULA)' 'eula=true' > eula.txt")
        if codigo:
            raise RuntimeError((err or out).strip()[-200:] or "No se pudo guardar")
        anotar("EULA aceptada por el usuario")
        _mc("restart")
        return 0, "Licencia aceptada. Prendiendo el servidor..."
    if tipo == "teleport":
        j = _jugador(d.get("jugador"))
        destino = d.get("destino") or {}
        if destino.get("tipo") == "jugador":
            otro = _jugador(destino.get("jugador"))
            cmd = f"tp {j} {otro}"
        elif destino.get("tipo") == "coords":
            dim = DIMENSIONES.get(destino.get("dim"))
            if not dim:
                raise ValueError("Dimension no valida")
            x = _num(destino.get("x"), -30000000, 30000000)
            y = _num(destino.get("y"), -64, 320)
            z = _num(destino.get("z"), -30000000, 30000000)
            cmd = f"execute in {dim} run tp {j} {x:g} {y:g} {z:g}"
        else:
            raise ValueError("Destino no valido")
        anotar(f"teletransporte: {cmd}")
        return 0, _rcon(cmd)
    if tipo == "respaldo_ahora":
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/respaldo.py", timeout=1800)
        anotar(f"respaldo manual -> {'ok' if codigo == 0 else 'error'}")
        return codigo, (out + err).strip()[-500:]
    if tipo == "restaurar":
        archivo = d.get("archivo")
        if not (isinstance(archivo, str) and RESPALDO_OK.match(archivo)):
            raise ValueError("Respaldo no valido")
        if SESION.modo == "windows":
            codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/respaldo.py --restaurar {archivo}", timeout=900)
            anotar(f"MUNDO RESTAURADO desde {archivo} -> {'ok' if codigo == 0 else 'error'}")
            return codigo, (out + err).strip()[-600:]
        ruta = f"/home/{SESION.usuario}/respaldos/{archivo}"
        codigo, out, err = SESION.root(f"bash /home/{SESION.usuario}/BlockHost/restaurar.sh {shlex.quote(ruta)}")
        anotar(f"MUNDO RESTAURADO desde {archivo} -> {'ok' if codigo == 0 else 'error'}")
        return codigo, (out + err).strip()[-600:]
    if tipo == "borrar_respaldo":
        archivo = d.get("archivo")
        if not (isinstance(archivo, str) and RESPALDO_OK.match(archivo)):
            raise ValueError("Respaldo no valido")
        if SESION.modo == "windows":
            codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/respaldo.py --borrar {archivo}")
        else:
            codigo, out, err = SESION.ejecutar(f"rm -f -- ~/respaldos/{archivo}")
        anotar(f"respaldo borrado: {archivo} -> {'ok' if codigo == 0 else 'error'}")
        return codigo, "Respaldo borrado." if codigo == 0 else (out + err).strip()
    if tipo == "copiar_respaldo":
        archivo = d.get("archivo")
        if not (isinstance(archivo, str) and RESPALDO_OK.match(archivo)):
            raise ValueError("Respaldo no valido")
        os.makedirs(COPIAS_PC, exist_ok=True)
        destino = os.path.join(COPIAS_PC, archivo)
        SESION.bajar(f"respaldos/{archivo}", destino + ".parcial")
        os.replace(destino + ".parcial", destino)
        anotar(f"respaldo copiado a esta PC: {archivo}")
        return 0, f"Copiado a {destino}"
    if tipo == "energia":
        modo = d.get("modo")
        if modo not in ("reboot", "poweroff"):
            raise ValueError("Opcion no valida")
        try:
            aviso = "reinicia" if modo == "reboot" else "apaga"
            _rcon("tellraw @a " + json.dumps({"text": f"[{CONFIG.get('nombre_mensajes') or 'Servidor'}] El servidor se {aviso} en 10 segundos.", "color": "gold"}))
            time.sleep(10)
        except Exception:
            pass
        # systemd apaga Minecraft en orden (guarda el mundo) antes de apagar el equipo
        codigo, out, err = SESION.root(f"systemd-run --on-active=3 /bin/systemctl {modo}")
        anotar(f"MINI PC {'REINICIADA' if modo == 'reboot' else 'APAGADA'} -> {'ok' if codigo == 0 else 'error'}")
        if codigo == 0:
            threading.Timer(2, SESION.cerrar).start()
        return codigo, ("La PC del servidor se esta reiniciando. Vuelve a entrar en 1 o 2 minutos." if modo == "reboot"
                        else "La PC del servidor se esta apagando.") if codigo == 0 else (out + err).strip()
    if tipo == "matar":
        pids = _ints(d.get("pids"))
        senal = d.get("senal")
        if senal not in (15, 9, 19, 18):
            raise ValueError("Senal no valida")
        cmd = f"kill -{senal} " + " ".join(map(str, pids))
        codigo, out, err = SESION.ejecutar(cmd)
        if codigo:
            codigo, out, err = SESION.root(cmd)
        anotar(f"procesos {pids} senal {senal} -> {'ok' if codigo == 0 else 'error'}")
        return codigo, (out + err).strip()
    if tipo == "prioridad":
        pids = _ints(d.get("pids"))
        valor = d.get("valor")
        if not isinstance(valor, int) or not -10 <= valor <= 19:
            raise ValueError("Prioridad no valida")
        cmd = f"renice -n {valor} -p " + " ".join(map(str, pids))
        codigo, out, err = SESION.ejecutar(cmd)
        if codigo:
            codigo, out, err = SESION.root(cmd)
        anotar(f"prioridad {valor} a {pids} -> {'ok' if codigo == 0 else 'error'}")
        return codigo, (out + err).strip()
    if tipo == "servicio" and SESION.modo == "windows":
        if d.get("nombre") != "minecraft" or d.get("accion") not in ("start", "stop", "restart"):
            raise ValueError(NO_WIN)
        _mc_windows(d["accion"])
        anotar(f"servidor {d['accion']} (Windows)")
        return 0, {"start": "Prendiendo el servidor...", "stop": "Servidor apagado.", "restart": "Reiniciando el servidor..."}[d["accion"]]
    if tipo == "servicio":
        nombre, acc = d.get("nombre"), d.get("accion")
        if nombre not in SERVICIOS or acc not in ("start", "stop", "restart", "enable", "disable"):
            raise ValueError("Servicio o accion no valida")
        cmd = f"systemctl disable --now {nombre}" if acc == "disable" else \
              f"systemctl enable --now {nombre}" if acc == "enable" else f"systemctl {acc} {nombre}"
        if acc in ("start", "restart", "enable"):        # quitar el freno de caidas si estaba puesto
            cmd = f"sh -c 'systemctl reset-failed {nombre} 2>/dev/null; {cmd}'"
        codigo, out, err = SESION.root(cmd)
        anotar(f"servicio {nombre} {acc} -> {'ok' if codigo == 0 else 'error'}")
        return codigo, (out + err).strip()
    if tipo == "regla":
        nombre, valor = d.get("nombre"), d.get("valor")
        if nombre not in REGLAS_OK or not (isinstance(valor, str) and re.fullmatch(r"true|false|\d{1,3}", valor)):
            raise ValueError("Regla no valida")
        r = _rcon(f"gamerule {nombre} {valor}")
        anotar(f"regla {nombre} = {valor}")
        return (1 if re.search(r"unknown|incorrect|invalid", r, re.I) else 0), r or "Regla cambiada."
    if tipo == "rol":
        j, rol = _jugador(d.get("nombre")), d.get("rol")
        cmds = {"admin": [f"pardon {j}", f"op {j}"], "jugador": [f"pardon {j}", f"deop {j}"],
                "baneado": [f"deop {j}", f"ban {j} Bloqueado por el administrador"]}.get(rol)
        if not cmds:
            raise ValueError("Rol no valido")
        salida = [_rcon(c) for c in cmds]
        anotar(f"rol de {j} -> {rol}")
        return 0, " · ".join(x for x in salida if x) or "Rol cambiado."
    if tipo == "modo_jugador":
        j, modo = _jugador(d.get("nombre")), d.get("modo")
        if modo not in MODOS_JUEGO:
            raise ValueError("Modo no valido")
        r = _rcon(f"gamemode {modo} {j}")
        anotar(f"modo de {j} -> {modo}")
        return 0, r or "Modo cambiado."
    if tipo == "rcon":
        cmd = _texto(d.get("comando"), 300).lstrip("/")
        anotar(f"consola: {cmd}")
        return 0, _rcon(cmd)
    if tipo == "mensaje":
        destino = d.get("destino")
        if destino != "@a" and not (isinstance(destino, str) and NOMBRE_OK.match(destino)):
            raise ValueError("Jugador no valido")
        texto = _texto(d.get("texto"), 250)
        emisor = CONFIG.get("nombre_mensajes") or "Servidor"
        priv = destino != "@a"
        partes = [{"text": f"[{emisor}{' -> ti' if priv else ''}] ", "color": "light_purple" if priv else "gold",
                   "bold": True}, {"text": texto, "color": "white", "bold": False}]
        anotar(f"mensaje a {destino}")
        return 0, _rcon(f"tellraw {destino} " + json.dumps(partes, ensure_ascii=False))
    if tipo == "expulsar":
        n = d.get("nombre")
        if not (isinstance(n, str) and NOMBRE_OK.match(n)):
            raise ValueError("Jugador no valido")
        razon = d.get("razon") or ""
        if razon:
            razon = " " + _texto(razon, 100)
        anotar(f"expulsado {n}")
        return 0, _rcon(f"kick {n}{razon}")
    if tipo == "whitelist":
        op = d.get("op")
        if op in ("on", "off"):
            anotar(f"lista blanca {op}")
            return 0, _lista_blanca_activa(op == "on")
        n = d.get("nombre")
        if op not in ("add", "remove") or not (isinstance(n, str) and NOMBRE_OK.match(n)):
            raise ValueError("Datos no validos")
        anotar(f"lista blanca {op} {n}")
        if op == "remove":
            _lista_quitar(n)
            return 0, f"{n} se quito de la lista blanca."
        return _lista_agregar(n)
    if tipo == "arreglar":
        clave = d.get("id")
        if clave == "whitelist":
            anotar("lista blanca on (desde seguridad)")
            return 0, _lista_blanca_activa(True)
        if clave not in ARREGLOS:
            raise ValueError("Arreglo desconocido")
        titulo, cmd, como_root = ARREGLOS[clave]
        if "{RED}" in cmd:
            red = red_casa()
            if not red:
                return 1, "Para esto hay que entrar al servidor con su IP de casa (ej. 192.168.1.50), no con un nombre o IP de internet."
            cmd = cmd.replace("{RED}", red)
        cmd = cmd.replace("{CASA}", f"/home/{SESION.usuario}")
        codigo, out, err = SESION.root(cmd) if como_root else SESION.ejecutar(cmd)
        anotar(f"seguridad: {titulo} -> {'ok' if codigo == 0 else 'error'}")
        return codigo, (out + err).strip()
    if tipo == "password":
        nueva = d.get("nueva")
        if not isinstance(nueva, str) or len(nueva) < 10 or ":" in nueva or "\n" in nueva:
            raise ValueError("La contrasena debe tener al menos 10 caracteres (sin ':').")
        codigo, out, err = SESION.root("chpasswd", extra=f"{SESION.usuario}:{nueva}\n")
        if codigo == 0:
            SESION.cambiar_pw(nueva)
        anotar(f"contrasena de {SESION.usuario} cambiada -> {'ok' if codigo == 0 else 'error'}")
        return codigo, "Contrasena cambiada." if codigo == 0 else (out + err).strip()
    if tipo == "nombre_mensajes":
        CONFIG["nombre_mensajes"] = _texto(d.get("valor"), 24)
        guardar(CONFIG_F, CONFIG)
        return 0, "Guardado."
    raise ValueError("Accion desconocida")


def prender():
    """Wake-on-LAN: manda el 'paquete magico' a la red de casa."""
    macs = CONFIG.get("macs") or []
    if not macs:
        return False, "Todavia no conozco la direccion de red de la PC del servidor. Entra una vez con el panel mientras esta prendida."
    enviados = _wol(macs, CONFIG.get("host", ""))
    anotar("senal de encendido (Wake-on-LAN) enviada")
    solo_wifi = all(m.get("wifi") for m in macs)
    return enviados > 0, ("Senal de encendido enviada. Si en 2 minutos no prende, lee la nota de abajo."
                          + (" Ojo: la PC del servidor esta conectada por WiFi, y casi ninguna prende por WiFi." if solo_wifi else ""))


def red_casa():
    """Red local (x.y.z.0/24) de la IP con la que se entro al servidor (en modo local, la IP de este equipo).
    None si no es una IP de casa."""
    try:
        ip = ipaddress.IPv4Address((ip_local() if SESION.modo == "local" else CONFIG.get("host")) or "")
    except ValueError:
        return None
    return str(ipaddress.IPv4Network(f"{ip}/24", strict=False)) if ip.is_private and not ip.is_loopback else None


def ip_local():
    """IP de esta computadora en la red de casa (no se envia nada: solo se elige la ruta). None si no hay red."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


def _probar_ssh(ip, abiertos, nombres):
    """Mira si la IP tiene el puerto 22 abierto y, si lo tiene, busca su nombre (DNS inverso)."""
    try:
        with socket.create_connection((ip, 22), timeout=0.4):
            pass
    except OSError:
        return
    abiertos.add(ip)
    try:
        nombre = socket.gethostbyaddr(ip)[0]
        if re.fullmatch(r"[A-Za-z0-9.\-_]{1,100}", nombre):
            nombres[ip] = nombre
    except (OSError, UnicodeError):
        pass


def buscar_pcs(espera=3.5):
    """Busca en la red de casa (/24) equipos con SSH abierto. Lo que no conteste a tiempo se ignora."""
    propia = ip_local()
    try:
        ip = ipaddress.IPv4Address(propia or "")
    except ValueError:
        return []
    if not ip.is_private or ip.is_loopback or ip.is_link_local:
        return []
    abiertos, nombres = set(), {}
    pool = ThreadPoolExecutor(64)
    try:
        tareas = [pool.submit(_probar_ssh, str(h), abiertos, nombres)
                  for h in ipaddress.IPv4Network(f"{ip}/24", strict=False).hosts()]
        wait(tareas, timeout=espera)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return [{"ip": x, "nombre": nombres.get(x, ""), "propia": x == propia}
            for x in sorted(set(abiertos), key=ipaddress.IPv4Address)]


# ---------------------------------------------------------------- despertador (auto-apagado cuando no hay nadie)
DESPERTADOR_NO = {"instalado": False, "activo": False, "minutos": 10, "estado": "apagado"}


def _json_final(texto):
    """El JSON que imprime un script: todo el texto o, si no, la ultima linea."""
    texto = texto.strip()
    try:
        return json.loads(texto)
    except ValueError:
        return json.loads(texto.splitlines()[-1]) if texto else None


def despertador_estado():
    if SESION.modo == "windows":
        return {**DESPERTADOR_NO, "ok": True, "no_disponible": True}
    codigo, out, _ = SESION.ejecutar("test -f ~/BlockHost/despertador.py && python3 ~/BlockHost/despertador.py --estado", timeout=30)
    try:
        r = _json_final(out) if codigo == 0 else None
    except (ValueError, IndexError):
        r = None
    return {**(r if isinstance(r, dict) else DESPERTADOR_NO), "ok": True}


def despertador_poner(d):
    activo, minutos = d.get("activo"), d.get("minutos")
    if not isinstance(activo, bool):
        raise ValueError("Opcion no valida")
    if (activo or minutos is not None) and not (isinstance(minutos, int) and not isinstance(minutos, bool) and 5 <= minutos <= 240):
        raise ValueError("Los minutos deben ser un numero entero entre 5 y 240.")
    u = SESION.usuario
    if not (isinstance(u, str) and USER_OK.match(u)):
        raise ValueError("Usuario no valido")
    script = shlex.quote(f"/home/{u}/BlockHost/despertador.py")
    cmd = f"python3 {script} --instalar {shlex.quote(u)} {minutos}" if activo else f"python3 {script} --desinstalar"
    codigo, out, err = SESION.root(cmd)
    try:
        r = _json_final(out)
    except (ValueError, IndexError):
        r = None
    if not isinstance(r, dict):
        anotar(f"auto-apagado {'activar' if activo else 'desactivar'} -> error")
        raise RuntimeError((err or out or f"codigo {codigo}").strip()[-300:])
    anotar(f"auto-apagado {'activado (' + str(minutos) + ' min)' if activo else 'desactivado'} -> {'ok' if r.get('ok') else 'error'}")
    if not r.get("ok"):
        raise ValueError(str(r.get("error") or "No se pudo cambiar el auto-apagado")[:300])
    return 0, (f"Auto-apagado activado: el servidor se apaga si no hay nadie {minutos} minutos y se prende solo "
               "cuando alguien quiere entrar." if activo else "Auto-apagado desactivado.")


def seguridad_completa():
    lista = SESION.json_remoto("--seguridad")
    codigo, ufw, _ = SESION.root("ufw status")
    if codigo == 0:
        activo = "Status: active" in ufw or "Estado: activo" in ufw
        abierto = bool(re.search(r"^22/tcp\s+ALLOW( IN)?\s+(Anywhere|En cualquier)", ufw, re.M))
        lista.insert(0, {"id": "firewall", "ok": activo, "titulo": "Firewall activo",
                         "detalle": "Bloquea todo lo que no es necesario." if activo else "El firewall esta apagado."})
        lista.insert(1, {"id": "ssh_lan", "ok": not abierto, "titulo": "SSH solo desde tu casa",
                         "detalle": f"Solo se puede entrar desde la red {red_casa() or 'de casa'}." if not abierto
                         else "El firewall permite SSH desde cualquier lugar.", "arreglo": "ssh_lan"})
    _, out, _ = SESION.ejecutar("systemctl show minecraft -p Restart -p StartLimitBurst -p StartLimitIntervalUSec 2>/dev/null")
    p = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    if p.get("Restart"):
        m = re.match(r"(?:(\d+)min)?\s*(?:(\d+)s)?", p.get("StartLimitIntervalUSec", ""))
        intervalo = (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if m else 0
        burst = int(p.get("StartLimitBurst") or 0)
        ok = p["Restart"] in ("on-failure", "always", "on-abnormal") and 0 < burst <= 5 and intervalo >= 120
        lista.append({"id": "caidas", "ok": ok, "titulo": "Reinicio automatico con freno",
                      "detalle": "Si el servidor se cae, se vuelve a prender solo; si se cae muchas veces seguidas, se detiene y te avisa." if ok
                      else "Si el servidor se cae, podria quedarse apagado o prendiendo y cayendo sin parar.", "arreglo": "caidas"})
    _, out, _ = SESION.ejecutar("systemctl show minecraft -p DropInPaths --value 2>/dev/null; grep -h '^rcon.ip=127.0.0.1' ~/minecraft-server/server.properties")
    cerrada = "blockhost-rcon.conf" in out or (
        "rcon.ip=127.0.0.1" in out and (estado_instalacion()["servidor"] or {}).get("tipo") in ("paper", "purpur"))
    lista.append({"id": "rcon_local", "ok": cerrada, "titulo": "Consola interna solo desde esta PC",
                  "detalle": "Nadie de la red puede usar la consola de Minecraft." if cerrada
                  else "Otra PC de la red podria intentar entrar a la consola de Minecraft.", "arreglo": "rcon_local"})
    codigo, sshd, _ = SESION.root("sshd -T")
    if codigo == 0:
        pw = "passwordauthentication yes" in sshd
        lista.append({"id": "ssh_pw", "ok": True if not pw else None, "titulo": "Entrada por contrasena",
                      "detalle": "SSH acepta contrasena: usa una larga y unica (puedes cambiarla abajo)." if pw
                      else "Solo se entra con llave SSH."})
    return lista


PROYECTO_F = os.path.join(DATOS, "proyecto.json")
DIR_OK = re.compile(r"^[A-Za-z0-9.\-:_@\[\]]{1,100}$")


def clave_servidor():
    """Cada servidor tiene sus propios datos (nombre, direcciones): esta PC con Windows, esta PC con Linux o una IP."""
    modo = SESION.modo if SESION._pw is not None else CONFIG.get("modo")
    if modo == "agente":
        if SESION.id == "local":          # el agente de esta misma PC: se siguen usando sus datos de siempre
            return "windows" if SISTEMA == "windows" else "local"
        return "agente:" + SESION.id
    return "windows" if modo == "windows" else "local" if modo == "local" else "ip:" + (CONFIG.get("host") or "")


def _proyectos():
    todo = cargar(PROYECTO_F, {}) or {}
    if not isinstance(todo.get("servidores"), dict):      # version anterior: un solo servidor (el de la IP guardada)
        viejo = {k: todo[k] for k in ("nombre", "direcciones") if k in todo}
        todo = {"servidores": {"ip:" + (CONFIG.get("host") or ""): viejo} if viejo else {}}
        guardar(PROYECTO_F, todo)
    return todo


def _macs_actuales():
    """MAC de la PC del servidor de ESTA sesion (vacio si las guardadas son de otro host)."""
    if CONFIG.get("macs_de") != CONFIG.get("host"):
        return []
    return sorted({str(m.get("mac", "")).lower() for m in CONFIG.get("macs") or [] if isinstance(m, dict) and m.get("mac")})


RE_IP_CASA = re.compile(r"^(?P<u>[\w.-]+@)?(?P<ip>(?:192\.168|10|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2})$")


def _adoptar_por_ip_cambiada(todo, clave):
    """La PC del servidor cambio de IP (el router se la cambia): se busca su ficha vieja por las MAC y se pasa
    a la IP nueva, con las direcciones de casa al dia. Ficha de antes de v1.3 (sin MAC) y unica: se COPIA
    (no se sabe si es la misma PC; la original queda intacta)."""
    if not clave.startswith("ip:"):
        return None
    macs = set(_macs_actuales())
    fichas = {k: v for k, v in todo["servidores"].items() if k.startswith("ip:") and k != clave and isinstance(v, dict)}
    vieja = next((k for k, v in fichas.items() if macs and macs & set(v.get("macs") or [])), None)
    if vieja is not None:
        datos = todo["servidores"].pop(vieja)
    else:
        sin_mac = [k for k, v in fichas.items() if not v.get("macs")]
        vieja = sin_mac[0] if len(sin_mac) == 1 and len(fichas) == 1 else None
        if vieja is None:
            return None
        datos = json.loads(json.dumps(todo["servidores"][vieja]))
    ip_nueva = clave[3:]
    if RE_IP_CASA.match(ip_nueva):
        for x in datos.get("direcciones") or []:
            m = RE_IP_CASA.match(str(x.get("direccion", ""))) if isinstance(x, dict) else None
            if m:
                x["direccion"] = (m.group("u") or "") + ip_nueva
    if macs:
        datos["macs"] = sorted(macs)
    todo["servidores"][clave] = datos
    guardar(PROYECTO_F, todo)
    anotar(f"proyecto: la PC del servidor cambio de IP ({vieja[3:]} -> {ip_nueva}); direcciones pasadas")
    return datos


def proyecto():
    """Datos editables de la pagina Proyecto: nombre y direcciones para conectarse (de este servidor)."""
    todo, clave = _proyectos(), clave_servidor()
    datos = todo["servidores"].get(clave) or _adoptar_por_ip_cambiada(todo, clave) or {}
    nombre = datos.get("nombre") if isinstance(datos.get("nombre"), str) else ""
    direcciones = [x for x in datos.get("direcciones") or [] if isinstance(x, dict)]
    if SESION.modo == "agente" and SESION._pw is not None:
        ip = ip_local() if SESION.ip == "127.0.0.1" else SESION.ip
    else:
        ip = ip_local() if CONFIG.get("modo") in ("local", "windows") else CONFIG.get("host")
    sugeridas = []
    if ip:
        sugeridas = [{"para": "Java (en casa)", "direccion": ip, "puerto": "25565", "nota": "Solo conectado a la misma red"},
                     {"para": "Bedrock (en casa)", "direccion": ip, "puerto": "19132", "nota": "Solo si usas Geyser o ViaProxy"}]
    return {"nombre": nombre or "Mi servidor", "direcciones": direcciones, "sugeridas": sugeridas}


def guardar_proyecto(d):
    nombre = d.get("nombre")
    lista = d.get("direcciones")
    if not isinstance(nombre, str) or not 1 <= len(nombre.strip()) <= 40 or not isinstance(lista, list) or len(lista) > 12:
        raise ValueError("Datos no validos")
    limpias = []
    for x in lista:
        if not isinstance(x, dict):
            raise ValueError("Datos no validos")
        para, direccion = str(x.get("para", "")).strip(), str(x.get("direccion", "")).strip()
        puerto, nota = str(x.get("puerto", "")).strip(), str(x.get("nota", "")).strip()
        if not para and not direccion:
            continue
        if not 1 <= len(para) <= 40 or "\n" in para:
            raise ValueError("Cada direccion necesita un nombre corto (hasta 40 letras).")
        if not DIR_OK.match(direccion):
            raise ValueError(f"Direccion no valida: {direccion[:40] or '(vacia)'}")
        if puerto and not (puerto.isdigit() and 1 <= int(puerto) <= 65535):
            raise ValueError(f"Puerto no valido: {puerto[:10]}")
        if len(nota) > 80 or "\n" in nota:
            raise ValueError("La nota puede tener hasta 80 letras.")
        limpias.append({"para": para, "direccion": direccion, "puerto": puerto, "nota": nota})
    todo = _proyectos()
    clave = clave_servidor()
    ficha = {"nombre": nombre.strip(), "direcciones": limpias}
    if clave.startswith("ip:") and _macs_actuales():
        ficha["macs"] = _macs_actuales()      # para reconocerla si el router le cambia la IP
    todo["servidores"][clave] = ficha
    guardar(PROYECTO_F, todo)
    anotar(f"proyecto: {len(limpias)} direcciones guardadas")
    return {"ok": True}


# ---------------------------------------------------------------- HTTP
ESTATICOS = {"/": ("index.html", "text/html; charset=utf-8"),
             "/app.css": ("app.css", "text/css; charset=utf-8"),
             "/app.js": ("app.js", "application/javascript; charset=utf-8"),
             "/idiomas.js": ("idiomas.js", "application/javascript; charset=utf-8"),
             "/idiomas/en.js": ("idiomas/en.js", "application/javascript; charset=utf-8"),
             "/idiomas/en-servidor.js": ("idiomas/en-servidor.js", "application/javascript; charset=utf-8"),
             "/icono.png": ("icono.png", "image/png")}
FUENTE_RE = re.compile(r"^/fuentes/([a-z0-9-]+\.woff2)\Z")
ULTIMO_PING = [time.time()]
PUERTO = [0]
# con una SesionAgente, todo lo demas se reenvia a la PC del servidor
RUTAS_LOCALES = {"/api/ping", "/api/actualizacion", "/api/sesion", "/api/proyecto", "/api/proyecto/guardar",
                 "/api/login", "/api/logout", "/api/imagen", "/api/cabeza", "/api/agente/buscar",
                 "/api/agente/emparejar", "/api/agente/prender", "/api/agente/olvidar", "/api/agente/activar",
                 "/api/agente/estado_local", "/api/agente/activar_remoto", "/api/abrir_descargas"}
ACCIONES_LOCALES = ("copiar_respaldo", "actualizar_blockhost", "reiniciar_actualizacion", "abrir_pagina_blockhost")


class Manejador(BaseHTTPRequestHandler):
    server_version = "BlockHost"
    sys_version = ""

    def log_message(self, *a):
        pass

    def _cabeceras(self, codigo, tipo, largo, cache="no-store"):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(largo))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; "
                         "font-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()

    def _json(self, datos, codigo=200):
        b = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self._cabeceras(codigo, "application/json; charset=utf-8", len(b))
        self.wfile.write(b)

    def _permitido(self):
        host_ok = self.headers.get("Host") in (f"127.0.0.1:{PUERTO[0]}", f"localhost:{PUERTO[0]}")
        origen = self.headers.get("Origin")
        origen_ok = origen in (None, f"http://127.0.0.1:{PUERTO[0]}", f"http://localhost:{PUERTO[0]}")
        return host_ok and origen_ok

    def _api_ok(self):
        return self._permitido() and hmac.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def _ventana(self):
        """True si la llamada viene de la ventana de esta PC (no de otra PC a traves del agente)."""
        return type(self)._permitido is Manejador._permitido

    @staticmethod
    def _reenviable(ruta):
        return SESION.modo == "agente" and SESION._pw is not None and ruta not in RUTAS_LOCALES

    def _reenviar(self, cuerpo=None):
        """Pasa la llamada tal cual a la PC del servidor y devuelve su respuesta tal cual."""
        largo = 1900 if self.path.startswith("/api/accion") else 300      # respaldos e instalaciones tardan
        try:
            codigo, tipo, datos = SESION.pedir(self.command, self.path, cuerpo, timeout=largo)
        except HuellaCambiada:
            anotar("ALERTA: el certificado de la PC del servidor cambio durante la sesion; se cerro")
            SESION.cerrar()
            return self._json({"error": "PELIGRO: la PC del servidor no es la misma de antes (su huella cambio). "
                                        "No se conecto.", "huella": True}, 502)
        except Exception:                 # sin red, o la sesion cambio mientras tanto
            return self._json({"error": "No se pudo hablar con la PC del servidor."}, 502)
        if SesionAgente.sin_acceso(codigo, datos):
            anotar("la PC del servidor quito el acceso a esta PC")
            _olvidar_ultimo(getattr(SESION, "id", None))
            SESION.cerrar()
            return self._json({"error": "sin_acceso"}, 401)
        self._cabeceras(codigo, tipo, len(datos))
        self.wfile.write(datos)

    def _info_sesion(self, conectado):
        agente = None
        if conectado and SESION.modo == "agente":
            agente = {"id": SESION.id, "nombre": SESION.nombre, "modo_real": SESION.modo_real,
                      "protocolo_ok": getattr(SESION, "protocolo", None) == PROTOCOLO}
        ultimo = CONOCIDOS.obtener(CONFIG.get("ultimo_agente")) if self._ventana() and CONFIG.get("ultimo_agente") else None
        return {"agente": agente, "ultimo_agente": {"id": ultimo["id"], "nombre": ultimo.get("nombre")} if ultimo else None, "agente_local": {"activo": _agente_local() is not None},
                "agentes": [{"id": a.get("id"), "nombre": a.get("nombre")} for a in CONOCIDOS.lista()] if self._ventana() else []}

    @staticmethod
    def _despues_de_entrar():
        try:
            subidos = SESION.sincronizar()
        except Exception as e:
            subidos = [f"(no se pudo sincronizar: {e})"]
        try:
            SESION.guardar_macs()
        except Exception:
            pass
        return {"ok": True, "sincronizados": subidos}

    def _login_local(self, d):
        """La app corre en la PC del servidor: sin SSH, la contrasena de Linux se prueba con sudo."""
        pw = d.get("pw") or d.get("password") or ""
        if not isinstance(pw, str) or not pw or len(pw) > 200 or "\n" in pw or "\r" in pw:
            return self._json({"error": "Escribe la contrasena."}, 400)
        if not PUEDE_LOCAL:
            return self._json({"error": "El modo local solo funciona en la PC Linux del servidor."}, 400)
        if not USER_OK.match(USUARIO_LOCAL):
            return self._json({"error": "El nombre de tu usuario de Linux no es valido para BlockHost."}, 400)
        nueva = SesionLocal()
        try:
            nueva.conectar(pw)
        except PermissionError as e:
            anotar(f"intento de entrada local fallido ({USUARIO_LOCAL})")
            return self._json({"error": str(e)}, 401)
        except (OSError, subprocess.SubprocessError) as e:
            return self._json({"error": f"No se pudo comprobar la contrasena: {e}"}, 502)
        SESION.usar(nueva)
        CONFIG["modo"] = "local"
        guardar(CONFIG_F, CONFIG)
        anotar(f"sesion local iniciada como {USUARIO_LOCAL}")
        return self._json(self._despues_de_entrar())

    def do_GET(self):
        if not self._permitido():
            return self._json({"error": "prohibido"}, 403)
        ruta = self.path.split("?")[0]
        if ruta in ESTATICOS:
            nombre, tipo = ESTATICOS[ruta]
            try:
                datos = open(os.path.join(WEB, nombre), "rb").read()
            except OSError:
                return self._json({"error": "no encontrado"}, 404)
            self._cabeceras(200, tipo, len(datos))
            return self.wfile.write(datos)
        fuente = FUENTE_RE.match(ruta)
        if fuente:
            try:
                datos = open(os.path.join(WEB, "fuentes", fuente.group(1)), "rb").read()
            except OSError:
                return self._json({"error": "no encontrado"}, 404)
            self._cabeceras(200, "font/woff2", len(datos), "public, max-age=31536000, immutable")
            return self.wfile.write(datos)
        if not ruta.startswith("/api/") or not self._api_ok():
            return self._json({"error": "prohibido"}, 403)
        ULTIMO_PING[0] = time.time()
        if self._reenviable(ruta):
            return self._reenviar()
        try:
            if ruta == "/api/ping":
                return self._json({"ok": True})
            if ruta == "/api/actualizacion":
                return self._json(info_actualizacion("forzar=1" in self.path))
            if ruta == "/api/sesion":
                conectado = SESION._pw is not None
                return self._json({"conectado": conectado, "modo": SESION.modo if conectado else None,
                                   "puede_local": PUEDE_LOCAL, "puede_windows": PUEDE_WINDOWS, "host": CONFIG["host"], "usuario": CONFIG["usuario"],
                                   "usuario_local": USUARIO_LOCAL, "nombre_mensajes": CONFIG["nombre_mensajes"],
                                   "macs": CONFIG.get("macs") or [], "sistema": SISTEMA, "protocolo": PROTOCOLO,
                                   "ultimo_modo": CONFIG.get("modo") if CONFIG.get("modo") in ("remoto", "local", "windows") else "remoto",
                                   **self._info_sesion(conectado), **_aviso_ayudante_viejo()})
            if ruta == "/api/proyecto":
                return self._json(proyecto())
            if ruta == "/api/registro":
                lineas = (open(LOG_F, encoding="utf-8").read().splitlines() if os.path.exists(LOG_F) else [])[-80:]
                return self._json({"lineas": lineas[::-1]})
            if SESION._pw is None:
                return self._json({"error": "sin_sesion"}, 401)
            if ruta == "/api/estado":
                return self._json(SESION.json_remoto("--json"))
            if ruta == "/api/procesos":
                return self._json(SESION.json_remoto("--procesos"))
            if ruta == "/api/jugadores":
                return self._json(SESION.json_remoto("--jugadores --json"))
            if ruta == "/api/respaldos" and SESION.modo == "windows":
                _, out, _ = SESION.ejecutar("python3 ~/BlockHost/respaldo.py --lista")
                try:
                    lista = [r for r in json.loads(out)["respaldos"] if RESPALDO_OK.match(r.get("archivo", ""))]
                except (ValueError, KeyError, TypeError):
                    lista = []
                return self._json({"respaldos": lista, "ledger": False, "diario": _winsrv().opciones()})
            if ruta == "/api/respaldos":
                codigo, out, _ = SESION.ejecutar("cd ~/respaldos 2>/dev/null && stat -c '%n|%s|%Y' novamc-*.tar.gz 2>/dev/null; "
                                                 "ls ~/minecraft-server/mods/ 2>/dev/null | grep -i -c ledger")
                lineas = out.strip().splitlines()
                ledger = lineas[-1].strip().isdigit() and int(lineas[-1]) > 0 if lineas else False
                lista = []
                for l in lineas[:-1] if lineas else []:
                    n, t, m = (l.split("|") + ["", "", ""])[:3]
                    if RESPALDO_OK.match(n):
                        lista.append({"archivo": n, "mb": round(int(t) / 1e6, 1), "fecha": int(m)})
                lista.sort(key=lambda x: x["fecha"], reverse=True)
                return self._json({"respaldos": lista, "ledger": ledger})
            if ruta == "/api/mundos":
                return self._json(_gm("info", timeout=180))
            if ruta == "/api/seguridad":
                return self._json({"revisiones": seguridad_completa()})
            if ruta == "/api/diagnostico":
                return self._json(diagnostico())
            if ruta == "/api/despertador":
                return self._json(despertador_estado())
            if ruta == "/api/windows":
                if SESION.modo != "windows":
                    return self._json({"error": "Solo en modo Windows"}, 400)
                w = _winsrv()
                return self._json({"opciones": w.opciones(), "firewall": w.estado_firewall(), "vigilante": bool(w.guardian_vivo())})
            return self._json({"error": "no encontrado"}, 404)
        except Exception as e:
            return self._json({"error": str(e)[:300]}, 500)

    def do_POST(self):
        if not self._api_ok() or not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._json({"error": "prohibido"}, 403)
        largo = int(self.headers.get("Content-Length") or 0)
        if largo > (150000 if self.path == "/api/accion" else 20000):
            return self._json({"error": "demasiado grande"}, 413)
        try:
            crudo = self.rfile.read(largo)
            d = json.loads(crudo or b"{}")
            if not isinstance(d, dict):
                raise ValueError
        except ValueError:
            return self._json({"error": "datos no validos"}, 400)
        ULTIMO_PING[0] = time.time()
        ruta = self.path
        if ruta.startswith("/api/") and self._reenviable(ruta.split("?")[0]) and not (ruta == "/api/accion" and d.get("tipo") in ACCIONES_LOCALES):
            return self._reenviar(crudo or b"{}")
        try:
            if ruta.startswith("/api/agente/") and ruta in RUTAS_LOCALES and not self._ventana():
                return self._json({"error": "no encontrado"}, 404)
            if ruta == "/api/agente/emparejar":
                codigo, r = emparejar_agente(d)
                return self._json(r, codigo)
            if ruta == "/api/agente/buscar":
                return self._json({"agentes": [{"id": a["id"], "nombre": a.get("nombre"), "ip": a.get("ip"), "puerto": a.get("puerto"),
                                                "version": a.get("version"), "codigo_abierto": bool(a.get("codigo_abierto")),
                                                "emparejado": CONOCIDOS.obtener(a["id"]) is not None} for a in buscar_agentes()]})
            if ruta == "/api/agente/prender":
                return self._json(prender_agente(d.get("id")))
            if ruta == "/api/agente/olvidar":
                id_ag = d.get("id")
                ok = isinstance(id_ag, str) and CONOCIDOS.quitar(id_ag)
                if ok:
                    if SESION.modo == "agente" and SESION.id == id_ag:
                        SESION.cerrar()
                    _olvidar_ultimo(id_ag)
                    anotar(f"PC olvidada: {id_ag}")
                return self._json({"ok": bool(ok)})
            if ruta == "/api/agente/activar":
                return self._json(activar_agente(d))
            if ruta == "/api/abrir_descargas":     # inicio: "Instala BlockHost en esa PC" (direccion fija, sin datos del usuario)
                abrir_url(DESCARGAS_URL)
                return self._json({"ok": True})
            if ruta == "/api/agente/activar_remoto":
                return self._json(activar_remoto_ssh())
            if ruta == "/api/agente/estado_local":
                return self._json({"activo": _agente_local() is not None})
            if ruta == "/api/login":
                modo = d.get("modo") or "remoto"
                if modo == "agente":
                    if not self._ventana():
                        return self._json({"error": "Modo no valido"}, 400)
                    codigo, r = entrar_agente(d.get("id"))
                    return self._json(r or self._despues_de_entrar(), codigo)
                if modo in ("local", "windows") and self._ventana():
                    s = elegir_sesion_inicial()          # un solo cerebro: si el agente de esta PC vive, se usa el
                    if s:
                        SESION.usar(s)
                        CONFIG["modo"] = modo
                        guardar(CONFIG_F, CONFIG)
                        anotar("sesion en esta PC (a traves del agente)")
                        return self._json(self._despues_de_entrar())
                if modo == "local":
                    return self._login_local(d)
                if modo == "windows":
                    if not PUEDE_WINDOWS:
                        return self._json({"error": "Esto solo funciona en Windows."}, 400)
                    SESION.usar(SesionWindows())
                    CONFIG["modo"] = "windows"
                    guardar(CONFIG_F, CONFIG)
                    anotar("sesion en esta PC (Windows)")
                    return self._json(self._despues_de_entrar())
                if modo != "remoto":
                    return self._json({"error": "Modo no valido"}, 400)
                host, usuario, pw = d.get("host", ""), d.get("usuario", ""), d.get("password") or d.get("pw") or ""
                if not isinstance(host, str) or not isinstance(usuario, str) or not HOST_OK.match(host) \
                        or not USER_OK.match(usuario) or not isinstance(pw, str) or not pw:
                    return self._json({"error": "Revisa la IP, el usuario y la contrasena."}, 400)
                try:
                    REMOTA.conectar(host, usuario, pw, d.get("huella"))
                except HuellaNueva as h:
                    return self._json({"huella_nueva": h.huella})
                except paramiko.BadHostKeyException:
                    anotar(f"ALERTA: llave de {host} cambio; conexion rechazada")
                    return self._json({"error": "PELIGRO: la llave de la PC del servidor cambio. Podria ser otro equipo "
                                                "haciendose pasar por ella. No se conecto."}, 400)
                except paramiko.AuthenticationException:
                    anotar(f"intento de entrada fallido a {usuario}@{host}")
                    return self._json({"error": "Usuario o contraseña incorrectos."}, 401)
                except (OSError, paramiko.SSHException) as e:
                    return self._json({"error": f"No se pudo conectar con {host}: {e}"}, 502)
                SESION.usar(REMOTA)
                CONFIG.update(host=host, usuario=usuario, modo="remoto")
                guardar(CONFIG_F, CONFIG)
                anotar(f"sesion iniciada en {usuario}@{host}")
                return self._json(self._despues_de_entrar())
            if ruta == "/api/buscar":
                return self._json({"encontrados": buscar_pcs()})
            if ruta == "/api/prender":
                ok, msg = prender()
                return self._json({"ok": ok, "mensaje": msg})
            if ruta == "/api/logout":
                if (SESION.modo == "windows" or getattr(SESION, "id", None) == "local") and not d.get("inactividad"):
                    CONFIG["modo"] = "remoto"          # salio a proposito: la proxima vez no entra solo a esta PC
                    guardar(CONFIG_F, CONFIG)
                if SESION.modo == "agente" and not d.get("inactividad"):
                    _olvidar_ultimo()
                SESION.cerrar()
                anotar("sesion cerrada" + (" (por inactividad)" if d.get("inactividad") else ""))
                return self._json({"ok": True})
            if ruta == "/api/proyecto/guardar":
                return self._json(guardar_proyecto(d))
            if ruta == "/api/proyecto/tarea":
                tid, hecho = d.get("id"), d.get("hecho")
                if not isinstance(tid, str) or len(tid) > 40 or not isinstance(hecho, bool):
                    raise ValueError("Datos no validos")
                t = cargar(TAREAS_F, {})
                t[tid] = hecho
                guardar(TAREAS_F, t)
                return self._json({"ok": True})
            if ruta == "/api/pendientes":
                return self._json({"lista": _pendientes(), "aplicando": ESTADO_CAMBIOS["aplicando"],
                                   "ultimo": ESTADO_CAMBIOS["ultimo"]})
            if ruta == "/api/mundos/lista":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(_gm("lista-ver", _nombre_mundo(d.get("nombre"), "Mundo")))
            if ruta in ("/api/instalado", "/api/instalar/versiones", "/api/instalar/detalle", "/api/instalar/eula"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/instalado":
                    return self._json(estado_instalacion())
                if ruta == "/api/instalar/eula":
                    return self._json(abrir_eula())
                try:
                    if ruta == "/api/instalar/detalle":
                        return self._json(detalle_version(d.get("tipo"), d.get("version")))
                    return self._json(versiones_minecraft(d.get("tipo") or "vanilla", d.get("snapshots") is True))
                except (OSError, KeyError, IndexError, TypeError) as e:
                    return self._json({"error": f"No se pudo consultar la lista de versiones (revisa el internet): {e}"[:300]}, 502)
            if ruta == "/api/memoria":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(_memoria("ver"))
            if ruta in ("/api/loader", "/api/icono"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/loader":
                    return self._json(_gm("loader", timeout=60))
                if SESION.modo == "windows":
                    try:
                        with open(os.path.join(_winsrv().DIR, "server-icon.png"), "rb") as f:
                            return self._json({"png": base64.b64encode(f.read(100000)).decode()})
                    except OSError:
                        return self._json({"png": ""})
                _, out, _ = SESION.ejecutar("base64 -w0 ~/minecraft-server/server-icon.png 2>/dev/null | head -c 140000")
                return self._json({"png": out.strip() if re.fullmatch(r"[A-Za-z0-9+/=]*", out.strip()) else ""})
            if ruta in ("/api/mundos/detalle", "/api/roles", "/api/reglas"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/roles":
                    return self._json(_gm("roles"))
                if ruta == "/api/reglas":
                    return self._json(_gm("reglas"))
                nombre = d.get("nombre")
                if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
                    raise ValueError("Mundo no valido")
                return self._json(_gm("detalle", nombre))
            if ruta in ("/api/texturas/buscar", "/api/texturas/elegir"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/texturas/buscar":
                    q = d.get("q") or ""
                    if not isinstance(q, str) or len(q) > 60 or "\n" in q:
                        raise ValueError("Busqueda no valida")
                    return self._json(_gm("buscar-texturas", q, timeout=60))
                slug = d.get("slug")
                if not (isinstance(slug, str) and re.fullmatch(r"[a-z0-9\-_]{2,64}", slug)):
                    raise ValueError("Paquete no valido")
                return self._json(_gm("textura", slug, timeout=60))
            if ruta == "/api/cabeza":     # cabeza de la skin del jugador (Java)
                return self._json({"img": cabeza_jugador(d.get("nombre"))})
            if ruta == "/api/iconos_mods":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(iconos_mods())
            if ruta == "/api/imagen":     # iconos de Modrinth (la pagina no puede cargar imagenes de afuera)
                return self._json({"img": imagen_modrinth(d.get("url"))})
            if ruta == "/api/mods/buscar":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                q, c = d.get("q") or "", d.get("categoria") or ""
                if not isinstance(q, str) or len(q) > 60 or "\n" in q or c not in ("",) + CATEGORIAS_MODS:
                    raise ValueError("Busqueda no valida")
                return self._json(_gm("buscar", q, c, timeout=60))
            if ruta == "/api/accion":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                codigo, msg = accion(d)
                return self._json({"ok": codigo == 0, "mensaje": msg or ("Hecho." if codigo == 0 else "Error")})
            return self._json({"error": "no encontrado"}, 404)
        except ValueError as e:
            return self._json({"error": str(e) or "datos no validos"}, 400)
        except Exception as e:
            return self._json({"error": str(e)[:300] or f"Algo salio mal ({type(e).__name__})."}, 500)


# ---------------------------------------------------------------- arranque
def ventana_propia(url):
    """Ventana de aplicacion propia (sin barra ni menus de navegador). Devuelve False si no se puede."""
    try:
        import webview
    except Exception:      # sin pywebview (o roto): navegador
        return False
    try:   # en Linux sin GTK ni Qt, pywebview lanza al arrancar: entonces se usa el navegador
        webview.create_window("BlockHost", url, width=1380, height=900, min_size=(1040, 700),
                              background_color="#0b2f57", text_select=True)
        webview.start(private_mode=False, storage_path=os.path.join(DATOS, "app-web"))
    except Exception as e:
        anotar(f"la ventana propia no abrio ({type(e).__name__}); se usa el navegador")
        return False
    return True


def _navegadores():
    """Navegadores que saben abrir una ventana tipo app (--app=), segun el sistema."""
    if SISTEMA == "windows":
        return [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    lista = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             "/Applications/Chromium.app/Contents/MacOS/Chromium"] if SISTEMA == "mac" else []
    for nombre in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "microsoft-edge-stable"):
        ruta = shutil.which(nombre)
        if ruta:
            lista.append(ruta)
    return lista


def abrir_ventana(url):
    perfil = os.path.join(DATOS, "ventana")
    for exe in _navegadores():
        if os.path.exists(exe):
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={perfil}", "--window-size=1380,900",
                              "--no-first-run", "--no-default-browser-check", "--disable-sync",
                              "--disable-features=Translate,msEdgeTranslate,msUndersideButton,msEdgeSidebarV2,AutofillServerCommunication",
                              "--password-store=basic"], env=entorno_hijo())
            return
    abrir_url(url)


DESCARGAS_URL = f"https://github.com/{REPO}/releases/latest"


def abrir_url(url):
    """Abre una direccion en el navegador de siempre. En Linux con xdg-open y el entorno limpio (sin las librerias del paquete)."""
    if SISTEMA == "linux":
        try:
            subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, env=entorno_hijo())
            return
        except OSError:
            pass
    import webbrowser
    webbrowser.open(url)


def instancia_existente():
    """Si la app ya esta abierta, solo se abre otra ventana."""
    info = cargar(LOCK_F, None)
    if not info:
        return False
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/ping", headers={"X-Token": info["token"]})
        urllib.request.urlopen(req, timeout=2)
    except Exception:
        return False
    url = f"http://127.0.0.1:{info['puerto']}/#t={info['token']}"
    if not ventana_propia(url):
        abrir_ventana(url)
    return True


def ventana_abierta():
    """True si hay una ventana de BlockHost abierta en esta PC (app.lock y contesta /api/ping)."""
    info = cargar(LOCK_F, None)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/ping", headers={"X-Token": info["token"]})
        urllib.request.urlopen(req, timeout=2)
        return True
    except Exception:
        return False


def vigilante():
    """Cierra el servidor cuando la ventana lleva un rato cerrada."""
    while True:
        time.sleep(10)
        if time.time() - ULTIMO_PING[0] > 60:
            SESION.cerrar()
            try:
                os.remove(LOCK_F)
            except OSError:
                pass
            os._exit(0)


def _seccion_pedida(argv):
    """`--seccion x` (al volver de "Reiniciar para actualizar"): la seccion donde estaba, si es valida."""
    if "--seccion" in argv[:-1]:
        s = argv[argv.index("--seccion") + 1]
        if SECCION_OK.fullmatch(s):
            return s
    return None


def main():
    if instancia_existente():
        return
    ES_VENTANA[0] = True
    if aplicar_al_abrir():                # hay una version nueva ya bajada: se aplica y se vuelve a abrir sola
        return
    _preparar_linux()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    PUERTO[0] = srv.server_address[1]
    guardar(LOCK_F, {"puerto": PUERTO[0], "token": TOKEN})
    try:   # el archivo de bloqueo (tiene el token) solo lo puede leer este usuario
        if SISTEMA == "windows":
            subprocess.run(["icacls", LOCK_F, "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME')}:F"],
                           capture_output=True, creationflags=0x08000000)
        else:
            os.chmod(LOCK_F, 0o600)
    except Exception:
        pass
    seccion = _seccion_pedida(sys.argv[1:])
    url = f"http://127.0.0.1:{PUERTO[0]}/#t={TOKEN}" + (f"&p={seccion}" if seccion else "")
    inicial = elegir_sesion_inicial()       # un solo cerebro: si el agente de esta PC vive, la ventana lo usa
    if inicial:
        SESION.usar(inicial)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=vigilar_pendientes, daemon=True).start()
    if PUEDE_WINDOWS:
        threading.Thread(target=vigilar_windows, daemon=True).start()
    if ventana_propia(url):           # al cerrar la ventana se cierra todo
        SESION.cerrar()
        try:
            os.remove(LOCK_F)
        except OSError:
            pass
        os._exit(0)
    threading.Thread(target=vigilante, daemon=True).start()
    abrir_ventana(url)
    while True:
        time.sleep(3600)


def correr_script():
    """BlockHost.exe --script nombre.py args: corre un script de minipc/ con el Python que va dentro del .exe."""
    import runpy
    if SISTEMA == "windows" and getattr(sys, "frozen", False):
        # el .exe es de ventana: sin consola, sys.stdout es None. Se conectan los manejadores que paso quien lo llamo.
        import ctypes, msvcrt
        for n, modo, attr in ((-10, os.O_RDONLY, "stdin"), (-11, os.O_WRONLY, "stdout"), (-12, os.O_WRONLY, "stderr")):
            try:
                h = ctypes.windll.kernel32.GetStdHandle(n)
                if h and h != -1:
                    setattr(sys, attr, open(msvcrt.open_osfhandle(h, modo), "r" if attr == "stdin" else "w", encoding="utf-8",
                                            errors="replace", **({} if attr == "stdin" else {"buffering": 1})))
            except OSError:
                pass
    nombre = sys.argv[2] if len(sys.argv) > 2 else ""
    ruta = os.path.join(MINIPC, nombre)
    if not re.fullmatch(r"[A-Za-z0-9_]+\.py", nombre) or not os.path.isfile(ruta):
        print("script no valido", file=sys.stderr)
        sys.exit(2)
    sys.argv = [ruta] + sys.argv[3:]
    sys.path.insert(0, MINIPC)
    runpy.run_path(ruta, run_name="__main__")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--script":
        correr_script()
    elif len(sys.argv) > 1 and sys.argv[1] == "--agente":
        import agente
        agente.main_agente(sys.modules[__name__])
    elif len(sys.argv) > 1 and sys.argv[1] in ("--servidor", "--codigo", "--version"):
        import linux_agente
        sys.exit(linux_agente.cli(sys.argv[1:], sys.modules[__name__]))
    else:
        main()
