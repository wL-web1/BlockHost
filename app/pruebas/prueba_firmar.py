"""build/firmar.py: lo que se firma es lo que la app acepta, y nunca se firma algo a medias."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [APP, os.path.join(APP, "..", "build")]
import firma  # noqa: E402
import firmar  # noqa: E402


class PruebaFirmar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.llaves = os.path.join(self.tmp, "llaves")
        with mock.patch.object(firmar.subprocess, "run"):          # sin tocar permisos de verdad
            self.publicas = firmar.crear_llaves(self.llaves)
        p = mock.patch.object(firma, "LLAVES", tuple(self.publicas))
        p.start()
        self.addCleanup(p.stop)
        for n in [n for _, paquetes in firmar.FIRMAS.values() for n in paquetes]:
            self._poner(n, n.encode())

    def _poner(self, nombre, datos, sha=None):
        with open(os.path.join(self.tmp, nombre), "wb") as f:
            f.write(datos)
        with open(os.path.join(self.tmp, nombre + ".sha256"), "w") as f:
            f.write(f"{sha or hashlib.sha256(datos).hexdigest()}  {nombre}\n")

    def _sale(self, f, *a):
        with self.assertRaises(SystemExit) as e:
            f(*a)
        return str(e.exception)

    def test_firma_que_la_app_acepta(self):
        ruta, de_antes = firmar.firmar_carpeta(self.tmp, "9.9.9", firmar.leer_llave(self.llaves))
        with open(ruta, "rb") as f:
            huellas = firma.comprobar(f.read(), "9.9.9")
        self.assertEqual(os.path.basename(ruta), firma.ARCHIVO)
        with open(de_antes, "rb") as f, self.assertRaises(firma.FirmaMala):          # la app nueva solo vale con la suya
            firma.comprobar(f.read(), "9.9.9")
        self.assertEqual(huellas, {n: hashlib.sha256(n.encode()).hexdigest() for n in firmar.PAQUETES})

    def test_las_copias_de_antes_aceptan_la_suya(self):
        """Lo que revisan las copias instaladas hasta la 1.6: ese archivo, ese proyecto y esos nombres."""
        firmar.firmar_carpeta(self.tmp, "9.9.9", firmar.leer_llave(self.llaves))
        with open(os.path.join(self.tmp, "BlockHost-firmas.json"), "rb") as f:
            m = json.loads(json.loads(f.read())["mensaje"])
        self.assertEqual((m["proyecto"], m["version"]), ("BlockHost", "9.9.9"))
        self.assertEqual(set(m["archivos"]), {"BlockHost-windows.zip", "BlockHost-linux-x86_64.tar.gz", "BlockHost-linux-arm64.tar.gz"})

    def test_la_segunda_llave_tambien_sirve(self):
        os.remove(os.path.join(self.llaves, "firma-1.llave"))
        firmar.firmar_carpeta(self.tmp, "9.9.9", firmar.leer_llave(self.llaves))

    def test_llave_que_la_app_no_conoce(self):
        with mock.patch.object(firma, "LLAVES", ("0" * 64,)):
            self.assertIn("llave", self._sale(firmar.leer_llave, self.llaves))

    def test_paquete_que_falta_o_no_coincide(self):
        llave = firmar.leer_llave(self.llaves)
        self._poner(firmar.PAQUETES[0], b"x", sha="0" * 64)
        self.assertIn("no coincide", self._sale(firmar.firmar_carpeta, self.tmp, "9.9.9", llave))
        os.remove(os.path.join(self.tmp, firmar.PAQUETES[0]))
        self.assertIn("Falta", self._sale(firmar.firmar_carpeta, self.tmp, "9.9.9", llave))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, firma.ARCHIVO)))

    def test_nunca_pisa_las_llaves(self):
        self.assertIn("Ya hay llaves", self._sale(firmar.crear_llaves, self.llaves))

    def test_los_paquetes_son_los_que_busca_la_app(self):
        import actualizar_linux
        import nucleo
        self.assertEqual(set(firmar.PAQUETES), {nucleo.ASSET_WINDOWS, actualizar_linux.nombre_paquete("x86_64"), actualizar_linux.nombre_paquete("arm64")})
        self.assertEqual(firmar.REPO, nucleo.REPO)

    def test_el_permiso_de_github_no_sale_a_otro_sitio(self):
        import urllib.request
        req = urllib.request.Request("https://api.github.com/repos/x/releases/assets/1", headers={"Authorization": "Bearer t"})
        afuera = firmar._SinPermisoAfuera().redirect_request(req, None, 302, "", {}, "https://objects.githubusercontent.com/archivo")
        self.assertNotIn("Authorization", afuera.headers)
        adentro = firmar._SinPermisoAfuera().redirect_request(req, None, 302, "", {}, "https://api.github.com/otra")
        self.assertIn("Authorization", adentro.headers)

    def test_pide_la_version(self):
        with mock.patch.object(sys, "argv", ["firmar.py", "1.4"]), contextlib.redirect_stderr(io.StringIO()):
            self._sale(firmar.main)


if __name__ == "__main__":
    unittest.main()
