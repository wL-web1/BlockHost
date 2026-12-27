#!/usr/bin/env python3
"""
BlockDeck - respaldos del servidor de Minecraft.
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
     python3 respaldo.py --reanudar      si uno se corto a la fuerza, Minecraft vuelve a guardar el mundo solo
     python3 respaldo.py --restaurar ARCH  (Windows) devolver el mundo a ese respaldo
Con --avance, crear, --revisar y --restaurar cuentan por donde van (ver avance.py).
~/BlockHost/config.json -> "respaldos": {"conservar", "carpeta"};  ~/BlockHost/respaldos.json: cuales se revisaron y como salio el ultimo.
"""
import contextlib
import glob, gzip, hashlib, io, json, os, re, shutil, signal, socket, struct, subprocess, sys, tarfile, time, zlib
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import avance  # noqa: E402
import horarios  # noqa: E402
import lugares  # noqa: E402
import perfil  # noqa: E402
import sin_secretos  # noqa: E402
from lugares import MAX_CONSERVAR, NOMBRE_OK, SEGUNDA, asegurar as _asegurar, motivo, nombres as _nombres  # noqa: E402

HOME = os.path.expanduser("~")
PERFIL = perfil.actual()
NOVA, SERVER, DESTINO = PERFIL.datos, PERFIL.carpeta, PERFIL.respaldos
WINDOWS = os.name == "nt"
EXCLUIR = ["logs", "crash-reports", "debug", ".fabric", "libraries", "versions", "cache", ".paper-remapped", perfil.PAPELERA_EN_SERVIDOR]
APARTADO = "-antes-de-restaurar-"          # el mundo que habia antes de restaurar: se queda en la PC, no va en los respaldos
APARTADO_DIAS = 7                          # como la papelera. Igual en restaurar.sh y raiz_agente.py
ESPERA_CONSOLA_S, OTRA_CONSOLA_S = 90, 5   # prendido pero sin contestar (arrancando, trabado): se le da este tiempo
# lo que Minecraft y los plugins vuelven a escribir aunque no haya nadie
SE_REESCRIBE = re.compile(r"^(?!plugins/|config/|mods/)(?!.*/datapacks/).*(^|/)(region|entities|poi|data|dimensions|logs?|cache|tmp|session\.lock|level\.dat(_old)?)(/|$)|\.(db|db-\w+|sqlite\d?|log|lock|tmp)$")
INTENTOS_MOVER, PAUSA_MOVER_S = 10, 0.5
ESPERA_GUARDADO_S = 3
BLOQUE = 1 << 20
EN_MEMORIA = 64 * BLOQUE
MARGEN_DISCO = 200 * BLOQUE
DANADO = (OSError, EOFError, tarfile.TarError, zlib.error, ValueError)


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


LUGARES = lugares.Lugares(PERFIL, log)


class _EnUso(RuntimeError):
    """Un archivo del mundo que no se deja leer: str() es para la persona."""


def _motivo(e):
    if isinstance(e, _EnUso):
        print(f"{type(e).__name__}: {e.__cause__}", file=sys.stderr, flush=True)
        return str(e)
    return motivo(e)


# ---------------------------------------------------------------- opciones y estado
def _opciones():
    """Lo que ve la pantalla. "conservar" y "carpeta" son para una app de antes de que hubiera varios lugares."""
    lista_, g = LUGARES.todos(), LUGARES.guardar()
    return {"guardar": g, "conservar": g["ultimos"], "carpeta": lista_[0]["ruta"] if lista_ else ""}


def guardar_opciones(texto):
    try:
        cambios = json.loads(texto)
    except ValueError:
        cambios = None
    if not isinstance(cambios, dict) or not cambios or set(cambios) - {"conservar", "carpeta", "guardar"}:
        return _no("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")
    if "conservar" in cambios or "guardar" in cambios:
        # una app de antes solo sabe pedir "los ultimos N": se le hace caso tal cual
        viejo = {"ultimos": cambios["conservar"], "semanas": 0, "meses": 0} if "conservar" in cambios else {}
        nuevo = cambios.get("guardar", {})
        g = lugares.guardar_ok({**viejo, **nuevo}, LUGARES.guardar()) if isinstance(nuevo, dict) else None
        if not g:
            return _no(f"Escribe cuántos respaldos guardar: de 1 a {MAX_CONSERVAR}.")
        LUGARES.escribir({"guardar": g})
    if "carpeta" in cambios:
        nueva = cambios["carpeta"] and not any(x["ruta"] == cambios["carpeta"] for x in LUGARES.todos())
        problema = nueva and LUGARES.preparar(cambios["carpeta"])          # primero se ve que la nueva sirve; despues se quita la de antes
        if problema:
            return _no(problema)
        for viejo in LUGARES.todos()[:1]:
            if viejo["ruta"] != cambios["carpeta"] and viejo["tipo"] != "remoto" and not viejo.get("candado"):          # sin su contrasena nadie abre lo que ya hay ahi
                LUGARES.quitar(viejo["id"])
        if cambios["carpeta"] and not any(x["ruta"] == cambios["carpeta"] for x in LUGARES.todos()):
            problema = LUGARES.poner({"ruta": cambios["carpeta"], "guardar": LUGARES.guardar()})
            if problema:
                return _no(problema)
    print("Guardado.")


def cambiar_lugares(texto):
    """Lo que se pide desde la pantalla de Lugares: {"op": "poner" | "quitar" | "copiar", ...}"""
    try:
        d = json.loads(texto)
        op = d["op"]
    except (ValueError, KeyError, TypeError):
        return _no("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")
    if op == "poner" and isinstance(d.get("lugar"), dict):
        problema = LUGARES.poner(d["lugar"])
        return _no(problema) if problema else print("Guardado.")
    if op == "quitar":
        LUGARES.quitar(d.get("id"))
        return print("Listo: ya no se copia ahí. Los respaldos que hay en ese lugar no se borraron.")
    if op == "candado":
        problema = LUGARES.candado(d.get("id"), d.get("clave"))
        return _no(problema) if problema else print("Listo: lo que se copie ahí va con contraseña.")
    if op == "copiar":
        return _copiar_ahora(d.get("id"))
    if op == "fijar":
        return _fijar(d.get("archivo"), d.get("si"))
    _no("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")


def _copiar_ahora(ident):
    lugar = LUGARES.uno(ident)
    hechos = [n for n in reversed(_nombres(DESTINO)) if _sabido(n, _estado()["revisados"]) is not False]
    if not lugar:
        _no("Ese lugar ya no está. Vuelve a abrir la lista.")
    if not hechos:
        _no("Todavía no hay ningún respaldo. Crea uno primero.")
    with _uno_a_la_vez():
        avance.decir("segunda", pasos=["segunda"])
        with _preparadas(hechos[0]) as preparado:
            error = LUGARES.copiar(lugar, hechos[0], preparado, otra_vez=True)
    if error:
        sys.exit(1)


def _fijar(nombre, si):
    if not (isinstance(nombre, str) and NOMBRE_OK.match(nombre)) or not isinstance(si, bool):
        _no("Ese respaldo no es válido. Elige otro de la lista.")
    if not LUGARES.anotar(lambda e: {"fijados": [n for n in e["fijados"] if n != nombre] + ([nombre] if si else [])}):
        _no("No se pudo guardar. Prueba otra vez.")
    print("Listo: ese respaldo no se borra solo." if si else "Listo: ese respaldo se borra cuando le toque.")


def _no(texto):
    print(texto)
    sys.exit(1)


def _estado():
    return LUGARES.estado()


def _anotar(**cambios):
    LUGARES.anotar(lambda e: cambios)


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
    ficha = {"bien": bien, "ficha": _ficha(os.path.join(DESTINO, nombre))}
    LUGARES.anotar(lambda e: {"revisados": {**{n: r for n, r in e["revisados"].items() if n in hay}, nombre: ficha}})


# ---------------------------------------------------------------- comprobar
def _mundo_activo():
    """-> (la carpeta del mundo en uso, True), o ("", True) si no hay mundo: el servidor nunca se ha prendido (no hay ni respaldos)
    o server.properties no dice cual es. (mundo, False): falta su level.dat, y un respaldo sin el desplazaria a los buenos."""
    try:
        with open(os.path.join(SERVER, "server.properties"), encoding="utf-8", errors="replace") as f:
            m = re.search(r"^level-name=(.*)$", f.read(), re.M)
    except OSError:
        m = None
    mundo = re.sub(r"\\(.)", r"\1", m.group(1).strip()) if m else ""
    mundo = mundo or "world"
    if os.path.isfile(os.path.join(SERVER, mundo, "level.dat")):
        return mundo, True
    return (mundo, False) if m and (os.path.isdir(os.path.join(SERVER, mundo)) or _nombres(DESTINO)) else ("", True)


def _excluidos():
    """Lo que no va en el respaldo: EXCLUIR y los mundos de antes de restaurar, salvo si es el que se usa."""
    try:
        hay = os.listdir(SERVER)
    except OSError:
        hay = []
    activo = _mundo_activo()[0]
    return set(EXCLUIR) | {n for n in hay if APARTADO in n and n != activo}


@contextlib.contextmanager
def _abrir_respaldo(ruta, paso):
    """El respaldo ya sin comprimir. El avance es lo que se lleva leido del archivo."""
    with open(ruta, "rb") as f:
        with gzip.GzipFile(fileobj=avance.Leido(f, avance.Medidor(paso, os.fstat(f.fileno()).st_size)), mode="rb") as g:
            yield g


def revisar(ruta, mundo="", paso="revisar", cabe=None):
    """Lee el respaldo entero (el .gz trae su propia huella). `cabe`: los bytes que puede ocupar abierto. -> "" si sirve, o que tiene mal."""
    level = f"{os.path.basename(SERVER)}/{mundo}/level.dat" if mundo else None
    esta = False
    try:
        with _abrir_respaldo(ruta, paso) as g:
            with tarfile.open(fileobj=g, mode="r|") as t:
                for m in t:
                    cabe = None if cabe is None else cabe - m.size
                    if cabe is not None and cabe < 0:
                        return "abierto no cabe en el disco"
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
            log(f"La consola no contesta ({e}).")
        return None


def _prendido():
    """El programa del servidor esta corriendo, conteste o no su consola."""
    if WINDOWS:
        import winsrv
        return bool(winsrv.proceso())
    try:
        r = subprocess.run(["systemctl", "is-active", PERFIL.servicio], capture_output=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.strip() in ("active", "activating", "deactivating", "reloading")


def _consola_o_apagado():
    """La consola, o None si el servidor esta apagado. Copiar el mundo mientras Minecraft lo escribe puede dejar un respaldo roto que
    parece bueno y desplaza a los que si sirven: antes de eso, mejor decir que no se pudo."""
    fin, primera = time.time() + ESPERA_CONSOLA_S, True
    while True:
        rcon, primera = conectar_rcon(avisar=primera), False
        if rcon or not _prendido():
            return rcon
        if _props().get("enable-rcon") != "true":
            raise _EnUso("El servidor está prendido y su consola está apagada, así que la copia podría salir dañada. Apaga el servidor y prueba otra vez.")
        if time.time() >= fin:
            raise _EnUso("El servidor está prendido pero no contesta, así que la copia podría salir dañada. Espera a que termine de prender o reinícialo.")
        time.sleep(OTRA_CONSOLA_S)


# Existe desde antes de save-off hasta despues de save-on. Si cierran este programa a la fuerza, se queda: sin ella nadie sabria que
# Minecraft sigue sin guardar solo. La mira reanudar(): el siguiente respaldo, el vigilante de Windows y BlockDeck al entrar.
PAUSA = os.path.join(NOVA, "guardado-en-pausa")


def _puerto_cerrado():
    """True si Minecraft esta apagado; si solo tarda en contestar, no se sabe."""
    try:
        socket.create_connection(("127.0.0.1", perfil.puerto_rcon(_props())), timeout=10).close()
        return False
    except ConnectionRefusedError:
        return True
    except OSError:
        return False


def _quitar_pausa():
    with contextlib.suppress(FileNotFoundError):
        os.remove(PAUSA)


def reanudar():
    """Si un respaldo se corto con el guardado en pausa, Minecraft vuelve a guardar solo. Dice EN_USO si esa pausa es de uno que sigue."""
    if not os.path.exists(PAUSA):
        return
    if not _libre():
        return print("EN_USO")
    with _uno_a_la_vez():
        _reanudar_pendiente()


def _reanudar_pendiente():
    if not os.path.exists(PAUSA):
        return
    rcon = conectar_rcon(avisar=False)
    if rcon:
        rcon.cmd("save-on")
        rcon.cerrar()
        log("Un respaldo se cortó: Minecraft vuelve a guardar solo.")
    elif not _puerto_cerrado():          # al prender, Minecraft guarda solo: apagado no hay nada que hacer
        return
    _quitar_pausa()


@contextlib.contextmanager
def mundo_quieto():
    """Para copiar el mundo que se esta jugando (duplicarlo): ni cambia mientras tanto ni se queda sin guardar despues."""
    os.makedirs(NOVA, exist_ok=True)
    if not _libre():
        raise RuntimeError("Ya se está haciendo un respaldo. Espera a que termine.")
    with _uno_a_la_vez():
        quieto = [False]
        with _guardado_en_pausa(quieto):
            yield
        if not quieto[0]:
            raise RuntimeError("El servidor se prendió o se apagó mientras se copiaba el mundo. Prueba otra vez.")


@contextlib.contextmanager
def _guardado_en_pausa(quieto):
    """El mundo no cambia mientras se copia. `quieto` queda en [False] si el servidor se prendio o se apago a la mitad."""
    rcon = _consola_o_apagado()
    try:
        if rcon:
            avance.decir("guardar")
            rcon.cmd("say Respaldo del mundo en curso, puede ir un poco lento...")
            with open(PAUSA, "w"):
                pass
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
                _quitar_pausa()
                rcon.cmd("say Respaldo terminado.")
                rcon.cerrar()
                return not otra
        except OSError as e:   # p.ej. el despertador apago Minecraft mientras se copiaba
            log(f"El servidor se apagó durante el respaldo ({e}).")
    if _puerto_cerrado():
        _quitar_pausa()
    return False


BLOQUE_TAR, REGISTRO_TAR, AVISA_CADA = 512, 10240, 100          # tar escribe registros de 10 KB y avisa cada 100: 1 MB


def _pesa(en_tar=False):
    """Bytes de lo que se va a copiar. `en_tar`: como los cuenta tar, con la cabecera de cada archivo y en bloques."""
    total, fuera = 0, _excluidos()
    for nombre in os.listdir(SERVER):
        if nombre in fuera:
            continue
        ruta = os.path.join(SERVER, nombre)
        for r in [ruta, *(os.path.join(c, n) for c, subcarpetas, archivos in os.walk(ruta) for n in subcarpetas + archivos)]:
            with contextlib.suppress(OSError):          # se borro mientras se contaba
                n = 0 if os.path.isdir(r) else os.lstat(r).st_size
                total += (1 + -(-n // BLOQUE_TAR)) * BLOQUE_TAR if en_tar else n
    return total


def _orden_tar(archivo):
    excl = [f"--exclude={os.path.basename(SERVER)}/{e}" for e in sorted(_excluidos())]
    # nice/ionice: baja prioridad para no causar lag
    return ["nice", "-n", "19", "ionice", "-c3", "tar", "-czf", archivo, f"--checkpoint={AVISA_CADA}", "--checkpoint-action=echo=%u", *excl,
            "-C", os.path.dirname(SERVER), os.path.basename(SERVER)]


def _comprimir_linux(archivo):
    medidor, errores = avance.Medidor("copiar", _pesa(en_tar=True)), []
    with subprocess.Popen(_orden_tar(archivo), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, encoding="utf-8", errors="replace") as p:
        try:
            for linea in p.stderr:
                m = re.fullmatch(r"\S*tar: (\d+)", linea.strip())
                if m:
                    medidor.hasta(int(m.group(1)) * REGISTRO_TAR)
                else:
                    errores.append(linea)
        except SystemExit:          # _al_cerrar: sin esto se esperaria a que tar acabe antes de reanudar el guardado
            p.kill()
            raise
    # tar devuelve 1 si un archivo cambio mientras copiaba: el respaldo sigue siendo util
    if p.returncode > 1:
        raise RuntimeError("".join(errores).strip()[:500])
    medidor.hasta(medidor.total)          # tar avisa cada 1 MB: lo ultimo no lo dice


def _comprimir_windows(archivo):
    """Como tar czf, pero con Python (Windows no siempre trae tar con gzip)."""
    raiz, medidor, fuera = os.path.basename(SERVER), avance.Medidor("copiar", _pesa()), _excluidos()
    with tarfile.open(archivo, "w:gz", compresslevel=6) as t:
        t.add(SERVER, arcname=raiz, recursive=False)
        for nombre in sorted(os.listdir(SERVER)):
            if nombre in fuera:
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


def _libre():
    try:
        with contextlib.redirect_stdout(io.StringIO()), _uno_a_la_vez():
            return True
    except SystemExit:
        return False


def _al_cerrar(*_):
    """Lo cierran con educacion (systemd, o BlockDeck cuando pasa el tiempo): sale por los finally, que reanudan el guardado."""
    sys.exit(1)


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


def main(diario=False):
    if not os.path.isdir(SERVER):
        log(f"No encontré la carpeta del servidor: {SERVER}"); sys.exit(1)
    os.makedirs(DESTINO, exist_ok=True)
    with _uno_a_la_vez():
        _reanudar_pendiente()
        _sin_prisa()
        for viejo in glob.glob(os.path.join(glob.escape(DESTINO), "novamc-*.parcial")):          # de uno que se corto
            os.remove(viejo)
        repetido = nombre = _repetido() if diario else ""
        if repetido:
            log("Nadie jugó ni cambió nada desde el último respaldo: ese sigue sirviendo.")
        else:
            nombre = _uno_nuevo()
        _anotar(ultimo={"hora": int(time.time()), "bien": True, "error": ""})
        _copiar_a_otras(nombre, nuevo=not repetido)
        LUGARES.probar_si_toca(revisar)
    perfil.vaciar_papelera(PERFIL)          # los mundos borrados hace mas de una semana
    perfil.quitar_empacados(PERFIL)


def _uno_nuevo():
    problema = _falta_espacio()
    if problema:
        _fallo(problema)
    avance.decir("guardar", pasos=["guardar", "copiar", "comprobar", *(["segunda"] if LUGARES.todos() or _usbs() else [])])
    antes = _quieto()
    nombre = _crear()
    _anotar(quieto={"archivo": nombre, "huella": antes})
    e = _estado()
    lugares.rotar(DESTINO, nombre, LUGARES.guardar(), lugares.fijados_de(e), {n for n, r in e["revisados"].items() if isinstance(r, dict) and r.get("bien") is False}, log)
    return nombre


def _crear():
    nombre = f"novamc-{datetime.now():%Y-%m-%d_%H%M}.tar.gz"
    archivo = os.path.join(DESTINO, nombre)
    parcial, t0 = archivo + ".parcial", time.time()
    mundo, esta = _mundo_activo()
    if not esta:
        _fallo(f"Falta el mundo {mundo} (no tiene level.dat). No se hizo el respaldo, y los de antes siguen ahí.")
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
        if os.path.exists(parcial):          # primero: con el disco lleno no se podria ni anotar que fallo
            os.remove(parcial)
        _fallo(f"No se pudo hacer el respaldo. {_motivo(e)}")
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)
    _anotar_revision(nombre, True)
    log(f"Respaldo creado: {archivo} ({os.path.getsize(archivo) / 1e6:.1f} MB en {time.time() - t0:.0f} s)")
    return nombre


# ---------------------------------------------------------------- los otros lugares
@contextlib.contextmanager
def _preparadas(nombre):
    """Que archivo va a cada lugar. A la carpeta de una nube va uno sin contrasenas ni llaves, que se hace una sola vez y luego se borra."""
    completo, limpio = os.path.join(DESTINO, nombre), os.path.join(DESTINO, "sin-secretos.parcial")

    def preparado(lugar):
        if lugar["tipo"] not in ("nube", "remoto"):
            return completo
        if not hecho:
            sin_secretos.copiar(completo, limpio)
            shutil.copystat(completo, limpio)
            hecho.append(True)
        return limpio
    hecho = []          # uno que quedo de un corte de luz no sirve: siempre se hace de nuevo
    try:
        yield preparado
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(limpio)


def _copiar_a_otras(nombre, nuevo=True):
    with _preparadas(nombre) as preparado:
        for lugar in LUGARES.todos():
            LUGARES.copiar(lugar, nombre, preparado, otra_vez=nuevo)
    propias = {os.path.realpath(LUGARES.carpeta_de(x)) for x in LUGARES.todos()}
    for raiz in _usbs():
        try:
            usb = LUGARES.apartar({"ruta": raiz})
            if usb and os.path.realpath(usb) not in propias and (nuevo or not os.path.isfile(os.path.join(usb, nombre))):
                lugares.copiar_a(os.path.join(DESTINO, nombre), usb, nombre)
                lugares.rotar(usb, nombre, LUGARES.guardar(), LUGARES.sin_borrar(usb), log=log)
        except OSError as e:
            log(f"No se pudo copiar a {raiz}. {_motivo(e)}")


def _usbs():
    """Las USB que ya traen su carpeta de respaldos: se copia ahi aunque nadie las haya agregado."""
    return [] if WINDOWS or PERFIL.id != "principal" else glob.glob(f"/media/{os.environ.get('USER', '')}/*/{SEGUNDA}") + glob.glob(f"/mnt/*/{SEGUNDA}")


# ---------------------------------------------------------------- si nadie jugo, no se repite
def _quieto():
    """Una huella de todo lo que cambia cuando alguien juega o toca el servidor. "" si no se pudo saber: entonces se respalda."""
    try:
        return _huella_de_uso()
    except OSError as e:
        log(f"No se pudo saber si alguien jugó: {e}")
        return ""


def _huella_de_uso():
    h, fuera = hashlib.sha256(), _excluidos()
    for nombre in sorted(os.listdir(SERVER)):
        if nombre in fuera or nombre in ("usercache.json", ".console_history"):
            continue
        for ruta in _todo(os.path.join(SERVER, nombre)):
            rel = os.path.relpath(ruta, SERVER).replace(os.sep, "/")
            if SE_REESCRIBE.search(rel) or os.path.isdir(ruta):
                continue
            with contextlib.suppress(OSError):
                st = os.stat(ruta)
                h.update(f"{rel}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def _repetido():
    """El ultimo respaldo, si desde entonces nadie jugo ni cambio nada; "" si hay que hacer otro."""
    e, hay = _estado(), _nombres(DESTINO)
    igual = e.get("quieto") if isinstance(e.get("quieto"), dict) else {}
    return hay[-1] if hay and igual.get("huella") and igual.get("archivo") == hay[-1] and igual["huella"] == _quieto() and _sabido(hay[-1], e["revisados"]) else ""


# ---------------------------------------------------------------- lista, revisar, borrar
def lista():
    estado = _estado()
    r = []
    for n in reversed(_nombres(DESTINO)):
        st = os.stat(os.path.join(DESTINO, n))
        r.append({"archivo": n, "mb": round(st.st_size / 1e6, 1), "fecha": int(st.st_mtime), "bien": _sabido(n, estado["revisados"])})
    donde = LUGARES.ver()
    d = {"respaldos": r, "fijados": estado["fijados"], "ultimo": estado.get("ultimo"), "copia": _copia(donde), "lugares": donde,
         "avisos": lugares.salud(LUGARES.todos(), estado), "opciones": {**_opciones(), "lugares": lugares.disponibles()}}
    if not WINDOWS:          # en Windows lo dice winsrv.py: ahi lo hace el vigilante de BlockDeck
        import respaldo_diario
        d["diario"] = respaldo_diario.estado(servicio=PERFIL.servicio)
    print(json.dumps(d))


def _copia(donde):
    """Como salio la copia, para una app que solo conoce una segunda carpeta: si alguna fallo, esa."""
    hechas = [{**x["estado"], "carpeta": x["ruta"]} for x in donde if x["estado"]]
    return next((c for c in hechas if not c.get("bien")), hechas[0] if hechas else None)


def _ruta_valida(nombre):
    if not (isinstance(nombre, str) and NOMBRE_OK.match(nombre)):
        print("Ese respaldo no es válido. Elige otro de la lista."); sys.exit(2)
    ruta = os.path.join(DESTINO, nombre)
    if not os.path.isfile(ruta):
        print("Ese respaldo ya no está. Elige otro de la lista."); sys.exit(1)
    return ruta


def _revisar_y_anotar(nombre, cabe=None):
    problema = revisar(os.path.join(DESTINO, nombre), cabe=cabe)
    _anotar_revision(nombre, not problema)
    return problema


OTRO = "Elige otro de la lista."


def _otra_igual(ident, nombre):
    otros = [x["nombre"] for x in LUGARES.ver() if x["id"] != ident and any(c["archivo"] == nombre for c in x["copias"])]
    return f"Hay otra igual en {otros[0]}." if otros else OTRO


def traer(ident, nombre):
    """Un respaldo que esta en otro lugar, ya comprobado y en esta PC. Si ahi esta danado, se dice donde hay otra copia igual."""
    if not NOMBRE_OK.match(nombre):
        _no("Ese respaldo no es válido. Elige otro de la lista.")
    if os.path.isfile(os.path.join(DESTINO, nombre)) and _sabido(nombre, _estado()["revisados"]) is not False:
        return print("Ese respaldo ya está en la PC del servidor.")
    with _uno_a_la_vez():
        problema = LUGARES.traer(ident, nombre)
        if problema:
            _no(problema.replace(OTRO, _otra_igual(ident, nombre)))
        problema = _revisar_y_anotar(nombre, shutil.disk_usage(DESTINO).free)
        if problema:
            os.remove(os.path.join(DESTINO, nombre))
            if "no cabe" in problema:
                _no("No hay espacio en la PC del servidor para abrir ese respaldo. No se cambió nada.")
            _no("Esa copia está dañada y no se puede usar. No se cambió nada. " + _otra_igual(ident, nombre))
    print("El respaldo está en la PC del servidor y está bien.")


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
    if nombre in _estado()["fijados"]:
        _no("Ese respaldo está guardado para siempre. Quítale eso primero.")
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


def _cambiar_mundos(tmp, nombres, fecha):
    """Cada carpeta de `nombres` que trae el respaldo (ya en `tmp`) queda en lugar de la actual, que se guarda como
    NOMBRE-antes-de-restaurar-FECHA. Si algo falla, todo vuelve a como estaba."""
    hechos = []
    try:
        for n in nombres:
            nuevo, actual = os.path.join(tmp, n), os.path.join(SERVER, n)
            if not os.path.isdir(nuevo):
                continue
            antes, hubo = f"{actual}{APARTADO}{fecha}", os.path.lexists(actual)
            if hubo:
                _mover(actual, antes)
            hechos.append((nuevo, actual, antes, hubo))
            _mover(nuevo, actual)
    except OSError:
        for nuevo, actual, antes, hubo in reversed(hechos):
            if os.path.lexists(actual):
                _mover(actual, nuevo)
            if hubo:
                _mover(antes, actual)
        raise


def _quitar_apartados_viejos(nombres):
    """De las copias de antes de restaurar de cada carpeta quedan la mas nueva y las de esta semana (la fecha va en el nombre).
    Dejar solo la mas nueva borraba el mundo de verdad: quien restaura el respaldo equivocado, restaura otro enseguida."""
    limite = (datetime.now() - timedelta(days=APARTADO_DIAS)).strftime("%Y%m%d-%H%M%S")
    for n in nombres:
        copias = sorted(x for x in os.listdir(SERVER) if x.startswith(n + APARTADO))
        for vieja in copias[:-1]:
            if vieja[len(n + APARTADO):] < limite:
                shutil.rmtree(os.path.join(SERVER, vieja), ignore_errors=True)


class _SinEspacio(Exception):
    pass


def restaurar_windows(nombre):
    """Igual que restaurar.sh: solo cambia la carpeta del mundo (y en Paper la del Nether y el End); el mundo actual se guarda aparte."""
    ruta = _ruta_valida(nombre)
    import winsrv
    props = winsrv._props()
    mundo = (props.get("level-name") or "world").strip() or "world"
    if not re.fullmatch(r"[A-Za-z0-9_\- ]{1,60}", mundo):
        print("El nombre del mundo en server.properties es raro. No se cambió nada."); sys.exit(1)
    with _uno_a_la_vez():          # que el respaldo diario no copie un mundo a medio cambiar
        tmp = SERVER + "-restaurando"          # en el mismo disco: cambiar el mundo es solo cambiar nombres
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        try:
            _restaurar_desde(ruta, mundo, tmp, winsrv)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"Mundo restaurado desde {nombre}.")


def _sacar(ruta, nombres, tmp):
    """Saca del respaldo esas carpetas. _SinEspacio antes de escribir lo que ya no cabe en el disco."""
    raiz, cabe = os.path.basename(SERVER), shutil.disk_usage(tmp).free - MARGEN_DISCO
    prefijos = tuple(f"{raiz}/{n}" for n in nombres)

    def suyos(t):
        nonlocal cabe
        for m in t:
            if m.name in prefijos or m.name.startswith(tuple(p + "/" for p in prefijos)):
                cabe -= m.size
                if cabe < 0:
                    raise _SinEspacio()
                yield m
    with _abrir_respaldo(ruta, "sacar") as g, tarfile.open(fileobj=g, mode="r:") as t:
        t.extractall(tmp, members=suyos(t), filter="data")


def _restaurar_desde(ruta, mundo, tmp, winsrv):
    raiz = os.path.basename(SERVER)
    nombres = [mundo, f"{mundo}_nether", f"{mundo}_the_end"]          # en Paper el Nether y el End van aparte
    print("1/4 Revisando el respaldo...", flush=True)
    try:
        _sacar(ruta, nombres, tmp)
    except _SinEspacio:
        _no("No hay espacio en la PC del servidor para abrir ese respaldo. No se cambió nada.")
    except DANADO as e:
        _motivo(e)
        _no("No se pudo sacar el mundo del respaldo. No se cambió nada.")
    if not os.path.isfile(os.path.join(tmp, raiz, mundo, "level.dat")):
        print("El respaldo no tiene un mundo. No se cambió nada."); sys.exit(1)
    estaba = bool(winsrv.proceso())
    avance.decir("apagar")
    print("2/4 Apagando el servidor...", flush=True)
    if not winsrv.detener():
        print("No se pudo apagar el servidor. No se cambió nada."); sys.exit(1)
    fecha = datetime.now().strftime("%Y%m%d-%H%M%S")
    avance.decir("cambiar")
    print(f"3/4 Cambiando el mundo (el actual se guarda como {mundo}-antes-de-restaurar-{fecha})...", flush=True)
    try:
        _cambiar_mundos(os.path.join(tmp, raiz), nombres, fecha)
    except OSError as e:
        _motivo(e)
        _no("No se pudo cambiar el mundo. Quedó el de antes.")
    finally:
        if estaba:
            avance.decir("prender")
            print("4/4 Prendiendo el servidor...", flush=True)
            winsrv.prender()
    _quitar_apartados_viejos(nombres)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    args = avance.tomar_opcion(sys.argv[1:])
    if not WINDOWS:
        for _s in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(_s, _al_cerrar)
    if args == ["--lista"]:
        lista()
    elif args == ["--opciones"]:
        guardar_opciones(sys.stdin.buffer.read().decode("utf-8", "replace"))
    elif args == ["--lugares"]:
        cambiar_lugares(sys.stdin.buffer.read().decode("utf-8", "replace"))
    elif args[:1] == ["--traer"] and len(args) == 3:
        traer(args[1], args[2])
    elif args[:1] == ["--revisar"] and len(args) == 2:
        revisar_uno(args[1])
    elif args[:1] == ["--borrar"] and len(args) == 2:
        borrar(args[1])
    elif args[:1] == ["--restaurar"] and len(args) == 2 and WINDOWS:
        restaurar_windows(args[1])
    elif args == ["--reanudar"]:
        reanudar()
    elif args in ([], ["--diario"]):
        main(diario=bool(args))
    else:
        log("Uso: respaldo.py [--diario | --lista | --opciones | --lugares | --traer LUGAR ARCHIVO | --revisar ARCHIVO | --borrar ARCHIVO | --restaurar ARCHIVO]"); sys.exit(2)
