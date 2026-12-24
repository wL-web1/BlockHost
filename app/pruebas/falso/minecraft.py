"""Un Minecraft de mentira: hace de `java` en las pruebas. Solo libreria estandar.

    java -Xms512M -Xmx1024M minecraft.py nogui        (la carpeta actual es la del servidor)

Contesta el ping y RCON (solo en 127.0.0.1), escribe logs/latest.log, crea el mundo y obedece los comandos que usa
BlockDeck con los mismos textos que un servidor Fabric de verdad. `falso.json` en la carpeta del servidor:

    {"tardar": 2}            segundos antes de abrir el puerto
    {"tardar_cargando": 2}   segundos con el puerto abierto antes de "Done"
    {"caerse_cargando": true}  se cae ahi, con el puerto ya abierto
    {"caerse_a_los": 3}      se cae solo esos segundos despues de prender
    {"jugadores": ["Ana"]}   quien esta conectado (se vuelve a leer en cada `list`)

Un mod se cae solo si pide otro que no esta (no llega a crear el mundo) o si se llama "rompe" (ya lo creo).
"""
import glob
import gzip
import hashlib
import json
import os
import random
import re
import socket
import struct
import sys
import threading
import time
import uuid
import zipfile

VIDA_MAX_S = 240          # si la prueba muere sin apagarlo, se cierra solo: nunca queda un proceso suelto
TROZO_RCON = 4096         # Minecraft parte las respuestas largas en paquetes de este tamano
PETICION_MAX = 1460       # y corta la conexion si el comando no cabe en uno de estos
LOADER = "0.18.4"
VERSIONES = {"1.21.1": (767, 3955), "1.21.11": (774, 4671)}      # protocolo y version de datos
PROPS_BASE = {
    "difficulty": "easy", "enable-rcon": "false", "enforce-whitelist": "false", "gamemode": "survival", "level-name": "world",
    "level-seed": "", "level-type": "minecraft:normal", "max-players": "20", "motd": "A Minecraft Server", "online-mode": "true",
    "rcon.password": "", "rcon.port": "25575", "server-port": "25565", "view-distance": "10", "white-list": "false",
}
REGLAS_BASE = {
    "doDaylightCycle": "true", "doImmediateRespawn": "false", "doMobSpawning": "true", "doWeatherCycle": "true",
    "fallDamage": "true", "fireDamage": "true", "keepInventory": "false", "mobGriefing": "true", "playersSleepingPercentage": "100",
}
DIFICULTADES = ("peaceful", "easy", "normal", "hard")
MODOS = ("survival", "creative", "adventure", "spectator")


class Caida(Exception):
    """El servidor no puede seguir: se cierra con codigo 1."""


# ---------------------------------------------------------------- server.properties como lo lee y escribe Java
def _sin_escapes(v):
    v = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), v)
    return re.sub(r"\\(.)", r"\1", v)


def leer_props(ruta):
    with open(ruta, "rb") as f:
        crudo = f.read()
    try:
        texto = crudo.decode("utf-8")
    except UnicodeDecodeError:
        texto = crudo.decode("latin-1")
    pares = (l.split("=", 1) for l in texto.splitlines() if "=" in l and not l.startswith("#"))
    return {**PROPS_BASE, **{k.strip(): _sin_escapes(v.lstrip()) for k, v in pares}}


def escribir_props(ruta, props):
    """Java pone una barra delante de : = # ! y de la propia barra."""
    lineas = ["#Minecraft server properties", time.strftime("#%a %b %d %H:%M:%S %Y")]
    lineas += [f"{k}=" + re.sub(r"([\\:=#!])", r"\\\1", v) for k, v in sorted(props.items())]
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


# ---------------------------------------------------------------- NBT con tipos: cada valor es (tipo, valor)
FORMATOS = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}


def _nbt_texto(t):
    b = t.encode("utf-8")
    return struct.pack(">H", len(b)) + b


def _nbt_valor(tipo, v):
    if tipo in FORMATOS:
        return struct.pack(FORMATOS[tipo], v)
    if tipo == 8:
        return _nbt_texto(v)
    if tipo == 9:
        return struct.pack(">bi", v[0][0] if v else 0, len(v)) + b"".join(_nbt_valor(*x) for x in v)
    return b"".join(struct.pack(">b", t) + _nbt_texto(k) + _nbt_valor(t, x) for k, (t, x) in v.items()) + b"\0"


def _nbt_leer(datos, pos, tipo):
    """-> (valor, posicion siguiente). Solo los tipos que escribe este servidor."""
    if tipo in FORMATOS:
        return struct.unpack_from(FORMATOS[tipo], datos, pos)[0], pos + struct.calcsize(FORMATOS[tipo])
    if tipo == 8:
        fin = pos + 2 + struct.unpack_from(">H", datos, pos)[0]
        return datos[pos + 2:fin].decode("utf-8"), fin
    if tipo == 9:
        t, n = struct.unpack_from(">bi", datos, pos)
        pos, lista = pos + 5, []
        for _ in range(n):
            v, pos = _nbt_leer(datos, pos, t)
            lista.append((t, v))
        return lista, pos
    if tipo != 10:
        raise ValueError(f"Invalid tag id: {tipo}")
    res = {}
    while datos[pos]:
        t = datos[pos]
        nombre, pos = _nbt_leer(datos, pos + 1, 8)
        v, pos = _nbt_leer(datos, pos, t)
        res[nombre] = (t, v)
    return res, pos + 1


def leer_nivel(ruta):
    with gzip.open(ruta) as f:
        datos = f.read()
    if datos[:3] != b"\x0a\0\0":
        raise ValueError("Root tag must be a named compound tag")
    return _nbt_leer(datos, 3, 10)[0]


def escribir_nivel(ruta, raiz):
    with gzip.open(ruta + "_new", "wb") as f:
        f.write(b"\x0a" + _nbt_texto("") + _nbt_valor(10, raiz))
    os.replace(ruta + "_new", ruta)


def semilla_de(texto):
    """Igual que Minecraft: un numero vale tal cual, un texto pasa por hashCode de Java y vacio es al azar."""
    texto = texto.strip()
    if not texto:
        return random.getrandbits(63)
    if re.fullmatch(r"-?\d{1,18}", texto):
        return int(texto)
    n = 0
    for c in texto:
        n = (n * 31 + ord(c)) & 0xFFFFFFFF
    return n - (1 << 32) if n >> 31 else n


def nivel_nuevo(props, version):
    tipo = props["level-type"].split(":")[-1]
    if tipo == "flat":
        generador = {"type": (8, "minecraft:flat"), "settings": (10, {"biome": (8, "minecraft:plains")})}
    else:
        generador = {"type": (8, "minecraft:noise"),
                     "settings": (8, "minecraft:" + {"normal": "overworld"}.get(tipo, tipo))}
    datos = VERSIONES.get(version, VERSIONES["1.21.1"])[1]
    return {"Data": (10, {
        "DataVersion": (3, datos),
        "Version": (10, {"Id": (3, datos), "Name": (8, version), "Series": (8, "main"), "Snapshot": (1, 0)}),
        "LevelName": (8, props["level-name"]), "GameType": (3, MODOS.index(props["gamemode"])),
        "Difficulty": (1, DIFICULTADES.index(props["difficulty"])), "hardcore": (1, 0), "allowCommands": (1, 0),
        "SpawnX": (3, 0), "SpawnY": (3, 64), "SpawnZ": (3, 0), "Time": (4, 0), "DayTime": (4, 0), "LastPlayed": (4, 0),
        "ServerBrands": (9, [(8, "fabric")]), "GameRules": (10, {k: (8, v) for k, v in REGLAS_BASE.items()}),
        "WorldGenSettings": (10, {
            "seed": (4, semilla_de(props["level-seed"])), "generate_features": (1, 1),
            "dimensions": (10, {"minecraft:overworld": (10, {"type": (8, "minecraft:overworld"), "generator": (10, generador)})}),
        }),
    })}


def _bloquear(ruta):
    """Minecraft deja session.lock tomado mientras corre: en Windows nadie mas puede leerlo."""
    f = open(ruta, "w+b")
    f.write("\u2603".encode("utf-8"))
    f.flush()
    f.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 3)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return f


# ---------------------------------------------------------------- registro
class Registro:
    """logs/latest.log y la consola, con el mismo formato. El registro anterior se guarda comprimido."""

    def __init__(self):
        os.makedirs("logs", exist_ok=True)
        ruta, dia = os.path.join("logs", "latest.log"), time.strftime("%Y-%m-%d")
        if os.path.exists(ruta):
            n = len(glob.glob(os.path.join("logs", dia + "-*.log.gz"))) + 1
            with open(ruta, "rb") as f, gzip.open(os.path.join("logs", f"{dia}-{n}.log.gz"), "wb") as g:
                g.write(f.read())
        self.archivo = open(ruta, "w", encoding="utf-8")
        self.cerrojo = threading.Lock()

    def __call__(self, texto, nivel="INFO", hilo="Server thread"):
        linea = f"{time.strftime('[%H:%M:%S]')} [{hilo}/{nivel}]: {texto}\n"
        with self.cerrojo:
            for salida in (self.archivo, sys.stdout):
                salida.write(linea)
                salida.flush()


# ---------------------------------------------------------------- mods
def leer_mods(carpeta="mods"):
    """[fabric.mod.json] de cada .jar de la carpeta. Un .jar que no es de Fabric se ignora, como hace Fabric."""
    mods = []
    for ruta in sorted(glob.glob(os.path.join(carpeta, "*.jar"))):
        try:
            with zipfile.ZipFile(ruta) as z:
                mods.append(json.loads(z.read("fabric.mod.json")))
        except (KeyError, ValueError, zipfile.BadZipFile):
            continue
    return mods


def mods_que_faltan(mods):
    hay = {"minecraft", "java", "fabricloader"} | {m["id"] for m in mods} | {p for m in mods for p in m.get("provides", [])}
    return [(m, pide) for m in mods for pide in m.get("depends", {}) if pide not in hay]


def informe_de_caida(version, descripcion, error, sospechoso="NONE"):
    os.makedirs("crash-reports", exist_ok=True)
    ruta = os.path.join("crash-reports", time.strftime("crash-%Y-%m-%d_%H.%M.%S-server.txt"))
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("---- Minecraft Crash Report ----\n// Everything's going to plan. No, really, that was supposed to happen.\n\n"
                f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}\nDescription: {descripcion}\n\n{error}\n"
                "\tat net.minecraft.server.MinecraftServer.method_29741(MinecraftServer.java:674)\n\n\n"
                "A detailed walkthrough of the error, its code path and all known details is as follows:\n"
                "---------------------------------------------------------------------------------------\n\n"
                f"-- System Details --\nDetails:\n\tMinecraft Version: {version}\n\tSuspected Mods: {sospechoso}\n")
    return os.path.abspath(ruta)


# ---------------------------------------------------------------- el servidor
class Servidor:
    def __init__(self):
        self.log = Registro()
        self.fin = threading.Event()
        self.caida = None
        self.guardando = True
        self.listas = {a: _leer_lista(a) for a in ("whitelist.json", "ops.json", "banned-players.json")}      # en memoria, como el de verdad
        self.cerrojo = threading.RLock()         # los comandos van de uno en uno, como en el hilo del servidor

    def opciones(self):
        try:
            with open("falso.json", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):            # sin archivo, o a medio escribir por la prueba
            return {}

    # ------------------------------------------------ arranque, en el mismo orden que el de verdad
    def arrancar(self):
        self.version = "1.21.1"
        if os.path.exists(".novamc-version"):
            with open(".novamc-version", encoding="utf-8") as f:
                self.version = f.read().strip()
        self.log(f"Loading Minecraft {self.version} with Fabric Loader {LOADER}", hilo="main")
        mods = leer_mods()
        self._resolver_mods(mods)
        self.props = leer_props("server.properties")
        escribir_props("server.properties", self.props)
        self._revisar_eula()
        time.sleep(self.opciones().get("tardar", 0))
        self._cargar_mundo()
        self.log(f"Starting minecraft server version {self.version}")
        self._mods_al_iniciar(mods)
        self.log(f"Default game type: {self.props['gamemode'].upper()}")
        juego = self._abrir_puerto(int(self.props["server-port"]))
        self.log(f"Preparing level \"{self.props['level-name']}\"")
        time.sleep(self.opciones().get("tardar_cargando", 0))         # el puerto ya esta abierto, pero nadie puede entrar todavia
        if self.opciones().get("caerse_cargando"):
            self._romperse("java.lang.IllegalStateException: Failed to load the world")
        self.log('Done (0.412s)! For help, type "help"')
        self._atender(juego, self._ping)
        if self.props["enable-rcon"] == "true" and self.props["rcon.password"]:
            self._atender(self._abrir_puerto(int(self.props["rcon.port"])), self._rcon)
            self.log(f"RCON running on 127.0.0.1:{self.props['rcon.port']}")
        for nombre in self.opciones().get("jugadores", []):
            self.log(f"{nombre} joined the game")

    def _resolver_mods(self, mods):
        faltan = mods_que_faltan(mods)
        if faltan:
            error = ("net.fabricmc.loader.impl.FormattedException: Some of your mods are incompatible with the game or each other!\n"
                     "A potential solution has been determined, this may resolve your problem:\n"
                     + "".join(f"\t - Install {pide}, any version.\n" for _, pide in faltan) + "More details:\n"
                     + "\n".join(f"\t - Mod '{m['name']}' ({m['id']}) {m['version']} requires any version of {pide}, which is missing!"
                                 for m, pide in faltan))
            self.log("Incompatible mods found!\n" + error
                     + "\n\tat net.fabricmc.loader.impl.FormattedException.ofLocalized(FormattedException.java:51)", "ERROR", "main")
            informe_de_caida(self.version, "Mod resolution", error)
            raise Caida()
        self.log(f"Loading {len(mods) + 3} mods:\n\t- fabricloader {LOADER}\n\t- java 21\n\t- minecraft {self.version}"
                 + "".join(f"\n\t- {m['id']} {m['version']}" for m in mods), hilo="main")

    def _mods_al_iniciar(self, mods):
        """El fallo que da un mod roto en su codigo: el mundo ya se creo, pero el puerto todavia no abre."""
        malo = next((m for m in mods if m["id"] == "rompe"), None)
        if malo:
            self._romperse("java.lang.NullPointerException: Cannot invoke \"net.minecraft.class_1937.method_8608()\" because \"world\" is null",
                           f"{malo['name']} ({malo['id']})")

    def _romperse(self, error, sospechoso="NONE"):
        self.log(f"Encountered an unexpected exception\n{error}\n\tat com.ejemplo.Rompe.onServerStarting(Rompe.java:21)", "ERROR")
        self.log("This crash report has been saved to: " + informe_de_caida(self.version, "Exception in server tick loop", error, sospechoso), "ERROR")
        raise Caida()

    def _revisar_eula(self):
        try:
            with open("eula.txt", encoding="utf-8") as f:
                if "eula=true" in f.read():
                    return
        except OSError:
            pass
        self.log("You need to agree to the EULA in order to run the server. Go to eula.txt for more info.", hilo="main")
        raise Caida()

    def _cargar_mundo(self):
        self.mundo = self.props["level-name"]
        self.dat = os.path.join(self.mundo, "level.dat")
        if os.path.exists(self.dat):
            try:
                self.nivel = leer_nivel(self.dat)
            except (OSError, EOFError, ValueError, IndexError, struct.error) as e:
                self.log(f"Failed to load world data from .\\{self.dat}\njava.util.zip.ZipException: {e}", "WARN", "main")
                self.log(f"Failed to load world data from .\\{self.dat} and .\\{self.dat}_old. "
                         "World files may be corrupted. Shutting down.", "ERROR", "main")
                raise Caida() from e
        else:
            os.makedirs(os.path.join(self.mundo, "region"), exist_ok=True)
            self.nivel = nivel_nuevo(self.props, self.version)
            with open(os.path.join(self.mundo, "region", "r.0.0.mca"), "wb") as f:
                f.write(random.Random(self.datos["WorldGenSettings"][1]["seed"][1]).randbytes(8192))
        self.bloqueo = _bloquear(os.path.join(self.mundo, "session.lock"))
        self.tomados = {}
        self._mirar_datapacks()
        self.guardar()

    @property
    def datos(self):
        return self.nivel["Data"][1]

    def guardar(self):
        self.datos["LastPlayed"] = (4, int(time.time() * 1000))
        escribir_nivel(self.dat, self.nivel)

    # ------------------------------------------------ red
    def _abrir_puerto(self, puerto):
        s = socket.socket()
        if os.name != "nt":                      # en Windows esa opcion dejaria a dos programas en el mismo puerto
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", puerto))
        except OSError as e:
            self.log("**** FAILED TO BIND TO PORT!", "WARN")
            self.log("The exception was: java.net.BindException: Address already in use: bind", "WARN")
            self.log("Perhaps a server is already running on that port?", "WARN")
            raise Caida() from e
        s.listen(16)
        return s

    def _atender(self, escucha, atender):
        def uno(cliente):
            with cliente:
                try:
                    atender(cliente)
                except (OSError, ConnectionError, struct.error):
                    pass                         # el cliente colgo: es lo normal

        def bucle():
            while True:
                cliente, _ = escucha.accept()
                threading.Thread(target=uno, args=(cliente,), daemon=True).start()
        threading.Thread(target=bucle, daemon=True).start()

    def _ping(self, s):
        _paquete(s)                              # saludo: version, direccion, puerto y que quiere
        _paquete(s)                              # peticion de estado
        quienes = self.jugadores()
        estado = json.dumps({
            "version": {"name": self.version, "protocol": VERSIONES.get(self.version, VERSIONES["1.21.1"])[0]},
            "players": {"max": int(self.props["max-players"]), "online": len(quienes),
                        "sample": [{"name": n, "id": uuid_de(n)} for n in quienes]},
            "description": {"text": self.props["motd"]}}).encode("utf-8")
        cuerpo = b"\0" + _varint(len(estado)) + estado
        s.sendall(_varint(len(cuerpo)) + cuerpo)
        eco = _paquete(s)
        s.sendall(_varint(len(eco)) + eco)

    def _rcon(self, s):
        dentro = False
        while True:
            largo = struct.unpack("<i", _leer(s, 4))[0]
            if not 10 <= largo <= PETICION_MAX:
                return
            ident, tipo = struct.unpack("<ii", _leer(s, 8))
            texto = _leer(s, largo - 8)[:-2].decode("utf-8", "replace")
            if tipo == 3:
                dentro = texto == self.props["rcon.password"]
                _responder(s, ident if dentro else -1, 2, "")
            elif tipo == 2 and dentro:
                respuesta = self.comando(texto)
                for i in range(0, max(1, len(respuesta)), TROZO_RCON):
                    _responder(s, ident, 0, respuesta[i:i + TROZO_RCON])
                if texto == "stop":
                    self.fin.set()
            else:
                _responder(s, -1, 2, "")

    # ------------------------------------------------ comandos
    def jugadores(self):
        return self.opciones().get("jugadores", [])

    def comando(self, linea):
        nombre, _, resto = linea.lstrip("/").partition(" ")
        hacer = getattr(self, "cmd_" + nombre.replace("-", "_"), None)
        if not hacer:
            return "Unknown or incomplete command, see below for error" + linea[-10:] + "<--[HERE]"
        with self.cerrojo:
            return hacer(resto.strip())

    def cmd_list(self, _):
        quienes = self.jugadores()
        return f"There are {len(quienes)} of a max of {self.props['max-players']} players online: " + ", ".join(quienes)

    def cmd_stop(self, _):
        return "Stopping the server"

    def cmd_say(self, texto):
        self.log(f"[Not Secure] [Rcon] {texto}")
        return ""

    def cmd_tellraw(self, _):
        return "" if self.jugadores() else "No player was found"

    def cmd_save_all(self, _):
        self.guardar()
        return "Saving the game (this may take a moment!)Saved the game"

    def cmd_save_off(self, _):
        antes, self.guardando = self.guardando, False
        return "Automatic saving is now disabled" if antes else "Saving is already turned off"

    def cmd_save_on(self, _):
        antes, self.guardando = self.guardando, True
        return "Saving is already turned on" if antes else "Automatic saving is now enabled"

    def cmd_difficulty(self, valor):
        if not valor:
            return "The difficulty is " + DIFICULTADES[self.datos["Difficulty"][1]].capitalize()
        if valor not in DIFICULTADES:
            return f"Incorrect argument for commanddifficulty {valor}<--[HERE]"
        if DIFICULTADES.index(valor) == self.datos["Difficulty"][1]:
            return f"The difficulty did not change; it is already set to {valor}"
        self.datos["Difficulty"] = (1, DIFICULTADES.index(valor))
        return f"The difficulty has been set to {valor.capitalize()}"

    def cmd_defaultgamemode(self, modo):
        return f"The default game mode is now {modo.capitalize()} Mode"

    def cmd_setidletimeout(self, minutos):
        return f"The player idle timeout is now {minutos} minutes"

    def cmd_gamerule(self, resto):
        nombre, _, valor = resto.partition(" ")
        reglas = self.datos["GameRules"][1]
        if nombre not in reglas:
            return f"Incorrect argument for command...gamerule {nombre}<--[HERE]"
        if not valor:
            return f"Gamerule {nombre} is currently set to: {reglas[nombre][1]}"
        reglas[nombre] = (8, valor)
        return f"Gamerule {nombre} is now set to: {valor}"

    def cmd_scoreboard(self, resto):
        """Solo `objectives add NOMBRE dummy` y `objectives list`. Se guardan con el mundo."""
        nombres = self.datos.get("Marcas", (8, ""))[1].split()
        if resto == "objectives list":
            return f"There are {len(nombres)} objective(s): " + ", ".join(f"[{n}]" for n in nombres)
        nombre = resto.split()[2]
        self.datos["Marcas"] = (8, " ".join([*nombres, nombre]))
        return f"Created new objective [{nombre}]"

    def cmd_tick(self, _):
        return ("The game is running normally\nTarget tick rate: 20.0 per second.\nAverage time per tick: 3.2ms (Target: 50.0ms)\n"
                "Percentiles: P50: 3.1ms P95: 5.0ms P99: 7.2ms, sample: 100")

    def cmd_time(self, que):
        return "The time is " + ("0" if que == "query day" else "6000")

    def cmd_seed(self, _):
        return f"Seed: [{self.datos['WorldGenSettings'][1]['seed'][1]}]"

    def cmd_worldborder(self, _):
        return "The world border is currently 59999968 block(s) wide"

    # Los datapacks: que hay lo dice la carpeta; cuales van, level.dat. Uno que no estaba se activa solo al recargar.
    def _en_carpeta(self):
        c = os.path.join(self.mundo, "datapacks")
        return ["file/" + n for n in sorted(os.listdir(c)) if n.endswith(".zip") or os.path.isdir(os.path.join(c, n))] if os.path.isdir(c) else []

    def _listas(self, activos=None, apagados=None):
        if activos is not None:
            self.datos["DataPacks"] = (10, {"Enabled": (9, [(8, n) for n in activos]), "Disabled": (9, [(8, n) for n in apagados])})
        d = self.datos.get("DataPacks", (10, {}))[1]
        return tuple([v for _, v in d.get(k, (9, []))[1]] for k in ("Enabled", "Disabled"))

    def _mirar_datapacks(self):
        hay = self._en_carpeta()
        activos, apagados = self._listas()
        apagados = [n for n in apagados if n in hay]
        activos = [n for n in activos if n in hay and n not in apagados]
        self._listas(["vanilla", *activos, *(n for n in hay if n not in activos and n not in apagados)], apagados)
        self._tomar()

    def _tomar(self):
        """Java tiene abiertos los .zip que usa: en Windows nadie los puede borrar hasta un momento despues de soltarlos."""
        usa = [n for n in self._listas()[0] if n.endswith(".zip")]
        for n in [n for n in self.tomados if n not in usa]:
            threading.Timer(0.3, self.tomados.pop(n).close).start()
        for n in usa:
            if n not in self.tomados:
                self.tomados[n] = open(os.path.join(self.mundo, "datapacks", n[5:]), "rb")

    # Chunky (solo si su .jar esta puesto): hace `chunky_por_s` chunks por segundo y anota su tarea como el de verdad
    def cmd_chunky(self, resto):
        plugin = os.path.isdir("plugins")
        if not any("chunky" in n.lower() for c in ("mods", "plugins") if os.path.isdir(c) for n in os.listdir(c)):
            return "Unknown or incomplete command, see below for error\nchunky<--[HERE]"
        self.chunky = getattr(self, "chunky", {"desde": 0, "radio": 500})
        self.archivo_chunky = os.path.join(*(("plugins", "Chunky", "tasks", "world.properties") if plugin else ("config", "chunky", "tasks", "minecraft", "overworld.properties")))
        orden, _, dato = resto.partition(" ")
        with open("chunky.log", "a", encoding="utf-8") as f:
            f.write(resto + "\n")
        return getattr(self, "_chunky_" + orden)(dato)

    def _chunky_hechos(self):
        t = self._chunky_tarea()
        van = int((time.time() - self.chunky["desde"]) * self.opciones().get("chunky_por_s", 1000)) if self.chunky["desde"] else 0
        hechos, total = min(t["chunks"] + van, t["total"]), t["total"]
        if self.chunky["desde"] and hechos == total:          # al terminar lo anota como "cancelled"
            self.chunky["desde"] = 0
            self._chunky_anotar({**t, "chunks": hechos, "cancelled": "true"})
        return hechos, total

    def _chunky_tarea(self):
        try:
            with open(self.archivo_chunky, encoding="utf-8") as f:
                d = dict(l.strip().split("=", 1) for l in f)
        except OSError:
            return {"chunks": 0, "total": 1, "cancelled": "true", "radius": 0}
        return {"chunks": int(d["chunks"]), "total": (int(2 * float(d["radius"])) // 16) ** 2, "cancelled": d["cancelled"], "radius": d["radius"]}

    def _chunky_anotar(self, t):
        os.makedirs(os.path.dirname(self.archivo_chunky), exist_ok=True)
        with open(self.archivo_chunky, "w", encoding="utf-8") as f:
            f.write(f"world={self.chunky.get('mundo') or 'minecraft:overworld'}\ncancelled={t['cancelled']}\nradius={t['radius']}\nchunks={t['chunks']}\n")

    def _chunky_progress(self, _):
        hechos, total = self._chunky_hechos()
        if not self.chunky["desde"]:
            return "[Chunky] No tasks running."
        return f"[Chunky] Task running for {self.chunky.get('mundo') or 'minecraft:overworld'}. Processed: {hechos} chunks ({100 * hechos / total:.2f}%), ETA: 0:01:05, Rate: 30.0 cps, Current: 3, -4"

    def _chunky_world(self, mundo):
        self.chunky["mundo"] = mundo
        return f"[Chunky] World changed to {mundo}."

    def _chunky_radius(self, r):
        self.chunky["radio"] = int(r)
        return f"[Chunky] Radius changed to {r}."

    def _chunky_spawn(self, _):
        return "[Chunky] Center changed to 0, 0."

    def _chunky_shape(self, forma):
        return f"[Chunky] Shape changed to {forma}."

    def _chunky_start(self, _):
        if self.opciones().get("chunky_sin_disco"):
            return "[Chunky] The server only has 1 GB disk space remaining. If you wish to start anyway, type '/chunky confirm'."
        if self._chunky_tarea()["cancelled"] == "false":
            return "[Chunky] A task was already started for this world. To start a new task, type '/chunky confirm'."
        self._chunky_anotar({"chunks": 0, "cancelled": "false", "radius": self.chunky["radio"]})
        self.chunky["desde"] = time.time()
        return "[Chunky] Task started."

    def _chunky_pause(self, _):
        if not self.chunky["desde"]:
            return "[Chunky] No tasks to pause."
        hechos = self._chunky_hechos()[0]
        if self.chunky["desde"]:
            self._chunky_anotar({**self._chunky_tarea(), "chunks": hechos})
        self.chunky["desde"] = 0
        return "[Chunky] Task paused."

    def _chunky_continue(self, _):
        if self._chunky_tarea()["cancelled"] == "true":
            return "[Chunky] No tasks to continue."
        self.chunky["desde"] = self.chunky["desde"] or time.time()
        return "[Chunky] Task continuing."

    def _chunky_cancel(self, _):
        self.chunky["confirma"] = True
        return "[Chunky] Cancelled tasks cannot be continued. If you are sure you want to cancel, type '/chunky confirm'."

    def _chunky_confirm(self, _):
        if self.chunky.pop("confirma", None) and self._chunky_tarea()["cancelled"] == "false":
            self._chunky_pause("")
            self._chunky_anotar({**self._chunky_tarea(), "cancelled": "true"})
        return "[Chunky] Cancelling all tasks."

    def cmd_reload(self, _):
        self._mirar_datapacks()
        return "Reloading!"

    def cmd_datapack(self, resto):
        que, _, nombre = resto.partition(" ")
        activos, apagados = self._listas()
        if que == "list":
            self.conocidos = self._en_carpeta()
            nombres = ", ".join(f"[{n} ({'world' if n.startswith('file/') else 'built-in'})]" for n in activos)
            return f"There are {len(activos)} data pack(s) enabled: {nombres}"
        nombre = nombre.strip('"')
        if nombre not in getattr(self, "conocidos", ()):
            return f"Unknown data pack '{nombre}'"
        if (nombre in activos) == (que == "enable"):
            return f"Pack '{nombre}' is {'already' if que == 'enable' else 'not'} enabled!"
        if que == "enable" and "necesita" in nombre:
            return f"Pack '{nombre}' cannot be enabled, since required flags are not enabled in this world: minecraft:update"
        self._listas(*(([*activos, nombre], [n for n in apagados if n != nombre]) if que == "enable" else ([n for n in activos if n != nombre], [*apagados, nombre])))
        self._tomar()
        return f"{'Enabling' if que == 'enable' else 'Disabling'} data pack [{nombre} (world)]"

    def cmd_kick(self, resto):
        nombre, _, motivo = resto.partition(" ")
        if nombre not in self.jugadores():
            return "No player was found"
        self.log(f"{nombre} left the game")
        return f"Kicked {nombre}: {motivo or 'Kicked by an operator'}"

    def cmd_op(self, nombre):
        return self._agregar("ops.json", nombre, {"level": 4, "bypassesPlayerLimit": False}, f"Made {nombre} a server operator",
                        "Nothing changed. The player already is an operator")

    def cmd_deop(self, nombre):
        return self._quitar("ops.json", nombre, f"Made {nombre} no longer a server operator", "Nothing changed. The player is not an operator")

    def cmd_ban(self, resto):
        nombre, _, motivo = resto.partition(" ")
        motivo = motivo or "Banned by an operator."
        extra = {"created": time.strftime("%Y-%m-%d %H:%M:%S +0000"), "source": "Rcon", "expires": "forever", "reason": motivo}
        return self._agregar("banned-players.json", nombre, extra, f"Banned {nombre}: {motivo}", "Nothing changed. The player is already banned")

    def cmd_pardon(self, nombre):
        return self._quitar("banned-players.json", nombre, f"Unbanned {nombre}", "Nothing changed. The player isn't banned")

    def cmd_whitelist(self, resto):
        orden, _, nombre = resto.partition(" ")
        if orden in ("on", "off"):
            return self._activar_lista(orden)
        if orden == "reload":
            self.listas["whitelist.json"] = _leer_lista("whitelist.json")
            self.log("Reloaded the whitelist")
            return "Reloaded the whitelist"
        if orden == "list":
            n = [e["name"] for e in self.listas["whitelist.json"]]
            return f"There are {len(n)} whitelisted player(s): {', '.join(n)}" if n else "There are no whitelisted players"
        if orden == "add":
            return self._agregar("whitelist.json", nombre, {}, f"Added {nombre} to the whitelist", "Player is already whitelisted")
        return self._quitar("whitelist.json", nombre, f"Removed {nombre} from the whitelist", "Player is not whitelisted")

    def _activar_lista(self, orden):
        valor = "true" if orden == "on" else "false"
        if self.props["white-list"] == valor:
            return f"Whitelist is already turned {orden}"
        self.props["white-list"] = valor
        escribir_props("server.properties", self.props)
        return f"Whitelist is now turned {orden}"

    def _agregar(self, archivo, nombre, extra, bien, ya_estaba):
        """Los nombres que empiezan por NoExiste no tienen cuenta (el de verdad se lo pregunta a Mojang)."""
        if not nombre or nombre.startswith("NoExiste"):
            return "That player does not exist"
        if any(e["name"].lower() == nombre.lower() for e in self.listas[archivo]):
            return ya_estaba
        self._cambiar_lista(archivo, self.listas[archivo] + [{"uuid": uuid_de(nombre), "name": nombre, **extra}])
        return bien

    def _quitar(self, archivo, nombre, bien, no_estaba):
        nueva = [e for e in self.listas[archivo] if e["name"].lower() != nombre.lower()]
        if len(nueva) == len(self.listas[archivo]):
            return no_estaba
        self._cambiar_lista(archivo, nueva)
        return bien

    def _cambiar_lista(self, archivo, lista):
        self.listas[archivo] = lista
        with open(archivo, "w", encoding="utf-8") as f:
            json.dump(lista, f, indent=2)

    # ------------------------------------------------ vida
    def correr(self):
        self.arrancar()
        caerse = self.opciones().get("caerse_a_los")
        if caerse is not None and not self.fin.wait(caerse):
            self._romperse("java.lang.IllegalStateException: Exception ticking world")
        self.fin.wait(VIDA_MAX_S)
        with self.cerrojo:
            self.log("Stopping server")
            self.log("Saving players")
            self.log("Saving worlds")
            self.guardar()
            self.log("ThreadedAnvilChunkStorage: All dimensions are saved")
            self.bloqueo.close()


# ---------------------------------------------------------------- listas de jugadores
def uuid_de(nombre):
    """El UUID que Minecraft da sin conexion: siempre el mismo para el mismo nombre."""
    return str(uuid.UUID(bytes=hashlib.md5(b"OfflinePlayer:" + nombre.encode("utf-8")).digest(), version=3))


def _leer_lista(archivo):
    try:
        with open(archivo, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


# ---------------------------------------------------------------- protocolo
def _leer(s, n):
    b = b""
    while len(b) < n:
        parte = s.recv(n - len(b))
        if not parte:
            raise ConnectionError("cerrado")
        b += parte
    return b


def _varint(n):
    b = b""
    while n > 0x7F:
        b, n = b + bytes([n & 0x7F | 0x80]), n >> 7
    return b + bytes([n])


def _paquete(s):
    largo = 0
    for i in range(5):
        x = _leer(s, 1)[0]
        largo |= (x & 0x7F) << (7 * i)
        if not x & 0x80:
            break
    return _leer(s, largo)


def _responder(s, ident, tipo, texto):
    cuerpo = struct.pack("<ii", ident, tipo) + texto.encode("utf-8") + b"\0\0"
    s.sendall(struct.pack("<i", len(cuerpo)) + cuerpo)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        Servidor().correr()
    except Caida:
        return 1
    return 0


if __name__ == "__main__":
    codigo = main()
    sys.stdout.flush()
    os._exit(codigo)          # los hilos de red no deben retrasar el cierre
