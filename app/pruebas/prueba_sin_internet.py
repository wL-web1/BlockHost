"""Con la red cortada: las listas de versiones salen de la copia guardada y ningun mensaje es tecnico."""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402
import internet  # noqa: E402
import versiones as V  # noqa: E402

TECNICO = re.compile(r"Errno|WinError|urlopen|getaddrinfo|Traceback|Exception|Error:|\[|<", re.I)
CORTADA = urllib.error.URLError(OSError(11001, "getaddrinfo failed"))


def paginas(url):
    """Lo que contesta cada pagina cuando hay internet."""
    v = "1.21.4"
    for trozo, r in (
            ("version_manifest_v2", {"latest": {"release": v}, "versions": [{"id": v, "type": "release", "url": "https://piston-meta.mojang.com/v.json"}]}),
            ("/v.json", {"javaVersion": {"majorVersion": 21}}), ("/builds", [{"id": 7, "channel": "STABLE"}]), ("projects/paper/versions/", {"version": {"java": {"version": {"minimum": 21}}}}),
            ("projects/paper", {"versions": {"1.21": [v]}}), ("/latest", {"build": "9", "metadata": {}}), ("v2/purpur", {"versions": [v], "metadata": {"current": v}}),
            ("versions/game", [{"version": v, "stable": True}]), ("versions/loader", [{"loader": {"version": "0.16.10", "stable": True}}]),
            ("maven-metadata.xml", f"<version>{v}-54.0.1</version>"), ("promotions_slim", {"promos": {v + "-recommended": "54.0.1"}}), ("neoforge", {"versions": ["21.4.10"]})):
        if trozo in url:
            return r.encode() if isinstance(r, str) else json.dumps(r).encode()
    raise AssertionError("pagina sin preparar: " + url)


class PruebaSinInternet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.registro = []
        for p in (mock.patch.object(V, "LISTAS", os.path.join(self.tmp, "listas")), mock.patch.object(internet.time, "sleep"),
                  mock.patch.object(S, "anotar", self.registro.append)):
            p.start()
            self.addCleanup(p.stop)
        self.reiniciar()
        self.addCleanup(self.reiniciar)

    @staticmethod
    def reiniciar():
        """Como abrir BlockDeck de nuevo: lo de la memoria se pierde, lo del disco no."""
        V._CACHE_RED.clear()
        V._CAIDAS.clear()

    def con_red(self):
        return mock.patch.object(internet, "_abrir_una", side_effect=lambda req, timeout: io.BytesIO(paginas(req.full_url)))

    def sin_red(self):
        return mock.patch.object(internet, "_abrir_una", side_effect=CORTADA)

    def test_las_versiones_salen_de_la_copia(self):
        with self.con_red():
            antes = {t: (V.versiones_minecraft(t), V.detalle_version(t, "1.21.4")) for t in V.TIPOS_SERVIDOR}
        self.reiniciar()
        with self.sin_red():
            for t, (lista, detalle) in antes.items():
                with self.subTest(t):
                    self.assertIsNone(lista["guardada"])
                    guardada = V.versiones_minecraft(t)
                    self.assertAlmostEqual(guardada.pop("guardada"), time.time(), delta=60)
                    self.assertEqual(guardada, {k: v for k, v in lista.items() if k != "guardada"})
                    self.assertEqual(V.detalle_version(t, "1.21.4"), detalle)

    def test_al_volver_internet_deja_de_usar_la_copia(self):
        with self.con_red():
            V.versiones_minecraft("vanilla")
        self.reiniciar()
        with self.sin_red():
            self.assertTrue(V.versiones_minecraft("vanilla")["guardada"])
        with self.con_red(), mock.patch.object(V.time, "time", return_value=time.time() + 90):
            self.assertIsNone(V.versiones_minecraft("vanilla")["guardada"])

    def test_sin_copia_lo_dice_claro_y_no_espera_dos_veces(self):
        with self.sin_red() as red:
            for _ in range(2):
                with self.assertRaises(internet.SinInternet) as c:
                    V.versiones_minecraft("paper")
                self.assertEqual(str(c.exception), "No hay internet. Revísalo y prueba otra vez.")
            self.assertEqual(red.call_count, 1)

    def test_una_copia_danada_no_estorba(self):
        with self.con_red():
            V.versiones_minecraft("vanilla")
        for f in os.listdir(V.LISTAS):
            with open(os.path.join(V.LISTAS, f), "w") as a:
                a.write('{"url": "x')
        self.reiniciar()
        with self.sin_red(), self.assertRaises(internet.SinInternet):
            V.versiones_minecraft("vanilla")

    def test_las_copias_no_crecen_sin_fin(self):
        with mock.patch.object(V, "MAX_LISTAS", 5), self.con_red():
            for t in V.TIPOS_SERVIDOR:
                V.versiones_minecraft(t)
        self.assertEqual(len(os.listdir(V.LISTAS)), 5)

    def test_buscar_mods_texturas_y_fabric_sin_red(self):
        import mundos_mods as G
        for nombre, hacer in (("mods", lambda: G.buscar("lithium", "")), ("texturas", lambda: G.buscar_texturas("x")),
                              ("fabric", lambda: G.loader_actualizar("0.16.10"))):
            salida = io.StringIO()
            with self.subTest(nombre), self.sin_red(), redirect_stdout(salida), self.assertRaises(SystemExit), \
                    mock.patch.object(G, "LANZADOR", __file__), mock.patch.object(G, "TIPO", "fabric"):
                hacer()
            r = json.loads(salida.getvalue())
            self.assertFalse(r["ok"])
            self.assertEqual(r["error"], "No hay internet. Revísalo y prueba otra vez.")

    def test_buscar_una_version_nueva_sin_red(self):
        with mock.patch.object(S, "_github", side_effect=CORTADA):
            info = S.buscar_actualizacion(forzar=True)
        self.addCleanup(S._ACT.update, info=None, hora=0)
        self.assertNotRegex(info["error"], TECNICO)
        self.assertTrue(any("getaddrinfo" in x for x in self.registro))       # el detalle si queda en el registro

    def test_los_errores_del_sistema_no_llegan_a_la_pantalla(self):
        for e in (PermissionError(13, "Permission denied"), KeyError("nombre"), CORTADA, json.JSONDecodeError("Expecting value", "", 0), RuntimeError("")):
            self.assertEqual(S.para_la_persona(e), "Algo salió mal. Prueba otra vez.")
        self.assertEqual(S.para_la_persona(ValueError("Ese nombre ya existe. Elige otro.")), "Ese nombre ya existe. Elige otro.")


if __name__ == "__main__":
    unittest.main()
