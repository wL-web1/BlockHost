"""BlockDeck en Windows - al apagar o reiniciar la PC, Minecraft guarda el mundo antes de cerrarse.

Java corre sin ventana ni consola, asi que Windows lo corta sin avisarle. El vigilante (winsrv.py guardian) si puede enterarse, con una
ventana que nunca se ve: pide ser de los primeros a los que Windows avisa, pide que lo espere, y apaga el servidor guardando.

    Windows pregunta (WM_QUERYENDSESSION) -> "si, pero espera": sale "Minecraft está guardando el mundo"
    Windows apaga    (WM_ENDSESSION, 1)   -> apagar(), y hasta que termine no se contesta
    alguien cancelo  (WM_ENDSESSION, 0)   -> todo sigue igual

Lo que no cubre: un corte de luz, "Apagar de todas formas" y un vigilante que corre sin que nadie haya iniciado sesion.
"""
import ctypes
import threading

WM_DESTROY, WM_CLOSE, WM_QUERYENDSESSION, WM_ENDSESSION = 2, 0x10, 0x11, 0x16
CIERRA_UN_PROGRAMA = 1                  # ENDSESSION_CLOSEAPP: un instalador quiere cerrar programas, la PC no se apaga
DE_LOS_PRIMEROS = 0x3FF                 # los programas normales estan en 0x280: Java sigue vivo mientras se atiende esto
# lo ensena Windows en su pantalla de apagar: en el idioma de Windows, que el vigilante no sabe cual se eligio en BlockDeck
INGLES, PORTUGUES = 0x09, 0x16
MOTIVOS = {INGLES: "Minecraft is saving the world", PORTUGUES: "O Minecraft está salvando o mundo"}
MOTIVO = "Minecraft está guardando el mundo"


class _Mensaje(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint), ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t),
                ("time", ctypes.c_uint32), ("x", ctypes.c_long), ("y", ctypes.c_long)]


class AlApagar:
    """`prendido()`: si hay algo que guardar. `apagar()`: apaga el servidor y vuelve cuando termino."""

    def __init__(self, prendido, apagar, anotar):
        self.prendido, self.apagar, self.anotar = prendido, apagar, anotar
        self.ventana, self.lista, self.hilo = None, threading.Event(), None

    def empezar(self):
        self.hilo = threading.Thread(target=self._correr, daemon=True)
        self.hilo.start()
        self.lista.wait(10)
        return self.ventana is not None

    def terminar(self):
        if self.ventana:
            self.u.PostMessageW(self.ventana, WM_CLOSE, 0, 0)
            self.hilo.join(5)

    # ------------------------------------------------ en el hilo de la ventana
    def _preparar(self):
        asa, entero, texto = ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p
        mensaje = [asa, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        self.PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, *mensaje)
        proc = self.PROC

        class Clase(ctypes.Structure):
            """WNDCLASSW"""
            _fields_ = [("style", ctypes.c_uint), ("lpfnWndProc", proc), ("cbClsExtra", entero), ("cbWndExtra", entero), ("hInstance", asa),
                        ("hIcon", asa), ("hCursor", asa), ("hbrBackground", asa), ("lpszMenuName", texto), ("lpszClassName", texto)]
        u, k = self.u, self.k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        for f, devuelve, recibe in (
                (k.GetModuleHandleW, asa, [texto]), (k.SetProcessShutdownParameters, entero, [ctypes.c_uint32, ctypes.c_uint32]),
                (u.RegisterClassW, ctypes.c_ushort, [ctypes.POINTER(Clase)]), (u.UnregisterClassW, entero, [texto, asa]),
                (u.CreateWindowExW, asa, [ctypes.c_uint32, texto, texto, ctypes.c_uint32, *[entero] * 4, *[asa] * 4]), (u.DestroyWindow, entero, [asa]),
                (u.DefWindowProcW, ctypes.c_ssize_t, mensaje), (u.PostMessageW, entero, mensaje), (u.PostQuitMessage, None, [entero]),
                (u.GetMessageW, entero, [ctypes.POINTER(_Mensaje), asa, ctypes.c_uint, ctypes.c_uint]), (u.DispatchMessageW, ctypes.c_ssize_t, [ctypes.POINTER(_Mensaje)]),
                (u.ShutdownBlockReasonCreate, entero, [asa, texto]), (u.ShutdownBlockReasonDestroy, entero, [asa])):
            f.restype, f.argtypes = devuelve, recibe
        return Clase

    def _correr(self):
        try:
            self._atender(self._preparar())
        except Exception as e:
            self.anotar(f"al apagar la PC: {type(e).__name__}: {e}")
        finally:
            self.ventana = None
            self.lista.set()

    def _atender(self, Clase):
        u, yo = self.u, self.k.GetModuleHandleW(None)
        self.k.SetProcessShutdownParameters(DE_LOS_PRIMEROS, 0)
        self.atiende = self.PROC(self._mensaje)          # guardado: si Python lo tira, Windows llamaria a la nada
        clase = Clase(lpfnWndProc=self.atiende, hInstance=yo, lpszClassName=f"BlockDeckAlApagar{id(self)}")
        if not u.RegisterClassW(ctypes.byref(clase)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            # escondida, pero de verdad: a las HWND_MESSAGE no les llega WM_QUERYENDSESSION
            self.ventana = u.CreateWindowExW(0, clase.lpszClassName, "BlockDeck", 0, 0, 0, 0, 0, None, None, yo, None)
            if not self.ventana:
                raise ctypes.WinError(ctypes.get_last_error())
            self.lista.set()
            m = _Mensaje()
            while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
                u.DispatchMessageW(ctypes.byref(m))
        finally:
            u.UnregisterClassW(clase.lpszClassName, yo)

    def _mensaje(self, ventana, mensaje, w, lp):
        try:
            if mensaje == WM_QUERYENDSESSION:
                if not lp & CIERRA_UN_PROGRAMA and self.prendido():
                    self.u.ShutdownBlockReasonCreate(ventana, MOTIVOS.get(self.k.GetUserDefaultUILanguage() & 0x3FF, MOTIVO))
                return 1
            if mensaje == WM_ENDSESSION:
                self._se_acaba(w and not lp & CIERRA_UN_PROGRAMA)
                self.u.ShutdownBlockReasonDestroy(ventana)
                return 0
            if mensaje == WM_DESTROY:
                self.u.PostQuitMessage(0)
                return 0
        except Exception as e:
            self.anotar(f"al apagar la PC: {type(e).__name__}: {e}")
            return 1
        return self.u.DefWindowProcW(ventana, mensaje, w, lp)

    def _se_acaba(self, de_verdad):
        if not de_verdad or not self.prendido():
            return
        self.anotar("la PC se apaga: se guarda el mundo y se apaga el servidor")
        self.anotar("el servidor se apagó bien" if self.apagar() else "el servidor no se pudo apagar a tiempo")
