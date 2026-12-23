"""instalar_servidor.py ... java: deja al servidor con un Java que sirve, el que pide su version de Minecraft.

    python -B -m unittest minipc/pruebas/prueba_reparar_java.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
with mock.patch.object(sys, "argv", ["instalar_servidor.py", "--windows", "opciones.json"]):      # al importarse mira para quien es
    import instalar_servidor as I  # noqa: E402

UNIDAD = "[Service]\nUser=ana\nExecStart=/usr/lib/jvm/java-17/bin/java -Xms1024M -Xmx2048M -jar server.jar nogui\nRestart=on-failure\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.poner(LOG=os.path.join(self.tmp, "i.log"), NOVA=self.tmp, SYSTEMD=self.tmp)          # el registro tambien: no se escribe en la casa de verdad
        self.config({"tipo": "paper", "version": "1.21.11"})

    def poner(self, **cambios):
        for k, v in cambios.items():
            p = mock.patch.object(I, k, v)
            p.start()
            self.addCleanup(p.stop)

    def config(self, servidor):
        with open(os.path.join(self.tmp, "config.json"), "w") as f:
            json.dump({"servidor": servidor} if servidor else {}, f)


class EnWindows(Base):
    def setUp(self):
        super().setUp()
        self.poner(WINDOWS=True, java_necesario=lambda tipo, version: (21, {}))
        self.arranque = os.path.join(self.tmp, "arranque.json")
        with open(self.arranque, "w") as f:
            json.dump({"java": "C:/java/17/bin/java.exe", "xmx": 2048, "args": ["-jar", "x"]}, f)

    def reparar(self, cambio=True, falla=None):
        with mock.patch.object(I.java_propio, "reparar", return_value=cambio, side_effect=falla) as f, mock.patch.object(I.java_propio, "ruta", lambda n: f"C:/java/{n}/bin/java.exe"):
            r = I.reparar_java()
        self.assertEqual(f.call_args.args[0], 21)
        return r

    def java(self):
        with open(self.arranque) as f:
            return json.load(f)

    def test_queda_con_el_que_pide_su_version_y_lo_demas_igual(self):
        self.assertEqual(self.reparar(), {"ok": True, "cambio": True, "java": 21})
        self.assertEqual(self.java(), {"java": "C:/java/21/bin/java.exe", "xmx": 2048, "args": ["-jar", "x"]})

    def test_si_estaba_bien_lo_dice(self):
        self.reparar()
        self.assertEqual(self.reparar(cambio=False), {"ok": True, "cambio": False, "java": 21})

    def test_si_no_se_pudo_no_cambia_nada(self):
        r = self.reparar(falla=I.java_propio.NoSePudo("No hay internet."))
        self.assertEqual(r, {"ok": False, "error": "No hay internet."})
        self.assertIn("/17/", self.java()["java"])

    def test_sin_servidor(self):
        self.config(None)
        self.assertFalse(I.reparar_java()["ok"])


class EnLinux(Base):
    def setUp(self):
        super().setUp()
        self.ordenes = []
        self.poner(WINDOWS=False, java_necesario=lambda tipo, version: (21, {}), correr=lambda cmd, **k: self.ordenes.append(cmd) or (0, ""), PERFIL=mock.Mock(servicio="minecraft"))
        self.unidad = os.path.join(self.tmp, "minecraft.service")
        with open(self.unidad, "w") as f:
            f.write(UNIDAD)

    def leer(self):
        with open(self.unidad) as f:
            return f.read()

    def test_cambia_solo_la_ruta_de_java(self):
        self.poner(preparar_java=lambda n: ("/usr/lib/jvm/java-21/bin/java", n), java_mayor=lambda r: 17)
        self.assertEqual(I.reparar_java(), {"ok": True, "cambio": True, "java": 21})
        self.assertEqual(self.leer(), UNIDAD.replace("java-17", "java-21"))
        self.assertEqual(self.ordenes, [["systemctl", "daemon-reload"]])

    def test_si_el_suyo_sirve_no_toca_nada(self):
        self.poner(preparar_java=mock.Mock(side_effect=AssertionError("no hacia falta")), java_mayor=lambda r: 21)
        self.assertEqual(I.reparar_java(), {"ok": True, "cambio": False, "java": 21})
        self.assertEqual((self.leer(), self.ordenes), (UNIDAD, []))

    def test_sin_servicio(self):
        os.remove(self.unidad)
        self.assertEqual(I.reparar_java(), {"ok": False, "error": "No hay un servidor creado en esta PC."})

    def test_lo_que_falla_sale_como_error(self):
        self.poner(preparar_java=lambda n: I.fallar(2, "No hay Java 21 para este procesador."), java_mayor=lambda r: 0)
        self.assertEqual(I.reparar_java(), {"ok": False, "error": "No hay Java 21 para este procesador."})
        self.assertEqual(self.leer(), UNIDAD)


class QueJavaPide(Base):
    def test_segun_mojang_y_paper(self):
        with mock.patch.object(I, "java_de_mojang", return_value=(17, {"url": "u"})), \
                mock.patch.object(I, "leer_json", return_value={"version": {"java": {"version": {"minimum": 21}}}}):
            self.assertEqual(I.java_necesario("vanilla", "1.20.1"), (17, {"url": "u"}))
            self.assertEqual(I.java_necesario("paper", "1.20.1")[0], 21)

    def test_sin_internet_al_reparar_se_deduce_por_la_version(self):
        with mock.patch.object(I, "java_de_mojang", side_effect=I.internet.SinInternet("x")):
            with self.assertRaises(I.internet.SinInternet):
                I.java_necesario("vanilla", "1.20.1")
            self.assertEqual(I._java_para_reparar("vanilla", "1.20.1"), 17)


if __name__ == "__main__":
    unittest.main()
