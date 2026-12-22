"""Crear un servidor donde ya habia otro: si algo falla o se corta, el de antes queda como estaba."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
with mock.patch.object(sys, "argv", ["instalar_servidor.py", "--windows", "opciones.json"]):      # al importarse mira para quien es
    import instalar_servidor as I  # noqa: E402
import reemplazo  # noqa: E402

VIEJO = {"tipo": "fabric", "version": "1.21.1"}


class Corte(BaseException):
    """Se fue la luz."""


class Pc:
    """Un systemd o un winsrv de mentira: solo recuerda si el servidor esta prendido. Se puede cortar en la llamada numero `cortar`."""

    def __init__(self, nova):
        self.prendido, self.habilitado, self.n, self.cortar = True, True, 0, None
        self.winsrv = types.SimpleNamespace(
            ARRANQUE=os.path.join(nova, "arranque.json"), proceso=lambda: self.prendido, quitar_freno=lambda: None,
            detener=lambda: self.contar("stop"), prender=lambda: self.contar("start"))

    def contar(self, orden):
        self.n += 1
        if self.n == self.cortar:
            raise Corte
        self.prendido = orden == "start"
        return True

    def correr(self, cmd, timeout=0):
        orden = cmd[1]
        if orden == "is-active":
            return 0, "active" if self.prendido else "inactive"
        if orden == "is-enabled":
            return 0, "enabled" if self.habilitado else "disabled"
        if orden in ("enable", "disable"):
            self.habilitado = orden == "enable"
        if orden in ("start", "disable"):
            self.contar("start" if orden == "start" else "stop")
        return 0, ""


class ConServidor(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.dir, self.nova, self.systemd = (os.path.join(self.casa, n) for n in ("minecraft-server", "BlockHost", "systemd"))
        for c in (self.nova, self.systemd):
            os.makedirs(c)
        self.preparar()

    def preparar(self):
        for n in os.listdir(self.casa):
            if n.startswith("minecraft-server"):
                shutil.rmtree(os.path.join(self.casa, n))
        for c in (self.nova, self.systemd):
            for n in os.listdir(c):
                os.remove(os.path.join(c, n))
        self.escribir(os.path.join(self.dir, "world", "level.dat"), "mi mundo")
        self.escribir(os.path.join(self.systemd, "minecraft.service"), "viejo")
        self.escribir(os.path.join(self.nova, "arranque.json"), "viejo")
        self.escribir(os.path.join(self.nova, "config.json"), json.dumps({"dormir": 15, "servidor": VIEJO}))
        self.pc = Pc(self.nova)
        parche = mock.patch.dict(sys.modules, {"winsrv": self.pc.winsrv})
        parche.start()
        self.addCleanup(parche.stop)

    @staticmethod
    def escribir(ruta, texto):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)

    @staticmethod
    def leer(*partes):
        with open(os.path.join(*partes), encoding="utf-8") as f:
            return f.read()

    def como_estaba(self, windows, prendido=True):
        self.assertEqual(self.leer(self.dir, "world", "level.dat"), "mi mundo")
        self.assertEqual(os.listdir(self.dir), ["world"])
        ruta = (self.nova, "arranque.json") if windows else (self.systemd, "minecraft.service")
        self.assertEqual(self.leer(*ruta), "viejo")
        self.assertEqual(json.loads(self.leer(self.nova, "config.json")), {"dormir": 15, "servidor": VIEJO})
        self.assertEqual(self.pc.prendido, prendido)
        self.assertFalse(os.path.exists(os.path.join(self.nova, "reemplazo.json")))
        self.assertEqual([n for n in os.listdir(self.casa) if "-anterior-" in n], [])


class PruebaReemplazo(ConServidor):
    def nuevo(self, windows):
        return reemplazo.Reemplazo(self.dir, self.nova, self.systemd, windows, self.pc.correr, lambda t: None)

    def instalar(self, windows):
        """Lo que hace el instalador despues de apartar el de antes."""
        self.nuevo(windows).apartar()
        self.escribir(os.path.join(self.dir, "server.jar"), "nuevo")
        self.escribir(os.path.join(self.nova, "arranque.json") if windows else os.path.join(self.systemd, "minecraft.service"), "nuevo")
        self.escribir(os.path.join(self.nova, "config.json"), json.dumps({"dormir": 15, "servidor": {"tipo": "paper"}}))
        self.pc.contar("start")

    def test_si_falla_vuelve_el_de_antes(self):
        for windows in (True, False):
            for prendido in (True, False):
                with self.subTest(windows=windows, prendido=prendido):
                    self.preparar()
                    self.pc.prendido = prendido
                    self.instalar(windows)
                    self.assertTrue(self.nuevo(windows).volver())
                    self.como_estaba(windows, prendido)
                    self.assertTrue(self.pc.habilitado)

    def test_cortado_en_cualquier_punto(self):
        for windows in (True, False):
            for punto in ("os.rename", "os.replace", 1, 2):
                with self.subTest(windows=windows, punto=punto):
                    self.preparar()
                    parche = mock.patch(punto, side_effect=Corte) if isinstance(punto, str) else mock.patch.object(self.pc, "cortar", punto)
                    with parche, self.assertRaises(Corte):
                        self.instalar(windows)
                    self.nuevo(windows).volver()
                    self.como_estaba(windows)

    def test_cortado_volviendo_se_puede_repetir(self):
        for windows in (True, False):
            for n in (3, 4):
                with self.subTest(windows=windows, n=n):
                    self.preparar()
                    self.instalar(windows)
                    with mock.patch.object(self.pc, "cortar", n), self.assertRaises(Corte):
                        self.nuevo(windows).volver()
                    self.nuevo(windows).volver()
                    self.como_estaba(windows)

    OTRO = ("import sys; sys.path.insert(0, sys.argv[1]); import reemplazo as r\n"
            "x = r.Reemplazo(sys.argv[2], sys.argv[3], sys.argv[4], False, lambda c, timeout=0: (0, ''), print)\n"
            "try: print('VOLVIO' if x.volver() else 'NADA')\n"
            "except r.Ocupado as e: print('OCUPADO', e)\n")

    def otro_proceso(self):
        """El agente, o la otra ventana, que tambien ve el reemplazo a medias."""
        r = subprocess.run([sys.executable, "-B", "-c", self.OTRO, os.path.dirname(reemplazo.__file__), self.dir, self.nova, self.systemd], capture_output=True, text=True, timeout=60)
        return r.stdout.splitlines()[-1].split()[0] if r.stdout else r.stderr

    def test_dos_a_la_vez_no_borran_el_mundo(self):
        """Sin turno, el segundo borraba la carpeta que el primero acababa de devolver a su sitio."""
        for windows in (True, False):
            with self.subTest(windows=windows):
                self.preparar()
                self.instalar(windows)
                r, dicho = self.nuevo(windows), []
                apagar = r._apagar

                def a_la_vez(apagar=apagar, dicho=dicho):          # el otro llega cuando este ya empezo
                    apagar()
                    dicho.append(self.otro_proceso())
                r._apagar = a_la_vez
                self.assertTrue(r.volver())
                self.assertEqual(dicho, ["OCUPADO"])
                self.como_estaba(windows)
                self.assertEqual(self.otro_proceso(), "NADA")

    def test_mientras_se_instala_nadie_lo_da_por_cortado(self):
        self.instalar(False)
        with reemplazo.turno(self.nova):
            self.assertTrue(reemplazo.ocupado(self.nova))
            self.assertEqual(self.otro_proceso(), "OCUPADO")
        self.assertFalse(reemplazo.ocupado(self.nova))
        self.assertEqual(self.leer(self.dir, "server.jar"), "nuevo")
        self.assertEqual(self.otro_proceso(), "VOLVIO")          # el instalador murio: el sistema solto su turno

    def test_terminado_no_se_deshace(self):
        self.instalar(True)
        self.nuevo(True).terminar()
        self.assertFalse(self.nuevo(True).volver())
        self.assertTrue(os.path.exists(os.path.join(self.dir, "server.jar")))
        guardado = next(n for n in os.listdir(self.casa) if "-anterior-" in n)
        self.assertEqual(self.leer(self.casa, guardado, "world", "level.dat"), "mi mundo")


class PruebaInstalador(ConServidor):
    def setUp(self):
        super().setUp()
        opciones = os.path.join(self.casa, "opciones.json")
        for k, v in {"HOME": self.casa, "DIR": self.dir, "NOVA": self.nova, "SYSTEMD": os.path.join(self.nova, "sin-systemd"), "OPCIONES": opciones,
                     "ESTADO": os.path.join(self.nova, "instalacion.json"), "LOG": os.path.join(self.nova, "instalacion.log"),
                     "java_de_mojang": lambda v: (21, {}), "preparar_java": lambda n: ("java", n)}.items():
            p = mock.patch.object(I, k, v)
            p.start()
            self.addCleanup(p.stop)

    def instalar(self):
        self.escribir(I.OPCIONES, json.dumps({"tipo": "vanilla", "version": "1.21.4", "reemplazar": True, "eula": True}))      # el instalador lo borra
        with self.assertRaises(SystemExit):
            I.main()
        return json.loads(self.leer(self.nova, "instalacion.json"))

    def test_sin_internet_o_sin_java_ni_se_apaga(self):
        for parche in (mock.patch.object(I, "java_de_mojang", side_effect=OSError("sin internet")),
                       mock.patch.object(I, "preparar_java", side_effect=lambda n: I.fallar(2, "No hay Java."))):
            with parche:
                self.assertIn("error", self.instalar())
            self.assertEqual(self.pc.n, 0)
            self.como_estaba(True)

    def test_si_falla_la_descarga_vuelve_el_de_antes_y_se_dice(self):
        def descargar(*a):
            self.assertFalse(self.pc.prendido)
            I.fallar(3, "No se pudo descargar.")
        with mock.patch.object(I, "descargar_vanilla", descargar):
            r = self.instalar()
        self.como_estaba(True)
        self.assertEqual((r["fin"], r["ok"]), (True, False))
        self.assertIn("No se pudo descargar.\nTu servidor de antes quedó como estaba.", r["error"])


if __name__ == "__main__":
    unittest.main()
