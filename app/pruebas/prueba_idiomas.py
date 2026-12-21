"""Pruebas de los idiomas (espanol / ingles) de la interfaz.

    cd app && python -m unittest pruebas.prueba_idiomas -v

Si falla test_todo_tiene_traduccion: agrega el texto nuevo a web/idiomas/en.js
(`python pruebas/extraer_textos.py` lista los que faltan).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))
import extraer_textos  # noqa: E402

WEB = extraer_textos.WEB
NODE = shutil.which("node")


def _js_de_web():
    for raiz, _, archivos in os.walk(WEB):
        for f in archivos:
            if f.endswith(".js"):
                yield os.path.join(raiz, f)


def _traducir(textos):
    r = subprocess.run([NODE, os.path.join(AQUI, "revisar_idiomas.js"), WEB, "--traducir"], input=json.dumps(textos),
                       capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


class PruebaExtraer(unittest.TestCase):
    def test_saca_textos_y_plantillas(self):
        js = 'const a = "Hola mundo"; // "comentario"\nb(`Quitar a ${n.x ? "uno" : `otro`}? Ya no podra entrar.`, /"no"/g, \'Sí\');'
        textos = extraer_textos._js_textos(js)
        self.assertIn("Hola mundo", textos)
        self.assertIn("Quitar a 7? Ya no podra entrar.", textos)
        self.assertIn("uno", textos)
        self.assertIn("Sí", textos)
        self.assertNotIn("comentario", textos)
        self.assertNotIn("no", textos)

    def test_filtro_ignora_lo_interno(self):
        clases = {"btn", "gris", "mini"}
        for t in ("btn gris mini", "/api/estado", "aria-label", "jugadores", "ArrowUp", "orbe 7 7"):
            self.assertFalse(extraer_textos.es_visible(t, clases), t)
        for t in ("Inicio", "7 jugadores", "¿Quitar a 7?", "Hecho."):
            self.assertTrue(extraer_textos.es_visible(t, clases), t)

    def test_hay_muchos_textos(self):
        self.assertGreater(len(extraer_textos.textos_visibles()), 800)


@unittest.skipUnless(NODE, "sin node")
class PruebaIdiomasJS(unittest.TestCase):
    def test_sintaxis_js(self):
        for ruta in _js_de_web():
            r = subprocess.run([NODE, "--check", ruta], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, ruta + "\n" + r.stderr)

    def test_ningun_nombre_se_repite_entre_archivos(self):
        """Todos los .js comparten los nombres: uno repetido deja la app en blanco."""
        vistos = {}
        for ruta in _js_de_web():
            with open(ruta, encoding="utf-8") as f:
                for n in re.findall(r"^(?:const|let|class|(?:async )?function) ([A-Za-z_$][\w$]*)", f.read(), re.M):
                    vistos.setdefault(n, []).append(os.path.basename(ruta))
        self.assertEqual({n: a for n, a in vistos.items() if len(a) > 1}, {})

    def test_todo_tiene_traduccion(self):
        textos = extraer_textos.textos_visibles()
        faltan = extraer_textos.sin_traduccion(textos)
        self.assertEqual(faltan, [], f"{len(faltan)} de {len(textos)} textos sin traduccion al ingles")

    def test_tr_conserva_espacios_y_lo_desconocido(self):
        r = _traducir(["Cancelar", "  Cancelar ", "Xyzzy plugh", "", "Ya no tienes acceso a esta PC"])
        self.assertEqual(r[0], "Cancel")
        self.assertEqual(r[1], "  Cancel ")
        self.assertEqual(r[2], "Xyzzy plugh")
        self.assertEqual(r[3], "")
        self.assertNotIn("acceso", r[4])

    def test_patrones_con_variables(self):
        r = _traducir(["Ya no tienes acceso a Mi PC de casa"])
        self.assertIn("Mi PC de casa", r[0])
        self.assertTrue(r[0].startswith("You"), r[0])

    def test_diccionarios_sin_valores_vacios(self):
        for ruta in _js_de_web():
            if not os.path.relpath(ruta, WEB).startswith("idiomas" + os.sep):
                continue
            with open(ruta, encoding="utf-8") as f:
                texto = f.read()
            self.assertNotRegex(texto, r'":\s*""', ruta)


class PruebaCarga(unittest.TestCase):
    def test_index_carga_idiomas_antes_que_app(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            pagina = f.read()
        guiones = re.findall(r'<script src="([^"]+)"', pagina)
        self.assertEqual(guiones[0], "/idiomas.js")
        self.assertEqual(guiones[-1], "/app.js")
        self.assertIn("/idiomas/en.js", guiones)
        self.assertIn("/idiomas/en-servidor.js", guiones)

    def test_servidor_entrega_los_archivos(self):
        if "servidor" not in sys.modules:
            tmp = tempfile.mkdtemp()
            os.environ["LOCALAPPDATA"] = os.environ["USERPROFILE"] = tmp     # servidor calcula DATOS al importarse
        from pruebas.programa import S
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            pagina = f.read()
        for ruta in re.findall(r'<script src="([^"]+)"', pagina):
            self.assertIn(ruta, S.ESTATICOS)
        en_js = {f"/js/{n}" for n in os.listdir(os.path.join(WEB, "js"))}
        self.assertEqual(en_js, {r for r in re.findall(r'<script src="([^"]+)"', pagina) if r.startswith("/js/")})
        for nombre, _ in S.ESTATICOS.values():
            self.assertTrue(os.path.isfile(os.path.join(S.WEB, nombre)), nombre)


if __name__ == "__main__":
    unittest.main()
