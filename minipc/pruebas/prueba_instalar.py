"""instalar_servidor.py: server.properties lleva la clave de la consola y nace ya privado.

    python -B -m unittest minipc/pruebas/prueba_instalar.py
"""
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
with mock.patch.object(sys, "argv", ["instalar_servidor.py", "--windows", "opciones.json"]):      # al importarse mira para quien es
    import instalar_servidor as I  # noqa: E402

POSIX = os.name != "nt"


class PruebaPrivado(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ruta = os.path.join(t.name, "server.properties")

    def test_escribe_lo_que_se_pide(self):
        I.escribir_privado(self.ruta, "rcon.password=abc\n")
        I.escribir_privado(self.ruta, "rcon.password=xyz\n")
        with open(self.ruta, encoding="ascii") as f:
            self.assertEqual(f.read(), "rcon.password=xyz\n")

    @unittest.skipUnless(POSIX, "los permisos de Linux")
    def test_nunca_se_puede_leer_por_otros_ni_mientras_se_escribe(self):
        with open(self.ruta, "w") as f:
            f.write("viejo")
        os.chmod(self.ruta, 0o644)
        modos, abrir = [], os.fdopen

        def fdopen(fd, *a, **k):
            f = abrir(fd, *a, **k)
            escribir = f.write
            f.write = lambda texto: (modos.append(stat.S_IMODE(os.fstat(f.fileno()).st_mode)), escribir(texto))[1]
            return f
        with mock.patch.object(os, "fdopen", fdopen):
            I.escribir_privado(self.ruta, "rcon.password=abc\n")
        self.assertTrue(modos)
        self.assertEqual(set(modos), {0o600})
        self.assertEqual(stat.S_IMODE(os.stat(self.ruta).st_mode), 0o600)

    @unittest.skipUnless(POSIX, "los permisos de Linux")
    def test_nace_privado(self):
        antes = os.umask(0)
        try:
            I.escribir_privado(self.ruta, "x=1\n")
        finally:
            os.umask(antes)
        self.assertEqual(stat.S_IMODE(os.stat(self.ruta).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
