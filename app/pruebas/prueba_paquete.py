"""El paquete para los amigos (.mrpack): solo lo que va en su juego, cada archivo con su huella y su enlace de Modrinth, y nada metido dentro."""
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
for carpeta in (os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "minipc")):
    sys.path.insert(0, carpeta)
import modpack  # noqa: E402
import paquete  # noqa: E402
import para_jugar  # noqa: E402

CDN = "https://cdn.modrinth.com/data/{0}/versions/v1v1v1v1/{0}.jar"
FABRIC = {"tipo": "fabric", "version": "1.21.1", "loader": "0.16.0"}


def huella(letra):
    return letra * 40


def version(proyecto, letra, pide=(), **archivo):
    return {"project_id": proyecto, "dependencies": [{"project_id": p, "dependency_type": "required"} for p in pide],
            "files": [{"url": "https://cdn.modrinth.com/data/otro/versions/otro/otro.jar", "hashes": {"sha1": "0" * 40, "sha512": "0" * 128}, "size": 1},
                      {"url": CDN.format(proyecto), "hashes": {"sha1": huella(letra), "sha512": letra * 128}, "size": 1000, **archivo}]}


class ConMods(unittest.TestCase):
    """mochilas (en el juego) pide api; lithium es opcional; regiones solo va en el servidor; misterio no esta en Modrinth."""

    def setUp(self):
        self.versiones = {huella("a"): version("mochilas1", "a", ["api11111"]), huella("b"): version("api11111", "b"), huella("c"): version("lithium1", "c"), huella("d"): version("regiones", "d")}
        self.lados = {"mochilas1": "required", "api11111": "optional", "lithium1": "optional", "regiones": "unsupported"}
        self.jars = {"mochilas.jar": huella("a"), "api.jar": huella("b"), "lithium.jar": huella("c"), "regiones.jar": huella("d"), "misterio.jar": huella("e")}
        self.info = {"loader": "0.16.9", "mods": [{"archivo": n, "nombre": n[:-4].title(), "entorno": "*"} for n in self.jars]}
        self.servidor = dict(FABRIC)

    def modrinth(self, ruta, datos=None, timeout=8):
        if ruta == "version_files":
            return {h: v for h, v in self.versiones.items() if h in datos["hashes"]}
        return [{"id": i, "slug": i, "title": i.title(), "client_side": lado} for i, lado in self.lados.items() if i in ruta]

    def armar(self):
        with mock.patch.object(paquete, "estado_instalacion", return_value={"servidor": self.servidor}), mock.patch.object(paquete, "_gm", return_value=self.info), \
                mock.patch.object(paquete, "_huellas_mods", return_value=self.jars) as h, mock.patch.object(para_jugar, "_modrinth_json", side_effect=self.modrinth):
            r = paquete.armar()
            h.assert_called_once_with(("mods",))          # los desactivados no cuentan
            return r


class PruebaArmar(ConMods):
    def test_solo_lo_que_va_en_el_juego_del_amigo_y_lo_que_eso_necesita(self):
        r = self.armar()
        self.assertEqual([a["path"] for a in r["indice"]["files"]], ["mods/api.jar", "mods/mochilas.jar"])
        self.assertEqual(r["indice"]["dependencies"], {"minecraft": "1.21.1", "fabric-loader": "0.16.9"})

    def test_cada_uno_con_sus_huellas_y_su_enlace_oficial(self):
        mochilas = self.armar()["indice"]["files"][1]
        self.assertEqual(mochilas, {"path": "mods/mochilas.jar", "hashes": {"sha1": huella("a"), "sha512": "a" * 128}, "env": {"client": "required", "server": "required"},
                                    "downloads": [CDN.format("mochilas1")], "fileSize": 1000})

    def test_los_de_fuente_desconocida_van_aparte(self):
        self.assertEqual(self.armar()["aparte"], ["Misterio"])
        self.lados["lithium1"] = "unknown"          # Modrinth no sabe si va en el juego
        self.assertEqual(self.armar()["aparte"], ["Lithium", "Misterio"])

    def test_uno_que_solo_va_en_el_servidor_no_preocupa(self):
        self.info["mods"][-1]["entorno"] = "server"
        self.assertEqual(self.armar()["aparte"], [])

    def test_un_enlace_que_no_es_de_modrinth_no_entra(self):
        for malo in ({"url": "http://cdn.modrinth.com/data/mochilas1/versions/v1v1v1v1/m.jar"}, {"url": "https://malo.example/data/mochilas1/versions/v1v1v1v1/m.jar"},
                     {"url": "https://cdn.modrinth.com.malo.example/data/mochilas1/versions/v1v1v1v1/m.jar"}, {"hashes": {"sha1": huella("a")}}, {"size": 0}):
            with self.subTest(malo):
                self.versiones[huella("a")] = version("mochilas1", "a", **malo)
                with self.assertRaises(ValueError):          # sin mochilas no queda nada que meter
                    self.armar()

    def test_donde_no_aplica_se_dice(self):
        for servidor in ({"tipo": "paper", "version": "1.21.1"}, {"tipo": "vanilla", "version": "1.21.1"}, {**FABRIC, "modpack": {"nombre": "Aldea"}}, {}):
            self.servidor = servidor
            with self.subTest(servidor), mock.patch.object(paquete, "estado_instalacion", return_value={"servidor": servidor}), self.assertRaises(ValueError):
                paquete.armar()

    def test_forge_usa_la_version_con_la_que_se_creo(self):
        self.servidor = {"tipo": "neoforge", "version": "1.21.1", "loader": "21.1.77"}
        self.info["loader"] = None
        self.assertEqual(self.armar()["indice"]["dependencies"], {"minecraft": "1.21.1", "neoforge": "21.1.77"})

    def test_sin_internet_lo_dice_simple(self):
        with mock.patch.object(self, "modrinth", side_effect=OSError("sin red")), self.assertRaises(RuntimeError) as e:
            self.armar()
        self.assertIn("internet", str(e.exception))


class PruebaGuardar(ConMods):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.r = self.armar()

    def guardar(self, r=None, nombre="Los primos"):
        with mock.patch.object(paquete, "carpeta_descargas", return_value=self.tmp), mock.patch.object(paquete, "_pedir", return_value=self.r if r is None else r), \
                mock.patch.object(paquete, "proyecto", return_value={"nombre": nombre}):
            return paquete.guardar()

    def test_es_un_mrpack_de_verdad_y_no_lleva_ningun_jar_dentro(self):
        g = self.guardar()
        self.assertEqual((os.path.basename(g["ruta"]), g["mods"], g["aparte"]), ("Los primos.mrpack", 2, ["Misterio"]))
        with zipfile.ZipFile(g["ruta"]) as z:
            self.assertEqual(z.namelist(), ["modrinth.index.json"])
        leido = modpack.leer(g["ruta"])
        self.assertEqual((leido["nombre"], leido["tipo"], leido["minecraft"], leido["loader"]), ("Los primos", "fabric", "1.21.1", "0.16.9"))
        self.assertEqual([a["ruta"] for a in leido["archivos"]], ["mods/api.jar", "mods/mochilas.jar"])

    def test_otro_con_el_mismo_nombre_no_se_pisa(self):
        self.assertEqual([os.path.basename(self.guardar()["ruta"]) for _ in range(2)], ["Los primos.mrpack", "Los primos (2).mrpack"])

    def test_el_nombre_del_servidor_no_se_sale_de_descargas(self):
        for nombre, archivo in (("../../a", "a.mrpack"), ("C:\\x", "C x.mrpack"), ("...", "Mods de mi servidor.mrpack"), ("Mi servidor", "Mods de mi servidor (2).mrpack"), ("CON", "CON mods.mrpack")):
            with self.subTest(nombre):
                self.assertEqual(os.path.basename(self.guardar(nombre=nombre)["ruta"]), archivo)
        self.assertEqual(sorted(os.listdir(self.tmp)), sorted(["a.mrpack", "C x.mrpack", "Mods de mi servidor.mrpack", "Mods de mi servidor (2).mrpack", "CON mods.mrpack"]))

    def test_con_codigo_la_lista_la_hace_la_pc_del_servidor(self):
        sesion = mock.Mock(modo="agente")
        for codigo, cuerpo, dice in ((200, self.r, None), (404, {"error": "no encontrado"}, "Actualiza BlockHost"), (500, {"error": "Sin internet en esa PC."}, "Sin internet en esa PC."), (500, [], "No se pudo")):
            sesion.pedir.return_value = (codigo, "", json.dumps(cuerpo).encode())
            with self.subTest(codigo), mock.patch.object(paquete, "SESION", sesion):
                if not dice:
                    self.assertEqual(paquete._pedir(), self.r)
                    continue
                with self.assertRaises(RuntimeError) as e:
                    paquete._pedir()
                self.assertIn(dice, str(e.exception))

    def test_lo_que_manda_la_otra_pc_se_revisa_otra_vez(self):
        def con(**cambio):
            r = json.loads(json.dumps(self.r))
            r["indice"]["files"][0].update(cambio)
            return r
        for malo in (con(path="../../inicio.jar"), con(path="mods/a.exe"), con(downloads=["https://malo.example/a.jar"]), con(hashes={"sha1": huella("a")}), con(fileSize="x"), {"indice": None}, {}, []):
            with self.subTest(str(malo)[:80]), self.assertRaises((ValueError, RuntimeError)):
                self.guardar(malo)
        self.assertEqual(os.listdir(self.tmp), [])


class PruebaExplica(unittest.TestCase):
    def test_a_quien_saca_el_servidor_por_faltarle_un_mod(self):
        from diagnostico import explicar_errores
        for motivo in ("This server requires Fabric Loader and Fabric API installed on your client!", "This server has mods that require FML/Forge to be installed on the client. Contact your server admin for more details.",
                       "You are trying to connect to a server that is running NeoForge, but you are not. Please install NeoForge Version: 21.1.77 to connect to this server.",
                       "Mod rejections [mochilas]: Mismatched mod channel list", "Received 12 registry entries that are unknown to this client."):
            with self.subTest(motivo):
                p = explicar_errores(f"[10:00:00] [Server thread/INFO]: Leo lost connection: {motivo}\n")
                self.assertEqual([(x["id"], x["titulo"], x["arreglo"]["ir"]) for x in p], [("mods_amigo", "A Leo le faltan mods", "invitar/pc")])


if __name__ == "__main__":
    unittest.main()
