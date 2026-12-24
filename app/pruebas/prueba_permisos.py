"""Cada ruta y cada accion que existen estan clasificadas en permisos.py, una sola vez; lo que falte es solo del dueno.

Si esta prueba falla porque agregaste algo: ponlo en su grupo (DUENO si no sabes) en RUTAS o ACCIONES de permisos.py.
"""
import ast, glob, os, re, sys, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(AQUI, "..")
sys.path[:0] = [AQUI, APP, os.path.join(APP, "..", "minipc")]
import acciones, botones, cambios, permisos, servidor, varios  # noqa: E402

RUTA = re.compile(r"/api/[a-z_]+(?:/[a-z_]+)*")
ACCION = re.compile(r"[a-z]+(?:_[a-z]+)*")
JS = [f for f in glob.glob(os.path.join(APP, "web", "js", "*.js"))]
# lo que se llama "tipo" y no es una accion: los tipos de servidor (versiones.py), los avisos y los campos de la pantalla
OTROS_TIPOS = {"consola", "vanilla", "paper", "purpur", "fabric", "quilt", "forge", "neoforge", "cayo", "coords", "jugador", "numero", "objeto", "opcion", "texto", "bool"}


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def rutas_que_existen():
    halladas = set()
    for f in glob.glob(os.path.join(APP, "*.py")):
        if os.path.basename(f) != "permisos.py":
            halladas |= {n.value for n in ast.walk(ast.parse(leer(f))) if isinstance(n, ast.Constant) and isinstance(n.value, str) and RUTA.fullmatch(n.value)}
    for f in JS:
        halladas |= {r for r in re.findall(r"""["'`](/api/[a-z_/]+)""", leer(f)) if RUTA.fullmatch(r)}
    return halladas - {"/api/accion"}


def acciones_que_existen():
    """Lo que se compara con `tipo` en el programa, las tablas que reparten acciones y lo que manda la pantalla."""
    halladas = {*acciones.ACCIONES, *varios.ACCIONES_VARIOS, *cambios.CON_REINICIO, *servidor.ACCIONES_LOCALES}
    for f in glob.glob(os.path.join(APP, "*.py")):
        for n in ast.walk(ast.parse(leer(f))):
            if isinstance(n, ast.Compare) and isinstance(n.left, ast.Name) and n.left.id == "tipo":
                halladas |= {c.value for x in n.comparators for c in [x, *getattr(x, "elts", [])] if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    for f in JS:
        halladas |= set(re.findall(r'\btipo: "([a-z_]+)"', leer(f)))
    return {a for a in halladas if ACCION.fullmatch(a)} - OTROS_TIPOS


class PruebaPermisos(unittest.TestCase):
    def sin_repetir(self, tabla):
        todas = [x for suyas in tabla.values() for x in suyas]
        self.assertEqual(sorted({x for x in todas if todas.count(x) > 1}), [], "esta en dos grupos")
        self.assertEqual(set(tabla) - {*permisos.INTERRUPTORES, permisos.VER, permisos.BOTONES, permisos.REVISAR, permisos.DUENO}, set())
        return set(todas)

    def test_cada_ruta_tiene_su_grupo(self):
        puestas, hay = self.sin_repetir(permisos.RUTAS), rutas_que_existen()
        self.assertGreater(len(hay), 80)
        self.assertEqual((sorted(hay - puestas), sorted(puestas - hay)), ([], []), "(sin clasificar, ya no existen)")

    def test_cada_accion_tiene_su_grupo(self):
        puestas, hay = self.sin_repetir(permisos.ACCIONES), acciones_que_existen()
        self.assertGreater(len(hay), 60)
        self.assertEqual((sorted(hay - puestas), sorted(puestas - hay)), ([], []), "(sin clasificar, ya no existen)")

    def test_lo_nuevo_nace_solo_del_dueno(self):
        todos = list(permisos.INTERRUPTORES)
        for ruta, tipo in (("/api/algo_nuevo", None), ("/api/accion", "algo_nuevo"), ("/api/accion", None), ("/api/agente/algo", None)):
            for permiso in (permisos.AYUDANTE, permisos.MIRAR, permisos.MEDIDA, "raro", None):
                self.assertFalse(permisos.puede(permiso, ruta, tipo, todos), (permiso, ruta, tipo))
            self.assertTrue(permisos.puede(permisos.DUENO, ruta, tipo))

    def test_lo_que_siempre_es_solo_del_dueno(self):
        """Ni con todos los interruptores: dar acceso, borrar, restaurar, actualizar BlockDeck, la PC, contraseñas y Discord."""
        todos = list(permisos.INTERRUPTORES)
        for tipo in ("servidor_borrar", "restaurar", "energia", "password", "actualizar_blockhost", "avisos_guardar", "avisos_probar", "borrar_respaldo", "mundo_borrar",
                     "mod_borrar", "instalar_servidor", "cambiar_version", "paso", "matar", "aceptar_eula", "botones_guardar"):
            self.assertFalse(permisos.puede(permisos.MEDIDA, "/api/accion", tipo, todos), tipo)
        for ruta in permisos.RUTAS[permisos.DUENO]:
            self.assertFalse(permisos.puede(permisos.MEDIDA, ruta, medida=todos), ruta)
        self.assertLessEqual({"/api/agente/codigo", "/api/agente/permiso", "/api/agente/quitar", "/api/agente/pausar", "/api/avisos"}, permisos.RUTAS[permisos.DUENO])

    def test_bajar_un_respaldo_es_solo_del_dueno(self):
        """El respaldo entero lleva server.properties (la clave de la consola) y las claves de los plugins: con el, otra PC tendria consola."""
        todos = list(permisos.INTERRUPTORES)
        for permiso, medida in ((permisos.AYUDANTE, None), (permisos.MEDIDA, todos), (permisos.MEDIDA, ["respaldos"]), (permisos.MIRAR, None)):
            self.assertFalse(permisos.puede(permiso, "/api/agente/bajar", medida=medida), (permiso, medida))
        self.assertTrue(permisos.puede(permisos.DUENO, "/api/agente/bajar"))
        self.assertIn("/api/agente/bajar", permisos.RUTAS[permisos.DUENO])

    def test_cada_interruptor_da_lo_suyo_y_nada_mas(self):
        for uno in permisos.INTERRUPTORES:
            suyos = {permisos.VER, uno} | ({permisos.BOTONES} if uno == "consola" else set())
            for grupo, tipos in permisos.ACCIONES.items():
                for tipo in tipos:
                    self.assertEqual(permisos.puede(permisos.MEDIDA, "/api/accion", tipo, [uno]), grupo in suyos, (uno, tipo))
            for grupo, rutas in permisos.RUTAS.items():
                for ruta in rutas:
                    self.assertEqual(permisos.puede(permisos.MEDIDA, ruta, medida=[uno]), grupo in suyos, (uno, ruta))

    def test_un_permiso_que_no_se_conoce_es_solo_mirar(self):
        for raro in ("jefe", "", None, 3, ["dueno"]):
            self.assertEqual(permisos.grupos(raro, ["consola"]), {permisos.VER})
        self.assertEqual(permisos.grupos(permisos.MEDIDA, ["consola", "dueno", "revisar", 5]), {permisos.VER, "consola", permisos.BOTONES})

    def test_los_interruptores_se_revisan(self):
        self.assertEqual(permisos.medida_valida("medida", ["mundos", "prender", "mundos"]), ["prender", "mundos"])
        self.assertEqual((permisos.medida_valida("medida", []), permisos.medida_valida("ayudante", ["consola"])), ([], []))
        for permiso, medida in (("medida", None), ("medida", "consola"), ("medida", ["dueno"]), ("medida", [["consola"]]), ("rey", []), (None, []), (["dueno"], [])):
            with self.assertRaises(ValueError):
                permisos.medida_valida(permiso, medida)

    def test_la_pantalla_y_el_programa_dicen_lo_mismo(self):
        js = leer(os.path.join(APP, "web", "js", "permisos.js"))
        de = lambda nombre: tuple(re.findall(r'"([a-z]+)"', re.search(rf"^const {nombre} = \[(.*?)\];", js, re.S | re.M).group(1)))
        self.assertEqual(tuple(re.findall(r'^  \["([a-z]+)", "', re.search(r"^const INTERRUPTORES = \[(.*?)\];", js, re.S | re.M).group(1), re.M)), permisos.INTERRUPTORES)
        self.assertEqual(de("AYUDANTE_PUEDE"), permisos.AYUDANTE_PUEDE + (permisos.BOTONES, permisos.REVISAR))
        pide = dict(re.findall(r"(\w+): \"(\w+)\"", re.search(r"^const PIDE = \{(.*?)\};", js, re.S | re.M).group(1)))
        self.assertEqual({t: permisos._GRUPO_ACCION[t] for t in pide}, pide)

    def test_los_botones_a_medida_son_los_del_ayudante(self):
        self.assertEqual(botones.ver_botones("medida"), {"botones": []})          # el agente lo pide como Ayudante solo si tiene la consola


if __name__ == "__main__":
    unittest.main()
