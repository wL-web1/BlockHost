"""instalar_mod.py: el Java que se compara con el que pide el mod es el del servidor, no el que haya en el PATH.

    python -B -m unittest minipc/pruebas/prueba_java_del_mod.py
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import instalar_mod as M  # noqa: E402
import mundos_mods  # noqa: E402


def mod(java):
    s = io.BytesIO()
    with zipfile.ZipFile(s, "w") as z:
        z.writestr("fabric.mod.json", json.dumps({"depends": {"java": java}}))
    return s.getvalue()


class JavaDelMod(unittest.TestCase):
    def setUp(self):
        self.datos = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.datos, True)
        self.preguntado = []
        for quien, que, valor in ((M, "TIPO", "fabric"), (M, "WINDOWS", True), (M, "PERFIL", mock.Mock(datos=self.datos)), (mundos_mods, "version_loader", lambda: "0.17.0"),
                                  (M.java_propio, "version_de", lambda j: self.preguntado.append(j) or 17)):
            p = mock.patch.object(quien, que, valor, create=que in ("WINDOWS", "PERFIL"))
            p.start()
            self.addCleanup(p.stop)

    def arranque(self, texto):
        with open(os.path.join(self.datos, "arranque.json"), "w") as f:
            f.write(texto)

    def test_en_windows_es_el_del_arranque(self):
        self.arranque(json.dumps({"java": "C:/java/17/bin/java.exe"}))
        with self.assertRaisesRegex(SystemExit, "necesita Java >=21 y el servidor tiene Java 17"):
            M.revisar_requisitos("Sodium", mod(">=21"))
        M.revisar_requisitos("Sodium", mod(">=17"))
        self.assertEqual(set(self.preguntado), {"C:/java/17/bin/java.exe"})

    def test_si_no_se_sabe_no_se_impide(self):
        for texto in ("{roto", "{}", "[]"):
            self.arranque(texto)
            M.revisar_requisitos("Sodium", mod(">=21"))
        self.assertEqual(self.preguntado, [])

    def test_en_linux_el_del_sistema(self):
        with mock.patch.object(M, "WINDOWS", False), self.assertRaises(SystemExit):
            M.revisar_requisitos("Sodium", mod(">=21"))
        self.assertEqual(self.preguntado, ["java"])


if __name__ == "__main__":
    unittest.main()
