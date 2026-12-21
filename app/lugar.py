"""Que servidor se maneja y donde vive en su PC (ver minipc/perfil.py). Lo heredan todas las sesiones."""
import contextlib
import os
import shlex
import threading

import nucleo   # noqa: F401   pone minipc/ en la ruta
import perfil


ESPERA_CAMBIO_S = 10


class EnUso:
    """Todo el programa trabaja con el servidor abierto. Para abrir otro se espera a que nadie este a medias con este."""
    def __init__(self):
        self._aviso = threading.Condition()
        self._cuantos, self._cambiando = 0, False

    @contextlib.contextmanager
    def usando(self):
        with self._aviso:
            self._aviso.wait_for(lambda: not self._cambiando)
            self._cuantos += 1
        try:
            yield
        finally:
            with self._aviso:
                self._cuantos -= 1
                self._aviso.notify_all()

    @contextlib.contextmanager
    def solo(self, espera_s=ESPERA_CAMBIO_S):
        with self._aviso:
            if self._cambiando:
                raise ValueError(OCUPADO)
            self._cambiando = True
            libre = self._aviso.wait_for(lambda: self._cuantos == 0, espera_s)
        try:
            if not libre:
                raise ValueError(OCUPADO)
            yield
        finally:
            with self._aviso:
                self._cambiando = False
                self._aviso.notify_all()


OCUPADO = "Este servidor está ocupado. Espera a que termine lo que está haciendo."
EN_USO = EnUso()


class Lugar:
    servidor = None          # el id del que se maneja (ver perfil.py); None es el que diga BLOCKHOST_SERVIDOR, o el primero
    casa_servidor = None     # donde vive, si no es el sitio de siempre

    @property
    def id_servidor(self):
        return self.servidor or os.environ.get(perfil.VARIABLE) or perfil.PRINCIPAL

    @property
    def servicio(self):
        return perfil.servicio_de(self.id_servidor)

    def _casa_en_esta_pc(self):
        """Lo que dice la lista de servidores de esta PC. El primero va siempre desde la carpeta personal."""
        return None if self.id_servidor == perfil.PRINCIPAL else perfil.actual(ident=self.id_servidor).casa.replace(os.sep, "/")

    def en_casa(self, *partes):
        """Ruta dentro de la casa del servidor: desde la carpeta personal, o entera si vive en otro lado."""
        fija = [] if self.id_servidor == perfil.PRINCIPAL else [perfil.DATOS, "servidores", self.id_servidor]
        return "/".join([self.casa_servidor, *partes] if self.casa_servidor else [*fija, *partes])

    def en_servidor(self, *partes):
        return self.en_casa(perfil.CARPETA, *partes)

    @staticmethod
    def sh(ruta):
        """La misma ruta, lista para una orden de la terminal."""
        return shlex.quote(ruta) if ruta.startswith("/") else "~/" + shlex.quote(ruta)

    def _con_servidor(self, comando):
        """Los programas de BlockHost trabajan con el servidor elegido. Del primero no hace falta decir nada."""
        return comando if self.id_servidor == perfil.PRINCIPAL else f"export {perfil.VARIABLE}={self.id_servidor}; {comando}"
