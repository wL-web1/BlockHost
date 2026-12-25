"""java_propio.py: el Java que BlockDeck baja en Windows. Se sabe si esta entero, y uno a medias nunca reemplaza al que funciona.
Sin internet: las listas y los archivos son de mentira.

    python -B -m unittest minipc/pruebas/prueba_java_propio.py
"""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import java_propio as J  # noqa: E402
import perfil  # noqa: E402

ARCHIVOS = {"bin/java.exe": b"soy java", "lib/modules": b"x" * 5000, "release": b"JAVA_VERSION=21"}


def sha1(b):
    return hashlib.sha1(b).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.pedidos, self.archivos, self.falla = [], dict(ARCHIVOS), None
        self.version = 21          # lo que contesta `java -version`
        for quien, que, valor in ((J.perfil, "comun", lambda *a: self.casa), (J.internet, "leer", self.leer), (J.internet, "bajar", self.leer), (J, "version_de", lambda ruta: self.version if os.path.isfile(ruta) else 0),
                                  (J, "en_uso", lambda n: self.usando), (J, "PAUSA_S", 0), (J, "WINDOWS", True)):
            p = mock.patch.object(quien, que, valor)
            p.start()
            self.addCleanup(p.stop)
        self.usando = False

    def leer(self, url, **k):
        self.pedidos.append(url)
        if self.falla:
            raise self.falla
        if url == J.MOJANG:
            nombres = {"java-runtime-delta": "21.0.7", "jre-legacy": "8u51"}
            return json.dumps({p: {c: [{"version": {"name": v}, "manifest": {"url": "https://piston-meta.mojang.com/m", "sha1": sha1(self.lista())}}] for c, v in nombres.items()}
                               for p in ("windows-x64", "windows-arm64")}).encode()
        if url.endswith("/m"):
            return self.lista()
        if "api.adoptium" in url:
            return json.dumps([{"binary": {"package": {"link": "https://github.com/adoptium/t.zip", "checksum": hashlib.sha256(self.zip()).hexdigest()}}, "version": {"semver": "8.0.514"}}]).encode()
        if url.endswith(".zip"):
            return self.zip()
        return self.archivos[url.split("mojang.com/", 1)[1]]

    def lista(self):
        archivos = {r: {"type": "file", "downloads": {"raw": {"url": "https://piston-data.mojang.com/" + r, "sha1": sha1(b), "size": len(b)}}} for r, b in ARCHIVOS.items()}
        return json.dumps({"files": {"bin": {"type": "directory"}, **archivos}}).encode()

    def zip(self, arriba="jdk8u514-jre/"):
        s = io.BytesIO()
        with zipfile.ZipFile(s, "w") as z:
            for r, b in ARCHIVOS.items():
                z.writestr(zipfile.ZipInfo(arriba + r), b)
        return s.getvalue()

    def ruta(self, *partes):
        return os.path.join(self.casa, "java", *partes)

    def poner(self, ruta, datos=b""):
        os.makedirs(os.path.dirname(self.ruta(ruta)), exist_ok=True)
        with open(self.ruta(ruta), "wb") as f:
            f.write(datos)

    def hay(self):
        return sorted(os.listdir(self.ruta())) if os.path.isdir(self.ruta()) else []


class Instalar(Base):
    def test_lo_baja_lo_prueba_y_deja_su_ficha(self):
        self.assertEqual(J.asegurar(21), J.ruta(21))
        self.assertEqual(self.hay(), ["21"])
        with open(self.ruta("21", ".blockhost.json"), encoding="utf-8") as f:
            ficha = json.load(f)
        self.assertEqual((ficha["java"], ficha["de"], ficha["version"]), (21, "mojang", "21.0.7"))
        self.assertEqual(ficha["archivos"]["lib/modules"], [5000, hashlib.sha256(ARCHIVOS["lib/modules"]).hexdigest()])
        self.assertIsNone(J.revisar(21, a_fondo=True))

    def test_si_ya_esta_bien_no_baja_nada(self):
        J.asegurar(21)
        self.pedidos.clear()
        J.asegurar(21)
        self.assertEqual(self.pedidos, [])

    def test_java_8_es_el_de_adoptium_que_esta_al_dia(self):
        self.version = 8
        J.asegurar(8)
        self.assertFalse([u for u in self.pedidos if "mojang" in u])
        self.assertTrue(os.path.isfile(self.ruta("8", "bin", "java.exe")))          # sin la carpeta de arriba del .zip
        self.assertEqual(J.revisar(8, a_fondo=True), None)

    def test_java_16_es_el_17(self):
        self.version = 17
        self.assertEqual((J.numero(16), J.numero(21)), (17, 21))
        with mock.patch.object(J, "_de_mojang", side_effect=RuntimeError("no lo tiene")):
            self.assertEqual(J.asegurar(16), J.ruta(17))

    def test_si_mojang_no_lo_tiene_se_usa_adoptium(self):
        self.version = 23
        J.asegurar(23)
        self.assertTrue(os.path.isfile(J.ruta(23)))

    def test_un_archivo_que_no_coincide_no_se_instala_y_el_de_antes_sigue(self):
        self.poner("21/bin/java.exe", b"el de antes")
        self.archivos["lib/modules"] = b"otra cosa"
        with mock.patch.object(J, "_de_adoptium", side_effect=RuntimeError("tampoco")), self.assertRaises(J.NoSePudo):
            J.instalar(21)
        with open(self.ruta("21", "bin", "java.exe"), "rb") as f:
            self.assertEqual(f.read(), b"el de antes")
        self.assertEqual(self.hay(), ["21"])

    def test_un_zip_o_una_lista_que_se_salen_de_su_carpeta(self):
        self.version = 8
        with mock.patch.object(self, "zip", lambda: Base.zip(self, "jdk/../../../")), self.assertRaises(J.NoSePudo):
            J.instalar(8)
        with mock.patch.object(self, "lista", lambda: json.dumps({"files": {"../../fuera.txt": {"type": "file", "downloads": {"raw": {"url": "https://x.mojang.com/release", "sha1": sha1(ARCHIVOS["release"])}}}}}).encode()), \
                mock.patch.object(J, "_de_adoptium", side_effect=RuntimeError()), self.assertRaises(J.NoSePudo):
            J.instalar(21)
        self.assertEqual(sorted(os.listdir(self.casa)), ["java", "java.lock"])

    def test_uno_que_no_arranca_no_reemplaza_al_de_antes(self):
        self.poner("21/bin/java.exe", b"el de antes")
        self.version = 0
        with self.assertRaises(J.NoSePudo):
            J.instalar(21)
        with open(J.ruta(21), "rb") as f:
            self.assertEqual(f.read(), b"el de antes")

    def test_con_un_servidor_usandolo_no_se_toca(self):
        self.poner("21/bin/java.exe", b"en uso")
        self.usando = True
        with self.assertRaisesRegex(J.NoSePudo, "Apaga"):
            J.instalar(21)
        self.assertEqual(self.pedidos, [])

    def test_sin_internet_lo_dice(self):
        self.falla = J.internet.SinInternet("No hay internet. Revísalo y prueba otra vez.")
        with self.assertRaisesRegex(J.NoSePudo, "No hay internet"):
            J.instalar(21)
        self.assertEqual(self.hay(), [])

    def test_un_corte_de_luz_a_mitad_del_cambio(self):
        """Ya se habia apartado el de antes y el nuevo no llego a su sitio."""
        J.asegurar(21)
        os.rename(self.ruta("21"), self.ruta("21.viejo"))
        self.pedidos.clear()
        J.asegurar(21)
        self.assertEqual((self.pedidos, self.hay()), ([], ["21"]))


class Revisar(Base):
    def setUp(self):
        super().setUp()
        J.asegurar(21)

    def test_que_le_pasa(self):
        self.assertIsNone(J.revisar(21))
        self.assertEqual(J.revisar(17), "falta")
        self.poner("21/lib/modules", b"corto")
        self.assertEqual(J.revisar(21), "danado")
        os.remove(self.ruta("21", "lib", "modules"))
        self.assertEqual(J.revisar(21), "danado")

    def test_del_mismo_tamano_pero_cambiado_solo_se_ve_a_fondo(self):
        self.poner("21/lib/modules", b"y" * 5000)
        self.assertEqual((J.revisar(21), J.revisar(21, a_fondo=True)), (None, "danado"))

    def test_que_no_arranque_o_sea_otro(self):
        for v in (0, 17):
            self.version = v
            self.assertEqual(J.revisar(21), "danado")

    def test_uno_de_un_blockhost_de_antes_sin_ficha_vale_si_arranca(self):
        os.remove(self.ruta("21", ".blockhost.json"))
        self.assertIsNone(J.revisar(21))
        self.assertEqual(J.revisar(21, a_fondo=True), "danado")          # al repararlo se baja otra vez: no hay con que compararlo

    def test_una_ficha_rota_no_estorba(self):
        for texto in (b"{", b"[]", b'{"archivos": 3}', b'{"archivos": {"../../x": [1, "a"]}}'):
            self.poner("21/.blockhost.json", texto)
            self.assertIn(J.revisar(21), (None, "danado"))

    def test_reparar(self):
        self.assertFalse(J.reparar(21))
        self.poner("21/lib/modules", b"y" * 5000)
        self.assertTrue(J.reparar(21))
        self.assertIsNone(J.revisar(21, a_fondo=True))


class Limpiar(Base):
    def test_solo_quita_lo_que_ningun_servidor_usa(self):
        uno, dos = (perfil.Perfil(i, "", os.path.join(self.casa, i), "x") for i in ("uno", "dos"))
        for p, archivo, n in ((uno, "arranque.json", 21), (dos, "arranque.json.reemplazado", 17)):
            os.makedirs(p.datos)
            with open(os.path.join(p.datos, archivo), "w") as f:
                json.dump({"java": J.ruta(n), "args": []}, f)
        for n in ("8", "17", "21", "21.nuevo", "17.viejo", "8.parcial", "mis cosas"):
            self.poner(n + "/bin/java.exe")
        with mock.patch.object(J.perfil, "todos", return_value=[uno, dos]):
            J.limpiar()
        self.assertEqual(self.hay(), ["17", "21", "mis cosas"])

    def test_en_linux_no_borra_nada(self):
        """Ahi quien usa cada Java lo dicen los servicios, no un arranque.json: pareceria que no lo usa nadie."""
        self.poner("21/bin/java")
        with mock.patch.object(J, "WINDOWS", False), mock.patch.object(J.perfil, "todos", return_value=[]):
            J.limpiar()
        self.assertEqual(self.hay(), ["21"])

    def test_si_un_arranque_no_se_entiende_no_borra_nada(self):
        uno = perfil.Perfil("uno", "", os.path.join(self.casa, "uno"), "x")
        os.makedirs(uno.datos)
        with open(os.path.join(uno.datos, "arranque.json"), "w") as f:
            f.write("{roto")
        self.poner("8/bin/java.exe")
        with mock.patch.object(J.perfil, "todos", return_value=[uno]):
            J.limpiar()
        self.assertEqual(self.hay(), ["8"])


class DeQuien(Base):
    def test_solo_el_que_bajo_blockhost(self):
        self.assertEqual(J.de_blockhost(J.ruta(21)), 21)
        self.assertEqual(J.de_blockhost(J.ruta(21).upper() if os.name == "nt" else J.ruta(21)), 21)
        for otro in ("C:/Program Files/Java/21/bin/java.exe", os.path.join(self.casa, "java", "21", "java.exe"), os.path.join(self.casa, "java", "x", "bin", "java.exe"), "", None):
            self.assertIsNone(J.de_blockhost(otro))


class Rutas(Base):
    def test_muchos_a_la_vez_en_carpetas_que_se_estan_creando(self):
        """Con descargas en paralelo, preguntarle al disco por una carpeta a medio crear daba por mala una ruta buena."""
        from concurrent.futures import ThreadPoolExecutor
        for vuelta in range(15):
            base = os.path.join(self.casa, "java", f"{vuelta}.nuevo")
            os.makedirs(base)
            with ThreadPoolExecutor(12) as ex:
                list(ex.map(lambda i, base=base: J._escribir(base, f"conf/management/{i % 3}/{i}.txt", b"x"), range(60)))

    def test_las_que_se_salen(self):
        for mala in ("../x", "bin/../../x", "/x", *(("C:/x", "..\\x") if os.name == "nt" else ("../y",)), "", "."):          # en Linux "C:" es una carpeta como cualquiera
            self.assertIsNone(J._dentro(self.casa, mala), mala)
        self.assertTrue(J._dentro(self.casa, "bin/java.exe"))


class VersionDe(unittest.TestCase):
    def test_como_lo_dice_cada_java(self):
        for dicho, n in (('openjdk version "21.0.7" 2025-04-15', 21), ('java version "1.8.0_514"', 8), ('openjdk version "25" 2025-09-16', 25), ("nada", 0)):
            with mock.patch.object(J.subprocess, "run", return_value=mock.Mock(stdout="", stderr=dicho)):
                self.assertEqual(J.version_de("java"), n)
        with mock.patch.object(J.subprocess, "run", side_effect=OSError()):
            self.assertEqual(J.version_de("java"), 0)


if __name__ == "__main__":
    unittest.main()
