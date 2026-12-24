# revisar: 2 por proceso
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import actualizar_linux as al
from pruebas.programa import S as servidor

HAY_SH = bool(shutil.which("sh"))


def _p(*partes):
    return os.path.join(*partes).replace("\\", "/")


class PruebaNombre(unittest.TestCase):
    def test_nombre_por_arquitectura(self):
        self.assertEqual(al.nombre_paquete("x86_64"), "BlockDeck-linux-x86_64.tar.gz")
        self.assertEqual(al.nombre_paquete("aarch64"), "BlockDeck-linux-arm64.tar.gz")
        self.assertEqual(al.nombre_paquete("arm64"), "BlockDeck-linux-arm64.tar.gz")
        with mock.patch("platform.machine", return_value="x86_64"):
            self.assertEqual(al.nombre_paquete(), "BlockDeck-linux-x86_64.tar.gz")
        with self.assertRaises(ValueError) as e:
            al.nombre_paquete("riscv64")
        self.assertEqual(str(e.exception), "BlockDeck todavía no funciona en este tipo de PC.")


@unittest.skipUnless(HAY_SH, "hace falta sh")
class PruebaScript(unittest.TestCase):
    NUEVA = b"#!/bin/sh\necho nueva\n"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bh act ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base = _p(self.tmp, "Mis cosas ñ")
        os.makedirs(self.base)
        self.destino = _p(self.base, "BlockDeck")
        self._carpeta(self.destino, "vieja")
        self.log = _p(self.base, "acciones.log")
        self.tar = _p(self.base, "BlockDeck-linux-x86_64.tar.gz")
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for nombre, dato in (("BlockDeck/app/BlockDeck", self.NUEVA), ("BlockDeck/LEEME.txt", b"hola")):
                i = tarfile.TarInfo(nombre)
                i.size = len(dato)
                i.mode = 0o755
                t.addfile(i, io.BytesIO(dato))
        self.datos = buf.getvalue()
        with open(self.tar, "wb") as f:
            f.write(self.datos)
        self.sha = hashlib.sha256(self.datos).hexdigest()
        self.bin = _p(self.base, "bin")
        os.makedirs(self.bin)
        self.llamadas = _p(self.base, "sudo.txt")
        self._shim("sudo", f'echo "$@" >> "{self.llamadas}"\n')

    def _carpeta(self, d, contenido):
        os.makedirs(_p(d, "app"), exist_ok=True)
        with open(_p(d, "app", "BlockDeck"), "w") as f:
            f.write(contenido)

    def _shim(self, nombre, cuerpo):
        ruta = _p(self.bin, nombre)
        with open(ruta, "w", newline="\n") as f:
            f.write("#!/bin/sh\n" + cuerpo)
        os.chmod(ruta, 0o755)

    def _correr(self, texto):
        ruta = _p(self.base, "actualizar.sh")
        with open(ruta, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"])
        return subprocess.run(["sh", ruta], env=env, capture_output=True, text=True, timeout=240)

    def _leer(self, ruta):
        with open(ruta, encoding="utf-8") as f:
            return f.read()

    def test_script_cita_rutas_y_actualiza(self):
        r = self._correr(al.script(self.tar, self.sha, self.destino, False, True, self.log))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._leer(_p(self.destino, "app", "BlockDeck")), self.NUEVA.decode())
        self.assertFalse(os.path.exists(self.destino + ".viejo"))
        self.assertFalse(os.path.exists(self.destino + ".nuevo"))
        self.assertIn("servicio restart blockhost-agente", self._leer(self.llamadas))
        self.assertIn("/usr/local/lib/blockhost/raiz_agente.py", self._leer(self.llamadas))

    def test_script_rutas_con_espacios(self):
        txt = al.script(self.tar, self.sha, self.destino, True, True, self.log)
        self.assertIn("'" + self.destino + "'", txt)
        self.assertIn("'" + self.tar + "'", txt)
        self.assertIn("'" + self.log + "'", txt)
        self.assertNotIn("\n" + "destino=" + self.destino + "\n", txt)

    def test_script_verifica_sha_antes_de_tocar(self):
        r = self._correr(al.script(self.tar, "0" * 64, self.destino, False, True, self.log))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self._leer(_p(self.destino, "app", "BlockDeck")), "vieja")
        self.assertFalse(os.path.exists(self.destino + ".nuevo"))
        self.assertIn("servicio restart blockhost-agente", self._leer(self.llamadas))   # el agente vuelve a arrancar
        self.assertIn("huella", self._leer(self.log))

    def test_si_la_nueva_no_arranca_vuelve_la_anterior(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            i = tarfile.TarInfo("BlockDeck/app/BlockDeck")
            i.size, i.mode = 17, 0o755
            t.addfile(i, io.BytesIO(b"#!/bin/sh\nexit 3\n"))
        with open(self.tar, "wb") as f:
            f.write(buf.getvalue())
        r = self._correr(al.script(self.tar, hashlib.sha256(buf.getvalue()).hexdigest(), self.destino, False, True, self.log))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self._leer(_p(self.destino, "app", "BlockDeck")), "vieja")
        self.assertEqual([x for x in os.listdir(self.base) if x.startswith("BlockDeck.")], [])
        self.assertIn("no arranca", self._leer(self.log))
        self.assertIn("servicio restart blockhost-agente", self._leer(self.llamadas))

    def test_script_vuelve_atras_si_mv_falla(self):
        # mv falla solo al poner la carpeta nueva en su lugar; los demas pasan al mv real
        funcion = ('mv() { for ultimo; do :; done\n'
                   f'  case "$1" in *.nuevo) [ "$ultimo" = "{self.destino}" ] && return 1;; esac\n'
                   '  command mv "$@"; }\n')
        texto = al.script(self.tar, self.sha, self.destino, False, True, self.log).replace("\n", "\n" + funcion, 1)
        r = self._correr(texto)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self._leer(_p(self.destino, "app", "BlockDeck")), "vieja")
        self.assertFalse(os.path.exists(self.destino + ".viejo"))
        self.assertFalse(os.path.exists(self.destino + ".nuevo"))
        self.assertIn("version anterior", self._leer(self.log))
        self.assertIn("servicio restart blockhost-agente", self._leer(self.llamadas))   # el agente vuelve a arrancar


class PruebaLanzar(unittest.TestCase):
    def test_lanzar_suelto_del_proceso(self):
        with mock.patch("subprocess.Popen") as p:
            self.assertTrue(al.lanzar("/tmp/a b/actualizar.sh"))
        args, kw = p.call_args
        self.assertEqual(args[0], ["sh", "/tmp/a b/actualizar.sh"])
        self.assertTrue(kw["start_new_session"])

    def test_lanzar_falla_devuelve_false(self):
        with mock.patch("subprocess.Popen", side_effect=OSError("no hay sh")):
            self.assertFalse(al.lanzar("x.sh"))


class PruebaInstalarLinux(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tar = os.path.join(self.tmp, "p.tar.gz")

    def _llamar(self, lanzado, relanzar=None):
        with mock.patch("actualizar_linux.lanzar", return_value=lanzado) as lz, \
                mock.patch.object(servidor, "anotar"), mock.patch.object(servidor, "_agente_local", return_value=None), \
                mock.patch.object(servidor.threading, "Timer") as timer:
            try:
                r = servidor._instalar_linux(self.tar, "ab" * 32, "9.9.9", relanzar)
            except RuntimeError as e:
                r = e
            return r, lz, timer

    def test_lanza_y_programa_salida(self):
        r, lz, timer = self._llamar(True)
        self.assertEqual(r[0], 0)
        lz.assert_called_once()
        self.assertTrue(lz.call_args[0][0].endswith("actualizar.sh"))
        timer.return_value.start.assert_called_once()

    def test_si_no_lanza_no_sale(self):
        r, lz, timer = self._llamar(False)
        self.assertIsInstance(r, RuntimeError)
        timer.assert_not_called()

    def test_destino_prefiere_copia_fija(self):
        with mock.patch("os.path.isdir", return_value=True):
            self.assertEqual(servidor._destino_linux(), al.CASA_APP)
        with mock.patch("os.path.isdir", return_value=False):
            self.assertEqual(servidor._destino_linux(), servidor.RAIZ)

    def test_script_apunta_al_destino(self):
        with mock.patch.object(servidor, "_destino_linux", return_value="/x/Mis cosas/BlockDeck"):
            self._llamar(True, relanzar=["--agente"])
        with open(os.path.join(self.tmp, "actualizar.sh"), encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("destino='/x/Mis cosas/BlockDeck'", txt)


class PruebaBuscar(unittest.TestCase):
    def _buscar(self, assets):
        rel = {"tag_name": "v9.9.9", "body": "", "html_url": f"https://github.com/{servidor.REPO}/releases/tag/v9.9.9",
               "assets": [{"name": n, "browser_download_url": f"https://github.com/{servidor.REPO}/releases/download/v9.9.9/{n}"}
                          for n in assets]}
        with mock.patch.object(servidor, "SISTEMA", "linux"), mock.patch.object(servidor.sys, "frozen", True, create=True), \
                mock.patch.object(servidor, "_github", return_value=rel), \
                mock.patch("actualizar_linux.nombre_paquete", return_value="BlockDeck-linux-x86_64.tar.gz"):
            return servidor.buscar_actualizacion(forzar=True)

    def test_buscar_sin_asset_linux_no_ofrece(self):
        info = self._buscar(["BlockDeck-windows.zip", "BlockDeck-firmas.json"])
        self.assertTrue(info["hay"])
        self.assertFalse(info["puede_instalar"])
        info = self._buscar(["BlockDeck-linux-x86_64.tar.gz"])          # sin firmar: como si no estuviera
        self.assertFalse(info["hay"] or info["puede_instalar"])

    def test_buscar_con_asset_linux_ofrece(self):
        info = self._buscar(["BlockDeck-linux-x86_64.tar.gz", "BlockDeck-firmas.json"])
        self.assertTrue(info["puede_instalar"])


if __name__ == "__main__":
    unittest.main()
