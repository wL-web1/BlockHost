#!/usr/bin/env python3
"""
El Java que BlockHost baja en Windows para los servidores: ~/BlockHost/java/N, uno por version y compartido entre todos.
En Linux se usa el del sistema (instalar_servidor.py). Nunca se toca el Java de la persona, ni PATH, ni JAVA_HOME.

  N/.blockhost.json   ficha: {"java", "version", "de", "archivos": {ruta: [bytes, sha256]}}. Con ella se sabe si esta entero
  N.nuevo             uno a medio bajar: solo pasa a ser N cuando se comprobo entero y arranca
  N.viejo             el de antes, mientras se cambia por el nuevo

Java 8 es el de Adoptium: el que Mojang publica para Windows es el 8u51, de 2015. Los demas son los de Mojang.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import internet  # noqa: E402
import perfil  # noqa: E402

MOJANG = "https://launchermeta.mojang.com/v1/products/java-runtime/2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json"
ADOPTIUM = "https://api.adoptium.net/v3/assets/latest/{n}/hotspot?architecture={arq}&image_type=jre&os=windows&vendor=eclipse"
FICHA = ".blockhost.json"
MAXIMO = 400_000_000          # ningun Java pesa tanto: una descarga sin fin no llena la memoria
A_LA_VEZ = 12
INTENTOS, PAUSA_S = 20, 0.5          # el antivirus puede tener abierto un archivo recien bajado
WINDOWS = os.name == "nt"
SIN_VENTANA = 0x08000000 if WINDOWS else 0


class NoSePudo(Exception):
    """str() es lo que lee la persona."""


class _NoSirve(Exception):
    """Esa descarga no vale y se prueba con la otra. Solo sale en el registro."""


def numero(n):
    return 17 if n == 16 else n          # Java 16 ya no se publica; Minecraft 1.17 funciona con 17


def _carpeta(n):
    return os.path.join(perfil.comun(), "java", str(n))


def ruta(n):
    return os.path.join(_carpeta(n), "bin", "java.exe")


def de_blockhost(java):
    """Que version es ese java.exe si lo bajo BlockHost; None si es de la persona."""
    m = re.search(r"[\\/](\d{1,3})[\\/]bin[\\/]java\.exe$", java or "", re.I)
    return int(m.group(1)) if m and os.path.normcase(os.path.normpath(java)) == os.path.normcase(os.path.normpath(ruta(int(m.group(1))))) else None


def version_de(java):
    """Que Java es, preguntandoselo. 0 si no arranca."""
    try:
        p = subprocess.run([java, "-version"], capture_output=True, encoding="utf-8", errors="replace", timeout=30, stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    except (OSError, subprocess.SubprocessError):
        return 0
    m = re.search(r'version "(\d+)(?:\.(\d+))?', p.stdout + p.stderr)
    if not m:
        return 0
    return int(m.group(2) or 0) if m.group(1) == "1" else int(m.group(1))      # "1.8.0_402" -> 8


def _dentro(base, relativa):
    """La ruta de ese archivo, o None si se sale de la carpeta. Sin preguntarle al disco: con descargas en paralelo, Windows
    contesta distinto por una carpeta que se esta creando. Aqui no hay enlaces: solo se escriben archivos, en una carpeta nueva."""
    raiz = os.path.abspath(base)
    final = os.path.abspath(os.path.join(raiz, relativa))
    return final if final.startswith(raiz + os.sep) else None


def _sha256(archivo):
    h = hashlib.sha256()
    with open(archivo, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _leer_ficha(carpeta):
    """{ruta: (bytes, sha256)} o None si no hay o no se entiende."""
    try:
        with open(os.path.join(carpeta, FICHA), encoding="utf-8") as f:
            archivos = json.load(f)["archivos"]
        r = {k: (int(v[0]), str(v[1])) for k, v in archivos.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None
    return r if r and all(_dentro(carpeta, k) for k in r) else None


def _entero(carpeta, a_fondo):
    ficha = _leer_ficha(carpeta)
    if ficha is None:          # de un BlockHost de antes: no hay con que compararlo
        return not a_fondo
    try:
        return all(os.path.getsize(_dentro(carpeta, k)) == tam and (not a_fondo or _sha256(_dentro(carpeta, k)) == firma) for k, (tam, firma) in ficha.items())
    except OSError:
        return False


def revisar(n, a_fondo=False):
    """None si sirve, "falta" o "danado". `a_fondo` compara cada archivo entero, no solo su tamano."""
    if not os.path.isfile(ruta(n)):
        return "falta"
    return None if _entero(_carpeta(n), a_fondo) and version_de(ruta(n)) == n else "danado"


def en_uso(n):
    """True si algun servidor esta corriendo con ese Java."""
    try:
        import psutil
    except ImportError:
        return False          # al cambiar la carpeta de nombre, Windows tampoco deja
    base = os.path.normcase(os.path.realpath(_carpeta(n))) + os.sep
    for p in psutil.process_iter(["exe"]):
        if os.path.normcase(p.info["exe"] or "").startswith(base):
            return True
    return False


# ------------------------------------------------------------------ bajarlo
def _escribir(base, relativa, datos):
    final = _dentro(base, relativa)
    if final is None:
        raise _NoSirve("ruta-fuera", relativa[:80])
    os.makedirs(os.path.dirname(final), exist_ok=True)
    with open(final, "wb") as f:
        f.write(datos)
    return [len(datos), hashlib.sha256(datos).hexdigest()]


def _arm():
    import platform
    return platform.machine().lower() in ("arm64", "aarch64")


def _de_mojang(n, donde, decir):
    """El que usa el launcher de Minecraft, con la firma sha1 de cada archivo. -> (version, {ruta: [bytes, sha256]})"""
    from concurrent.futures import ThreadPoolExecutor
    elegido = None
    for comp, entradas in json.loads(internet.leer(MOJANG, timeout=60)).get("windows-arm64" if _arm() else "windows-x64", {}).items():
        for e in entradas or []:
            m = re.match(r"\d+", str(e.get("version", {}).get("name", "")))
            if elegido is None and m and int(m.group()) == n and comp.startswith("java-runtime"):
                elegido = e
    if elegido is None:
        raise _NoSirve("no-publicado")
    crudo = internet.leer(elegido["manifest"]["url"], timeout=60)
    if hashlib.sha1(crudo).hexdigest() != elegido["manifest"]["sha1"]:
        raise _NoSirve("sha1-lista")
    trabajo = [(r, i["downloads"]["raw"]) for r, i in json.loads(crudo)["files"].items() if i.get("type") == "file"]
    archivos = {}

    def uno(t):
        relativa, d = t
        datos = internet.leer(d["url"], timeout=120, maximo=MAXIMO)
        if hashlib.sha1(datos).hexdigest() != d["sha1"]:
            raise _NoSirve("sha1-archivo", relativa)
        archivos[relativa] = _escribir(donde, relativa, datos)
        if len(archivos) % 40 == 0:
            decir(f"Descargando Java {n} ({len(archivos)} de {len(trabajo)} archivos)...")

    with ThreadPoolExecutor(A_LA_VEZ) as ex:
        list(ex.map(uno, trabajo))
    return str(elegido["version"]["name"]), archivos


def _de_adoptium(n, donde, decir):
    """Eclipse Temurin: un .zip con su sha256. -> lo mismo que _de_mojang"""
    import zipfile
    decir(f"Descargando Java {n} (Eclipse Temurin)...")
    a = json.loads(internet.leer(ADOPTIUM.format(n=n, arq="aarch64" if _arm() else "x64"), timeout=60))[0]
    paquete = a["binary"]["package"]
    if not paquete["link"].startswith("https://"):
        raise _NoSirve("sin-https")
    datos = internet.leer(paquete["link"], timeout=120, maximo=MAXIMO)
    if hashlib.sha256(datos).hexdigest() != paquete["checksum"]:
        raise _NoSirve("sha256-zip")
    archivos = {}
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        for m in z.infolist():
            relativa = m.filename.partition("/")[2]          # todo viene dentro de una carpeta, jdk8u514-jre/
            if relativa and not m.is_dir():
                archivos[relativa] = _escribir(donde, relativa, z.read(m))
    return str((a.get("version") or {}).get("semver") or n), archivos


def _renombrar(de, a):
    for i in range(INTENTOS):
        try:
            return os.rename(de, a)
        except OSError:
            if i == INTENTOS - 1:
                raise
            time.sleep(PAUSA_S)


def _recuperar(n):
    """Se fue la luz entre apartar el de antes y poner el nuevo."""
    if not os.path.exists(_carpeta(n)) and os.path.isdir(_carpeta(n) + ".viejo"):
        _renombrar(_carpeta(n) + ".viejo", _carpeta(n))


def _poner(n):
    """N.nuevo pasa a ser N. Si no se puede, el de antes queda como estaba."""
    carpeta = _carpeta(n)
    shutil.rmtree(carpeta + ".viejo", ignore_errors=True)
    if os.path.exists(carpeta):
        _renombrar(carpeta, carpeta + ".viejo")
    try:
        _renombrar(carpeta + ".nuevo", carpeta)
    except OSError:
        _recuperar(n)
        raise
    shutil.rmtree(carpeta + ".viejo", ignore_errors=True)


@contextlib.contextmanager
def _turno():
    """Uno a la vez cambia estas carpetas. -> False si otro las esta cambiando"""
    import winsrv
    candado = winsrv._candado(os.path.join(perfil.comun(), "java.lock"))
    try:
        yield candado is not None
    finally:
        if candado is not None:
            winsrv._soltar_candado(candado)


def instalar(n, decir=lambda texto: None):
    """Lo baja aparte, lo comprueba, lo prueba y solo entonces reemplaza al que hubiera. -> la ruta de java.exe"""
    with _turno() as mio:
        if not mio:
            raise NoSePudo("Ya se está descargando Java. Espera a que termine.")
        return _instalar(numero(n), decir)


def _instalar(n, decir):
    apagar = f"Apaga los servidores que usan Java {n} y prueba otra vez."
    if en_uso(n):
        raise NoSePudo(apagar)
    nuevo, fallo = _carpeta(n) + ".nuevo", None
    try:
        for de, bajar in ((("mojang", _de_mojang),) if n != 8 else ()) + (("adoptium", _de_adoptium),):
            shutil.rmtree(nuevo, ignore_errors=True)
            os.makedirs(nuevo)
            decir(f"Descargando Java {n}...")
            try:
                version, archivos = bajar(n, nuevo, decir)
                perfil.escribir_json(os.path.join(nuevo, FICHA), {"java": n, "version": version, "de": de, "archivos": archivos})
                if version_de(os.path.join(nuevo, "bin", "java.exe")) != n:
                    raise _NoSirve("java-version")
                break
            except Exception as e:
                print("java", n, de, repr(e), file=sys.stderr)
                fallo = e
        else:
            raise NoSePudo(internet.motivo(fallo, f"No se pudo bajar Java {n}. Prueba otra vez."))
        try:
            _poner(n)
        except OSError as e:
            raise NoSePudo(apagar) from e
        return ruta(n)
    finally:
        shutil.rmtree(nuevo, ignore_errors=True)


def asegurar(n, decir=lambda texto: None):
    """La ruta de un Java de esa version que sirve. Lo baja si falta o esta danado."""
    n = numero(n)
    _recuperar(n)
    return ruta(n) if revisar(n) is None else instalar(n, decir)


def reparar(n, decir=lambda texto: None):
    """Lo revisa archivo por archivo y, si algo no cuadra, lo cambia por uno nuevo. -> True si hizo falta"""
    n = numero(n)
    _recuperar(n)
    if revisar(n, a_fondo=True) is None:
        return False
    instalar(n, decir)
    return True


def limpiar():
    """Quita los Java que ya no usa ningun servidor. Si no se puede saber de alguno, no quita ninguno.
    Solo en Windows: en Linux quien usa cada uno lo dicen los servicios, no arranque.json."""
    if not WINDOWS:
        return
    usan = set()
    for p in perfil.todos():
        for nombre in os.listdir(p.datos) if os.path.isdir(p.datos) else ():
            if nombre.startswith("arranque.json"):          # tambien el del servidor de antes, mientras se cambia por otro
                try:
                    with open(os.path.join(p.datos, nombre), encoding="utf-8") as f:
                        usan.add(de_blockhost(json.load(f)["java"]))
                except (OSError, ValueError, KeyError, TypeError):
                    return
    base = os.path.join(perfil.comun(), "java")
    if not os.path.isdir(base):
        return
    with _turno() as mio:
        for nombre in os.listdir(base) if mio else ():
            m = re.fullmatch(r"(\d{1,3})(\.nuevo|\.viejo|\.parcial)?", nombre)
            if m and (m.group(2) or int(m.group(1)) not in usan) and not en_uso(int(m.group(1))):
                shutil.rmtree(os.path.join(base, nombre), ignore_errors=True)
