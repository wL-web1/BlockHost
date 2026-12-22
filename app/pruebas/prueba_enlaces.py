"""Un mod encerrado puede dejar enlaces en la carpeta del servidor: las copias de BlockHost no leen ni escriben a traves de ellos."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "minipc"))
import extras  # noqa: E402

SECRETO = "llave-privada"


def escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)
    return ruta


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


class Enlaces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa, self.srv = os.path.join(tmp.name, "casa"), os.path.join(tmp.name, "srv")
        self.llave = escribir(os.path.join(self.casa, ".ssh", "llave"), SECRETO)
        self.mods, self.plugins = os.path.join(self.srv, "mods"), os.path.join(self.srv, "plugins")
        escribir(os.path.join(self.mods, "bueno.jar"), "mod")
        escribir(os.path.join(self.plugins, "bueno.jar"), "plugin")
        self.copia = os.path.join(self.srv, "copia")

    def enlazar(self, a, ruta, carpeta=False):
        try:
            os.symlink(a, ruta, target_is_directory=carpeta)
        except OSError:
            self.skipTest("esta PC no deja crear enlaces sin administrador")

    def nada_salio(self):
        for raiz, _, archivos in os.walk(self.srv):
            for n in archivos:
                ruta = os.path.join(raiz, n)
                if not os.path.islink(ruta):
                    self.assertNotIn(SECRETO, leer(ruta), ruta)
        self.assertEqual(leer(self.llave), SECRETO)

    def test_la_copia_de_mods_no_trae_lo_de_afuera(self):
        self.enlazar(os.path.dirname(self.llave), os.path.join(self.mods, "x"), True)
        self.enlazar(self.llave, os.path.join(self.mods, "y.jar"))
        extras.guardar_copia(self.mods, self.copia)
        self.nada_salio()
        self.assertEqual(leer(os.path.join(self.copia, "bueno.jar")), "mod")

    def test_la_carpeta_de_mods_misma_es_un_enlace(self):
        os.rename(self.mods, self.mods + "2")
        self.enlazar(os.path.dirname(self.llave), self.mods, True)
        with self.assertRaises(OSError):
            extras.guardar_copia(self.mods, self.copia)
        self.nada_salio()

    def test_la_copia_de_plugins_tampoco(self):
        self.enlazar(self.llave, os.path.join(self.plugins, "x.jar"))
        extras.guardar_copia(self.plugins, self.copia)
        self.nada_salio()
        self.assertEqual(os.listdir(self.copia), ["bueno.jar"])

    def test_volver_a_una_copia_no_escribe_afuera(self):
        extras.guardar_copia(self.plugins, self.copia)
        os.remove(os.path.join(self.plugins, "bueno.jar"))
        for n in ("bueno.jar", "bueno.jar.part", "bueno.jar.copiando"):
            self.enlazar(self.llave, os.path.join(self.plugins, n))
        extras.poner_plugins(self.copia, self.plugins)
        self.nada_salio()
        self.assertEqual(leer(os.path.join(self.plugins, "bueno.jar")), "plugin")
        self.assertFalse(os.path.islink(os.path.join(self.plugins, "bueno.jar")))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "solo en Linux")
    def test_un_tubo_no_deja_la_copia_esperando(self):
        os.mkfifo(os.path.join(self.mods, "tubo"))
        with self.assertRaises(OSError):
            extras.copiar_archivo(os.path.join(self.mods, "tubo"), self.copia)

    def test_copia_igual_con_su_fecha(self):
        de, a = os.path.join(self.mods, "bueno.jar"), os.path.join(self.srv, "otro.jar")
        os.utime(de, (1000, 2000))
        extras.copiar_archivo(de, a)
        self.assertEqual((leer(a), int(os.stat(a).st_mtime)), ("mod", 2000))
        self.assertEqual([n for n in os.listdir(self.srv) if n.endswith(".copiando")], [])


if __name__ == "__main__":
    unittest.main()
