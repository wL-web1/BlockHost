#!/usr/bin/env python3
"""BlockHost - crea un servidor de Minecraft desde cero en Linux (Debian, Ubuntu, Linux Mint...).

Tipos: vanilla, paper, purpur, fabric, quilt, forge, neoforge.

Se ejecuta como root desde BlockHost:
  instalar_servidor.py USUARIO /ruta/opciones.json

Prueba en seco (sin root, sin apt ni systemctl; descarga a CARPETA y revisa las firmas):
  instalar_servidor.py --simular CARPETA /ruta/opciones.json

En Windows (la app corre el servidor en esta misma PC, sin Linux):
  instalar_servidor.py --windows /ruta/opciones.json
  Java se descarga de Adoptium a ~/BlockHost/java, el servidor queda en su carpeta (ver perfil.py)
  y en vez de un servicio se escribe ~/BlockHost/arranque.json (lo prende winsrv.py).

Con "reemplazar", el servidor de antes se aparta cuando ya se sabe que el nuevo se puede instalar; si algo falla despues,
vuelve a quedar como estaba (reemplazo.py). Si se fue la luz a mitad:  instalar_servidor.py USUARIO|--windows volver
Solo Java, para un servidor que se quedo sin el:  instalar_servidor.py --windows java 21

opciones.json: {"tipo": "paper", "version": "1.21.11", "loader": "", "motd": "...", "jugador": "Steve",
                "dificultad": "easy", "modo": "survival", "max_jugadores": 10, "ram_mb": 4096,
                "mods": ["fabric-api"], "eula": true, "reemplazar": false}

Escribe el avance en ~USUARIO/BlockHost/instalacion.json para que el panel lo muestre y, al terminar,
guarda {"servidor": {"tipo", "version", "loader"}} en ~USUARIO/BlockHost/config.json.
"""
import glob
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cambio_version  # noqa: E402
import internet  # noqa: E402
import modpack  # noqa: E402
import perfil  # noqa: E402
import respaldo_diario  # noqa: E402
import servidores  # noqa: E402
import traer  # noqa: E402
from reemplazo import Ocupado, Reemplazo, turno  # noqa: E402

TIPOS = ("vanilla", "paper", "purpur", "fabric", "quilt", "forge", "neoforge")
NOMBRES = {"vanilla": "Vanilla", "paper": "Paper", "purpur": "Purpur", "fabric": "Fabric", "quilt": "Quilt",
           "forge": "Forge", "neoforge": "NeoForge"}
PASOS = ["Revisar la PC", "Instalar Java", "Descargar el servidor", "Configurar el servidor",
         "Instalar mods", "Hacer que se prenda solo", "Prenderlo y crear el mundo", "Respaldos diarios"]
VERSION_OK = re.compile(r"^[0-9a-z][0-9a-z.\-_]{0,40}$")
LOADER_OK = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+\-_]{0,60}$")
MOJANG = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"

SIMULAR = len(sys.argv) > 1 and sys.argv[1] == "--simular"
WINDOWS = len(sys.argv) > 1 and sys.argv[1] == "--windows"
if SIMULAR:
    USUARIO, HOME, OPCIONES = "simulado", os.path.abspath(sys.argv[2]), sys.argv[3]
    PW = None
elif WINDOWS:
    import getpass
    USUARIO, HOME, OPCIONES = getpass.getuser(), os.path.expanduser("~"), sys.argv[2]
    PW = None
else:
    import pwd
    USUARIO = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        PW = pwd.getpwnam(USUARIO)
    except KeyError:
        print("BlockHost no puede usar ese nombre de usuario de Linux."); sys.exit(1)
    HOME, OPCIONES = PW.pw_dir, (sys.argv[2] if len(sys.argv) > 2 else "")
PERFIL = perfil.actual(HOME)          # el servidor que se crea: ya tiene que estar en la lista
DIR, NOVA = PERFIL.carpeta, PERFIL.datos
COMUN = perfil.comun(HOME)            # los programas de BlockHost y Java son de todos los servidores
ESTADO = os.path.join(NOVA, "instalacion.json")
LOG = os.path.join(NOVA, "instalacion.log")
SYSTEMD = os.path.join(HOME, "systemd-simulado") if SIMULAR else os.path.join(COMUN, "sin-systemd") if WINDOWS else "/etc/systemd/system"
SIN_VENTANA = 0x08000000 if WINDOWS else 0
if WINDOWS:
    PASOS = ["Revisar la PC", "Descargar Java", "Descargar el servidor", "Configurar el servidor",
             "Instalar mods", "Dejarlo listo para prender", "Prenderlo y crear el mundo", "Listo"]
PASO = [0]


# ---------------------------------------------------------------- utilidades
def log(t):
    if os.path.isfile(LOG) and os.path.getsize(LOG) > 1_000_000:       # que no crezca sin fin
        os.replace(LOG, LOG + ".anterior")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + t + "\n")
    if SIMULAR:
        print(t, flush=True)


def de_usuario(ruta):
    if PW is None:
        return
    try:
        os.chown(ruta, PW.pw_uid, PW.pw_gid)
    except OSError:
        pass


EXTRA = {}          # lo que va en todos los avisos: {"cambio": True} si es el servidor de siempre con otra version


def estado(paso, texto, **extra):
    PASO[0] = paso
    d = {"paso": paso, "total": len(PASOS), "pasos": PASOS, "texto": texto, "hora": time.time(), **EXTRA, **extra}
    tmp = ESTADO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
        f.flush()
        os.fsync(f.fileno())
    de_usuario(tmp)
    os.replace(tmp, ESTADO)
    log(f"[{paso}/{len(PASOS)}] {texto}")


def reemplazo():
    return Reemplazo(DIR, NOVA, SYSTEMD, WINDOWS, correr, log, PERFIL.servicio)


def fallar(paso, texto):
    r = reemplazo()
    if r.a_medias():
        estado(paso, "Dejando tu servidor como estaba...")
        try:
            r.volver()
            texto += "\nTu servidor de antes quedó como estaba."
        except Exception as e:
            log(f"no se pudo volver al servidor de antes: {e}")
            texto += "\nNo se pudo dejar tu servidor como estaba. Abre BlockHost otra vez para que lo intente de nuevo."
    estado(paso, texto, fin=True, ok=False, error=texto)
    sys.exit(1)


def correr(cmd, como_usuario=False, timeout=1800, **kw):
    if como_usuario and not SIMULAR and not WINDOWS:
        cmd = ["sudo", "-u", USUARIO, "-H"] + cmd
    if WINDOWS:
        kw.setdefault("creationflags", SIN_VENTANA)
    log("$ " + " ".join(cmd))
    if SIMULAR:
        log("  (simulado: no se ejecuta)")
        return 0, ""
    try:
        p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, **kw)
    except (OSError, subprocess.TimeoutExpired) as e:
        log(str(e))
        return 1, str(e)
    salida = (p.stdout + p.stderr).strip()
    if salida:
        log(salida[-3000:])
    return p.returncode, salida


def abrir(url, timeout):
    return internet.abrir(url, timeout=timeout)


def leer(url, timeout=60):
    with abrir(url, timeout) as r:
        return r.read()


def leer_json(url, timeout=60):
    return json.loads(leer(url, timeout))


def sin_version(paso, tipo, version, e):
    log(f"{tipo} {version}: {type(e).__name__}: {e}")
    fallar(paso, internet.motivo(e, f"{tipo} no tiene Minecraft {version}. Elige otra versión."))


def bajar(url, destino, sha1=None, sha256=None, md5=None, paso=3):
    """Descarga a un archivo revisando la firma. Si no coincide, lo borra y se detiene."""
    if not url.startswith("https://"):
        fallar(paso, "Esa descarga no es segura. No se instaló nada.")
    algos = [(n, str(v).strip().lower(), hashlib.new(n)) for n, v in (("sha1", sha1), ("sha256", sha256), ("md5", md5)) if v]
    if not algos:                         # nunca se instala algo que no se puede comprobar
        fallar(paso, f"No hay cómo comprobar {os.path.basename(destino)}. No se instaló nada.")
    tmp = destino + ".parcial"
    try:
        with abrir(url, 120) as r, open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 16)
                if not b:
                    break
                f.write(b)
                for _, _, h in algos:
                    h.update(b)
    except Exception as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        log(f"{os.path.basename(destino)}: {type(e).__name__}: {e}")
        fallar(paso, internet.motivo(e, "La descarga se cortó. Prueba otra vez."))
    for nombre, esperado, h in algos:
        if h.hexdigest() != esperado:
            os.remove(tmp)
            fallar(paso, f"La firma ({nombre}) de {os.path.basename(destino)} no coincide. No se instaló nada. Prueba otra vez.")
    os.replace(tmp, destino)
    de_usuario(destino)
    log(f"descargado {os.path.basename(destino)} ({os.path.getsize(destino) // 1024} KB), firma "
        + ", ".join(n for n, _, _ in algos) + " correcta")
    return destino


def tupla(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:5])


# ---------------------------------------------------------------- Java
def java_mayor(ruta):
    try:
        p = subprocess.run([ruta, "-version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return 0
    m = re.search(r'version "(\d+)(?:\.(\d+))?', p.stdout + p.stderr)
    if not m:
        return 0
    n = int(m.group(1))
    return int(m.group(2) or 0) if n == 1 else n      # "1.8.0_402" -> 8


def buscar_java(n):
    candidatos = [f"/opt/novamc-java-{n}/bin/java"] + sorted(glob.glob("/usr/lib/jvm/*/bin/java")) + [shutil.which("java") or ""]
    for c in candidatos:
        if c and os.path.isfile(c) and java_mayor(c) == n:
            return os.path.realpath(c)
    return None


def adoptium(n):
    import platform
    import tarfile
    arq = {"x86_64": "x64", "amd64": "x64", "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine().lower())
    if not arq:
        fallar(2, f"No hay Java {n} para este procesador ({platform.machine()}).")
    try:
        a = leer_json(f"https://api.adoptium.net/v3/assets/latest/{n}/hotspot?architecture={arq}&image_type=jre"
                      f"&os={'windows' if WINDOWS else 'linux'}&vendor=eclipse")
        paquete = a[0]["binary"]["package"]
    except Exception as e:
        log(f"Adoptium: {type(e).__name__}: {e}")
        fallar(2, internet.motivo(e, f"No encontré Java {n} para esta PC. Prueba otra vez."))
    if SIMULAR:
        log(f"(simulado) se descargaria Java {n} de Adoptium: {paquete['link']} sha256 {paquete['checksum']}")
        return f"/opt/novamc-java-{n}/bin/java"
    if WINDOWS:
        return _java_windows(n, paquete)
    tmp = f"/tmp/novamc-java-{n}.tar.gz"
    bajar(paquete["link"], tmp, sha256=paquete["checksum"], paso=2)
    destino = f"/opt/novamc-java-{n}"
    shutil.rmtree(destino, ignore_errors=True)
    os.makedirs(destino)
    with tarfile.open(tmp) as t:
        if hasattr(tarfile, "data_filter"):          # Python 3.12+ (y parches de 3.8-3.11): filtro seguro
            t.extractall(destino, filter="data")
        else:
            malo = lambda r: r.startswith("/") or ".." in r.split("/")
            t.extractall(destino, members=[m for m in t.getmembers() if not malo(m.name)
                                           and not m.islnk() and not (m.issym() and malo(m.linkname))])
    os.remove(tmp)
    sub = next((os.path.join(destino, d) for d in os.listdir(destino) if os.path.isfile(os.path.join(destino, d, "bin", "java"))), None)
    if not sub:
        fallar(2, "Java se descargó incompleto. Prueba otra vez.")
    for d in os.listdir(sub):
        shutil.move(os.path.join(sub, d), destino)
    os.rmdir(sub)
    return os.path.join(destino, "bin", "java")


JAVA_MOJANG = "https://launchermeta.mojang.com/v1/products/java-runtime/2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json"


def _java_mojang(n):
    """Java oficial que usa el launcher de Minecraft (servidores de Mojang: rapidos y con firma sha1 por archivo)."""
    from concurrent.futures import ThreadPoolExecutor
    import platform
    plat = "windows-arm64" if platform.machine().lower() in ("arm64", "aarch64") else "windows-x64"
    todos = leer_json(JAVA_MOJANG).get(plat, {})
    elegido = None
    for comp, entradas in todos.items():
        for e in entradas or []:
            nombre = str(e.get("version", {}).get("name", ""))
            mayor = 8 if nombre.startswith("8u") else int(re.match(r"\d+", nombre).group()) if re.match(r"\d+", nombre) else 0
            if mayor == n and comp.startswith(("java-runtime", "jre-")):
                elegido = e
                break
        if elegido:
            break
    if not elegido:
        raise RuntimeError(f"Mojang no publica Java {n} para {plat}")
    m = elegido["manifest"]
    raw = leer(m["url"])
    if hashlib.sha1(raw).hexdigest() != m["sha1"]:
        fallar(2, "La lista de Java de Mojang llegó dañada. Prueba otra vez.")
    archivos = json.loads(raw)["files"]
    destino = os.path.join(COMUN, "java", str(n))
    tmp = destino + ".parcial"
    shutil.rmtree(tmp, ignore_errors=True)
    raiz = os.path.realpath(tmp)
    trabajo = []
    for ruta, info in archivos.items():
        final = os.path.realpath(os.path.join(tmp, ruta))
        if not final.startswith(raiz + os.sep):
            fallar(2, "La lista de Java tiene archivos raros. No se instaló nada.")
        if info.get("type") == "directory":
            os.makedirs(final, exist_ok=True)
        elif info.get("type") == "file":
            trabajo.append((final, info["downloads"]["raw"]))
    hechos = [0]

    def uno(t):
        final, d = t
        os.makedirs(os.path.dirname(final), exist_ok=True)
        datos = leer(d["url"], 120)
        if hashlib.sha1(datos).hexdigest() != d["sha1"]:
            raise RuntimeError("firma incorrecta en " + os.path.basename(final))
        with open(final, "wb") as f:
            f.write(datos)
        hechos[0] += 1
        if hechos[0] % 40 == 0:
            estado(2, f"Descargando Java {n} ({hechos[0]} de {len(trabajo)} archivos)...")

    with ThreadPoolExecutor(12) as ex:
        list(ex.map(uno, trabajo))
    java = os.path.join(tmp, "bin", "java.exe")
    if not os.path.isfile(java):
        raise RuntimeError("Java se descargó incompleto. Prueba otra vez.")
    shutil.rmtree(destino, ignore_errors=True)
    os.replace(tmp, destino)
    log(f"Java {n} de Mojang ({elegido['version']['name']}): {len(trabajo)} archivos, firmas sha1 correctas")
    return os.path.join(destino, "bin", "java.exe")


def _java_windows(n, paquete):
    """Descarga el .zip de Java para Windows y lo deja en ~/BlockHost/java/N."""
    import zipfile
    destino = os.path.join(COMUN, "java", str(n))
    tmp = os.path.join(COMUN, f"java-{n}.zip")
    bajar(paquete["link"], tmp, sha256=paquete["checksum"], paso=2)
    shutil.rmtree(destino, ignore_errors=True)
    os.makedirs(destino)
    raiz = os.path.realpath(destino)
    with zipfile.ZipFile(tmp) as z:
        for m in z.infolist():                       # que nada se salga de la carpeta
            final = os.path.realpath(os.path.join(destino, m.filename))
            if not (final == raiz or final.startswith(raiz + os.sep)):
                fallar(2, "El Java descargado tiene archivos raros. No se instaló nada.")
        z.extractall(destino)
    os.remove(tmp)
    sub = next((os.path.join(destino, d) for d in os.listdir(destino) if os.path.isfile(os.path.join(destino, d, "bin", "java.exe"))), None)
    if not sub:
        fallar(2, "Java se descargó incompleto. Prueba otra vez.")
    for d in os.listdir(sub):
        shutil.move(os.path.join(sub, d), destino)
    os.rmdir(sub)
    return os.path.join(destino, "bin", "java.exe")


def _java_del_sistema(n):
    """En Debian y parecidos el sistema lo trae y lo mantiene al dia. En los demas Linux se baja aparte."""
    if not shutil.which("apt-get"):
        return False
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}
    correr(["apt-get", "update"], env=env)
    c, _ = correr(["apt-get", "install", "-y", f"openjdk-{n}-jre-headless"], env=env)
    return c == 0 and bool(buscar_java(n))


def preparar_java(n):
    """Devuelve la ruta de un Java de version n (la que pide Mojang). Lo instala si hace falta."""
    if n == 16:          # Java 16 ya no se publica; Minecraft 1.17 funciona con 17
        n = 17
    if WINDOWS:
        propio = os.path.join(COMUN, "java", str(n), "bin", "java.exe")
        if os.path.isfile(propio):
            log(f"Java {n} ya estaba descargado: {propio}")
            return propio, n
        estado(2, f"Descargando Java {n}...")
        try:
            return _java_mojang(n), n
        except SystemExit:
            raise
        except Exception as e:          # si Mojang no lo tiene o falla, se prueba Adoptium
            log(f"Java de Mojang no disponible ({e}); se usa Adoptium")
            estado(2, f"Descargando Java {n} (Eclipse Temurin)...")
            return adoptium(n), n
    ya = None if SIMULAR else buscar_java(n)
    if ya:
        log(f"Java {n} ya esta instalado: {ya}")
        return ya, n
    estado(2, f"Instalando Java {n} (puede tardar unos minutos)...")
    if SIMULAR:
        adoptium(n)       # en la prueba solo se comprueba que Adoptium tiene ese Java (no se descarga)
        return f"/usr/lib/jvm/java-{n}-openjdk/bin/java", n
    if _java_del_sistema(n):
        return buscar_java(n), n
    estado(2, f"Descargando Java {n} de Adoptium (Eclipse Temurin)...")
    return adoptium(n), n


def java_de_mojang(version):
    """(majorVersion, info de la version) segun el JSON oficial de Mojang."""
    manif = leer_json(MOJANG)
    info = next((v for v in manif["versions"] if v["id"] == version), None)
    if not info:
        return None, None
    d = leer_json(info["url"])       # su sha1 se revisa al bajar el server.jar (descargar_vanilla)
    return int(d.get("javaVersion", {}).get("majorVersion") or 8), {"url": info["url"], "sha1": info.get("sha1")}


def java_por_numero(version):
    """Si Mojang no conoce el nombre (p. ej. un build de Paper), se deduce por el numero."""
    t = tupla(version)
    if not t:
        return 21
    if t[0] >= 26:
        return 25
    if t[:2] >= (1, 20) and t >= (1, 20, 5):
        return 21
    if t >= (1, 18):
        return 17
    if t >= (1, 17):
        return 16
    return 8


# ---------------------------------------------------------------- descargar cada tipo
def descargar_vanilla(version, info):
    """server.jar oficial de Mojang, con su sha1."""
    raw = leer(info["url"])
    if info.get("sha1") and hashlib.sha1(raw).hexdigest() != info["sha1"]:
        fallar(3, "La lista de versiones de Mojang llegó dañada. Prueba otra vez.")
    srv = json.loads(raw).get("downloads", {}).get("server")
    if not srv:
        fallar(3, f"Mojang no tiene servidor para Minecraft {version}.")
    bajar(srv["url"], os.path.join(DIR, "server.jar"), sha1=srv["sha1"])
    return ["-jar", "server.jar", "nogui"], ""


def descargar_paper(version, build):
    base = f"https://fill.papermc.io/v3/projects/paper/versions/{version}/builds"
    try:
        builds = leer_json(base)
    except Exception as e:
        sin_version(3, "Paper", version, e)
    if build:
        b = next((x for x in builds if str(x.get("id")) == str(build)), None)
    else:
        b = next((x for x in builds if x.get("channel") == "STABLE"), builds[0] if builds else None)
    if not b:
        fallar(3, f"No encontré la compilación {build} de Paper {version}.")
    d = b["downloads"]["server:default"]
    bajar(d["url"], os.path.join(DIR, "server.jar"), sha256=d["checksums"]["sha256"])
    return ["-jar", "server.jar", "nogui"], str(b["id"])


def descargar_purpur(version, build):
    try:
        b = leer_json(f"https://api.purpurmc.org/v2/purpur/{version}/{build or 'latest'}")
    except Exception as e:
        sin_version(3, "Purpur", version, e)
    n = str(b.get("build", ""))
    if not n.isdigit() or b.get("result") != "SUCCESS":
        fallar(3, "Esa compilación de Purpur no es válida.")
    bajar(f"https://api.purpurmc.org/v2/purpur/{version}/{n}/download", os.path.join(DIR, "server.jar"), md5=b.get("md5"))
    return ["-jar", "server.jar", "nogui"], n


def descargar_fabric(version, loader, info, java):
    try:
        if not loader:
            ls = leer_json(f"https://meta.fabricmc.net/v2/versions/loader/{version}")
            loader = next((x["loader"]["version"] for x in ls if x["loader"].get("stable")), ls[0]["loader"]["version"])
        inst = next(i for i in leer_json("https://meta.fabricmc.net/v2/versions/installer") if i.get("stable"))["version"]
        url = f"https://maven.fabricmc.net/net/fabricmc/fabric-installer/{inst}/fabric-installer-{inst}.jar"
        sha256 = leer(url + ".sha256").decode().strip().split()[0]
    except Exception as e:
        sin_version(3, "Fabric", version, e)
    if not (LOADER_OK.match(loader) and re.fullmatch(r"[\d.]+", inst) and re.fullmatch(r"[0-9a-f]{64}", sha256)):
        fallar(3, "Fabric contestó algo raro. Prueba otra vez.")
    # el lanzador usa server.jar de la misma carpeta: se baja de Mojang con su firma
    descargar_vanilla(version, info)
    # con el instalador (y no con el .jar ya armado de meta.fabricmc.net) porque es lo que Fabric publica con su huella
    jar = bajar(url, os.path.join(DIR, ".fabric-installer.jar"), sha256=sha256)
    estado(3, f"Instalando Fabric Loader {loader} para Minecraft {version}...")
    c, s = correr([java, "-jar", jar, "server", "-mcversion", version, "-loader", loader, "-dir", DIR], como_usuario=True, cwd=DIR)
    os.remove(jar)
    if not SIMULAR and (c != 0 or not os.path.isfile(os.path.join(DIR, "fabric-server-launch.jar"))):
        fallar(3, "No se pudo instalar Fabric: " + s[-300:])
    return ["-jar", "fabric-server-launch.jar", "nogui"], loader


def descargar_quilt(version, loader, java):
    try:
        if not loader:
            ls = [x["loader"]["version"] for x in leer_json(f"https://meta.quiltmc.org/v3/versions/loader/{version}")]
            ls.sort(key=tupla, reverse=True)
            loader = next((v for v in ls if "-" not in v), ls[0])
        inst = leer_json("https://meta.quiltmc.org/v3/versions/installer")[0]
    except Exception as e:
        sin_version(3, "Quilt", version, e)
    if not LOADER_OK.match(loader) or not inst["url"].startswith("https://maven.quiltmc.org/"):
        fallar(3, "Quilt contestó algo raro. Prueba otra vez.")
    jar = bajar(inst["url"], os.path.join(DIR, ".quilt-installer.jar"), sha256=inst.get("hashes", {}).get("sha256"))
    estado(3, f"Instalando Quilt Loader {loader} para Minecraft {version}...")
    c, s = correr([java, "-jar", jar, "install", "server", version, loader, "--download-server", f"--install-dir={DIR}"],
                  como_usuario=True, cwd=DIR)
    os.remove(jar)
    lanzador = "quilt-server-launch.jar"
    if not SIMULAR:
        hallados = sorted(glob.glob(os.path.join(DIR, "quilt-server-launch*.jar")))
        if c != 0 or not hallados:
            fallar(3, "El instalador de Quilt falló: " + s[-300:])
        lanzador = os.path.basename(hallados[0])
    return ["-jar", lanzador, "nogui"], loader


def descargar_forge(tipo, version, loader, java):
    try:
        if tipo == "forge":
            if not loader:
                p = leer_json("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")["promos"]
                loader = p.get(f"{version}-recommended") or p.get(f"{version}-latest")
            completo = f"{version}-{loader}"
            url = f"https://maven.minecraftforge.net/net/minecraftforge/forge/{completo}/forge-{completo}-installer.jar"
            carpeta_lib = f"libraries/net/minecraftforge/forge/{completo}"
        else:
            if not loader:
                todas = leer_json("https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge")["versions"]
                de_esta = sorted([v for v in todas if mc_de_neoforge(v) == version], key=tupla, reverse=True)
                loader = next((v for v in de_esta if "beta" not in v), de_esta[0] if de_esta else None)
            completo = loader
            url = f"https://maven.neoforged.net/releases/net/neoforged/neoforge/{loader}/neoforge-{loader}-installer.jar"
            carpeta_lib = f"libraries/net/neoforged/neoforge/{loader}"
        if not (loader and LOADER_OK.match(loader)):
            raise ValueError("sin versión")
        sha1 = leer(url + ".sha1").decode().strip().split()[0]
    except Exception as e:
        sin_version(3, NOMBRES[tipo], version, e)
    if not re.fullmatch(r"[0-9a-f]{40}", sha1):
        fallar(3, f"Firma de {NOMBRES[tipo]} no válida.")
    jar = bajar(url, os.path.join(DIR, ".installer.jar"), sha1=sha1)
    estado(3, f"Instalando {NOMBRES[tipo]} {loader} (descarga muchas librerías, tarda unos minutos)...")
    c, s = correr([java, "-jar", jar, "--installServer", DIR], como_usuario=True, cwd=DIR, timeout=2400)
    os.remove(jar)
    for basura in ("installer.jar.log", ".installer.jar.log"):
        if os.path.isfile(os.path.join(DIR, basura)):
            os.replace(os.path.join(DIR, basura), os.path.join(NOVA, "instalacion-" + tipo + ".log"))
    args_txt = carpeta_lib + ("/win_args.txt" if WINDOWS else "/unix_args.txt")
    if SIMULAR:
        return ["@user_jvm_args.txt", "@" + args_txt, "nogui"], loader
    if c != 0:
        fallar(3, f"El instalador de {NOMBRES[tipo]} falló: " + s[-300:])
    if os.path.isfile(os.path.join(DIR, args_txt)):                  # Forge 1.17+ y NeoForge
        extra = ["@user_jvm_args.txt"] if os.path.isfile(os.path.join(DIR, "user_jvm_args.txt")) else []
        return extra + ["@" + args_txt, "nogui"], loader
    viejos = [j for j in glob.glob(os.path.join(DIR, "forge-*.jar")) if "installer" not in j]    # Forge 1.16 y anteriores
    if viejos:
        return ["-jar", os.path.basename(sorted(viejos)[-1]), "nogui"], loader
    fallar(3, f"El instalador de {NOMBRES[tipo]} terminó, pero no encontré cómo prender el servidor.")


def mc_de_neoforge(v):
    """21.1.77 -> 1.21.1 ; 21.0.5 -> 1.21 ; 26.1.2.130 -> 26.1.2 ; 26.4.0.3-beta -> 26.4"""
    p = v.split("-")[0].split(".")
    if not all(x.isdigit() for x in p) or len(p) < 3:
        return None
    if int(p[0]) >= 26:
        return f"{p[0]}.{p[1]}" + (f".{p[2]}" if p[2] != "0" else "")
    return f"1.{p[0]}" + (f".{p[1]}" if p[1] != "0" else "")


# ---------------------------------------------------------------- pasos
def uuid_de(nombre):
    """UUID de una cuenta de Minecraft Java (para la lista blanca y administradores)."""
    try:
        d = leer_json(f"https://api.mojang.com/users/profiles/minecraft/{nombre}", 20)
        u = d["id"]
        return f"{u[:8]}-{u[8:12]}-{u[12:16]}-{u[16:20]}-{u[20:]}", d.get("name", nombre)
    except Exception:
        return None, nombre


def todo_del_usuario(ruta):
    if PW is None:
        return
    for raiz, dirs, archivos in os.walk(ruta):
        for n in dirs + archivos:
            try:
                os.lchown(os.path.join(raiz, n), PW.pw_uid, PW.pw_gid)
            except OSError:
                pass
    de_usuario(ruta)


def _ram_total_windows():
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = M()
    m.dwLength = ctypes.sizeof(M)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullTotalPhys // 1048576


def ram_mb(pedida):
    if WINDOWS:          # Windows y sus programas necesitan mas: se deja la mitad para ellos
        total = _ram_total_windows()
        rec = max(1024, min(4096, (total // 2 - servidores.ram_de_otros(PERFIL.id, HOME)) // 256 * 256))
        try:
            v = int(pedida or 0) or rec
        except (TypeError, ValueError):
            v = rec
        return max(512, min(v, total - 2048 if total > 4096 else total // 2))
    try:
        sys.path.insert(0, COMUN)
        from memoria import recomendado, ram_total, swap_total
        total = ram_total()
        rec = recomendado(total, servidores.ram_de_otros(PERFIL.id, HOME), swap_total())[0]
    except Exception:
        total, rec = 0, 2048
    try:
        v = int(pedida or 0)
    except (TypeError, ValueError):
        v = 0
    if v <= 0:
        v = rec
    tope = total - 400 if total else 65536
    return max(512, min(v, tope))


def _script(nombre, *args):
    """Comando para correr otro script de BlockHost (en Windows dentro del .exe: BlockHost.exe --script)."""
    if WINDOWS:
        if getattr(sys, "frozen", False):
            return [sys.executable, "--script", nombre, *args]
        return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), nombre), *args]
    return ["python3", os.path.join(COMUN, nombre), *args]


def _arranque_windows(java, xms, xmx, arranque, tipo, version, loader):
    """En Windows no hay servicio: la app prende el servidor con estos datos."""
    import winsrv
    winsrv._guardar_json(winsrv.ARRANQUE, {"java": java, "xms": xms, "xmx": xmx, "args": arranque, "tipo": tipo, "version": version, "loader": loader})
    winsrv.quitar_freno()
    winsrv.prender()


# el puerto se abre antes de terminar de crear el mundo: se espera el "Done (", o esto si el registro no lo dice
PUERTO_SIN_DONE_S = 150


def _listo(puerto_abierto, done, abierto_desde):
    """-> (ya prendio, desde cuando esta abierto el puerto)"""
    if not puerto_abierto:
        return False, None
    abierto_desde = abierto_desde or time.time()
    return done or time.time() - abierto_desde > PUERTO_SIN_DONE_S, abierto_desde


def _esperar_windows():
    import winsrv
    desde = None
    for _ in range(180):
        time.sleep(5)
        listo, desde = _listo(winsrv.puerto_abierto(), winsrv.termino_de_prender(), desde)
        if listo:
            return True
        if not winsrv.proceso():
            break
    try:
        with open(winsrv.CONSOLA, encoding="utf-8", errors="replace") as f:
            fin = f.read()[-1200:]
    except OSError:
        fin = ""
    fallar(7, "El servidor no prendió. Últimas líneas:\n" + fin)


def _dijo_done():
    try:
        with open(os.path.join(DIR, "logs", "latest.log"), encoding="utf-8", errors="replace") as f:
            return "Done (" in f.read()
    except OSError:
        return False


def traer_modpack(m):
    """Deja el .mrpack en BlockHost/modpack.mrpack y dice que trae. El de Modrinth se baja con su huella; el de la persona ya esta ahi."""
    ruta = os.path.join(NOVA, "modpack.mrpack")
    if m.get("archivo") is True:
        return ruta, modpack.leer(ruta)
    import extras
    v = extras.pedir(f"/version/{m['version']}")
    f = next((f for f in v.get("files") or [] if f.get("primary")), (v.get("files") or [{}])[0])
    if not str(f.get("url", "")).startswith("https://cdn.modrinth.com/"):
        raise ValueError("Ese modpack no es válido. Elige otro de la lista.")
    datos = internet.leer(f["url"], timeout=120)
    if hashlib.sha512(datos).hexdigest() != (f.get("hashes") or {}).get("sha512"):
        raise ValueError("El modpack llegó dañado y no se instaló. Prueba otra vez.")
    with open(ruta, "wb") as s:
        s.write(datos)
    return ruta, modpack.leer(ruta)


def abrir_modpack(m):
    """El modpack que pidio la persona. Si algo falla, termina con una frase."""
    estado(1, "Bajando el modpack...")
    try:
        ruta, pack = traer_modpack(m)
    except (ValueError, OSError) as e:
        log(f"modpack: {type(e).__name__}: {e}")
        fallar(1, _frase(e, "No se pudo traer el modpack. Prueba otra vez."))
    if not VERSION_OK.match(pack["minecraft"]) or not LOADER_OK.match(pack["loader"]):
        fallar(1, "Ese modpack no dice bien para qué versión es. Elige otro.")
    return ruta, pack


def poner_modpack(ruta, pack):
    """Pone los mods y la configuracion. -> los nombres de los que no se pusieron"""
    estado(5, f"Instalando los mods de {pack['nombre']}...")
    try:
        r = modpack.poner(ruta, DIR, lambda n, de: n % 5 == 0 and estado(5, f"Instalando mods: {n} de {de}..."))
    except (ValueError, OSError) as e:
        log(f"modpack: {type(e).__name__}: {e}")
        fallar(5, _frase(e, "No se pudo instalar el modpack. Prueba otra vez."))
    log(f"modpack: {r['puestos']} mods puestos; {r['solo_jugador']} son solo para quien juega; sin poner: {r['omitidos']}")
    todo_del_usuario(DIR)
    return [os.path.basename(x) for x in r["omitidos"]]


def donde_traer(t):
    """Lo que eligio la persona: su carpeta o su .zip en esta PC, o el .zip que mando BlockHost."""
    ruta = str(t.get("ruta") or "") or os.path.join(NOVA, "traer.zip")
    if not os.path.exists(ruta):
        fallar(1, "Ya no está lo que elegiste para traer. Elígelo otra vez.")
    return ruta


def poner_traido(ruta, tipo, version, confio):
    """Copia sus mundos, mods, configuracion y listas. -> lo que dice traer.poner()"""
    estado(4, "Copiando lo que ya tenías...")
    try:
        r = traer.poner(ruta, DIR, tipo, version, confio, lambda pct: pct % 5 == 0 and estado(4, f"Copiando lo que ya tenías: {pct}%..."))
    except (ValueError, OSError) as e:
        log(f"traer: {type(e).__name__}: {e}")
        fallar(4, _frase(e, "No se pudo copiar lo que ya tenías. Prueba otra vez."))
    log(f"traido: {r['clase']}, mundo {r['mundo']}; apagados por no estar en Modrinth: {r['apartados']}")
    return r


def anotar_jugador(archivo, entrada):
    """Agrega al jugador sin quitar a los que ya estaban en la lista."""
    ruta = os.path.join(DIR, archivo)
    try:
        with open(ruta, encoding="utf-8") as f:
            lista = [x for x in json.load(f) if isinstance(x, dict) and x.get("uuid") != entrada["uuid"]]
    except (OSError, ValueError, TypeError):
        lista = []
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump([*lista, entrada], f, indent=2)


def _frase(e, si_no):
    """Lo que dice el error si esta escrito para la persona; si no, la frase de siempre."""
    return str(e) if type(e) in (ValueError, internet.SinInternet) else si_no


def guardar_config(tipo, version, loader, pack=None):
    ruta = os.path.join(NOVA, "config.json")
    try:
        with open(ruta, encoding="utf-8") as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict):
            cfg = {}
    except (OSError, ValueError):
        cfg = {}
    cfg["servidor"] = {"tipo": tipo, "version": version, "loader": loader, "instalado": time.strftime("%Y-%m-%d %H:%M"), **({"modpack": pack} if pack else {})}
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    de_usuario(tmp)
    os.replace(tmp, ruta)


def configurar_nuevo(op, tipo, version, jugador, pack):
    """La licencia, los ajustes y quien entra en un servidor nuevo. -> (puerto, lo que se trajo de otro o None)"""
    traigo, traido = op.get("traer"), None
    with open(os.path.join(DIR, "eula.txt"), "w") as f:      # solo llega aqui si el usuario marco la casilla
        f.write("# Aceptada por el usuario en BlockHost: https://aka.ms/MinecraftEULA\neula=true\n")
    with open(os.path.join(DIR, ".novamc-version"), "w") as f:
        f.write(version + "\n")
    motd = re.sub(r"[\r\n\\]", "", str(op.get("motd") or "Mi servidor de Minecraft"))[:59]
    try:
        maximo = max(1, min(int(op.get("max_jugadores") or 10), 100))
    except (TypeError, ValueError):
        maximo = 10
    if traigo:
        traido = poner_traido(donde_traer(traigo), tipo, version, traigo.get("confio") is True)
    puerto, puerto_rcon = perfil.puertos_para(PERFIL.id, HOME)
    props = {
        "motd": motd, "difficulty": op.get("dificultad") if op.get("dificultad") in ("peaceful", "easy", "normal", "hard") else "easy",
        "gamemode": op.get("modo") if op.get("modo") in ("survival", "creative", "adventure") else "survival",
        "max-players": str(maximo),
        "white-list": "true", "enforce-whitelist": "true", "spawn-protection": "0", "view-distance": "8",
        "simulation-distance": "6", "server-port": str(puerto), "enable-rcon": "true", "rcon.port": str(puerto_rcon), "rcon.password": secrets.token_urlsafe(24),
        "rcon.ip": "127.0.0.1",          # solo Paper y Purpur lo leen; en los demas lo corta rcon_local.py
        "broadcast-rcon-to-ops": "false", "level-name": "world", "online-mode": "true", "sync-chunk-writes": "false",
    }
    if pack:
        props.update(pack["ajustes"])          # como se juega (tipo de mundo, volar...); nunca puertos ni claves
    if traido:
        suyos = traido["ajustes"]
        if motd != traido["nombre"]:           # la persona le cambio el nombre
            suyos = {k: v for k, v in suyos.items() if k != "motd"}
        props.update({**suyos, "level-name": traido["mundo"]})
    if os.environ.get("BLOCKHOST_PRUEBA_LOCAL") == "1":      # pruebas: solo escucha en esta PC (sin aviso del firewall)
        props["server-ip"] = "127.0.0.1"
    escribir_privado(os.path.join(DIR, "server.properties"), "# Creado por BlockHost\n" + "".join(f"{k}={traer.escapar(v)}\n" for k, v in props.items()))
    if jugador:
        u, nombre = uuid_de(jugador)
        if u:
            for archivo, entrada in (("whitelist.json", {"uuid": u, "name": nombre}),
                                     ("ops.json", {"uuid": u, "name": nombre, "level": 4, "bypassesPlayerLimit": True})):
                anotar_jugador(archivo, entrada)
        else:
            log(f"No se encontro la cuenta {jugador}; se agrega despues desde el panel.")
    return puerto, traido


def escribir_privado(ruta, texto, codificacion="ascii"):
    """Un archivo con claves (la de la consola): solo su dueno lo puede leer desde que nace, ni un momento con los permisos de siempre."""
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding=codificacion) as f:
        if hasattr(os, "fchmod"):
            os.fchmod(f.fileno(), 0o600)          # si ya existia con otros permisos
        f.write(texto)
    if not hasattr(os, "fchmod"):
        os.chmod(ruta, 0o600)


def cambiar_de_version(antes, tipo, version):
    """Todo lo de la persona pasa a la version nueva: mundo, ajustes, listas y permisos. -> su puerto"""
    estado(4, "Copiando tu mundo...")
    cambio_version.copiar(antes, DIR, tipo, lambda pct: pct % 5 == 0 and estado(4, f"Copiando tu mundo: {pct}%..."))
    with open(os.path.join(DIR, ".novamc-version"), "w") as f:
        f.write(version + "\n")
    return perfil.puerto(perfil.leer_props(DIR))


def preparar_cambio(tipo, version):
    """Antes de apagar nada: que se pueda, que quepa y que pasa con cada mod."""
    estado(1, "Revisando tus mods y plugins...")
    try:
        return cambio_version.preparar(DIR, tipo, version)
    except (ValueError, OSError) as e:
        log(f"cambio de version: {type(e).__name__}: {e}")
        fallar(1, _frase(e, "No se pudo revisar tu servidor. Prueba otra vez."))


def _ram_de_antes():
    """La RAM que ya tenia Minecraft; 0 si no se sabe."""
    ruta = os.path.join(NOVA, "arranque.json") if WINDOWS else os.path.join(SYSTEMD, PERFIL.servicio + ".service")
    try:
        with open(ruta, encoding="utf-8") as f:
            texto = f.read()
        return int(json.loads(texto)["xmx"]) if WINDOWS else int(re.search(r"-Xmx(\d+)M", texto).group(1))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 0


def main():
    with open(OPCIONES, encoding="utf-8") as f:
        op = json.load(f)
    if not SIMULAR:
        os.remove(OPCIONES)
    tipo = op.get("tipo") or "fabric"
    version = op.get("version") or ""
    loader = op.get("loader") or ""
    if tipo not in TIPOS:
        fallar(1, "Elige qué tipo de servidor quieres.")
    if not VERSION_OK.match(version):
        fallar(1, "Esa versión no es válida. Elige otra de la lista.")
    if loader and not LOADER_OK.match(loader):
        fallar(1, "Esa versión no es válida. Elige otra de la lista.")
    cambiar = op.get("cambiar") is True          # el mismo servidor, con otra version o de otro tipo
    if cambiar:
        EXTRA["cambio"] = True
    elif op.get("eula") is not True:
        fallar(1, "Acepta la licencia de Minecraft (EULA) para seguir.")
    jugador = op.get("jugador") or ""
    if jugador and not re.fullmatch(r"[A-Za-z0-9_]{3,16}", jugador):
        fallar(1, "Ese nombre de jugador no es válido. Revisa cómo se escribe.")
    mods = [m for m in op.get("mods", []) if re.fullmatch(r"[a-z0-9\-]{2,40}", m)][:20] if tipo == "fabric" else []

    # 1. revisar
    estado(1, "Revisando la PC...")
    reemplazo().volver()          # si el intento anterior se corto, primero se arregla
    if not SIMULAR and not WINDOWS:
        if not shutil.which("systemctl"):
            fallar(1, "Esta PC no usa systemd y no puedo crear el servidor en ella.")
    traigo = op.get("traer") if isinstance(op.get("traer"), dict) else None
    if traigo:
        donde_traer(traigo)
    pack, mrpack = None, op.get("modpack")
    if isinstance(mrpack, dict):          # el modpack manda: dice el tipo, la version y el cargador
        ruta_pack, pack = abrir_modpack(mrpack)
        tipo, version, loader, mods = pack["tipo"], pack["minecraft"], pack["loader"], []
    hay_carpeta = os.path.isdir(DIR) and bool(os.listdir(DIR))
    hay_servicio = os.path.isfile(os.path.join(SYSTEMD, PERFIL.servicio + ".service"))
    anterior = ""
    if hay_carpeta or hay_servicio:
        if op.get("reemplazar") is not True:
            fallar(1, f"Ya hay un servidor en {DIR}. No se tocó nada.")
    libre = shutil.disk_usage(HOME).free // (1024 ** 3)
    if libre < 3:
        fallar(1, f"Hay muy poco espacio libre ({libre} GB). Se necesitan al menos 3 GB.")

    ram = op.get("ram_mb")
    if cambiar:
        cambio, ram = preparar_cambio(tipo, version), _ram_de_antes()
    else:
        cambio = None

    # 2. java (la version la dice Mojang: javaVersion.majorVersion)
    estado(2, f"Viendo qué Java necesita Minecraft {version}...")
    try:
        java_n, info = java_de_mojang(version)
    except Exception as e:
        log(f"Mojang: {type(e).__name__}: {e}")
        fallar(2, internet.motivo(e))
    if java_n is None:
        if tipo == "vanilla" or tipo == "fabric":
            fallar(2, f"Minecraft {version} no existe.")
        java_n = java_por_numero(version)
    if tipo == "paper":
        try:
            minimo = leer_json(f"https://fill.papermc.io/v3/projects/paper/versions/{version}")["version"]["java"]["version"]["minimum"]
            java_n = max(java_n, int(minimo))
        except Exception:
            pass
    log(f"Java necesario: {java_n}")
    java, java_n = preparar_java(java_n)

    if hay_carpeta or hay_servicio:          # hasta aqui el de antes siguio prendido
        estado(3, "Guardando el servidor anterior...")
        anterior = reemplazo().apartar()

    # 3. descargar
    estado(3, f"Descargando {NOMBRES[tipo]} para Minecraft {version}...")
    os.makedirs(DIR, exist_ok=True)
    de_usuario(DIR)
    if tipo == "vanilla":
        arranque, loader = descargar_vanilla(version, info)
    elif tipo == "paper":
        arranque, loader = descargar_paper(version, loader)
    elif tipo == "purpur":
        arranque, loader = descargar_purpur(version, loader)
    elif tipo == "fabric":
        arranque, loader = descargar_fabric(version, loader, info, java)
    elif tipo == "quilt":
        arranque, loader = descargar_quilt(version, loader, java)
    else:
        arranque, loader = descargar_forge(tipo, version, loader, java)

    # 4. configurar
    estado(4, "Configurando el servidor...")
    if cambio:
        puerto, traido = cambiar_de_version(anterior, tipo, version), None
    else:
        puerto, traido = configurar_nuevo(op, tipo, version, jugador, pack)
    todo_del_usuario(DIR)
    guardar_config(tipo, version, loader, {"nombre": pack["nombre"], "version": pack["version"], "slug": mrpack.get("slug") or ""} if pack else None)

    # 5. mods (solo Fabric: los demas tipos empiezan sin mods)
    instalados, fallidos = [], []
    if pack:
        fallidos = poner_modpack(ruta_pack, pack)
    elif traido and traido["clase"] == "servidor":
        estado(5, "Tus mods ya están puestos.")
        fallidos = traido["apartados"]
    elif cambio:
        estado(5, "Poniendo tus mods y plugins para esa versión...")
        try:
            fallidos = cambio_version.poner_mods(DIR, tipo, *cambio, lambda n, de: estado(5, f"Instalando mods: {n} de {de}..."))
        except (ValueError, OSError) as e:
            log(f"mods: {type(e).__name__}: {e}")
            fallar(5, _frase(e, "No se pudieron cambiar tus mods. Prueba otra vez."))
        todo_del_usuario(DIR)
    elif not mods:
        estado(5, "Sin mods por ahora (los puedes agregar después).")
    for i, m in enumerate(mods, 1):
        estado(5, f"Instalando mods ({i} de {len(mods)}): {m}...")
        c, _ = correr(_script("instalar_mod.py", m), como_usuario=True, timeout=600)
        (instalados if c == 0 else fallidos).append(m)

    # 6. servicio (ExecStart lleva "java ... -Xmx": asi lo entiende Ajustes > Memoria RAM)
    xmx = ram_mb(ram)
    xms = max(512, xmx // 2 // 256 * 256)
    if WINDOWS:
        estado(6, "Dejándolo listo para prender...")
        estado(7, "Minecraft está creando el mundo. Puede tardar unos minutos...")
        _arranque_windows(java, xms, xmx, arranque, tipo, version, loader)
        _esperar_windows()
        reemplazo().terminar()
        _borrar_traido(op)
        return _terminar(tipo, version, loader, java_n, xmx, instalados, fallidos, anterior, jugador)
    estado(6, "Haciendo que el servidor se prenda solo...")
    os.makedirs(SYSTEMD, exist_ok=True)
    with open(os.path.join(SYSTEMD, PERFIL.servicio + ".service"), "w") as f:
        f.write(f"""[Unit]
Description=Servidor de Minecraft {NOMBRES[tipo]} {version} (BlockHost)
After=network-online.target
Wants=network-online.target
# freno: si se cae 4 veces en 5 minutos se queda apagado (BlockHost avisa y explica por que)
StartLimitIntervalSec=300
StartLimitBurst=4

[Service]
User={USUARIO}
WorkingDirectory={DIR}
ExecStart={java} -Xms{xms}M -Xmx{xmx}M {" ".join(arranque)}
Restart=on-failure
RestartSec=20
SuccessExitStatus=0 1 143
TimeoutStopSec=90
Nice=-2
# encerrado: aunque un mod fuera malicioso no puede usar sudo ni tocar nada fuera de la carpeta del servidor
NoNewPrivileges=yes
RestrictSUIDSGID=yes
CapabilityBoundingSet=
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths={DIR}
InaccessiblePaths=-{HOME}/.ssh -{HOME}/.config -{HOME}/respaldos -{PERFIL.respaldos} -{HOME}/.gnupg
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
LockPersonality=yes
RestrictRealtime=yes

[Install]
WantedBy=multi-user.target
""")
    try:                                # la consola interna, solo desde esta PC
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import rcon_local
        if not rcon_local.proteger(DIR, PERFIL.servicio, systemd=SYSTEMD, correr=lambda o: correr(o)[0]):
            log("sin iptables: la consola interna (RCON) queda visible en la red")
    except Exception as e:
        log(f"no se pudo proteger la consola interna: {e}")
    correr(["systemctl", "daemon-reload"])
    correr(["systemctl", "enable", "--now", PERFIL.servicio])

    # 7. primer arranque
    estado(7, "Minecraft está creando el mundo. En PCs lentas tarda hasta 10 minutos...")
    if not SIMULAR:
        listo, desde = False, None
        for _ in range(180):
            time.sleep(5)
            with socket.socket() as s:
                s.settimeout(2)
                listo, desde = _listo(s.connect_ex(("127.0.0.1", puerto)) == 0, _dijo_done(), desde)
            if listo:
                break
            if subprocess.run(["systemctl", "is-failed", "--quiet", PERFIL.servicio]).returncode == 0:
                break
        if not listo:
            _, j = correr(["journalctl", "-u", PERFIL.servicio, "-n", "25", "--no-pager", "-o", "cat"])
            fallar(7, "El servidor no prendió. Últimas líneas:\n" + j[-1200:])
    reemplazo().terminar()

    # 8. respaldos
    if not respaldo_diario.programado(SYSTEMD, PERFIL.servicio):          # si ya estaba, se queda con la hora que eligio la persona
        estado(8, "Programando un respaldo diario a las 4:00...")
        error = respaldo_diario.poner(USUARIO, HOME, respaldo_diario.HORA_NORMAL, SYSTEMD, lambda *a: correr(["systemctl", *a])[0], PERFIL.servicio)
        if error:
            log(error)

    _borrar_traido(op)
    _terminar(tipo, version, loader, java_n, xmx, instalados, fallidos, anterior, jugador)


def _borrar_traido(op):
    """El .zip que se mando para traerlo ya no hace falta. Lo que la persona tenia en su carpeta no se toca."""
    t = op.get("traer")
    if isinstance(t, dict) and t.get("borrar") is True:
        try:
            os.remove(donde_traer(t))
        except OSError as e:
            log(f"no se borro la copia de lo traido: {e}")


def _terminar(tipo, version, loader, java_n, xmx, instalados, fallidos, anterior, jugador):
    ip = ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 80))
            ip = s.getsockname()[0]
    except OSError:
        pass
    estado(len(PASOS), "Servidor instalado y prendido." if not SIMULAR else "Simulación terminada.", fin=True, ok=True,
           tipo=tipo, version=version, loader=loader, java=java_n, ram_mb=xmx, mods=instalados, mods_fallidos=fallidos,
           ip=ip, puerto=perfil.puerto(perfil.leer_props(DIR)), anterior=anterior, jugador_agregado=bool(jugador and os.path.isfile(os.path.join(DIR, "ops.json"))))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    os.makedirs(NOVA, exist_ok=True)
    if OPCIONES == "volver":
        try:
            print("Tu servidor de antes quedó como estaba." if reemplazo().volver() else "No había nada a medias.")
        except Ocupado as e:
            sys.exit(str(e))
        sys.exit(0)
    if WINDOWS and OPCIONES == "java":
        estado = lambda _, texto, **extra: log(texto)          # no se esta creando un servidor: el progreso va solo al registro
        preparar_java(int(sys.argv[3]))
        sys.exit(0)
    try:
        with turno(NOVA):
            main()
    except SystemExit:
        raise
    except Ocupado as e:          # el que ya esta instalando escribe el progreso: aqui no se toca
        sys.exit(str(e))
    except Exception as e:
        log(f"{type(e).__name__}: {e}")
        fallar(PASO[0], internet.motivo(e, "Algo salió mal y no se terminó de instalar. Prueba otra vez."))
