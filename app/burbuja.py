"""Un aviso del sistema en esta PC: el globo de Windows (sale con el nombre de BlockDeck) o notify-send en Linux."""
import shutil
import subprocess
import threading
import time

import bandeja
from hijos import entorno_hijo
from nucleo import ICONO, SISTEMA

DURA_S = 12                      # al quitar el icono de la barra, Windows tambien quita el aviso


def puede_avisar():
    return SISTEMA == "windows" or (SISTEMA == "linux" and shutil.which("notify-send") is not None)


def _en_windows(titulo, texto, dura_s=DURA_S):
    """Por el icono que ya esta junto al reloj; sin el, por uno que dura lo que el aviso. True si Windows lo acepto."""
    fija = bandeja.PUESTA[0]
    if fija and fija.avisar(titulo, texto):
        return True
    suelta = bandeja.Bandeja()
    try:
        if not suelta.poner(suelta=True) or not suelta.avisar(titulo, texto):
            return False
        time.sleep(dura_s)
        return True
    finally:
        suelta.quitar()


def mostrar(titulo, texto):
    """No espera a que se quite. `texto` va como un solo argumento: nada de lo que diga se ejecuta."""
    if SISTEMA == "windows":
        threading.Thread(target=_en_windows, args=(titulo, texto), daemon=True).start()
    else:
        subprocess.run(["notify-send", "--app-name=BlockDeck", f"--icon={ICONO}", "--", titulo, texto], timeout=10, env=entorno_hijo(), check=True)
