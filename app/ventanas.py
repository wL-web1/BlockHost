"""La ventana de la app y las paginas que se abren en el navegador."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request

from hijos import entorno_hijo
from nucleo import DATOS, ICONO, LOCK_F, OPERACION, REPO, SISTEMA, anotar, cargar, guardar


ES_VENTANA = [False]                  # True en el BlockDeck que se abre (no en el agente), aunque su ventana este cerrada
AL_SALIR = []                         # lo que hay que soltar antes de que este BlockDeck termine
APARTE = [None]                       # en Windows, la ventana que corre en otro programa (ventana_aparte.Ventana)


COLOR_F, COLOR_FABRICA, COLOR_OK = os.path.join(DATOS, "color-ventana.json"), "#0b0d10", re.compile(r"#[0-9a-f]{6}\Z")


def color_ventana():
    """El fondo del tema puesto: la ventana nace de ese color y no hay un destello oscuro (o claro) antes de la pagina."""
    try:
        color = cargar(COLOR_F, {}).get("color")
    except OSError:          # no se dejo leer: solo es un color
        color = None
    return color if isinstance(color, str) and COLOR_OK.match(color) else COLOR_FABRICA


def recordar_color(d):
    if not (isinstance(d.get("color"), str) and COLOR_OK.match(d["color"])):
        raise ValueError("")
    guardar(COLOR_F, {"color": d["color"]})
    return {"ok": True}


SIN_VENTANA = "Aquí no se puede elegir una carpeta. Comprímela en un .zip y elige ese archivo."
ESPERA_CERRAR = "Hay un cambio en curso. BlockDeck se cierra solo cuando termine."


def despedirse():
    """Antes de cada os._exit: si no, quedan un icono muerto junto al reloj y una ventana sin servidor."""
    for f in AL_SALIR:
        try:
            f()
        except Exception as e:
            anotar(f"al salir: {type(e).__name__}: {e}")


class CierreConCuidado:
    """Cerrar la ventana a mitad de un cambio: se avisa, se espera a que termine y entonces se cierra sola."""

    def __init__(self, ventana, esperar):
        self.ventana, self.esperar = ventana, esperar
        self.esperando = self.ya = False

    def al_cerrar(self):
        """Evento `closing` de pywebview: False = no cerrar todavia."""
        if self.ya or not OPERACION.locked():
            return True
        # en otro hilo: este es el de la ventana, y hablarle a la pagina desde aqui la congela
        threading.Thread(target=self._avisar if self.esperando else self._cerrar_al_terminar, daemon=True).start()
        self.esperando = True
        return False

    def _avisar(self):
        self.ventana.run_js(f"typeof aviso === 'function' && aviso({json.dumps(ESPERA_CERRAR)}, 'mal')")

    def _cerrar_al_terminar(self):
        anotar("la ventana espera a que termine el cambio en curso para cerrarse")
        try:
            self._avisar()
        except Exception as e:           # sin pagina que contestar: se espera igual
            anotar(f"no se pudo avisar en la ventana: {type(e).__name__}")
        self.esperar()
        self.ya = True
        self.ventana.destroy()


def _marca_en_la_barra():
    """Sin instalar, la barra de tareas de Windows junta la ventana con Python y pone el logo de Python."""
    if SISTEMA == "windows" and not getattr(sys, "frozen", False):
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p("BlockHost.App"))


def ventana_propia(url, esperar=None, al_crear=None):
    """Ventana de aplicacion propia (sin barra ni menus de navegador). Devuelve False si no se puede.
    esperar: lo que hay que esperar si se cierra a mitad de un cambio (solo la ventana que hace los cambios).
    al_crear(ventana): en Windows, quien la maneja desde el otro programa (ventana_aparte.py)."""
    try:
        import webview
    except Exception:      # sin pywebview (o roto): navegador
        return False
    try:   # en Linux sin GTK ni Qt, pywebview lanza al arrancar: entonces se usa el navegador
        ventana = webview.create_window("BlockDeck", url, width=1380, height=900, min_size=(1040, 700),
                                        background_color=color_ventana(), text_select=True)
        if esperar:
            ventana.events.closing += CierreConCuidado(ventana, esperar).al_cerrar
        if al_crear:
            al_crear(ventana)
        _marca_en_la_barra()
        webview.start(private_mode=False, storage_path=os.path.join(DATOS, "app-web"), icon=ICONO if os.path.isfile(ICONO) else None)
    except Exception as e:
        anotar(f"la ventana propia no abrio ({type(e).__name__}); se usa el navegador")
        return False
    return True


def pedir_carpeta(ventana):
    import webview
    tipo = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
    elegido = ventana.create_file_dialog(tipo)
    return str(elegido[0]) if elegido else ""


def elegir_carpeta():
    """La ventana del sistema para elegir una carpeta de esta PC. "" si no se eligio."""
    if not ES_VENTANA[0]:
        raise ValueError(SIN_VENTANA)
    if APARTE[0]:
        if not APARTE[0].viva():
            raise ValueError(SIN_VENTANA)
        return APARTE[0].elegir_carpeta()
    import webview
    if not webview.windows:          # la app se abrio en el navegador
        raise ValueError(SIN_VENTANA)
    return pedir_carpeta(webview.windows[0])


def _navegadores():
    """Navegadores que saben abrir una ventana tipo app (--app=), segun el sistema."""
    if SISTEMA == "windows":
        return [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    lista = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             "/Applications/Chromium.app/Contents/MacOS/Chromium"] if SISTEMA == "mac" else []
    for nombre in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "microsoft-edge-stable"):
        ruta = shutil.which(nombre)
        if ruta:
            lista.append(ruta)
    return lista


def abrir_ventana(url):
    perfil = os.path.join(DATOS, "ventana")
    for exe in _navegadores():
        if os.path.exists(exe):
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={perfil}", "--window-size=1380,900",
                              "--no-first-run", "--no-default-browser-check", "--disable-sync",
                              "--disable-features=Translate,msEdgeTranslate,msUndersideButton,msEdgeSidebarV2,AutofillServerCommunication",
                              "--password-store=basic"], env=entorno_hijo())
            return
    abrir_url(url)


DESCARGAS_URL = f"https://github.com/{REPO}/releases/latest"
GUIA_URL = ""        # donde esta publicada docs/guia, con / al final. Vacia = todavia en ningun lado, y Ayuda no ofrece abrirla


def abrir_url(url):
    """Abre una direccion en el navegador de siempre. En Linux con xdg-open y el entorno limpio (sin las librerias del paquete)."""
    if SISTEMA == "linux":
        try:
            subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, env=entorno_hijo())
            return
        except OSError:
            pass
    import webbrowser
    webbrowser.open(url)


def pedir(op):
    """Le pide algo al BlockDeck que ya corre (segundo_plano.usar). False si no hay, no sabe o no quiso."""
    info = cargar(LOCK_F, None)
    try:
        base = f"http://127.0.0.1:{info['puerto']}"
        req = urllib.request.Request(base + "/api/segundo_plano", data=json.dumps({"op": op}).encode(), method="POST",
                                     headers={"X-Token": info["token"], "Content-Type": "application/json", "Origin": base})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read()).get("ok") is True
    except Exception:
        return False


def instancia_existente(mostrar=True):
    """Si la app ya esta abierta, vuelve su ventana (o se abre otra). mostrar=False: solo dice si ya corre."""
    info = cargar(LOCK_F, None)
    if not info:
        return False
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/ping", headers={"X-Token": info["token"]})
        urllib.request.urlopen(req, timeout=2).close()
    except Exception:
        return False
    if not mostrar:
        return True
    if SISTEMA == "windows":
        ctypes.WinDLL("user32").AllowSetForegroundWindow(0xFFFFFFFF)          # el clic lo recibio este programa: que la otra se ponga delante
        if pedir("mostrar"):
            return True
    url = f"http://127.0.0.1:{info['puerto']}/#t={info['token']}"
    if not ventana_propia(url):
        abrir_ventana(url)
    return True


def ventana_abierta():
    """True si hay una ventana de BlockDeck abierta en esta PC (app.lock y contesta /api/ping)."""
    info = cargar(LOCK_F, None)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/ping", headers={"X-Token": info["token"]})
        urllib.request.urlopen(req, timeout=2).close()
        return True
    except Exception:
        return False
