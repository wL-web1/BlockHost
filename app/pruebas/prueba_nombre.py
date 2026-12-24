"""BlockDeck antes se llamaba BlockHost: quien ya lo tenia sigue con sus datos, sus temas, sus accesos y sus actualizaciones."""
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [APP, os.path.join(APP, "..", "build")]
import empaquetar  # noqa: E402
import gustos  # noqa: E402
import nucleo  # noqa: E402
import actualizar  # noqa: E402
import desinstalar  # noqa: E402
import bedrock_puertos  # noqa: E402
import instalar_agente  # noqa: E402
import router  # noqa: E402


def poner(*partes, texto="x"):
    ruta = os.path.join(*partes)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)
    return ruta


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name


class PruebaCarpeta(Base):
    def cual(self):
        return os.path.basename(nucleo.la_que_hay(self.d))

    def test_pc_nueva(self):
        self.assertEqual(self.cual(), "BlockDeck")

    def test_quien_ya_lo_tenia_sigue_con_su_carpeta(self):
        poner(self.d, "BlockHost", "config.json")
        self.assertEqual(self.cual(), "BlockHost")
        self.assertEqual(os.listdir(self.d), ["BlockHost"])          # no se mueve ni se copia nada

    def test_una_blockdeck_vacia_no_tapa_los_datos(self):
        poner(self.d, "BlockHost", "config.json")
        os.mkdir(os.path.join(self.d, "BlockDeck"))
        self.assertEqual(self.cual(), "BlockHost")

    def test_abrir_una_version_vieja_no_cambia_de_carpeta(self):
        poner(self.d, "BlockDeck", "config.json")
        poner(self.d, "BlockHost", "config.json")
        self.assertEqual(self.cual(), "BlockDeck")

    def arrancar(self):
        """nucleo recien abierto, con esta carpeta como la de los datos -> DATOS."""
        self.datos = os.path.join(self.d, "datos")          # en Linux nunca es la carpeta personal misma
        os.makedirs(self.datos, exist_ok=True)
        entorno = {**os.environ, "LOCALAPPDATA": self.datos, "XDG_CONFIG_HOME": self.datos, "HOME": self.d, "USERPROFILE": self.d, "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, "-B", "-c", "import nucleo; print(nucleo.DATOS); print(nucleo.CONFIG.get('host')); print(nucleo.COPIAS_PC)"],
                           cwd=APP, env=entorno, capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.splitlines()

    @unittest.skipIf(sys.platform == "darwin", "la carpeta de datos es otra")
    def test_al_abrir_lee_la_configuracion_de_antes(self):
        ruta = poner(self.d, "datos", "BlockHost", "config.json", texto='{"host": "192.168.1.9"}')
        os.makedirs(os.path.join(self.d, "Documents", "BlockHost respaldos"))
        datos, host, copias = self.arrancar()
        self.assertEqual((datos, host, os.path.basename(copias)), (os.path.dirname(ruta), "192.168.1.9", "BlockHost respaldos"))
        self.assertFalse(os.path.exists(os.path.join(self.datos, "BlockDeck")))

    @unittest.skipIf(sys.platform == "darwin", "la carpeta de datos es otra")
    def test_al_abrir_por_primera_vez(self):
        datos, _, copias = self.arrancar()
        self.assertEqual((os.path.basename(datos), os.path.basename(copias)), ("BlockDeck", "BlockDeck respaldos"))


class PruebaTemas(unittest.TestCase):
    def test_los_temas_de_antes_y_los_nuevos(self):
        for clave in ("blockhost", "blockdeck"):
            gustos.revisar({clave: "tema", "version": 2, "nombre": "Uno"})
        with self.assertRaises(ValueError):
            gustos.revisar({"version": 2, "nombre": "Uno"})


class PruebaPaquete(Base):
    def armar(self, paquete, exe):
        carpeta = os.path.join(self.d, "BlockDeck")
        poner(carpeta, "app", exe)
        if exe.endswith(".exe"):
            empaquetar.poner_nombre_de_antes(os.path.join(carpeta, "app"))
        with mock.patch.object(empaquetar, "SALIDA", self.d):
            return empaquetar.armar_paquetes(carpeta, paquete)

    def test_zip_con_los_dos_nombres(self):
        ruta = self.armar("BlockDeck-windows.zip", "BlockDeck.exe")
        self.assertEqual(os.path.basename(ruta), "BlockDeck-windows.zip")
        self.assertTrue(os.path.isfile(os.path.join(self.d, "BlockHost-windows.zip.sha256")))
        for nombre in ("BlockDeck-windows.zip", "BlockHost-windows.zip"):
            with zipfile.ZipFile(os.path.join(self.d, nombre)) as z:          # la 1.6 busca */app/BlockHost.exe
                self.assertEqual(sorted(z.namelist()), ["BlockDeck/app/BlockDeck.exe", "BlockDeck/app/BlockHost.exe"])

    def test_tar_con_los_dos_nombres(self):
        self.armar("BlockDeck-linux-x86_64.tar.gz", "BlockDeck")
        for nombre in ("BlockDeck", "BlockHost"):
            with tarfile.open(os.path.join(self.d, nombre + "-linux-x86_64.tar.gz")) as tar:
                self.assertIn(nombre + "/app/BlockDeck", tar.getnames())

    @unittest.skipIf(os.name == "nt", "en Windows es una copia")
    def test_en_linux_el_nombre_de_antes_abre_el_mismo(self):
        poner(self.d, "app", "BlockDeck")
        empaquetar.poner_nombre_de_antes(os.path.join(self.d, "app"))
        self.assertEqual(os.path.realpath(os.path.join(self.d, "app", "BlockHost")), os.path.realpath(os.path.join(self.d, "app", "BlockDeck")))


class PruebaActualizar(Base):
    def preparar(self, corriendo):
        ruta = os.path.join(self.d, "x.zip")
        with zipfile.ZipFile(ruta, "w") as z:
            for n in actualizar.EXES:
                z.writestr("BlockDeck/app/" + n, b"exe")
        with mock.patch.object(sys, "executable", os.path.join(self.d, corriendo)), mock.patch.object(actualizar, "_agente_local", return_value=None), \
                mock.patch.object(actualizar, "BASE", self.d), open(actualizar._preparar_windows({"ruta": ruta}, None, []), encoding="utf-8-sig") as f:
            return f.read()

    def test_se_vuelve_a_abrir_con_el_nombre_que_ya_usaba(self):
        """El permiso del firewall y los accesos directos son de ese archivo."""
        for corriendo, abre in (("BlockHost.exe", "BlockHost.exe"), ("BlockDeck.exe", "BlockDeck.exe"), ("python.exe", "BlockDeck.exe")):
            texto = self.preparar(corriendo)
            self.assertTrue(texto.split("Start-Process -FilePath ")[-1].startswith(f"'{os.path.join(self.d, abre)}'"), abre)

    def test_cierra_los_dos_nombres(self):
        texto = self.preparar("BlockDeck.exe")
        self.assertEqual(texto.count("""-Filter "Name='BlockDeck.exe' or Name='BlockHost.exe'\""""), 2)
        for n in actualizar.EXES:
            self.assertEqual(texto.count(f"$_.ExecutablePath -eq '{os.path.join(self.d, n)}'"), 2)

    def test_acepta_el_repositorio_con_el_nombre_nuevo(self):
        self.assertEqual(actualizar.REPOS, (nucleo.REPO, "wL-web1/BlockDeck"))


class PruebaReconocer(unittest.TestCase):
    def test_los_programas_abiertos_de_antes(self):
        import psutil
        yo = dict(os.environ)          # la carpeta personal de ahora; en Linux, la del proceso es la de cuando empezo
        def falso(nombre):
            return mock.Mock(pid=-1, info={"name": nombre}, environ=lambda: yo)
        lista = [falso(n) for n in ("BlockHost.exe", "BlockDeck.exe", "BlockDeck", "BlockHost", "BlockDeck-instalar.exe")]
        with mock.patch.object(psutil, "process_iter", return_value=lista):
            self.assertEqual(desinstalar.procesos(), lista[:4])

    def test_el_agente_con_los_dos_nombres(self):
        for n in ("BlockDeck", "BlockHost"):
            self.assertTrue(instalar_agente.es_ejecutable("/no/existe/app/" + n))

    def test_el_puerto_que_abrio_blockhost_se_cierra(self):
        for n in ("blockhost", "blockdeck"):
            correr = mock.Mock(return_value=(0, ""))
            bedrock_puertos._ufw_java("cerrar", "25565", f"25565/tcp  allow  anywhere  # {n}", correr)
            correr.assert_called_once_with("ufw", "delete", "allow", "25565/tcp")

    def test_la_entrada_que_abrio_blockhost_es_de_esta_pc(self):
        r = mock.Mock(mi_ip="192.168.1.41")
        for n, es in (("BlockHost", True), ("BlockDeck", True), ("Xbox", False)):
            with mock.patch.object(router, "_contesta", return_value=False):
                self.assertEqual(router._de_antes(r, {"ip": "192.168.1.40", "dentro": 25565, "nombre": n}, {"abierto": True, "pc": "192.168.1.40"}), es)


if __name__ == "__main__":
    unittest.main()
