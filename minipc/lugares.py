#!/usr/bin/env python3
"""BlockHost - los lugares donde se copia cada respaldo: otra carpeta o disco, una USB, un disco de red, la carpeta de una nube o un servidor propio.

Lo usa respaldo.py, que es quien hace el respaldo y lo comprueba. Aqui se guarda la lista, se copia, se comprueba lo copiado,
se decide cuantos se quedan y se avisa si algo va mal. Cada lugar va por su lado: si uno falla, los demas terminan.

~/BlockHost/config.json    -> "respaldos": {"guardar": {"ultimos", "semanas", "meses"}, "lugares": [{"id", "ruta", "tipo", "nombre", "guardar"}]}
~/BlockHost/respaldos.json -> "lugares": {id: {"hora", "bien", "error", "archivo", "prueba", "copias"}}, "fijados": [archivo]
Un lugar "remoto" (nube.py) no es una carpeta: lo que tiene se anota al copiar, para no preguntarlo por internet cada vez.
"""
import contextlib
import errno
import glob
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import threading
import tarfile
import time
import zlib
from datetime import date

import avance
import nube
import perfil
from nube import NOMBRE_OK, Fallo

WINDOWS = os.name == "nt"
SEGUNDA, MARCA, DUENO = "novamc-respaldos", ".blockhost-lugar", ".blockhost-pc"
BLOQUE = 1 << 20
MARGEN_DISCO = 200 * BLOQUE
MAX_CONSERVAR, MAX_LUGARES = 60, 8
GUARDAR = {"ultimos": 7, "semanas": 4, "meses": 3}
LIMITES = {"ultimos": (1, MAX_CONSERVAR), "semanas": (0, 52), "meses": (0, 24)}
ID_OK = re.compile(r"[0-9a-f]{8}")
FUERA = {"usb", "red", "nube", "remoto"}          # si se dana esta PC, lo que hay ahi se salva
NO_CABEN = f"Puedes tener hasta {MAX_LUGARES} lugares. Quita uno para agregar otro."
RAROS = (OSError, ValueError, KeyError, TypeError, EOFError, zlib.error, tarfile.TarError)          # lo que puede fallar al leer un archivo o la respuesta de un servidor ajeno
DIAS_SIN_COPIA, DIAS_ENTRE_PRUEBAS, ESPERA_LUGAR_S = 3, 30, 4
NUBES = ("OneDrive", "Dropbox", "Google Drive", "GoogleDrive", "Nextcloud", "MEGA", "pCloudDrive", "Proton Drive", "iCloudDrive", "Box")
DRIVE = ("Mi unidad", "My Drive", "Meu Drive")          # como llama Google Drive a su carpeta segun el idioma


class Distinta(OSError):
    """La copia no quedo como el original."""


class Ilegible(OSError):
    """El archivo esta, pero no se pudo leer (lo tiene un antivirus, o se dano)."""


def motivo(e):
    """En palabras simples por que no se pudo; el detalle tecnico va aparte (stderr), para quien lo busque."""
    print(f"{type(e).__name__}: {e}", file=sys.stderr, flush=True)
    if isinstance(e, Fallo):
        return str(e)
    if getattr(e, "errno", None) in (errno.ENOSPC, errno.EDQUOT) or getattr(e, "winerror", None) == 112:
        return "El disco está lleno."
    if isinstance(e, Distinta):
        return "La copia no quedó igual que el original."
    if isinstance(e, PermissionError):
        return "No hay permiso para escribir ahí."
    return "Prueba otra vez."


# ---------------------------------------------------------------- archivos
def leer_json(ruta, estricto=False):
    """{} si no esta. `estricto`: si esta pero no se pudo leer, Ilegible: no es lo mismo que vacio."""
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
        e = TypeError(type(d).__name__)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as x:
        e = x
    if estricto:
        raise Ilegible(f"{os.path.basename(ruta)}: {type(e).__name__}: {e}")
    return {}


def guardar_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
        asegurar(f)
    os.replace(ruta + ".tmp", ruta)


@contextlib.contextmanager
def turno(ruta, espera=10):
    """Leer, cambiar y guardar un archivo sin que otro proceso guarde en medio. Si nadie suelta el turno, se sigue: peor seria no anotar."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".turno", "a+b") as f:
        fin = time.monotonic() + espera
        while not _tomar(f) and time.monotonic() < fin:
            time.sleep(0.05)
        yield


def _tomar(f):
    try:
        if WINDOWS:
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def asegurar(f):
    f.flush()
    os.fsync(f.fileno())


def nombres(carpeta):
    """Los respaldos de esa carpeta, del mas viejo al mas nuevo (la fecha va en el nombre)."""
    try:
        return sorted(n for n in os.listdir(carpeta) if NOMBRE_OK.match(n))
    except OSError:
        return []


def huella(ruta, copia=None, medidor=None):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(BLOQUE), b""):
            h.update(trozo)
            if medidor:
                medidor.suma(len(trozo))
            if copia:
                copia.write(trozo)
    return h.hexdigest()


def dentro(ruta, carpeta):
    ruta, carpeta = (os.path.normcase(os.path.realpath(r)) for r in (ruta, carpeta))
    return ruta == carpeta or ruta.startswith(carpeta.rstrip(os.sep) + os.sep)


# ---------------------------------------------------------------- cuantos se quedan
def guardar_ok(g, base=None):
    """{"ultimos", "semanas", "meses"} con numeros validos, o None si trae algo raro."""
    if not isinstance(g, dict) or set(g) - set(LIMITES):
        return None
    r = {**(base or GUARDAR), **g}
    return r if all(type(v) is int and LIMITES[k][0] <= v <= LIMITES[k][1] for k, v in r.items()) else None


def _fecha(nombre):
    m = NOMBRE_OK.match(nombre)
    try:
        return date(*map(int, m.groups()))
    except (AttributeError, ValueError):
        return None


def que_se_queda(todos, guardar, nuevo=None, fijados=(), danados=()):
    """Los nombres que no se borran: los ultimos, el mas nuevo de cada una de las ultimas semanas y meses, y los fijados.
    `nuevo` se acaba de comprobar y se queda siempre, aunque el reloj de la PC este mal. Uno danado no ocupa el lugar de uno bueno."""
    fijos = set(fijados) & set(todos)
    buenos = [n for n in sorted(todos) if n not in danados and n not in fijos and n != nuevo]
    cuantos = guardar["ultimos"] - (1 if nuevo else 0)
    quedan = set(buenos[-cuantos:] if cuantos > 0 else [])
    primero = min(quedan, default=None)
    if primero:          # un danado reciente se queda a la vista: la persona tiene que saber que fallo
        quedan |= {n for n in todos if n in danados and n > primero}
    con_fecha = [(n, f) for n in sorted({*buenos, *([nuevo] if nuevo else [])}) if (f := _fecha(n))]
    for cada, limite in ((lambda f: f.isocalendar()[:2], guardar["semanas"]), (lambda f: (f.year, f.month), guardar["meses"])):
        grupos = {cada(f): n for n, f in con_fecha}          # van en orden: queda el mas nuevo de cada grupo
        quedan |= {grupos[k] for k in sorted(grupos)[-limite:]} if limite else set()
    return quedan | fijos | ({nuevo} if nuevo else set())


def fijados_de(estado):
    """Los fijados, o None si no se sabe cuales son (ver Lugares.estado)."""
    return None if estado.get("ilegible") else estado["fijados"]


def rotar(donde, nuevo, guardar, fijados=(), danados=(), log=print):
    """`donde`: una carpeta, o lo que da Lugares.abrir(). `fijados` None: no se sabe cuales son, y no se borra nada."""
    if fijados is None:
        log("No borré respaldos viejos: no se pudo leer cuáles están guardados para siempre.")
        return
    donde = EnCarpeta(donde) if isinstance(donde, str) else donde
    todos = donde.nombres()
    for n in sorted(set(todos) - que_se_queda(todos, guardar, nuevo, fijados, danados)):
        try:
            donde.borrar(n)
            log(f"Borré un respaldo viejo: {n}")
        except OSError as e:
            log(f"No se pudo borrar un respaldo viejo ({n}): {e}")


class EnCarpeta:
    """Los respaldos de una carpeta. nube.EnNube hace lo mismo con un lugar de internet."""

    def __init__(self, carpeta, de_otra=None):
        self.carpeta = carpeta
        self.de_otra = de_otra          # donde copia otra PC en ese mismo disco: se ve y se trae, pero no se borra ni se cuenta

    def nombres(self):
        return nombres(self.carpeta)

    def copias(self):
        r, donde = [], {**{n: self.de_otra for n in (nombres(self.de_otra) if self.de_otra else [])}, **{n: self.carpeta for n in self.nombres()}}
        for n in sorted(donde):
            with contextlib.suppress(OSError):
                st = os.stat(os.path.join(donde[n], n))
                r.append({"archivo": n, "mb": round(st.st_size / 1e6, 1), "fecha": int(st.st_mtime)})
        return r

    def libre_gb(self):
        return round(shutil.disk_usage(self.carpeta).free / 1e9, 1)

    def subir(self, origen, archivo):
        copiar_a(origen, self.carpeta, archivo)

    def bajar(self, archivo, carpeta, paso="traer"):
        ruta = next((r for c in (self.carpeta, self.de_otra) if c and os.path.isfile(r := os.path.join(c, archivo))), None)
        if not ruta:
            raise Fallo("Ese respaldo ya no está ahí. Elige otro de la lista.")
        copiar_a(ruta, carpeta, archivo, paso)

    def borrar(self, archivo):
        os.remove(os.path.join(self.carpeta, archivo))


# ---------------------------------------------------------------- que hay en esta PC
def tipo_de(ruta):
    """usb, disco, red, nube o carpeta."""
    if ruta.startswith(("\\\\", "//")):
        return "red"
    casa, normal = os.path.expanduser("~"), os.path.normcase(os.path.abspath(ruta))
    if any(re.search(r"(^|[\\/])" + re.escape(n) + r"(?=$|[\\/ ])", os.path.relpath(ruta, casa) if dentro(ruta, casa) else ruta, re.I) for n in (*NUBES, *DRIVE)):
        return "nube"
    for d in discos():
        if d["tipo"] != "nube" and normal.startswith(os.path.normcase(os.path.abspath(d["ruta"]))):
            return d["tipo"]
    return "carpeta"


def disponibles():
    """Lo que se puede elegir con un toque: USB, otros discos, discos de red y carpetas de la nube."""
    casa = os.path.expanduser("~")
    nube = [os.environ.get("OneDrive") or "", *(c for n in NUBES for c in sorted(glob.glob(os.path.join(glob.escape(casa), n + "*"))))]
    vistas = {os.path.normcase(c): {"ruta": c, "tipo": "nube", "nombre": os.path.basename(c)} for c in reversed(nube) if c and os.path.isdir(c)}
    return list(reversed(vistas.values())) + discos()


def discos():
    return _discos_windows() if WINDOWS else _discos_linux()


def _discos_windows():
    import ctypes
    r, sistema = [], os.environ.get("SystemDrive", "C:")
    for letra in "ABDEFGHIJKLMNOPQRSTUVWXYZC":
        ruta = letra + ":\\"
        tipo = {2: "usb", 3: "disco", 4: "red"}.get(ctypes.windll.kernel32.GetDriveTypeW(ruta))
        if not tipo or letra + ":" == sistema or tipo != "red" and not os.path.isdir(ruta):
            continue
        drive = next((ruta + d for d in DRIVE if tipo == "disco" and os.path.isdir(ruta + d)), None)
        r.append({"ruta": drive, "tipo": "nube", "nombre": "Google Drive"} if drive else {"ruta": ruta, "tipo": tipo, "nombre": letra + ":"})
    return r


def _discos_linux():
    usuario = os.path.basename(os.path.expanduser("~"))
    red = _montajes_de_red()
    r = []
    for patron, tipo in ((f"/media/{usuario}/*", "usb"), (f"/run/media/{usuario}/*", "usb"), ("/mnt/*", "disco"), ("/media/*", "disco")):
        r += [{"ruta": c, "tipo": "red" if c in red else tipo, "nombre": os.path.basename(c)}
              for c in sorted(glob.glob(patron)) if os.path.ismount(c) and os.access(c, os.W_OK)]
    return r


def _montajes_de_red():
    try:
        with open("/proc/mounts", encoding="utf-8") as f:
            campos = [linea.split() for linea in f]
    except OSError:
        return set()
    return {c[1].replace("\\040", " ") for c in campos if len(c) > 2 and re.match(r"cifs|smb|nfs|fuse\.(sshfs|rclone|gvfsd)", c[2])}


def con_limite(funcion, segundos=None):
    """Un disco de red que no contesta puede dejar esperando un minuto: pasado el limite se sigue sin el. -> su respuesta o None"""
    r = []
    h = threading.Thread(target=lambda: r.append(funcion()), daemon=True)
    h.start()
    h.join(segundos or ESPERA_LUGAR_S)
    return r[0] if r else None


# ---------------------------------------------------------------- los lugares de un servidor
class Lugares:
    def __init__(self, p, log=print):
        self.log, self.ident = log, p.id
        self.server, self.destino = p.carpeta, p.respaldos
        self.secretos = nube.Secretos(p.datos)
        self._pc, self.pc_f = "", os.path.join(perfil.actual(ident=perfil.PRINCIPAL).datos, "pc.id")          # la misma para todos los servidores
        self.config_f, self.estado_f = os.path.join(p.datos, "config.json"), os.path.join(p.datos, "respaldos.json")

    @property
    def pc(self):
        self._pc = self._pc or _esta_pc(self.pc_f)
        return self._pc

    # --- lo que se eligio
    def _config(self):
        o = leer_json(self.config_f).get("respaldos")
        return o if isinstance(o, dict) else {}

    def escribir(self, cambios):
        with turno(self.config_f):          # la app y el respaldo diario pueden escribir a la vez
            if os.path.exists(self.config_f) and not leer_json(self.config_f):
                shutil.copyfile(self.config_f, self.config_f + ".danado")
            guardar_json(self.config_f, {**leer_json(self.config_f), "respaldos": {**self._config(), **cambios}})

    def guardar(self):
        """Cuantos se quedan en esta PC."""
        o = self._config()
        g = guardar_ok(o.get("guardar"))
        if g:
            return g
        n = o.get("conservar")          # de antes de que hubiera semanas y meses: justo lo que eligio la persona
        return {"ultimos": max(1, min(n, MAX_CONSERVAR)), "semanas": 0, "meses": 0} if type(n) is int else dict(GUARDAR)

    def todos(self):
        """Los lugares elegidos. Una "segunda carpeta" de antes cuenta como el primero."""
        o = self._config()
        lista = [x for x in o.get("lugares") or [] if isinstance(x, dict) and ID_OK.fullmatch(str(x.get("id"))) and isinstance(x.get("ruta"), str)] \
            if isinstance(o.get("lugares"), list) else []
        vieja = o.get("carpeta")
        if "lugares" not in o and isinstance(vieja, str) and vieja:
            lista = [{"id": hashlib.sha256(vieja.encode()).hexdigest()[:8], "ruta": vieja, "tipo": tipo_de(vieja), "nombre": vieja}]
        return [{**x, "tipo": x.get("tipo") or "carpeta", "nombre": x.get("nombre") or x["ruta"], "guardar": guardar_ok(x.get("guardar")) or self.guardar()} for x in lista]

    def uno(self, ident):
        return next((x for x in self.todos() if x["id"] == ident), None)

    def _guardar_todos(self, lista):
        self.escribir({"lugares": lista, "carpeta": next((x["ruta"] for x in lista if x["tipo"] != "remoto"), "")})
        vivos = {x["id"] for x in lista}
        self.anotar(lambda e: {"lugares": {k: v for k, v in e["lugares"].items() if k in vivos}})

    # --- como van
    def estado(self):
        """Con "ilegible": True si respaldos.json esta pero no se pudo leer: entonces no se sabe cuales estan fijados."""
        try:
            e, ilegible = leer_json(self.estado_f, estricto=True), {}
        except Ilegible as x:
            print(x, file=sys.stderr, flush=True)
            e, ilegible = {}, {"ilegible": True}
        bien = lambda k, clase: e.get(k) if isinstance(e.get(k), clase) else clase()
        return {**e, "version": 2, "revisados": bien("revisados", dict), "lugares": bien("lugares", dict),
                "fijados": [n for n in bien("fijados", list) if isinstance(n, str) and NOMBRE_OK.match(n)], **ilegible}

    def anotar(self, cambiar):
        """`cambiar(estado)` da lo que cambia. Se lee y se guarda en un solo turno: la app y el respaldo diario escriben aqui a la vez.
        -> False si no se anoto: lo que hay no se pudo leer, y escribir encima borraria la lista de fijados."""
        with turno(self.estado_f):
            e = self.estado()
            if e.get("ilegible"):
                self.log("No se pudo leer respaldos.json, así que no se anotó nada en él.")
                return False
            guardar_json(self.estado_f, {**e, **cambiar(e)})
        return True

    def _anotar_lugar(self, ident, **cambios):
        self.anotar(lambda e: {"lugares": {**e["lugares"], ident: {**(e["lugares"].get(ident) or {}), **cambios}}})

    # --- agregar y quitar
    def carpeta_de(self, lugar):
        """La carpeta de respaldos de ese lugar. La de cada servidor va aparte, y la de cada PC tambien: asi uno no borra los de otro."""
        c = self._comun(lugar)
        dueno = _dueno(c).get("pc")
        return c if dueno is None or dueno == self.pc else os.path.join(c, "pc-" + self.pc)

    def _comun(self, lugar):
        """La de siempre: es de la primera PC que copio ahi. Las demas usan una dentro."""
        c = lugar["ruta"]
        c = c if os.path.basename(os.path.normpath(c)) == SEGUNDA else os.path.join(c, SEGUNDA)
        return c if self.ident == "principal" else os.path.join(c, self.ident)

    def apartar(self, lugar):
        """La carpeta de esta PC en ese lugar, ya creada; None si no esta conectado. Se toma con turno: dos PCs pueden llegar a la vez."""
        c, marca = self._comun(lugar), lugar.get("marca")
        if not os.path.isdir(c) or marca and _leer_marca(os.path.join(c, MARCA)) != marca:
            return None
        if not os.path.lexists(os.path.join(c, DUENO)):
            with turno(os.path.join(c, DUENO)), contextlib.suppress(FileExistsError):
                # antes de esto varias PCs podian copiar aqui: lo que no es de esta no se borra nunca
                huellas = (self.estado()["lugares"].get(lugar.get("id")) or {}).get("huellas") or {}
                ajenos = [n for n in nombres(c) if n not in huellas and not _mismo_tamano(os.path.join(c, n), os.path.join(self.destino, n))]
                with open(os.path.join(c, DUENO), "x", encoding="utf-8") as f:
                    json.dump({"pc": self.pc, "ajenos": ajenos}, f)
                    asegurar(f)
        mia = self.carpeta_de(lugar)
        if mia != c:
            os.makedirs(mia, exist_ok=True)
            if marca:
                with open(os.path.join(mia, MARCA), "w", encoding="utf-8") as f:
                    f.write(marca)
        return mia

    def sin_borrar(self, carpeta):
        """Los que una rotacion ahi no toca: los fijados y los que dejo otra PC. None si no se sabe (ver fijados_de)."""
        fijados = fijados_de(self.estado())
        return None if fijados is None else [*fijados, *(n for n in _dueno(carpeta).get("ajenos") or [] if isinstance(n, str))]

    def preparar(self, ruta):
        """Comprueba que se puede escribir ahi y crea la carpeta de respaldos. -> "" o que esta mal."""
        if not isinstance(ruta, str) or not os.path.isabs(ruta) or len(ruta) > 400 or re.search(r"[\x00-\x1f]", ruta):
            return "Escribe la carpeta completa, por ejemplo " + ("D:\\Respaldos." if WINDOWS else "/media/usb.")
        if not con_limite(lambda: os.path.isdir(ruta)):
            return "No encontré esa carpeta en la PC del servidor. Créala o conecta el disco."
        destino = self._comun({"ruta": ruta})
        if dentro(destino, self.server) or dentro(destino, self.destino):
            return "Elige una carpeta fuera del servidor y de los respaldos."
        try:
            os.makedirs(destino, exist_ok=True)
            destino = self.apartar({"ruta": ruta})
            prueba = os.path.join(destino, ".prueba-blockhost")
            with open(prueba, "w") as f:
                f.write("x")
            os.remove(prueba)
        except OSError as e:
            return f"No se puede escribir en esa carpeta. {motivo(e)}"
        return ""

    def poner(self, lugar):
        """Agrega un lugar, o cambia cuantos guarda uno que ya esta. -> "" o que esta mal"""
        lista = self.todos()
        if lugar.get("id"):
            viejo = self.uno(lugar["id"])
            g = guardar_ok(lugar.get("guardar"), viejo and viejo["guardar"])
            if not viejo:
                return "Ese lugar ya no está. Vuelve a abrir la lista."
            if not g:
                return "Escribe cuántos respaldos guardar: al menos 1."
            self._guardar_todos([{**x, "guardar": g} if x["id"] == viejo["id"] else x for x in lista])
            return ""
        if lugar.get("clase"):
            return self._poner_remoto(lugar, lista)
        ruta = lugar.get("ruta")
        problema = self.preparar(ruta)
        if problema:
            return problema
        if any(os.path.normcase(os.path.realpath(self.carpeta_de(x))) == os.path.normcase(os.path.realpath(self.carpeta_de({"ruta": ruta}))) for x in lista):
            return "Ese lugar ya está en la lista."
        if len(lista) >= MAX_LUGARES:
            return NO_CABEN
        g = guardar_ok(lugar.get("guardar") or {})
        if not g:
            return "Escribe cuántos respaldos guardar: al menos 1."
        conocido = next((d for d in disponibles() if os.path.normcase(d["ruta"]) == os.path.normcase(ruta)), None)
        nuevo = {"id": os.urandom(4).hex(), "ruta": ruta, "tipo": conocido["tipo"] if conocido else tipo_de(ruta), "nombre": conocido["nombre"] if conocido else ruta, "guardar": g}
        if nuevo["tipo"] == "usb":
            raiz = next((d["ruta"] for d in discos() if d["tipo"] == "usb" and dentro(ruta, d["ruta"])), ruta)
            nuevo.update(marca=self._marcar(nuevo), dentro=os.path.relpath(ruta, raiz))
        self._guardar_todos([*lista, nuevo])
        return ""

    def _poner_remoto(self, lugar, lista):
        """Nextcloud, un servidor propio o S3: solo se agrega si se pudo escribir ahi de verdad."""
        if len(lista) >= MAX_LUGARES:
            return NO_CABEN
        ident = os.urandom(4).hex()
        try:
            visto, secreto = nube.revisar(lugar)
            if any(x["ruta"] == visto["ruta"] for x in lista):
                return "Ese lugar ya está en la lista."
            if visto["clase"] == "sftp":
                nube.anotar_servidor(secreto, self.secretos.conocidos(ident))
            nuevo = {**visto, "id": ident, "tipo": "remoto", "guardar": dict(GUARDAR)}
            self.secretos.poner(ident, secreto)
            hay = nube.EnNube(nuevo, self.secretos, self.ident).probar_y_ver()
        except RAROS as e:
            self.secretos.quitar(ident)
            return motivo(e)
        self._guardar_todos([*lista, nuevo])
        self._anotar_lugar(ident, **self._visto(hay))
        return ""

    def candado(self, ident, clave):
        """Desde ahora lo que se copie ahi va cifrado con esa contrasena. -> "" o que esta mal"""
        lugar = self.uno(ident)
        if not lugar or lugar["tipo"] not in ("nube", "remoto"):
            return "Ese lugar ya no está. Vuelve a abrir la lista."
        if not isinstance(clave, str) or not nube.MIN_CANDADO <= len(clave) <= 200 or clave != clave.strip() or not clave.isprintable():
            return "Escribe una contraseña de 8 letras o más, sin espacios al principio ni al final."
        antes, bien = self.secretos.de(ident), False
        self.secretos.poner(ident, {**antes, "candado": clave})
        try:
            donde = self.abrir({**lugar, "candado": True})
            if not donde:
                raise Fallo("Ese lugar no está conectado. Conéctalo y prueba otra vez.")
            hay = donde.probar_y_ver()          # si ahi ya hay copias con otra contrasena, falla al leerlas
            if hay["copias"]:
                donde.comprobar_clave(hay["copias"][-1]["archivo"])
            self._guardar_todos([{**x, "candado": True} if x["id"] == ident else x for x in self.todos()])
            bien = True
        except RAROS as e:
            return motivo(e)
        finally:          # pase lo que pase, no queda una contrasena guardada que la pantalla no diga
            if not bien:
                self.secretos.poner(ident, antes) if antes else self.secretos.quitar(ident)
        self._anotar_lugar(ident, archivo=None, **self._visto(hay))
        return ""

    @staticmethod
    def _visto(hay):
        return {"copias": hay["copias"][-MAX_CONSERVAR:], "libre_gb": hay["libre_gb"]}

    def quitar(self, ident):
        """Deja de copiar ahi. Lo que ya hay en ese lugar no se borra."""
        self.secretos.quitar(ident)
        self._guardar_todos([x for x in self.todos() if x["id"] != ident])

    def _marcar(self, lugar):
        """Una USB cambia de letra segun donde se conecte: con su marca se la encuentra, y no se escribe en otra."""
        ruta = os.path.join(self.carpeta_de(lugar), MARCA)
        try:
            with open(ruta, "x", encoding="utf-8") as f:
                f.write(os.urandom(8).hex())
        except FileExistsError:
            pass
        except OSError as e:
            motivo(e)
            return ""
        return _leer_marca(ruta)

    def encontrar(self, lugar):
        """La carpeta de ese lugar si esta conectado; None si no."""
        marca = lugar.get("marca")
        c = self.carpeta_de(lugar)
        if not marca:
            return c if os.path.isdir(c) else None
        carpetas = [self.carpeta_de(x) for x in self._donde_puede_estar(lugar)]
        return next((x for x in carpetas if _leer_marca(os.path.join(x, MARCA)) == marca), None)

    @staticmethod
    def _donde_puede_estar(lugar):
        """Una USB, en la letra que tenga hoy."""
        otras = [os.path.normpath(os.path.join(d["ruta"], lugar.get("dentro") or ".")) for d in discos() if d["tipo"] == "usb"] if lugar.get("marca") else []
        return [{**lugar, "ruta": r} for r in (lugar["ruta"], *otras)]

    def abrir(self, lugar):
        """Por donde se llega a ese lugar: EnCarpeta o EnNube. None si no esta conectado."""
        if lugar["tipo"] == "remoto":
            return nube.EnNube(lugar, self.secretos, self.ident)
        carpeta = self.encontrar(lugar)
        if carpeta and lugar.get("candado"):
            return nube.EnNube(lugar, self.secretos, self.ident, carpeta)
        return self._en_carpeta(carpeta) if carpeta else None

    def _en_carpeta(self, carpeta):
        return EnCarpeta(carpeta, os.path.dirname(carpeta) if os.path.basename(carpeta) == "pc-" + self.pc else None)

    # --- copiar
    def copiar(self, lugar, archivo, preparado, otra_vez=False):
        """`preparado(lugar)` da el archivo que toca copiar ahi (a una nube va sin contrasenas). Si ya esta, no se repite. -> "" o que fallo"""
        error, antes = "", self.estado()["lugares"].get(lugar["id"]) or {}
        try:
            if lugar["tipo"] != "remoto":
                next(filter(None, map(self.apartar, self._donde_puede_estar(lugar))), None)
            donde = self.abrir(lugar)
            if not donde:          # no se crea: seria escribir en este disco con la USB desconectada
                raise Fallo(f"No encontré {como_se_llama(lugar)}. Conéctalo o quítalo de la lista.")
            hay, mias = donde.nombres(), antes.get("huellas") or {}
            if lugar["tipo"] == "remoto" and archivo in hay and archivo not in mias:
                raise Fallo(f"En {como_se_llama(lugar)} ya copia otra PC. Usa otra carpeta para esta.")
            if otra_vez or antes.get("archivo") != archivo or archivo not in hay:
                listo = preparado(lugar)
                donde.subir(listo, archivo)
                self._anotar_lugar(lugar["id"], huellas={**{n: h for n, h in mias.items() if n in hay}, archivo: huella(listo)})
                self.log(f"También lo copié en {como_se_llama(lugar)}")
            if lugar["tipo"] == "remoto":          # ahi no hay carpeta por PC: solo se borra lo que se sabe que puso esta
                fijados = fijados_de(self.estado())
                quedan = None if fijados is None else [*fijados, *(set(hay) - set(mias))]
            else:
                quedan = self.sin_borrar(self.encontrar(lugar))
            rotar(donde, archivo, lugar["guardar"], quedan, log=self.log)
            if isinstance(donde, nube.EnNube):
                self._anotar_lugar(lugar["id"], **self._visto({"copias": donde.copias(), "libre_gb": donde.libre_gb()}))
        except RAROS as e:          # cada lugar va por su lado: con lo que sea que falle uno, los demas siguen
            error = motivo(e) if isinstance(e, Fallo) else f"No se pudo copiar en {como_se_llama(lugar)}. {motivo(e)}"
            self.log(error)
        cambios = {"hora": int(time.time()), "bien": not error, "error": error}
        self._anotar_lugar(lugar["id"], **cambios, **({} if error else {"archivo": archivo, "copiado": cambios["hora"]}))
        return error

    def probar_si_toca(self, revisar, ahora=None):
        """Una vez al mes se lee entero el respaldo mas nuevo de cada lugar: un disco viejo puede danarlo sin que nadie se entere."""
        ahora = int(ahora or time.time())
        for x in self.todos():
            e = self.estado()["lugares"].get(x["id"]) or {}
            desde = (e.get("prueba") or {}).get("hora") or e.get("primera") or 0
            if not desde:          # recien agregado: lo que se copia hoy ya se comprobo
                self._anotar_lugar(x["id"], primera=ahora)
            elif ahora - desde >= DIAS_ENTRE_PRUEBAS * 86400:
                try:
                    self._probar(x, revisar, ahora)
                except RAROS as fallo:          # sin conectar o sin internet: se prueba manana
                    self.log(f"No se pudo probar {como_se_llama(x)}. {motivo(fallo)}")

    def _probar(self, lugar, revisar, ahora):
        donde = self.abrir(lugar)
        hay = donde.nombres() if donde else []
        if not hay:
            return
        if isinstance(donde, EnCarpeta):
            problema = revisar(os.path.join(donde.carpeta, hay[-1]), paso="segunda")
        else:
            aparte = os.path.join(self.destino, ".prueba")
            shutil.rmtree(aparte, ignore_errors=True)
            os.makedirs(aparte)
            try:
                donde.bajar(hay[-1], aparte, paso="segunda")
                problema = revisar(os.path.join(aparte, hay[-1]))
            finally:
                shutil.rmtree(aparte, ignore_errors=True)
        self._anotar_lugar(lugar["id"], prueba={"hora": ahora, "bien": not problema, "archivo": hay[-1]}, **({"archivo": None} if problema else {}))
        self.log(f"Prueba del mes en {como_se_llama(lugar)}: " + (f"dañado ({problema})" if problema else "bien"))

    # --- lo que hay en cada uno
    def ver(self):
        """La lista para la pantalla: cada lugar con su ultima copia, su espacio y sus respaldos."""
        estado, r = self.estado()["lugares"], {}
        lista = self.todos()

        def mirar(x):
            if x["tipo"] == "remoto" or x.get("candado"):
                e = estado.get(x["id"]) or {}
                buenas = [c for c in e.get("copias") or [] if isinstance(c, dict) and NOMBRE_OK.match(str(c.get("archivo")))]
                return {"conectado": x["tipo"] == "remoto" or bool(self.encontrar(x)), "libre_gb": e.get("libre_gb"), "copias": buenas[::-1]}
            carpeta = self.encontrar(x)
            if not carpeta:
                return {"conectado": False}
            donde = self._en_carpeta(carpeta)
            return {"conectado": True, "libre_gb": donde.libre_gb(), "copias": donde.copias()[::-1]}
        hilos = [threading.Thread(target=lambda x=x: r.update({x["id"]: con_limite(lambda: mirar(x))}), daemon=True) for x in lista]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        sin_lista = lambda e: e and {k: v for k, v in e.items() if k not in ("copias", "libre_gb", "huellas")}
        return [{**{k: x[k] for k in ("id", "ruta", "tipo", "nombre", "guardar")}, "candado": bool(x.get("candado")), "conectado": False, "copias": [], "fuera": x["tipo"] in FUERA,
                 **(r.get(x["id"]) or {}), "estado": sin_lista(estado.get(x["id"]))} for x in lista]

    def traer(self, ident, archivo):
        """Copia a esta PC un respaldo que solo esta en un lugar, comprobado. -> "" o que fallo"""
        lugar = self.uno(ident)
        try:
            donde = lugar and self.abrir(lugar)
            if not donde:
                return "Ese lugar no está conectado. Conéctalo y prueba otra vez."
            os.makedirs(self.destino, exist_ok=True)
            donde.bajar(archivo, self.destino)
            guardada = ((self.estado()["lugares"].get(ident) or {}).get("huellas") or {}).get(archivo)
            if guardada and guardada != huella(os.path.join(self.destino, archivo)):
                os.remove(os.path.join(self.destino, archivo))
                return "Ese respaldo ya no es el que BlockHost guardó ahí: alguien lo cambió o se dañó. No se usó. Elige otro de la lista."
        except Fallo as e:
            return motivo(e)
        except RAROS as e:
            return f"No se pudo traer el respaldo. {motivo(e)}"
        return ""


def _esta_pc(ruta):
    """Un nombre para esta PC que no se repite. Se inventa la primera vez."""
    for _ in range(2):
        with contextlib.suppress(OSError), open(ruta, encoding="utf-8") as f:
            ident = f.read(20).strip()
            if ID_OK.fullmatch(ident):
                return ident
        with contextlib.suppress(OSError):
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            tmp = f"{ruta}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(os.urandom(4).hex())
                asegurar(f)
            os.replace(tmp, ruta)
    return hashlib.sha256(platform.node().encode()).hexdigest()[:8]          # no se pudo guardar: al menos, siempre el mismo


def _mismo_tamano(a, b):
    """Dos PCs respaldan a la misma hora: que se llame igual no dice que sea el mismo."""
    try:
        return os.path.getsize(a) == os.path.getsize(b)
    except OSError:
        return False


def _dueno(carpeta):
    """{} si nadie la ha tomado. Si no se entiende lo que dice, es de otra PC: es lo que no borra nada."""
    try:
        with open(os.path.join(carpeta, DUENO), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("pc"), str) else {"pc": "?"}
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (OSError, ValueError):
        return {"pc": "?"}


def como_se_llama(lugar):
    n = lugar["nombre"]
    return {"usb": f"la USB {n}", "disco": f"el disco {n}", "red": f"el disco de red {n}"}.get(lugar["tipo"], n)


def _leer_marca(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return f.read(64).strip()
    except (OSError, UnicodeDecodeError):
        return ""


def copiar_a(origen, carpeta, archivo, paso="segunda"):
    """Copia, vuelve a leer lo copiado y solo entonces le pone su nombre. OSError si no quedo igual."""
    parcial, pesa = os.path.join(carpeta, archivo + ".parcial"), os.path.getsize(origen)
    for viejo in glob.glob(os.path.join(glob.escape(carpeta), "novamc-*.parcial")):
        if os.path.abspath(viejo) != os.path.abspath(origen):
            os.remove(viejo)
    libre = shutil.disk_usage(carpeta).free
    if libre < pesa + BLOQUE:
        raise Fallo(f"No cabe otro respaldo: quedan {libre / 1e9:.1f} GB y hacen falta {pesa / 1e9:.1f} GB. Guarda menos ahí o borra algo.")
    try:
        medidor = avance.Medidor(paso, 2 * pesa)          # se copia y luego se vuelve a leer
        with open(parcial, "wb") as f:
            original = huella(origen, f, medidor)
            asegurar(f)
        if huella(parcial, medidor=medidor) != original:
            raise Distinta()
        with contextlib.suppress(OSError):          # la fecha es la del respaldo, no la de la copia; hay discos que no dejan ponerla
            os.utime(parcial, (os.path.getatime(origen), os.path.getmtime(origen)))
        os.replace(parcial, os.path.join(carpeta, archivo))
    except OSError:
        with contextlib.suppress(OSError):          # si el disco se desconecto tampoco se puede borrar: se borra la proxima vez
            os.remove(parcial)
        raise


def salud(lista, estado, ahora=None):
    """Lo que hay que saber de los respaldos. `lista`: lo de Lugares.todos(). Solo lee lo ya anotado: se llama a cada rato.
    -> [{"nivel", "titulo", "texto", "lugar"}]"""
    ahora, r = ahora or time.time(), []
    anotado = {x["id"]: (estado.get("lugares") or {}).get(x["id"]) or {} for x in lista}
    for x in lista:
        e = anotado[x["id"]]
        if e.get("bien") is False:
            r.append({"nivel": "AVISO", "titulo": f"No se pudo copiar en {como_se_llama(x)}", "texto": e.get("error") or "", "lugar": x["id"]})
        if (e.get("prueba") or {}).get("bien") is False:
            r.append({"nivel": "AVISO", "titulo": f"Hay un respaldo dañado en {como_se_llama(x)}", "texto": "Se copia otra vez en el próximo respaldo. Revisa ese disco.", "lugar": x["id"]})
    fuera = [x for x in lista if x["tipo"] in FUERA]
    ultima = max((anotado[x["id"]].get("copiado") or 0 for x in fuera), default=0)
    if fuera and ultima and ahora - ultima > DIAS_SIN_COPIA * 86400:
        r.insert(0, {"nivel": "AVISO", "titulo": f"Llevas {int((ahora - ultima) / 86400)} días sin una copia fuera de la PC del servidor",
                     "texto": "Si se daña el disco, perderías lo de esos días. Conecta el lugar o agrega otro.", "lugar": ""})
    return r
