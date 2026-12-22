"""Por donde va el trabajo largo de ahora (respaldar, restaurar, aplicar cambios...). La pantalla lo pregunta en /api/avance.

    with progreso.trabajo("apagar", "aplicar", "prender"):
        progreso.paso("aplicar", 50)

Los programas de minipc/ tambien lo cuentan, en su salida (ver minipc/avance.py): mientras hay un trabajo, las sesiones la leen
con correr() segun va llegando. `pct` solo se da si se midio: lo que no se puede medir se queda sin porcentaje.
"""
import contextlib
import hashlib
import json
import os
import subprocess
import threading

from avance import MARCA          # de minipc/: nucleo pone esa carpeta en la ruta

NOMBRES = {
    "guardar": "Guardar el mundo", "copiar": "Copiar el servidor", "comprobar": "Comprobar el respaldo", "segunda": "Copiar a los otros lugares", "traer": "Traer el respaldo", "probar": "Probar ese lugar",
    "revisar": "Revisar el respaldo", "sacar": "Sacar el mundo del respaldo", "apagar": "Apagar el servidor", "cambiar": "Cambiar el mundo",
    "aplicar": "Hacer los cambios", "prender": "Prender el servidor", "mundo": "Copiar el mundo", "bajar": "Copiar a esta PC"}
_AHORA = [None]                   # el que se ve: {"pasos": (id...), "paso": id, "pct": 0..100 o None}
_HILO = threading.local()         # cada hilo sabe si esta en un trabajo


@contextlib.contextmanager
def trabajo(*pasos):
    antes = getattr(_HILO, "mio", None)
    _HILO.mio = _AHORA[0] = {"pasos": pasos, "paso": pasos[0], "pct": None}
    try:
        yield
    finally:
        if _AHORA[0] is _HILO.mio:
            _AHORA[0] = antes
        _HILO.mio = antes


def paso(cual, pct=None, pasos=None):
    """Cambia de paso o de porcentaje. Fuera de un trabajo no hace nada."""
    mio = getattr(_HILO, "mio", None)
    if mio is None:
        return
    lista = pasos if isinstance(pasos, list) and pasos and all(p in NOMBRES for p in pasos) else mio["pasos"]
    if cual in lista:
        mio.update(pasos=tuple(lista), paso=cual, pct=pct if type(pct) is int and 0 <= pct <= 100 else None)


def ver():
    a = _AHORA[0]
    return {"trabajo": a and {"pasos": [NOMBRES[p] for p in a["pasos"]], "paso": a["pasos"].index(a["paso"]) + 1, "pct": a["pct"]}}


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while trozo := f.read(1 << 20):
            h.update(trozo)
    return h.hexdigest()


def copiar(origen, destino, total):
    """Copia de un archivo abierto a otro contando lo que lleva. RuntimeError si no llego entero. -> su huella"""
    h = hashlib.sha256()
    lleva = 0
    while trozo := origen.read(1 << 20):
        destino.write(trozo)
        h.update(trozo)
        lleva += len(trozo)
        paso("bajar", min(100, lleva * 100 // total) if total else None)
    destino.flush()
    if lleva != total:
        raise RuntimeError("No se pudo copiar el respaldo. Prueba otra vez.")
    return h.hexdigest()


def copiar_ruta(origen, destino):
    with open(origen, "rb") as de, open(destino, "wb") as a:
        original = copiar(de, a, os.fstat(de.fileno()).st_size)
        os.fsync(a.fileno())
    if huella(destino) != original:
        raise RuntimeError("No se pudo copiar el respaldo. Prueba otra vez.")


# ---------------------------------------------------------------- leer lo que cuentan los programas
def en_trabajo():
    return getattr(_HILO, "mio", None) is not None


def oir(linea):
    """True si la linea era para nosotros: esa no va en la respuesta."""
    linea = linea.strip()
    if not linea.startswith(MARCA):
        return False
    try:
        d = json.loads(linea[len(MARCA):])
        paso(d["paso"], d.get("pct"), d.get("pasos"))
    except (ValueError, KeyError, TypeError, AttributeError):        # de otra version: se pierde un numero, no el trabajo
        pass
    return True


def separar(trozos):
    """Atiende las lineas de avance de una salida que va llegando a trozos (bytes) y devuelve el resto."""
    queda, resto = b"", []
    for trozo in trozos:
        *lineas, queda = (queda + trozo).split(b"\n")
        resto += [x + b"\n" for x in lineas if not oir(x.decode("utf-8", "replace"))]
    return b"".join(resto) + (b"" if oir(queda.decode("utf-8", "replace")) else queda)


GRACIA_S = 20          # para que un respaldo reanude el guardado de Minecraft antes de cerrarse


def _cerrar(p):
    """Primero con educacion (en Windows no hay otra forma que cerrarlo de golpe)."""
    p.terminate()
    try:
        p.wait(GRACIA_S)
    except subprocess.TimeoutExpired:
        p.kill()


def correr(orden, entrada, timeout, **opciones):
    """Como subprocess.run (tambien lanza TimeoutExpired), pero en un trabajo lee el avance segun llega. -> (codigo, salida, errores)"""
    if not en_trabajo():
        r = subprocess.run(orden, input=entrada, capture_output=True, timeout=timeout, **opciones)
        return r.returncode, r.stdout, r.stderr
    errores, tarde = [], threading.Event()
    with subprocess.Popen(orden, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **opciones) as p:
        reloj = threading.Timer(timeout, lambda: (tarde.set(), _cerrar(p)))
        lector = threading.Thread(target=lambda: errores.append(p.stderr.read()), daemon=True)
        reloj.start()
        lector.start()
        try:
            with contextlib.suppress(OSError):          # termino sin leer la entrada, igual que en subprocess.run
                p.stdin.write(entrada)
                p.stdin.close()
            salida = separar(iter(p.stdout.readline, b""))
            lector.join()
            p.wait()
        except BaseException:
            p.kill()
            raise
        finally:
            reloj.cancel()
    if tarde.is_set():
        raise subprocess.TimeoutExpired(orden, timeout)
    return p.returncode, salida, b"".join(errores)
