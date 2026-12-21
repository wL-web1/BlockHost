"""BlockHost como una app normal: instalarlo, cambiarlo por otra version y desinstalarlo.

    BlockHost --instalar        (Linux) deja una copia fija y pone los accesos en el menu
    BlockHost --desinstalar     pregunta por los mundos, apaga el servidor y quita BlockHost de esta PC
    BlockHost --soltar          (instalador de Windows) antes de cambiar los archivos
    BlockHost --estrenar        (instalador de Windows) despues: lo que se prende solo pasa a esta copia

    --idioma es|en   --silencio (no pregunta nada: los mundos se quedan)   --mundos borrar (solo con --silencio)
    --menu (abierto desde el menu de Linux: espera antes de cerrar la terminal)

Termina con 0 si salio bien, 1 si no se pudo (ya se le dijo a la persona) y 2 si la persona cancelo.
"""
import os
import sys

import desinstalar
import nucleo
import perfil
import ventanas
from desinstalar import NoSePudo

BIEN, MAL, CANCELADO = 0, 1, 2
# clave: (espanol, ingles). No pasan por la ventana de BlockHost, asi que van aqui en los dos idiomas
TEXTOS = {
    "titulo": ("Desinstalar BlockHost", "Uninstall BlockHost"),
    "conservas": ("¿Conservas tus mundos y respaldos?\n\n{lista}\n\nSí: se quedan en esta PC.\nNo: se borran para siempre.",
                  "Do you want to keep your worlds and backups?\n\n{lista}\n\nYes: they stay on this PC.\nNo: they're deleted forever."),
    "seguro": ("Esto se borra para siempre, con todo lo que tiene adentro:\n\n{lista}\n\n¿Borrar tus mundos y respaldos?",
               "This will be deleted forever, with everything inside:\n\n{lista}\n\nDelete your worlds and backups?"),
    "abierto": ("BlockHost está abierto. Ciérralo para seguir.", "BlockHost is open. Close it to continue."),
    "cambio": ("Hay un cambio en curso. Espera a que termine y prueba otra vez.", "A change is in progress. Wait for it to finish and try again."),
    "a_medias": ("Quedó un cambio a medias. Abre BlockHost para que lo arregle y prueba otra vez.",
                 "A change was left halfway. Open BlockHost so it can fix it, then try again."),
    "no_apago": ("No se pudo apagar el servidor. No se borró nada. Prueba otra vez.", "Couldn't turn off the server. Nothing was deleted. Try again."),
    "raro": ("BlockHost no pudo terminar. Prueba otra vez.", "BlockHost couldn't finish. Try again."),
    "permiso": ("Escribe tu contraseña de Linux para apagar el servidor y que ya no se prenda solo.",
                "Type your Linux password to turn off the server and stop it from turning on by itself."),
    "puertos": ("Windows te va a pedir permiso para quitar lo que puso BlockHost: sus puertos abiertos y el prendido automático.", "Windows will ask for permission to remove what BlockHost added: its open ports and the automatic start."),
    "listo": ("BlockHost ya no está en esta PC.", "BlockHost is no longer on this PC."),
    "quedan": ("Aquí siguen tus mundos y respaldos:\n\n{lista}\n\nSi vuelves a instalar BlockHost, los encuentra solo.",
               "Your worlds and backups are still here:\n\n{lista}\n\nIf you install BlockHost again, it finds them by itself."),
    "aparte": ("Estas copias se quedan donde las guardaste:\n\n{lista}", "These copies stay where you saved them:\n\n{lista}"),
    "no_borro": ("Esto no se pudo borrar. Reinicia la PC y bórralo a mano:\n\n{lista}", "This couldn't be deleted. Restart the PC and delete it by hand:\n\n{lista}"),
    "carpeta": ("Ya puedes borrar la carpeta del programa:\n\n{lista}", "You can now delete the program's folder:\n\n{lista}"),
    "instalado": ("Listo: BlockHost ya está en tu menú de aplicaciones. Puedes borrar la carpeta que descargaste.",
                  "Done: BlockHost is now in your applications menu. You can delete the folder you downloaded."),
    "no_instalo": ("No se pudo instalar BlockHost. Revisa que haya espacio en el disco y prueba otra vez.",
                   "Couldn't install BlockHost. Check that there's space on the drive and try again."),
    "sin_sudo": ("No uses sudo: escribe el comando solo, con tu usuario.", "Don't use sudo: type the command on its own, as your user."),
    "menu": ("Desinstalar BlockHost", "Uninstall BlockHost"),
    "si_no": ("Escribe s (sí), n (no) o Enter para cancelar: ", "Type y (yes), n (no) or press Enter to cancel: "),
    "otra_vez": ("Presiona Enter cuando lo cierres, o escribe c para cancelar: ", "Press Enter once it's closed, or type c to cancel: "),
    "cerrar": ("Presiona Enter para cerrar.", "Press Enter to close."),
}


def idioma_de_la_pc():
    lengua = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    return "es" if lengua.lower().startswith("es") else "en"


class Callado:
    """Sin nadie delante: lo que se pregunta se queda en lo que no borra nada."""
    def __init__(self, idioma):
        self.idioma = idioma

    def texto(self, clave, rutas=()):
        return TEXTOS[clave][self.idioma == "en"].replace("{lista}", "\n".join(rutas))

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
        return True if r in ("s", "si", "sí", "y", "yes") else False if r in ("n", "no") else None

    def reintentar(self, texto):
        self.avisar(texto)
        return self._leer(self.texto("otra_vez")) != "c"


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


def _resumen(habla, mundos, conservar, copias, mal):
    partes = [] if desinstalar.instalado_en_windows() else [habla.texto("listo")]          # ahi lo dice el desinstalador
    if mal:
        partes.append(habla.texto("no_borro", mal))
    if conservar and mundos:
        partes.append(habla.texto("quedan", mundos))
    if copias:
        partes.append(habla.texto("aparte", copias))
    if os.path.isdir(nucleo.BASE) and not desinstalar.instalado_en_windows() and nucleo.RAIZ != perfil.comun():          # ahi estan los ajustes
        partes.append(habla.texto("carpeta", [nucleo.RAIZ]))
    return "\n\n".join(partes)


def quitar_blockhost(habla, borrar_mundos=False):
    if not _con_blockhost_cerrado(habla):
        return CANCELADO if type(habla) is not Callado else MAL
    mundos, copias = desinstalar.mundos_y_respaldos(), desinstalar.otras_copias()
    conservar = False if borrar_mundos else _conservar(habla, mundos)
    if conservar is None:
        return CANCELADO
    pide = desinstalar.va_a_pedir_permiso()
    if pide:
        habla.avisar(habla.texto(pide))
    try:
        mal = desinstalar.quitar(conservar)
    except NoSePudo as e:
        habla.avisar(habla.texto(str(e)))
        return MAL
    resumen = _resumen(habla, mundos, conservar, copias, mal)
    if resumen:
        habla.avisar(resumen)
    return BIEN


def soltar(habla):
    if not _con_blockhost_cerrado(habla):
        return MAL
    try:
        desinstalar.soltar()
    except NoSePudo as e:
        habla.avisar(habla.texto(str(e)))
        return MAL
    return BIEN


def estrenar(habla):
    """Si habia otro BlockHost (el del zip), lo que se prende solo pasa a este. Los datos son los mismos: no hay nada que copiar."""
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
    idioma = argv[argv.index("--idioma") + 1] if "--idioma" in argv[:-1] else idioma_de_la_pc()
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
