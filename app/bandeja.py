"""El icono de BlockDeck junto al reloj de Windows: con el se puede cerrar la ventana y seguir recibiendo avisos.

    b = Bandeja(al_abrir, al_elegir, menu)      menu() -> [(clave, texto, se_puede, negrita) o None para una raya]
    b.poner(espera_s=60)                        False si Windows no lo acepto (al prender la PC, la barra tarda en estar lista)
    b.decir("Prendido"), b.avisar("Titulo", "Texto"), b.quitar()

Vive en su propio hilo, que es quien atiende los clics. `menu` se llama en ese hilo: contesta con lo que ya sabe, sin ir a la red.
Lo que elige la persona corre en otro, para que el icono nunca se quede trabado.
"""
import ctypes
import math
import threading
import time

from nucleo import ICONO, anotar

NIM_ADD, NIM_MODIFY, NIM_DELETE, NIM_SETVERSION = 0, 1, 2, 4
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO, NIF_SHOWTIP = 1, 2, 4, 0x10, 0x80
NIIF_USER, NIIF_LARGE_ICON = 4, 0x20                    # el aviso lleva el logo, no el icono de "informacion"
VERSION_4 = 4
WM_NULL, WM_DESTROY, WM_CLOSE, WM_CONTEXTMENU, WM_TIMER, WM_USER, WM_APP = 0, 2, 0x10, 0x7B, 0x113, 0x400, 0x8000
WM_ICONO = WM_APP + 1
NIN_SELECT, NIN_KEYSELECT, NIN_BALLOONUSERCLICK = WM_USER, WM_USER + 1, WM_USER + 5
MF_STRING, MF_GRAYED, MF_SEPARATOR = 0, 1, 0x800
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 2, 0x80, 0x100
IDI_APPLICATION, IMAGE_ICON, LR_LOADFROMFILE = 32512, 1, 0x10
SM_CXICON, SM_CXSMICON = 11, 49
NITIDO = -4                                             # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2: el menu no sale borroso
CUALQUIERA = 0xFFFFFFFF                                 # ASFW_ANY
OTRO_INTENTO_MS = 2000

PUESTA = [None]                                         # la que se ve ahora: por ella salen los avisos


class _Icono(ctypes.Structure):
    """NOTIFYICONDATAW"""
    _fields_ = [("cbSize", ctypes.c_uint32), ("hWnd", ctypes.c_void_p), ("uID", ctypes.c_uint32), ("uFlags", ctypes.c_uint32),
                ("uCallbackMessage", ctypes.c_uint32), ("hIcon", ctypes.c_void_p), ("szTip", ctypes.c_wchar * 128),
                ("dwState", ctypes.c_uint32), ("dwStateMask", ctypes.c_uint32), ("szInfo", ctypes.c_wchar * 256),
                ("uVersion", ctypes.c_uint32), ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", ctypes.c_uint32),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", ctypes.c_void_p)]


class _Punto(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _Mensaje(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint), ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t),
                ("time", ctypes.c_uint32), ("pt", _Punto)]


class Windows:
    """Lo que se le pide a Windows. Las pruebas cambian `notificar`, `elegir_en` y `al_frente`: nunca ponen un icono de verdad."""

    def __init__(self):
        self.PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
        proc = self.PROC

        class Clase(ctypes.Structure):
            """WNDCLASSW"""
            _fields_ = [("style", ctypes.c_uint), ("lpfnWndProc", proc), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                        ("hInstance", ctypes.c_void_p), ("hIcon", ctypes.c_void_p), ("hCursor", ctypes.c_void_p), ("hbrBackground", ctypes.c_void_p),
                        ("lpszMenuName", ctypes.c_wchar_p), ("lpszClassName", ctypes.c_wchar_p)]
        self.Clase = Clase
        u, s, k = self.u, self.s, self.k = [ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "shell32", "kernel32")]
        asa, entero, texto = ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p
        mensaje = [asa, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        for f, devuelve, recibe in (
                (k.GetModuleHandleW, asa, [texto]), (u.RegisterClassW, ctypes.c_ushort, [ctypes.POINTER(Clase)]), (u.UnregisterClassW, entero, [texto, asa]),
                (u.CreateWindowExW, asa, [ctypes.c_uint32, texto, texto, ctypes.c_uint32, *[entero] * 4, *[asa] * 4]), (u.DestroyWindow, entero, [asa]),
                (u.DefWindowProcW, ctypes.c_ssize_t, mensaje), (u.PostMessageW, entero, mensaje), (u.PostQuitMessage, None, [entero]),
                (u.GetMessageW, entero, [ctypes.POINTER(_Mensaje), asa, ctypes.c_uint, ctypes.c_uint]), (u.DispatchMessageW, ctypes.c_ssize_t, [ctypes.POINTER(_Mensaje)]),
                (u.RegisterWindowMessageW, ctypes.c_uint, [texto]), (u.SetTimer, ctypes.c_size_t, [asa, ctypes.c_size_t, ctypes.c_uint, asa]), (u.KillTimer, entero, [asa, ctypes.c_size_t]),
                (u.LoadImageW, asa, [asa, texto, ctypes.c_uint, entero, entero, ctypes.c_uint]), (u.LoadIconW, asa, [asa, asa]), (u.DestroyIcon, entero, [asa]),
                (u.GetSystemMetrics, entero, [entero]), (u.CreatePopupMenu, asa, []), (u.DestroyMenu, entero, [asa]),
                (u.AppendMenuW, entero, [asa, ctypes.c_uint, ctypes.c_size_t, texto]), (u.SetMenuDefaultItem, entero, [asa, ctypes.c_uint, ctypes.c_uint]),
                (u.TrackPopupMenu, entero, [asa, ctypes.c_uint, entero, entero, entero, asa, asa]), (u.SetForegroundWindow, entero, [asa]),
                (u.AllowSetForegroundWindow, entero, [ctypes.c_uint32]), (s.Shell_NotifyIconW, entero, [ctypes.c_uint32, ctypes.POINTER(_Icono)])):
            f.restype, f.argtypes = devuelve, recibe

    def notificar(self, que, datos):
        return bool(self.s.Shell_NotifyIconW(que, ctypes.byref(datos)))

    def elegir_en(self, menu, x, y, ventana):
        return self.u.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD, x, y, 0, ventana, None)

    def al_frente(self, ventana):
        """Sin esto, el menu no se cierra al tocar fuera."""
        self.u.SetForegroundWindow(ventana)

    def ceder_el_frente(self):
        """Quien recibio el clic es este programa: deja que la ventana de BlockDeck se ponga delante de las demas."""
        self.u.AllowSetForegroundWindow(CUALQUIERA)

    def icono(self, medida):
        lado = self.u.GetSystemMetrics(medida)
        return self.u.LoadImageW(None, ICONO, IMAGE_ICON, lado, lado, LR_LOADFROMFILE)

    def nitido(self):
        try:
            self.u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            self.u.SetThreadDpiAwarenessContext(NITIDO)
        except AttributeError:          # un Windows 10 de antes de 2017
            pass


def _aparte(f, *a):
    def corre():
        try:
            f(*a)
        except Exception as e:
            anotar(f"icono junto al reloj: {type(e).__name__}: {e}")
    threading.Thread(target=corre, daemon=True).start()


class Bandeja:
    def __init__(self, al_abrir=None, al_elegir=None, menu=None, api=None):
        self.al_abrir, self.al_elegir, self.menu = al_abrir or (lambda: None), al_elegir or (lambda clave: None), menu or (lambda: [])
        self.api, self.ventana, self.texto, self.puesta = api, None, "BlockDeck", False
        self.candado, self.lista, self.hilo, self.hasta = threading.RLock(), threading.Event(), None, 0

    # ------------------------------------------------ desde cualquier hilo
    def poner(self, espera_s=0, suelta=False):
        """True cuando ya se ve. Con `espera_s` insiste ese tiempo. Una `suelta` es solo para un aviso: por ella no salen los demas."""
        if self.puesta:
            return True
        self.lista.clear()
        self.hasta = time.monotonic() + espera_s
        self.hilo = threading.Thread(target=self._correr, daemon=True)
        self.hilo.start()
        self.lista.wait()
        if not self.puesta:
            self.quitar()
            return False
        if not suelta:
            PUESTA[0] = self
        return True

    def decir(self, texto):
        """Lo que sale al dejar el raton encima."""
        with self.candado:
            self.texto = texto
            if self.puesta:
                self.api.notificar(NIM_MODIFY, self._datos(NIF_TIP | NIF_SHOWTIP))

    def avisar(self, titulo, texto):
        with self.candado:
            if not self.puesta:
                return False
            d, logo = self._datos(NIF_INFO), self.api.icono(SM_CXICON)
            d.szInfoTitle, d.szInfo, d.dwInfoFlags, d.hBalloonIcon = titulo[:63], texto[:255], NIIF_USER | NIIF_LARGE_ICON, logo
            try:
                return self.api.notificar(NIM_MODIFY, d)
            finally:
                self._soltar(logo)

    def quitar(self):
        """Antes de cerrar BlockDeck, siempre: si no, Windows deja un icono muerto hasta que se le pasa el raton por encima."""
        with self.candado:
            if PUESTA[0] is self:
                PUESTA[0] = None
            if self.puesta:
                self.api.notificar(NIM_DELETE, self._datos(0))
                self.puesta = False
            if self.ventana:
                self.api.u.PostMessageW(self.ventana, WM_CLOSE, 0, 0)
        if self.hilo and self.hilo is not threading.current_thread():
            self.hilo.join(5)

    # ------------------------------------------------ en el hilo del icono
    def _datos(self, que):
        return _Icono(cbSize=ctypes.sizeof(_Icono), hWnd=self.ventana, uID=1, uFlags=que, uCallbackMessage=WM_ICONO, szTip=self.texto[:127])

    def _soltar(self, icono):
        if icono:
            self.api.u.DestroyIcon(icono)

    def _anadir(self):
        """Tambien cuando el Explorador se reinicia: se olvida de todos los iconos."""
        with self.candado:
            d = self._datos(NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP)
            suyo = self.api.icono(SM_CXSMICON)
            d.hIcon = suyo or self.api.u.LoadIconW(None, IDI_APPLICATION)
            try:          # puede tardar tanto que diga que no aunque si lo puso: entonces se deja cambiar
                self.puesta = self.api.notificar(NIM_ADD, d) or self.api.notificar(NIM_MODIFY, d)
            finally:
                self._soltar(suyo)
            if self.puesta:
                d.uVersion = VERSION_4
                self.api.notificar(NIM_SETVERSION, d)
            return self.puesta

    def _intentar(self):
        if self._anadir() or time.monotonic() >= self.hasta:
            self.api.u.KillTimer(self.ventana, 1)
            self.lista.set()
        else:
            self.api.u.SetTimer(self.ventana, 1, OTRO_INTENTO_MS, None)

    def _correr(self):
        try:
            self.api = self.api or Windows()
            self._atender()
        except Exception as e:
            anotar(f"icono junto al reloj: {type(e).__name__}: {e}")
        finally:
            self.ventana, self.puesta = None, False
            self.lista.set()

    def _atender(self):
        u, yo = self.api.u, self.api.k.GetModuleHandleW(None)
        self.api.nitido()
        self.renacio = u.RegisterWindowMessageW("TaskbarCreated")
        clase = self.api.Clase(lpfnWndProc=self.api.PROC(self._mensaje), hInstance=yo, lpszClassName=f"BlockDeckIcono{id(self)}")
        if not u.RegisterClassW(ctypes.byref(clase)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            # escondida, pero de verdad: a las HWND_MESSAGE no les llega TaskbarCreated
            self.ventana = u.CreateWindowExW(0, clase.lpszClassName, "BlockDeck", 0, 0, 0, 0, 0, None, None, yo, None)
            if not self.ventana:
                raise ctypes.WinError(ctypes.get_last_error())
            self._intentar()
            m = _Mensaje()
            while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
                u.DispatchMessageW(ctypes.byref(m))
        finally:
            u.UnregisterClassW(clase.lpszClassName, yo)

    def _mensaje(self, ventana, mensaje, w, lp):
        try:
            if mensaje == WM_ICONO:
                self._tocado(lp & 0xFFFF, ctypes.c_short(w & 0xFFFF).value, ctypes.c_short(w >> 16 & 0xFFFF).value)
                return 0
            if mensaje == WM_TIMER:
                self._intentar()
                return 0
            if mensaje == self.renacio:
                self.hasta = math.inf          # sin icono no habria como volver a BlockDeck
                self._intentar()
                return 0
            if mensaje == WM_DESTROY:
                self.api.u.PostQuitMessage(0)
                return 0
        except Exception as e:
            anotar(f"icono junto al reloj: {type(e).__name__}: {e}")
            return 0
        return self.api.u.DefWindowProcW(ventana, mensaje, w, lp)

    def _tocado(self, que, x, y):
        if que in (NIN_SELECT, NIN_KEYSELECT, NIN_BALLOONUSERCLICK):
            self.api.ceder_el_frente()
            _aparte(self.al_abrir)
        elif que == WM_CONTEXTMENU:
            self._menu(x, y)

    def _menu(self, x, y):
        u, piezas = self.api.u, self.menu()
        menu = u.CreatePopupMenu()
        try:
            for i, pieza in enumerate(piezas, 1):
                if pieza is None:
                    u.AppendMenuW(menu, MF_SEPARATOR, 0, None)
                    continue
                _, texto, se_puede, negrita = pieza
                u.AppendMenuW(menu, MF_STRING | (0 if se_puede else MF_GRAYED), i, texto.replace("&", "&&"))          # & subraya una letra
                if negrita:
                    u.SetMenuDefaultItem(menu, i, 0)
            self.api.al_frente(self.ventana)
            i = self.api.elegir_en(menu, x, y, self.ventana)
        finally:
            u.DestroyMenu(menu)
        u.PostMessageW(self.ventana, WM_NULL, 0, 0)          # si no, el menu siguiente se cierra solo
        if i:
            self.api.ceder_el_frente()
            _aparte(self.al_elegir, piezas[i - 1][0])

