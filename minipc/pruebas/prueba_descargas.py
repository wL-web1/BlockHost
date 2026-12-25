"""Ningun tipo de servidor instala un archivo que no coincide con la huella que publica su pagina oficial."""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
with mock.patch.object(sys, "argv", ["instalar_servidor.py", "--windows", "opciones.json"]):      # al importarse mira para quien es
    import instalar_servidor as I  # noqa: E402

BUENO, MALO = b"PK el archivo de verdad", b"PK otro archivo"
SHA1, SHA256, MD5 = (hashlib.new(n, BUENO).hexdigest() for n in ("sha1", "sha256", "md5"))
MOJANG = json.dumps({"downloads": {"server": {"url": "https://piston-data.mojang.com/server.jar", "sha1": SHA1}}}).encode()
INFO = {"url": "https://piston-meta.mojang.com/v.json", "sha1": hashlib.sha1(MOJANG).hexdigest()}


def internet(datos, sin_huella=False):
    """Un internet de mentira: las listas contestan bien y todos los .jar traen `datos`."""
    paginas = [
        (INFO["url"], MOJANG),
        ("fill.papermc.io", [{"id": 7, "channel": "STABLE", "downloads": {"server:default": {"url": "https://x/p.jar", "checksums": {"sha256": SHA256}}}}]),
        ("purpur/1.21.4/latest", {"build": "9", "result": "SUCCESS", "md5": None if sin_huella else MD5}),
        ("fabricmc.net/v2/versions/loader/1.21.4", [{"loader": {"version": "0.16.10", "stable": True}}]),
        ("fabricmc.net/v2/versions/installer", [{"version": "1.1.2", "stable": True}]),
        ("quiltmc.org/v3/versions/loader", [{"loader": {"version": "0.27.1"}}]),
        ("quiltmc.org/v3/versions/installer", [{"url": "https://maven.quiltmc.org/q.jar", "hashes": {} if sin_huella else {"sha256": SHA256}}]),
        ("promotions_slim", {"promos": {"1.21.4-latest": "54.0.1"}}),
        ("api/maven/versions", {"versions": ["21.4.10"]}),
        (".jar.sha256", SHA256.encode()), (".jar.sha1", SHA1.encode()),
    ]

    def abrir(req, timeout):
        url = req.full_url
        for trozo, r in paginas:
            if trozo in url:
                return io.BytesIO(r if isinstance(r, bytes) else json.dumps(r).encode())
        return io.BytesIO(datos)
    return abrir


TIPOS = {
    "vanilla": lambda: I.descargar_vanilla("1.21.4", INFO),
    "paper": lambda: I.descargar_paper("1.21.4", ""),
    "purpur": lambda: I.descargar_purpur("1.21.4", ""),
    "fabric": lambda: I.descargar_fabric("1.21.4", "", INFO, "java"),
    "quilt": lambda: I.descargar_quilt("1.21.4", "", "java"),
    "forge": lambda: I.descargar_forge("forge", "1.21.4", "", "java"),
    "neoforge": lambda: I.descargar_forge("neoforge", "1.21.4", "", "java"),
}


class PruebaDescargas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ordenes = []

        def correr(cmd, **kw):
            self.ordenes.append(cmd)
            for n in ("fabric-server-launch.jar", "quilt-server-launch.jar", "forge-1.21.4-54.0.1.jar"):
                open(os.path.join(self.tmp, n), "wb").close()
            return 0, ""
        for nombre, valor in (("DIR", self.tmp), ("NOVA", self.tmp), ("LOG", os.path.join(self.tmp, "i.log")),
                              ("ESTADO", os.path.join(self.tmp, "e.json")), ("PW", None), ("correr", correr)):
            p = mock.patch.object(I, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def _error(self):
        with open(I.ESTADO, encoding="utf-8") as f:
            return json.load(f)["error"]

    def test_estan_los_siete_tipos(self):
        self.assertEqual(set(TIPOS), set(I.NOMBRES))

    def test_con_la_huella_buena_se_instala(self):
        for tipo, f in TIPOS.items():
            with self.subTest(tipo), mock.patch.object(I.internet, "_abrir_una", internet(BUENO)):
                self.assertTrue(f()[0])

    def test_con_la_huella_mala_no_se_instala_ni_se_ejecuta_nada(self):
        for tipo, f in TIPOS.items():
            with self.subTest(tipo), mock.patch.object(I.internet, "_abrir_una", internet(MALO)):
                self.ordenes.clear()
                with self.assertRaises(SystemExit):
                    f()
                self.assertIn("no coincide", self._error())
                self.assertEqual(self.ordenes, [])
                self.assertEqual([x for x in os.listdir(self.tmp) if x.endswith((".jar", ".parcial"))], [])

    def test_si_la_pagina_no_da_huella_no_se_instala(self):
        for tipo in ("purpur", "quilt"):
            with self.subTest(tipo), mock.patch.object(I.internet, "_abrir_una", internet(BUENO, sin_huella=True)):
                with self.assertRaises(SystemExit):
                    TIPOS[tipo]()
                self.assertEqual(self.ordenes, [])



class PruebaTope(unittest.TestCase):
    def test_un_mod_no_se_baja_sin_limite(self):
        import extras
        import modpack
        datos = b"PK mod"
        h = hashlib.sha512(datos).hexdigest()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(extras.internet, "bajar", return_value=datos) as bajar:
            extras.bajar({"files": [{"primary": True, "url": "https://cdn.modrinth.com/a.jar", "filename": "a.jar", "hashes": {"sha512": h}}]}, d)
            modpack._bajar({"url": "https://cdn.modrinth.com/b.zip", "ruta": "config/b.zip", "sha512": h}, d)
        self.assertEqual([c.kwargs.get("maximo") for c in bajar.call_args_list], [extras.MAX_ARCHIVO] * 2)


if __name__ == "__main__":
    unittest.main()
