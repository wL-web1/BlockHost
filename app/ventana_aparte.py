"""La ventana de BlockDeck en su propio programa (Windows): al cerrarla se devuelve toda su memoria, y BlockDeck puede seguir junto al reloj.

    BlockDeck.exe             servidor local, sesion, avisos e icono. Nunca carga la ventana
      BlockDeck.exe --ventana     solo la ventana

Hablan por la entrada y la salida del segundo, un JSON por linea. La direccion lleva el token: va por ahi y no en la linea de comandos,
que cualquier programa de esta PC puede leer. Si el primero se muere, la tuberia se corta y la ventana se cierra.

    al hijo:   {"abrir": url} {"mostrar": 1} {"cerrar": 1} {"js": codigo} {"carpeta": 1}
    al padre:  {"abierta": 1} {"no_pude": 1} {"quiere_cerrar": 1} {"carpeta": ruta}
"""
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading

from nucleo import SISTEMA, anotar

ESPERA_CERRAR_S = 10
SW_RESTORE = 9


def _mandar(salida, candado, **orden):
    """False si el otro ya no esta."""
    try:
        with candado:
            salida.write(json.dumps(orden) + "\n")
            salida.flush()
        return True
    except (OSError, ValueError):          # ValueError: ya estaba cerrada
        return False


def _ordenes(entrada):
    for linea in entrada:
        try:
            orden = json.loads(linea)
        except ValueError:
            continue
        if isinstance(orden, dict):
            yield from orden.items()


# ---------------------------------------------------------------- el programa de la ventana
def conectar_salidas():
    """El .exe es de ventana: sin consola, sys.stdout es None. Se conectan los manejadores que paso quien lo llamo."""
    if SISTEMA != "windows" or not getattr(sys, "frozen", False):
        return
    import msvcrt
    k = ctypes.WinDLL("kernel32")
    k.GetStdHandle.restype = ctypes.c_void_p
    for n, modo, attr in ((-10, os.O_RDONLY, "stdin"), (-11, os.O_WRONLY, "stdout"), (-12, os.O_WRONLY, "stderr")):
        try:
            h = k.GetStdHandle(n)
            if h and h != ctypes.c_void_p(-1).value:
                setattr(sys, attr, open(msvcrt.open_osfhandle(h, modo), "r" if attr == "stdin" else "w", encoding="utf-8",
                                        errors="replace", **({} if attr == "stdin" else {"buffering": 1})))
        except OSError:
            pass


def _al_frente(ventana):
    ventana.restore()
    ventana.show()
    if SISTEMA == "windows" and ventana.native is not None:
        u, asa = ctypes.WinDLL("user32"), ctypes.c_void_p(ventana.native.Handle.ToInt64())
        if u.IsIconic(asa):
            u.ShowWindow(asa, SW_RESTORE)
        u.SetForegroundWindow(asa)


class Hijo:
    def __init__(self, entrada, salida):
        self.ordenes, self.salida, self.candado = _ordenes(entrada), salida, threading.Lock()
        self.ventana, self.ya = None, False

    def decir(self, **que):
        return _mandar(self.salida, self.candado, **que)

    def al_cerrar(self):
        """La X: que decida BlockDeck. Si ya no esta, se cierra y listo."""
        return self.ya or not self.decir(quiere_cerrar=1)

    def con_ventana(self, ventana):
        self.ventana = ventana
        ventana.events.closing += self.al_cerrar
        ventana.events.shown += lambda: self.decir(abierta=1)
        threading.Thread(target=self._obedecer, daemon=True).start()

    def _obedecer(self):
        for que, valor in self.ordenes:
            if que == "cerrar":
                break
            try:
                if que in ("abrir", "mostrar"):
                    _al_frente(self.ventana)
                elif que == "js":
                    self.ventana.run_js(valor)
                elif que == "carpeta":          # aparte: mientras la persona elige se puede pedir otra cosa
                    threading.Thread(target=self._carpeta, daemon=True).start()
            except Exception as e:
                anotar(f"ventana: no se pudo {que}: {type(e).__name__}")
        self.ya = True
        self.ventana.destroy()

    def _carpeta(self):
        ruta = ""
        try:
            from ventanas import pedir_carpeta
            ruta = pedir_carpeta(self.ventana)
        finally:
            self.decir(carpeta=ruta)

    def correr(self):
        """Espera la primera direccion: asi se puede arrancar antes de que el servidor este listo."""
        url = next((v for q, v in self.ordenes if q in ("abrir", "cerrar")), None)
        if not isinstance(url, str):
            return
        from ventanas import ventana_propia
        if not ventana_propia(url, al_crear=self.con_ventana):
            self.decir(no_pude=1)


def correr_hijo():
    conectar_salidas()
    entrada, salida = sys.stdin, sys.stdout
    sys.stdout = sys.stderr          # lo que escriba otra libreria no se mezcla con las ordenes
    if entrada is None or salida is None:
        return
    Hijo(entrada, salida).correr()
    os._exit(0)          # WebView2 deja hilos que retrasan el cierre


# ---------------------------------------------------------------- lo que ve BlockDeck
def comando():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--ventana"]
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "servidor.py"), "--ventana"]


class Ventana:
    """al_pedir_cerrar(): la persona toco la X.   al_salir(se_vio): ya no hay ventana; `se_vio` es False si nunca pudo abrirse.
    Los dos se llaman en un hilo aparte."""

    def __init__(self, al_pedir_cerrar, al_salir, orden=None):
        self.al_pedir_cerrar, self.al_salir, self.orden = al_pedir_cerrar, al_salir, orden or comando()
        self.candado, self.escribe, self.hijo, self.carpetas = threading.RLock(), threading.Lock(), None, None
        self.pedida = None          # el hijo al que ya se le dio una direccion

    def viva(self):
        """Hay una ventana, o ya viene en camino."""
        with self.candado:
            return self.hijo is not None and self.pedida is self.hijo and self.hijo.poll() is None

    def preparar(self):
        """Arranca el programa de la ventana sin ensenar nada todavia."""
        with self.candado:
            if self.hijo is not None and self.hijo.poll() is None:
                return
            self.carpetas = queue.Queue()
            self.hijo = subprocess.Popen(self.orden, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8",
                                         creationflags=0x08000000 if SISTEMA == "windows" else 0)
            threading.Thread(target=self._escuchar, args=(self.hijo, self.carpetas), daemon=True).start()

    def _decir(self, **orden):
        hijo = self.hijo
        return hijo is not None and _mandar(hijo.stdin, self.escribe, **orden)

    def abrir(self, url):
        """Abre la ventana en `url`; si ya hay una, solo la pone delante. False si no se pudo arrancar."""
        with self.candado:
            if self.viva():
                return self.mostrar()
            try:
                self.preparar()
            except OSError as e:
                anotar(f"no arranco la ventana: {type(e).__name__}")
                return False
            self.pedida = self.hijo
            return self._decir(abrir=url)

    def mostrar(self):
        return self._decir(mostrar=1)

    def js(self, codigo):
        return self._decir(js=codigo)

    def elegir_carpeta(self):
        """Espera lo que la persona tarde. "" si no eligio o si la ventana se cerro."""
        carpetas = self.carpetas
        if not self.viva() or not self._decir(carpeta=1):
            return ""
        return carpetas.get()

    def cerrar(self):
        with self.candado:
            hijo = self.hijo
            if hijo is None or hijo.poll() is not None:
                return
            self._decir(cerrar=1)
        try:
            hijo.wait(ESPERA_CERRAR_S)
        except subprocess.TimeoutExpired:          # trabada: es nuestra y no guarda nada
            anotar("la ventana no se cerro sola; se termina")
            hijo.kill()

    def _escuchar(self, hijo, carpetas):
        se_vio = False
        for que, valor in _ordenes(hijo.stdout):
            if que == "abierta":
                se_vio = True
            elif que == "quiere_cerrar":
                threading.Thread(target=self.al_pedir_cerrar, daemon=True).start()
            elif que == "carpeta":
                carpetas.put(valor)
        carpetas.put("")          # quien esperaba una carpeta deja de esperar
        hijo.wait()
        for f in (hijo.stdin, hijo.stdout):
            try:
                f.close()
            except OSError:
                pass
        with self.candado:
            era_la_de_ahora = self.pedida is hijo          # si no, ya se abrio otra
            if era_la_de_ahora:
                self.pedida = None
        if era_la_de_ahora:
            self.al_salir(se_vio)
