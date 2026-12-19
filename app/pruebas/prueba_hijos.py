"""Pruebas de hijos.entorno_hijo y de que los procesos hijos no heredan las librerias del paquete (LD_LIBRARY_PATH).

    cd app && python -m unittest pruebas.prueba_hijos -v
"""
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
_TMP_IMPORT = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = _TMP_IMPORT          # servidor calcula DATOS al importarse
os.environ["USERPROFILE"] = _TMP_IMPORT
import actualizar_linux  # noqa: E402
import hijos  # noqa: E402
import linux_agente  # noqa: E402
import servidor as S  # noqa: E402

PAQUETE = "/home/ana/.local/share/BlockHost/app/_internal"


def _congelado_linux(entorno):
    """Como el paquete de Linux: sys.frozen, sys.platform linux y el entorno que deja PyInstaller."""
    return [mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "platform", "linux"),
            mock.patch.dict(os.environ, entorno, clear=False)]


class _Parches:
    def __init__(self, parches):
        self.parches = parches

    def __enter__(self):
        for p in self.parches:
            p.start()

    def __exit__(self, *a):
        for p in reversed(self.parches):
            p.stop()


class PruebaEntornoHijo(unittest.TestCase):
    def test_restaura_el_original(self):
        base = {"LD_LIBRARY_PATH": PAQUETE, "LD_LIBRARY_PATH_ORIG": "/opt/lib", "HOME": "/home/ana"}
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "platform", "linux"):
            env = hijos.entorno_hijo(base)
        self.assertEqual(env, {"LD_LIBRARY_PATH": "/opt/lib", "HOME": "/home/ana"})
        self.assertEqual(base["LD_LIBRARY_PATH"], PAQUETE)            # no cambia el original

    def test_quita_si_antes_no_habia(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "platform", "linux"):
            env = hijos.entorno_hijo({"LD_LIBRARY_PATH": PAQUETE, "PATH": "/usr/bin"})
        self.assertEqual(env, {"PATH": "/usr/bin"})

    def test_sin_paquete_no_cambia(self):
        base = {"LD_LIBRARY_PATH": "/mi/lib", "PATH": "/usr/bin"}
        with mock.patch.object(sys, "platform", "linux"):
            if hasattr(sys, "frozen"):
                self.skipTest("corre congelado")
            self.assertEqual(hijos.entorno_hijo(base), base)

    def test_windows_no_cambia(self):
        base = {"LD_LIBRARY_PATH": "x", "PATH": "C:\\"}
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(hijos.entorno_hijo(base), base)


class PruebaPuntosDeArranque(unittest.TestCase):
    """Cada lugar que abre un programa del sistema en Linux usa el entorno limpio."""
    ENTORNO = {"LD_LIBRARY_PATH": PAQUETE}

    def setUp(self):
        os.environ.pop("LD_LIBRARY_PATH_ORIG", None)

    def _env_de(self, llamada):
        env = llamada.kwargs.get("env")
        self.assertIsNotNone(env, "el proceso hijo hereda el entorno del paquete")
        self.assertFalse("LD_LIBRARY_PATH" in env, "el proceso hijo usa las librerias del paquete")
        return env

    def test_sesion_local_ejecutar(self):
        s = S.SesionLocal()
        s._pw = "-"
        r = types.SimpleNamespace(returncode=0, stdout=b"ok", stderr=b"")
        with _Parches(_congelado_linux(self.ENTORNO)), mock.patch.object(S.subprocess, "run", return_value=r) as run:
            s.ejecutar("python3 ~/BlockHost/respaldo.py")
        self._env_de(run.call_args)

    def test_sesion_local_conectar(self):
        s = S.SesionLocal()
        r = types.SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        with _Parches(_congelado_linux(self.ENTORNO)), mock.patch.object(S.subprocess, "run", return_value=r) as run:
            s.conectar("x")
        self._env_de(run.call_args)

    def test_abrir_ventana_con_navegador(self):
        with _Parches(_congelado_linux(self.ENTORNO)), mock.patch.object(S, "_navegadores", return_value=["/usr/bin/chromium"]), \
                mock.patch.object(S.os.path, "exists", return_value=True), mock.patch.object(S.subprocess, "Popen") as popen:
            S.abrir_ventana("http://127.0.0.1:1/")
        self._env_de(popen.call_args)

    def test_abrir_url_usa_xdg_open_en_linux(self):
        with _Parches(_congelado_linux(self.ENTORNO)), mock.patch.object(S, "SISTEMA", "linux"), \
                mock.patch.object(S.subprocess, "Popen") as popen:
            S.abrir_url("http://127.0.0.1:1/")
        self.assertEqual(popen.call_args.args[0], ["xdg-open", "http://127.0.0.1:1/"])
        self._env_de(popen.call_args)

    def test_abrir_url_sin_xdg_open_usa_webbrowser(self):
        import webbrowser
        with mock.patch.object(S, "SISTEMA", "linux"), mock.patch.object(S.subprocess, "Popen", side_effect=FileNotFoundError), \
                mock.patch.object(webbrowser, "open") as abrir:
            S.abrir_url("http://127.0.0.1:1/")
        abrir.assert_called_once_with("http://127.0.0.1:1/")

    def test_actualizar_linux_lanzar(self):
        with _Parches(_congelado_linux(self.ENTORNO)), mock.patch.object(actualizar_linux.subprocess, "Popen") as popen:
            self.assertTrue(actualizar_linux.lanzar("/tmp/a.sh"))
        self._env_de(popen.call_args)

    def test_linux_agente_sudo(self):
        correr = mock.Mock(return_value=types.SimpleNamespace(returncode=0, stdout="", stderr=""))
        with _Parches(_congelado_linux(self.ENTORNO)):
            linux_agente._verificar_pw("x", correr)
        env = self._env_de(correr.call_args)
        self.assertEqual(env["LC_ALL"], "C")


class PruebaVentanaPropia(unittest.TestCase):
    """C2: en un Linux sin GTK ni Qt, pywebview lanza al arrancar: se abre el navegador en lugar de cerrarse."""

    def _webview(self, **fallas):
        w = types.ModuleType("webview")
        w.create_window = mock.Mock(side_effect=fallas.get("create"))
        w.start = mock.Mock(side_effect=fallas.get("start"))
        return w

    def test_start_lanza_devuelve_false(self):
        registro = []
        falla = RuntimeError("You must have either QT or GTK with Python extensions installed /secreto")
        with mock.patch.dict(sys.modules, {"webview": self._webview(start=falla)}), mock.patch.object(S, "anotar", registro.append):
            self.assertFalse(S.ventana_propia("http://127.0.0.1:1/#t=token"))
        self.assertEqual(len(registro), 1)
        self.assertIn("RuntimeError", registro[0])
        self.assertNotIn("secreto", registro[0])
        self.assertNotIn("token", registro[0])

    def test_create_window_lanza_devuelve_false(self):
        with mock.patch.dict(sys.modules, {"webview": self._webview(create=OSError("x"))}), mock.patch.object(S, "anotar"):
            self.assertFalse(S.ventana_propia("http://127.0.0.1:1/"))

    def test_sin_webview_devuelve_false(self):
        with mock.patch.dict(sys.modules, {"webview": None}):
            self.assertFalse(S.ventana_propia("http://127.0.0.1:1/"))

    def test_ventana_bien_devuelve_true(self):
        with mock.patch.dict(sys.modules, {"webview": self._webview()}):
            self.assertTrue(S.ventana_propia("http://127.0.0.1:1/"))


if __name__ == "__main__":
    unittest.main()
