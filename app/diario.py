"""El diario del cambio en curso: como volver atras, escrito en el disco ANTES de cada paso.

Si BlockHost se cierra o se va la luz a mitad, al abrirlo otra vez (o al arrancar el agente) cambios.recuperar() lo lee
y deja el servidor como estaba. Es un archivo por servidor: cambio_en_curso.json el de esta PC, y uno por cada PC a la
que se entra por SSH.

  {"version": 1, "fase": "aplicando"|"prendiendo", "prendido": si lo estaba, "cambios": [descripcion], "pendientes": [id],
   "intentos": veces que se quiso deshacer, "deshacer": [[orden, dato...], ...]}   las ordenes estan en pasos.py

fase "aplicando": puede haber cambios a medias, se deshacen. "prendiendo": ya estaban todos puestos y solo faltaba ver si
el servidor prende; eso se termina de mirar (deshacer borraria un mundo en el que quiza ya jugaron).
"""
import contextlib
import os
import re

from nucleo import DATOS, OPERACION, anotar, cargar, guardar
from sesiones import SESION, _winsrv
import perfil          # despues de nucleo, que pone minipc/ en la ruta

VERSION_DIARIO = 1
ESPERA_CIERRE_S = 900              # cerrar BlockHost espera a que termine el cambio, pero no para siempre
YA_HAY = "Ya se están aplicando cambios. Espera a que terminen."


def marca(ident=None):
    """Lo que distingue los archivos de un servidor en esta PC: nada en el primero de aqui, y si no, de que PC y cual es."""
    ident = ident or SESION.id_servidor
    pc = "" if SESION.modo != "remoto" else "-" + re.sub(r"[^A-Za-z0-9.-]", "_", f"{getattr(SESION, 'usuario', '')}-{getattr(SESION, 'host', '')}")
    return pc + ("" if ident == perfil.PRINCIPAL else "_" + ident)


def ruta_de(ident=None):
    return os.path.join(DATOS, f"cambio_en_curso{marca(ident)}.json")


def _ruta():
    return ruta_de()


class Diario:
    def __init__(self, ruta, datos):
        self.ruta, self.datos = ruta, datos

    @property
    def pasos(self):
        return self.datos["deshacer"]

    def _cambiar(self, **valores):
        self.datos = {**self.datos, **valores}
        guardar(self.ruta, self.datos)

    def apuntar(self, paso):
        self._cambiar(deshacer=[*self.pasos, paso])

    def quedan(self, pasos):
        self._cambiar(deshacer=pasos)

    def fase(self, nombre):
        self._cambiar(fase=nombre)

    def otro_intento(self):
        self._cambiar(intentos=self.datos["intentos"] + 1)
        return self.datos["intentos"]

    def cerrar(self):
        os.remove(self.ruta)

    def apartar(self):
        """No se pudo deshacer todo: se guarda para poder mirarlo, pero ya no estorba a los cambios nuevos."""
        os.replace(self.ruta, self.ruta + ".sin-deshacer")


def abrir(prendido, cambios, pendientes):
    d = Diario(_ruta(), {"version": VERSION_DIARIO, "fase": "aplicando", "prendido": prendido, "cambios": cambios,
                         "pendientes": list(pendientes), "intentos": 0, "deshacer": []})
    guardar(d.ruta, d.datos)
    return d


def _entendible(d):
    return (d.get("version") == VERSION_DIARIO and d.get("fase") in ("aplicando", "prendiendo") and isinstance(d.get("intentos"), int)
            and all(isinstance(d.get(k), list) for k in ("cambios", "pendientes", "deshacer"))
            and all(isinstance(p, list) and p and isinstance(p[0], str) for p in d["deshacer"]))


def hay():
    return os.path.exists(_ruta())


def leer():
    """El diario que quedo de un cambio cortado, o None. Uno que no se entiende se aparta."""
    if not hay():
        return None
    datos = cargar(_ruta(), {})
    if not datos:                 # estaba dañado: cargar() ya lo aparto
        return None
    d = Diario(_ruta(), datos)
    if _entendible(datos):
        return d
    anotar("el diario del cambio en curso es de otra version de BlockHost: se aparto")
    d.apartar()
    return None


# ---------------------------------------------------------------- un solo cambio a la vez
def _bloquear(f):
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextlib.contextmanager
def operacion():
    """Toma el turno para cambiar el servidor; ValueError si otro cambio lo tiene. La ventana y el agente de esta PC son
    dos procesos: ademas de OPERACION se bloquea un archivo, que el sistema suelta solo si el proceso muere."""
    if not OPERACION.acquire(blocking=False):
        raise ValueError(YA_HAY)
    try:
        with open(os.path.join(DATOS, "cambio.lock"), "a+b") as f:
            try:
                _bloquear(f)
            except OSError:
                raise ValueError(YA_HAY) from None
            with _sin_vigilante():
                yield
    finally:
        OPERACION.release()


@contextlib.contextmanager
def _sin_vigilante():
    """En Windows el vigilante prende el servidor si lo ve caido: a mitad de un cambio no debe."""
    if SESION.modo != "windows":
        yield
        return
    w = _winsrv()
    w.marcar_cambio(True)
    try:
        yield
    finally:
        w.marcar_cambio(False)


def esperar(limite_s=ESPERA_CIERRE_S):
    """Antes de cerrar BlockHost: espera a que termine el cambio en curso. False si no termino a tiempo."""
    if not OPERACION.acquire(timeout=limite_s):
        return False
    OPERACION.release()
    return True
