#!/usr/bin/env python3
"""Leer y escribir en la carpeta del servidor sin salir de ella.

Los mods corren encerrados, pero la carpeta del servidor es suya: pueden dejar ahi un enlace a algo que ellos no alcanzan (las llaves
de la persona, los programas de BlockDeck). BlockDeck no corre encerrado: si lo siguiera, leeria o escribiria afuera por ellos.
Lo que BlockDeck lee o escribe ahi pasa por este archivo:

  - `base` es la carpeta del servidor (u otra que se de como limite). Ella si puede ser un enlace: la elige la persona, y el mod no
    puede cambiarla. De ahi para adentro no se sigue ninguno, ni en el nombre final ni en una carpeta de en medio.
  - Las carpetas quedan abiertas mientras se usan, para que no las cambien por un enlace despues de mirarlas.
  - Se escribe en un archivo aparte, con un nombre al azar que no existia, y se cambia de golpe: queda el de antes o el nuevo, nunca medio.
    En Linux ese archivo se hace fuera de la carpeta del servidor. En Windows (y si la carpeta esta en otro disco) se hace adentro:
    uno movido desde afuera conserva sus permisos, y Minecraft encerrado no podria abrirlo.

  enlaces.py leer RUTA MAXIMO          el archivo en base64 (nada si no esta)
  enlaces.py escribir RUTA             lo que llega por la entrada, en base64
  enlaces.py copiar DE A               copia un archivo. Dice si habia; si no, borra A
  enlaces.py mover DE A                le cambia el nombre, si esta
  enlaces.py borrar RUTA               si esta
  enlaces.py privado                   los archivos con contrasenas quedan solo para su dueno
Las rutas son desde la carpeta del servidor. Contesta {"ok": ...} en JSON.
"""
import base64
import contextlib
import functools
import json
import os
import secrets
import shutil
import stat
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perfil  # noqa: E402

WINDOWS = os.name == "nt"
TROZO = 1 << 20
TEMPORALES = ".temporales"          # dentro de ~/BlockHost, que los mods no pueden tocar


class Enlace(OSError):
    """Hay un enlace (o algo que no es un archivo normal) donde deberia haber un archivo o una carpeta."""


def _malo(nombre):
    return Enlace(f"'{nombre}' no es un archivo o carpeta normal. No se tocó.")


def _partes(ruta, base):
    """(la base de verdad, [carpeta, ..., nombre]). La ruta tiene que quedar dentro de la base."""
    real = os.path.realpath(base)
    ruta = os.path.abspath(os.path.join(base, ruta))
    for b in (os.path.abspath(base), real):
        try:
            partes = os.path.relpath(ruta, b).split(os.sep)
        except ValueError:          # otro disco de Windows
            continue
        if partes[0] not in (os.pardir, os.curdir) and not (WINDOWS and any(":" in p for p in partes)):
            return real, partes
    raise Enlace(f"'{os.path.basename(ruta)}' está fuera de la carpeta del servidor. No se tocó.")


# ---------------------------------------------------------------- Linux: cada carpeta se abre desde la de arriba
class _CarpetaLinux:
    def __init__(self, base, partes, crear):
        abrir = os.O_RDONLY | os.O_DIRECTORY
        self.fd = os.open(base, abrir)
        try:
            for p in partes:
                if crear:
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(p, 0o755, dir_fd=self.fd)
                if self.es_enlace(p):
                    raise _malo(p)
                nueva = os.open(p, abrir | os.O_NOFOLLOW, dir_fd=self.fd)
                os.close(self.fd)
                self.fd = nueva
        except BaseException:
            self.cerrar()
            raise

    def cerrar(self):
        os.close(self.fd)

    def mirar(self, nombre):
        return os.lstat(nombre, dir_fd=self.fd)

    def es_enlace(self, nombre):
        return stat.S_ISLNK(self.mirar(nombre).st_mode)

    def abrir(self, nombre):
        return os.open(nombre, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)          # un tubo dejaria esperando para siempre

    def anexar(self, nombre):
        return os.open(nombre, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644, dir_fd=self.fd)

    def borrar(self, nombre):
        os.unlink(nombre, dir_fd=self.fd)

    def permisos(self, nombre, modo):
        fd = self.abrir(nombre)
        try:
            if stat.S_IFMT(os.fstat(fd).st_mode) not in (stat.S_IFREG, stat.S_IFDIR):
                raise _malo(nombre)
            os.fchmod(fd, modo)          # a lo que se abrio: aunque ahora pongan un enlace con ese nombre
        finally:
            os.close(fd)

    def mover(self, nombre, otra, nuevo):
        os.replace(nombre, nuevo, src_dir_fd=self.fd, dst_dir_fd=otra.fd)

    def poner(self, nombre, llenar, modo):
        """`llenar(f)` escribe el contenido en un archivo aparte, y ese pasa a llamarse `nombre`."""
        aparte = _aparte(self.fd)
        fd, tmp = self.fd if aparte is None else aparte, f".{secrets.token_hex(12)}.nuevo"
        try:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd), "wb") as f:
                try:
                    llenar(f)
                    f.flush()
                    os.fchmod(f.fileno(), modo)
                    os.fsync(f.fileno())
                    os.replace(tmp, nombre, src_dir_fd=fd, dst_dir_fd=self.fd)
                except BaseException:
                    os.unlink(tmp, dir_fd=fd)
                    raise
        finally:
            if aparte is not None:
                os.close(aparte)


def _aparte(fd):
    """La carpeta de los archivos a medio escribir, fuera de la del servidor. None si no esta en el mismo disco (no se podria cambiar de golpe)."""
    if os.geteuid() == 0:          # quedaria siendo de root en la carpeta de la persona
        return None
    carpeta = os.path.join(perfil.comun(), TEMPORALES)
    try:
        os.makedirs(carpeta, mode=0o700, exist_ok=True)
        aparte = os.open(carpeta, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return None
    if os.fstat(aparte).st_dev == os.fstat(fd).st_dev:
        return aparte
    os.close(aparte)
    return None


# ---------------------------------------------------------------- Windows: mientras una carpeta esta abierta sin "compartir borrar", nadie la quita ni la renombra
REPARSE, SUSTITUTO = 0x400, 0x20000000          # un enlace o una union de carpetas lleva los dos; un archivo de OneDrive, solo el primero


class _CarpetaWindows:
    def __init__(self, base, partes, crear):
        self.asas, self.ruta = [], base
        try:
            self.asas.append(_asa(base))
            for p in partes:
                self.ruta = os.path.join(self.ruta, p)
                if crear:
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(self.ruta)
                self.asas.append(_asa(self.ruta))
                self.revisar()
        except BaseException:
            self.cerrar()
            raise

    def cerrar(self):
        while self.asas:
            _k32().CloseHandle(self.asas.pop())

    def revisar(self):
        """Una carpeta vacia se puede volver enlace aunque este abierta: se mira otra vez cuando ya tiene algo adentro."""
        if any(map(_es_sustituto, self.asas[1:])):
            raise _malo(os.path.basename(self.ruta))

    def _de(self, nombre):
        return os.path.join(self.ruta, nombre)

    def mirar(self, nombre):
        return os.lstat(self._de(nombre))

    def es_enlace(self, nombre):
        s = self.mirar(nombre)
        return bool(s.st_file_attributes & REPARSE and s.st_reparse_tag & SUSTITUTO)

    def abrir(self, nombre):
        import msvcrt
        asa = _asa(self._de(nombre), compartir=7)
        try:
            if _es_sustituto(asa):
                raise _malo(nombre)
            self.revisar()
            return msvcrt.open_osfhandle(asa, os.O_RDONLY | os.O_BINARY)
        except BaseException:
            _k32().CloseHandle(asa)
            raise

    def anexar(self, nombre):
        import msvcrt
        asa = _asa(self._de(nombre), compartir=7, acceso=0x80 | 0x4, crear=True)          # mirar sus datos y agregar al final, nada mas
        try:
            if _es_sustituto(asa):
                raise _malo(nombre)
            self.revisar()
            return msvcrt.open_osfhandle(asa, os.O_APPEND | os.O_BINARY)
        except BaseException:
            _k32().CloseHandle(asa)
            raise

    def borrar(self, nombre):
        self.revisar()
        os.remove(self._de(nombre))

    def permisos(self, nombre, modo):
        """En Windows no hay de estos permisos: ahi el que no deja leer es el encierro."""
        self.mirar(nombre)

    def mover(self, nombre, otra, nuevo):
        self.revisar()
        otra.revisar()
        os.replace(self._de(nombre), otra._de(nuevo))

    def poner(self, nombre, llenar, modo):
        tmp = self._de(f".{secrets.token_hex(12)}.nuevo")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_BINARY)
        try:
            with open(fd, "wb") as f:
                self.revisar()          # antes de escribir nada
                llenar(f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self._de(nombre))
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            raise


@functools.lru_cache(None)
def _k32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.GetFileInformationByHandleEx.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    return k


def _asa(ruta, compartir=3, acceso=0x80000000, crear=False):
    """Abre un archivo o carpeta para leer, y si es un enlace, el enlace mismo. compartir: 1 leer, 2 escribir, 4 borrar."""
    import ctypes
    larga = "\\\\?\\" + ruta if len(ruta) > 240 and not ruta.startswith("\\\\") else ruta
    asa = _k32().CreateFileW(larga, acceso, compartir, None, 4 if crear else 3, 0x02000000 | 0x00200000, None)
    if asa in (None, ctypes.c_void_p(-1).value):
        e = ctypes.WinError(ctypes.get_last_error())
        e.filename = ruta
        raise e
    return asa


def _es_sustituto(asa):
    import ctypes
    from ctypes import wintypes
    d = (wintypes.DWORD * 2)()          # atributos y clase de enlace (FileAttributeTagInfo)
    if not _k32().GetFileInformationByHandleEx(asa, 9, d, ctypes.sizeof(d)):
        raise ctypes.WinError(ctypes.get_last_error())
    return bool(d[0] & REPARSE and d[1] & SUSTITUTO)


# ---------------------------------------------------------------- lo que usan los demas
@contextlib.contextmanager
def _en(ruta, base, crear=False):
    """(carpeta abierta, nombre) de una ruta de adentro de `base`."""
    real, partes = _partes(ruta, base)
    if crear:
        os.makedirs(real, exist_ok=True)
    carpeta = (_CarpetaWindows if WINDOWS else _CarpetaLinux)(real, partes[:-1], crear)
    try:
        yield carpeta, partes[-1]
    finally:
        carpeta.cerrar()


@contextlib.contextmanager
def abrir(ruta, base):
    """Un archivo normal de adentro de `base`, para leerlo en bytes."""
    with _en(ruta, base) as (c, nombre):
        if c.es_enlace(nombre):
            raise _malo(nombre)
        if stat.S_ISDIR(c.mirar(nombre).st_mode):
            raise IsADirectoryError(nombre)
        f = open(c.abrir(nombre), "rb")
    with f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise _malo(nombre)
        yield f


def anexar(ruta, base):
    """El archivo abierto para agregarle al final (lo crea si no esta)."""
    with _en(ruta, base, crear=True) as (c, nombre):
        with contextlib.suppress(FileNotFoundError):
            if c.es_enlace(nombre):
                raise _malo(nombre)
        f = open(c.anexar(nombre), "ab")
    if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
        f.close()
        raise _malo(nombre)
    return f


def leer(ruta, base, maximo=None):
    """Los bytes del archivo; con `maximo`, solo los primeros."""
    with abrir(ruta, base) as f:
        return f.read() if maximo is None else f.read(maximo)


def leer_texto(ruta, base, errors="strict"):
    return leer(ruta, base).decode("utf-8", errors).replace("\r\n", "\n").replace("\r", "\n")


def final(ruta, base, maximo):
    """El final de un registro, que puede medir cualquier cosa. Si se corta, empieza en una linea entera."""
    with abrir(ruta, base) as f:
        largo = os.fstat(f.fileno()).st_size
        f.seek(max(0, largo - maximo))
        datos = f.read(maximo)
    return datos if largo <= maximo else datos.partition(b"\n")[2]


def crear(ruta, base, llenar, modo=None):
    """`llenar(f)` escribe el contenido; el archivo solo cambia cuando termina bien. Sin `modo` conserva los permisos que tenia."""
    with _en(ruta, base, crear=True) as (c, nombre):
        try:
            if c.es_enlace(nombre):
                raise _malo(nombre)
            modo = modo or c.mirar(nombre).st_mode & 0o777
        except FileNotFoundError:
            modo = modo or 0o644
        c.poner(nombre, llenar, modo)


def escribir(ruta, datos, base, modo=None):
    """Crea o cambia el archivo entero."""
    crear(ruta, base, lambda f: f.write(datos), modo)


def copiar(de, a, base):
    """Copia un archivo a otro, los dos dentro de `base`."""
    with abrir(de, base) as f:
        crear(a, base, lambda g: shutil.copyfileobj(f, g, TROZO), os.fstat(f.fileno()).st_mode & 0o777)


def traer(origen, a, base):
    """Pone en `base` un archivo de una carpeta de BlockDeck."""
    with open(origen, "rb") as f:
        crear(a, base, lambda g: shutil.copyfileobj(f, g, TROZO))


def existe(ruta, base):
    """Hay un archivo normal ahi. Con un enlace falla: no se puede decir que no hay nada."""
    try:
        with abrir(ruta, base):
            return True
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return False


def mover(de, a, base):
    with _en(de, base) as (c, nombre), _en(a, base, crear=True) as (d, nuevo):
        if c.es_enlace(nombre):
            raise _malo(nombre)
        c.mover(nombre, d, nuevo)


def borrar(ruta, base):
    """Quita ese archivo si esta. Un enlace se quita el, no lo que hay al otro lado."""
    with contextlib.suppress(FileNotFoundError), _en(ruta, base) as (c, nombre):
        c.borrar(nombre)


def permisos(ruta, base, modo):
    """chmod de un archivo o carpeta de adentro de `base`, sin seguir ningun enlace."""
    with _en(ruta, base) as (c, nombre):
        if c.es_enlace(nombre):
            raise _malo(nombre)
        c.permisos(nombre, modo)


def privado(p, hogar=None):
    """Los archivos con contrasenas, solo para su dueno. Lo que no esta no importa; con un enlace termina lo demas y falla."""
    hogar, malo = hogar or os.path.expanduser("~"), None
    for base, ruta, modo in ((p.carpeta, "server.properties", 0o600), (p.carpeta, "config/floodgate/key.pem", 0o600), (p.carpeta, "plugins/floodgate/key.pem", 0o600),
                             (os.path.join(hogar, ".config"), "playit_gg", 0o700), (os.path.join(hogar, ".config"), "playit_gg/playit.toml", 0o600),
                             (os.path.join(hogar, "viaproxy"), "plugins/Geyser/key.pem", 0o600)):
        try:
            permisos(ruta, base, modo)
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError as e:
            malo = malo or e
    if malo:
        raise malo


def es_enlace(ruta):
    """Un enlace o, en Windows, una union de carpetas (os.path.islink no la ve). Lo que no existe no es un enlace."""
    try:
        s = os.lstat(ruta)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & REPARSE and getattr(s, "st_reparse_tag", 0) & SUSTITUTO)


def comprobar(ruta, base):
    """Falla si en el camino hay un enlace. Para lo que trabaja con carpetas enteras: mira antes, no las deja abiertas."""
    camino, partes = _partes(ruta, base)
    for p in partes:
        camino = os.path.join(camino, p)
        if es_enlace(camino):
            raise _malo(p)


def main(a):
    base = perfil.actual().carpeta
    orden, rutas = (a[0], a[1:]) if a else ("", [])
    if (orden, len(rutas)) == ("leer", 2) and rutas[1].isdigit():
        try:
            datos = leer(rutas[0], base, int(rutas[1]))
        except FileNotFoundError:
            datos = b""
        return {"datos": base64.b64encode(datos).decode("ascii")}
    if (orden, len(rutas)) == ("escribir", 1):
        escribir(rutas[0], base64.b64decode(sys.stdin.read()), base)
        return {}
    if (orden, len(rutas)) == ("copiar", 2):
        habia = existe(rutas[0], base)
        copiar(*rutas, base) if habia else borrar(rutas[1], base)
        return {"habia": habia}
    if (orden, len(rutas)) == ("mover", 2):
        if existe(rutas[0], base):
            mover(*rutas, base)
        return {}
    if (orden, len(rutas)) == ("borrar", 1):
        borrar(rutas[0], base)
        return {}
    if (orden, len(rutas)) == ("privado", 0):
        privado(perfil.actual())
        return {}
    raise ValueError("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(json.dumps({"ok": True, **main(sys.argv[1:])}))          # en ASCII: asi ninguna letra rara parte la linea
    except (OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e) if isinstance(e, (Enlace, ValueError)) else "Otro programa está usando ese archivo. Ciérralo y prueba otra vez."}))
        sys.exit(1)
