"""minipc/enlaces.py: leer y escribir en la carpeta del servidor sin salir de ella, aunque un mod deje enlaces.

    python -B -m unittest minipc/pruebas/prueba_dentro.py
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

MINIPC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, MINIPC)
import enlaces as E  # noqa: E402

WINDOWS = os.name == "nt"


class Caso(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.casa = os.path.realpath(t.name)
        p = mock.patch.dict(os.environ, {"HOME": self.casa, "USERPROFILE": self.casa})
        p.start()
        self.addCleanup(p.stop)
        self.srv, self.fuera = os.path.join(self.casa, "minecraft-server"), os.path.join(self.casa, "fuera")
        os.makedirs(os.path.join(self.srv, "world"))
        os.makedirs(self.fuera)
        self.llave = os.path.join(self.fuera, "llave")
        with open(self.llave, "w") as f:
            f.write("SECRETO")

    def enlazar(self, a, *nombre, carpeta=False):
        try:
            os.symlink(a, os.path.join(self.srv, *nombre), target_is_directory=carpeta)
        except OSError:
            self.skipTest("esta PC no deja crear enlaces sin administrador")

    def intacto(self):
        with open(self.llave) as f:
            self.assertEqual(f.read(), "SECRETO")
        self.assertEqual(os.listdir(self.fuera), ["llave"])


class LeerYEscribir(Caso):
    def test_lo_normal(self):
        E.escribir("a.txt", b"uno", self.srv)
        E.escribir("a.txt", b"dos", self.srv)
        E.escribir(os.path.join(self.srv, "config", "x", "b.txt"), b"tres", self.srv)          # tambien con la ruta entera, y crea las carpetas
        self.assertEqual((E.leer("a.txt", self.srv), E.leer("config/x/b.txt", self.srv)), (b"dos", b"tres"))
        self.assertEqual(E.leer("a.txt", self.srv, 2), b"do")
        self.assertEqual(sorted(os.listdir(self.srv)), ["a.txt", "config", "world"])           # sin sobras
        E.copiar("a.txt", "c.txt", self.srv)
        E.mover("c.txt", "world/d.txt", self.srv)
        self.assertEqual((E.existe("c.txt", self.srv), E.existe("world/d.txt", self.srv), E.existe("world", self.srv)), (False, True, False))
        E.borrar("a.txt", self.srv)
        E.borrar("a.txt", self.srv)
        self.assertFalse(E.existe("a.txt", self.srv))
        with self.assertRaises(FileNotFoundError):
            E.leer("a.txt", self.srv)

    def test_la_carpeta_del_servidor_si_puede_ser_un_enlace(self):
        """La persona la tiene en otro disco: eso lo eligio ella."""
        self.enlazar(self.srv, "..", "otra", carpeta=True)
        otra = os.path.join(self.casa, "otra")
        E.escribir("a.txt", b"uno", otra)
        self.assertEqual((E.leer(os.path.join(otra, "a.txt"), otra), E.leer("a.txt", self.srv)), (b"uno", b"uno"))

    def test_el_final_de_un_registro_grande(self):
        E.escribir("r.log", b"primera\nsegunda\ntercera\n", self.srv)
        self.assertEqual(E.final("r.log", self.srv, 1000), b"primera\nsegunda\ntercera\n")
        self.assertEqual(E.final("r.log", self.srv, 12), b"tercera\n")

    @unittest.skipIf(WINDOWS, "los permisos de Linux")
    def test_conserva_los_permisos_y_lo_a_medias_va_fuera(self):
        E.escribir("a.txt", b"uno", self.srv, 0o600)
        E.escribir("a.txt", b"dos", self.srv)
        self.assertEqual(os.stat(os.path.join(self.srv, "a.txt")).st_mode & 0o777, 0o600)
        vistos = []
        E.crear("a.txt", self.srv, lambda f: vistos.append(os.listdir(self.srv)))
        self.assertEqual(sorted(vistos[0]), ["a.txt", "world"])
        self.assertEqual(os.listdir(os.path.join(self.casa, "BlockHost", E.TEMPORALES)), [])

    def test_si_falla_a_la_mitad_queda_el_de_antes(self):
        E.escribir("a.txt", b"uno", self.srv)

        def cortado(f):
            f.write(b"medio")
            raise OSError("disco lleno")
        with self.assertRaises(OSError):
            E.crear("a.txt", self.srv, cortado)
        with mock.patch.object(E.os, "replace", side_effect=OSError("sin luz")), self.assertRaises(OSError):
            E.escribir("a.txt", b"dos", self.srv)
        self.assertEqual(E.leer("a.txt", self.srv), b"uno")
        self.assertEqual(sorted(os.listdir(self.srv)), ["a.txt", "world"])


class Enlaces(Caso):
    def no(self, hacer, *args):
        with self.assertRaises(E.Enlace, msg=str(args)):
            hacer(*args)

    def test_ni_lee_ni_escribe_por_un_enlace(self):
        self.enlazar(self.llave, "a.txt")
        self.enlazar(self.fuera, "carpeta", carpeta=True)
        self.enlazar(os.path.join(self.fuera, "nuevo"), "roto.txt")
        for ruta in ("a.txt", "carpeta/llave", "roto.txt"):
            self.no(E.leer, ruta, self.srv)
            self.no(E.escribir, ruta, b"MALO", self.srv)
            self.no(E.copiar, ruta, "copia", self.srv)
            self.no(E.existe, ruta, self.srv)
        E.escribir("bueno", b"x", self.srv)
        self.no(E.escribir, "carpeta/nuevo", b"MALO", self.srv)
        self.no(E.copiar, "bueno", "carpeta/nuevo", self.srv)
        self.no(E.mover, "bueno", "carpeta/nuevo", self.srv)
        self.no(E.mover, "carpeta/llave", "robada", self.srv)
        self.no(E.borrar, "carpeta/llave", self.srv)
        self.no(E.comprobar, "carpeta", self.srv)
        E.comprobar("world/datapacks", self.srv)          # lo que aun no existe no es un enlace
        self.intacto()

    def test_borrar_un_enlace_quita_el_enlace(self):
        self.enlazar(self.llave, "a.txt")
        E.borrar("a.txt", self.srv)
        self.assertFalse(os.path.lexists(os.path.join(self.srv, "a.txt")))
        self.intacto()

    def test_no_sale_con_puntos_ni_con_rutas_enteras(self):
        for ruta in ("../fuera/llave", self.llave, "world/../../fuera/llave", ".", "..", self.srv):
            self.no(E.leer, ruta, self.srv)
            self.no(E.escribir, ruta, b"MALO", self.srv)
        self.intacto()

    @unittest.skipUnless(WINDOWS, "las uniones de carpetas son de Windows")
    def test_tampoco_por_una_union_de_carpetas(self):
        """No necesita permisos de administrador: es lo que usaria un mod en Windows."""
        subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(self.srv, "union"), self.fuera], capture_output=True, check=True)
        self.addCleanup(os.rmdir, os.path.join(self.srv, "union"))
        self.no(E.leer, "union/llave", self.srv)
        self.no(E.escribir, "union/llave", b"MALO", self.srv)
        self.no(E.escribir, "a.txt:oculto", b"MALO", self.srv)
        self.intacto()

    @unittest.skipUnless(hasattr(os, "mkfifo"), "solo en Linux")
    def test_un_tubo_no_deja_esperando(self):
        os.mkfifo(os.path.join(self.srv, "tubo"))
        self.no(E.leer, "tubo", self.srv)

    def test_cambiar_la_carpeta_por_un_enlace_mientras_se_escribe(self):
        """El mod cambia world/ por un enlace una y otra vez, para ganarle a la revision."""
        self.enlazar(self.fuera, "prueba", carpeta=True)
        os.rmdir(os.path.join(self.srv, "prueba")) if WINDOWS else os.unlink(os.path.join(self.srv, "prueba"))
        mundo, aparte, fin = os.path.join(self.srv, "world"), os.path.join(self.srv, "aparte"), time.monotonic() + 3

        def mod():
            while time.monotonic() < fin:
                for hacer in (lambda: os.rename(mundo, aparte), lambda: os.symlink(self.fuera, mundo, target_is_directory=True), lambda: time.sleep(0.0005),
                              lambda: (os.rmdir if WINDOWS else os.unlink)(mundo), lambda: os.rename(aparte, mundo)):
                    try:
                        hacer()
                    except OSError:
                        pass
        h = threading.Thread(target=mod)
        h.start()
        try:
            while time.monotonic() < fin:
                try:
                    E.escribir("world/robo", b"MALO", self.srv)
                    self.assertEqual(E.leer("world/robo", self.srv), b"MALO")
                except OSError:
                    pass
                time.sleep(0.001)
        finally:
            h.join()
        self.intacto()


class Ordenes(Caso):
    def pedir(self, *args, entrada=b""):
        r = subprocess.run([sys.executable, "-B", os.path.join(MINIPC, "enlaces.py"), *args], input=entrada, capture_output=True, timeout=60)
        return json.loads(r.stdout)

    def test_por_la_terminal(self):
        self.assertEqual(self.pedir("escribir", "a.txt", entrada=base64.b64encode(b"ma\xf1ana\r\n")), {"ok": True})
        self.assertEqual(base64.b64decode(self.pedir("leer", "a.txt", "100")["datos"]), b"ma\xf1ana\r\n")
        self.assertEqual(self.pedir("leer", "nada", "100"), {"ok": True, "datos": ""})
        self.assertEqual(self.pedir("copiar", "a.txt", "b.txt"), {"ok": True, "habia": True})
        self.assertEqual(self.pedir("copiar", "nada", "b.txt"), {"ok": True, "habia": False})
        self.assertFalse(E.existe("b.txt", self.srv))
        self.assertTrue(self.pedir("mover", "a.txt", "c.txt")["ok"] and self.pedir("mover", "a.txt", "c.txt")["ok"] and E.existe("c.txt", self.srv))
        self.assertTrue(self.pedir("borrar", "c.txt")["ok"] and not E.existe("c.txt", self.srv))
        self.assertFalse(self.pedir("leer", "a.txt")["ok"])
        self.enlazar(self.llave, "d.txt")
        self.assertIn("no es un archivo o carpeta normal", self.pedir("leer", "d.txt", "100")["error"])


if __name__ == "__main__":
    unittest.main()
