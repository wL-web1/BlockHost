#!/usr/bin/env python3
"""
BlockDeck Monitor - todo sobre la Mini PC y el servidor de Minecraft.
Solo usa la biblioteca estandar de Python 3 (ya viene en Linux Mint).

Uso (en la Mini PC, por SSH):
  python3 novamc.py                 informe completo
  python3 novamc.py --json          informe en JSON (para una futura interfaz)
  python3 novamc.py --watch 5       se actualiza cada 5 segundos
  python3 novamc.py --registrar     guarda una muestra en el historial (para un timer)
  python3 novamc.py --tendencia 24  min/promedio/max de las ultimas 24 horas
  python3 novamc.py --procesos      lista de procesos en JSON (administrador de tareas)
  python3 novamc.py --jugadores     quien esta conectado, TPS, estadisticas (--json para JSON)
  python3 novamc.py --rcon "list"   ejecutar un comando en la consola del servidor
"""
VERSION = "2.0"
import argparse, glob, json, os, re, shutil, socket, struct, subprocess, sys, time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arranques  # noqa: E402
import enlaces  # noqa: E402
import extras  # noqa: E402
import perfil  # noqa: E402

# ---------------------------------------------------------------- configuracion
HOME = os.path.expanduser("~")
PERFIL = perfil.actual()
CONFIG = {
    "server_dir": PERFIL.carpeta,
    "servicios": ["minecraft", "playit", "viaproxy"],
    "host": "127.0.0.1",
    "puerto_java": None,           # None: el de su server.properties (puerto_java()); la app lo pone en Windows
    "puerto_bedrock": None,        # None: el de su Geyser, si lo tiene (puerto_bedrock())
    "historial": os.path.join(PERFIL.casa, ".novamc", "historial.jsonl"),
    "respaldos": [PERFIL.respaldos, PERFIL.casa],   # donde buscar *.tar.gz
    # umbrales de alerta
    "max_temp_c": 80,
    "max_disco_pct": 90,
    "max_swap_pct": 50,
    "max_dias_sin_respaldo": 2,
}


# ---------------------------------------------------------------- utilidades
MAX_REGISTRO = 1 << 20


def leer(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return defecto


def leer_srv(ruta, defecto=None):
    """Como leer(), de la carpeta del servidor: los mods escriben ahi, y lo que se lee sale en la app."""
    try:
        return enlaces.leer_texto(ruta, CONFIG["server_dir"], "replace")
    except OSError:
        return defecto


def _ultimo_de(carpeta, empieza, acaba, desde, maximo):
    """(nombre, texto) del archivo mas nuevo de esa carpeta del servidor, si es de `desde` en adelante; si no, None."""
    d = CONFIG["server_dir"]
    ruta = os.path.join(d, carpeta)
    try:
        if carpeta:
            enlaces.comprobar(ruta, d)
        cuando, n = max((os.lstat(os.path.join(ruta, n)).st_mtime, n) for n in os.listdir(ruta) if n.startswith(empieza) and n.endswith(acaba))
        return (n, enlaces.leer(os.path.join(ruta, n), d, maximo).decode("utf-8", "replace")) if cuando >= desde else None
    except (OSError, ValueError):          # ValueError: no hay ninguno
        return None


def registros():
    """Lo que dijo Minecraft en este arranque: el final de su registro, su informe de caida y lo que dijo Java si se rompio."""
    d, arranque = CONFIG["server_dir"], arranques.actual(PERFIL)
    desde = arranque["desde"] - 2 if arranque else 0          # 2: el reloj de los archivos no es tan fino
    try:
        with enlaces.abrir(os.path.join("logs", "latest.log"), d) as f:
            propio = os.fstat(f.fileno()).st_mtime >= desde
        log = "\n".join(enlaces.final(os.path.join("logs", "latest.log"), d, MAX_REGISTRO).decode("utf-8", "replace").splitlines()[-800:]) if propio else ""
    except OSError:
        log = ""
    hoy = time.time() - 86400
    crash = _ultimo_de("crash-reports", "", ".txt", desde or hoy, 30000)
    java = _ultimo_de("", "hs_err_pid", ".log", desde or hoy, 6000)
    # de lo de Java, solo su resumen: mas abajo trae rutas y variables de la PC
    return {"log": log, "crash": "\n".join(crash).replace("\r\n", "\n") if crash else "",
            "java": "\n".join(x for x in java[1].splitlines() if x.startswith("#")) if java else "", "arranque": arranque, "tipo": extras.tipo_servidor(d)}


def cmd(*args, timeout=5):
    """Ejecuta un comando y devuelve su salida (o None si falla)."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


def mb(kb):
    return round(kb / 1024, 1)


def tam_carpeta(ruta):
    total = 0
    for raiz, _, archivos in os.walk(ruta):
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total


def duracion(segundos):
    s = int(segundos)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    return (f"{d}d " if d else "") + f"{h}h {m}m"


# ---------------------------------------------------------------- sistema
def info_sistema():
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?', leer("/etc/os-release", ""), re.M))
    cpuinfo = leer("/proc/cpuinfo", "")
    modelo = re.search(r"model name\s*:\s*(.+)", cpuinfo)
    uptime = float((leer("/proc/uptime", "0") or "0").split()[0])
    carga = (leer("/proc/loadavg", "0 0 0") or "0 0 0").split()[:3]
    return {
        "hostname": socket.gethostname(),
        "os": osr.get("PRETTY_NAME", "desconocido"),
        "kernel": os.uname().release if hasattr(os, "uname") else "?",
        "cpu_modelo": modelo.group(1) if modelo else "desconocido",
        "nucleos": os.cpu_count(),
        "uptime_s": uptime,
        "uptime": duracion(uptime),
        "carga": [float(x) for x in carga],
        "modo_arranque": cmd("systemctl", "get-default"),
    }


def _tiempos_cpu():
    linea = (leer("/proc/stat", "") or "").splitlines()
    if not linea:
        return None
    v = [int(x) for x in linea[0].split()[1:]]
    inactivo = v[3] + (v[4] if len(v) > 4 else 0)  # idle + iowait
    return sum(v), inactivo, (v[4] if len(v) > 4 else 0)


def uso_cpu(intervalo=0.5):
    a = _tiempos_cpu()
    time.sleep(intervalo)
    b = _tiempos_cpu()
    if not a or not b or b[0] == a[0]:
        return {"uso_pct": None, "iowait_pct": None}
    total = b[0] - a[0]
    return {
        "uso_pct": round(100 * (1 - (b[1] - a[1]) / total), 1),
        "iowait_pct": round(100 * (b[2] - a[2]) / total, 1),
    }


def memoria():
    m = {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)", leer("/proc/meminfo", ""), re.M)}
    total = m.get("MemTotal", 0)
    disp = m.get("MemAvailable", 0)
    swap_t = m.get("SwapTotal", 0)
    swap_l = m.get("SwapFree", 0)
    return {
        "total_mb": mb(total),
        "disponible_mb": mb(disp),
        "usada_mb": mb(total - disp),
        "usada_pct": round(100 * (total - disp) / total, 1) if total else None,
        "cache_mb": mb(m.get("Cached", 0) + m.get("Buffers", 0)),
        "swap_total_mb": mb(swap_t),
        "swap_usada_mb": mb(swap_t - swap_l),
        "swap_pct": round(100 * (swap_t - swap_l) / swap_t, 1) if swap_t else 0,
    }


def procesos():
    """RSS de cada proceso, separando Java (Minecraft/ViaProxy) del resto del sistema."""
    lista = []
    for d in glob.glob("/proc/[0-9]*"):
        st = leer(d + "/status")
        if not st:
            continue
        rss = re.search(r"VmRSS:\s+(\d+)", st)
        if not rss:
            continue  # hilos del kernel
        nombre = re.search(r"Name:\s+(\S+)", st).group(1)
        cmdline = (leer(d + "/cmdline", "") or "").replace("\0", " ").strip()
        lista.append({"pid": int(d.split("/")[-1]), "nombre": nombre,
                      "rss_kb": int(rss.group(1)), "cmd": cmdline})
    lista.sort(key=lambda p: p["rss_kb"], reverse=True)
    java = [p for p in lista if p["nombre"] == "java"]
    resto = [p for p in lista if p["nombre"] != "java"]
    return {
        "java": [_proc_java(p) for p in java],
        "sistema_rss_mb": mb(sum(p["rss_kb"] for p in resto)),
        "java_rss_mb": mb(sum(p["rss_kb"] for p in java)),
        "top": [{"pid": p["pid"], "nombre": p["nombre"], "rss_mb": mb(p["rss_kb"])} for p in lista[:10]],
        "cantidad": len(lista),
    }


def _proc_java(p):
    c = p["cmd"]
    que = "minecraft" if ("server.jar" in c or "fabric" in c.lower()) else \
          "viaproxy" if "ViaProxy" in c else "otro"
    xmx = re.search(r"-Xmx(\S+)", c)
    xms = re.search(r"-Xms(\S+)", c)
    hilos = re.search(r"Threads:\s+(\d+)", leer(f"/proc/{p['pid']}/status", "") or "")
    return {"pid": p["pid"], "es": que, "rss_mb": mb(p["rss_kb"]),
            "xmx": xmx.group(1) if xmx else None, "xms": xms.group(1) if xms else None,
            "hilos": int(hilos.group(1)) if hilos else None}


def temperaturas():
    temps = {}
    for z in glob.glob("/sys/class/thermal/thermal_zone*"):
        t = leer(z + "/temp")
        if t and t.strip().lstrip("-").isdigit():
            temps[(leer(z + "/type", "zona") or "zona").strip() + ":" + z[-1]] = int(t) / 1000
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        nombre = (leer(h + "/name", "hwmon") or "hwmon").strip()
        for f in glob.glob(h + "/temp*_input"):
            t = leer(f)
            if t and t.strip().isdigit():
                etiqueta = (leer(f.replace("_input", "_label"), "") or "").strip()
                temps[f"{nombre}:{etiqueta or os.path.basename(f)}"] = int(t) / 1000
    return {"sensores": temps, "max_c": max(temps.values()) if temps else None}


def disco():
    res = {}
    try:
        u = shutil.disk_usage("/")
        res.update(total_gb=round(u.total / 1e9, 1), libre_gb=round(u.free / 1e9, 1),
                   usado_pct=round(100 * u.used / u.total, 1))
    except OSError:
        pass
    mundo = os.path.join(CONFIG["server_dir"], "world")
    if os.path.isdir(mundo):
        res["mundo_mb"] = round(tam_carpeta(mundo) / 1e6, 1)
    return res


def red():
    ips = cmd("hostname", "-I")
    trafico = {}
    for linea in (leer("/proc/net/dev", "") or "").splitlines()[2:]:
        nombre, datos = linea.split(":", 1)
        nombre = nombre.strip()
        if nombre == "lo":
            continue
        v = datos.split()
        trafico[nombre] = {"recibido_mb": round(int(v[0]) / 1e6, 1), "enviado_mb": round(int(v[8]) / 1e6, 1)}
    return {"ips": ips.split() if ips else [], "interfaces": trafico, "puertos": puertos()}


def puertos():
    """Que puertos estan escuchando (sin sudo no se ve el proceso, pero si el puerto)."""
    tcp = cmd("ss", "-Htln") or ""
    udp = cmd("ss", "-Huln") or ""
    escucha = lambda salida, p: bool(re.search(rf":{p}\s", salida + " "))
    java, bedrock = puerto_java(), puerto_bedrock()
    return {f"{java}/tcp (Java)": escucha(tcp, java),
            # sin Geyser no entra nadie desde Bedrock: el 19132 seria el de otro servidor
            **({f"{bedrock}/udp (Bedrock)": escucha(udp, bedrock)} if bedrock else {}),
            "22/tcp (SSH)": escucha(tcp, 22)}


# ---------------------------------------------------------------- servicios
def servicios():
    res = {}
    for s in CONFIG["servicios"]:
        props = cmd("systemctl", "show", PERFIL.servicio if s == perfil.SERVICIO else s, "--no-pager", "--timestamp=unix", "-p",
                    "LoadState,ActiveState,SubState,UnitFileState,NRestarts,MemoryCurrent,ActiveEnterTimestamp,MainPID")
        if props is None:
            res[s] = {"estado": "systemctl no disponible"}
            continue
        p = dict(l.split("=", 1) for l in props.splitlines() if "=" in l)
        if s != perfil.SERVICIO and p.get("LoadState") == "not-found":      # playit y viaproxy: solo si la persona los instalo
            continue
        mem = p.get("MemoryCurrent", "")
        inicio = p.get("ActiveEnterTimestamp", "")
        res[s] = {
            "activo": p.get("ActiveState") == "active",
            "estado": f"{p.get('ActiveState', '?')} ({p.get('SubState', '?')})",
            "arranque_auto": p.get("UnitFileState") == "enabled",
            "reinicios": int(p.get("NRestarts") or 0),
            "memoria_mb": round(int(mem) / 1048576, 1) if mem.isdigit() else None,
            "desde": inicio or None,
            "activo_s": (int(time.time()) - int(inicio[1:])) if inicio.startswith("@") and inicio[1:].isdigit() else None,
            "pid": int(p.get("MainPID") or 0) or None,
        }
    return res


# ---------------------------------------------------------------- minecraft
def _varint(n):
    n &= 0xFFFFFFFF
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def _leer_varint(sock):
    n = 0
    for i in range(5):
        b = sock.recv(1)
        if not b:
            raise ConnectionError("conexión cerrada")
        n |= (b[0] & 0x7F) << (7 * i)
        if not b[0] & 0x80:
            return n
    raise ValueError("varint demasiado largo")


def _recibir(sock, n):
    datos = b""
    while len(datos) < n:
        parte = sock.recv(n - len(datos))
        if not parte:
            raise ConnectionError("conexión cerrada")
        datos += parte
    return datos


def _texto_motd(d):
    if isinstance(d, str):
        return d
    if isinstance(d, dict):
        return d.get("text", "") + "".join(_texto_motd(e) for e in d.get("extra", []))
    if isinstance(d, list):
        return "".join(_texto_motd(e) for e in d)
    return ""


def ping_minecraft(host=None, puerto=None, timeout=6, intentos=2, nombre=None):
    """Protocolo 'Server List Ping'. Se reintenta: en una CPU lenta el servidor puede tardar
    en contestar mientras guarda el mundo, y eso no significa que este apagado.
    nombre: la direccion que escribio la persona; hay servidores que solo contestan si la oyen."""
    host, puerto = host or CONFIG["host"], puerto or puerto_java()
    for i in range(intentos):
        try:
            s = _conectar(host, puerto, timeout)
        except OSError as e:
            r = {"en_linea": False, "error": str(e)}
            if host in DE_ESTA_PC:          # nadie escucha aqui: esta apagado, otro intento solo hace esperar
                return r
        else:
            r = _ping_una_vez(s, host, puerto, nombre)
        if r.get("en_linea") or i == intentos - 1:
            return r
        time.sleep(1)


DE_ESTA_PC = ("127.0.0.1", "localhost", "::1")
CONECTAR_AQUI_S = 0.5


def _conectar(host, puerto, timeout):
    """Solo para leer como esta. Windows insiste 2 s antes de decir que un puerto de esta PC esta cerrado. Conectar lo hace
    el sistema, no Minecraft: aunque el servidor este lento es inmediato. Para contestar si se le da su tiempo entero."""
    s = socket.create_connection((host, puerto), timeout=min(timeout, CONECTAR_AQUI_S) if host in DE_ESTA_PC else timeout)
    s.settimeout(timeout)
    return s


def _ping_una_vez(s, host, puerto, nombre=None):
    try:
        with s:
            h = (nombre or host).encode()
            handshake = b"\x00" + _varint(-1) + _varint(len(h)) + h + struct.pack(">H", puerto) + _varint(1)
            s.sendall(_varint(len(handshake)) + handshake)
            s.sendall(b"\x01\x00")                                  # status request
            _leer_varint(s)                                         # largo del paquete
            if _leer_varint(s) != 0:
                raise ValueError("respuesta inesperada")
            datos = json.loads(_recibir(s, _leer_varint(s)).decode("utf-8"))
            t0 = time.perf_counter()
            s.sendall(b"\x09\x01" + struct.pack(">q", 1))           # ping
            _leer_varint(s); _leer_varint(s); _recibir(s, 8)        # pong
            latencia = round((time.perf_counter() - t0) * 1000, 1)
    except (OSError, ValueError, ConnectionError, json.JSONDecodeError) as e:
        return {"en_linea": False, "error": str(e)}
    jug = datos.get("players", {})
    return {
        "en_linea": True,
        "version": datos.get("version", {}).get("name"),
        "protocolo": datos.get("version", {}).get("protocol"),
        "motd": re.sub("§.", "", _texto_motd(datos.get("description", ""))).strip(),      # sin los codigos de color
        "jugadores": jug.get("online", 0),
        "max_jugadores": jug.get("max", 0),
        "nombres": [p.get("name") for p in jug.get("sample", []) or []],
        "latencia_ms": latencia,
    }


RE_LAG = re.compile(r"Can't keep up!.*?Running (\d+)ms or (\d+) ticks behind")
RE_ENTRA = re.compile(r"\]: (\.?[\w]+) joined the game")
RE_SALE = re.compile(r"\]: (\.?[\w]+) left the game")
RE_HORA = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\]")


def analizar_log(texto):
    """Saca lag, errores y actividad de jugadores de latest.log."""
    lag, errores, avisos, entradas, salidas = [], [], 0, [], []
    for linea in texto.splitlines():
        m = RE_LAG.search(linea)
        if m:
            lag.append({"ms": int(m.group(1)), "ticks": int(m.group(2))})
        elif "/ERROR]" in linea or "ERROR]:" in linea:
            errores.append(linea.strip()[:200])
        elif "/WARN]" in linea:
            avisos += 1
        if (m := RE_ENTRA.search(linea)):
            entradas.append(m.group(1))
        if (m := RE_SALE.search(linea)):
            salidas.append(m.group(1))
    conectados = {}
    for n in entradas:
        conectados[n] = conectados.get(n, 0) + 1
    for n in salidas:
        conectados[n] = conectados.get(n, 0) - 1
    return {
        "cant_keep_up": len(lag),
        "peor_lag_ms": max((l["ms"] for l in lag), default=0),
        "ticks_perdidos": sum(l["ticks"] for l in lag),
        "errores": len(errores),
        "ultimos_errores": errores[-5:],
        "avisos": avisos,
        "entradas": len(entradas),
        "jugadores_vistos": sorted(set(entradas)),
        "conectados_segun_log": sorted(n for n, c in conectados.items() if c > 0),
    }


# quien quiso entrar sin estar en la lista blanca. Desde el principio de la linea: lo que alguien escribe en el chat no engana
RE_NO_LISTA = re.compile(
    r"\[(?:\S+ )?(\d\d):(\d\d):(\d\d)(?:\.\d+)?\] \[[^\]]*/(?:INFO|WARN)\](?: \[[^\]]*\])?: (?:Disconnecting )?"
    r"(?:(\.?\w{1,16})|[\w.$]*GameProfile\S*?\bname=(\.?\w{1,16})[,\]]\S*) \((?:/[^\s()]+|IP address withheld)\)(?: lost connection)?: You are not white-?listed\b", re.A)
MAX_QUIEREN = 20
RE_HORA = re.compile(r"\[(?:\S+ )?(\d\d):(\d\d):(\d\d)")
QUIEREN_S = 12 * 3600          # un intento mas viejo ya no se ensena


def quieren_entrar(texto, lista, ahora):
    """Los que el registro dice que no estan en la lista blanca, uno por persona y el ultimo primero."""
    dentro, vistos = {str(n).lower() for n in lista}, {}
    t = time.localtime(ahora)
    ya = despues = t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
    dias = 0
    for linea in reversed(texto.splitlines()):
        m = RE_HORA.match(linea)
        if not m:
            continue
        h, mi, s = (int(x) for x in m.groups())
        hora = h * 3600 + mi * 60 + s
        dias, despues = dias + (hora > despues + 60), hora          # el registro solo dice la hora: si hacia atras sube, es del dia anterior
        if dias > 1:
            break
        m = RE_NO_LISTA.match(linea)
        nombre = m and (m.group(4) or m.group(5))
        if not m or nombre.lower() in dentro or nombre.lower() in vistos:
            continue
        hace = max(0, dias * 86400 + ya - hora)
        if hace <= QUIEREN_S:
            vistos[nombre.lower()] = {"nombre": nombre, "hace_s": hace}
    return {"lista": list(vistos.values())[:MAX_QUIEREN], "total": len(vistos)}


def info_minecraft():
    d = CONFIG["server_dir"]
    res = {"carpeta": d, "existe": os.path.isdir(d)}
    if not res["existe"]:
        return res
    props = dict(re.findall(r"^([\w.-]+)=(.*)$", leer_srv("server.properties", "") or "", re.M))
    claves = ["level-name", "gamemode", "difficulty", "max-players", "view-distance",
              "simulation-distance", "online-mode", "white-list", "enable-rcon", "server-port"]
    res["propiedades"] = {k: props.get(k) for k in claves if k in props}
    usa = extras.que_usa(extras.tipo_servidor(d))
    mods = sorted(os.path.basename(f) for f in glob.glob(os.path.join(glob.escape(d), usa, "*.jar"))) if usa else []
    res["mods"] = mods
    log = leer_srv(os.path.join("logs", "latest.log"))
    if log is not None:
        res["log"] = analizar_log(log)
        tocado, ahora = os.path.getmtime(os.path.join(d, "logs", "latest.log")), time.time()
        res["log_modificado"] = datetime.fromtimestamp(tocado).isoformat(timespec="seconds")
        if props.get("white-list") == "true" and ahora - tocado < QUIEREN_S:
            res["quieren"] = quieren_entrar(log, _en_la_lista(), ahora)
        else:
            res["quieren"] = {"lista": [], "total": 0}
    res["estado"] = ping_minecraft()
    if res["estado"].get("version") == "Durmiendo" or _despertador_estado() == "durmiendo":
        # lo que responde en el puerto es el despertador de BlockDeck, no Minecraft
        res["estado"] = {"en_linea": False, "dormido": True, "jugadores": 0,
                         "max_jugadores": res["estado"].get("max_jugadores", 0), "nombres": []}
    return res


def _despertador_estado():
    """Estado del auto-apagado (despertador.py) o None si no se usa."""
    try:
        with open(os.path.join(PERFIL.datos, "despertador-estado.json"), encoding="utf-8") as f:
            return json.load(f).get("estado")
    except (OSError, ValueError, AttributeError):
        return None


def _ultimo_bueno():
    """Cuando fue el ultimo respaldo diario que salio bien: si nadie jugo no hace otro archivo, pero el que hay sigue al dia."""
    u = _estado_respaldos().get("ultimo")
    return u["hora"] if isinstance(u, dict) and u.get("bien") and isinstance(u.get("hora"), int) else 0


def _estado_respaldos():
    try:
        with open(os.path.join(PERFIL.datos, "respaldos.json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def respaldos():
    archivos = []
    for carpeta in CONFIG["respaldos"]:
        for patron in ("*.tar.gz", "*.zip", "*.tgz"):
            archivos += glob.glob(os.path.join(carpeta, patron))
    archivos = sorted(set(archivos), key=os.path.getmtime, reverse=True)
    if not archivos:
        return {"cantidad": 0, "ultimo": None, "dias_desde_ultimo": None}
    ultimo = archivos[0]
    edad = (time.time() - max(os.path.getmtime(ultimo), _ultimo_bueno())) / 86400
    return {"cantidad": len(archivos), "ultimo": ultimo,
            "tam_mb": round(os.path.getsize(ultimo) / 1e6, 1),
            "dias_desde_ultimo": round(edad, 1)}


def _salud_de_los_lugares():
    import lugares
    l = lugares.Lugares(PERFIL)
    return [(x["nivel"], x["titulo"]) for x in lugares.salud(l.todos(), l.estado())]


# ---------------------------------------------------------------- alertas
def alertas(r):
    a = []
    C = CONFIG
    dormido = r["minecraft"].get("estado", {}).get("dormido")
    for nombre, s in r["servicios"].items():
        if nombre == "minecraft" and dormido and s.get("activo") is False:
            a.append(("INFO", "Minecraft está dormido: se prende solo cuando alguien entra"))
            continue
        if s.get("activo") is False and s.get("arranque_auto") is False:
            a.append(("INFO", f"{nombre} está apagado a propósito"))
            continue
        if s.get("activo") is False:
            a.append(("CRITICO", f"{nombre} no está prendido: {s['estado']}"))
        if s.get("arranque_auto") is False:
            a.append(("AVISO", f"{nombre} no se prende solo al prender la PC (systemctl enable {nombre})"))
        if s.get("reinicios", 0) > 0:
            a.append(("AVISO", f"{nombre} se reinició {s['reinicios']} veces. Puede que se haya caído"))
    mc = r["minecraft"]
    if mc.get("existe") and not mc.get("estado", {}).get("en_linea") and not dormido:
        if r["servicios"].get("minecraft", {}).get("activo"):
            mc["estado"]["lento"] = True    # el proceso sigue vivo: solo tardo en contestar
            a.append(("AVISO", "Minecraft está prendido, pero tardó en contestar. Puede estar guardando o ir lento"))
        else:
            a.append(("CRITICO", "Minecraft no contesta. Reinicia el servidor."))
    total = r["memoria"]["total_mb"] or 1
    sis_pct = round(100 * r["procesos"]["sistema_rss_mb"] / total, 1)
    r["procesos"]["sistema_pct"] = sis_pct
    if r["memoria"]["swap_pct"] > C["max_swap_pct"]:
        a.append(("AVISO", f"Falta RAM: la memoria de reserva está al {r['memoria']['swap_pct']}%"))
    t = r["temperatura"]["max_c"]
    if t and t > C["max_temp_c"]:
        a.append(("CRITICO", f"La PC está muy caliente: {t} °C"))
    if r["disco"].get("usado_pct", 0) > C["max_disco_pct"]:
        a.append(("CRITICO", f"El disco está al {r['disco']['usado_pct']}%. Borra respaldos o mundos viejos"))
    carga1, nucleos = r["sistema"]["carga"][0], r["sistema"]["nucleos"] or 1
    if carga1 > nucleos:
        a.append(("AVISO", f"El procesador no da abasto (carga {carga1} para {nucleos} núcleos)"))
    log = mc.get("log", {})
    if log.get("errores"):
        a.append(("AVISO", f"Hay {log['errores']} problemas anotados en latest.log"))
    for puerto, ok in r["red"]["puertos"].items():
        if not ok and "SSH" not in puerto:
            a.append(("CRITICO", f"El puerto {puerto} no contesta"))
    rp = r["respaldos"]
    if rp["cantidad"] == 0:
        a.append(("AVISO", "No hay ningún respaldo del mundo"))
    elif rp["dias_desde_ultimo"] > C["max_dias_sin_respaldo"]:
        a.append(("AVISO", f"El último respaldo tiene {rp['dias_desde_ultimo']} días"))
    a += _salud_de_los_lugares()
    if r["sistema"]["modo_arranque"] == "graphical.target":
        a.append(("INFO", "El escritorio de Linux está prendido y gasta RAM"))
    return [{"nivel": n, "mensaje": m} for n, m in a]


# ---------------------------------------------------------------- informe
def recolectar():
    r = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "sistema": info_sistema(),
        "cpu": uso_cpu(),
        "memoria": memoria(),
        "procesos": procesos(),
        "temperatura": temperaturas(),
        "disco": disco(),
        "red": red(),
        "servicios": servicios(),
        "minecraft": info_minecraft(),
        "respaldos": respaldos(),
    }
    # Sumar el RSS de cada proceso cuenta varias veces la memoria compartida (sale inflado).
    # Mas exacto: RAM usada real - lo que usa Java.
    r["procesos"]["sistema_rss_mb"] = round(max(0, r["memoria"]["usada_mb"] - r["procesos"]["java_rss_mb"]), 1)
    r["alertas"] = alertas(r)
    nivel = {a["nivel"] for a in r["alertas"]}
    r["salud"] = "CRITICO" if "CRITICO" in nivel else "AVISO" if "AVISO" in nivel else "OK"
    return r


def imprimir(r):
    s, m, p, mc = r["sistema"], r["memoria"], r["procesos"], r["minecraft"]
    est = mc.get("estado", {})
    log = mc.get("log", {})
    L = []
    L.append(f"===== BlockDeck - {s['hostname']} - {r['fecha']} - SALUD: {r['salud']} =====")
    L.append(f"\n[SISTEMA] {s['os']} | kernel {s['kernel']} | encendida {s['uptime']} | arranque: {s['modo_arranque']}")
    L.append(f"  CPU: {s['cpu_modelo']} ({s['nucleos']} núcleos) | uso {r['cpu']['uso_pct']}% "
             f"| iowait {r['cpu']['iowait_pct']}% | carga {' '.join(map(str, s['carga']))}")
    L.append(f"  RAM: {m['usada_mb']}/{m['total_mb']} MB ({m['usada_pct']}%) | disponible {m['disponible_mb']} MB "
             f"| swap {m['swap_usada_mb']}/{m['swap_total_mb']} MB")
    L.append(f"  Reparto: Linux {p['sistema_rss_mb']} MB ({p.get('sistema_pct')}%) | Java {p['java_rss_mb']} MB "
             f"| {p['cantidad']} procesos")
    t = r["temperatura"]
    L.append(f"  Temperatura max: {t['max_c']} C" + (f" | {len(t['sensores'])} sensores" if t["sensores"] else ""))
    d = r["disco"]
    L.append(f"  Disco: {d.get('usado_pct')}% usado, {d.get('libre_gb')} GB libres | mundo {d.get('mundo_mb')} MB")
    L.append(f"  Red: {' '.join(r['red']['ips'])} | " +
             " | ".join(f"{k} {'OK' if v else 'NO'}" for k, v in r["red"]["puertos"].items()))

    L.append("\n[SERVICIOS]")
    for n, sv in r["servicios"].items():
        L.append(f"  {n:<10} {sv.get('estado'):<20} auto={'si' if sv.get('arranque_auto') else 'no'} "
                 f"reinicios={sv.get('reinicios')} mem={sv.get('memoria_mb')} MB")
    for j in p["java"]:
        L.append(f"  java[{j['es']}] pid {j['pid']}: {j['rss_mb']} MB (Xms {j['xms']}, Xmx {j['xmx']}), {j['hilos']} hilos")

    L.append("\n[MINECRAFT]")
    if est.get("en_linea"):
        L.append(f"  EN LINEA | {est['version']} | {est['jugadores']}/{est['max_jugadores']} jugadores "
                 f"{est['nombres'] or ''} | ping local {est['latencia_ms']} ms")
        L.append(f"  MOTD: {est['motd']}")
    else:
        L.append(f"  FUERA DE LINEA ({est.get('error', 'carpeta no encontrada')})")
    if mc.get("propiedades"):
        L.append("  " + ", ".join(f"{k}={v}" for k, v in mc["propiedades"].items()))
    if mc.get("mods") is not None:
        L.append(f"  Mods ({len(mc['mods'])}): {', '.join(mc['mods'])}")
    if log:
        L.append(f"  Log: {log['cant_keep_up']} lag | peor {log['peor_lag_ms']} ms "
                 f"| {log['errores']} errores | {log['avisos']} avisos | {log['entradas']} entradas")
        if log["jugadores_vistos"]:
            L.append(f"  Jugadores vistos hoy: {', '.join(log['jugadores_vistos'])}")
    rp = r["respaldos"]
    L.append(f"\n[RESPALDOS] {rp['cantidad']} encontrados | último: {rp['ultimo']} "
             f"({rp.get('dias_desde_ultimo')} días)")

    L.append("\n[TOP RAM]")
    L.append("  " + " | ".join(f"{x['nombre']} {x['rss_mb']}MB" for x in p["top"][:6]))

    L.append("\n[ALERTAS]")
    L += [f"  [{a['nivel']}] {a['mensaje']}" for a in r["alertas"]] or ["  Todo en orden"]
    print("\n".join(L))


# ---------------------------------------------------------------- historial
def registrar(r):
    os.makedirs(os.path.dirname(CONFIG["historial"]), exist_ok=True)
    muestra = {
        "fecha": r["fecha"],
        "cpu": r["cpu"]["uso_pct"],
        "ram_pct": r["memoria"]["usada_pct"],
        "ram_linux_mb": r["procesos"]["sistema_rss_mb"],
        "ram_java_mb": r["procesos"]["java_rss_mb"],
        "temp": r["temperatura"]["max_c"],
        "jugadores": r["minecraft"].get("estado", {}).get("jugadores"),
        "en_linea": r["minecraft"].get("estado", {}).get("en_linea"),
        "lag": r["minecraft"].get("log", {}).get("cant_keep_up"),
        "salud": r["salud"],
    }
    with open(CONFIG["historial"], "a", encoding="utf-8") as f:
        f.write(json.dumps(muestra) + "\n")
    return muestra


def tendencia(horas):
    desde = datetime.now() - timedelta(hours=horas)
    muestras = []
    for linea in (leer(CONFIG["historial"], "") or "").splitlines():
        try:
            m = json.loads(linea)
            if datetime.fromisoformat(m["fecha"]) >= desde:
                muestras.append(m)
        except (ValueError, KeyError):
            continue
    if not muestras:
        return {"muestras": 0}
    res = {"muestras": len(muestras), "horas": horas,
           "disponibilidad_pct": round(100 * sum(1 for m in muestras if m.get("en_linea")) / len(muestras), 1)}
    for k in ("cpu", "ram_pct", "ram_linux_mb", "ram_java_mb", "temp", "jugadores"):
        v = [m[k] for m in muestras if isinstance(m.get(k), (int, float))]
        if v:
            res[k] = {"min": min(v), "prom": round(sum(v) / len(v), 1), "max": max(v)}
    return res


# ---------------------------------------------------------------- jugadores (RCON + archivos del mundo)
class Rcon:
    """Cliente RCON minimo (consola remota de Minecraft)."""
    def __init__(self, puerto, clave, host="127.0.0.1", timeout=5, solo_leer=False):
        # una orden espera lo que haga falta: si "stop" llega justo cuando el servidor abre su consola, tiene que entrar.
        # Sin eso no se apaga solo y se acaba cerrando a la fuerza
        self.s = _conectar(host, puerto, timeout) if solo_leer else socket.create_connection((host, puerto), timeout=timeout)
        self._id = 0
        try:
            if self._pedir(3, clave) == -1:
                raise PermissionError("contraseña de la consola incorrecta")
        except BaseException:
            self.s.close()
            raise

    def _leer(self, n):
        b = b""
        while len(b) < n:
            parte = self.s.recv(n - len(b))
            if not parte:
                raise ConnectionError("la consola cerró la conexión")
            b += parte
        return b

    def _pedir(self, tipo, texto):
        self._id += 1
        cuerpo = struct.pack("<ii", self._id, tipo) + texto.encode("utf-8", "surrogateescape") + b"\x00\x00"
        self.s.sendall(struct.pack("<i", len(cuerpo)) + cuerpo)
        largo = struct.unpack("<i", self._leer(4))[0]
        datos = self._leer(largo)
        pid = struct.unpack("<i", datos[:4])[0]
        self.ultimo = datos[8:-2].decode("utf-8", "replace")
        return pid

    def cmd(self, texto):
        self._pedir(2, texto)
        todo = self.ultimo
        while len(self.ultimo) >= 4096:         # Minecraft parte las respuestas largas en trozos de ese tamano
            try:
                self.ultimo = self._leer(struct.unpack("<i", self._leer(4))[0])[8:-2].decode("utf-8", "replace")
            except socket.timeout:              # media justo eso: no habia otro
                break
            todo += self.ultimo
        return re.sub(r"§.", "", todo)   # quitar codigos de color

    def cerrar(self):
        self.s.close()


def _props_servidor():
    return dict(re.findall(r"^([\w.-]+)=(.*)$",
                           leer_srv("server.properties", "") or "", re.M))


def puerto_mc():
    return perfil.puerto(_props_servidor())


def puerto_java():
    """El puerto del juego de este servidor: el que puso la app, o el de su server.properties (nunca 25565 fijo)."""
    return CONFIG["puerto_java"] or puerto_mc()


def puerto_bedrock():
    """El puerto de Geyser de este servidor, o None si no lo tiene."""
    if CONFIG["puerto_bedrock"]:
        return CONFIG["puerto_bedrock"]
    try:
        import bedrock
        return bedrock.puerto_puesto(CONFIG["server_dir"])
    except Exception:              # un jar danado o sin bedrock.py: no se sabe, no se inventa
        return None


def conectar_rcon(solo_leer=False):
    p = _props_servidor()
    if p.get("enable-rcon") != "true" or not p.get("rcon.password"):
        raise RuntimeError("La consola (RCON) está apagada en server.properties")
    return Rcon(perfil.puerto_rcon(p), p["rcon.password"], solo_leer=solo_leer)


RE_NUM = r"(-?[\d.]+)[dfbsL]?"
MODOS = {0: "survival", 1: "creativo", 2: "aventura", 3: "espectador"}
DIMENSIONES = {"minecraft:overworld": "Mundo normal", "minecraft:the_nether": "Nether", "minecraft:the_end": "End"}


def _dato(rcon, jugador, ruta):
    """Lee un dato del jugador con /data get entity. Devuelve el texto despues de 'entity data:'."""
    r = rcon.cmd(f"data get entity {jugador} {ruta}")
    m = re.search(r"entity data:\s*(.*)$", r, re.S)
    return m.group(1).strip() if m else None


def _numero(texto):
    m = re.match(RE_NUM, texto or "")
    return float(m.group(1)) if m else None


def parse_list(texto):
    m = re.search(r"There are (\d+) of a max of (\d+) players online:?\s*(.*)", texto, re.S)
    if not m:
        return 0, 0, []
    nombres = [n.strip() for n in m.group(3).split(",") if n.strip()]
    return int(m.group(1)), int(m.group(2)), nombres


def parse_tick(texto):
    """/tick query -> milisegundos por tick (MSPT) y TPS."""
    prom = re.search(r"Average time per tick:\s*([\d.]+)\s*ms", texto)
    pct = dict(re.findall(r"P(\d+):\s*([\d.]+)\s*ms", texto))
    if not prom:
        return {}
    mspt = float(prom.group(1))
    return {"mspt": mspt, "tps": round(min(20.0, 1000 / mspt), 1) if mspt else 20.0,
            "p95_ms": float(pct["95"]) if "95" in pct else None,
            "congelado": "frozen" in texto.lower()}


def jugador_en_vivo(rcon, nombre):
    j = {"nombre": nombre, "bedrock": nombre.startswith(".")}
    pos = _dato(rcon, nombre, "Pos")
    if pos:
        nums = re.findall(RE_NUM, pos)
        if len(nums) >= 3:
            j["pos"] = [round(float(n)) for n in nums[:3]]
    dim = _dato(rcon, nombre, "Dimension")
    if dim:
        dim = dim.strip('"')
        j["dimension"] = DIMENSIONES.get(dim, dim)
    for clave, ruta in (("vida", "Health"), ("comida", "foodLevel"), ("nivel", "XpLevel"), ("modo", "playerGameType")):
        v = _numero(_dato(rcon, nombre, ruta))
        if v is not None:
            j[clave] = v
    if "modo" in j:
        j["modo"] = MODOS.get(int(j["modo"]), str(j["modo"]))
    return j


def _leer_json(nombre):
    try:
        return json.loads(leer_srv(nombre, "[]") or "[]")
    except ValueError:
        return []


def _en_la_lista():
    lista = _leer_json("whitelist.json")
    return [o.get("name") for o in lista if isinstance(o, dict)] if isinstance(lista, list) else []


def estadisticas_jugadores():
    """Estadisticas guardadas por Minecraft en world/stats/<uuid>.json."""
    mundo = os.path.join(CONFIG["server_dir"], _props_servidor().get("level-name", "world"))
    nombres = {}
    for archivo in ("ops.json", "whitelist.json", "usercache.json"):   # usercache olvida nombres viejos
        nombres.update({u.get("uuid"): u.get("name") for u in _leer_json(archivo) if u.get("uuid")})
    res = []
    for f in glob.glob(os.path.join(mundo, "stats", "*.json")):
        uuid = os.path.basename(f)[:-5]
        try:
            st = json.loads(leer_srv(f, "{}")).get("stats", {})
        except ValueError:
            continue
        c = st.get("minecraft:custom", {})
        dat = os.path.join(mundo, "playerdata", uuid + ".dat")
        caminado = sum(c.get(k, 0) for k in ("minecraft:walk_one_cm", "minecraft:sprint_one_cm",
                                              "minecraft:crouch_one_cm", "minecraft:swim_one_cm"))
        res.append({
            "nombre": nombres.get(uuid, uuid[:8]),
            "uuid": uuid,
            "horas_jugadas": round(c.get("minecraft:play_time", c.get("minecraft:play_one_minute", 0)) / 72000, 1),
            "muertes": c.get("minecraft:deaths", 0),
            "mobs_matados": c.get("minecraft:mob_kills", 0),
            "jugadores_matados": c.get("minecraft:player_kills", 0),
            "bloques_minados": sum(st.get("minecraft:mined", {}).values()),
            "km_caminados": round(caminado / 100000, 1),
            "ultima_vez": datetime.fromtimestamp(os.path.getmtime(dat)).isoformat(timespec="minutes")
                          if os.path.exists(dat) else None,
        })
    res.sort(key=lambda x: x["horas_jugadas"], reverse=True)
    return res


def info_jugadores():
    res = {"fecha": datetime.now().isoformat(timespec="seconds")}
    try:
        rcon = conectar_rcon(solo_leer=True)
    except Exception as e:
        res["rcon_error"] = str(e)
        rcon = None
    if rcon:
        try:
            n, maximo, nombres = parse_list(rcon.cmd("list"))
            res.update(en_linea=n, maximo=maximo)
            res["conectados"] = [jugador_en_vivo(rcon, x) for x in nombres]
            res["rendimiento"] = parse_tick(rcon.cmd("tick query"))
            dia = re.search(r"(\d+)", rcon.cmd("time query day") or "")
            hora = re.search(r"(\d+)", rcon.cmd("time query daytime") or "")
            if hora:
                t = int(hora.group(1))
                h, mnt = divmod(int((t / 1000 + 6) % 24 * 60), 60)    # 0 ticks = 6:00 am
                res["hora_juego"] = f"{h:02d}:{mnt:02d}" + (" (noche)" if 13000 <= t < 23000 else "")
            if dia:
                res["dia_juego"] = int(dia.group(1))
            m = re.search(r"difficulty is (\w+)", rcon.cmd("difficulty"))
            res["dificultad"] = m.group(1) if m else None
            m = re.search(r"\[(-?\d+)\]", rcon.cmd("seed"))
            res["semilla"] = m.group(1) if m else None
            m = re.search(r"([\d.]+) block", rcon.cmd("worldborder get"))
            res["borde_mundo"] = float(m.group(1)) if m else None
        except Exception as e:
            res["rcon_error"] = str(e)
        finally:
            rcon.cerrar()
    res["operadores"] = [o.get("name") for o in _leer_json("ops.json")]
    res["lista_blanca"] = _en_la_lista()
    res["baneados"] = [{"nombre": o.get("name"), "razon": o.get("reason")} for o in _leer_json("banned-players.json")]
    res["whitelist_activa"] = _props_servidor().get("white-list") == "true"
    res["estadisticas"] = estadisticas_jugadores()
    log = leer_srv(os.path.join("logs", "latest.log"), "") or ""
    res["actividad_hoy"] = [
        {"hora": m.group(1), "nombre": m.group(3), "evento": "entro" if m.group(4) == "joined" else "salio"}
        for m in re.finditer(r"^\[(\d{2}:\d{2}:\d{2})\] \[[^\]]+\]: ((\.?\w+)) (joined|left) the game", log, re.M)
    ][-30:]
    return res


def ejecutar_rcon(comando):
    rcon = conectar_rcon()
    try:
        return rcon.cmd(comando)
    finally:
        rcon.cerrar()


def imprimir_jugadores(j):
    L = [f"===== Jugadores - {j['fecha']} ====="]
    if j.get("rcon_error"):
        L.append(f"  (RCON: {j['rcon_error']})")
    r = j.get("rendimiento", {})
    L.append(f"  En línea: {j.get('en_linea', '?')}/{j.get('maximo', '?')} | TPS {r.get('tps', '?')} "
             f"({r.get('mspt', '?')} ms/tick) | día {j.get('dia_juego', '?')} {j.get('hora_juego', '')} "
             f"| dificultad {j.get('dificultad', '?')}")
    for c in j.get("conectados", []):
        L.append(f"  - {c['nombre']}{' (Bedrock)' if c['bedrock'] else ''}: vida {c.get('vida')}/20, "
                 f"comida {c.get('comida')}/20, nivel {c.get('nivel')}, {c.get('modo')}, "
                 f"{c.get('dimension')} {c.get('pos')}")
    L.append(f"  Operadores: {', '.join(j['operadores']) or '-'} | Baneados: {len(j['baneados'])} "
             f"| Lista blanca: {'activa' if j['whitelist_activa'] else 'apagada'}")
    L.append("\n  Ranking (horas jugadas):")
    for s in j["estadisticas"][:15]:
        L.append(f"   {s['nombre']:<17} {s['horas_jugadas']:>6} h  muertes {s['muertes']:<4} mobs {s['mobs_matados']:<5}"
                 f" bloques {s['bloques_minados']:<6} {s['km_caminados']} km  última vez {s['ultima_vez']}")
    print("\n".join(L))


# ---------------------------------------------------------------- administrador de tareas
CLK_TCK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
ESTADOS = {"R": "ejecutando", "S": "durmiendo", "D": "esperando disco", "Z": "zombie",
           "T": "en pausa", "t": "rastreado", "I": "inactivo", "X": "muerto"}


def _tiempos_nucleos():
    res = []
    for linea in (leer("/proc/stat", "") or "").splitlines():
        if re.match(r"cpu\d+ ", linea):
            v = [int(x) for x in linea.split()[1:]]
            res.append((sum(v), v[3] + (v[4] if len(v) > 4 else 0)))
    return res


def _muestra_procesos():
    """pid -> (jiffies de CPU, bytes leidos, bytes escritos)"""
    res = {}
    for d in glob.glob("/proc/[0-9]*"):
        st = leer(d + "/stat")
        if not st:
            continue
        f = st.rsplit(")", 1)[-1].split()
        try:
            j = int(f[11]) + int(f[12])
        except (IndexError, ValueError):
            continue
        io = dict(re.findall(r"^(\w+): (\d+)$", leer(d + "/io", "") or "", re.M))  # solo procesos propios
        res[int(d.split("/")[-1])] = (j, int(io.get("read_bytes", -1)), int(io.get("write_bytes", -1)))
    return res


def lista_procesos(intervalo=1.0):
    """Procesos con datos exactos medidos durante `intervalo` segundos.
    CPU%: 100% = toda la CPU (todos los nucleos), igual que el Administrador de tareas de Windows."""
    import pwd
    t0, n0, p0 = _tiempos_cpu(), _tiempos_nucleos(), _muestra_procesos()
    time.sleep(intervalo)
    t1, n1, p1 = _tiempos_cpu(), _tiempos_nucleos(), _muestra_procesos()
    total = (t1[0] - t0[0]) if t0 and t1 else 0
    seg = intervalo
    uptime = float((leer("/proc/uptime", "0") or "0").split()[0])
    mem = memoria()
    mem_total = mem["total_mb"] or 1
    usuarios, lista = {}, []
    hijos = {}
    for pid, (j, rb, wb) in p1.items():
        try:
            info = _info_proceso(pid, j, rb, wb, p0.get(pid), total, seg, uptime, mem_total, usuarios, pwd)
        except Exception:      # el proceso termino a mitad de la lectura, o datos raros: se ignora
            continue
        if info:
            hijos.setdefault(info["ppid"], []).append(pid)
            lista.append(info)
    for p in lista:
        p["hijos"] = len(hijos.get(p["pid"], []))
    lista.sort(key=lambda x: (x["cpu_pct"], x["ram_mb"]), reverse=True)
    nucleos = [round(100 * (1 - (b[1] - a[1]) / (b[0] - a[0])), 1) if b[0] > a[0] else 0
               for a, b in zip(n0, n1)]
    return {"fecha": datetime.now().isoformat(timespec="seconds"),
            "cpu_total_pct": round(100 * (1 - (t1[1] - t0[1]) / total), 1) if total else None,
            "nucleos": nucleos, "carga": [float(x) for x in (leer("/proc/loadavg", "0 0 0") or "0 0 0").split()[:3]],
            "memoria": mem, "procesos": lista,
            "total_hilos": sum(p["hilos"] for p in lista)}


def _info_proceso(pid, j, rb, wb, antes, total, seg, uptime, mem_total, usuarios, pwd):
        d = f"/proc/{pid}"
        st = leer(d + "/status")
        if not st:
            return None
        c = dict(re.findall(r"^(\w+):\s*(.*)$", st, re.M))
        uid = int(c.get("Uid", "0").split()[0])
        if uid not in usuarios:
            try:
                usuarios[uid] = pwd.getpwuid(uid).pw_name
            except KeyError:
                usuarios[uid] = str(uid)
        kb = lambda k: int((c.get(k) or "0 kB").split()[0])
        f = (leer(d + "/stat", "") or "").rsplit(")", 1)[-1].split()
        ppid = int(f[1]) if len(f) > 1 else 0
        inicio = (uptime - int(f[19]) / CLK_TCK) if len(f) > 19 else 0
        cmdline = (leer(d + "/cmdline", "") or "").replace("\0", " ").strip()
        pss = re.search(r"^Pss:\s+(\d+)", leer(d + "/smaps_rollup", "") or "", re.M)   # solo procesos propios
        try:
            fds = len(os.listdir(d + "/fd"))
        except OSError:
            fds = None
        cpu = round(100 * (j - antes[0]) / total, 2) if total and antes else 0.0
        lee = round((rb - antes[1]) / seg / 1024, 1) if antes and rb >= 0 and antes[1] >= 0 else None
        esc = round((wb - antes[2]) / seg / 1024, 1) if antes and wb >= 0 and antes[2] >= 0 else None
        rss = kb("VmRSS")
        return {
            "pid": pid, "ppid": ppid,
            "nombre": c.get("Name", "?"),
            "usuario": usuarios[uid],
            "estado": c.get("State", "?")[:1],
            "estado_txt": ESTADOS.get(c.get("State", "?")[:1], "?"),
            "cpu_pct": cpu,
            "cpu_tiempo_s": round(j / CLK_TCK, 1),
            "ram_mb": mb(rss),
            "ram_pct": round(100 * mb(rss) / mem_total, 2),
            "pss_mb": mb(int(pss.group(1))) if pss else None,
            "swap_mb": mb(kb("VmSwap")),
            "virtual_mb": mb(kb("VmSize")),
            "hilos": int(c.get("Threads", "0")),
            "nice": int(f[16]) if len(f) > 16 else 0,
            "lectura_kbs": lee, "escritura_kbs": esc,
            "archivos_abiertos": fds,
            "activo_s": round(inicio),
            "kernel": rss == 0 and not cmdline,
            "cmd": cmdline[:500] or f"[{c.get('Name', '?')}]",
        }


# ---------------------------------------------------------------- seguridad (sin sudo)
def _punto(id_, ok, titulo, detalle, arreglo=None):
    return {"id": id_, "ok": ok, "titulo": titulo, "detalle": detalle, "arreglo": arreglo}


def _respaldos_en_otro_disco():
    import lugares
    l = lugares.Lugares(PERFIL)
    copiados = l.estado()["lugares"]
    if any((copiados.get(x["id"]) or {}).get("copiado") for x in l.todos() if x["tipo"] != "carpeta"):
        return True
    usb = glob.glob(f"/media/{os.environ.get('USER', '')}/*/novamc-respaldos") + glob.glob("/mnt/*/novamc-respaldos")
    return any(glob.glob(os.path.join(glob.escape(d), "novamc-*.tar.gz")) for d in usb)


def revisar_servidor():
    """Lo que depende solo de los archivos del servidor: igual en Windows y en Linux."""
    r = []
    def chk(*a):
        r.append(_punto(*a))

    p = _props_servidor()
    chk("whitelist", p.get("white-list") == "true", "Lista blanca",
        "Solo entran los jugadores de la lista." if p.get("white-list") == "true"
        else "Cualquiera con la dirección puede entrar.", "whitelist")
    chk("online_mode", p.get("online-mode") == "true", "Cuentas oficiales",
        "Solo entran cuentas compradas de Minecraft." if p.get("online-mode") == "true"
        else "Cualquiera puede entrar con el nombre de otro jugador.", "online_mode")
    rc = p.get("rcon.password", "")
    chk("rcon", p.get("enable-rcon") != "true" or len(rc) >= 12, "Contraseña de la consola",
        "Es larga y difícil de adivinar." if len(rc) >= 12 else "Es muy corta." if rc else "La consola está apagada.", "rcon")
    ops = [o.get("name") for o in _leer_json("ops.json")]
    chk("operadores", len(ops) <= 3, "Operadores del juego",
        f"Pueden usar todos los comandos: {', '.join(ops)}." if ops else "Nadie puede usar comandos dentro del juego.", "operadores")
    rp = respaldos()
    dias = rp["dias_desde_ultimo"]
    chk("respaldos", rp["cantidad"] > 0 and (99 if dias is None else dias) <= 2, "Respaldos recientes",
        "No hay ningún respaldo." if not rp["cantidad"] else "El último es de hoy." if not dias or dias < 1 else f"El último es de hace {int(dias)} días.", "respaldos")
    fuera = _respaldos_en_otro_disco()
    chk("respaldo_usb", fuera, "Respaldos en otro disco", "Hay una copia fuera de este disco." if fuera
        else "Los respaldos están solo en este disco. Si se daña, se pierden. Agrega otro lugar en Respaldos.", "respaldo_usb")
    return r


def revisar_seguridad():
    """Revisiones de Linux que no necesitan permisos de administrador."""
    r = revisar_servidor()
    def chk(*a):
        r.append(_punto(*a))

    ssh_conf = "".join(leer(f, "") or "" for f in glob.glob("/etc/ssh/sshd_config.d/*.conf"))
    chk("ssh_ajustes", "PermitRootLogin no" in ssh_conf and "X11Forwarding no" in ssh_conf,
        "Entrada a distancia protegida", "Nadie puede entrar como administrador desde la red." if "PermitRootLogin no" in ssh_conf
        else "Alguien podría entrar como administrador desde la red.", "ssh_ajustes")
    auto = leer("/etc/apt/apt.conf.d/20auto-upgrades", "") or ""
    if shutil.which("apt-get"):
        chk("auto_updates", 'Unattended-Upgrade "1"' in auto, "Actualizaciones de seguridad automáticas",
        "Se instalan solas cada día." if 'Unattended-Upgrade "1"' in auto else "Hay que actualizar a mano.",
        "auto_updates")
    malos = []
    srv = CONFIG["server_dir"]
    for ruta in (os.path.join(srv, "server.properties"), os.path.join(HOME, ".config/playit_gg/playit.toml"),
                 os.path.join(HOME, "viaproxy/plugins/Geyser/key.pem"), os.path.join(srv, "config/floodgate/key.pem"),
                 os.path.join(srv, "plugins/floodgate/key.pem")):
        if os.path.exists(ruta) and os.stat(ruta).st_mode & 0o077:
            malos.append(os.path.relpath(ruta, PERFIL.casa if ruta.startswith(srv) else HOME))
    chk("permisos", not malos, "Archivos con contraseñas protegidos",
        "Solo tu usuario puede leerlos." if not malos else "Otros pueden leer: " + ", ".join(malos), "permisos")
    return r


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="BlockDeck Monitor")
    ap.add_argument("--json", action="store_true", help="salida en JSON")
    ap.add_argument("--watch", type=int, metavar="SEG", help="actualizar cada SEG segundos")
    ap.add_argument("--registrar", action="store_true", help="guardar muestra en el historial")
    ap.add_argument("--tendencia", type=float, metavar="HORAS", help="resumen del historial")
    ap.add_argument("--procesos", action="store_true", help="lista de procesos en JSON (administrador de tareas)")
    ap.add_argument("--jugadores", action="store_true", help="quien esta conectado, estadisticas y datos del mundo")
    ap.add_argument("--rcon", metavar="COMANDO", help="ejecutar un comando en la consola del servidor")
    ap.add_argument("--seguridad", action="store_true", help="revision de seguridad en JSON")
    ap.add_argument("--registros", action="store_true", help="final del registro e informe de caida, en JSON")
    ap.add_argument("--version", action="store_true", help="version del programa")
    a = ap.parse_args()

    if a.registros:
        print(json.dumps(registros())); return
    if not sys.platform.startswith("linux"):
        print("Este programa solo funciona en la PC del servidor, con Linux."); sys.exit(1)
    if a.version:
        print(VERSION); return
    if a.seguridad:
        print(json.dumps(revisar_seguridad(), ensure_ascii=False)); return
    if a.rcon:
        print(ejecutar_rcon(a.rcon)); return
    if a.jugadores:
        j = info_jugadores()
        print(json.dumps(j, ensure_ascii=False)) if a.json else imprimir_jugadores(j)
        return
    if a.procesos:
        print(json.dumps(lista_procesos(), ensure_ascii=False)); return
    if a.tendencia:
        print(json.dumps(tendencia(a.tendencia), indent=2, ensure_ascii=False)); return
    while True:
        r = recolectar()
        if a.registrar:
            registrar(r)
            if not a.watch:
                print(f"Muestra guardada en {CONFIG['historial']} (salud: {r['salud']})"); return
        if a.watch:
            print("\033[2J\033[H", end="")
        print(json.dumps(r, indent=2, ensure_ascii=False)) if a.json else imprimir(r)
        if not a.watch:
            sys.exit(2 if r["salud"] == "CRITICO" else 0)
        time.sleep(a.watch)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except KeyboardInterrupt:
        pass
