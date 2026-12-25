"""Pruebas de los idiomas de la interfaz: valen para todos los de la LISTA de web/idiomas.js.

    cd app && python -m unittest pruebas.prueba_idiomas -v

Si falla test_todo_tiene_traduccion: agrega el texto nuevo a web/idiomas/<idioma>.js
(`python pruebas/extraer_textos.py` lista los que faltan; ver docs/TRADUCIR.md).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))
import extraer_textos  # noqa: E402
from prueba_textos import problemas  # noqa: E402

WEB = extraer_textos.WEB
NODE = shutil.which("node")


def _js_de_web():
    for raiz, _, archivos in os.walk(WEB):
        for f in archivos:
            if f.endswith(".js"):
                yield os.path.join(raiz, f)


def _fuera(idioma):
    with open(os.path.join(WEB, "idiomas", idioma + "-fuera.json"), encoding="utf-8") as f:
        return json.load(f)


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
        for idioma in extraer_textos.traducidos():
            with self.subTest(idioma):
                faltan = extraer_textos.sin_traduccion(textos, idioma)
                self.assertEqual(faltan, [], f"{len(faltan)} de {len(textos)} textos sin traduccion")

    def test_no_quedan_pedazos_en_espanol(self):
        textos = extraer_textos.textos_visibles()
        for idioma in extraer_textos.traducidos():
            with self.subTest(idioma):
                malos = [f"{t!r} -> {r!r}" for t, r in zip(textos, extraer_textos.traducir(textos, idioma)) if extraer_textos.pedazos_en_espanol(r, idioma)]
                self.assertEqual(malos, [])

    def test_nota_un_pedazo_en_espanol(self):
        self.assertTrue(extraer_textos.pedazos_en_espanol("Não foi possível conectar con la PC", "pt"))
        self.assertTrue(extraer_textos.pedazos_en_espanol("Couldn't connect. Revisa que esté prendida", "en"))
        self.assertFalse(extraer_textos.pedazos_en_espanol("Seu servidor está ligado e o mundo é salvo de novo", "pt"))

    def test_tr_conserva_espacios_y_lo_desconocido(self):
        for idioma, cancelar in (("en", "Cancel"), ("pt", "Cancelar")):
            r = extraer_textos.traducir(["Cancelar", "  Cancelar ", "Xyzzy plugh", ""], idioma)
            self.assertEqual(r, [cancelar, f"  {cancelar} ", "Xyzzy plugh", ""])

    def test_reglas_con_nombres_y_numeros(self):
        casos = {"Ya no tienes acceso a Mi PC de casa": "Mi PC de casa", "Escribe un número de minutos entre 5 y 240.": "240", "hace 3 días": "3",
                 "Griefer99 intentó entrar y no está en la lista blanca": "Griefer99"}
        for idioma in extraer_textos.traducidos():
            for (texto, dato), r in zip(casos.items(), extraer_textos.traducir(list(casos), idioma)):
                with self.subTest(idioma=idioma, texto=texto):
                    self.assertNotEqual(r, texto)
                    self.assertIn(dato, r)

    def test_cada_idioma_tiene_los_mismos_textos(self):
        """Asi un texto que se agrega o se quita en uno no se olvida en los demas."""
        def claves(archivo):
            with open(os.path.join(WEB, "idiomas", archivo), encoding="utf-8") as f:
                fuente = f.read()
            return set(extraer_textos.claves_de(archivo)), set(re.findall(r"^  \[(/.+/\w*), \"", fuente, re.M))
        for final in (".js", "-servidor.js"):
            exactos, reglas = claves("en" + final)
            self.assertTrue(exactos and reglas)
            for idioma in extraer_textos.traducidos():
                with self.subTest(idioma + final):
                    otros, otras = claves(idioma + final)
                    self.assertEqual((exactos ^ otros, reglas ^ otras), (set(), set()))

    def test_la_primera_vez_se_elige_el_de_la_pc(self):
        casos = [(["es-MX"], "es"), (["en-GB"], "en"), (["pt-BR"], "pt"), (["pt-PT", "en"], "pt"), (["fr-CA", "pt-BR", "en"], "pt"), (["fr"], "en"), (["constructor"], "en")]
        self.assertEqual(extraer_textos.preguntar([c for c, _ in casos], "--elegir"), [e for _, e in casos])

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
        self.assertEqual(guiones[:2], ["/js/arranque.js", "/idiomas.js"])          # el logo va antes que todo y no usa nada
        self.assertEqual(guiones[-1], "/app.js")
        self.assertFalse([g for g in guiones if g.startswith("/idiomas/")], "idiomas.js pide solo los del idioma en uso")

    def test_cada_idioma_de_la_lista_tiene_sus_archivos(self):
        esperados = {"es-fuera.json"} | {i + f for i in extraer_textos.traducidos() for f in (".js", "-servidor.js", "-fuera.json")}
        self.assertEqual(set(os.listdir(os.path.join(WEB, "idiomas"))), esperados)

    def test_servidor_entrega_los_archivos(self):
        if "servidor" not in sys.modules:
            tmp = tempfile.mkdtemp()
            os.environ["LOCALAPPDATA"] = os.environ["USERPROFILE"] = tmp     # servidor calcula DATOS al importarse
        from pruebas.programa import S
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            pagina = f.read()
        de_idiomas = [f"/idiomas/{i}{f}.js" for i in extraer_textos.traducidos() for f in ("", "-servidor")]
        for ruta in re.findall(r'<script src="([^"]+)"', pagina) + de_idiomas:
            self.assertIn(ruta, S.ESTATICOS)
        en_js = {f"/js/{n}" for n in os.listdir(os.path.join(WEB, "js"))}
        self.assertEqual(en_js, {r for r in re.findall(r'<script src="([^"]+)"', pagina) if r.startswith("/js/")})
        for nombre, _ in S.ESTATICOS.values():
            self.assertTrue(os.path.isfile(os.path.join(S.WEB, nombre)), nombre)


class PruebaFuera(unittest.TestCase):
    """<idioma>-fuera.json: avisos, instalar y desinstalar, que no pasan por la pantalla."""

    def test_completos_y_bien_escritos(self):
        original = _fuera("es")
        for parrafo in [p for parte in original.values() for t in parte.values() for p in t.split("\n")]:
            self.assertEqual(problemas(parrafo), [], parrafo)
        for idioma in extraer_textos.traducidos():
            otro = _fuera(idioma)
            self.assertEqual({p: list(t) for p, t in otro.items()}, {p: list(t) for p, t in original.items()}, idioma)
            for parte, clave in [(p, c) for p in original for c in original[p]]:
                with self.subTest(idioma=idioma, clave=clave):
                    texto = otro[parte][clave]
                    self.assertTrue(texto.strip())
                    self.assertEqual(re.findall(r"{\w*}", texto), re.findall(r"{\w*}", original[parte][clave]))
                    self.assertEqual(extraer_textos.pedazos_en_espanol(texto, idioma), [])

    def test_el_de_la_pc(self):
        import idiomas
        self.assertEqual(set(idiomas.FUERA), set(extraer_textos.lista()))
        for lengua, es in (("es_MX.UTF-8", "es"), ("pt_BR.UTF-8", "pt"), ("pt", "pt"), ("en_US", "en"), ("fr_FR.UTF-8", "en"), ("C.UTF-8", "en"), ("", "en")):
            with self.subTest(lengua), mock.patch.dict(os.environ, {"LC_ALL": lengua, "LC_MESSAGES": "", "LANG": ""}):
                self.assertEqual(idiomas.de_la_pc(), es)


if __name__ == "__main__":
    unittest.main()
