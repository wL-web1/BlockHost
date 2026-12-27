# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Traer un servidor o un mundo que ya existe: se copia solo lo que hace falta, el original no cambia y un mundo nunca baja de version."""
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
for carpeta in (os.path.join(AQUI, "falso"), AQUI, os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "minipc")):
    sys.path.insert(0, carpeta)
from falso import minecraft  # noqa: E402
from falso.panel import Panel  # noqa: E402
from pruebas.falso.casa import WINDOWS, Casa  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
import traer  # noqa: E402
from tienda import Tienda, de_paper, jar  # noqa: E402

with mock.patch.object(sys, "argv", ["instalar_servidor.py", "--windows", "opciones.json"]):
    import instalar_servidor as I  # noqa: E402


def nivel(version="1.21.1", nombre="world", marca="vanilla", semilla="7"):
    """bytes de un level.dat de esa version."""
    raiz = minecraft.nivel_nuevo({**minecraft.PROPS_BASE, "level-name": nombre, "level-seed": semilla}, "1.21.1")
    raiz["Data"][1]["Version"][1]["Name"] = (8, version)
    raiz["Data"][1]["ServerBrands"] = (9, [(8, marca)])
    with tempfile.TemporaryDirectory() as t:
        minecraft.escribir_nivel(os.path.join(t, "level.dat"), raiz)
        with open(os.path.join(t, "level.dat"), "rb") as f:
            return f.read()


def mundo(base, version="1.21.1", **mas):
    return {f"{base}/level.dat": nivel(version, **mas), f"{base}/region/r.0.0.mca": b"tierra", f"{base}/playerdata/a.dat": b"ana", f"{base}/session.lock": b"x"}


PROPS = "#Minecraft\nmotd=\\u00a7aLos \\u00a7lprimos\nserver-port=40123\nrcon.password=secreta\nenable-rcon=true\nlevel-name=mundo\\ de ana\npvp=false\nmax-players=33\nonline-mode=true\nwhite-list=true\ndifficulty=hard\n"


SIN_PROGRAMA = ("versions/", "libraries/", "logs/", "server.jar", "paper.jar")          # lo que un respaldo no trae


class ConEjemplos(unittest.TestCase):
    def setUp(self):
        self.tienda = Tienda(self)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def zip(self, archivos, nombre="ejemplo.zip"):
        ruta = os.path.join(self.tmp, nombre)
        with open(ruta, "wb") as f:
            f.write(jar(archivos))
        return ruta

    def respaldo(self, archivos, nombre="traer.zip"):          # como lo hace BlockDeck; lo que se sube se llama asi
        ruta = os.path.join(self.tmp, nombre)
        with tarfile.open(ruta, "w:gz") as t:
            for r, datos in archivos.items():
                datos = datos if isinstance(datos, bytes) else datos.encode("utf-8")
                i = tarfile.TarInfo(f"minecraft-server/{r}")
                i.size = len(datos)
                t.addfile(i, io.BytesIO(datos))
        return ruta

    def carpeta(self, archivos, nombre="ejemplo"):
        ruta = os.path.join(self.tmp, nombre)
        for r, datos in archivos.items():
            destino = os.path.join(ruta, *r.split("/"))
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            with open(destino, "wb") as f:
                f.write(datos if isinstance(datos, bytes) else datos.encode("utf-8"))
        return ruta

    def vanilla(self):
        return {"server.properties": PROPS, "server.jar": jar({"version.json": {"id": "1.21.1"}}), "versions/1.21.1/server-1.21.1.jar": b"jar", "eula.txt": "eula=true", "start.bat": "java -jar server.jar",
                "whitelist.json": json.dumps([{"uuid": "u-ana", "name": "Ana"}]), "ops.json": "[]", "logs/latest.log": "x", **mundo("mundo de ana"), "mundo de ana/datapacks/truco.exe": b"MZ"}

    def paper(self, version="1.20.4"):
        self.tienda.publicar("luckperms", tipo="plugin", loaders=("paper",))
        with open(os.path.join(self.tienda.carpeta, "luckperms-1.0.jar"), "rb") as f:
            conocido = f.read()
        return {"server.properties": PROPS.replace("mundo\\ de ana", "world").replace("online-mode=true", "online-mode=false").replace("white-list=true", "white-list=false"),
                "version_history.json": json.dumps({"currentVersion": f"git-Paper-450 (MC: {version})"}), "paper.jar": b"jar", "bukkit.yml": "a: 1", "spigot.yml": "b: 1", "config/paper-global.yml": "c: 1",
                "plugins/luckperms-1.0.jar": conocido, "plugins/MiPlugin-1.0.jar": de_paper("MiPlugin"), "plugins/MiPlugin/config.yml": "d: 1", "plugins/MiPlugin/libs/raro.jar": b"jar", "plugins/abre.exe": b"MZ",
                **mundo("world", version), **mundo("world_nether", version), "world_nether/DIM-1/region/r.0.0.mca": b"fuego", **mundo("world_the_end", version), **mundo("creativo", version)}

    def puestos(self, carpeta):
        return sorted(os.path.relpath(os.path.join(r, a), carpeta).replace(os.sep, "/") for r, _, aa in os.walk(carpeta) for a in aa)


class QueEs(ConEjemplos):
    def ver(self, ruta):
        d = traer.mirar(ruta)
        return d["clase"], d["tipo"], d["version"], d["mundos"]

    def test_los_ejemplos(self):
        self.assertEqual(self.ver(self.carpeta(self.vanilla())), ("servidor", "vanilla", "1.21.1", ["mundo_de_ana"]))
        self.assertEqual(self.ver(self.zip(self.paper())), ("servidor", "paper", "1.20.4", ["world", "creativo"]))
        # un zip con carpetas dentro, como los que hace Windows al comprimir una carpeta
        dentro = {f"Descargas/mi server/{r}": d for r, d in self.vanilla().items()}
        self.assertEqual(self.ver(self.zip(dentro)), ("servidor", "vanilla", "1.21.1", ["mundo_de_ana"]))
        # el mundo ya lo abrio una version mas nueva que la que dice el servidor: manda el mundo
        self.assertEqual(self.ver(self.zip({**self.vanilla(), **mundo("mundo de ana", "1.21.4")})), ("servidor", "vanilla", "1.21.4", ["mundo_de_ana"]))

    def test_un_mundo_suelto(self):
        self.assertEqual(self.ver(self.zip(mundo("Mi mundo", nombre="Casa de Ana", marca="fabric"))), ("mundo", "fabric", "1.21.1", ["world"]))
        self.assertEqual(self.ver(self.zip({r[2:]: d for r, d in mundo("m").items()})), ("mundo", "vanilla", "1.21.1", ["world"]))          # sin carpeta, como los de Aternos
        self.assertEqual(traer.mirar(self.zip(mundo("x", nombre="Casa de Ana")))["nombre"], "Casa de Ana")

    def test_que_avisa(self):
        d = traer.mirar(self.zip(self.paper()))
        self.assertEqual((d["nombre"], d["mods"], d["sin_revisar"], d["sin_cuenta"], d["abierto"]), ("Los primos", 2, ["MiPlugin-1.0.jar"], True, True))
        d = traer.mirar(self.zip(self.vanilla()))
        self.assertEqual((d["mods"], d["sin_cuenta"], d["abierto"]), (0, False, False))

    def test_programa_y_version_por_sus_archivos(self):
        m = mundo("world", "1.20.1")
        for archivos, esperado in (({"libraries/net/minecraftforge/forge/1.20.1-47.2.0/a.jar": b""}, ("forge", "1.20.1", "47.2.0")), ({"libraries/net/neoforged/neoforge/21.1.77/a.jar": b""}, ("neoforge", "1.21.1", "21.1.77")),
                                   ({"fabric-server-launch.jar": b"", "mods/x.txt": b""}, ("fabric", "1.20.1", "")), ({"purpur.yml": "", "purpur-1.20.4-2100.jar": b""}, ("purpur", "1.20.4", "")),
                                   ({".novamc-version": "1.20.6\n"}, ("vanilla", "1.20.6", "")), ({}, ("vanilla", "1.20.1", ""))):
            with self.subTest(esperado):
                d = traer.mirar(self.zip({"server.properties": "motd=x\n", **m, **archivos}))
                self.assertEqual((d["tipo"], d["version"], d["loader"]), esperado)

    def test_lo_que_no_sirve_lo_dice(self):
        bedrock = {"m/level.dat": b"\x0a\x00\x00\x00", "m/db/CURRENT": b"x"}
        for archivos, frase in (({"foto.png": b"x"}, "no hay un servidor"), (bedrock, "Bedrock"), ({"m/level.dat": b"basura"}, "dañado"), ({**mundo("a"), **mundo("b")}, "varios mundos"),
                                ({"a/server.properties": "x=1", "b/server.properties": "x=1"}, "varios servidores"), (mundo("a", "25w14a"), "versión de prueba"), (mundo("a", ""), "muy vieja"),
                                ({"../../fuera.txt": b"x", **mundo("a")}, "no es seguro"), ({"C:/fuera.txt": b"x", **mundo("a")}, "no es seguro")):
            with self.subTest(frase), self.assertRaisesRegex(ValueError, frase):
                traer.mirar(self.zip(archivos))
        with open(os.path.join(self.tmp, "a.zip"), "wb") as f:
            f.write(b"hola")
        with self.assertRaisesRegex(ValueError, "no es un .zip"):
            traer.mirar(f.name)


class Copiar(ConEjemplos):
    def poner(self, ruta, tipo, version, **mas):
        destino = tempfile.mkdtemp(dir=self.tmp)
        return traer.poner(ruta, destino, tipo, version, **mas), destino

    def test_vanilla_sin_programas_ni_claves(self):
        origen = self.carpeta(self.vanilla())
        antes = self.puestos(origen)
        r, destino = self.poner(origen, "vanilla", "1.21.1")
        self.assertEqual(self.puestos(destino), ["mundo_de_ana/level.dat", "mundo_de_ana/playerdata/a.dat", "mundo_de_ana/region/r.0.0.mca", "ops.json", "whitelist.json"])
        self.assertEqual((r["mundo"], r["ajustes"]), ("mundo_de_ana", {"motd": "\\u00a7aLos \\u00a7lprimos", "pvp": "false", "max-players": "33", "difficulty": "hard"}))
        self.assertEqual(self.puestos(origen), antes)

    def test_paper_apaga_lo_que_nadie_reviso(self):
        ruta = self.zip(self.paper())
        r, destino = self.poner(ruta, "paper", "1.20.4")
        hay = self.puestos(destino)
        self.assertEqual([a for a in hay if a.endswith((".jar", ".exe"))], ["plugins-desactivados/MiPlugin-1.0.jar", "plugins/luckperms-1.0.jar"])
        self.assertEqual(r["apartados"], ["MiPlugin-1.0.jar"])
        for a in ("bukkit.yml", "config/paper-global.yml", "plugins/MiPlugin/config.yml", "world_nether/DIM-1/region/r.0.0.mca", "creativo/level.dat"):
            self.assertIn(a, hay)
        r, destino = self.poner(ruta, "paper", "1.20.4", confio=True)
        self.assertEqual((r["apartados"], [a for a in self.puestos(destino) if a.endswith(".jar")]), ([], ["plugins/MiPlugin-1.0.jar", "plugins/luckperms-1.0.jar"]))

    def test_el_nether_de_paper_vuelve_dentro_del_mundo(self):
        tres = {**mundo("Mapa/world"), **mundo("Mapa/world_nether"), "Mapa/world_nether/DIM-1/region/r.0.0.mca": b"fuego"}
        _, destino = self.poner(self.zip(tres), "vanilla", "1.21.1")
        self.assertIn("world/DIM-1/region/r.0.0.mca", self.puestos(destino))
        self.assertFalse(os.path.exists(os.path.join(destino, "world_nether")))
        _, destino = self.poner(self.zip(tres), "paper", "1.21.1")
        self.assertIn("world_nether/DIM-1/region/r.0.0.mca", self.puestos(destino))

    def test_un_mundo_mas_nuevo_no_se_abre_en_un_servidor_mas_viejo(self):
        ruta = self.zip(mundo("a", "1.21.4"))
        with self.assertRaisesRegex(ValueError, "no se puede bajar de versión"):
            self.poner(ruta, "vanilla", "1.21.1")
        self.poner(ruta, "vanilla", "1.21.4")
        self.poner(ruta, "vanilla", "26.1")

    def test_sin_espacio_no_se_empieza(self):
        with mock.patch.object(traer.shutil, "disk_usage", return_value=mock.Mock(free=1000)), self.assertRaisesRegex(ValueError, "No hay espacio"):
            self.poner(self.zip(mundo("a")), "vanilla", "1.21.1")

    def test_un_zip_que_miente_sobre_su_tamano(self):
        ruta = self.zip(mundo("a"))
        with mock.patch.object(traer.Zip, "abrir", lambda s, r: io.BytesIO(b"x" * 5000)), self.assertRaisesRegex(ValueError, "dañado"):
            with traer.fuente(ruta) as f:
                traer._copiar(f, [("r.mca", "a/region/r.0.0.mca", True)], tempfile.mkdtemp(dir=self.tmp), lambda pct: None)


class Instalar(ConEjemplos):
    def setUp(self):
        super().setUp()
        self.dir, self.nova = os.path.join(self.tmp, "srv"), os.path.join(self.tmp, "nova")
        os.makedirs(self.nova)
        nada = lambda *a, **k: None
        for nombre, valor in (("DIR", self.dir), ("NOVA", self.nova), ("COMUN", self.nova), ("HOME", self.tmp), ("LOG", os.path.join(self.nova, "i.log")), ("ESTADO", os.path.join(self.nova, "e.json")),
                              ("OPCIONES", os.path.join(self.nova, "o.json")), ("PW", None), ("SYSTEMD", os.path.join(self.tmp, "systemd")), ("java_de_mojang", lambda v: (21, {})), ("preparar_java", lambda n: ("java", n)),
                              ("descargar_vanilla", lambda v, i: (["server.jar"], "")), ("descargar_paper", lambda v, l: (["paper.jar"], "232")), ("leer_json", mock.Mock(side_effect=OSError)),
                              ("_arranque_windows", nada), ("_esperar_windows", nada), ("_ram_total_windows", lambda: 16384), ("uuid_de", lambda n: ("u-" + n.lower(), n))):
            p = mock.patch.object(I, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def instalar(self, **op):
        with open(I.OPCIONES, "w", encoding="utf-8") as f:
            json.dump({"eula": True, "motd": "Los primos", **op}, f)
        I.main()
        with open(os.path.join(self.dir, "server.properties"), encoding="ascii") as f:
            return dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)

    def test_un_servidor_sigue_como_estaba_con_puertos_y_claves_nuevos(self):
        ruta = self.zip(self.vanilla())
        props = self.instalar(tipo="vanilla", version="1.21.1", jugador="Beto", traer={"ruta": ruta, "borrar": True})
        self.assertEqual({k: props[k] for k in ("level-name", "pvp", "max-players", "difficulty", "motd", "white-list", "online-mode")},
                         {"level-name": "mundo_de_ana", "pvp": "false", "max-players": "33", "difficulty": "hard", "motd": "\\u00a7aLos \\u00a7lprimos", "white-list": "true", "online-mode": "true"})
        self.assertNotEqual((props["server-port"], props["rcon.password"]), ("40123", "secreta"))
        with open(os.path.join(self.dir, "whitelist.json"), encoding="utf-8") as f:
            self.assertEqual([x["name"] for x in json.load(f)], ["Ana", "Beto"])
        self.assertFalse(os.path.exists(ruta))          # era la copia que mando BlockDeck

    def test_el_nombre_que_escribe_la_persona_manda_y_lleva_acentos(self):
        origen = self.carpeta(self.vanilla())
        props = self.instalar(tipo="vanilla", version="1.21.1", motd="Año ñandú", traer={"ruta": origen})
        self.assertEqual(props["motd"], "A\\u00f1o \\u00f1and\\u00fa")
        self.assertTrue(os.path.isfile(os.path.join(origen, "server.properties")))

    def test_si_el_mundo_es_mas_nuevo_termina_con_una_frase(self):
        with self.assertRaises(SystemExit):
            self.instalar(tipo="vanilla", version="1.20.1", traer={"ruta": self.zip(mundo("a", "1.21.1"))})
        with open(I.ESTADO, encoding="utf-8") as f:
            self.assertIn("no se puede bajar de versión", json.load(f)["error"])


@unittest.skipUnless(WINDOWS, "usa el Minecraft de mentira como proceso, y eso lo maneja BlockDeck solo en Windows")
class UnMundoMas(ConEjemplos):
    @classmethod
    def setUpClass(cls):
        cls.casa = Casa()
        cls.addClassCleanup(cls.casa.borrar)

    def setUp(self):
        super().setUp()
        self.casa.entrar(self)
        self.S, self.T = self.casa.S, self.casa.modulos["traidos"]
        self.addCleanup(self.T.limpiar)

    def subir(self, archivos):
        datos = jar(archivos)
        return self.T.recibir(io.BytesIO(datos), len(datos))

    def test_entra_en_la_lista_y_no_deja_restos(self):
        self.subir(mundo("Mi mundo", "1.20.1"))
        codigo, msg = self.S.accion({"tipo": "mundo_traer", "nombre": "aldea"})
        self.assertEqual(codigo, 0)
        self.assertIn("ya no se puede abrir en la de antes", msg)
        self.assertEqual(self.casa.leer("aldea", "region", "r.0.0.mca"), "tierra")
        self.assertIn("aldea", [m["nombre"] for m in self.S._gm("info")["mundos"]])
        self.assertFalse(os.path.exists(self.casa.ruta(".trayendo")) or os.path.exists(self.T.SUBIDO))
        with self.assertRaisesRegex(ValueError, "Elige otra vez"):
            self.S.accion({"tipo": "mundo_traer", "nombre": "otra"})

    def test_lo_que_no_se_puede(self):
        os.makedirs(self.casa.ruta("ya-esta"))
        self.subir(mundo("m"))
        for nombre, frase in (("ya-esta", "Ya existe"), ("../x", "no sirve")):
            with self.subTest(nombre), self.assertRaisesRegex((ValueError, RuntimeError), frase):
                self.S.accion({"tipo": "mundo_traer", "nombre": nombre})
        self.subir(mundo("m", "1.21.11"))
        with self.assertRaisesRegex(RuntimeError, "no se puede bajar de versión"):
            self.S.accion({"tipo": "mundo_traer", "nombre": "nuevo"})
        self.assertFalse(os.path.exists(self.casa.ruta("nuevo")) or os.path.exists(self.casa.ruta(".trayendo")))

    def test_crear_comprueba_antes_de_tocar_nada(self):
        self.subir({"server.properties": PROPS, **mundo("mundo de ana")})
        pedir = {"tipo": "instalar_servidor", "eula": True, "servidor": "vanilla", "version": "1.21.1", "reemplazar": True, "traer": {"confio": False}}
        with mock.patch.object(self.casa.modulos["crear"], "_empezar", return_value=(0, "")) as empezar:
            for malo in ({"version": "1.20.1"}, {"servidor": "paper"}, {"traer": "x"}):
                with self.subTest(malo), self.assertRaises(ValueError):
                    self.S.accion({**pedir, **malo})
            empezar.assert_not_called()
            self.S.accion(pedir)
        op = empezar.call_args.args[0]
        self.assertEqual((op["traer"], op["mods"]), ({"confio": False, "ruta": self.T.SUBIDO, "borrar": True}, []))

    def test_una_carpeta_se_manda_comprimida_a_otra_pc(self):
        self.T._ver(self.carpeta(mundo("Mi mundo")))
        mandado = {}

        def subir(origen, destino):
            with zipfile.ZipFile(origen) as z:
                mandado.update({destino: sorted(z.namelist())})
        sesion = mock.Mock(modo="remoto", subir=subir, en_casa=lambda *p: "/".join(p))
        with mock.patch.object(self.T, "SESION", sesion):
            self.assertEqual(self.T.mandar(), "")
        self.assertEqual(mandado, {"BlockHost/traer.zip": sorted(mundo("Mi mundo"))})
        self.assertFalse(os.path.exists(self.T.SUBIDO))

    def test_sin_ventana_se_pide_un_zip(self):
        with self.assertRaisesRegex(ValueError, r"\.zip"):
            self.T.carpeta()


ZIP = {"name": "server.zip", "mimeType": "application/zip", "buffer": b"PK de mentira"}
TRAER = ".btn:has-text('Traer un servidor o un mundo')"


class Pantallas(pi.ConNavegador):
    def test_crear_con_lo_que_ya_tenias(self):
        with Panel(servidor="sin crear", vacio=True) as p, self.navegador.abrir(p) as g:
            g.tocar(TRAER)
            g.p.locator("#pag-instalar input[type=file]").set_input_files(ZIP)
            g.p.locator(".inst-resumen b", has_text="Minecraft 1.20.4").wait_for()
            self.assertEqual(g.p.locator(".inst-ficha input").input_value(), "Aldea de Ana")
            self.assertEqual(g.p.locator("summary:has-text('Cambiar la versión')").count(), 0)
            pi.andar(g, ("#traerConfio", "#instEula", ".inst-pie .btn.grande"))
            pedido, = [x for x in p.enviadas("/api/accion") if x["tipo"] == "instalar_servidor"]
            self.assertEqual((pedido["servidor"], pedido["version"], pedido["traer"]), ("paper", "1.20.4", {"confio": True}))
            self.assertEqual(g.problemas(), [])

    def test_atras_y_elegir_otra_cosa_lo_olvida(self):
        with Panel(servidor="sin crear", vacio=True) as p, self.navegador.abrir(p) as g:
            pi.andar(g, (TRAER, ".btn:has-text('Elegir una carpeta')", ".inst-pie .btn:has-text('Atrás')", ".inst-pie .btn:has-text('Atrás')", ".inst-tarjeta[data-jugar=normal]", "#instEula", ".inst-pie .btn.grande"))
            pedido, = [x for x in p.enviadas("/api/accion") if x["tipo"] == "instalar_servidor"]
            self.assertNotIn("traer", pedido)

    def test_si_no_sirve_lo_dice_y_se_puede_elegir_otro(self):
        with Panel(servidor="sin crear", vacio=True) as p, self.navegador.abrir(p) as g:
            p.fallar("/api/traer/carpeta", 400, traer.NO_ES)
            g.esperados.add("/api/traer/carpeta")
            pi.andar(g, (TRAER, ".btn:has-text('Elegir una carpeta')"))
            g.p.locator(".alerta.AVISO", has_text="no hay un servidor").wait_for()
            p.sanar("/api/traer/carpeta")
            g.tocar(".btn:has-text('Elegir una carpeta')")
            g.p.locator(".inst-resumen").wait_for()

    def test_traer_un_mundo_desde_mundos(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, (pi.menu("mundo"), ".btn:has-text('Traer mundo')", "#modal .btn:has-text('Elegir una carpeta')"))
            g.p.locator("#modal input[type=text]").wait_for()
            self.assertEqual(g.p.locator("#modal input[type=text]").input_value(), "Aldea_de_Ana")
            g.tocar("#modal .botones .btn:last-child")
            self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "mundo_traer", "nombre": "Aldea_de_Ana"}])
            self.assertEqual(g.problemas(), [])

    def test_lo_que_llega_tarde_no_contesta_otra_ventana(self):
        """Se cancela mientras mira la carpeta y se abre Borrar mundo: la respuesta de antes no puede aceptar el borrado."""
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("""() => { const de = window.fetch;          // la respuesta espera a que la prueba la suelte
                window.fetch = (ruta, op) => ruta === "/api/traer/carpeta" ? new Promise(s => { window.soltar = s; }).then(() => de(ruta, op)) : de(ruta, op); }""")
            pi.andar(g, (pi.menu("mundo"), ".btn:has-text('Traer mundo')"))
            g.p.click("#modal .btn:has-text('Elegir una carpeta')")
            g.p.locator("#modal .btn:has-text('Cancelar')").click()
            g.p.wait_for_function("!ventanaAbierta()")
            g.p.evaluate("() => { PAGINAS.mundos.borrar({ nombre: 'world', mb: 90 }); }")
            with g.p.expect_response("**/api/traer/carpeta"):
                g.p.evaluate("() => soltar()")
            g.quieta()
            self.assertEqual(g.p.locator("#modal h2").inner_text(), "Borrar mundo")
            self.assertTrue(g.p.evaluate("ventanaAbierta()"))
            self.assertEqual(p.enviadas("/api/accion"), [])

    def test_abrir_una_ventana_encima_cancela_la_de_abajo(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("""() => { window.r = []; confirmar("Una", "1").then(v => r.push(["una", v])); confirmar("Otra", "2").then(v => r.push(["otra", v])); }""")
            self.assertEqual((g.p.evaluate("r"), g.p.locator("#modal h2").inner_text()), ([["una", None]], "Otra"))
            g.p.keyboard.press("Escape")
            g.p.wait_for_function("!ventanaAbierta()")
            self.assertEqual(g.p.evaluate("r"), [["una", None], ["otra", None]])


class PruebaRespaldo(ConEjemplos):
    """Crear un servidor desde un respaldo de BlockDeck, en otra PC."""

    def test_se_reconoce_y_se_copia_completo(self):
        for hacer, tipo, version in ((self.vanilla, "vanilla", "1.21.1"), (self.paper, "paper", "1.20.4")):
            with self.subTest(tipo=tipo):
                archivos = {r: d for r, d in hacer().items() if not r.startswith(SIN_PROGRAMA)}
                ruta = self.respaldo(archivos)
                info = traer.mirar(ruta)
                self.assertEqual((info["clase"], info["tipo"], info["version"]), ("servidor", tipo, version))
                destino = os.path.join(self.tmp, "nuevo-" + tipo)
                os.makedirs(destino)
                r = traer.poner(ruta, destino, tipo, version)
                with open(os.path.join(destino, r["mundo"], "region", "r.0.0.mca"), "rb") as f:
                    self.assertEqual(f.read(), b"tierra")
                self.assertFalse(os.path.exists(os.path.join(destino, r["mundo"], "session.lock")))
                self.assertNotIn("rcon.password", r["ajustes"])

    def test_el_tipo_lo_dice_el_mundo(self):
        for marca in ("neoforge", "forge", "quilt", "fabric"):
            archivos = {"server.properties": "level-name=world\n", ".novamc-version": "1.21.1", "mods/a.jar": b"jar", **mundo("world", marca=marca)}
            with mock.patch.object(traer, "_de_modrinth", lambda h: set()):
                self.assertEqual(traer.mirar(self.respaldo(archivos))["tipo"], marca)

    def test_uno_danado_o_con_trampa_no_entra(self):
        ruta = self.respaldo(self.vanilla())
        with open(ruta, "r+b") as f:
            f.truncate(os.path.getsize(ruta) // 2)
        with self.assertRaisesRegex(ValueError, "dañado"):
            traer.mirar(ruta)
        with tarfile.open(ruta, "w:gz") as t:
            i = tarfile.TarInfo("../../fuera.txt")
            i.size = 1
            t.addfile(i, io.BytesIO(b"x"))
        with self.assertRaisesRegex(ValueError, "no es seguro"):
            traer.mirar(ruta)


if __name__ == "__main__":
    unittest.main()
