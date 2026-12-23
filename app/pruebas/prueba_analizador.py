"""analizador.py: de lo que dijo el servidor a una causa principal. Cada regla tiene aqui un registro de ejemplo.

    cd app && python -m unittest pruebas.prueba_analizador
"""
import ast
import os
import re
import sys
import unittest
from unittest import mock

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, APP)
import analizador as A  # noqa: E402
from pruebas.programa import S  # noqa: E402

HORA = "[12:00:00] [Server thread/INFO]: "
# id de la regla -> lo que escribe el servidor cuando pasa eso
EJEMPLOS = {
    "java_vieja": "Exception in thread \"main\" java.lang.UnsupportedClassVersionError: net/minecraft/bundler/Main has been compiled by a more recent version of the Java Runtime "
                  "(class file version 65.0), this version of the Java Runtime only recognizes class file versions up to 61.0",
    "sin_java": "minecraft.service: Main process exited, code=exited, status=203/EXEC",
    "eula": HORA + "You need to agree to the EULA in order to run the server. Go to eula.txt for more info.",
    "puerto": HORA + "**** FAILED TO BIND TO PORT!\njava.net.BindException: Address already in use: bind",
    "direccion_mala": "java.net.BindException: Cannot assign requested address: bind",
    "ram_config": "Error occurred during initialization of VM\nCould not reserve enough space for object heap",
    "sin_ram": "java.lang.OutOfMemoryError: Java heap space",
    "oom_linux": "minecraft.service: Main process exited, code=killed, status=9/KILL",
    "mod_falta": "Mod 'Sodium' (sodium) 0.6.13 requires any version of fabric-api, which is missing!",
    "mod_version": "Mod 'Lithium' (lithium) 0.14.3 requires version 1.21.1 of 'Minecraft' (minecraft), but only the wrong version is present: 1.21.11!",
    "mod_conflicto": "Mod 'Sodium' (sodium) 0.6.13 is incompatible with any version of mod 'OptiFabric' (optifabric)",
    "mod_cliente": "java.lang.RuntimeException: Cannot load class net.minecraft.client.gui.screens.Screen in environment type SERVER\nattempted to load class net/minecraft/client/gui/screens/Screen",
    "mods_incompatibles": "[main/ERROR]: Incompatible mods found!",
    "jar": "Error: Unable to access jarfile server.jar",
    "disco": "java.io.IOException: No space left on device",
    "mundo_danado": HORA + "Failed to load level data from world",
    "trabado": "[Server Watchdog/ERROR]: A single server tick took 60.00 seconds (should be max 0.05)",
    "no_lista": HORA + "Disconnecting Ana (/1.2.3.4:5): You are not whitelisted on this server!",
    "version_distinta": HORA + "Ana (/1.2.3.4:5) lost connection: Outdated client! Please use 1.21.11",
    "mods_amigo": HORA + "Ana (/1.2.3.4:5) lost connection: This server requires Fabric Loader and Fabric API installed on your client!",
    "cuenta": HORA + "Ana (/1.2.3.4:5) lost connection: Failed to verify username!",
}


def regla(**k):
    return A.Regla(**{"id": "x", "capa": A.EJECUCION, "nivel": "mal", "ancla": ("Boom",), "patron": re.compile("Boom (\\w+)"), "hacer": lambda m: ("Pasó " + m.group(1), "Texto", None), **k})


class CadaRegla(unittest.TestCase):
    def test_todas_tienen_un_ejemplo_y_lo_reconocen(self):
        with open(os.path.join(APP, "pruebas", "prueba_reglas.py"), encoding="utf-8") as f:
            alla = f.read()
        otras = {r.id for r in A.REGLAS if f'"{r.id}"' in alla}          # esas tienen su ejemplo en prueba_reglas.py
        self.assertEqual({r.id for r in A.REGLAS}, otras | set(EJEMPLOS))
        for r in A.REGLAS:
            if r.id in otras:
                continue
            with self.subTest(r.id):
                self.assertIn(r.id, [p["id"] for p in A.analizar({"log": EJEMPLOS[r.id]})])
                self.assertTrue(any(a in EJEMPLOS[r.id] for a in r.ancla), "su texto ancla no esta en el ejemplo")

    def test_sin_nada_raro_no_dice_nada(self):
        self.assertEqual(A.analizar({"log": HORA + 'Done (12.3s)! For help, type "help"\n' + HORA + "Ana joined the game"}), [])
        self.assertEqual(A.analizar({}), [])


class Orden(unittest.TestCase):
    def test_primero_lo_que_causa_lo_demas(self):
        texto = "\n".join(EJEMPLOS[i] for i in ("no_lista", "trabado", "mundo_danado", "mod_cliente", "mod_falta", "java_vieja"))
        self.assertEqual([p["id"] for p in A.analizar({"log": texto})], ["java_vieja", "mod_falta", "mod_cliente", "mundo_danado", "trabado", "no_lista"])

    def test_quedarse_sin_ram_no_tapa_un_mod_que_falta_pero_va_antes(self):
        """Java o sistema va antes que las dependencias."""
        self.assertEqual([p["id"] for p in A.analizar({"log": EJEMPLOS["mod_falta"], "crash": EJEMPLOS["sin_ram"]})], ["sin_ram", "mod_falta"])

    def test_el_freno_va_delante_y_no_es_la_causa(self):
        r = A.analizar({"log": EJEMPLOS["puerto"]}, resultado="start-limit-hit")
        self.assertEqual([p["id"] for p in r], ["freno", "puerto"])


class DondeSeBusca(unittest.TestCase):
    def con(self, r, fuentes, tipo=None):
        with mock.patch.object(A, "REGLAS", [r]):
            return [p["titulo"] for p in A.analizar(fuentes, tipo)]

    def test_solo_en_su_fuente(self):
        r = regla(fuentes=("crash",))
        self.assertEqual(self.con(r, {"crash": "Boom uno"}), ["Pasó uno"])
        self.assertEqual(self.con(r, {"log": "Boom uno", "salida": "Boom dos"}), [])

    def test_solo_con_su_cargador_y_si_no_se_sabe_cual_es_con_todos(self):
        r = regla(cargadores=("forge", "neoforge"))
        self.assertEqual([self.con(r, {"log": "Boom uno"}, t) for t in ("forge", "paper", None)], [["Pasó uno"], [], ["Pasó uno"]])

    def test_sin_su_ancla_no_se_prueba_el_patron(self):
        patron = mock.Mock(finditer=mock.Mock(side_effect=AssertionError("no hacia falta")))
        self.assertEqual(self.con(regla(patron=patron), {"log": "todo bien"}), [])

    def test_varias_una_por_cada_distinta(self):
        self.assertEqual(self.con(regla(varias=True), {"log": "Boom uno\nBoom dos\nBoom uno"}), ["Pasó uno", "Pasó dos"])
        self.assertEqual(self.con(regla(), {"log": "Boom uno\nBoom dos"}), ["Pasó uno"])


class SinEfectos(unittest.TestCase):
    def test_no_puede_hacer_nada_solo_leer_texto(self):
        for archivo in ("analizador.py", "reglas.py"):
            with open(os.path.join(APP, archivo), encoding="utf-8") as f:
                self.solo_texto(ast.parse(f.read()))

    def solo_texto(self, arbol):
        usa = {a.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)}
        self.assertLessEqual(usa, {"re", "typing", "privacidad", "reglas"})


class NoReconocido(unittest.TestCase):
    CRASH = "crash-1.txt\n---- Minecraft Crash Report ----\nDescription: Exception in server tick loop\n"

    def armar(self, activo="failed", log="", crash="", resultado="success", tipo=None):
        return S._armar_diagnostico(activo, "dead", resultado, "0", log, crash, "", tipo=tipo)["problemas"]

    def test_se_dice_que_no_se_sabe(self):
        p = self.armar(crash=self.CRASH)[0]
        self.assertEqual((p["id"], p["nivel"], p["titulo"]), ("desconocido", "aviso", "Minecraft se cerró y no reconocemos la causa"))
        self.assertEqual(p["linea"], "Description: Exception in server tick loop")
        self.assertNotIn("arreglo", p)

    def test_tambien_si_se_cayo_sin_dejar_informe(self):
        self.assertEqual([p["id"] for p in self.armar()], ["desconocido"])
        self.assertEqual([p["id"] for p in self.armar(resultado="start-limit-hit")], ["freno", "desconocido"])

    def test_si_minecraft_senala_un_mod_se_dice(self):
        p = self.armar(crash=self.CRASH + "Suspected Mods: Create (create), Flywheel (flywheel)\n")[0]
        self.assertEqual((p["id"], p["nivel"]), ("crash", "mal"))
        self.assertIn("Create, Flywheel", p["texto"])

    def test_apagado_a_proposito_o_prendido_no_es_un_problema(self):
        self.assertEqual((self.armar("inactive"), self.armar("active")), ([], []))

    def test_con_una_causa_conocida_no_sale(self):
        self.assertEqual([p["id"] for p in self.armar(log=EJEMPLOS["mod_falta"], crash=self.CRASH)], ["mod_falta"])

    def test_el_tipo_de_servidor_llega_a_las_reglas(self):
        with mock.patch.object(A, "REGLAS", [regla(cargadores=("forge",))]):
            self.assertEqual([p["id"] for p in self.armar(log="Boom uno", tipo="paper")], ["desconocido"])
            self.assertEqual([p["id"] for p in self.armar(log="Boom uno", tipo="forge")], ["x"])


if __name__ == "__main__":
    unittest.main()
