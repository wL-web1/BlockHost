"""Se va la luz justo al guardar: los ajustes quedan enteros, los de antes o los nuevos. Nunca vacios ni a medias."""
import ast
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

MINIPC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, MINIPC)
import alerta_discord
import bedrock
import instalar_agente
import memoria
import perfil
import rcon_local


class SeVaLaLuz(BaseException):
    pass


class PruebaSinLuz(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = t.name

    def ruta(self, *partes):
        return os.path.join(self.d, *partes)

    def poner(self, ruta, texto):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)

    def leer(self, ruta):
        with open(ruta, encoding="utf-8") as f:
            return f.read()

    def revisar(self, ruta, guardar, nuevo):
        """`guardar()` cambia `ruta`: se corta antes de cada paso peligroso, y se mira que todo llegue al disco antes del cambio de golpe."""
        for corte in ("fsync", "replace"):
            self.poner(ruta, "ANTES")
            with self.subTest(corte=corte), mock.patch.object(os, corte, side_effect=SeVaLaLuz), self.assertRaises(SeVaLaLuz):
                guardar()
            self.assertEqual(self.leer(ruta), "ANTES")
        pasos, fsync, replace = [], os.fsync, os.replace
        with mock.patch.object(os, "fsync", side_effect=lambda fd: (pasos.append("disco"), fsync(fd))[1]), \
                mock.patch.object(os, "replace", side_effect=lambda *a, **k: (pasos.append("cambio"), replace(*a, **k))[1]):
            guardar()
        self.assertEqual(pasos[-2:], ["disco", "cambio"])
        self.assertIn(nuevo, self.leer(ruta))

    def test_un_ajuste_cualquiera(self):
        r = self.ruta("a.json")
        self.revisar(r, lambda: perfil.escribir_json(r, {"b": 1}), '"b": 1')
        self.revisar(r, lambda: perfil.escribir_texto(r, "hola", 0o644), "hola")
        self.assertEqual(os.listdir(self.d), ["a.json"])          # sin sobras

    def test_una_copia_para_volver_atras(self):
        self.poner(self.ruta("de"), "COPIA")
        self.revisar(self.ruta("a"), lambda: perfil.copiar_entero(self.ruta("de"), self.ruta("a")), "COPIA")
        self.revisar(self.ruta("b"), lambda: memoria._copiar(self.ruta("de"), self.ruta("b")), "COPIA")

    def test_bedrock(self):
        p = types.SimpleNamespace(datos=self.d)
        self.revisar(self.ruta("bedrock.json"), lambda: bedrock._apuntar(p, puerto=19132), "19132")

    def test_los_archivos_de_systemd(self):
        r = self.ruta("minecraft.service.d", rcon_local.ARCHIVO)
        self.revisar(r, lambda: rcon_local.proteger(self.d, systemd=self.d, correr=lambda o: 0), "ExecStartPre")
        self.revisar(self.ruta("x"), lambda: alerta_discord._escribir(self.ruta("x"), "unidad"), "unidad")
        self.revisar(self.ruta("y"), lambda: instalar_agente._escribir(self.ruta("y"), "unidad", 0o644), "unidad")

    def test_quien_puede_entrar(self):
        """Lo del instalador se mira aparte: al importarlo lee sus opciones de la linea de comandos."""
        ruta = self.ruta("srv", "whitelist.json")
        self.poner(ruta, json.dumps([{"uuid": "1", "name": "Ana"}]))
        guion = ("import sys, os; casa = sys.argv[1]; sys.argv = ['x', '--simular', casa, '']; import instalar_servidor as I; from unittest import mock\n"
                 "I.DIR = os.path.join(casa, 'srv')\n"
                 "def corta(*a, **k): raise KeyboardInterrupt\n"
                 "try:\n"
                 "    with mock.patch.object(os, 'replace', corta): I.anotar_jugador('whitelist.json', {'uuid': '2', 'name': 'Beto'})\n"
                 "except KeyboardInterrupt: print('cortado')\n"
                 "print(open(os.path.join(I.DIR, 'whitelist.json')).read())\n"
                 "I.anotar_jugador('whitelist.json', {'uuid': '2', 'name': 'Beto'})")
        import subprocess
        r = subprocess.run([sys.executable, "-c", guion, self.d], cwd=MINIPC, capture_output=True, text=True, timeout=60, env={**os.environ, "HOME": self.d, "USERPROFILE": self.d})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cortado", r.stdout)
        self.assertIn("Ana", r.stdout)
        self.assertEqual([x["name"] for x in json.loads(self.leer(ruta))], ["Ana", "Beto"])


class NadieEscribeEncima(unittest.TestCase):
    """Los que guardan ajustes no abren el archivo de verdad con "w": al abrirlo ya queda vacio."""
    AJUSTES = {"bedrock.py": ("_apuntar",), "rcon_local.py": ("proteger",), "privado.py": ("proteger",), "nube.py": ("_guardar",),
               "instalar_servidor.py": ("anotar_jugador", "guardar_config", "configurar_nuevo", "escribir_privado", "cambiar_de_version", "main")}

    def test_ninguno(self):
        for archivo, funciones in self.AJUSTES.items():
            with open(os.path.join(MINIPC, archivo), encoding="utf-8") as f:
                arbol = ast.parse(f.read())
            for fn in [n for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef) and n.name in funciones]:
                for c in [n for n in ast.walk(fn) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "open" and len(n.args) > 1]:
                    if isinstance(c.args[1], ast.Constant) and "w" in str(c.args[1].value):
                        self.assertRegex(ast.unparse(c.args[0]), "tmp", f"{archivo}: {fn.name}")


if __name__ == "__main__":
    unittest.main()
