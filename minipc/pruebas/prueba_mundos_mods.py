"""mundos_mods.py como lo corre el panel: un proceso que contesta JSON, con una carpeta personal temporal.

    python -m unittest minipc/pruebas/prueba_mundos_mods.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mundos_mods.py")
PROPS = "motd=\\u00a1Hola\\: ñandú\\!\nlevel-name=world\nresource-pack=https\\://ejemplo.com/a.zip\nview-distance=32\nrcon.password=secreta\n"


class PruebaMundosMods(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = os.path.realpath(tmp.name)
        self.srv = os.path.join(self.casa, "minecraft-server")
        self.entorno = {**os.environ, "HOME": self.casa, "USERPROFILE": self.casa, "PYTHONIOENCODING": "utf-8"}
        self.escribir("server.properties", PROPS)
        self.escribir("world/level.dat", "")
        self.escribir("mods/bueno.jar", "")

    def escribir(self, ruta, texto):
        destino = os.path.join(self.srv, ruta)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8") as f:
            f.write(texto)

    def props(self):
        with open(os.path.join(self.srv, "server.properties"), encoding="utf-8") as f:
            return f.read()

    def correr(self, *args):
        r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, env=self.entorno, timeout=60)
        self.assertEqual(r.stderr.decode("utf-8", "replace"), "")
        return json.loads(r.stdout.decode("utf-8"))

    def test_info_muestra_los_textos_como_los_escribio_la_persona(self):
        d = self.correr("info")
        self.assertEqual(d["ajustes"]["motd"], "¡Hola: ñandú!")
        self.assertEqual(d["ajustes"]["resource-pack"], "https://ejemplo.com/a.zip")
        self.assertEqual(sorted(d["carpetas"]), ["mods", "world"])

    def test_los_colores_del_mensaje_se_guardan_como_los_escribe_minecraft(self):
        self.assertTrue(self.correr("props", "motd=§6Hola§r a §lñandú")["ok"])
        self.assertIn("motd=\\u00A76Hola\\u00A7r a \\u00A7lñandú\n", self.props())
        self.assertEqual(self.correr("info")["ajustes"]["motd"], "§6Hola§r a §lñandú")
        self.assertTrue(self.correr("props", "motd=" + "§6" + "x" * 59)["ok"])
        for malo in ("§6" + "x" * 60, "§zHola", "Hola§", "§6" * 400 + "a"):
            self.assertFalse(self.correr("props", "motd=" + malo)["ok"], malo[:10])

    def test_props_volver_deja_el_archivo_igual(self):
        antes = self.correr("props", "motd=Otro", "resource-pack=", "view-distance=5", "pvp=false")["antes"]
        self.assertIn("pvp=false\n", self.props())
        self.assertTrue(self.correr("props-volver", json.dumps(antes))["ok"])
        self.assertEqual(self.props(), PROPS)

    def test_props_volver_no_toca_lo_que_el_panel_no_puede_cambiar(self):
        for malo in ('{"rcon.password": "x"}', '{"motd": "a\\nrcon.password=x"}', '{"motd": 5}', "[]", "no es json"):
            with self.subTest(malo=malo):
                self.assertFalse(self.correr("props-volver", malo)["ok"])
        self.assertEqual(self.props(), PROPS)

    def test_borrar_mundo_solo_borra_mundos(self):
        self.escribir("a-medias/session.lock", "")          # Minecraft se cayo antes de escribir level.dat
        self.assertTrue(self.correr("borrar-mundo", "a-medias")["ok"])
        self.assertFalse(self.correr("borrar-mundo", "mods")["ok"])
        self.assertFalse(self.correr("borrar-mundo", "world")["ok"])
        self.assertEqual(sorted(os.listdir(self.srv)), ["mods", "server.properties", "world"])

    def test_mods_volver_deshace_restaurar_mods(self):
        self.escribir("mods-respaldo-20260101-0000/viejo.jar", "")
        fallido = self.correr("restaurar-mods", "mods-respaldo-20260101-0000")["fallido"]
        self.assertEqual(os.listdir(os.path.join(self.srv, "mods")), ["viejo.jar"])
        self.assertTrue(self.correr("mods-volver", fallido)["ok"])
        self.assertEqual(os.listdir(os.path.join(self.srv, "mods")), ["bueno.jar"])
        self.assertFalse(self.correr("mods-volver", "../world")["ok"])


if __name__ == "__main__":
    unittest.main()
