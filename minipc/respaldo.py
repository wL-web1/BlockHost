#!/usr/bin/env python3
"""
BlockHost - respaldos del servidor de Minecraft.
- Avisa al servidor por RCON para que guarde todo y pause el guardado mientras copia.
- Comprime la carpeta del servidor (sin logs) en ~/respaldos/ y lee entero lo que quedo: si no sirve, no cuenta como respaldo.
- Conserva los ultimos N. Solo borra viejos despues de hacer uno bueno, y nunca borra el ultimo bueno.
- Copia cada respaldo a una segunda carpeta (la que eligio la persona) y a las USB con una carpeta "novamc-respaldos".
Funciona en Linux (tar con baja prioridad) y en Windows (tarfile de Python).
Uso: python3 respaldo.py                 crear un respaldo
     python3 respaldo.py --lista         respaldos, opciones y como salio el ultimo, en JSON
     python3 respaldo.py --opciones      cambia las opciones (JSON por la entrada: {"conservar": 7, "carpeta": "/ruta"})
     python3 respaldo.py --revisar ARCH  dice si un respaldo sirve
     python3 respaldo.py --borrar ARCH   borrar un respaldo
     python3 respaldo.py --restaurar ARCH  (Windows) devolver el mundo a ese respaldo
Con --avance, crear, --revisar y --restaurar cuentan por donde van (ver avance.py).
~/BlockHost/config.json -> "respaldos": {"conservar", "carpeta"};  ~/BlockHost/respaldos.json: cuales se revisaron y como salio el ultimo.
"""
import contextlib
import errno, glob, gzip, hashlib, io, json, os, re, shutil, socket, struct, subprocess, sys, tarfile, time, zlib
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import avance  # noqa: E402
import horarios  # noqa: E402
import perfil  # noqa: E402

HOME = os.path.expanduser("~")
PERFIL = perfil.actual()
NOVA, SERVER, DESTINO = PERFIL.datos, PERFIL.carpeta, PERFIL.respaldos
CONFIG_F, ESTADO_F = os.path.join(NOVA, "config.json"), os.path.join(NOVA, "respaldos.json")
WINDOWS = os.name == "nt"
EXCLUIR = ["logs", "crash-reports", "debug", ".fabric", "libraries", "versions", "cache", ".paper-remapped"]
SEGUNDA = "novamc-respaldos"          # dentro de la carpeta que elija la persona; si falta, el disco no esta conectado
INTENTOS_MOVER, PAUSA_MOVER_S = 10, 0.5
ESPERA_GUARDADO_S = 3
BLOQUE = 1 << 20
EN_MEMORIA = 64 * BLOQUE
MARGEN_DISCO = 200 * BLOQUE
MAX_CONSERVAR, CONSERVAR_NORMAL = 60, 7
NOMBRE_OK = re.compile(r"^novamc-\d{4}-\d{2}-\d{2}_\d{4}\.tar\.gz$")
DANADO = (OSError, EOFError, tarfile.TarError, zlib.error, ValueError)


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


class _Distinta(OSError):
    """La copia no quedo como el original."""


class _EnUso(RuntimeError):
    """Un archivo del mundo que no se deja leer: str() es para la persona."""


def _motivo(e):
    """En palabras simples por que no se pudo; el detalle tecnico va aparte (stderr), para quien lo busque."""
    print(f"{type(e).__name__}: {e}", file=sys.stderr, flush=True)
    if getattr(e, "errno", None) in (errno.ENOSPC, errno.EDQUOT) or getattr(e, "winerror", None) == 112:
        return "El disco está lleno."
    if isinstance(e, _EnUso):
        return str(e)
    if isinstance(e, _Distinta):
        return "La copia no quedó igual que el original."
    if isinstance(e, PermissionError):
        return "No hay permiso para escribir ahí."
    return "Prueba otra vez."


# ---------------------------------------------------------------- opciones y estado
def _leer_json(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
        _asegurar(f)
    os.replace(ruta + ".tmp", ruta)


def _asegurar(f):
    f.flush()
    os.fsync(f.fileno())


def opciones():
    o = _leer_json(CONFIG_F).get("respaldos")
    o = o if isinstance(o, dict) else {}
    n, carpeta = o.get("conservar"), o.get("carpeta")
    return {"conservar": max(1, min(n, MAX_CONSERVAR)) if type(n) is int else CONSERVAR_NORMAL,
            "carpeta": carpeta if isinstance(carpeta, str) else ""}


def guardar_opciones(texto):
    try:
        cambios = json.loads(texto)
    except ValueError:
        cambios = None
    if not isinstance(cambios, dict) or not cambios or set(cambios) - {"conservar", "carpeta"}:
        return _no("BlockHost no conoce esa opción. Actualízalo en todas tus PCs.")
    n = cambios.get("conservar", CONSERVAR_NORMAL)
    if type(n) is not int or not 1 <= n <= MAX_CONSERVAR:
        return _no(f"Escribe cuántos respaldos guardar: de 1 a {MAX_CONSERVAR}.")
    if cambios.get("carpeta"):
        problema = _preparar_segunda(cambios["carpeta"])
        if problema:
            return _no(problema)
    if os.path.exists(CONFIG_F) and not _leer_json(CONFIG_F):
        shutil.copyfile(CONFIG_F, CONFIG_F + ".danado")
    config = _leer_json(CONFIG_F)
    antes = config.get("respaldos")
    _guardar_json(CONFIG_F, {**config, "respaldos": {**(antes if isinstance(antes, dict) else {}), **cambios}})
    if "carpeta" in cambios:
        _anotar(copia=None)          # el aviso de la carpeta anterior ya no vale
    print("Guardado.")


def _no(texto):
    print(texto)
    sys.exit(1)


def _segunda(carpeta):
    return carpeta if os.path.basename(os.path.normpath(carpeta)) == SEGUNDA else os.path.join(carpeta, SEGUNDA)


def _dentro(ruta, carpeta):
    ruta, carpeta = (os.path.normcase(os.path.realpath(r)) for r in (ruta, carpeta))
    return ruta == carpeta or ruta.startswith(carpeta.rstrip(os.sep) + os.sep)


def _preparar_segunda(carpeta):
    """Comprueba que se puede escribir ahi y crea la carpeta de respaldos. -> "" o que esta mal."""
    if not isinstance(carpeta, str) or not os.path.isabs(carpeta) or re.search(r"[\x00-\x1f]", carpeta):
        return "Escribe la carpeta completa, por ejemplo " + ("D:\\Respaldos." if WINDOWS else "/media/usb.")
    if not os.path.isdir(carpeta):
        return "No encontré esa carpeta en la PC del servidor. Créala o conecta el disco."
    destino = _segunda(carpeta)
    if _dentro(destino, SERVER) or _dentro(destino, DESTINO):
        return "Elige una carpeta fuera del servidor y de los respaldos."
    try:
        os.makedirs(destino, exist_ok=True)
        prueba = os.path.join(destino, ".prueba-blockhost")
        with open(prueba, "w") as f:
            f.write("x")
        os.remove(prueba)
    except OSError as e:
        return f"No se puede escribir en esa carpeta. {_motivo(e)}"
    return ""


def lugares():
    """Donde se puede poner la segunda copia en esta PC: USB, otros discos y carpetas de la nube."""
    nube = [os.environ.get("OneDrive") or "", *(os.path.join(HOME, n) for n in ("OneDrive", "Dropbox", "Google Drive", "Nextcloud", "MEGA"))]
    r = [{"ruta": c, "tipo": "nube", "nombre": os.path.basename(c)} for c in dict.fromkeys(nube) if c and os.path.isdir(c)]
    return r + (_discos_windows() if WINDOWS else _discos_linux())


def _discos_windows():
    import ctypes
    r, sistema = [], os.environ.get("SystemDrive", "C:")
    for letra in "ABDEFGHIJKLMNOPQRSTUVWXYZC":
        ruta = letra + ":\\"
        tipo = {2: "usb", 3: "disco"}.get(ctypes.windll.kernel32.GetDriveTypeW(ruta))
        if tipo and letra + ":" != sistema and os.path.isdir(ruta):
            r.append({"ruta": ruta, "tipo": tipo, "nombre": letra + ":"})
    return r


def _discos_linux():
    usuario = os.path.basename(HOME)
    r = []
    for patron, tipo in ((f"/media/{usuario}/*", "usb"), (f"/run/media/{usuario}/*", "usb"), ("/mnt/*", "disco"), ("/media/*", "disco")):
        r += [{"ruta": c, "tipo": tipo, "nombre": os.path.basename(c)} for c in sorted(glob.glob(patron)) if os.path.ismount(c) and os.access(c, os.W_OK)]
    return r


def _estado():
    e = _leer_json(ESTADO_F)
    return {**e, "version": 1, "revisados": e.get("revisados") if isinstance(e.get("revisados"), dict) else {}}


def _anotar(**cambios):
    _guardar_json(ESTADO_F, {**_estado(), **cambios})


def _ficha(ruta):
    st = os.stat(ruta)
    return [st.st_size, int(st.st_mtime)]


def _sabido(nombre, revisados):
    """True/False: ya se leyo entero y servia o no. None: no se ha revisado, o cambio desde entonces."""
    r = revisados.get(nombre)
    try:
        return r["bien"] if isinstance(r, dict) and r.get("ficha") == _ficha(os.path.join(DESTINO, nombre)) else None
    except (OSError, KeyError):
        return None


def _anotar_revision(nombre, bien):
    hay = set(_nombres(DESTINO))
    revisados = {n: r for n, r in _estado()["revisados"].items() if n in hay}
    _anotar(revisados={**revisados, nombre: {"bien": bien, "ficha": _ficha(os.path.join(DESTINO, nombre))}})


def _nombres(carpeta):
    """Los respaldos de esa carpeta, del mas viejo al mas nuevo (la fecha va en el nombre)."""
    try:
        return sorted(n for n in os.listdir(carpeta) if NOMBRE_OK.match(n))
    except OSError:
        return []


# ---------------------------------------------------------------- comprobar
def _mundo_activo():
    """La carpeta del mundo en uso, o "" si todavia no se crea."""
    try:
        with open(os.path.join(SERVER, "server.properties"), encoding="utf-8", errors="replace") as f:
            m = re.search(r"^level-name=(.*)$", f.read(), re.M)
    except OSError:
        return ""
    mundo = re.sub(r"\\(.)", r"\1", m.group(1).strip()) if m else ""
    mundo = mundo or "world"
    return mundo if os.path.isfile(os.path.join(SERVER, mundo, "level.dat")) else ""


@contextlib.contextmanager
def _abrir_respaldo(ruta, paso):
    """El respaldo ya sin comprimir. El avance es lo que se lleva leido del archivo."""
    with open(ruta, "rb") as f:
        with gzip.GzipFile(fileobj=avance.Leido(f, avance.Medidor(paso, os.fstat(f.fileno()).st_size)), mode="rb") as g:
            yield g


def revisar(ruta, mundo="", paso="revisar"):
    """Lee el respaldo entero (el .gz trae su propia huella). -> "" si sirve, o que tiene mal."""
    level = f"{os.path.basename(SERVER)}/{mundo}/level.dat" if mundo else None
    esta = False
    try:
        with _abrir_respaldo(ruta, paso) as g:
            with tarfile.open(fileobj=g, mode="r|") as t:
                for m in t:
                    if m.name == level:
                        esta = _level_sirve(t.extractfile(m).read())
            while g.read(BLOQUE):          # hasta el final: ahi se compara la huella
                pass
    except DANADO as e:
        return str(e) or type(e).__name__
    return "" if esta or not level else f"no trae el mundo {mundo}"


def _level_sirve(datos):
    if datos[:2] == b"\x1f\x8b":
        gzip.decompress(datos)
    return bool(datos)


# ---------------------------------------------------------------- crear
class Rcon:
    def __init__(self, puerto, clave):
        self.s = socket.create_connection(("127.0.0.1", puerto), timeout=10)
        self._enviar(3, clave)
        if self._recibir()[0] == -1:
            raise PermissionError("contraseña de la consola incorrecta")

    def _enviar(self, tipo, texto):
        cuerpo = struct.pack("<ii", 1, tipo) + texto.encode("utf-8") + b"\x00\x00"
        self.s.sendall(struct.pack("<i", len(cuerpo)) + cuerpo)

    def _recibir(self):
        largo = struct.unpack("<i", self._leer(4))[0]
        datos = self._leer(largo)
        pid, _ = struct.unpack("<ii", datos[:8])
        return pid, datos[8:-2].decode("utf-8", "replace")

    def _leer(self, n):
        b = b""
        while len(b) < n:
            parte = self.s.recv(n - len(b))
            if not parte:
                raise ConnectionError("la consola cerró la conexión")
            b += parte
        return b

    def cmd(self, texto, espera=10):
        self.s.settimeout(espera)
        self._enviar(2, texto)
        return self._recibir()[1]

    def cerrar(self):
        self.s.close()


def _props():
    try:
        with open(os.path.join(SERVER, "server.properties"), encoding="utf-8", errors="replace") as f:
            return dict(re.findall(r"^([\w.-]+)=(.*)$", f.read(), re.M))
    except OSError:
        return {}


def conectar_rcon(avisar=True):
    props = _props()
    if props.get("enable-rcon") != "true" or not props.get("rcon.password"):
        return None
    try:
        return Rcon(perfil.puerto_rcon(props), props["rcon.password"])
    except Exception as e:
        if avisar:
            log(f"La consola no contesta ({e}). Hago el respaldo sin pausar el guardado.")
        return None


@contextlib.contextmanager
def _guardado_en_pausa(quieto):
    """El mundo no cambia mientras se copia. `quieto` queda en [False] si el servidor se prendio o se apago a la mitad."""
    rcon = conectar_rcon()
    try:
        if rcon:
            avance.decir("guardar")
            rcon.cmd("say Respaldo del mundo en curso, puede ir un poco lento...")
            rcon.cmd("save-off")
            log("Minecraft guardó el mundo: " + rcon.cmd("save-all flush", 120).strip())
            time.sleep(ESPERA_GUARDADO_S)
        yield
    finally:
        quieto[0] = _reanudar_guardado(rcon)


def _reanudar_guardado(rcon):
    """-> True si el servidor siguio igual (prendido o apagado) todo el rato."""
    if not rcon:
        ahora = conectar_rcon(avisar=False)
        if ahora:
            ahora.cerrar()
        return not ahora
    for otra in (False, True):          # sin save-on el servidor ya no guardaria solo: se insiste con otra conexion
        try:
            rcon = conectar_rcon(avisar=False) if otra else rcon
            if rcon:
                rcon.cmd("save-on")
                rcon.cmd("say Respaldo terminado.")
                rcon.cerrar()
                return not otra
        except OSError as e:   # p.ej. el despertador apago Minecraft mientras se copiaba
            log(f"El servidor se apagó durante el respaldo ({e}).")
    return False


BLOQUE_TAR, REGISTRO_TAR, AVISA_CADA = 512, 10240, 100          # tar escribe registros de 10 KB y avisa cada 100: 1 MB


def _pesa(en_tar=False):
    """Bytes de lo que se va a copiar. `en_tar`: como los cuenta tar, con la cabecera de cada archivo y en bloques."""
    total = 0
    for nombre in os.listdir(SERVER):
        if nombre in EXCLUIR:
            continue
        ruta = os.path.join(SERVER, nombre)
        for r in [ruta, *(os.path.join(c, n) for c, subcarpetas, archivos in os.walk(ruta) for n in subcarpetas + archivos)]:
            with contextlib.suppress(OSError):          # se borro mientras se contaba
                n = 0 if os.path.isdir(r) else os.lstat(r).st_size
                total += (1 + -(-n // BLOQUE_TAR)) * BLOQUE_TAR if en_tar else n
    return total


def _orden_tar(archivo):
    excl = [f"--exclude={os.path.basename(SERVER)}/{e}" for e in EXCLUIR]
    # nice/ionice: baja prioridad para no causar lag
    return ["nice", "-n", "19", "ionice", "-c3", "tar", "-czf", archivo, f"--checkpoint={AVISA_CADA}", "--checkpoint-action=echo=%u", *excl,
            "-C", os.path.dirname(SERVER), os.path.basename(SERVER)]


def _comprimir_linux(archivo):
    medidor, errores = avance.Medidor("copiar", _pesa(en_tar=True)), []
    with subprocess.Popen(_orden_tar(archivo), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, encoding="utf-8", errors="replace") as p:
        for linea in p.stderr:
            m = re.fullmatch(r"\S*tar: (\d+)", linea.strip())
            if m:
                medidor.hasta(int(m.group(1)) * REGISTRO_TAR)
            else:
                errores.append(linea)
    # tar devuelve 1 si un archivo cambio mientras copiaba: el respaldo sigue siendo util
    if p.returncode > 1:
        raise RuntimeError("".join(errores).strip()[:500])


def _comprimir_windows(archivo):
    """Como tar czf, pero con Python (Windows no siempre trae tar con gzip)."""
    raiz, medidor = os.path.basename(SERVER), avance.Medidor("copiar", _pesa())
    with tarfile.open(archivo, "w:gz", compresslevel=6) as t:
        t.add(SERVER, arcname=raiz, recursive=False)
        for nombre in sorted(os.listdir(SERVER)):
            if nombre in EXCLUIR:
                continue
            ruta = os.path.join(SERVER, nombre)
            es_mundo = os.path.isfile(os.path.join(ruta, "level.dat"))
            for r in _todo(ruta):
                try:
                    _meter(t, r, raiz + "/" + os.path.relpath(r, SERVER).replace(os.sep, "/"), medidor)
                except FileNotFoundError:          # se borro mientras se copiaba: ya no es parte del mundo
                    continue
                except OSError as e:
                    if es_mundo:          # a un mundo no le puede faltar nada
                        raise _EnUso(f"No se pudo leer {os.path.relpath(r, SERVER)}. Cierra el programa que lo esté usando y prueba otra vez.") from e
                    log(f"No se pudo copiar {nombre}: {e}")


def _todo(ruta):
    def no_se_lee(e):          # os.walk se la saltaria sin decir nada
        raise e
    yield ruta
    if not os.path.isdir(ruta):
        return
    for carpeta, subcarpetas, archivos in os.walk(ruta, onerror=no_se_lee):
        subcarpetas.sort()
        for n in subcarpetas + sorted(archivos):
            if n != "session.lock":          # Minecraft lo tiene bloqueado mientras corre
                yield os.path.join(carpeta, n)


def _meter(t, ruta, nombre, medidor):
    """Se lee antes de escribir en el tar: si el archivo no se puede leer, el tar no queda a medias."""
    if os.path.isdir(ruta):
        return t.add(ruta, arcname=nombre, recursive=False)
    with _abrir(ruta) as f:
        info = t.gettarinfo(arcname=nombre, fileobj=f)
        if info.size > EN_MEMORIA:
            return t.addfile(info, avance.Leido(f, medidor, sumando=True))
        datos = f.read()
    info.size = len(datos)
    t.addfile(info, io.BytesIO(datos))
    medidor.suma(len(datos))


def _abrir(ruta):
    for intento in range(INTENTOS_MOVER):
        try:
            return open(ruta, "rb")
        except PermissionError:          # un antivirus lo tiene abierto un momento
            if intento == INTENTOS_MOVER - 1:
                raise
            time.sleep(PAUSA_MOVER_S)


@contextlib.contextmanager
def _uno_a_la_vez():
    os.makedirs(NOVA, exist_ok=True)
    with open(os.path.join(NOVA, "respaldo.lock"), "a+b") as f:
        try:
            if WINDOWS:
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log("Ya se está haciendo un respaldo. Espera a que termine."); sys.exit(1)
        yield


def _sin_prisa():
    """Que el respaldo no le quite procesador al juego."""
    try:
        if WINDOWS:
            import psutil
            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(15)
    except (ImportError, OSError) as e:
        log(f"El respaldo va con prioridad normal ({e}).")


def _fallo(texto):
    log(texto)
    _anotar(ultimo={"hora": int(time.time()), "bien": False, "error": texto})
    sys.exit(1)


def _falta_espacio():
    nombres = _nombres(DESTINO)
    if not nombres:
        return ""
    hacen_falta = int(os.path.getsize(os.path.join(DESTINO, nombres[-1])) * 1.1) + MARGEN_DISCO
    libre = shutil.disk_usage(DESTINO).free
    if libre >= hacen_falta:
        return ""
    return f"No hay espacio para otro respaldo: quedan {libre / 1e9:.1f} GB y hacen falta {hacen_falta / 1e9:.1f} GB. Borra respaldos o mundos viejos."


def main():
    if not os.path.isdir(SERVER):
        log(f"No encontré la carpeta del servidor: {SERVER}"); sys.exit(1)
    os.makedirs(DESTINO, exist_ok=True)
    with _uno_a_la_vez():
        _sin_prisa()
        for viejo in glob.glob(os.path.join(DESTINO, "novamc-*.parcial")):          # de uno que se corto
            os.remove(viejo)
        problema = _falta_espacio()
        if problema:
            _fallo(problema)
        avance.decir("guardar", pasos=["guardar", "copiar", "comprobar", *(["segunda"] if opciones()["carpeta"] or _usbs() else [])])
        nombre = _crear()
        _anotar(ultimo={"hora": int(time.time()), "bien": True, "error": ""})
        _rotar(DESTINO, nombre, _estado()["revisados"])
        _copiar_a_otras(nombre)


def _crear():
    nombre = f"novamc-{datetime.now():%Y-%m-%d_%H%M}.tar.gz"
    archivo = os.path.join(DESTINO, nombre)
    parcial, mundo, t0 = archivo + ".parcial", _mundo_activo(), time.time()
    try:
        for _ in range(2):          # si el servidor se prendio o se apago a la mitad, el mundo pudo cambiar: otra vez
            horarios.esperar_turno(NOVA)
            quieto = [False]
            with _guardado_en_pausa(quieto):
                (_comprimir_windows if WINDOWS else _comprimir_linux)(parcial)
            if quieto[0]:
                break
        else:
            _fallo("El servidor se prendió o se apagó mientras se copiaba el mundo. Prueba otra vez.")
        problema = revisar(parcial, mundo, "comprobar")
        if problema:
            _fallo(f"El respaldo no salió bien y no se guardó: {problema}")
        with open(parcial, "r+b") as f:
            _asegurar(f)
        os.replace(parcial, archivo)
    except (OSError, RuntimeError, tarfile.TarError) as e:
        _fallo(f"No se pudo hacer el respaldo. {_motivo(e)}")
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)
    _anotar_revision(nombre, True)
    log(f"Respaldo creado: {archivo} ({os.path.getsize(archivo) / 1e6:.1f} MB en {time.time() - t0:.0f} s)")
    return nombre


def _rotar(carpeta, nuevo, revisados):
    """Borra los que sobran. `nuevo` se acaba de comprobar y se queda siempre (aunque el reloj de la PC este mal);
    los que se sabe que estan danados no ocupan el lugar de uno bueno."""
    danados = {n for n, r in revisados.items() if isinstance(r, dict) and r.get("bien") is False}
    todos = [n for n in _nombres(carpeta) if n != nuevo]
    quedan = [n for n in todos if n not in danados][-(opciones()["conservar"] - 1):] if opciones()["conservar"] > 1 else []
    for n in todos:
        if n in quedan or (n in danados and quedan and n > quedan[0]):
            continue
        try:
            os.remove(os.path.join(carpeta, n))
            log(f"Borré un respaldo viejo: {n}")
        except OSError as e:
            log(f"No se pudo borrar un respaldo viejo ({n}): {e}")


# ---------------------------------------------------------------- segunda carpeta
def _copiar_a_otras(nombre):
    elegida = opciones()["carpeta"]
    if elegida:
        error = _copiar_a(_segunda(elegida), nombre)
        _anotar(copia={"hora": int(time.time()), "bien": not error, "error": error, "carpeta": elegida})
    for usb in _usbs():
        if not elegida or os.path.realpath(usb) != os.path.realpath(_segunda(elegida)):
            _copiar_a(usb, nombre)


def _usbs():
    return [] if WINDOWS else glob.glob(f"/media/{os.environ.get('USER', '')}/*/{SEGUNDA}") + glob.glob(f"/mnt/*/{SEGUNDA}")


def _huella(ruta, copia=None, medidor=None):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(BLOQUE), b""):
            h.update(trozo)
            if medidor:
                medidor.suma(len(trozo))
            if copia:
                copia.write(trozo)
    return h.hexdigest()


def _copiar_a(carpeta, nombre):
    """Copia, vuelve a leer lo copiado y solo entonces borra los viejos de ahi. -> "" o que fallo."""
    if not os.path.isdir(carpeta):          # no se crea: seria escribir en este disco con la USB desconectada
        error = f"No encontré la segunda carpeta: {carpeta}. Conecta el disco o elige otra."
        log(error)
        return error
    parcial = os.path.join(carpeta, nombre + ".parcial")
    try:
        for viejo in glob.glob(os.path.join(glob.escape(carpeta), "novamc-*.parcial")):
            os.remove(viejo)
        medidor = avance.Medidor("segunda", 2 * os.path.getsize(os.path.join(DESTINO, nombre)))          # se copia y luego se vuelve a leer
        with open(parcial, "wb") as f:
            huella = _huella(os.path.join(DESTINO, nombre), f, medidor)
            _asegurar(f)
        if _huella(parcial, medidor=medidor) != huella:
            raise _Distinta()
        os.replace(parcial, os.path.join(carpeta, nombre))
    except OSError as e:
        with contextlib.suppress(OSError):          # si el disco se desconecto tampoco se puede borrar: se borra la proxima vez
            os.remove(parcial)
        error = f"No se pudo copiar a la segunda carpeta ({carpeta}). {_motivo(e)}"
        log(error)
        return error
    log(f"También lo copié a la segunda carpeta: {carpeta}")
    _rotar(carpeta, nombre, {})
    return ""


# ---------------------------------------------------------------- lista, revisar, borrar
def lista():
    estado = _estado()
    r = []
    for n in reversed(_nombres(DESTINO)):
        st = os.stat(os.path.join(DESTINO, n))
        r.append({"archivo": n, "mb": round(st.st_size / 1e6, 1), "fecha": int(st.st_mtime), "bien": _sabido(n, estado["revisados"])})
    d = {"respaldos": r, "opciones": {**opciones(), "lugares": lugares()}, "ultimo": estado.get("ultimo"), "copia": estado.get("copia")}
    if not WINDOWS:          # en Windows lo dice winsrv.py: ahi lo hace el vigilante de BlockHost
        import respaldo_diario
        d["diario"] = respaldo_diario.estado(servicio=PERFIL.servicio)
    print(json.dumps(d))


def _ruta_valida(nombre):
    if not (isinstance(nombre, str) and NOMBRE_OK.match(nombre)):
        print("Ese respaldo no es válido. Elige otro de la lista."); sys.exit(2)
    ruta = os.path.join(DESTINO, nombre)
    if not os.path.isfile(ruta):
        print("Ese respaldo ya no está. Elige otro de la lista."); sys.exit(1)
    return ruta


def _revisar_y_anotar(nombre):
    problema = revisar(os.path.join(DESTINO, nombre))
    _anotar_revision(nombre, not problema)
    return problema


def revisar_uno(nombre):
    _ruta_valida(nombre)
    problema = _revisar_y_anotar(nombre)
    if problema:
        _no("Ese respaldo está dañado y no se puede usar. No se cambió nada. Elige otro de la lista.")
    print("El respaldo está bien.")


def borrar(nombre):
    ruta = _ruta_valida(nombre)
    revisados = _estado()["revisados"]
    otros = [n for n in reversed(_nombres(DESTINO)) if n != nombre]
    if _sabido(nombre, revisados) is not False and not any(_sirve(n, revisados) for n in otros) and not _revisar_y_anotar(nombre):
        _no("Es el último respaldo bueno que te queda. Crea otro antes de borrarlo.")
    os.remove(ruta)
    print("Respaldo borrado.")


def _sirve(nombre, revisados):
    sabido = _sabido(nombre, revisados)
    return not _revisar_y_anotar(nombre) if sabido is None else sabido


# ---------------------------------------------------------------- restaurar (Windows; en Linux, restaurar.sh)
def _mover(origen, destino):
    """Un antivirus puede tener la carpeta abierta un momento: se prueba varias veces."""
    for intento in range(INTENTOS_MOVER):
        try:
            return os.rename(origen, destino)
        except PermissionError:
            if intento == INTENTOS_MOVER - 1:
                raise
            time.sleep(PAUSA_MOVER_S)


def _cambiar_mundo(nuevo, actual, antes):
    """`nuevo` queda en lugar de `actual`, que se guarda en `antes`. Si falla, `actual` sigue en su sitio."""
    hubo = os.path.isdir(actual)
    if hubo:
        _mover(actual, antes)
    try:
        _mover(nuevo, actual)
    except OSError:
        if hubo:
            _mover(antes, actual)
        raise


def restaurar_windows(nombre):
    """Igual que restaurar.sh: solo cambia la carpeta del mundo; el mundo actual se guarda aparte."""
    ruta = _ruta_valida(nombre)
    import winsrv
    props = winsrv._props()
    mundo = (props.get("level-name") or "world").strip() or "world"
    if not re.fullmatch(r"[A-Za-z0-9_\- ]{1,60}", mundo):
        print("El nombre del mundo en server.properties es raro. No se cambió nada."); sys.exit(1)
    tmp = SERVER + "-restaurando"          # en el mismo disco: cambiar el mundo es solo cambiar nombres
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        _restaurar_desde(ruta, mundo, tmp, winsrv)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"Mundo restaurado desde {nombre}.")


def _restaurar_desde(ruta, mundo, tmp, winsrv):
    raiz = os.path.basename(SERVER)
    print("1/4 Revisando el respaldo...", flush=True)
    prefijo = f"{raiz}/{mundo}/"
    try:
        with _abrir_respaldo(ruta, "sacar") as g, tarfile.open(fileobj=g, mode="r:") as t:
            t.extractall(tmp, members=(m for m in t if m.name == prefijo[:-1] or m.name.startswith(prefijo)), filter="data")
    except DANADO as e:
        _motivo(e)
        _no("No se pudo sacar el mundo del respaldo. No se cambió nada.")
    nuevo = os.path.join(tmp, raiz, mundo)
    if not os.path.isfile(os.path.join(nuevo, "level.dat")):
        print("El respaldo no tiene un mundo. No se cambió nada."); sys.exit(1)
    estaba = bool(winsrv.proceso())
    avance.decir("apagar")
    print("2/4 Apagando el servidor...", flush=True)
    if not winsrv.detener():
        print("No se pudo apagar el servidor. No se cambió nada."); sys.exit(1)
    fecha = datetime.now().strftime("%Y%m%d-%H%M%S")
    actual = os.path.join(SERVER, mundo)
    avance.decir("cambiar")
    print(f"3/4 Cambiando el mundo (el actual se guarda como {mundo}-antes-de-restaurar-{fecha})...", flush=True)
    try:
        _cambiar_mundo(nuevo, actual, f"{actual}-antes-de-restaurar-{fecha}")
    except OSError as e:
        _motivo(e)
        _no("No se pudo cambiar el mundo. Quedó el de antes.")
    finally:
        if estaba:
            avance.decir("prender")
            print("4/4 Prendiendo el servidor...", flush=True)
            winsrv.prender()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    args = avance.tomar_opcion(sys.argv[1:])
    if args == ["--lista"]:
        lista()
    elif args == ["--opciones"]:
        guardar_opciones(sys.stdin.buffer.read().decode("utf-8", "replace"))
    elif args[:1] == ["--revisar"] and len(args) == 2:
        revisar_uno(args[1])
    elif args[:1] == ["--borrar"] and len(args) == 2:
        borrar(args[1])
    elif args[:1] == ["--restaurar"] and len(args) == 2 and WINDOWS:
        restaurar_windows(args[1])
    elif not args:
        main()
    else:
        log("Uso: respaldo.py [--lista | --opciones | --revisar ARCHIVO | --borrar ARCHIVO | --restaurar ARCHIVO]"); sys.exit(2)
