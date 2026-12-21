"""Que servidor se maneja y donde vive en su PC (ver minipc/perfil.py). Lo heredan todas las sesiones."""
import os
import shlex

import nucleo   # noqa: F401   pone minipc/ en la ruta
import perfil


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
