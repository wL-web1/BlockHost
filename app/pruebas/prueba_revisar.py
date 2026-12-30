"""Pruebas de build/revisar.py: que un fallo de verdad se note."""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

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

    def _con_limite(self, segundos):
        p = mock.patch.dict(os.environ, {revisar.VARIABLE_LIMITE: str(segundos)})
        p.start()
        self.addCleanup(p.stop)

    def test_una_prueba_colgada_se_corta_y_dice_cual(self):
        self._con_limite(1)
        colgada = self.escribir("prueba_colgada.py", "import threading\n" + BUENA + "    def test_espera_para_siempre(self):\n        threading.Event().wait()\n")
        r, = revisar.correr_pruebas([colgada])
        self.assertFalse(r.bien)
        self.assertIn("test_espera_para_siempre", r.detalle)
        self.assertIn("prueba_colgada.py", r.detalle)          # y en que linea estaba

    def test_una_prueba_que_espera_al_navegador_dice_en_que_linea_estaba(self):
        """Playwright corre aparte y deja la prueba en pausa: sin esto solo se veia por donde iba Playwright."""
        self._con_limite(1)
        colgada = self.escribir("prueba_pausada.py", "import threading, greenlet\n" + BUENA + "    def test_en_pausa(self):\n        self.aqui_se_quedo()\n"
                                "    def aqui_se_quedo(self):\n        greenlet.greenlet(threading.Event().wait).switch()\n")
        r, = revisar.correr_pruebas([colgada])
        self.assertFalse(r.bien)
        self.assertIn("in aqui_se_quedo", r.detalle)

    def test_las_tandas_juntas_corren_todo_y_nada_dos_veces(self):
        """GitHub las reparte entre varias maquinas."""
        rutas = [self.escribir(f"prueba_t{k}.py", BUENA) for k in range(3)]          # 8 pruebas, 2 partes cada uno
        tareas = revisar.tareas_de(rutas)
        self.assertEqual(len(tareas), 6)
        for n in (1, 2, 4, 9):
            with self.subTest(n):
                repartidas = [t for i in range(1, n + 1) for t in revisar.tareas_de(rutas, (i, n))]
                self.assertEqual(sorted(repartidas), sorted(tareas))
        rs = [r for i in (1, 2) for r in revisar.correr_pruebas(rutas, tanda=(i, 2))]
        self.assertTrue(all(r.bien for r in rs), [r.detalle for r in rs])
        self.assertEqual(sum(r.pruebas for r in rs), 24)

    def test_github_corre_todas_las_tandas_y_publicar_las_espera(self):
        for archivo in ("revisar.yml", "publicar.yml"):
            with self.subTest(archivo), open(os.path.join(RAIZ, ".github", "workflows", archivo), encoding="utf-8") as f:
                texto = f.read()
                tandas = re.findall(r"'(\d+/\d+)'", re.search(r"^ +tanda: \[(.*)\]", texto, re.M)[1])
                self.assertEqual(tandas, [f"{i}/{len(tandas)}" for i in range(1, len(tandas) + 1)])
                self.assertEqual(re.findall(r"build/revisar\.py(.*)", texto), [" --tanda ${{ matrix.tanda }}"])
        self.assertRegex(texto, r"\n  publicar:\n(?:    .*\n)*?    needs: \[pruebas, paquete, noches\]")

    def test_una_tanda_mal_escrita_no_corre_de_menos(self):
        self.assertEqual(revisar.leer_tanda("2/3"), (2, 3))
        for mala in ("0/3", "4/3", "2", "a/b", "1/0", ""):
            with self.subTest(mala), self.assertRaises(SystemExit):
                revisar.leer_tanda(mala)

    def test_se_puede_pedir_que_corran_menos_a_la_vez(self):
        for pide, da in (("2", 2), ("1", 1)):
            with mock.patch.dict(os.environ, {revisar.VARIABLE_JUNTOS: pide}):
                self.assertEqual(revisar.cuantos_juntos(), da)

    def test_una_expresion_que_no_suelta_python_tambien_se_corta(self):
        """Una expresion regular eterna no deja correr a los demas hilos."""
        self._con_limite(1)
        eterna = self.escribir("prueba_eterna.py", "import re\n" + BUENA + "    def test_eterna(self):\n        re.match(r'(a+)+$', 'a' * 60 + 'b')\n")
        r, = revisar.correr_pruebas([eterna])
        self.assertFalse(r.bien)

    def test_el_limite_es_el_de_pytest(self):
        self.assertEqual(revisar.limite_por_prueba(), 30)
        self._con_limite(7)
        self.assertEqual(revisar.limite_por_prueba(), 7)

    def test_un_archivo_lento_dice_su_propio_limite(self):
        """Las que recorren muchas pantallas pasan de 30 s sin estar colgadas."""
        lenta = self.escribir("prueba_recorre.py", "# revisar: 240 s por prueba\n# revisar: 1 por proceso\n" + BUENA)
        self.assertEqual((revisar.limite_por_prueba(lenta), revisar.partes_de(lenta)), (240, 8))
        self.assertEqual(revisar.limite_por_prueba(self.escribir("prueba_rapida.py", BUENA)), 30)

    def test_las_que_abren_el_navegador_piden_mas_tiempo(self):
        """Con la PC ocupada pasan de 30 s sin estar colgadas."""
        carpeta = os.path.join(RAIZ, "app", "pruebas")
        for n in sorted(os.listdir(carpeta)):
            ruta = os.path.join(carpeta, n)
            if n.startswith("prueba_") and n != os.path.basename(__file__):
                with open(ruta, encoding="utf-8") as f:
                    if "self.navegador.abrir(" in f.read():
                        self.assertGreater(revisar.limite_por_prueba(ruta), 30, n)

    def test_con_pytest_vale_el_mismo_limite(self):
        for cabecera, espera in (("", 1), ("# revisar: 240 s por prueba\n", 0)):
            with self.subTest(cabecera):
                ruta = self.escribir("prueba_tarda.py", cabecera + "import time, unittest\nclass P(unittest.TestCase):\n    def test_tarda(self):\n        time.sleep(3)\n")
                codigo, salida = revisar._correr([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c", os.path.join(RAIZ, "pytest.ini"), "--rootdir", RAIZ,
                                                  "--confcutdir", self.raiz, "-p", "conftest", "-o", "timeout=1", ruta], limite=60)
                self.assertEqual(bool(codigo), bool(espera), salida)
                self.assertEqual("Timeout" in salida, bool(espera), salida)

    def test_un_programa_hijo_que_sigue_vivo_no_atasca_al_que_revisa(self):
        """En Windows, esperar la salida de un proceso cortado se quedaba para siempre si un hijo suyo la tenia abierta."""
        hijo = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(25)']); print('hola', flush=True); time.sleep(25)"
        antes = time.monotonic()
        codigo, salida = revisar._correr([sys.executable, "-c", hijo], limite=2)
        self.assertLess(time.monotonic() - antes, 12)
        self.assertEqual(codigo, 1)
        self.assertIn("tardo mas de 2 s", salida)
        self.assertIn("hola", salida)          # lo que alcanzo a decir ayuda a saber donde se quedo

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
