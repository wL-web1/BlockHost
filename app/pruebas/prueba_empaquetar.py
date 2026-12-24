import hashlib, importlib.util, os, re, sys, tarfile, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extraer_textos  # noqa: E402

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_spec = importlib.util.spec_from_file_location("empaquetar", os.path.join(RAIZ, "build", "empaquetar.py"))
empaquetar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(empaquetar)


def carpeta_falsa(base):
    raiz = os.path.join(base, "BlockDeck")
    os.makedirs(os.path.join(raiz, "app", "web"))
    os.makedirs(os.path.join(raiz, "minipc"))
    for ruta in ("app/BlockDeck", "app/web/index.html", "minipc/x.py", "LEEME.txt", "LICENSE"):
        with open(os.path.join(raiz, ruta), "w") as f:
            f.write("x")
    os.chmod(os.path.join(raiz, "app", "BlockDeck"), 0o644)
    return raiz


class PruebaEmpaquetar(unittest.TestCase):
    def test_etiqueta_igual_a_version(self):
        v = empaquetar.version()
        self.assertIsNone(empaquetar.revisar_etiqueta("v" + v))
        self.assertIsNone(empaquetar.revisar_etiqueta("refs/tags/v" + v))
        error = empaquetar.revisar_etiqueta("v99.0.0")
        self.assertIn("99.0.0", error)
        self.assertIn(v, error)
        self.assertIsNotNone(empaquetar.revisar_etiqueta(""))
        self.assertIsNotNone(empaquetar.revisar_etiqueta(v))           # sin la v delante no es una etiqueta de version

    def test_necesita_cryptography(self):
        self.assertIn("cryptography", empaquetar.NECESITA)          # sin ella el agente no puede emparejar

    def test_flujo_de_publicacion(self):
        with open(os.path.join(RAIZ, ".github", "workflows", "publicar.yml"), encoding="utf-8") as f:
            flujo = f.read()
        self.assertNotIn("branches:", flujo)                          # solo etiquetas v* (y a mano)
        self.assertIn("empaquetar.py --revisar-etiqueta", flujo)
        self.assertEqual(flujo.count("gh release create"), 1)
        self.assertNotIn("gh release upload", flujo.split("gh release create")[0])
        crear = [l for l in flujo.splitlines() if "gh release create" in l][0]
        self.assertIn("paquetes/*", crear)                            # se crea ya con los archivos
        self.assertNotIn("--clobber", flujo)                          # un Release que ya existe (quiza firmado) no se pisa
        self.assertIn("concurrency:", flujo)
        self.assertNotRegex(flujo, r"run:.*\$\{\{ *github\.ref_name")          # la etiqueta pasa por env, nunca dentro del comando

    def test_instalador_de_windows(self):
        """Aqui no hay Inno Setup: lo arma y lo prueba publicar.yml. Esto cuida lo que no se puede romper sin darse cuenta."""
        with open(os.path.join(RAIZ, "build", "instalador.iss"), "rb") as f:
            crudo = f.read()
        self.assertTrue(crudo.startswith(b"\xef\xbb\xbf"))          # sin la marca, Inno Setup rompe los acentos
        texto = crudo.decode("utf-8-sig")
        self.assertIn("PrivilegesRequired=lowest", texto)          # sin permiso de administrador
        self.assertRegex(texto, r"DefaultDirName=\{localappdata\}\\Programs\\BlockDeck\s")          # nunca donde estan los datos
        self.assertIn("OutputBaseFilename=" + empaquetar.INSTALADOR[:-4], texto)
        borra = re.findall(r'^Type: \w+; Name: "(.+?)"', texto, re.M)
        accesos = [r for r in borra if not r.startswith("{app}\\")]
        self.assertEqual(len(borra), 8)
        self.assertEqual(accesos, ["{userprograms}\\BlockHost.lnk", "{userdesktop}\\BlockHost.lnk"])          # solo del programa: los mundos los ve desinstalar.py
        for orden in ("--soltar", "--estrenar", "--desinstalar", "--silencio", "--mundos borrar"):
            self.assertIn(orden, texto)
        idiomas = set(re.findall(r'^Name: "(\w\w)"; MessagesFile:', texto, re.M))
        self.assertTrue({"es", "en", "pt"} <= idiomas <= set(extraer_textos.lista()), idiomas)
        for mensaje in ("Soltar", "ConfirmUninstall"):
            self.assertEqual(set(re.findall(rf"^(\w\w)\.{mensaje}=", texto, re.M)), idiomas)

    def test_la_descarga_trae_el_instalador_probado(self):
        with open(os.path.join(RAIZ, ".github", "workflows", "publicar.yml"), encoding="utf-8") as f:
            flujo = f.read()
        pasos = [flujo.index(p) for p in ("run: python build/empaquetar.py\n", "empaquetar.py --instalador", "probar_instalador.py --en-esta-pc", "build/salida/*.exe")]
        self.assertEqual(pasos, sorted(pasos))

    def test_scripts_de_linux(self):
        with tempfile.TemporaryDirectory() as t:
            raiz = carpeta_falsa(t)
            empaquetar.copiar_scripts_linux(raiz)
            for nombre in empaquetar.SCRIPTS_LINUX:
                with open(os.path.join(raiz, nombre), "rb") as f:
                    texto = f.read()
                self.assertTrue(texto.startswith(b"#!/bin/sh\n"))
                self.assertNotIn(b"\r", texto)
                self.assertIn(b"--" + nombre[:-3].encode() + b' "$@"', texto)
            destino = os.path.join(t, "x.tar.gz")
            empaquetar.armar_tar(raiz, destino)
            with tarfile.open(destino) as tar:
                self.assertEqual(tar.getmember("BlockDeck/instalar.sh").mode & 0o777, 0o755)

    def test_nombres(self):
        n = empaquetar.nombre_paquete
        self.assertEqual(n("windows", "AMD64"), "BlockDeck-windows.zip")
        self.assertEqual(n("linux", "x86_64"), "BlockDeck-linux-x86_64.tar.gz")
        self.assertEqual(n("linux", "aarch64"), "BlockDeck-linux-arm64.tar.gz")
        self.assertEqual(n("linux", "arm64"), "BlockDeck-linux-arm64.tar.gz")
        with self.assertRaises(ValueError):
            n("linux", "riscv64")

    def test_tar_tiene_estructura(self):
        with tempfile.TemporaryDirectory() as t:
            raiz = carpeta_falsa(t)
            destino = os.path.join(t, "BlockDeck-linux-x86_64.tar.gz")
            empaquetar.armar_tar(raiz, destino)
            with tarfile.open(destino) as tar:
                miembros = {m.name: m for m in tar.getmembers()}
            self.assertTrue(all(n == "BlockDeck" or n.startswith("BlockDeck/") for n in miembros))
            self.assertIn("BlockDeck/app/web/index.html", miembros)
            self.assertIn("BlockDeck/LICENSE", miembros)
            self.assertEqual(miembros["BlockDeck/app/BlockDeck"].mode & 0o777, 0o755)

    def test_sha256_formato(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = os.path.join(t, "paquete.tar.gz")
            with open(ruta, "wb") as f:
                f.write(b"hola")
            empaquetar.escribir_sha256(ruta)
            with open(ruta + ".sha256", encoding="utf-8") as f:
                texto = f.read()
            self.assertRegex(texto, r"^[0-9a-f]{64}  paquete\.tar\.gz\n$")
            self.assertEqual(texto[:64], hashlib.sha256(b"hola").hexdigest())


if __name__ == "__main__":
    unittest.main()
