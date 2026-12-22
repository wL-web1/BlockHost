"""Las pruebas nunca tocan la carpeta personal ni los datos de BlockHost de quien las corre.

    cd app && python -m unittest pruebas.prueba_aislada
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(APP)
sys.path.insert(0, APP)
import pruebas  # noqa: E402
from pruebas.programa import S  # noqa: E402


class Aislada(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="bh-persona-")
        self.addCleanup(t.cleanup)
        self.persona = os.path.realpath(t.name)          # hace de carpeta personal de quien corre las pruebas

    def como_la_persona(self, *orden, cwd=APP):
        """Corre algo en un proceso que empieza con la carpeta de la persona, como quien abre una terminal."""
        entorno = {k: v for k, v in os.environ.items() if k not in (pruebas.CASA, pruebas.CASA_REAL)}
        entorno.update({k: self.persona for k in ("HOME", "USERPROFILE", "LOCALAPPDATA", "XDG_CONFIG_HOME")}, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-B", *orden], cwd=cwd, env=entorno, capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        return r.stdout.decode("utf-8")

    def test_aqui_todo_apunta_a_una_carpeta_temporal(self):
        temporal = os.path.normcase(os.path.realpath(tempfile.gettempdir())) + os.sep
        for ruta in (S.DATOS, S.CONFIG_F, S.LOG_F, S.PENDIENTES_F, S.LISTAS, S.KNOWN_HOSTS, S.COPIAS_PC, os.path.expanduser("~")):
            self.assertTrue(os.path.normcase(os.path.realpath(ruta)).startswith(temporal), ruta)

    def test_usar_la_app_no_escribe_en_lo_de_la_persona(self):
        for abrir in ("from pruebas.programa import S", "from pruebas.falso.panel import S"):
            with self.subTest(abrir):
                self.como_la_persona("-c", abrir + "; S.anotar('una prueba'); print(S.LOG_F)")
                self.assertEqual(os.listdir(self.persona), [])

    def test_revisar_tambien_aisla_las_de_minipc(self):
        prueba = os.path.join(self.persona, "prueba_curiosa.py")
        with open(prueba, "w", encoding="utf-8") as f:
            f.write("import os, unittest\nclass P(unittest.TestCase):\n    def test_a(self):\n"
                    "        open(os.path.join(os.path.expanduser('~'), 'huella'), 'w').close()\n")
        destino = os.path.join(self.persona, "cuenta.json")
        self.como_la_persona(os.path.join(RAIZ, "build", "revisar.py"), "--parte", prueba, "0", "1", destino, cwd=RAIZ)
        with open(destino, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["corridas"], 1)
        self.assertEqual(sorted(os.listdir(self.persona)), ["cuenta.json", "prueba_curiosa.py"])

    def test_la_app_no_carga_con_los_datos_de_verdad(self):
        """Aunque una prueba devuelva las variables a lo de la persona, la app no llega a abrirse."""
        dicho = self.como_la_persona("-c", "import os, pruebas\nfrom pruebas import programa\nfuera = os.path.join(os.path.dirname(os.path.abspath(programa.__file__)), 'no-es-temporal')\n"
                                     "import types\ntry:\n    programa.comprobar({'nucleo': types.SimpleNamespace(DATOS=fuera)})\nexcept AssertionError:\n    print('NO')")
        self.assertIn("NO", dicho)

    def test_un_proceso_de_una_prueba_conserva_la_casa_que_le_dieron(self):
        spec = importlib.util.find_spec("pruebas")
        r = subprocess.run([sys.executable, "-B", "-c", "import os, pruebas; print(os.path.expanduser('~'))"], cwd=os.path.dirname(os.path.dirname(spec.origin)),
                           env={**os.environ, "HOME": self.persona, "USERPROFILE": self.persona}, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), self.persona, r.stderr)


if __name__ == "__main__":
    unittest.main()
