"""El motor de cambios de punta a punta: prender, apagar, cambios con reinicio, mundos, mods, lista blanca y respaldos.

Motor        usa el Minecraft de mentira (falso/minecraft.py) como proceso de verdad. Solo en Windows, donde BlockHost lo
             maneja directo; en Linux lo haria systemd.
Reglas       la logica (validar_cambio, aplicar_paso, ejecutar_cambios) con una PC Linux de mentira. En los dos sistemas.
Falso        que el Minecraft de mentira hable el protocolo de verdad. En los dos sistemas.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.falso import minecraft as falso  # noqa: E402
from pruebas.falso.casa import APP, MINECRAFT, WINDOWS, Casa  # noqa: E402

casa = None
LISTA = "novamc-lista-blanca.json"


def setUpModule():
    global casa
    casa = Casa()


def tearDownModule():
    casa.borrar()


def foto(carpeta, sin=("session.lock",)):
    """{ruta: contenido} de todos los archivos, para comparar un antes y un despues."""
    res = {}
    for raiz, _, archivos in os.walk(carpeta):
        for a in archivos:
            if a not in sin:
                with open(os.path.join(raiz, a), "rb") as f:
                    res[os.path.relpath(os.path.join(raiz, a), carpeta)] = f.read()
    return res


def crear_mundo(nombre, semilla="7"):
    os.makedirs(casa.ruta(nombre))
    falso.escribir_nivel(casa.ruta(nombre, "level.dat"),
                         falso.nivel_nuevo({**falso.PROPS_BASE, "level-name": nombre, "level-seed": semilla}, "1.21.1"))


def escribir_lista(ruta, *nombres):
    with open(casa.ruta(ruta), "w", encoding="utf-8") as f:
        json.dump([{"uuid": falso.uuid_de(n), "name": n} for n in nombres], f, indent=2)


def nombres(ruta):
    return sorted(e["name"] for e in json.loads(casa.leer(*ruta.split("/"))))


class Base(unittest.TestCase):
    def setUp(self):
        casa.entrar(self)
        self.S, self.W = casa.S, casa.W
        for modulo, nombre, valor in ((self.S, "PASO_ARRANQUE_WIN_S", 0.2), (self.S, "PASO_ARRANQUE_S", 0), (self.S, "AVISO_S", 0),
                                      (self.W, "PASO_APAGADO_S", 0.05)):
            p = mock.patch.object(modulo, nombre, valor)
            p.start()
            self.addCleanup(p.stop)


@unittest.skipUnless(WINDOWS, "BlockHost maneja el proceso de Java directamente solo en Windows; en Linux lo hace systemd")
class Motor(Base):
    def prender(self):
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "start"})
        self.assertTrue(self.S.servidor_arranca(20), "el Minecraft de mentira no prendio")
        casa.esperar(lambda: "RCON running" in casa.leer("logs", "latest.log"))

    def cambiar(self, tipo, **datos):
        return self.S.accion({"tipo": tipo, **datos})

    def en_linea(self):
        return casa.N.ping_minecraft("127.0.0.1", casa.puerto).get("en_linea")

    def test_prender_y_apagar(self):
        casa.falso(jugadores=["Ana"])
        self.prender()
        e = self.S.estado_windows()
        self.assertEqual(e["servicios"]["minecraft"]["estado"], "active (running)")
        self.assertTrue(e["minecraft"]["estado"]["en_linea"], e["minecraft"]["estado"])
        self.assertEqual(e["minecraft"]["estado"]["nombres"], ["Ana"])
        self.assertIn("There are 1 of a max of 10 players online: Ana", self.S._rcon("list"))
        pid = casa.vivos()[0].pid
        self.cambiar("servicio", nombre="minecraft", accion="start")          # prender dos veces no abre otro
        self.assertEqual([p.pid for p in casa.vivos()], [pid])
        self.cambiar("servicio", nombre="minecraft", accion="stop")
        self.assertEqual(casa.vivos(), [])
        self.assertIn("All dimensions are saved", casa.leer("logs", "latest.log"))
        e = self.W.estado()
        self.assertEqual((e["activo"], e["parado"], e["caido"]), (False, True, False))

    def test_si_se_cae_solo_el_vigilante_lo_vuelve_a_prender(self):
        casa.falso(caerse_a_los=0.3)
        self.prender()
        casa.esperar(lambda: self.W.estado()["caido"])
        self.assertEqual(self.S.diagnostico()["servicio"]["activo"], "failed")
        casa.falso()
        with mock.patch.object(self.W, "opciones", return_value={**self.W.OPCIONES_DEF, "no_dormir": False, "respaldo_diario": False}):
            self.W.vigilar_paso({"despierta": False})
        self.assertTrue(self.S.servidor_arranca(20))
        self.assertEqual(self.W.estado()["caidas"], 1)

    def test_un_ajuste_reinicia_y_queda_aplicado(self):
        self.prender()
        antes = casa.vivos()[0].pid
        codigo, msg = self.cambiar("ajustes_servidor", cambios={"max-players": "33", "motd": "¡Hola: ñandú!"})
        self.assertEqual(codigo, 0, msg)
        self.assertNotEqual(casa.vivos()[0].pid, antes)
        ping = casa.N.ping_minecraft("127.0.0.1", casa.puerto)
        self.assertEqual((ping["max_jugadores"], ping["motd"]), (33, "¡Hola: ñandú!"))
        # Minecraft reescribio el archivo a su manera; la pantalla de ajustes debe ver el texto que puso la persona
        self.assertEqual(self.S._gm("info")["ajustes"]["motd"], "¡Hola: ñandú!")

    def test_un_mod_que_rompe_se_deshace_solo(self):
        self.prender()
        malo = casa.poner_mod("minimapa", pide=["libreria-x"])
        codigo, msg = self.cambiar("mod_estado", archivo=malo, accion="activar")
        self.assertEqual(codigo, 1)
        self.assertIn("volvió a prender", msg)
        self.assertIn("Activar el mod " + malo, msg)
        self.assertIn("requires any version of libreria-x, which is missing", msg)
        self.assertEqual((casa.mods(), casa.mods("mods-desactivados")), ([], [malo]))
        self.assertTrue(self.en_linea())
        self.assertEqual(len(casa.vivos()), 1)

    def test_diagnostico_explica_el_mod_roto(self):
        casa.poner_mod("minimapa", pide=["libreria-x"], carpeta="mods")
        self.cambiar("servicio", nombre="minecraft", accion="start")
        self.assertFalse(self.S.servidor_arranca(20))
        d = self.S.diagnostico()
        self.assertEqual(d["problemas"][0]["titulo"], "Falta un mod que otro necesita")
        self.assertIn("El mod Minimapa necesita libreria-x para funcionar y no está instalado.", d["problemas"][0]["texto"])
        self.assertEqual(d["servicio"]["activo"], "failed")
        self.assertNotIn(casa.raiz, d["registro"])

    def test_diagnostico_nombra_al_mod_sospechoso(self):
        casa.poner_mod("rompe", carpeta="mods", nombre="Rompe Todo")
        self.cambiar("servicio", nombre="minecraft", accion="start")
        self.assertFalse(self.S.servidor_arranca(20))
        p = self.S.diagnostico()["problemas"][0]
        self.assertEqual(p["id"], "crash")
        self.assertIn("Puede ser culpa de: Rompe Todo", p["texto"])

    def test_varios_cambios_quedan_los_buenos_y_se_quita_el_malo(self):
        self.prender()
        malo = casa.poner_mod("rompe")          # se cae cuando el mundo nuevo ya esta creado
        for tipo, datos in (("ajustes_servidor", {"cambios": {"difficulty": "hard"}}), ("mod_estado", {"archivo": malo, "accion": "activar"}),
                            ("mundo_crear", {"nombre": "Nuevo", "semilla": "42"})):
            self.assertEqual(self.cambiar(tipo, cuando="manual", **datos)[0], 0)
        codigo, msg = self.cambiar("pendientes_aplicar")
        self.assertEqual(codigo, 1)
        aplicado, no_aplicado = msg.split("No se aplicó:")
        self.assertIn("difficulty=hard", aplicado)
        self.assertIn("Crear el mundo 'Nuevo'", aplicado)
        self.assertIn(malo, no_aplicado)
        self.assertEqual((casa.prop("difficulty"), casa.prop("level-name")), ("hard", "Nuevo"))
        self.assertEqual((casa.mods(), casa.mods("mods-desactivados")), ([], [malo]))
        self.assertEqual(self.S._rcon("seed"), "Seed: [42]")

    def test_pendientes_a_mano(self):
        self.prender()
        codigo, msg = self.cambiar("ajustes_servidor", cambios={"pvp": "false"}, cuando="manual")
        self.assertEqual((codigo, msg.startswith("Guardado como pendiente")), (0, True))
        self.S.aplicar_si_vacio()               # los de a mano no se aplican solos
        self.assertEqual((len(self.S._pendientes()), casa.prop("pvp")), (1, None))
        self.assertEqual(self.cambiar("pendientes_aplicar")[0], 0)
        self.assertEqual((self.S._pendientes(), casa.prop("pvp")), ([], "false"))
        self.assertEqual(self.cambiar("pendientes_aplicar"), (0, "No hay cambios pendientes."))

    def test_pendientes_cuando_no_haya_nadie(self):
        casa.falso(jugadores=["Ana"])
        self.prender()
        pid = casa.vivos()[0].pid
        self.cambiar("ajustes_servidor", cambios={"pvp": "false"}, cuando="vacio")
        self.S.aplicar_si_vacio()
        self.assertEqual((len(self.S._pendientes()), casa.vivos()[0].pid), (1, pid))        # Ana sigue jugando
        casa.falso(jugadores=[])
        self.S.aplicar_si_vacio()
        self.assertEqual((self.S._pendientes(), casa.prop("pvp")), ([], "false"))
        self.assertTrue(self.en_linea())

    def test_mundos_con_su_propia_lista_blanca(self):
        escribir_lista("whitelist.json", "Ana")
        self.prender()
        codigo, msg = self.cambiar("mundo_crear", nombre="Amigos", tipo_mundo="plano", semilla="hola", lista="vacia")
        self.assertEqual(codigo, 0, msg)
        d = self.S._gm("detalle", "Amigos")
        self.assertEqual((d["tipo"], d["semilla"], d["version"]), ("plano", str(falso.semilla_de("hola")), "1.21.1"))
        self.assertEqual(nombres("whitelist.json"), [])
        self.assertEqual(self.cambiar("whitelist", op="add", nombre="Beto")[0], 0)
        self.assertEqual(self.cambiar("mundo_cambiar", nombre="world")[0], 0)
        self.assertEqual((nombres("whitelist.json"), nombres("Amigos/" + LISTA)), (["Ana"], ["Beto"]))
        self.assertIn("1 whitelisted player(s): Ana", self.S._rcon("whitelist list"))
        self.assertEqual(self.cambiar("mundo_cambiar", nombre="Amigos")[0], 0)
        self.assertEqual((casa.prop("level-name"), nombres("whitelist.json")), ("Amigos", ["Beto"]))

    def test_un_mundo_danado_no_deja_el_servidor_apagado(self):
        escribir_lista("whitelist.json", "Ana")
        crear_mundo("Roto")
        with open(casa.ruta("Roto", "level.dat"), "wb") as f:
            f.write(b"esto no es un mundo")
        self.prender()
        codigo, msg = self.cambiar("mundo_cambiar", nombre="Roto")
        self.assertEqual(codigo, 1)
        self.assertIn("volvió a prender", msg)
        self.assertEqual((casa.prop("level-name"), nombres("whitelist.json")), ("world", ["Ana"]))
        self.assertTrue(self.en_linea())

    def test_diagnostico_de_un_mundo_danado(self):
        os.makedirs(casa.ruta("world"))
        with open(casa.ruta("world", "level.dat"), "wb") as f:
            f.write(b"esto no es un mundo")
        self.cambiar("servicio", nombre="minecraft", accion="start")
        self.assertFalse(self.S.servidor_arranca(20))
        self.assertEqual(self.S.diagnostico()["problemas"][0]["titulo"], "El mundo parece dañado")

    def test_renombrar_el_mundo_activo_y_duplicarlo_prendido(self):
        self.prender()
        semilla = self.S._rcon("seed")
        self.assertEqual(self.cambiar("mundo_renombrar", nombre="world", nuevo="Casa")[0], 0)
        self.assertEqual((casa.prop("level-name"), os.path.exists(casa.ruta("world")), self.S._rcon("seed")), ("Casa", False, semilla))
        codigo, msg = self.cambiar("mundo_duplicar", origen="Casa", destino="Copia")
        self.assertEqual(codigo, 0, msg)
        self.assertEqual(foto(casa.ruta("Copia")), foto(casa.ruta("Casa")))
        self.assertEqual(self.S._rcon("save-on"), "Saving is already turned on")          # no quedo en pausa

    def test_lista_blanca_prendido_y_apagado(self):
        self.prender()
        self.assertEqual(self.cambiar("whitelist", op="off"), (0, "Lista blanca apagada."))
        self.assertEqual(self.S._rcon("whitelist off"), "Whitelist is already turned off")
        self.assertEqual(self.cambiar("whitelist", op="on"), (0, "Lista blanca prendida."))
        self.assertEqual(self.cambiar("whitelist", op="add", nombre="Ana"), (0, "Added Ana to the whitelist"))
        codigo, msg = self.cambiar("whitelist", op="add", nombre="NoExiste1")
        self.assertEqual((codigo, "no encontró la cuenta 'NoExiste1'" in msg), (1, True))
        self.cambiar("whitelist", op="add", nombre="Beto")
        self.assertEqual(self.cambiar("whitelist", op="remove", nombre="Ana")[0], 0)
        self.assertIn("1 whitelisted player(s): Beto", self.S._rcon("whitelist list"))       # el servidor tambien se entero
        self.cambiar("servicio", nombre="minecraft", accion="stop")
        codigo, msg = self.cambiar("whitelist", op="off")
        self.assertEqual((codigo, casa.prop("white-list")), (0, "false"))
        self.assertIn("Se aplica al prender", msg)
        self.assertEqual(self.cambiar("whitelist", op="remove", nombre="Beto")[0], 0)
        with self.assertRaisesRegex(RuntimeError, "apagado"):
            self.cambiar("whitelist", op="add", nombre="Carla")
        self.prender()
        self.assertEqual(self.S._rcon("whitelist list"), "There are no whitelisted players")
        self.assertEqual(self.S._rcon("whitelist off"), "Whitelist is already turned off")

    def test_respaldo_y_restaurar(self):
        self.prender()
        codigo, msg = self.cambiar("respaldo_ahora")
        self.assertEqual(codigo, 0, msg)
        antes = foto(casa.ruta("world"))
        self.assertEqual(self.S._rcon("save-on"), "Saving is already turned on")
        archivo = self.S.estado_windows()["respaldos"]["ultimo"]
        self.cambiar("servicio", nombre="minecraft", accion="stop")
        with open(casa.ruta("world", "region", "r.0.0.mca"), "wb") as f:
            f.write(b"explotado por un creeper")
        with open(casa.ruta("world", "region", "r.9.9.mca"), "wb") as f:
            f.write(b"sobra")
        codigo, msg = self.cambiar("restaurar", archivo=os.path.basename(archivo))
        self.assertEqual(codigo, 0, msg)
        self.assertEqual(foto(casa.ruta("world")), antes)
        self.assertEqual(casa.vivos(), [])                      # estaba apagado: apagado se queda
        guardado = [n for n in os.listdir(casa.srv) if n.startswith("world-antes-de-restaurar-")]
        self.assertEqual(foto(casa.ruta(guardado[0]))[os.path.join("region", "r.9.9.mca")], b"sobra")
        time.sleep(1)                                           # la copia del mundo actual lleva la hora en el nombre
        self.prender()
        codigo, msg = self.cambiar("restaurar", archivo=os.path.basename(archivo))
        self.assertEqual(codigo, 0, msg)
        self.assertTrue(self.S.servidor_arranca(20))
        self.assertTrue(self.en_linea())

    def test_ram_en_el_siguiente_arranque(self):
        self.prender()
        self.assertEqual(self.cambiar("memoria_servidor", xmx=1536)[0], 0)
        self.assertIn("-Xmx1536M", casa.vivos()[0].cmdline())


class PcLinux:
    """Una PC Linux de mentira: corre los scripts de minipc/ de verdad y hace de systemd."""
    modo, _pw, usuario = "remoto", "", "mc"

    def __init__(self):
        self.estado = "inactive"
        self.encendidos = 0
        self.nunca_prende = False

    def ejecutar(self, comando, entrada=None, timeout=60):
        if comando.startswith("systemctl show minecraft"):
            return 0, f"{self.estado}\n{'running' if self.estado == 'active' else 'dead'}\n{int(self.estado == 'active')}\n", ""
        if comando.endswith("printf '[]' > whitelist.json"):
            casa.escribir("whitelist.json", "[]")
            return 0, "", ""
        partes = shlex.split(comando)
        if partes[0] != "python3" or partes[1].endswith("novamc.py"):
            return 1, "", "Connection refused" if partes[0] == "python3" else f"no esperaba: {comando}"
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(APP), "minipc", os.path.basename(partes[1])), *partes[2:]],
                           capture_output=True, timeout=timeout, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace")

    def root(self, comando, extra=""):
        orden = re.search(r"systemctl (start|stop) minecraft", comando)
        if orden:
            self.estado = "inactive" if orden.group(1) == "stop" else self._arrancar()
        return 0, "", ""

    def _arrancar(self):
        self.encendidos += 1
        mods = falso.leer_mods(casa.ruta("mods"))
        if self.nunca_prende or falso.mods_que_faltan(mods):
            return "failed"
        if not os.path.exists(casa.ruta(casa.prop("level-name"), "level.dat")):
            crear_mundo(casa.prop("level-name"))
        return "failed" if any(m["id"] == "rompe" for m in mods) else "active"


class Reglas(Base):
    def setUp(self):
        super().setUp()
        self.pc = PcLinux()
        p = mock.patch.object(self.S, "SESION", self.pc)
        p.start()
        self.addCleanup(p.stop)
        crear_mundo("world")

    def cambio(self, tipo, **datos):
        limpio, desc = self.S.validar_cambio(tipo, datos)
        return {"tipo": tipo, "datos": limpio, "desc": desc}

    def test_validar_rechaza_lo_que_no_vale(self):
        malos = [("mundo_crear", {"nombre": "../fuera"}), ("mundo_crear", {"nombre": "a", "tipo_mundo": "raro"}),
                 ("mundo_crear", {"nombre": "a", "semilla": "x;y"}), ("mundo_cambiar", {}), ("mundo_renombrar_activo", {"nombre": "a", "nuevo": "b c"}),
                 ("ajustes_servidor", {"cambios": {}}), ("ajustes_servidor", {"cambios": {"rcon.password": "x"}}),
                 ("ajustes_servidor", {"cambios": {"motd": "a\nrcon.password=x"}}), ("ajustes_servidor", {"cambios": {"max-players": 5}}),
                 ("mod_estado", {"archivo": "../x.jar", "accion": "activar"}), ("mod_estado", {"archivo": "x.jar", "accion": "borrar"}),
                 ("mod_instalar", {"slug": "a; rm"}), ("mods_restaurar", {"carpeta": "mods"}), ("loader_actualizar", {"version": "1"}),
                 ("memoria_servidor", {"xmx": True}), ("memoria_servidor", {"xmx": 100}), ("icono_servidor", {"png": "aG9sYQ=="}),
                 ("inventado", {})]
        for tipo, datos in malos:
            with self.subTest(tipo=tipo, datos=datos), self.assertRaises(ValueError):
                self.S.validar_cambio(tipo, datos)

    def test_validar_limpia_y_describe(self):
        self.assertEqual(self.S.validar_cambio("mundo_crear", {"nombre": "Isla", "semilla": " 42 ", "sobra": 1}),
                         ({"nombre": "Isla", "tipo_mundo": "normal", "semilla": "42", "lista": "copiar"}, "Crear el mundo 'Isla' y jugarlo"))
        self.assertEqual(self.S.validar_cambio("memoria_servidor", {"xmx": 4096}), ({"xms": 2048, "xmx": 4096}, "Darle 4 GB de RAM a Minecraft"))

    def test_deshacer_cada_cambio_deja_todo_como_estaba(self):
        crear_mundo("Otro")
        escribir_lista("whitelist.json", "Ana")
        escribir_lista("Otro/" + LISTA, "Beto")
        activo, apagado = casa.poner_mod("lithium", carpeta="mods"), casa.poner_mod("extra")
        shutil.copytree(casa.ruta("mods"), casa.ruta("mods-respaldo-20260101-0000"))
        casa.poner_mod("nuevo", carpeta="mods")
        # como lo deja Minecraft: con barras, acentos en \u y valores que el panel no dejaria poner
        self.S._poner_props({"spawn-protection": "3"})
        casa.escribir("server.properties", casa.leer("server.properties").replace("motd=Casa de mentira", "motd=\\u00a1Hola\\: \\u00f1u\\!")
                      .replace("view-distance=8", "view-distance=32") + "resource-pack=https\\://ejemplo.com/a.zip\n")
        self.S._gm("lista-guardar", "world")
        antes = foto(casa.srv)
        for tipo, datos in (
                ("ajustes_servidor", {"cambios": {"motd": "Otro", "view-distance": "6", "resource-pack": "", "pvp": "false"}}),
                ("mundo_crear", {"nombre": "Isla", "semilla": "9", "tipo_mundo": "plano", "lista": "vacia"}),
                ("mundo_cambiar", {"nombre": "Otro"}), ("mundo_renombrar_activo", {"nombre": "world", "nuevo": "Casa"}),
                ("mod_estado", {"archivo": activo, "accion": "desactivar"}), ("mod_estado", {"archivo": apagado, "accion": "activar"}),
                ("mods_restaurar", {"carpeta": "mods-respaldo-20260101-0000"})):
            with self.subTest(tipo=tipo):
                deshacer = self.S.aplicar_paso(tipo, self.S.validar_cambio(tipo, datos)[0])
                self.assertNotEqual(foto(casa.srv), antes, "el cambio no hizo nada")
                deshacer()
                self.assertEqual(foto(casa.srv), antes)

    def test_un_mundo_nuevo_no_pisa_otra_carpeta(self):
        casa.poner_mod("lithium", carpeta="mods")
        for nombre in ("mods", "World", "logs"):
            os.makedirs(casa.ruta("logs"), exist_ok=True)
            with self.subTest(nombre=nombre), self.assertRaisesRegex(ValueError, "Ya existe"):
                self.S.aplicar_paso("mundo_crear", self.S.validar_cambio("mundo_crear", {"nombre": nombre})[0])
        self.assertEqual(casa.prop("level-name"), "world")

    def test_lo_que_no_se_puede_aplicar_se_salta(self):
        codigo, msg = self.S.ejecutar_cambios([self.cambio("mundo_cambiar", nombre="Fantasma"), self.cambio("ajustes_servidor", cambios={"pvp": "false"})])
        self.assertEqual((codigo, casa.prop("pvp"), casa.prop("level-name")), (1, "false", "world"))
        self.assertIn("No se aplicó:\n- Cambiar al mundo 'Fantasma': El mundo 'Fantasma' no existe.", msg)
        self.assertEqual((self.pc.estado, self.pc.encendidos), ("active", 1))

    def test_se_quita_el_mod_malo_y_queda_el_mundo_nuevo(self):
        malo = casa.poner_mod("rompe")
        codigo, msg = self.S.ejecutar_cambios([self.cambio("mundo_crear", nombre="Isla"), self.cambio("mod_estado", archivo=malo, accion="activar")])
        self.assertEqual((codigo, casa.prop("level-name"), casa.mods()), (1, "Isla", []), msg)
        self.assertIn("el servidor no prendió con este cambio", msg)
        self.assertEqual((self.pc.estado, self.pc.encendidos), ("active", 2))
        self.assertTrue(os.path.exists(casa.ruta("Isla", LISTA)))

    def test_si_nada_prende_se_dice_y_todo_queda_como_estaba(self):
        self.S._gm("lista-guardar", "world")
        antes = foto(casa.srv)
        self.pc.nunca_prende = True
        codigo, msg = self.S.ejecutar_cambios([self.cambio("ajustes_servidor", cambios={"pvp": "false"})])
        self.assertEqual(codigo, 1)
        self.assertIn("sigue sin prender", msg)
        self.assertEqual(foto(casa.srv), antes)
        self.assertIsNone(self.S.ESTADO_CAMBIOS["aplicando"])

    def test_solo_un_cambio_a_la_vez(self):
        self.S.accion({"tipo": "ajustes_servidor", "cambios": {"pvp": "false"}, "cuando": "manual"})
        with self.S.OPERACION:
            for d in ({"tipo": "pendientes_aplicar"}, {"tipo": "ajustes_servidor", "cambios": {"pvp": "true"}}):
                with self.subTest(d=d), self.assertRaisesRegex(ValueError, "Ya se están aplicando"):
                    self.S.accion(d)
        ident = self.S._pendientes()[0]["id"]
        self.S.accion({"tipo": "pendientes_quitar", "id": ident})
        self.assertEqual((self.S._pendientes(), self.pc.encendidos), ([], 0))


class Falso(Base):
    """Se prende a mano, sin el motor: asi tambien se comprueba en Linux."""

    def abrir(self):
        p = subprocess.Popen([casa.java, "-Xms512M", "-Xmx1024M", MINECRAFT, "nogui"], cwd=casa.srv, stdout=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def test_habla_el_protocolo_de_verdad(self):
        casa.falso(jugadores=["Ana", ".Beto"])
        p = self.abrir()
        casa.esperar(lambda: "RCON running" in casa.leer("logs", "latest.log") if os.path.exists(casa.ruta("logs", "latest.log")) else False)
        ping = casa.N.ping_minecraft("127.0.0.1", casa.puerto)
        self.assertEqual((ping["version"], ping["motd"], ping["jugadores"], ping["nombres"]), ("1.21.1", "Casa de mentira", 2, ["Ana", ".Beto"]))
        j = casa.N.info_jugadores()
        self.assertEqual((j["en_linea"], j["rendimiento"]["tps"], j["dificultad"], j["hora_juego"]), (2, 20.0, "Easy", "12:00"))
        with self.assertRaises(PermissionError):
            casa.N.Rcon(int(casa.prop("rcon.port")), "clave mala")
        self.assertIn("Unknown or incomplete command", casa.N.ejecutar_rcon("inventado"))
        self.assertEqual([casa.N.ejecutar_rcon(c) for c in ("op Ana", "op Ana", "ban Zed por malo", "pardon Zed", "deop Ana")],
                         ["Made Ana a server operator", "Nothing changed. The player already is an operator", "Banned Zed: por malo",
                          "Unbanned Zed", "Made Ana no longer a server operator"])
        self.assertEqual(casa.N.ejecutar_rcon("stop"), "Stopping the server")
        self.assertEqual(p.wait(10), 0)

    def test_si_la_licencia_no_esta_aceptada_no_prende(self):
        casa.escribir("eula.txt", "eula=false\n")
        self.assertEqual(self.abrir().wait(10), 1)
        self.assertEqual(self.S.explicar_errores(casa.leer("logs", "latest.log"))[0]["id"], "eula")

    def test_si_el_puerto_esta_ocupado_no_prende(self):
        self.abrir()
        casa.esperar(lambda: casa.N.ping_minecraft("127.0.0.1", casa.puerto, intentos=1)["en_linea"])
        casa.escribir("server.properties", casa.leer("server.properties").replace("level-name=world", "level-name=otro"))
        self.assertEqual(self.abrir().wait(10), 1)
        self.assertIn("puerto", [p["id"] for p in self.S.explicar_errores(casa.leer("logs", "latest.log"))])


if __name__ == "__main__":
    unittest.main()
