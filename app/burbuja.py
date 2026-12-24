"""Un aviso del sistema en esta PC: el globo de Windows (sale con el nombre de BlockDeck) o notify-send en Linux."""
import ctypes
import shutil
import subprocess
import threading
import time

from hijos import entorno_hijo
from nucleo import ICONO, SISTEMA

DURA_S = 12                      # al quitar el icono de la barra, Windows tambien quita el aviso
NIM_ADD, NIM_DELETE = 0, 2
NIF_ICON, NIF_TIP, NIF_INFO = 2, 4, 16
NIIF_USER = 4                    # con el icono de BlockDeck, no el de "informacion"
HWND_MESSAGE = -3
IDI_APPLICATION = 32512
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
LADO = 32


class _Icono(ctypes.Structure):
    """NOTIFYICONDATAW"""
    _fields_ = [("cbSize", ctypes.c_uint32), ("hWnd", ctypes.c_void_p), ("uID", ctypes.c_uint32), ("uFlags", ctypes.c_uint32),
                ("uCallbackMessage", ctypes.c_uint32), ("hIcon", ctypes.c_void_p), ("szTip", ctypes.c_wchar * 128),
                ("dwState", ctypes.c_uint32), ("dwStateMask", ctypes.c_uint32), ("szInfo", ctypes.c_wchar * 256),
                ("uVersion", ctypes.c_uint32), ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", ctypes.c_uint32),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", ctypes.c_void_p)]


def puede_avisar():
    return SISTEMA == "windows" or (SISTEMA == "linux" and shutil.which("notify-send") is not None)


def _icono_de_la_app(user):
    user.LoadImageW.restype = ctypes.c_void_p
    icono = user.LoadImageW(None, ctypes.c_wchar_p(ICONO), IMAGE_ICON, LADO, LADO, LR_LOADFROMFILE)
    if icono:
        return icono
    user.LoadIconW.restype = ctypes.c_void_p
    return user.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))


def _en_windows(titulo, texto, dura_s=DURA_S):
    """Pone el icono en la barra con su globo, espera y lo quita. True si Windows lo acepto."""
    shell, user = ctypes.WinDLL("shell32"), ctypes.WinDLL("user32")
    user.CreateWindowExW.restype = ctypes.c_void_p
    user.CreateWindowExW.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32, *[ctypes.c_int] * 4, *[ctypes.c_void_p] * 4]
    ventana = user.CreateWindowExW(0, "STATIC", "BlockDeck", 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    d = _Icono(cbSize=ctypes.sizeof(_Icono), hWnd=ventana, uID=1, uFlags=NIF_ICON | NIF_TIP | (NIF_INFO if texto else 0), hIcon=_icono_de_la_app(user),
               szTip="BlockDeck", szInfo=texto[:255], szInfoTitle=titulo[:63], dwInfoFlags=NIIF_USER)
    try:
        bien = bool(shell.Shell_NotifyIconW(NIM_ADD, ctypes.byref(d)))
        time.sleep(dura_s if bien else 0)
        shell.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(d))
        return bien
    finally:
        user.DestroyIcon(ctypes.c_void_p(d.hIcon))
        user.DestroyWindow(ctypes.c_void_p(ventana))


def mostrar(titulo, texto):
    """No espera a que se quite. `texto` va como un solo argumento: nada de lo que diga se ejecuta."""
    if SISTEMA == "windows":
        threading.Thread(target=_en_windows, args=(titulo, texto), daemon=True).start()
    else:
        subprocess.run(["notify-send", "--app-name=BlockDeck", f"--icon={ICONO}", "--", titulo, texto], timeout=10, env=entorno_hijo(), check=True)
