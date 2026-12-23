"""Modpacks: en el servidor solo queda lo del servidor, cada archivo con su huella, y nada se sale de su carpeta."""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
for carpeta in (os.path.join(AQUI, "falso"), os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "minipc")):
    sys.path.insert(0, carpeta)
import crear  # noqa: E402
import modpack  # noqa: E402
import modpacks  # noqa: E402
from pruebas.programa import S  # noqa: E402
from tienda import Tienda, de_fabric, jar  # noqa: E402

with mock.patch.object(sys, "argv", ["instalar_servidor.py", "--windows", "opciones.json"]):
    import instalar_servidor as I  # noqa: E402


class ConModpack(unittest.TestCase):
    def setUp(self):
        self.tienda = Tienda(self)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.servidor = os.path.join(self.tmp, "servidor")
        self.archivos = [self.mod("comun"), self.mod("del-servidor", cliente="unsupported"), self.mod("minimapa", servidor="unsupported")]

    def mod(self, slug, servidor="required", cliente="required", ruta=None):
        nombre = self.tienda.publicar(slug)
        v = self.tienda.proyectos[slug]["versiones"][0]["files"][0]
        return {"path": ruta or f"mods/{nombre}", "hashes": v["hashes"], "env": {"client": cliente, "server": servidor}, "downloads": [v["url"]], "fileSize": 1}

    def armar(self, dentro=None, piezas=None, **mas):
        """El .mrpack de ejemplo en el disco. -> su ruta"""
        indice = {"formatVersion": 1, "game": "minecraft", "versionId": "3.1", "name": "Aventura", "files": self.archivos,
                  "dependencies": piezas or {"minecraft": "1.21.1", "fabric-loader": "0.16.10"}, **mas}
        ruta = os.path.join(self.tmp, "ejemplo.mrpack")
        with open(ruta, "wb") as f:
            f.write(jar({"modrinth.index.json": indice, **(dentro or {})}))
        return ruta

    def puestos(self):
        return sorted(os.path.relpath(os.path.join(c, f), self.servidor).replace(os.sep, "/") for c, _, fs in os.walk(self.servidor) for f in fs)


class PruebaModpack(ConModpack):
    def test_los_archivos_solo_de_jugador_se_saltan(self):
        r = modpack.poner(self.armar({"overrides/config/comun.toml": "a", "server-overrides/config/comun.toml": "del servidor",
                                      "client-overrides/config/pantalla.toml": "b", "overrides/shaderpacks/luz.zip": "c", "overrides/options.txt": "d"}), self.servidor)
        self.assertEqual(self.puestos(), ["config/comun.toml", "mods/comun-1.0.jar", "mods/del-servidor-1.0.jar"])
        self.assertEqual((r["puestos"], r["solo_jugador"], r["omitidos"]), (2, 1, []))
        with open(os.path.join(self.servidor, "config", "comun.toml")) as f:
            self.assertEqual(f.read(), "del servidor")

    def test_se_saltan_aunque_el_modpack_no_lo_diga(self):
        self.tienda.publicar("cielo", datos=jar({"fabric.mod.json": {"id": "cielo", "environment": "client"}}))
        self.tienda.publicar("luces")
        self.tienda.proyectos["luces"]["server_side"] = "unsupported"
        self.tienda._guardar()
        for slug in ("cielo", "luces"):
            v = self.tienda.proyectos[slug]["versiones"][0]["files"][0]
            self.archivos.append({"path": f"mods/{slug}.jar", "hashes": v["hashes"], "downloads": [v["url"]]})
        for pieza, quedan in (("fabric-loader", ["luces"]), ("neoforge", [])):          # Fabric solo ignora los que no son para el
            with self.subTest(pieza):
                shutil.rmtree(self.servidor, True)
                r = modpack.poner(self.armar(piezas={"minecraft": "1.21.1", pieza: "1"}), self.servidor)
                self.assertEqual([p for p in self.puestos() if "cielo" in p or "luces" in p], [f"mods/{x}.jar" for x in quedan])
                self.assertEqual(r["solo_jugador"], 3 - len(quedan))

    def test_cada_huella_se_comprueba(self):
        for i in (0, 1):
            with self.subTest(i):
                ruta = self.armar()
                shutil.rmtree(self.servidor, True)
                self.tienda.danar(os.path.basename(self.archivos[i]["path"]))
                with self.assertRaisesRegex(ValueError, "llegó dañado"):
                    modpack.poner(ruta, self.servidor)
                self.assertNotIn(self.archivos[i]["path"], self.puestos())

    def test_nada_se_sale_de_la_carpeta(self):
        for ruta in ("../fuera.txt", "mods/../../fuera.txt", "/etc/x", "C:/x", "config\\..\\x", "", "mods//x.jar", "config/x. "):
            with self.subTest(ruta):
                self.assertIsNone(modpack._ruta_segura(ruta))
        self.archivos.append(self.mod("trampa", ruta="../../trampa.jar"))
        modpack.poner(self.armar({"overrides/../../otra.txt": "x"}), self.servidor)
        self.assertEqual(sorted(os.listdir(self.tmp)), sorted(["ejemplo.mrpack", "servidor"]))

    def test_no_cambia_el_programa_ni_la_licencia_ni_quien_entra(self):
        modpack.poner(self.armar({"overrides/" + n: "x" for n in ("eula.txt", "ops.json", "whitelist.json", "fabric-server-launch.jar", "start.bat", "mods/x.exe", "libraries/a.jar", "server.properties")}), self.servidor)
        self.assertEqual(self.puestos(), ["mods/comun-1.0.jar", "mods/del-servidor-1.0.jar"])

    def test_un_mod_que_nadie_reviso_no_se_pone_y_se_dice(self):
        conocido = de_fabric("conocido")
        self.tienda.publicar("conocido", datos=conocido)
        ruta = self.armar({"overrides/mods/conocido.jar": conocido, "overrides/mods/raro.jar": de_fabric("raro")})
        self.assertEqual(modpack.poner(ruta, self.servidor)["omitidos"], ["mods/raro.jar"])
        self.assertIn("mods/conocido.jar", self.puestos())
        self.assertNotIn("mods/raro.jar", self.puestos())

    def test_si_el_modpack_es_de_modrinth_ya_lo_revisaron(self):
        ruta = self.armar({"overrides/mods/propio.jar": de_fabric("propio")})
        with open(ruta, "rb") as f:
            self.tienda.publicar("aventura", datos=f.read(), tipo="modpack", archivo="aventura.mrpack")
        self.assertEqual(modpack.poner(ruta, self.servidor)["omitidos"], [])
        self.assertIn("mods/propio.jar", self.puestos())

    def test_de_su_configuracion_solo_se_copia_como_se_juega(self):
        d = modpack.leer(self.armar({"overrides/server.properties": "level-type=terralith\\:x\ndifficulty=hard\nserver-port=1\nrcon.password=a\nonline-mode=false\nwhite-list=false\npvp=quizas"}))
        self.assertEqual(d["ajustes"], {"allow-flight": "true", "level-type": "terralith\\:x", "difficulty": "hard"})

    def test_el_tipo_sale_del_modpack(self):
        for pieza, tipo in modpack.LOADERS.items():
            with self.subTest(tipo):
                d = modpack.leer(self.armar(piezas={"minecraft": "1.20.1", pieza: "47.2.0"}))
                self.assertEqual((d["tipo"], d["minecraft"], d["loader"], d["nombre"]), (tipo, "1.20.1", "47.2.0", "Aventura"))

    def test_lo_que_no_es_un_modpack_se_rechaza_con_una_frase(self):
        ruta = os.path.join(self.tmp, "ejemplo.mrpack")
        for datos in (b"hola", jar({"otra.txt": "x"}), jar({"modrinth.index.json": "[]"}), jar({"modrinth.index.json": "{"}), jar({"modrinth.index.json": {"game": "otro"}})):
            with open(ruta, "wb") as f:
                f.write(datos)
            with self.subTest(datos[:20]), self.assertRaisesRegex(ValueError, "no es un modpack"):
                modpack.leer(ruta)
        self.archivos[0] = {**self.archivos[0], "downloads": ["https://sitio-raro.example/x.jar"]}
        with self.assertRaisesRegex(ValueError, "no es de fiar"):
            modpack.leer(self.armar())


class PruebaInstalador(ConModpack):
    def setUp(self):
        super().setUp()
        nova = os.path.join(self.tmp, "nova")
        os.makedirs(nova)
        for nombre, valor in (("DIR", self.servidor), ("NOVA", nova), ("LOG", os.path.join(nova, "i.log")), ("ESTADO", os.path.join(nova, "e.json")), ("PW", None)):
            p = mock.patch.object(I, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def _publicado(self):
        with open(self.armar(), "rb") as f:
            self.tienda.publicar("aventura", datos=f.read(), tipo="modpack", archivo="aventura.mrpack")
        return {"version": self.tienda.proyectos["aventura"]["versiones"][0]["id"], "slug": "aventura"}

    def test_el_de_modrinth_se_baja_y_se_pone(self):
        ruta, pack = I.abrir_modpack(self._publicado())
        self.assertEqual((pack["tipo"], pack["minecraft"], pack["loader"]), ("fabric", "1.21.1", "0.16.10"))
        self.assertEqual(I.poner_modpack(ruta, pack), [])
        self.assertEqual(self.puestos(), ["mods/comun-1.0.jar", "mods/del-servidor-1.0.jar"])

    def test_un_modpack_danado_termina_con_una_frase(self):
        m = self._publicado()
        self.tienda.danar("aventura.mrpack")
        with self.assertRaises(SystemExit):
            I.abrir_modpack(m)
        with open(I.ESTADO, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["error"], "El modpack llegó dañado y no se instaló. Prueba otra vez.")


class PruebaElegir(ConModpack):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(modpacks, "SUBIDO", os.path.join(self.tmp, "subido.mrpack"))
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(modpacks._red.__globals__["_CACHE_RED"].clear)

    def test_buscar_y_ver_sus_versiones(self):
        self.tienda.publicar("aventura", "1.0", datos=b"a", tipo="modpack", clase="release")
        self.tienda.publicar("aventura", "2.0-beta", datos=b"b", tipo="modpack", clase="beta")
        self.tienda.publicar("comun")
        self.assertEqual([r["slug"] for r in modpacks.buscar_modpacks("")["resultados"]], ["aventura"])
        vs = modpacks.versiones_modpack("aventura")["versiones"]
        self.assertEqual([(v["nombre"], v["tipo"], v["minecraft"]) for v in vs], [("1.0", "fabric", "1.21.1"), ("2.0-beta", "fabric", "1.21.1")])

    def test_el_archivo_de_la_persona(self):
        with open(self.armar(), "rb") as f:
            datos = f.read()
        r = modpacks.recibir(io.BytesIO(datos), len(datos))
        self.assertEqual((r["nombre"], r["mods"], r["solo_jugador"]), ("Aventura", 2, 1))
        with open(modpacks.SUBIDO, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).digest(), hashlib.sha256(datos).digest())
        for malo, largo in ((b"hola", 4), (datos, len(datos) + 5), (b"", 0)):
            with self.subTest(largo), self.assertRaises(ValueError):
                modpacks.recibir(io.BytesIO(malo), largo)
        self.assertEqual(os.listdir(os.path.dirname(modpacks.SUBIDO)).count("subido.mrpack.part"), 0)

    def test_solo_se_acepta_lo_que_se_puede_elegir(self):
        self.assertIsNone(modpacks.validar({}))
        self.assertEqual(modpacks.validar({"modpack": {"version": "AbCd1234", "slug": "aventura", "otra": 1}}), {"version": "AbCd1234", "slug": "aventura"})
        for m in ({}, {"version": "../x", "slug": "a"}, {"version": "AbCd1234"}, "x", {"archivo": True}):
            with self.subTest(m), self.assertRaises(ValueError):
                modpacks.validar({"modpack": m})

    def test_crear_manda_el_modpack_al_instalador(self):
        nada = {"carpeta": False, "servicio": False, "instalando": False, "puede": True}
        with mock.patch.object(crear, "estado_instalacion", return_value=nada), mock.patch.object(crear, "_empezar") as empezar:
            crear.instalar_servidor({"servidor": "fabric", "version": "1.21.1", "eula": True, "modpack": {"version": "AbCd1234", "slug": "aventura"}})
        self.assertEqual(empezar.call_args.args[0]["modpack"], {"version": "AbCd1234", "slug": "aventura"})


class ParaJugar(unittest.TestCase):
    """Invitar: lo que cada amigo tiene que instalar."""

    def pedir(self, servidor, huellas=None, modrinth=None):
        S.RECORDADO.clear()
        with mock.patch.object(S, "estado_instalacion", return_value={"servidor": servidor}), mock.patch.object(S, "_huellas_mods", return_value=huellas or {}) as h, \
                mock.patch.object(S, "_gm", return_value={"mods": [{"archivo": n, "nombre": n, "entorno": "*"} for n in huellas or {}]}), \
                mock.patch.object(S, "_modrinth_json", side_effect=modrinth or AssertionError("no hacia falta internet")):
            self.huellas = h
            return S.para_jugar()

    def test_con_modpack_dice_cual(self):
        r = self.pedir({"tipo": "fabric", "version": "1.21.1", "modpack": {"nombre": "Aldea", "version": "2.0", "slug": "aldea"}})
        self.assertEqual((r["modpack"], r["mods"]), ({"nombre": "Aldea", "version": "2.0", "slug": "aldea"}, []))

    def test_solo_los_mods_que_el_juego_tambien_necesita(self):
        def modrinth(ruta, datos=None, timeout=8):
            if ruta == "version_files":
                return {"a" * 40: {"project_id": "aaaa1111"}, "b" * 40: {"project_id": "bbbb1111"}}
            return [{"id": "aaaa1111", "slug": "mochilas", "title": "Mochilas", "client_side": "required"},
                    {"id": "bbbb1111", "slug": "lithium", "title": "Lithium", "client_side": "optional"}]
        r = self.pedir({"tipo": "fabric", "version": "1.21.1"}, {"m.jar": "a" * 40, "l.jar": "b" * 40}, modrinth)
        self.assertEqual(r["mods"], [{"titulo": "Mochilas", "slug": "mochilas"}])
        self.huellas.assert_called_once_with(("mods",))          # los desactivados no cuentan

    def test_paper_y_vanilla_no_piden_nada(self):
        for tipo in ("paper", "purpur", "vanilla"):
            self.assertEqual(self.pedir({"tipo": tipo, "version": "1.21.1"}, {"x.jar": "a" * 40})["mods"], [])

    def test_sin_internet_no_se_inventa(self):
        self.assertEqual(self.pedir({"tipo": "fabric", "version": "1.21.1"}, {"x.jar": "a" * 40}, OSError("sin red"))["mods"], [])
        self.assertEqual(S.RECORDADO, {})


if __name__ == "__main__":
    unittest.main()
