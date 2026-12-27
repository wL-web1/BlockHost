"""BlockDeck como una app normal: instalarlo, cambiarlo por otra version y desinstalarlo.

    BlockDeck --instalar        (Linux) deja una copia fija y pone los accesos en el menu
    BlockDeck --desinstalar     pregunta por los mundos, apaga el servidor y quita BlockDeck de esta PC
    BlockDeck --soltar          (instalador de Windows) antes de cambiar los archivos
    BlockDeck --estrenar        (instalador de Windows) despues: lo que se prende solo pasa a esta copia

    --idioma en (uno de web/idiomas)   --silencio (no pregunta nada: los mundos se quedan)   --mundos borrar (solo con --silencio)
    --menu (abierto desde el menu de Linux: espera antes de cerrar la terminal)

Termina con 0 si salio bien, 1 si no se pudo (ya se le dijo a la persona) y 2 si la persona cancelo.
"""
import os
import sys
import time

import desinstalar
import idiomas
import nucleo
import perfil
import ventanas
from desinstalar import NoSePudo

BIEN, MAL, CANCELADO = 0, 1, 2
ESPERA_ICONO_S = 20
TEXTOS = idiomas.de("instalado")          # no pasan por la ventana de BlockDeck, asi que no los traduce la pantalla


class Callado:
    """Sin nadie delante: lo que se pregunta se queda en lo que no borra nada."""
    def __init__(self, idioma):
        self.textos = TEXTOS[idiomas.conocido(idioma)]

    def texto(self, clave, rutas=()):
        return self.textos[clave].replace("{lista}", "\n".join(rutas))

    def avisar(self, texto):
        print(texto, flush=True)

    def si_no(self, texto, normal):
        """True, False o None (cancelar)."""
        return normal

    def reintentar(self, texto):
        self.avisar(texto)
        return False


class Ventanitas(Callado):
    """Los avisos de Windows."""
    def _caja(self, texto, botones):
        import ctypes
        return ctypes.windll.user32.MessageBoxW(0, texto, self.texto("titulo"), botones | 0x10000 | 0x40000)          # al frente

    def avisar(self, texto):
        self._caja(texto, 0x40)

    def si_no(self, texto, normal):
        return {6: True, 7: False}.get(self._caja(texto, 0x03 | (0x20 if normal else 0x30 | 0x100)))

    def reintentar(self, texto):
        return self._caja(texto, 0x05 | 0x30) == 4


class Terminal(Callado):
    @staticmethod
    def _leer(pregunta):
        try:
            return input(pregunta).strip().lower()
        except EOFError:
            return "c"

    def si_no(self, texto, normal):
        self.avisar("\n" + texto + "\n")
        r = self._leer(self.texto("si_no"))
        return True if r in ("s", "si", "sí", "sim", "y", "yes") else False if r in ("n", "no", "não", "nao") else None

    def reintentar(self, texto):
        self.avisar(texto)
        return self._leer(self.texto("otra_vez")) != "c"


def _cerrar_escondida():
    """Si de BlockDeck solo queda el icono junto al reloj, se cierra solo: la persona no tiene nada abierto que cerrar. True si se cerro."""
    if not ventanas.pedir("salir"):
        return False
    fin = time.monotonic() + ESPERA_ICONO_S
    while ventanas.ventana_abierta():
        if time.monotonic() > fin:          # termina un cambio en curso: que decida la persona
            return False
        time.sleep(0.3)
    return True


def _con_blockhost_cerrado(habla):
    while ventanas.ventana_abierta():
        if not habla.reintentar(habla.texto("abierto")):
            return False
    return True


def _conservar(habla, rutas):
    """True si los mundos se quedan, False si la persona dijo dos veces que no, None si cancelo."""
    while rutas:
        r = habla.si_no(habla.texto("conservas", rutas), True)
        if r is not False:
            return r
        seguro = habla.si_no(habla.texto("seguro", rutas), False)
        if seguro is not False:
            return None if seguro is None else False
    return True


def _resumen(habla, mundos, conservar, copias, mal, avisos=()):
    partes = [] if desinstalar.instalado_en_windows() else [habla.texto("listo")]          # ahi lo dice el desinstalador
    if mal:
        partes.append(habla.texto("no_borro", mal))
    partes += [habla.texto(clave) for clave in avisos]
    if conservar and mundos:
        partes.append(habla.texto("quedan", mundos))
    if copias:
        partes.append(habla.texto("aparte", copias))
    if os.path.isdir(nucleo.BASE) and not desinstalar.instalado_en_windows() and nucleo.RAIZ != perfil.comun():          # ahi estan los ajustes
        partes.append(habla.texto("carpeta", [nucleo.RAIZ]))
    return "\n\n".join(partes)


def quitar_blockhost(habla, borrar_mundos=False):
    escondida = _cerrar_escondida()
    r = _quitar_blockhost(habla, borrar_mundos)
    if escondida and r != BIEN:          # BlockDeck se queda: que siga junto al reloj como estaba
        desinstalar.lanzar_junto_al_reloj()
    return r


def _quitar_blockhost(habla, borrar_mundos):
    if not _con_blockhost_cerrado(habla):
        return CANCELADO if type(habla) is not Callado else MAL
    mundos, copias = desinstalar.mundos_y_respaldos(), desinstalar.otras_copias()
    conservar = False if borrar_mundos else _conservar(habla, mundos)
    if conservar is None:
        return CANCELADO
    pide = desinstalar.va_a_pedir_permiso()
    if pide:
        habla.avisar(habla.texto(pide))
    avisos = []
    try:
        mal = desinstalar.quitar(conservar, avisos.append)
    except NoSePudo as e:
        habla.avisar(habla.texto(str(e)))
        return MAL
    resumen = _resumen(habla, mundos, conservar, copias, mal, avisos)
    if resumen:
        habla.avisar(resumen)
    return BIEN


def soltar(habla):
    _cerrar_escondida()
    if not _con_blockhost_cerrado(habla):
        return MAL
    try:
        desinstalar.soltar()
    except NoSePudo as e:
        habla.avisar(habla.texto(str(e)))
        return MAL
    return BIEN


def estrenar(habla):
    """Si habia otro BlockDeck (el del zip), lo que se prende solo pasa a este. Los datos son los mismos: no hay nada que copiar."""
    r = soltar(habla)
    if r == BIEN:
        desinstalar.volver()
    return r


def instalar_en_linux(habla):
    import conexion
    import linux_agente
    try:
        exe = linux_agente.copiar_a_fijo(nucleo.RAIZ)
        linux_agente.crear_acceso_menu(exe)
        nucleo.guardar(nucleo.CONFIG_F, {**nucleo.CONFIG, "acceso_menu": conexion.ACCESOS_MENU})
    except OSError as e:
        nucleo.anotar(f"instalar: {type(e).__name__}: {e}")
        habla.avisar(habla.texto("no_instalo"))
        return MAL
    linux_agente.reiniciar_agente()
    habla.avisar(habla.texto("instalado"))
    return BIEN


def cli(argv):
    for salida in (sys.stdout, sys.stderr):
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8", errors="replace")
    orden, windows = argv[0], nucleo.SISTEMA == "windows"
    idioma = argv[argv.index("--idioma") + 1] if "--idioma" in argv[:-1] else idiomas.de_la_pc()
    callado = "--silencio" in argv
    habla = (Callado if callado else Ventanitas if windows else Terminal)(idioma)
    if not windows and os.geteuid() == 0:
        habla.avisar(habla.texto("sin_sudo"))
        return MAL
    try:
        if orden == "--desinstalar":
            r = quitar_blockhost(habla, borrar_mundos=callado and "--mundos" in argv[:-1] and argv[argv.index("--mundos") + 1] == "borrar")
        elif orden == "--instalar" and not windows:
            r = instalar_en_linux(habla)
        else:
            r = {"--soltar": soltar, "--estrenar": estrenar}[orden](habla) if windows else MAL
    except Exception as e:
        try:
            nucleo.anotar(f"{orden}: {type(e).__name__}: {e}")
        except OSError:                    # la carpeta del registro ya se borro
            pass
        habla.avisar(habla.texto("raro"))
        r = MAL
    if "--menu" in argv:
        Terminal._leer(habla.texto("cerrar"))
    return r
