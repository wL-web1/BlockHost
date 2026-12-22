"""Pruebas de minipc/rcon_local.py y de los limites de servicios de los programas con permisos de administrador."""
import os
import subprocess
import sys
import tempfile
import unittest

MINIPC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, MINIPC)
import rcon_local as R


class PruebaRconLocal(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp, self.ordenes = t.name, []

    def correr(self, orden):
        self.ordenes.append(orden)
        return 0

    def test_escribe_la_regla_con_el_puerto_del_servidor(self):
        with open(os.path.join(self.tmp, "server.properties"), "w") as f:
            f.write("motd=x\nrcon.port=25999\n")
        self.assertTrue(R.proteger(self.tmp, systemd=self.tmp, correr=self.correr))
        with open(os.path.join(self.tmp, "minecraft.service.d", "blockhost-rcon.conf")) as f:
            texto = f.read()
        self.assertIn("ExecStartPre=-+/bin/sh -c", texto)
        self.assertIn("! -i lo -p tcp --dport 25999 -j DROP", texto)
        self.assertIn("$$t -C", texto)                       # systemd convierte $$ en $
        self.assertEqual(self.ordenes[0], ["systemctl", "daemon-reload"])
        self.assertNotIn("$$", self.ordenes[1][2])

    def test_puerto_raro_usa_el_de_siempre(self):
        for raro in ("abc", "0", "70000", "1; rm -rf /"):
            with open(os.path.join(self.tmp, "server.properties"), "w") as f:
                f.write(f"rcon.port={raro}\n")
            self.assertEqual(R.puerto_rcon(self.tmp), 25575, raro)

    def test_no_acepta_otros_servicios(self):
        for malo in ("ufw", "ssh", "../x", "minecraft;reboot", "minecraft.service", "minecraft\n", "mc-amigos\n"):
            with self.subTest(malo):
                with self.assertRaises(ValueError):
                    R.proteger(self.tmp, malo, systemd=self.tmp, correr=self.correr)
                with self.assertRaises(ValueError):
                    R.quitar(malo, systemd=self.tmp, correr=self.correr)
        self.assertEqual(self.ordenes, [])

    def test_quitar(self):
        R.proteger(self.tmp, systemd=self.tmp, correr=self.correr)
        R.quitar(systemd=self.tmp, correr=self.correr)
        R.quitar(systemd=self.tmp, correr=self.correr)       # dos veces no falla
        self.assertEqual(os.listdir(os.path.join(self.tmp, "minecraft.service.d")), [])


class PruebaRestaurarSh(unittest.TestCase):
    """restaurar.sh corre como root: el servicio y el nombre del mundo salen de archivos que la persona puede cambiar."""
    @staticmethod
    def _bash():
        for b in (r"C:\Program Files\Git\bin\bash.exe", "/bin/bash", "/usr/bin/bash"):
            if os.path.exists(b):
                return b
        return None

    def _regex(self, variable, valor):
        with open(os.path.join(MINIPC, "restaurar.sh"), encoding="utf-8") as f:
            linea = next(l for l in f if l.startswith(f'[[ "${variable}" =~'))
        prueba = linea.split("||")[0]
        return subprocess.run([self._bash(), "-c", f'{variable}=$(printf %b "$1"); {prueba}', "x", valor], capture_output=True).returncode == 0

    def test_servicio_y_mundo(self):
        if not self._bash():
            self.skipTest("sin bash")
        self.assertTrue(self._regex("SERVICIO", "minecraft"))
        self.assertTrue(self._regex("SERVICIO", "mc-fabric"))
        for malo in ("ufw", "ssh.service", "minecraft x", "-h"):
            self.assertFalse(self._regex("SERVICIO", malo), malo)
        for bueno in ("world", "Mi_Mundo-2", "mundo 2"):
            self.assertTrue(self._regex("MUNDO", bueno), bueno)
        for malo in ("../otro", "a/b", "..", ".ssh", "-rf", "x\\ny"):
            self.assertFalse(self._regex("MUNDO", malo), malo)


if __name__ == "__main__":
    unittest.main()
