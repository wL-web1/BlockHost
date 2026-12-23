"""Los mods no pueden leer las contrasenas de BlockHost en Linux: que carpetas se le tapan a Minecraft y como se pone en un servidor que ya existe."""
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

MINIPC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, MINIPC)
import enlaces
import privado as P

CASA = "/home/ana"


def ajustes(texto):
    return dict(l.split("=", 1) for l in texto.splitlines() if "=" in l)


class QueSeTapa(unittest.TestCase):
    def test_el_primer_servidor_no_ve_nada_de_blockhost(self):
        d = ajustes(P.lineas(CASA, CASA + "/minecraft-server"))
        # la carpeta, no los archivos: uno que se cambia de golpe dejaria de estar tapado
        self.assertEqual(d["InaccessiblePaths"].split(), [f"-{CASA}/BlockHost", f"-{CASA}/discord-smp-bot", f"-{CASA}/respaldos"])
        self.assertEqual(d["PrivateUsers"], "yes")          # sin esto se llega por /proc/N/root de otro programa
        self.assertNotIn("BindPaths", d)

    def test_uno_que_vive_dentro_de_blockhost_solo_ve_su_carpeta(self):
        suya = CASA + "/BlockHost/servidores/amigos/minecraft-server"
        d = ajustes(P.lineas(CASA, suya))
        self.assertEqual((d["TemporaryFileSystem"], d["BindPaths"]), (f"{CASA}/BlockHost:ro", suya))
        # systemd descarta lo que esta debajo de una carpeta tapada: taparla dejaria al servidor sin la suya
        self.assertNotIn("/BlockHost", d["InaccessiblePaths"])

    def test_uno_en_otro_disco_tampoco_ve_sus_datos(self):
        tapadas = ajustes(P.lineas(CASA, "/mnt/disco/juegos/minecraft-server"))["InaccessiblePaths"].split()
        for r in (f"-{CASA}/BlockHost", "-/mnt/disco/juegos/BlockHost", "-/mnt/disco/juegos/respaldos"):
            self.assertIn(r, tapadas)

    def test_nombres_raros(self):
        self.assertIn('"-/mnt/mi disco/BlockHost"', P.lineas(CASA, "/mnt/mi disco/minecraft-server"))
        self.assertIn("-/mnt/100%%/BlockHost", P.lineas(CASA, "/mnt/100%/minecraft-server"))
        for malo in ("/mnt/a\nUser=root/x", '/mnt/a"b/x', "/mnt/a:b/x", "relativa/x", CASA + "/respaldos/srv/x"):
            with self.subTest(malo), self.assertRaises(ValueError):
                P.lineas(CASA, malo)


class EnUnServidorQueYaExiste(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.systemd, self.ordenes = t.name, []
        self.usa = f"{{ path=/usr/bin/java ; argv[]=/usr/bin/java -jar {CASA}/minecraft-server/server.jar ; }}"

    def correr(self, orden):
        self.ordenes.append(orden)
        return 0, self.usa if "show" in orden else ""

    def poner(self, servicio="minecraft"):
        P.proteger(CASA, "minecraft-server", servicio, systemd=self.systemd, correr=self.correr)

    def test_se_pone_y_se_quita(self):
        self.poner()
        ruta = os.path.join(self.systemd, "minecraft.service.d", P.ARCHIVO)
        with open(ruta, encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("[Service]\n", texto)
        self.assertIn(P.lineas(CASA, CASA + "/minecraft-server"), texto)
        self.assertEqual(self.ordenes[-1], ["systemctl", "daemon-reload"])
        self.assertNotIn("restart", str(self.ordenes))          # quien juega no se cae
        P.quitar(systemd=self.systemd, correr=self.correr)
        P.quitar(systemd=self.systemd, correr=self.correr)
        self.assertFalse(os.path.exists(ruta))

    def test_si_el_servidor_usa_algo_de_blockhost_no_se_toca(self):
        self.usa = f"{{ path={CASA}/BlockHost/java/21/bin/java ; argv[]={CASA}/BlockHost/java/21/bin/java -jar server.jar ; }}"
        with self.assertRaises(ValueError):
            self.poner()
        self.assertEqual(os.listdir(self.systemd), [])

    def test_no_acepta_otros_servicios(self):
        for malo in ("ssh", "../x", "minecraft.service", "minecraft\n"):
            with self.subTest(malo), self.assertRaises(ValueError):
                self.poner(malo)
        self.assertEqual(self.ordenes, [])


class PermisosSinEnlaces(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.casa, self.srv = t.name, os.path.join(t.name, "srv")
        os.makedirs(os.path.join(self.srv, "config", "floodgate"))
        os.makedirs(os.path.join(self.casa, "afuera"))
        self.p = types.SimpleNamespace(carpeta=self.srv)
        for r in ("srv/server.properties", "afuera/key.pem"):
            with open(os.path.join(self.casa, r), "w") as f:
                f.write("x")
            os.chmod(os.path.join(self.casa, r), 0o644)

    def enlazar(self, a, desde, carpeta=False):
        if os.name == "nt" and carpeta:
            subprocess.run(["cmd", "/c", "mklink", "/J", desde, a], check=True, capture_output=True)
            return
        try:
            os.symlink(a, desde, target_is_directory=carpeta)
        except OSError:
            self.skipTest("Windows no deja crear enlaces sin permiso")

    def test_una_carpeta_que_es_enlace_no_se_sigue(self):
        os.rmdir(os.path.join(self.srv, "config", "floodgate"))
        self.enlazar(os.path.join(self.casa, "afuera"), os.path.join(self.srv, "config", "floodgate"), True)
        with mock.patch.object(enlaces, "permisos", wraps=enlaces.permisos) as cambia, self.assertRaises(enlaces.Enlace):
            enlaces.privado(self.p, self.casa)
        self.assertEqual(cambia.call_count, 6)          # con uno malo, los demas se hacen igual
        self.assertEqual(os.stat(os.path.join(self.casa, "afuera", "key.pem")).st_mode & 0o044, 0o044)

    def test_un_archivo_que_es_enlace_tampoco(self):
        self.enlazar(os.path.join(self.casa, "afuera", "key.pem"), os.path.join(self.srv, "config", "floodgate", "key.pem"))
        with self.assertRaises(enlaces.Enlace):
            enlaces.privado(self.p, self.casa)
        self.assertEqual(os.stat(os.path.join(self.casa, "afuera", "key.pem")).st_mode & 0o044, 0o044)

    def test_lo_que_no_esta_no_importa(self):
        enlaces.privado(self.p, self.casa)
        if os.name != "nt":
            self.assertEqual(os.stat(os.path.join(self.srv, "server.properties")).st_mode & 0o777, 0o600)

    def test_ningun_programa_vuelve_a_usar_chmod_suelto_en_la_carpeta_del_servidor(self):
        for r in (os.path.join(MINIPC, "seguridad.sh"), os.path.join(MINIPC, "..", "app", "seguridad.py")):
            with open(r, encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"chmod \d", r)


if __name__ == "__main__":
    unittest.main()
