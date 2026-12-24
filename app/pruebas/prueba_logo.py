"""Fase 4 del plan 2: el logo sale en cada lugar donde Windows, Linux, el navegador o Discord ponen uno."""
import ctypes
import json
import os
import re
import struct
import sys
import types
import unittest
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(APP)
sys.path.insert(0, APP)
import avisos  # noqa: E402
import burbuja  # noqa: E402
import linux_agente  # noqa: E402
import nucleo  # noqa: E402
import servidor as S  # noqa: E402
import ventanas  # noqa: E402

PNG = b"\x89PNG"


def leer(*partes):
    with open(os.path.join(RAIZ, *partes), encoding="utf-8-sig") as f:
        return f.read()


class PruebaLogo(unittest.TestCase):
    def test_los_archivos_del_logo(self):
        with open(os.path.join(APP, "icono.ico"), "rb") as f:
            _, tipo, cuantos = struct.unpack("<3H", f.read(6))
            lados = {f.read(16)[0] or 256 for _ in range(cuantos)}
        self.assertEqual(tipo, 1)
        self.assertLessEqual({16, 32, 48, 256}, lados)         # barra, avisos, escritorio y Alt+Tab
        for f in (("app", "icono.png"), ("app", "web", "icono.png"), ("docs", "guia", "icono.png")):
            with open(os.path.join(RAIZ, *f), "rb") as png:
                self.assertEqual(png.read(4), PNG, f)

    def test_ventana_y_barra_de_tareas(self):
        w = types.ModuleType("webview")
        w.create_window, w.start = mock.Mock(), mock.Mock()
        with mock.patch.dict(sys.modules, {"webview": w}), mock.patch.object(ventanas, "_marca_en_la_barra") as barra:
            self.assertTrue(ventanas.ventana_propia("http://127.0.0.1:1/"))
        self.assertEqual(w.start.call_args.kwargs["icon"], nucleo.ICONO)
        barra.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "la barra de tareas de Windows")
    def test_sin_instalar_la_barra_no_la_junta_con_python(self):
        shell = mock.Mock()
        with mock.patch.object(ventanas.ctypes, "WinDLL", return_value=shell):
            ventanas._marca_en_la_barra()
            shell.SetCurrentProcessExplicitAppUserModelID.assert_called_once()
            with mock.patch.object(sys, "frozen", True, create=True):         # instalada ya es BlockDeck.exe
                ventanas._marca_en_la_barra()
            shell.SetCurrentProcessExplicitAppUserModelID.assert_called_once()

    def test_pestana_del_navegador(self):
        self.assertIn('<link rel="icon" type="image/png" href="/icono.png">', leer("app", "web", "index.html"))
        for ruta in ("/icono.png", "/favicon.ico"):
            nombre, tipo = S.ESTATICOS[ruta]
            self.assertEqual(tipo, "image/png")
            self.assertTrue(os.path.isfile(os.path.join(APP, "web", nombre)))
        for guia in (("docs", "guia", "index.html"), ("docs", "guia", "en", "index.html")):
            self.assertRegex(leer(*guia), r'<link rel="icon" href="[./]*icono\.png">')

    def test_programa_instalador_y_accesos(self):
        self.assertIn('"icono.ico"', leer("build", "BlockDeck.spec"))
        iss = leer("build", "instalador.iss")
        self.assertIn("SetupIconFile=..\\app\\icono.ico", iss)
        self.assertIn("UninstallDisplayIcon={app}\\app\\BlockDeck.exe", iss)
        accesos = re.findall(r'^Name: "\{user(?:programs|desktop)\}.*$', iss, re.M)
        self.assertEqual(len(accesos), 2)
        for a in accesos:                                       # usan el icono del programa
            self.assertIn("BlockDeck.exe", a)
        for archivo in ("icono.ico", "icono.png"):              # viajan en el paquete
            self.assertIn(f'"{archivo}"', leer("build", "empaquetar.py"))

    def test_menu_de_linux(self):
        escritos = {}
        with mock.patch.object(linux_agente, "_escribir_acceso", side_effect=lambda n, t: escritos.setdefault(n, t)):
            linux_agente.crear_acceso_menu("/opt/BlockDeck/app/BlockDeck")
        self.assertEqual(len(escritos), 2)
        for texto in escritos.values():
            self.assertRegex(texto, r"(?m)^Icon=/opt/BlockDeck/app.icono\.png$")

    def test_aviso_de_linux(self):
        with mock.patch.object(burbuja, "SISTEMA", "linux"), mock.patch.object(burbuja.subprocess, "run") as run:
            burbuja.mostrar("Titulo", "Texto")
        orden = run.call_args[0][0]
        self.assertIn(f"--icon={burbuja.ICONO}", orden[:orden.index("--")])

    @unittest.skipUnless(sys.platform == "win32", "el aviso de Windows")
    def test_aviso_de_windows_lleva_el_logo(self):
        user = ctypes.WinDLL("user32")
        with mock.patch.object(user, "LoadIconW", side_effect=AssertionError("salio el icono de fabrica")):
            icono = burbuja._icono_de_la_app(user)
        self.assertTrue(icono)
        user.DestroyIcon(ctypes.c_void_p(icono))

    def test_aviso_de_discord(self):
        with mock.patch.object(avisos.urllib.request, "build_opener") as abrir:
            self.assertEqual(avisos._discord("https://discord.com/api/webhooks/1/x", "hola"), "")
        cuerpo = json.loads(abrir.return_value.open.call_args[0][0].data)
        self.assertEqual(cuerpo["avatar_url"], avisos.LOGO_URL)
        self.assertTrue(cuerpo["avatar_url"].startswith(f"https://raw.githubusercontent.com/{nucleo.REPO}/"))


if __name__ == "__main__":
    unittest.main()
