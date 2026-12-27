# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Cambiar de version o de tipo: nunca hacia atras, cada mod revisado y, si no prende, todo vuelve a como estaba."""
import json
import os
import shutil
import sys
import types
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
for carpeta in (os.path.join(AQUI, "falso"), AQUI, os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "minipc")):
    sys.path.insert(0, carpeta)
from falso.panel import MC, Panel  # noqa: E402
from pruebas.falso.casa import WINDOWS, Casa  # noqa: E402
import cambio_version  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_traer import ConEjemplos, I, mundo  # noqa: E402

EN_CAMBIO = (*pi.ajuste("version"), "[data-cat=version] .ctl-boton")


class Mods(ConEjemplos):
    """Un servidor Fabric 1.21.1 que quiere pasar a 1.21.4."""

    def setUp(self):
        super().setUp()
        t = self.tienda
        for slug, viejo, nuevo in (("api", "1.0", "2.0"), ("lithium", "1.0", None), ("solo-viejo", "1.0", None)):
            t.publicar(slug, viejo)
            if nuevo:
                t.publicar(slug, nuevo, mc="1.21.4")
        t.proyectos["lithium"]["versiones"][0]["game_versions"].append("1.21.4")          # el mismo archivo sirve para las dos
        t.publicar("extra", "1.0", mc="1.21.4")
        t.publicar("necesita", "1.0")
        t.publicar("necesita", "2.0", pide=("extra",), mc="1.21.4")
        t.publicar("huerfano", "1.0")
        t.publicar("huerfano", "2.0", pide=("solo-viejo",), mc="1.21.4")
        t._guardar()
        self.srv = self.carpeta({"server.properties": "motd=x\nserver-port=25599\nrcon.password=la-de-antes\n", ".novamc-version": "1.21.1\n", "eula.txt": "eula=true", "fabric-server-launch.jar": b"viejo", "libraries/a/b.jar": b"viejo",
                                 "logs/latest.log": "x", "ops.json": "[]", "mods/config-suelta.txt": "x", "mods/mio.jar": b"hecho en casa", "mods-desactivados/otro.jar": b"o", "config/a.json": "{}", **mundo("world"),
                                 **{f"mods/{s}-1.0.jar": self.leer(f"{s}-1.0.jar") for s in ("api", "lithium", "solo-viejo", "necesita", "huerfano")}}, "srv")

    def leer(self, archivo):
        with open(os.path.join(self.tienda.carpeta, archivo), "rb") as f:
            return f.read()

    def plan(self, tipo="fabric", version="1.21.4"):
        lista, sumar = cambio_version.preparar(self.srv, tipo, version)
        return {x["archivo"]: x["estado"] for x in lista}, sumar

    def test_que_pasa_con_cada_mod(self):
        estados, sumar = self.plan()
        self.assertEqual(estados, {"api-1.0.jar": "cambia", "lithium-1.0.jar": "sigue", "necesita-1.0.jar": "cambia", "huerfano-1.0.jar": "apaga", "solo-viejo-1.0.jar": "apaga", "mio.jar": "apaga"})
        self.assertEqual([v["project_id"] for v in sumar], [self.tienda.proyectos["extra"]["id"]])

    def test_un_tipo_que_no_usa_mods_no_los_toca(self):
        self.assertEqual(self.plan("paper"), ({}, []))
        self.assertEqual(self.plan("vanilla", "1.21.1"), ({}, []))

    def test_bajar_de_version_se_rechaza(self):
        for version in ("1.21", "1.20.6", "1.8.9"):
            with self.subTest(version), self.assertRaisesRegex(ValueError, "no se puede bajar"):
                self.plan(version=version)
        with self.assertRaisesRegex(ValueError, "ya es así"):
            self.plan(version="1.21.1")
        # el mundo ya se abrio con una version mas nueva que la que dice el servidor: tampoco
        for r, datos in mundo("world", "1.21.5").items():
            with open(os.path.join(self.srv, *r.split("/")), "wb") as f:
                f.write(datos)
        with self.assertRaisesRegex(ValueError, "no se puede bajar"):
            self.plan(version="1.21.4")

    def test_sin_espacio_no_se_empieza(self):
        with mock.patch.object(cambio_version.shutil, "disk_usage", return_value=mock.Mock(free=1000)), self.assertRaisesRegex(ValueError, "No hay espacio"):
            self.plan()


class Instalador(Mods):
    def setUp(self):
        super().setUp()
        self.nova, self.prendido = os.path.join(self.tmp, "nova"), True
        os.makedirs(self.nova)
        self.arranque = os.path.join(self.nova, "arranque.json")
        self.escribir(self.arranque, {"java": "java", "xms": 512, "xmx": 3072, "args": ["viejo"]})
        self.escribir(os.path.join(self.nova, "config.json"), {"servidor": {"tipo": "fabric", "version": "1.21.1", "loader": "0.15"}})
        poner = lambda v: setattr(self, "prendido", v) or True
        winsrv = types.SimpleNamespace(ARRANQUE=self.arranque, _guardar_json=self.escribir, proceso=lambda: self.prendido, quitar_freno=lambda: None, detener=lambda: poner(False), prender=lambda: poner(True))
        p = mock.patch.dict(sys.modules, {"winsrv": winsrv})
        p.start()
        self.addCleanup(p.stop)
        bajar = lambda v, loader, *a: self.escribir(os.path.join(self.srv, "fabric-server-launch.jar"), "nuevo") or (["nuevo"], "0.16")
        for nombre, valor in (("DIR", self.srv), ("NOVA", self.nova), ("COMUN", self.nova), ("HOME", self.tmp), ("LOG", os.path.join(self.nova, "i.log")), ("ESTADO", os.path.join(self.nova, "e.json")), ("EXTRA", {}),
                              ("OPCIONES", os.path.join(self.nova, "o.json")), ("PW", None), ("SYSTEMD", os.path.join(self.tmp, "systemd")), ("java_de_mojang", lambda v: (21, {})), ("preparar_java", lambda n: ("java", n)),
                              ("descargar_fabric", bajar), ("descargar_vanilla", lambda v, i: (["server.jar"], "")), ("_ram_total_windows", lambda: 16384), ("_esperar_windows", self.arrancar)):
            p = mock.patch.object(I, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.prende = True

    def arrancar(self):
        """El servidor nuevo ya paso el mundo a su version antes de caerse."""
        self.escribir(os.path.join(self.srv, "world", "region", "r.0.0.mca"), "tierra nueva")
        if not self.prende:
            I.fallar(7, "El servidor no prendió.")

    def escribir(self, ruta, datos):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(datos if isinstance(datos, str) else json.dumps(datos))

    def leer_en(self, *partes, donde=None):
        with open(os.path.join(donde or self.srv, *partes), encoding="utf-8") as f:
            return f.read()

    def instalar(self, tipo="fabric", version="1.21.4"):
        self.escribir(I.OPCIONES, {"tipo": tipo, "version": version, "cambiar": True, "reemplazar": True, "mods": []})
        I.main()

    def foto(self):
        return {os.path.relpath(os.path.join(r, a), self.srv): open(os.path.join(r, a), "rb").read() for r, _, aa in os.walk(self.srv) for a in aa}

    def test_el_mundo_y_lo_demas_pasan_a_la_version_nueva(self):
        self.instalar()
        self.assertEqual(sorted(os.listdir(os.path.join(self.srv, "mods"))), ["api-2.0.jar", "config-suelta.txt", "extra-1.0.jar", "lithium-1.0.jar", "necesita-2.0.jar"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.srv, "mods-desactivados"))), ["huerfano-1.0.jar", "mio.jar", "otro.jar", "solo-viejo-1.0.jar"])
        self.assertEqual(self.leer_en("server.properties"), "motd=x\nserver-port=25599\nrcon.password=la-de-antes\n")          # mismos puertos y claves
        self.assertEqual((self.leer_en("eula.txt"), self.leer_en("config", "a.json"), self.leer_en(".novamc-version")), ("eula=true", "{}", "1.21.4\n"))
        self.assertEqual(self.leer_en("fabric-server-launch.jar"), "nuevo")
        self.assertFalse(os.path.exists(os.path.join(self.srv, "libraries")) or os.path.exists(os.path.join(self.srv, "logs")))
        fin = json.loads(self.leer_en("e.json", donde=self.nova))
        self.assertEqual((fin["ok"], fin["cambio"], fin["mods_fallidos"], fin["ram_mb"]), (True, True, ["huerfano-1.0.jar", "mio.jar", "solo-viejo-1.0.jar"], 3072))
        self.assertEqual(self.leer_en("world", "region", "r.0.0.mca", donde=fin["anterior"]), "tierra")          # la copia de antes, intacta

    def test_si_no_prende_vuelven_la_version_y_el_mundo(self):
        antes, self.prende = self.foto(), False
        with self.assertRaises(SystemExit):
            self.instalar()
        self.assertEqual(self.foto(), antes)
        self.assertEqual((json.loads(self.leer_en("arranque.json", donde=self.nova))["args"], json.loads(self.leer_en("config.json", donde=self.nova))["servidor"]["version"], self.prendido), (["viejo"], "1.21.1", True))
        self.assertIn("Tu servidor de antes quedó como estaba", json.loads(self.leer_en("e.json", donde=self.nova))["error"])

    def test_un_mod_danado_deja_todo_como_estaba(self):
        antes = self.foto()
        self.tienda.danar("api-2.0.jar")
        with self.assertRaises(SystemExit):
            self.instalar()
        self.assertEqual((self.foto(), self.prendido), (antes, True))

    def test_bajar_de_version_no_apaga_nada(self):
        antes = self.foto()
        with self.assertRaises(SystemExit):
            self.instalar(version="1.20.1")
        self.assertEqual((self.foto(), self.prendido), (antes, True))
        self.assertIn("no se puede bajar", json.loads(self.leer_en("e.json", donde=self.nova))["error"])

    def test_de_paper_a_vanilla_el_nether_vuelve_al_mundo(self):
        shutil.rmtree(self.srv)
        self.carpeta({**self.paper(), "eula.txt": "eula=true"}, "srv")
        self.escribir(os.path.join(self.nova, "config.json"), {"servidor": {"tipo": "paper", "version": "1.20.4"}})
        self.instalar("vanilla", "1.20.4")
        self.assertEqual(self.leer_en("world", "DIM-1", "region", "r.0.0.mca"), "fuego")
        self.assertTrue(os.path.isfile(os.path.join(self.srv, "plugins", "luckperms-1.0.jar")))


@unittest.skipUnless(WINDOWS, "la casa de mentira maneja el servidor solo en Windows")
class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.casa = Casa()
        cls.addClassCleanup(cls.casa.borrar)

    def setUp(self):
        self.casa.entrar(self)
        self.S = self.casa.S

    def pedir(self, **d):
        return self.S.accion({"tipo": "cambiar_version", "servidor": "vanilla", "version": "1.21.11", **d})

    def test_primero_se_revisa_y_luego_un_respaldo_obligatorio(self):
        crear, orden = self.casa.modulos["crear"], []
        instalar = mock.patch.object(crear, "_instalar_windows", side_effect=lambda op: orden.append(op) or (0, "Empezó la instalación."))
        with instalar:
            for malo in ({"version": "1.20.1"}, {"servidor": "otro"}, {"version": "../x"}, {"version": "1.21.1", "servidor": "fabric"}):
                with self.subTest(malo), self.assertRaises((ValueError, RuntimeError)):
                    self.pedir(**malo)
            self.assertEqual((orden, os.path.isdir(os.path.join(self.casa.raiz, "respaldos"))), ([], False))
            self.pedir()
        self.assertTrue(orden[0]["cambiar"])
        self.assertEqual(len([n for n in os.listdir(os.path.join(self.casa.raiz, "respaldos")) if n.endswith(".tar.gz")]), 1)

    def test_sin_respaldo_no_se_cambia(self):
        crear = self.casa.modulos["crear"]
        with open(os.path.join(self.casa.raiz, "respaldos"), "w"):
            self.addCleanup(os.remove, os.path.join(self.casa.raiz, "respaldos"))
        with mock.patch.object(crear, "_instalar_windows") as instalar, self.assertRaisesRegex(RuntimeError, "no se cambió nada"):
            self.pedir()
        instalar.assert_not_called()


class Pantallas(pi.ConNavegador):
    def test_solo_versiones_iguales_o_mas_nuevas_y_se_ve_cada_mod(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, EN_CAMBIO)
            g.p.locator(".version-grupo[data-estado=apaga]", has_text="mi-mod-1.0.jar").wait_for()
            versiones = g.p.locator(".inst-ver").evaluate_all("x => x.map(e => e.dataset.v)")
            self.assertEqual((versiones[0], versiones[-1]), (MC, "1.20.4"))
            g.tocar(".inst-pie .btn.grande")
            aviso = g.p.locator("#modal").inner_text()          # hay gente jugando y un mod se apaga: se pregunta
            self.assertIn("Los que estén jugando saldrán del servidor.", aviso)
            self.assertIn("Se apagan los mods que no sirven en esa versión.", aviso)
            self.assertEqual(g.problemas(), [])
            g.tocar("#modal .btn:has-text('Cancelar')")
            self.assertEqual(p.enviadas("/api/accion"), [])
            pi.andar(g, (".inst-pie .btn.grande", "#modal .botones .btn:last-child"))
            pedido, = p.enviadas("/api/accion")
            self.assertEqual({k: pedido[k] for k in ("tipo", "servidor", "version")}, {"tipo": "cambiar_version", "servidor": "fabric", "version": MC})
            self.assertEqual(g.problemas(), [])

    def test_sin_nadie_jugando_y_sin_perder_nada_no_pregunta(self):
        with Panel(servidor="apagado") as p, self.navegador.abrir(p) as g:
            pi.andar(g, EN_CAMBIO)
            g.p.evaluate("() => { CambioVersion.plan.mods = []; }")
            g.tocar(".inst-pie .btn.grande")
            self.assertEqual([x["tipo"] for x in p.enviadas("/api/accion")], ["cambiar_version"])

    def test_la_misma_no_se_puede_y_otro_tipo_avisa(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, (*EN_CAMBIO, ".inst-ver[data-v='1.20.4']"))
            self.assertTrue(g.p.locator(".inst-pie .btn.grande").is_disabled())
            g.tocar(".inst-tipo[data-tipo=vanilla]")
            g.p.locator(".alerta.CRITICO", has_text="Tus mods dejan de funcionar").wait_for()
            self.assertTrue(g.p.locator(".inst-pie .btn.grande").is_enabled())
            pi.andar(g, (pi.menu("inicio"), *pi.ajuste("version"), pi.pc_de_uno_solo, "[data-cat=version] .ctl-boton:nth-child(2)"))          # el asistente de crear no se queda en "cambiar"
            g.p.locator(".inst-jugar").wait_for()


if __name__ == "__main__":
    unittest.main()
