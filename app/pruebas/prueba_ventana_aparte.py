"""La ventana en otro programa. Los dos programas y sus tuberias son de verdad; la ventana (pywebview) siempre es de mentira."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from pruebas.programa import S  # noqa: E402

V, N = S.modulos["ventana_aparte"], S.modulos["ventanas"]

# el programa de la ventana tal cual, con un pywebview que anota lo que se le pide y "cierra" cuando se destruye
HIJO = r"""
import os, sys, threading, types
sys.path.insert(0, %(app)r)
modo, registro = %(modo)r, %(registro)r

def anota(*a):
    with open(registro, "a", encoding="utf-8") as f:
        f.write(" ".join(map(str, a)) + "\n")

class Evento(list):
    def __iadd__(self, f):
        self.append(f)
        return self

class Ventana:
    def __init__(self, url):
        self.events, self.native, self.fin, self.vista = types.SimpleNamespace(closing=Evento(), shown=Evento()), None, threading.Event(), threading.Event()
        anota("nace", url)
    def restore(self): pass
    def show(self): anota("mostrar")
    def run_js(self, codigo):
        self.vista.wait()          # como el de verdad: espera a que haya ventana
        anota("js", codigo)
        if codigo == "tocar la X":
            anota("X", self.events.closing[0]())
        if codigo == "caerse":
            os._exit(3)
    def create_file_dialog(self, tipo): return [r"C:\Mundos de Ana"]
    def destroy(self):
        anota("destruida", self.events.closing[0]())
        if modo != "trabada":
            self.fin.set()

w = types.ModuleType("webview")
w.FOLDER_DIALOG = 20
def crear(titulo, url, **k):
    w.una = Ventana(url)
    return w.una
def empezar(**k):
    if modo == "no abre":
        raise RuntimeError("sin WebView2")
    for f in w.una.events.shown: f()
    w.una.vista.set()
    w.una.fin.wait()
w.create_window, w.start = crear, empezar
sys.modules["webview"] = w
import ventana_aparte
ventana_aparte.correr_hijo()
"""


class ConVentana(unittest.TestCase):
    def ventana(self, modo=""):
        carpeta = self.enterContext(tempfile.TemporaryDirectory())
        self.registro = os.path.join(carpeta, "registro.txt")
        programa = os.path.join(carpeta, "hijo.py")
        with open(programa, "w", encoding="utf-8") as f:
            f.write(HIJO % {"app": APP, "modo": modo, "registro": self.registro})
        self.x, self.salio, self.fin = threading.Event(), [], threading.Event()

        def al_salir(se_vio):
            self.salio.append(se_vio)
            self.fin.set()
        v = V.Ventana(self.x.set, al_salir, [sys.executable, "-B", programa])
        self.addCleanup(lambda: v.hijo and (v.cerrar(), v.hijo.wait(10)))
        return v

    def paso(self, linea, segundos=15):
        """Espera a que el hijo anote esa linea."""
        fin = time.monotonic() + segundos
        while time.monotonic() < fin:
            if linea in self.lineas():
                return
            time.sleep(0.02)
        self.fail(f"no paso {linea!r}: {self.lineas()}")

    def lineas(self):
        try:
            with open(self.registro, encoding="utf-8") as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []


class AbrirYCerrar(ConVentana):
    def test_abre_la_direccion_y_la_cierra(self):
        v = self.ventana()
        self.assertFalse(v.viva())
        self.assertTrue(v.abrir("http://127.0.0.1:1/#t=secreto"))
        self.assertTrue(v.viva())
        self.paso("nace http://127.0.0.1:1/#t=secreto")
        self.assertNotIn("secreto", " ".join(v.hijo.args))          # el token no se ve en el Administrador de tareas
        v.cerrar()
        self.assertTrue(self.fin.wait(10))
        self.assertEqual((self.salio, v.viva(), v.hijo.returncode), ([True], False, 0))
        self.assertEqual(self.lineas()[-1], "destruida True")

    def test_pedirla_dos_veces_es_una_sola_ventana(self):
        v = self.ventana()
        v.abrir("http://127.0.0.1:1/")
        uno = v.hijo
        v.abrir("http://127.0.0.1:1/")
        self.assertIs(v.hijo, uno)
        self.paso("mostrar")
        self.assertEqual(sum(x.startswith("nace") for x in self.lineas()), 1)

    def test_se_puede_volver_a_abrir(self):
        v = self.ventana()
        for vez in (1, 2):
            v.abrir(f"http://127.0.0.1:1/{vez}")
            self.paso(f"nace http://127.0.0.1:1/{vez}")
            self.fin.clear()
            v.cerrar()
            self.assertTrue(self.fin.wait(10))
        self.assertEqual(self.salio, [True, True])

    def test_preparada_no_ensena_nada_ni_cuenta_como_abierta(self):
        v = self.ventana()
        v.preparar()
        uno = v.hijo
        self.assertFalse(v.viva())
        v.abrir("http://127.0.0.1:1/")
        self.assertIs(v.hijo, uno)
        self.paso("nace http://127.0.0.1:1/")


class LaX(ConVentana):
    def test_avisa_y_la_ventana_sigue_hasta_que_blockdeck_decida(self):
        v = self.ventana()
        v.abrir("http://127.0.0.1:1/")
        v.js("tocar la X")
        self.assertTrue(self.x.wait(10))
        self.paso("X False")
        self.assertTrue(v.viva())
        self.assertEqual(self.salio, [])

    def test_si_blockdeck_se_muere_la_ventana_se_cierra(self):
        v = self.ventana()
        v.abrir("http://127.0.0.1:1/")
        self.paso("nace http://127.0.0.1:1/")
        v.hijo.stdin.close()
        self.assertEqual(v.hijo.wait(10), 0)

    def test_si_se_cae_sola_se_sabe(self):
        v = self.ventana()
        v.abrir("http://127.0.0.1:1/")
        v.js("caerse")
        self.assertTrue(self.fin.wait(10))
        self.assertEqual((self.salio, v.viva()), ([True], False))

    def test_si_no_pudo_abrirse_no_es_lo_mismo_que_cerrarla(self):
        v = self.ventana("no abre")
        v.abrir("http://127.0.0.1:1/")
        self.assertTrue(self.fin.wait(10))
        self.assertEqual(self.salio, [False])

    def test_trabada_se_termina(self):
        v = self.ventana("trabada")
        v.abrir("http://127.0.0.1:1/")
        self.paso("nace http://127.0.0.1:1/")
        with mock.patch.object(V, "ESPERA_CERRAR_S", 0.5), mock.patch.object(V, "anotar") as anotar:
            v.cerrar()
        self.assertTrue(self.fin.wait(10))
        anotar.assert_called_once()

    def test_si_no_arranca_lo_dice(self):
        v = V.Ventana(None, None, [os.path.join(APP, "no existe.exe")])
        with mock.patch.object(V, "anotar"):
            self.assertFalse(v.abrir("http://127.0.0.1:1/"))
        self.assertFalse(v.viva())


class ElegirCarpeta(ConVentana):
    def test_la_pide_a_la_ventana(self):
        v = self.ventana()
        v.abrir("http://127.0.0.1:1/")
        with mock.patch.object(N, "ES_VENTANA", [True]), mock.patch.object(N, "APARTE", [v]):
            self.assertEqual(N.elegir_carpeta(), r"C:\Mundos de Ana")
            v.cerrar()
            with self.assertRaises(ValueError):
                N.elegir_carpeta()

    def test_si_la_ventana_se_cae_no_espera_para_siempre(self):
        v = self.ventana()
        v.abrir("http://127.0.0.1:1/")
        with mock.patch.object(v, "_decir", side_effect=lambda **o: V._mandar(v.hijo.stdin, v.escribe, js="caerse")):
            self.assertEqual(v.elegir_carpeta(), "")


class Ordenes(unittest.TestCase):
    def test_lo_que_no_se_entiende_se_ignora(self):
        self.assertEqual(list(V._ordenes(["roto\n", "[1]\n", json.dumps({"js": "a\nb"}) + "\n"])), [("js", "a\nb")])

    def test_el_comando(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(V.comando(), [sys.executable, "--ventana"])


if __name__ == "__main__":
    unittest.main()
