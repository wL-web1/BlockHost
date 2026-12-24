"""BlockDeck - cuenta por donde va un trabajo largo, una linea por vez:  @@AVANCE {"paso": "copiar", "pct": 43}

Las lee app/progreso.py. Solo se escriben si el programa se llamo con --avance: en el registro del respaldo diario estorbarian.
  avance.py PASO ARCHIVO     pasa el archivo tal cual a la salida y cuenta lo que lleva por stderr (lo usa restaurar.sh)

`pct` sale de lo que ya se leyo o se copio de verdad; lo que no se puede medir va sin el.
"""
import contextlib
import json
import os
import shutil
import sys

MARCA = "@@AVANCE "
OPCION = "--avance"
ACTIVO = [False]


def tomar_opcion(args):
    """Quita --avance de los argumentos y, si estaba, empieza a contar. -> los demas"""
    ACTIVO[0] = OPCION in args
    return [a for a in args if a != OPCION]


def decir(paso, pct=None, pasos=None):
    if ACTIVO[0]:
        print(MARCA + json.dumps({"paso": paso, **({} if pct is None else {"pct": pct}), **({"pasos": pasos} if pasos else {})}), flush=True)


class Medidor:
    """Lo que se lleva de `total` (bytes). Escribe una linea solo cuando cambia el porcentaje."""

    def __init__(self, paso, total):
        self.paso, self.total, self.lleva, self.dicho = paso, total, 0, None
        self.hasta(0)

    def suma(self, n):
        self.hasta(self.lleva + n)

    def hasta(self, lleva):
        self.lleva = lleva
        pct = min(100, lleva * 100 // self.total) if self.total else None
        if pct != self.dicho or self.dicho is None:
            self.dicho = pct
            decir(self.paso, pct)


class Leido:
    """Un archivo abierto que va contando hasta donde se ha leido."""

    def __init__(self, archivo, medidor, sumando=False):
        self.archivo, self.medidor, self.sumando = archivo, medidor, sumando

    def read(self, n=-1):
        datos = self.archivo.read(n)
        if self.sumando:
            self.medidor.suma(len(datos))
        else:
            self.medidor.hasta(self.archivo.tell())
        return datos

    def __getattr__(self, nombre):
        return getattr(self.archivo, nombre)


def volcar(paso, ruta):
    ACTIVO[0] = True
    with open(ruta, "rb") as f, contextlib.redirect_stdout(sys.stderr):
        shutil.copyfileobj(Leido(f, Medidor(paso, os.fstat(f.fileno()).st_size)), sys.__stdout__.buffer, 1 << 20)
        sys.__stdout__.buffer.flush()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    volcar(*sys.argv[1:])
