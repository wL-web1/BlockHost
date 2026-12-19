import hashlib, importlib.util, os, re, tarfile, tempfile, unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_spec = importlib.util.spec_from_file_location("empaquetar", os.path.join(RAIZ, "build", "empaquetar.py"))
empaquetar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(empaquetar)


def carpeta_falsa(base):
    raiz = os.path.join(base, "BlockHost")
    os.makedirs(os.path.join(raiz, "app", "web"))
    os.makedirs(os.path.join(raiz, "minipc"))
    for ruta in ("app/BlockHost", "app/web/index.html", "minipc/x.py", "LEEME.txt", "LICENSE"):
        with open(os.path.join(raiz, ruta), "w") as f:
            f.write("x")
    os.chmod(os.path.join(raiz, "app", "BlockHost"), 0o644)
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

    def test_nombres(self):
        n = empaquetar.nombre_paquete
        self.assertEqual(n("windows", "AMD64"), "BlockHost-windows.zip")
        self.assertEqual(n("linux", "x86_64"), "BlockHost-linux-x86_64.tar.gz")
        self.assertEqual(n("linux", "aarch64"), "BlockHost-linux-arm64.tar.gz")
        self.assertEqual(n("linux", "arm64"), "BlockHost-linux-arm64.tar.gz")
        with self.assertRaises(ValueError):
            n("linux", "riscv64")

    def test_tar_tiene_estructura(self):
        with tempfile.TemporaryDirectory() as t:
            raiz = carpeta_falsa(t)
            destino = os.path.join(t, "BlockHost-linux-x86_64.tar.gz")
            empaquetar.armar_tar(raiz, destino)
            with tarfile.open(destino) as tar:
                miembros = {m.name: m for m in tar.getmembers()}
            self.assertTrue(all(n == "BlockHost" or n.startswith("BlockHost/") for n in miembros))
            self.assertIn("BlockHost/app/web/index.html", miembros)
            self.assertIn("BlockHost/LICENSE", miembros)
            self.assertEqual(miembros["BlockHost/app/BlockHost"].mode & 0o777, 0o755)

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
