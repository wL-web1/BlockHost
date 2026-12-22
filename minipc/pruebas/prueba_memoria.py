"""memoria.py: la RAM de Minecraft en Linux. Corre como root y cambia el servicio de systemd, asi que aqui systemctl es de mentira.

    python -B -m unittest minipc/pruebas/prueba_memoria.py
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

MINIPC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, MINIPC)
import memoria  # noqa: E402

JAVA = "/home/javier/BlockHost/java/21/bin/java"
UNIDAD = f"""[Unit]
Description=Servidor de Minecraft Fabric 1.21.4 (BlockHost)

[Service]
User=javier
ExecStart={JAVA} -Xms1024M -Xmx3072M -XX:+UseG1GC -jar fabric-server-launch.jar nogui
Restart=on-failure
"""


class Caso(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.unidad = os.path.join(t.name, "minecraft.service")
        self.escribir(self.unidad, UNIDAD)
        self.archivos, self.ordenes, self.procesos, self.uid = [self.unidad], [], "", 0
        for objeto, nombre, valor in ((memoria.subprocess, "run", self.correr), (memoria, "ram_total", lambda: 8000), (memoria, "swap_total", lambda: 0),
                                      (memoria, "SERVICIO", "minecraft")):
            self.poner(mock.patch.object(objeto, nombre, valor))
        self.poner(mock.patch.object(memoria.os, "geteuid", lambda: self.uid, create=True))

    def poner(self, parche):
        parche.start()
        self.addCleanup(parche.stop)

    def correr(self, orden, **_):
        self.ordenes.append(orden)
        dice = self.procesos if orden[0] == "ps" else "\n".join(self.archivos) if orden[1] == "show" else ""
        return types.SimpleNamespace(stdout=dice, returncode=0)

    def escribir(self, ruta, texto):
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            f.write(texto)

    def leer(self, ruta=None):
        with open(ruta or self.unidad, encoding="utf-8") as f:
            return f.read()

    def dicho(self, hacer, *args):
        with contextlib.redirect_stdout(io.StringIO()) as s, self.assertRaises(SystemExit) as fin:
            hacer(*args)
        self.assertEqual(fin.exception.code, 0)
        return json.loads(s.getvalue())

    def recargo(self):
        return ["systemctl", "daemon-reload"] in self.ordenes


class Cuentas(unittest.TestCase):
    def test_mb(self):
        for texto, vale in (("2G", 2048), ("2g", 2048), ("2500M", 2500), ("2048m", 2048), ("1048576k", 1024), ("512", 512), ("", None), (None, None), ("2T", None), ("-1G", None)):
            self.assertEqual(memoria.mb(texto), vale, texto)

    def test_recomendado(self):
        self.assertEqual(memoria.recomendado(8000, 0), (5888, 7424))
        self.assertGreater(memoria.recomendado(7900, 0, swap=2000)[0], memoria.recomendado(7900, 0)[0])
        self.assertEqual(memoria.recomendado(64000, 0)[0], 10240)             # mas no ayuda a un servidor pequeno
        self.assertEqual(memoria.recomendado(1000, 500), (1024, 1024))        # y nunca menos de lo que necesita para prender

    def test_lee_la_ram_de_linux(self):
        texto = "MemTotal:       16252928 kB\nMemFree: 1 kB\nSwapTotal:       2097152 kB\n"
        with mock.patch("builtins.open", lambda *a, **k: io.StringIO(texto)):
            self.assertEqual((memoria.ram_total(), memoria.swap_total()), (15872, 2048))


class Ver(Caso):
    def test_dice_lo_que_hay(self):
        d = self.dicho(memoria.ver)
        self.assertEqual((d["ok"], d["total_mb"], d["xms_mb"], d["xmx_mb"], d["archivo"], d["hay_copia"]), (True, 8000, 1024, 3072, self.unidad, False))

    def test_cuenta_otros_programas_de_java(self):
        self.procesos = f"{JAVA} -Xmx3072M -jar fabric-server-launch.jar\njava -Xmx512M -jar ViaProxy.jar\njava -Xmx1G -jar server.jar\n"
        self.assertEqual(self.dicho(memoria.ver)["otros_mb"], 512 + 120)

    def test_sin_servicio(self):
        self.archivos = []
        d = self.dicho(memoria.ver)
        self.assertEqual((d["ok"], d["xmx_mb"], d["archivo"]), (True, None, None))


class Poner(Caso):
    def test_cambia_solo_la_ram(self):
        self.assertTrue(self.dicho(memoria.poner, "2048", "4096")["ok"])
        self.assertEqual(self.leer(), UNIDAD.replace("-Xms1024M -Xmx3072M", "-Xms2048M -Xmx4096M"))
        self.assertEqual(self.leer(self.unidad + ".novamc-anterior"), UNIDAD)
        self.assertFalse(os.path.exists(self.unidad + ".nuevo"))
        self.assertTrue(self.recargo())

    def test_en_el_archivo_que_de_verdad_lleva_java(self):
        """Quien cambio el arranque con un drop-in lo tiene ahi, no en el servicio."""
        self.escribir(self.unidad, "[Service]\nUser=javier\n")
        aparte = self.unidad + ".conf"
        self.escribir(aparte, "[Service]\nExecStart=\nExecStart=/usr/bin/java -Xmx1G -jar server.jar\n")
        self.archivos.append(aparte)
        self.assertTrue(self.dicho(memoria.poner, "512", "2048")["ok"])
        self.assertEqual(self.leer(aparte), "[Service]\nExecStart=\nExecStart=/usr/bin/java -Xms512M -Xmx2048M -jar server.jar\n")

    def test_lo_que_no_sirve_no_toca_nada(self):
        for xms, xmx in (("1024", "7601"), ("1024", "511"), ("255", "1024"), ("4096", "2048"), ("a", "2048"), ("1024", "-1"), ("1024", "2048;id")):
            with self.subTest((xms, xmx)):
                self.assertFalse(self.dicho(memoria.poner, xms, xmx)["ok"])
        self.uid = 1000          # sin root tampoco
        self.assertFalse(self.dicho(memoria.poner, "1024", "2048")["ok"])
        self.uid, self.archivos = 0, []
        self.assertFalse(self.dicho(memoria.poner, "1024", "2048")["ok"])
        self.assertEqual(self.leer(), UNIDAD)
        self.assertFalse(os.path.exists(self.unidad + ".novamc-anterior"))
        self.assertFalse(self.recargo())

    def test_un_apagon_a_la_mitad_deja_el_servicio_entero(self):
        with mock.patch.object(memoria.os, "replace", side_effect=OSError("sin luz")), self.assertRaises(OSError):
            memoria.poner("1024", "2048")
        self.assertEqual(self.leer(), UNIDAD)


class Deshacer(Caso):
    def test_vuelve_a_la_de_antes(self):
        self.dicho(memoria.poner, "2048", "4096")
        self.assertTrue(self.dicho(memoria.ver)["hay_copia"])
        self.ordenes.clear()
        self.assertTrue(self.dicho(memoria.deshacer)["ok"])
        self.assertEqual(self.leer(), UNIDAD)
        self.assertTrue(self.recargo())

    def test_sin_copia_o_sin_root(self):
        self.assertFalse(self.dicho(memoria.deshacer)["ok"])
        self.uid = 1000
        self.assertFalse(self.dicho(memoria.deshacer)["ok"])
        self.assertEqual(self.leer(), UNIDAD)


class PorLaTerminal(unittest.TestCase):
    """Lo que root recibe por la linea de comandos."""
    def test_un_servicio_que_no_es_de_minecraft_no_pasa(self):
        for servicio in ("ssh", "../minecraft", "minecraft;id", "minecraft-", "minecraft-A"):
            r = subprocess.run([sys.executable, "-B", "-I", os.path.join(MINIPC, "memoria.py"), "poner", "1024", "2048", servicio], capture_output=True, timeout=60)
            self.assertEqual(json.loads(r.stdout), {"ok": False, "error": "Ese servidor no es válido."}, servicio)

    def test_una_orden_a_medias_solo_explica_como_se_usa(self):
        for orden in ([], ["poner"], ["poner", "1024"], ["borrar"], ["ver", "minecraft", "x"]):
            r = subprocess.run([sys.executable, "-B", "-I", os.path.join(MINIPC, "memoria.py"), *orden], capture_output=True, timeout=60)
            self.assertFalse(json.loads(r.stdout)["ok"], orden)


if __name__ == "__main__":
    unittest.main()
