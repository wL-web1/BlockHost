"""Mods y plugins: que cada servidor vea y reciba solo lo suyo, con lo que necesite, y que una version nueva mala se deshaga.

Con un Modrinth de mentira (falso/tienda.py) y la PC Linux de mentira de prueba_motor.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas import prueba_motor as motor  # noqa: E402
from pruebas.falso.casa import MINIPC  # noqa: E402
from pruebas.falso.tienda import Tienda, de_fabric, de_paper, jar  # noqa: E402

sys.path.insert(0, MINIPC)
import extras  # noqa: E402

setUpModule, tearDownModule = motor.setUpModule, motor.tearDownModule

FORGE = '''modLoader="javafml"
loaderVersion="[47,)"
license="MIT"
[[mods]]
modId="mochilas"
version="${file.jarVersion}"
displayName="Mochilas"
authors="Ana"
description=\'\'\'
Mochilas grandes.
\'\'\'
[[dependencies.mochilas]]
    modId="forge"
    mandatory=true
[[dependencies.mochilas]]
    modId="nucleo"   # este si hace falta
    mandatory=true
[[dependencies.mochilas]]
    modId="mapa"
    mandatory=false
'''
NEOFORGE = FORGE.replace("mandatory=true", 'type="required"').replace("mandatory=false", 'type="optional"').replace("${file.jarVersion}", "3.1")
PAPER = "name: Tienda\nversion: 2.0\nauthors:\n  - Ana\ndependencies:\n  bootstrap:\n    Otro:\n      required: true\n  server:\n    Vault:\n      load: BEFORE\n    Mapa:\n      required: false\n"


class PruebaLeerJar(unittest.TestCase):
    def leer(self, tipo, archivos):
        return extras.leer_jar(io.BytesIO(jar(archivos)), tipo)

    def test_cada_tipo_se_lee_a_su_manera(self):
        manifiesto = {"META-INF/MANIFEST.MF": "Manifest-Version: 1.0\nImplementation-Version: 4.2\n"}
        quilt = {"quilt_loader": {"id": "zoom", "version": "1.1", "metadata": {"name": "Zoom"}, "depends": ["quilt_loader", {"id": "qsl"}, {"id": "mapa", "optional": True}]}}
        for tipo, archivos, ident, version, pide in (
                ("forge", {"META-INF/mods.toml": FORGE, **manifiesto}, "mochilas", "4.2", ["nucleo"]),
                ("neoforge", {"META-INF/neoforge.mods.toml": NEOFORGE}, "mochilas", "3.1", ["nucleo"]),
                ("quilt", {"quilt.mod.json": quilt}, "zoom", "1.1", ["qsl"]),
                ("paper", {"plugin.yml": "name: Casas\nversion: '1.4'  # la nueva\nmain: a.B\ndepend: [Vault, Mapa]\n"}, "Casas", "1.4", ["Mapa", "Vault"]),
                ("paper", {"paper-plugin.yml": PAPER, "plugin.yml": "name: Vieja\nversion: 1\n"}, "Tienda", "2.0", ["Vault"])):
            with self.subTest(tipo=tipo, ident=ident):
                d = self.leer(tipo, archivos)
                self.assertEqual((d["id"], d["version"], d["depende"]), (ident, version, pide))

    def test_un_archivo_raro_no_rompe_la_lista(self):
        self.assertIsNone(self.leer("paper", {"otra.cosa": "x"}))
        self.assertIsNone(extras.leer_jar(io.BytesIO(b"no es un zip"), "fabric"))

    def test_que_servidor_es(self):
        with tempfile.TemporaryDirectory() as d:
            nova, srv = os.path.join(d, "nova"), os.path.join(d, "srv")
            os.makedirs(nova)
            os.makedirs(os.path.join(srv, "plugins"))
            self.assertEqual(extras.tipo_servidor(srv, nova), "paper")          # hecho a mano: por sus archivos
            with open(os.path.join(nova, "config.json"), "w") as f:
                json.dump({"servidor": {"tipo": "neoforge"}}, f)
            self.assertEqual(extras.tipo_servidor(srv, nova), "neoforge")


class ConTienda(motor.ConPcLinux):
    def setUp(self):
        super().setUp()
        self.tienda = Tienda(self)
        self.pc.estado = "active"

    def servidor(self, tipo):
        motor.casa.S.guardar(os.path.join(motor.casa.nova, "config.json"), {"servidor": {"tipo": tipo, "version": "1.21.1"}})

    def hay(self, carpeta="mods"):
        return sorted(n for n in os.listdir(motor.casa.ruta(carpeta)) if n.endswith(".jar"))

    def cambiar(self, tipo, **datos):
        return self.S.ejecutar_cambios([self.cambio(tipo, **datos)])

    def respaldos(self):
        return [n for n in os.listdir(motor.casa.srv) if n.startswith("mods-respaldo-")]


class PruebaExtras(ConTienda):
    def test_cada_servidor_ve_solo_lo_suyo(self):
        self.tienda.publicar("lithium")
        self.tienda.publicar("casas", tipo="plugin", loaders=("paper", "spigot"))
        self.tienda.publicar("viejo", tipo="plugin", loaders=("bukkit",), mc="1.8")
        self.tienda.publicar("mochilas", loaders=("neoforge",))
        for tipo, ve, usa in (("paper", ["casas"], "plugins"), ("purpur", ["casas"], "plugins"), ("fabric", ["lithium"], "mods"), ("quilt", ["lithium"], "mods"), ("neoforge", ["mochilas"], "mods")):
            with self.subTest(tipo=tipo):
                self.servidor(tipo)
                self.assertEqual([r["slug"] for r in self.S._gm("buscar", "", "")["resultados"]], ve)
                self.assertEqual(self.S._gm("info")["usa"], usa)
        self.servidor("vanilla")
        self.assertEqual(self.S._gm("info")["usa"], "")
        with self.assertRaisesRegex(RuntimeError, "Vanilla"):
            self.S._gm("buscar", "", "")

    def test_uno_que_pide_otro_que_pide_otro_instala_los_tres(self):
        self.tienda.publicar("c")
        self.tienda.publicar("b", pide=["c"])
        self.tienda.publicar("aa", pide=["b"])
        codigo, msg = self.cambiar("mod_instalar", slug="aa", titulo="Aa")
        self.assertEqual((codigo, self.hay()), (0, ["aa-1.0.jar", "b-1.0.jar", "c-1.0.jar"]), msg)
        self.assertEqual([m["falta"] for m in self.S._gm("info")["mods"]], [[], [], []])

    def test_lo_que_un_mod_trae_dentro_no_falta(self):
        for n, datos in (("api", jar({"fabric.mod.json": {"id": "api", "version": "1", "name": "Api"}, "META-INF/jars/base.jar": de_fabric("api-base")})),
                         ("mapa", de_fabric("mapa", pide=["api-base", "otra"]))):
            with open(motor.casa.ruta("mods", n + ".jar"), "wb") as f:
                f.write(datos)
        self.assertEqual({m["id"]: m["falta"] for m in self.S._gm("info")["mods"]}, {"api": [], "mapa": ["otra"]})

    def test_un_plugin_va_a_la_carpeta_plugins(self):
        self.servidor("paper")
        self.tienda.publicar("casas", tipo="plugin", loaders=("paper",), archivo="Casas [1.0] v1.jar")
        codigo, msg = self.cambiar("mod_instalar", slug="casas", titulo="Casas", clase="plugin")
        self.assertEqual((codigo, self.hay("plugins"), self.hay()), (0, ["Casas__1.0__v1.jar"], []), msg)
        self.assertIn("Instalar el plugin Casas", msg)
        self.assertEqual(self.S._gm("buscar", "", "")["resultados"][0]["instalado"], True)          # por su huella: el nombre es otro

    def test_volver_a_una_copia_de_plugins_no_toca_sus_datos(self):
        self.servidor("paper")
        os.makedirs(motor.casa.ruta("plugins", "Casas"))
        motor.casa.escribir(os.path.join("plugins", "Casas", "casas.db"), "la casa de Ana")
        self.tienda.publicar("casas", tipo="plugin", loaders=("paper",))
        self.cambiar("mod_instalar", slug="casas")
        self.assertEqual(self.cambiar("mods_restaurar", carpeta=self.respaldos()[0], clase="plugin")[0], 0)
        self.assertEqual((self.hay("plugins"), motor.casa.leer("plugins", "Casas", "casas.db")), ([], "la casa de Ana"))

    def test_lo_que_no_se_puede_instalar_se_dice_y_no_cambia_nada(self):
        self.tienda.publicar("base")
        self.tienda.publicar("solo-forge", loaders=("forge",))
        self.tienda.publicar("huerfano", pide=["solo-forge"])
        self.tienda.publicar("rival", choca=["base"])
        malo = self.tienda.publicar("roto")
        self.tienda.danar(malo)
        self.cambiar("mod_instalar", slug="base")
        antes = self.hay()
        for slug, frase in (("solo-forge", "no tiene versión para Minecraft 1.21.1 con Fabric"), ("huerfano", "Huerfano lo necesita"), ("rival", "no funciona junto con base-1.0.jar"),
                            ("roto", "llegó dañado"), ("no-existe", "ya no está en Modrinth")):
            with self.subTest(slug=slug):
                codigo, msg = self.S.accion({"tipo": "mod_instalar", "slug": slug, "cuando": "ahora"})
                self.assertEqual((codigo, self.hay()), (1, antes))
                self.assertIn(frase, msg)
                self.assertNotIn("Error", msg)
        self.assertEqual([n for n in os.listdir(motor.casa.srv) if n.startswith(".bajando")], [])


class PruebaActualizar(ConTienda):
    def setUp(self):
        super().setUp()
        self.tienda.publicar("libreria")
        self.tienda.publicar("mapa")
        self.cambiar("mod_instalar", slug="mapa")

    def novedades(self):
        return [(n["archivo"], n["de"], n["a"]) for n in self.S._gm("novedades")["novedades"]]

    def test_avisa_y_pone_la_nueva_con_lo_que_ahora_necesita(self):
        self.assertEqual(self.novedades(), [])
        self.tienda.publicar("mapa", "2.0", pide=["libreria"])
        self.assertEqual(self.novedades(), [("mapa-1.0.jar", "1.0", "2.0")])
        codigo, msg = self.cambiar("mods_actualizar", archivos=["mapa-1.0.jar"])
        self.assertEqual((codigo, self.hay()), (0, ["libreria-1.0.jar", "mapa-2.0.jar"]), msg)
        self.assertEqual(self.novedades(), [])

    def test_no_pasa_de_una_terminada_a_una_beta_ni_a_una_mas_vieja(self):
        self.tienda.publicar("mapa", "2.0-beta", clase="beta")
        self.tienda.publicar("mapa", "0.9", fecha="2025-01-01T00:00:00Z")
        self.assertEqual(self.novedades(), [])

    def test_si_con_la_nueva_no_prende_vuelve_a_la_de_antes(self):
        self.tienda.publicar("mapa", "2.0", datos=de_fabric("rompe", "2.0"))
        antes = motor.foto(motor.casa.ruta("mods"))
        codigo, msg = self.cambiar("mods_actualizar", archivos=["mapa-1.0.jar"])
        self.assertEqual((codigo, self.pc.estado), (1, "active"), msg)
        self.assertEqual(motor.foto(motor.casa.ruta("mods")), antes)

    def test_solo_acepta_nombres_de_archivo(self):
        for archivos in ([], "mapa-1.0.jar", ["../x.jar"], ["a.jar; rm -rf ~"], ["--copia"]):
            with self.subTest(archivos=archivos), self.assertRaises(ValueError):
                self.S.validar_cambio("mods_actualizar", {"archivos": archivos})


class PruebaPoner(unittest.TestCase):
    def test_se_puede_repetir_si_se_corta(self):
        with tempfile.TemporaryDirectory() as d:
            plugins, copia = os.path.join(d, "plugins"), os.path.join(d, "copia")
            os.makedirs(plugins)
            for n in ("a.jar", "b.jar"):
                with open(os.path.join(plugins, n), "wb") as f:
                    f.write(de_paper(n[0]))
            extras.guardar_copia(plugins, copia)
            antes = motor.foto(plugins)
            os.remove(os.path.join(plugins, "a.jar"))
            with open(os.path.join(plugins, "nuevo.jar"), "wb") as f:
                f.write(b"x")
            with mock.patch.object(os, "replace", side_effect=OSError("corte")), self.assertRaises(OSError):
                extras.poner_plugins(copia, plugins)
            extras.poner_plugins(copia, plugins)
            self.assertEqual({k: v for k, v in motor.foto(plugins).items() if k.endswith(".jar")}, antes)


if __name__ == "__main__":
    unittest.main()
