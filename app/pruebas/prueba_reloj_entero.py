"""BlockDeck entero, abierto como lo abre la persona: el programa, su servidor local y el programa de la ventana son de verdad.
Solo la ventana (pywebview) y el icono son de mentira."""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import pruebas  # noqa: E402, F401  (la casa temporal)

ANOTAR = r"""
import os, sys, threading, time, types
sys.path.insert(0, %(app)r)
carpeta = %(carpeta)r
def anota(*a):          # cada programa en su archivo: dos agregando al mismo se pisan
    with open(os.path.join(carpeta, f"registro-{os.getpid()}.txt"), "a", encoding="utf-8") as f:
        f.write(f"{time.time():.6f} " + " ".join(map(str, a)) + "\n")
def pedido(nombre):
    ruta = os.path.join(carpeta, nombre)
    if os.path.exists(ruta):
        os.remove(ruta)
        return True
"""
VENTANA = ANOTAR + r"""
import json, urllib.request
class Evento(list):
    def __iadd__(self, f):
        self.append(f)
        return self
class Ventana:
    native = None
    def __init__(self, url):
        self.url, self.fin = url, threading.Event()
        self.events = types.SimpleNamespace(closing=Evento(), shown=Evento())
        anota("ventana", url.split("#t=")[1].partition("&")[2])
    def restore(self): pass
    def show(self): anota("delante")
    def run_js(self, codigo):          # la pagina contesta donde esta
        anota("pagina", codigo.split("'")[0].split()[1])
        base, _, resto = self.url.partition("/#t=")
        d = json.dumps({"op": "contesta", "seccion": "mundo/mundos"}).encode()
        urllib.request.urlopen(urllib.request.Request(base + "/api/segundo_plano", data=d, headers={"X-Token": resto.partition("&")[0], "Origin": base, "Content-Type": "application/json"})).close()
    def destroy(self):
        self.fin.set()
w = types.ModuleType("webview")
w.FOLDER_DIALOG = 20
def crear(titulo, url, **k):
    w.una = Ventana(url)
    return w.una
def empezar(**k):
    for f in w.una.events.shown: f()
    while not w.una.fin.wait(0.05):
        if pedido("X"):
            w.una.events.closing[0]()
    anota("ventana cerrada")
w.create_window, w.start = crear, empezar
sys.modules["webview"] = w
import ventana_aparte
ventana_aparte.correr_hijo()
"""
PROGRAMA = ANOTAR + r"""
import functools
import segundo_plano, servidor
class Bandeja:
    def __init__(self, *a): pass
    def poner(self, espera_s=0):
        anota("icono puesto")
        return True
    def quitar(self): anota("icono quitado")
    def decir(self, texto): pass
    def avisar(self, *a): pass
segundo_plano.Bandeja = Bandeja
segundo_plano.Ventana = functools.partial(segundo_plano.Ventana, orden=[sys.executable, "-B", os.path.join(carpeta, "ventana.py")])
servidor.main()
"""


@unittest.skipUnless(sys.platform == "win32", "el segundo plano es de Windows")
class Entero(unittest.TestCase):
    def setUp(self):
        self.carpeta = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        self.casa = os.path.join(self.carpeta, "casa")
        os.makedirs(os.path.join(self.casa, "BlockHost"))
        for nombre, texto in (("ventana.py", VENTANA), ("programa.py", PROGRAMA)):
            with open(os.path.join(self.carpeta, nombre), "w", encoding="utf-8") as f:
                f.write(texto % {"app": APP, "carpeta": self.carpeta})
        self.vivos = []
        self.addCleanup(lambda: [p.kill() or p.wait(10) for p in self.vivos if p.poll() is None])

    def abrir(self, *args):
        p = subprocess.Popen([sys.executable, "-B", os.path.join(self.carpeta, "programa.py"), *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env={**os.environ, "LOCALAPPDATA": self.casa, "USERPROFILE": self.casa, "HOME": self.casa}, creationflags=0x08000000)
        self.vivos.append(p)
        return p

    def lineas(self):
        todas = []
        for ruta in glob.glob(os.path.join(self.carpeta, "registro-*.txt")):
            with open(ruta, encoding="utf-8") as f:
                todas += [linea.rstrip("\n").split(" ", 1) for linea in f if linea.endswith("\n")]
        return [texto for _, texto in sorted(todas)]

    def esperar(self, condicion, que):
        fin = time.monotonic() + 25
        while not condicion():
            self.assertLess(time.monotonic(), fin, f"no paso: {que}. {self.lineas()}")
            time.sleep(0.05)

    def lleva(self, *lineas):
        """Lo ultimo que paso. La ventana y el icono son dos programas: entre ellos el orden no es fijo."""
        self.esperar(lambda: sorted(self.lineas()[-len(lineas):]) == sorted(lineas), lineas)

    def tocar_la_x(self):
        open(os.path.join(self.carpeta, "X"), "w").close()

    def lock(self):
        for datos in ("BlockHost", "BlockDeck"):
            try:
                with open(os.path.join(self.casa, datos, "app.lock"), encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                pass
        return None

    def pedir(self, op, **d):
        info = self.lock()
        base = f"http://127.0.0.1:{info['puerto']}"
        with urllib.request.urlopen(urllib.request.Request(base + "/api/segundo_plano", data=json.dumps({"op": op, **d}).encode(),
                                                           headers={"X-Token": info["token"], "Origin": base, "Content-Type": "application/json"}), timeout=10) as r:
            return json.load(r)

    def test_un_dia_de_uso(self):
        p = self.abrir("--seccion", "ajustes/acerca")
        self.lleva("ventana p=ajustes/acerca", "icono quitado")
        self.assertEqual(self.pedir("poner", x="reloj")["x"], "reloj")
        self.tocar_la_x()
        self.lleva("pagina dondeEstoy", "icono puesto", "ventana cerrada")
        self.assertTrue(self.pedir("ver")["puede"])          # sigue vivo, sin ventana
        self.assertEqual(self.abrir().wait(25), 0)          # se vuelve a abrir: es el mismo BlockDeck, donde estaba
        self.lleva("ventana p=mundo/mundos", "icono quitado")
        self.assertEqual(self.abrir().wait(25), 0)          # y otra vez, con la ventana ya abierta: se pone delante
        self.esperar(lambda: "delante" in self.lineas(), "delante")
        self.assertFalse(self.pedir("salir")["ok"])          # el instalador no cierra una ventana a la vista
        self.assertIsNone(p.poll())
        self.tocar_la_x()
        self.esperar(lambda: self.lineas().count("ventana cerrada") == 2, "la segunda X")
        self.assertTrue(self.pedir("salir")["ok"])
        self.assertEqual(p.wait(25), 0)
        self.assertIsNone(self.lock())
        self.assertEqual(self.lineas()[-1], "icono quitado")

    def test_al_prender_la_pc(self):
        p = self.abrir("--junto-al-reloj")
        self.lleva("icono puesto")
        self.assertEqual(self.abrir("--junto-al-reloj").wait(25), 0)          # ya corria: no hace nada
        self.lleva("icono puesto")
        self.assertIsNone(p.poll())
        self.assertTrue(self.pedir("mostrar")["ok"])
        self.lleva("ventana ", "icono quitado")

    def test_sin_haber_entrado_la_x_cierra_todo(self):
        p = self.abrir()
        self.lleva("ventana ", "icono quitado")
        self.tocar_la_x()
        self.assertEqual(p.wait(25), 0)
        self.assertNotIn("icono puesto", self.lineas())

    def test_nadie_mas_puede_pedirle_cosas(self):
        self.abrir()
        self.lleva("ventana ", "icono quitado")
        info = self.lock()
        r = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/segundo_plano", data=b'{"op": "mostrar"}', headers={"X-Token": "otro", "Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(r, timeout=10)
        self.assertIn(e.exception.code, (401, 403))
        e.exception.close()


if __name__ == "__main__":
    unittest.main()
