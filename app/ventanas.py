"""La ventana de la app y las paginas que se abren en el navegador."""
import os
import shutil
import subprocess
import urllib.request

from hijos import entorno_hijo
from nucleo import DATOS, LOCK_F, REPO, SISTEMA, anotar, cargar


ES_VENTANA = [False]                  # True solo en el proceso de la ventana (no en el agente)


def ventana_propia(url):
    """Ventana de aplicacion propia (sin barra ni menus de navegador). Devuelve False si no se puede."""
    try:
        import webview
    except Exception:      # sin pywebview (o roto): navegador
        return False
    try:   # en Linux sin GTK ni Qt, pywebview lanza al arrancar: entonces se usa el navegador
        webview.create_window("BlockHost", url, width=1380, height=900, min_size=(1040, 700),
                              background_color="#0b2f57", text_select=True)
        webview.start(private_mode=False, storage_path=os.path.join(DATOS, "app-web"))
    except Exception as e:
        anotar(f"la ventana propia no abrio ({type(e).__name__}); se usa el navegador")
        return False
    return True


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


def instancia_existente():
    """Si la app ya esta abierta, solo se abre otra ventana."""
    info = cargar(LOCK_F, None)
    if not info:
        return False
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/ping", headers={"X-Token": info["token"]})
        urllib.request.urlopen(req, timeout=2)
    except Exception:
        return False
    url = f"http://127.0.0.1:{info['puerto']}/#t={info['token']}"
    if not ventana_propia(url):
        abrir_ventana(url)
    return True


def ventana_abierta():
    """True si hay una ventana de BlockHost abierta en esta PC (app.lock y contesta /api/ping)."""
    info = cargar(LOCK_F, None)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/ping", headers={"X-Token": info["token"]})
        urllib.request.urlopen(req, timeout=2)
        return True
    except Exception:
        return False
