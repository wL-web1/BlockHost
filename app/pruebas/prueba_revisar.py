"""Pruebas de build/revisar.py: que un fallo de verdad se note."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_spec = importlib.util.spec_from_file_location("revisar", os.path.join(RAIZ, "build", "revisar.py"))
revisar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(revisar)

BUENA = "import unittest\nclass P(unittest.TestCase):\n" + "".join(f"    def test_{i}(self):\n        pass\n" for i in range(8))


class PruebaRevisar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = tmp.name
        self.pruebas = os.path.join(self.raiz, "minipc", "pruebas")
        os.makedirs(self.pruebas)

    def escribir(self, nombre, texto):
        ruta = os.path.join(self.pruebas, nombre)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)
        return ruta

    def test_corre_todas_aunque_se_repartan(self):
        r, = revisar.correr_pruebas([self.escribir("prueba_buena.py", BUENA)])
        self.assertTrue(r.bien, r.detalle)
        self.assertEqual(r.pruebas, 8)

    def test_un_archivo_puede_pedir_otro_reparto(self):
        lenta = self.escribir("prueba_lenta.py", "# revisar: 1 por proceso\n" + BUENA)
        self.assertEqual(revisar.partes_de(lenta), 8)
        self.assertEqual(revisar.partes_de(self.escribir("prueba_normal.py", BUENA)), 2)
        r, = revisar.correr_pruebas([lenta])
        self.assertTrue(r.bien, r.detalle)
        self.assertEqual(r.pruebas, 8)

    def test_dice_por_que_se_salto_una_prueba(self):
        salta = self.escribir("prueba_salta.py", BUENA + "    def test_salta(self):\n        self.skipTest('sin navegador')\n")
        r, = revisar.correr_pruebas([salta])
        self.assertTrue(r.bien, r.detalle)
        self.assertEqual(r.saltadas, ["sin navegador"])

    def test_una_prueba_rota_falla(self):
        rota = self.escribir("prueba_rota.py", BUENA + "    def test_rota(self):\n        self.fail('a proposito')\n")
        r, = revisar.correr_pruebas([rota])
        self.assertFalse(r.bien)
        self.assertIn("a proposito", r.detalle)

    def test_un_archivo_que_no_carga_falla(self):
        r, = revisar.correr_pruebas([self.escribir("prueba_no_carga.py", "import no_existe_esto\n")])
        self.assertFalse(r.bien)

    def test_ninguna_prueba_hereda_una_entrada_abierta(self):
        """Una que lee la entrada no se queda esperando (en Windows ademas no dejaba arrancar a las demas)."""
        codigo = ("import runpy, sys; r = runpy.run_path(sys.argv[1]); "
                  "print(r['_correr']([sys.executable, '-c', 'import sys; sys.stdin.read()'], limite=15)[0])")
        with subprocess.Popen([sys.executable, "-B", "-c", codigo, os.path.join(RAIZ, "build", "revisar.py")],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
            self.assertEqual(p.stdout.read().strip(), b"0")          # la entrada sigue abierta mientras tanto

    def test_un_archivo_sin_pruebas_falla(self):
        r, = revisar.correr_pruebas([self.escribir("prueba_vacia.py", "import unittest\n")])
        self.assertFalse(r.bien)

    def test_el_linter_ve_un_nombre_sin_definir(self):
        with open(os.path.join(self.raiz, "minipc", "malo.py"), "w", encoding="utf-8") as f:
            f.write("def f():\n    return no_definido\n")
        r = revisar.revisar_python(self.raiz)
        self.assertFalse(r.bien)
        self.assertIn("no_definido", r.detalle)

    def test_el_javascript_roto_falla(self):
        web = os.path.join(self.raiz, "app", "web")
        os.makedirs(web)
        with open(os.path.join(web, "a.js"), "w", encoding="utf-8") as f:
            f.write("const x = ;\n")
        self.assertFalse(revisar.revisar_js(self.raiz).bien)

    def _piezas(self, piezas=None, paso="run: pip install --require-hashes -r build/piezas.txt", usa="actions/checkout@" + "a" * 40):
        os.makedirs(os.path.join(self.raiz, "build"), exist_ok=True)
        os.makedirs(os.path.join(self.raiz, ".github", "workflows"), exist_ok=True)
        with open(os.path.join(self.raiz, "build", "piezas.txt"), "w", encoding="utf-8") as f:
            f.write(piezas or "ruff==0.17.8 \\\n    --hash=sha256:" + "0" * 64 + "\n    # via -r piezas.in\n")
        with open(os.path.join(self.raiz, ".github", "workflows", "x.yml"), "w", encoding="utf-8") as f:
            f.write(f"steps:\n  - uses: {usa}\n  - {paso}\n")
        return revisar.revisar_piezas(self.raiz)

    def test_piezas_fijadas(self):
        self.assertTrue(self._piezas().bien)
        self.assertTrue(revisar.revisar_piezas().bien)          # las de verdad

    def test_una_pieza_sin_fijar_falla(self):
        for mala in ({"piezas": "ruff>=0.1 \\\n    --hash=sha256:" + "0" * 64}, {"piezas": "ruff==0.17.8\n"}, {"paso": "run: pip install ruff"},
                     {"usa": "actions/checkout@v4"}):
            with self.subTest(mala):
                self.assertFalse(self._piezas(**mala).bien)


if __name__ == "__main__":
    unittest.main()
