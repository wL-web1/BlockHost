# revisar: 240 s por prueba
"""El motor de cambios de punta a punta: prender, apagar, cambios con reinicio, mundos, mods, lista blanca y respaldos.

Motor        usa el Minecraft de mentira (falso/minecraft.py) como proceso de verdad. Solo en Windows, donde BlockDeck lo
             maneja directo; en Linux lo haria systemd.
Reglas       la logica (validar_cambio, aplicar_paso, ejecutar_cambios) con una PC Linux de mentira. En los dos sistemas.
NadaAMedias  cortes, fallos y archivos dañados a mitad de un cambio. En los dos sistemas.
Falso        que el Minecraft de mentira hable el protocolo de verdad. En los dos sistemas.
"""
import contextlib
import io
import json
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tarfile
import textwrap
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.falso import minecraft as falso  # noqa: E402
from pruebas.programa import S as _S  # noqa: E402   pone app/ en la ruta
from pruebas.falso.casa import APP, MINECRAFT, WINDOWS, Casa  # noqa: E402

casa = None
LISTA = "novamc-lista-blanca.json"


def setUpModule():
    global casa
    casa = Casa()


class OtroLugar:
    """Las mismas pruebas con un servidor que no es el primero: otra carpeta, otro servicio y otros puertos."""

    @classmethod
    def setUpClass(cls):
        global casa
        cls.primera, casa = casa, Casa(otra=True)

    @classmethod
    def tearDownClass(cls):
        global casa
        casa.borrar()
        casa = cls.primera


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


@unittest.skipUnless(WINDOWS, "BlockDeck maneja el proceso de Java directamente solo en Windows; en Linux lo hace systemd")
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
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "start"})
        casa.esperar(lambda: self.W.estado()["caido"])
        self.assertEqual(self.S.diagnostico()["servicio"]["activo"], "failed")
        casa.falso()
        with mock.patch.object(self.W, "opciones", return_value={**self.W.opciones(), "no_dormir": False, "respaldo_diario": False}):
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
        self.assertEqual(d["problemas"][0]["titulo"], "Falta el mod libreria-x")
        self.assertIn("Minimapa lo necesita para funcionar y no está instalado.", d["problemas"][0]["texto"])
        self.assertEqual(d["servicio"]["activo"], "failed")
        self.assertNotIn(casa.raiz, d["registro"])

    def test_apagar_juntos_los_mods_que_no_dejan_prender(self):
        malos = [casa.poner_mod(m, pide=["libreria-x"], carpeta="mods") for m in ("minimapa", "mochilas")]
        codigo, msg = self.cambiar("mods_apagar", archivos=malos[:1])          # con el otro roto no prende: se deshace
        self.assertEqual((codigo, sorted(casa.mods())), (1, sorted(malos)), msg)
        codigo, msg = self.cambiar("mods_apagar", archivos=malos)
        self.assertEqual((codigo, casa.mods(), sorted(casa.mods("mods-desactivados"))), (0, [], sorted(malos)), msg)
        self.assertTrue(self.en_linea())

    def test_diagnostico_nombra_al_mod_sospechoso(self):
        casa.poner_mod("rompe", carpeta="mods", nombre="Rompe Todo")
        self.cambiar("servicio", nombre="minecraft", accion="start")
        self.assertFalse(self.S.servidor_arranca(20))
        p = self.S.diagnostico()["problemas"][0]
        self.assertEqual(p["id"], "crash")
        self.assertIn("puede ser culpa de: Rompe Todo", p["texto"])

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
        self.assertFalse(os.path.exists(os.path.join(casa.nova, "guardado-en-pausa")))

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
        codigo, msg = self.cambiar("whitelist", op="add", nombre="Carla")          # apagado: espera
        self.assertEqual((codigo, "al prender" in msg), (0, True))
        self.prender()
        self.assertEqual(self.S._rcon("whitelist list"), "There are no whitelisted players")
        casa.modulos["espera_lista"].aplicar()          # lo que hace vigilar_pendientes
        self.assertIn("1 whitelisted player(s): Carla", self.S._rcon("whitelist list"))
        self.assertEqual(casa.modulos["espera_lista"].ver(), [])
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

    def test_respaldar_y_restaurar_cuentan_por_donde_van(self):
        """Los programas de verdad corriendo aparte: cada paso y cada porcentaje llegan a la app mientras trabajan."""
        self.prender()
        for i in range(12):
            with open(casa.ruta("world", "region", f"r.{i}.7.mca"), "wb") as f:
                f.write(os.urandom(700_000))
        progreso, vistos = self.S.modulos["progreso"], []
        paso = progreso.paso

        def ver(*a):
            paso(*a)
            vistos.append((progreso.ver()["trabajo"] or {}).get("paso"))
            pcts.setdefault(vistos[-1], []).append((progreso.ver()["trabajo"] or {}).get("pct"))
        for datos, pasos, medidos in (({"tipo": "respaldo_ahora"}, [1, 2, 3], (2, 3)), (None, [1, 2, 3, 4, 5], (1, 2))):
            pcts, vistos[:] = {}, []
            datos = datos or {"tipo": "restaurar", "archivo": self.S.ver_respaldos()["respaldos"][0]["archivo"]}
            with mock.patch.object(progreso, "paso", ver):
                codigo, msg = self.S.accion(datos)
            self.assertEqual((codigo, "@@AVANCE" in msg), (0, False), msg)
            self.assertEqual(list(dict.fromkeys(vistos)), pasos)
            for n in medidos:
                self.assertGreater(len(set(pcts[n])), 5, (datos["tipo"], n))
                self.assertEqual(pcts[n], sorted(pcts[n]))
        self.assertEqual(progreso.ver(), {"trabajo": None})

    def test_un_boton_propio_y_los_avisos_con_un_minecraft_que_corre(self):
        """El comando del boton llega al servidor; prender, entrar, caerse y respaldar dan un aviso cada uno."""
        avisos, dicho, vigias = self.S.modulos["avisos"], [], {}
        self.S.accion({"tipo": "avisos_guardar", "discord": "https://discord.com/api/webhooks/123456789012345678/" + "a" * 60, "cuando": list(avisos.EVENTOS)})
        self.addCleanup(lambda: avisos.ESTADO["lock"].close())
        ping = casa.N.ping_minecraft
        with mock.patch.object(avisos, "_discord", lambda url, texto: dicho.append(texto) or ""), \
                mock.patch.object(casa.N, "ping_minecraft", lambda *a: ping(*a) if casa.vivos() else {"en_linea": False}):          # apagado, preguntar tarda segundos
            vigias = avisos.una_vuelta(vigias)
            casa.falso(jugadores=["Ana"])
            self.prender()
            vigias = avisos.una_vuelta(avisos.una_vuelta(vigias))
            self.assertEqual(dicho, ["El servidor ya está prendido.", "Ana entró a jugar."])
            self.S.accion({"tipo": "botones_guardar", "botones": [{"nombre": "Decir", "comando": "/say A  dormir"}]})
            self.assertEqual(self.S.accion({"tipo": "boton", "id": self.S.ver_botones()["botones"][0]["id"]})[0], 0)
            self.assertIn("A  dormir", casa.leer("logs", "latest.log"))
            self.S.accion({"tipo": "respaldo_ahora"})
            vigias = avisos.una_vuelta(avisos.una_vuelta(vigias))
            for p in casa.vivos():
                p.kill()
                p.wait(10)
            vigias = avisos.una_vuelta(avisos.una_vuelta(vigias))
            self.assertEqual(dicho[2:], ["Hay un respaldo nuevo.", "El servidor se cayó."])
            self.prender()
            vigias = avisos.una_vuelta(avisos.una_vuelta(vigias))
            self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "stop"})
            avisos.una_vuelta(avisos.una_vuelta(vigias))
        self.assertEqual(dicho[4:], ["El servidor ya está prendido.", "El servidor se apagó."])          # Ana entro hace nada: no se repite

    def test_un_cambio_dice_sus_tres_pasos(self):
        progreso, vistos = self.S.modulos["progreso"], []
        paso = progreso.paso
        with mock.patch.object(progreso, "paso", lambda *a: (paso(*a), vistos.append(progreso.ver()["trabajo"]))):
            self.assertEqual(self.cambiar("ajustes_servidor", cambios={"pvp": "false"})[0], 0)
        self.assertEqual({tuple(v["pasos"]) for v in vistos}, {("Apagar el servidor", "Hacer los cambios", "Prender el servidor")})
        self.assertEqual(list(dict.fromkeys(v["paso"] for v in vistos)), [2, 3])

    def cortar(self, codigo):
        """Otro BlockDeck empieza un cambio y su proceso muere de golpe a mitad (os._exit, como un corte de luz)."""
        programa = f"import sys, os; sys.path[:0] = [{APP!r}]\n" + textwrap.dedent("""
            import servidor, cambios, diario, ordenes, sesiones
            sesiones.SESION.usar(sesiones.SesionWindows())
            ordenes.PASO_ARRANQUE_WIN_S, ordenes.AVISO_S = 0.2, 0
            sesiones._winsrv().PASO_APAGADO_S = 0.05
        """) + textwrap.dedent(codigo)
        r = subprocess.run([sys.executable, "-c", programa], capture_output=True, timeout=60, env=casa.entorno)
        self.assertEqual(r.returncode, 9, r.stderr.decode("utf-8", "replace"))

    def test_al_cortar_en_medio_de_un_cambio_vuelve_como_antes_y_prendido(self):
        escribir_lista("whitelist.json", "Ana")
        casa.poner_mod("lithium")
        self.prender()
        self.S._gm("lista-guardar", "world")
        antes = {k: casa.prop(k) for k in ("level-name", "difficulty", "level-seed")}
        self.cortar("""
            original = cambios.aplicar_paso
            def aplicar(tipo, d, apuntar):
                original(tipo, d, apuntar)
                if tipo == "mod_estado":
                    os._exit(9)
            cambios.aplicar_paso = aplicar
            lista = [cambios.validar_cambio(t, d) + (t,) for t, d in (
                ("ajustes_servidor", {"cambios": {"difficulty": "hard"}}), ("mundo_crear", {"nombre": "Nuevo", "semilla": "5", "lista": "vacia"}),
                ("mod_estado", {"archivo": "lithium-1.0.jar", "accion": "activar"}))]
            with cambios.turno():
                cambios.ejecutar_cambios([{"tipo": t, "datos": d, "desc": desc} for d, desc, t in lista])
        """)
        self.assertEqual((casa.vivos(), casa.prop("level-name"), casa.mods()), ([], "Nuevo", ["lithium-1.0.jar"]))
        self.S.recuperar_cambio()                              # lo que hace BlockDeck al abrirse, y el agente al arrancar
        self.assertTrue(self.en_linea())
        self.assertEqual({k: casa.prop(k) or "" for k in antes}, {k: v or "" for k, v in antes.items()})
        self.assertEqual((nombres("whitelist.json"), casa.mods(), casa.mods("mods-desactivados")), (["Ana"], [], ["lithium-1.0.jar"]))
        self.assertIn("Todo quedó como estaba y el servidor volvió a prender.", self.S.ESTADO_CAMBIOS["ultimo"]["mensaje"])
        self.assertFalse(self.S.hay())
        self.assertFalse(self.W.cambiando())

    def test_cortado_mientras_prendia_se_termina_y_no_se_pierde_el_mundo_nuevo(self):
        self.prender()
        self.cambiar("mundo_crear", nombre="Nuevo", cuando="manual")
        self.cortar("""
            cambios.servidor_arranca = lambda *a: os._exit(9)
            cambios.aplicar_pendientes()
        """)
        self.assertEqual(len(self.S._pendientes()), 1)
        self.S.recuperar_cambio()
        self.assertTrue(self.en_linea())
        self.assertEqual((casa.prop("level-name"), self.S._pendientes(), self.S.hay()), ("Nuevo", [], False))
        self.assertTrue(os.path.exists(casa.ruta("Nuevo", LISTA)))

    def test_con_el_puerto_abierto_todavia_no_ha_prendido(self):
        casa.falso(tardar_cargando=1)
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "start"})
        casa.esperar(self.W.puerto_abierto)
        self.assertFalse(self.W.termino_de_prender())
        self.assertTrue(self.S.servidor_arranca(20))
        self.assertTrue(self.W.termino_de_prender())
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "stop"})
        casa.falso(tardar_cargando=0.5, caerse_cargando=True)
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "start"})
        self.assertFalse(self.S.servidor_arranca(20))          # el "Done" de la vez anterior no cuenta

    def test_si_falta_java_los_pendientes_se_quedan(self):
        self.prender()
        self.cambiar("ajustes_servidor", cambios={"pvp": "false"}, cuando="vacio")
        props = casa.leer("server.properties")
        with open(self.W.ARRANQUE, encoding="utf-8") as f:
            arranque = f.read()
        with open(self.W.ARRANQUE, "w", encoding="utf-8") as f:
            f.write(arranque.replace("java.exe", "no-esta.exe"))
        with self.assertRaisesRegex(RuntimeError, "No se encontró Java.*Siguen pendientes"):
            self.S.aplicar_si_vacio()
        self.assertEqual((casa.leer("server.properties"), self.S.hay()), (props, False))
        self.assertEqual([p["cuando"] for p in self.S._pendientes()], ["manual"])       # no se reintenta cada 30 segundos
        with open(self.W.ARRANQUE, "w", encoding="utf-8") as f:
            f.write(arranque)
        self.assertEqual(self.cambiar("pendientes_aplicar")[0], 0)
        self.assertEqual((casa.prop("pvp"), self.S._pendientes()), ("false", []))

    def test_el_vigilante_no_prende_a_mitad_de_un_cambio(self):
        casa.falso(caerse_a_los=0.2)
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "start"})
        casa.esperar(lambda: self.W.estado()["caido"])
        opciones = {**self.W.OPCIONES_DEF, "no_dormir": False, "respaldo_diario": False}
        with mock.patch.object(self.W, "opciones", return_value=opciones), mock.patch.object(self.W, "prender") as prender:
            with self.S.operacion():
                self.W.vigilar_paso({"despierta": False})
                self.assertFalse(prender.called)
            self.W._guardar_json(self.W.CAMBIANDO_F, {"pid": os.getpid(), "inicio": 1})      # BlockDeck murio y ese numero es de otro
            self.W.vigilar_paso({"despierta": False})
            self.assertTrue(prender.called)

    def test_si_restaurar_falla_vuelve_el_mundo_y_se_prende(self):
        self.prender()
        nombre = "novamc-2026-01-02_0304.tar.gz"
        os.makedirs(os.path.join(casa.hogar, "respaldos"))
        with tarfile.open(os.path.join(casa.hogar, "respaldos", nombre), "w:gz") as t:
            t.add(casa.ruta("world", "level.dat"), "minecraft-server/world/level.dat")
        casa.escribir("world/marca.txt", "de ahora")
        programa = """if 1:
            import os, runpy, sys
            rename = os.rename
            def falla(a, b):
                if "restaurando" in a:
                    raise OSError("disco")
                rename(a, b)
            os.rename = falla
            sys.argv = sys.argv[1:]
            runpy.run_path(sys.argv[0], run_name="__main__")"""
        script = os.path.join(os.path.dirname(APP), "minipc", "respaldo.py")
        r = subprocess.run([sys.executable, "-c", programa, script, "--restaurar", nombre], capture_output=True, timeout=60, env=casa.entorno)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Quedó el de antes.", r.stdout.decode("utf-8"))
        self.assertEqual(casa.leer("world/marca.txt"), "de ahora")
        self.assertEqual([n for n in os.listdir(casa.hogar) if "restaurando" in n], [])
        casa.esperar(self.en_linea)

    def test_respaldar_con_el_servidor_prendido_restaurar_y_segunda_carpeta(self):
        usb = os.path.join(casa.raiz, "usb")
        os.makedirs(usb, exist_ok=True)
        self.addCleanup(shutil.rmtree, usb, True)
        self.prender()
        self.assertEqual(self.cambiar("opciones_respaldos", cambios={"conservar": 3, "carpeta": usb, "hora_respaldo": "21:30"}), (0, "Guardado."))
        casa.escribir("world/marca.txt", "del respaldo")
        codigo, msg = self.cambiar("respaldo_ahora")
        self.assertEqual(codigo, 0, msg)
        d = self.S.ver_respaldos()
        nombre = d["respaldos"][0]["archivo"]
        self.assertEqual((d["respaldos"][0]["bien"], d["diario"], d["opciones"]["conservar"], d["copia"]["bien"]),
                         (True, {"respaldo_diario": True, "hora_respaldo": "21:30"}, 3, True))
        self.assertEqual([n for _, _, hay in os.walk(os.path.join(usb, "novamc-respaldos")) for n in hay if n.startswith("novamc-")], [nombre])          # el segundo servidor, en su propia carpeta
        self.assertIn("ultimo respaldo bueno", self.cambiar("borrar_respaldo", archivo=nombre)[1].replace("ú", "u"))
        casa.escribir("world/marca.txt", "de ahora")
        self.assertEqual(self.cambiar("restaurar", archivo=nombre)[0], 0)
        self.assertEqual(casa.leer("world/marca.txt"), "del respaldo")
        casa.esperar(self.en_linea)
        pid = casa.vivos()[0].pid
        with open(os.path.join(casa.hogar, "respaldos", nombre), "r+b") as f:
            f.truncate(500)
        codigo, msg = self.cambiar("restaurar", archivo=nombre)
        self.assertEqual((codigo, casa.vivos()[0].pid), (1, pid))          # ni se apago
        self.assertIn("está dañado", msg)

    def test_ram_en_el_siguiente_arranque(self):
        self.prender()
        self.assertEqual(self.cambiar("memoria_servidor", xmx=1536)[0], 0)
        self.assertIn("-Xmx1536M", casa.vivos()[0].cmdline())


class Corte(BaseException):
    """Se fue la luz."""


class PcLinux(_S.Lugar):
    """Una PC Linux de mentira: corre los scripts de minipc/ de verdad y hace de systemd."""
    modo, _pw, usuario = "remoto", "", "mc"

    def __init__(self):
        self.estado = "inactive"
        self.encendidos = 0
        self.nunca_prende = False
        self.no_puede = ()              # "stop", "start": systemctl contesta que no
        self.llamadas, self.cortar_en = 0, None

    def _contar(self, respuesta):
        """BlockDeck se cierra justo despues de la llamada numero cortar_en (Corte no lo atrapa ningun except)."""
        self.llamadas += 1
        if self.llamadas == self.cortar_en:
            raise Corte
        return respuesta

    def ejecutar(self, comando, entrada=None, timeout=60):
        return self._contar(self._ejecutar(comando, timeout, entrada))

    def root(self, comando, extra="", timeout=60):
        return self._contar(self._root(comando))

    def _ejecutar(self, comando, timeout, entrada=None):
        if comando.startswith(f"systemctl show {self.servicio} "):
            si = int(self.estado == "active")
            return 0, f"{self.estado}\n{'running' if si else 'dead'}\n{si}\n{si}\n", ""
        if comando.endswith("printf '[]' > whitelist.json"):
            casa.escribir("whitelist.json", "[]")
            return 0, "", ""
        partes = shlex.split(comando)
        if partes[0] != "python3" or partes[1].endswith("novamc.py"):
            return 1, "", "Connection refused" if partes[0] == "python3" else f"no esperaba: {comando}"
        script = os.path.join(os.path.dirname(APP), "minipc", os.path.basename(partes[1]))
        if partes[1].endswith("mundos_mods.py"):
            return self._aqui_mismo(script, partes[2:])
        r = subprocess.run([sys.executable, script, *partes[2:]], input=(entrada or "").encode("utf-8"),
                           capture_output=True, timeout=timeout, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace")

    @staticmethod
    def _aqui_mismo(script, args):
        """Sin abrir otro Python: hay pruebas que hacen cientos de llamadas."""
        salida, codigo = io.StringIO(), 0
        with mock.patch.object(sys, "argv", [script, *args]), contextlib.redirect_stdout(salida):
            try:
                runpy.run_path(script, run_name="__main__")
            except SystemExit as e:
                codigo = e.code or 0
        return codigo, salida.getvalue(), ""

    def _root(self, comando):
        orden = re.search(rf"systemctl (start|stop) {self.servicio}'", comando)
        if orden and orden.group(1) in self.no_puede:
            return 1, "", "Job for minecraft.service failed."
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


class ConPcLinux(Base):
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


class Reglas(ConPcLinux):
    def test_validar_rechaza_lo_que_no_vale(self):
        malos = [("mundo_crear", {"nombre": "../fuera"}), ("mundo_crear", {"nombre": "a", "tipo_mundo": "raro"}),
                 ("mundo_crear", {"nombre": "a", "semilla": "x;y"}), ("mundo_cambiar", {}), ("mundo_renombrar_activo", {"nombre": "a", "nuevo": "b c"}),
                 ("ajustes_servidor", {"cambios": {}}), ("ajustes_servidor", {"cambios": {"rcon.password": "x"}}),
                 ("ajustes_servidor", {"cambios": {"motd": "a\nrcon.password=x"}}), ("ajustes_servidor", {"cambios": {"max-players": 5}}),
                 ("ajustes_todos", {"cambios": {}}), ("ajustes_todos", {"cambios": {"a b": "x"}}), ("ajustes_todos", {"cambios": {"motd": "a\nb"}}), ("ajustes_todos", {"cambios": {"max-players": 5}}),
                 ("mod_estado", {"archivo": "../x.jar", "accion": "activar"}), ("mod_estado", {"archivo": "x.jar", "accion": "borrar"}), ("mods_apagar", {"archivos": ["../x.jar"]}), ("mods_apagar", {"archivos": []}),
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
                ("ajustes_todos", {"cambios": {"motd": "§6Otro", "view-distance": "40", "resource-pack": ""}}),
                ("mundo_crear", {"nombre": "Isla", "semilla": "9", "tipo_mundo": "plano", "lista": "vacia"}),
                ("mundo_cambiar", {"nombre": "Otro"}), ("mundo_renombrar_activo", {"nombre": "world", "nuevo": "Casa"}),
                ("mod_estado", {"archivo": activo, "accion": "desactivar"}), ("mod_estado", {"archivo": apagado, "accion": "activar"}),
                ("mods_restaurar", {"carpeta": "mods-respaldo-20260101-0000"})):
            with self.subTest(tipo=tipo):
                pasos = []
                self.S.aplicar_paso(tipo, self.S.validar_cambio(tipo, datos)[0], pasos.append)
                self.assertNotEqual(foto(casa.srv), antes, "el cambio no hizo nada")
                for _ in range(2):                              # si se corta deshaciendo, se repite: no debe estropear nada
                    for paso in reversed(json.loads(json.dumps(pasos))):
                        self.S.deshacer_paso(paso)
                self.assertEqual(foto(casa.srv), antes)

    def test_un_mundo_nuevo_no_pisa_otra_carpeta(self):
        casa.poner_mod("lithium", carpeta="mods")
        for nombre in ("mods", "World", "logs"):
            os.makedirs(casa.ruta("logs"), exist_ok=True)
            with self.subTest(nombre=nombre), self.assertRaisesRegex(ValueError, "Ya existe"):
                self.S.aplicar_paso("mundo_crear", self.S.validar_cambio("mundo_crear", {"nombre": nombre})[0], self.fail)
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
        self.assertIn("Todo quedó como estaba.", msg)          # estaba apagado: deshecho, no se vuelve a prender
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


class NadaAMedias(ConPcLinux):
    """Si BlockDeck se cierra o la PC del servidor falla a mitad, nada queda a medias."""

    def setUp(self):
        super().setUp()
        self.pc.estado = "active"
        self.S.ESTADO_CAMBIOS["ultimo"] = None
        self.addCleanup(self.S.ESTADO_CAMBIOS.update, ultimo=None)
        escribir_lista("whitelist.json", "Ana")
        self.S._gm("lista-guardar", "world")
        self.addCleanup(self.quitar_diarios)

    def quitar_diarios(self):
        for n in os.listdir(self.S.DATOS):
            if n.startswith("cambio_en_curso"):
                os.remove(os.path.join(self.S.DATOS, n))

    def aplicar(self, *items):
        with self.S.turno():
            return self.S.ejecutar_cambios(list(items))

    def cortar_en(self, n, *items):
        """-> la fase en que estaba el diario al cortarse, o None si no habia empezado (o ya habia terminado)."""
        self.pc.llamadas, self.pc.cortar_en = 0, n
        with contextlib.suppress(Corte):
            self.aplicar(*items)
        self.pc.cortar_en = None
        self.S.ESTADO_CAMBIOS["aplicando"] = None
        return self.S.leer().datos["fase"] if self.S.hay() else None

    def test_cortar_en_cualquier_punto_deja_todo_como_estaba(self):
        extra = casa.poner_mod("extra")
        casa.poner_mod("lithium", carpeta="mods")
        shutil.copytree(casa.ruta("mods"), casa.ruta("mods-respaldo-20260101-0000"))
        casa.poner_mod("nuevo", carpeta="mods")
        antes, fases = foto(casa.srv), []
        for n in range(1, 60):
            fase = self.cortar_en(n, self.cambio("ajustes_servidor", cambios={"motd": "Otro", "pvp": "false"}),
                                  self.cambio("mundo_crear", nombre="Isla", lista="vacia"), self.cambio("mod_estado", archivo=extra, accion="activar"),
                                  self.cambio("mods_restaurar", carpeta="mods-respaldo-20260101-0000"))
            fases.append(fase)
            if fase == "prendiendo":
                break
            with self.subTest(corte=n, fase=fase):
                self.S.recuperar_cambio()
                self.assertEqual((foto(casa.srv), self.pc.estado, self.S.hay()), (antes, "active", False))
        self.assertGreater(fases.count("aplicando"), 11)
        self.assertEqual(fases[-1], "prendiendo")
        self.S.recuperar_cambio()                              # ya estaba todo puesto: se queda
        self.assertEqual((casa.prop("level-name"), casa.prop("pvp"), self.pc.estado, self.S.hay()), ("Isla", "false", "active", False))

    def test_si_se_corta_deshaciendo_se_sigue_la_proxima_vez(self):
        antes = foto(casa.srv)
        items = (self.cambio("ajustes_servidor", cambios={"pvp": "false"}), self.cambio("mundo_crear", nombre="Isla", lista="vacia"))
        self.assertEqual(self.cortar_en(10, *items), "aplicando")
        for n in range(1, 6):
            self.pc.llamadas, self.pc.cortar_en = 0, n
            with contextlib.suppress(Corte):
                self.S.recuperar_cambio()
            self.assertTrue(self.S.hay())
        self.pc.cortar_en = None
        self.S.recuperar_cambio()
        self.assertEqual((foto(casa.srv), self.pc.estado, self.S.hay()), (antes, "active", False))

    def test_si_estaba_apagado_apagado_se_queda(self):
        self.pc.estado = "inactive"
        self.assertEqual(self.cortar_en(6, self.cambio("ajustes_servidor", cambios={"pvp": "false"})), "aplicando")
        self.S.recuperar_cambio()
        self.assertEqual((casa.prop("pvp"), self.pc.estado, self.pc.encendidos, self.S.hay()), (None, "inactive", 0, False))

    def test_un_cambio_nuevo_primero_arregla_el_que_quedo_a_medias(self):
        self.assertEqual(self.cortar_en(6, self.cambio("ajustes_servidor", cambios={"pvp": "false"})), "aplicando")
        self.assertEqual(self.aplicar(self.cambio("ajustes_servidor", cambios={"difficulty": "hard"}))[0], 0)
        self.assertEqual((casa.prop("pvp"), casa.prop("difficulty"), self.S.hay()), (None, "hard", False))

    def test_un_mundo_nuevo_donde_ya_jugaron_no_se_borra(self):
        crear_mundo("Isla")
        os.makedirs(casa.ruta("Isla", "playerdata"))
        casa.escribir("Isla/playerdata/ana.dat", "")
        self.S.deshacer_paso(["mundo_nuevo", "Isla"])
        self.assertTrue(os.path.exists(casa.ruta("Isla", "level.dat")))

    def test_si_no_se_puede_deshacer_se_reintenta_y_al_final_se_dice(self):
        self.assertEqual(self.cortar_en(6, self.cambio("ajustes_servidor", cambios={"pvp": "false"})), "aplicando")
        with mock.patch.object(self.S, "deshacer_paso", side_effect=RuntimeError("x")):
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "quedó a medias"):
                    self.S.recuperar_cambio()
                self.assertTrue(self.S.hay())
            self.S.recuperar_cambio()
        self.assertEqual((self.S.hay(), self.pc.estado), (False, "active"))
        self.assertIn("restaura un respaldo", self.S.ESTADO_CAMBIOS["ultimo"]["mensaje"])
        self.assertTrue([n for n in os.listdir(self.S.DATOS) if n.endswith(".sin-deshacer")])      # se guarda para poder mirarlo

    def test_si_el_servidor_no_prende_al_recuperar_se_puede_seguir_arreglando(self):
        """Falta Java o algo asi: lo deshecho ya esta deshecho, y sin cerrar el diario no se podia ni restaurar un respaldo."""
        self.assertEqual(self.cortar_en(6, self.cambio("ajustes_servidor", cambios={"pvp": "false"})), "aplicando")
        self.pc.no_puede = ("start",)
        self.S.recuperar_cambio()
        self.assertEqual((casa.prop("pvp"), self.S.hay()), (None, False))
        self.assertIn("sigue sin prender", self.S.ESTADO_CAMBIOS["ultimo"]["mensaje"])
        with self.S.turno():
            pass

    def test_si_ni_se_puede_pedir_que_prenda_se_deshace(self):
        items = (self.cambio("ajustes_servidor", cambios={"pvp": "false"}),)
        fase = next(f for f in (self.cortar_en(n, *items) for n in range(6, 40)) if f == "prendiendo" or self.S.recuperar_cambio())
        self.assertEqual(fase, "prendiendo")
        self.pc.no_puede = ("start",)
        self.S.recuperar_cambio()
        self.assertEqual((casa.prop("pvp"), self.S.hay()), (None, False))

    def test_un_diario_ajeno_o_danado_no_estorba(self):
        for texto in ('{"version": 99, "fase": "aplicando"}', "{a medias", "[]"):
            with self.subTest(texto=texto):
                with open(self.S._ruta(), "w", encoding="utf-8") as f:
                    f.write(texto)
                self.S.recuperar_cambio()
                self.assertEqual((self.S.hay(), self.pc.encendidos), (False, 0))

    def test_uno_malo_no_se_lleva_a_los_buenos(self):
        bueno, malo, pide = casa.poner_mod("lithium"), casa.poner_mod("rompe"), casa.poner_mod("mapa", pide=["libreria"])
        libreria = casa.poner_mod("libreria")
        codigo, msg = self.aplicar(*(self.cambio("mod_estado", archivo=a, accion="activar") for a in (pide, bueno, malo, libreria)))
        self.assertEqual((codigo, casa.mods(), casa.mods("mods-desactivados")), (1, sorted((bueno, pide, libreria)), [malo]), msg)
        self.assertIn(malo, msg.split("No se aplicó:")[1])
        self.assertEqual(self.pc.estado, "active")

    def test_el_que_nombra_el_error_se_quita_primero(self):
        items = [self.cambio("mod_estado", archivo=a + "-1.0.jar", accion="activar") for a in ("lithium", "mapa", "rompe")]
        orden = self.S._que_quitar(items, ["Mod 'Mapa' (mapa) 1.0 requires libreria"])
        self.assertEqual([[it["datos"]["archivo"][:4] for it in g] for g in orden], [["mapa"], ["lith"], ["romp"]])
        self.assertEqual(self.S._que_quitar(items[:1], []), [])          # quitar el unico cambio es deshacerlo

    def test_si_no_se_puede_apagar_o_prender_no_se_pierde_nada(self):
        antes = foto(casa.srv)
        for orden in ("stop", "start"):
            with self.subTest(orden=orden):
                self.S.accion({"tipo": "ajustes_servidor", "cambios": {"pvp": "false"}, "cuando": "manual"})
                self.pc.no_puede = (orden,)
                with self.assertRaisesRegex(RuntimeError, "Siguen pendientes"):
                    self.S.accion({"tipo": "pendientes_aplicar"})
                self.pc.no_puede = ()
                self.assertEqual((foto(casa.srv), len(self.S._pendientes()), self.S.hay()), (antes, 1, False))
                self.S.accion({"tipo": "pendientes_quitar", "id": "todos"})

    def test_otro_blockhost_de_esta_pc_tiene_el_turno(self):
        with open(os.path.join(self.S.DATOS, "cambio.lock"), "a+b") as f:
            self.S._bloquear(f)
            with self.assertRaisesRegex(ValueError, "Ya se están aplicando"):
                self.aplicar(self.cambio("ajustes_servidor", cambios={"pvp": "false"}))
        self.assertFalse(self.S.OPERACION.locked())


class RespaldosEnLinux(ConPcLinux):
    def test_la_hora_se_programa_como_root_y_lo_demas_como_el_usuario(self):
        pedido = []
        with mock.patch.object(self.pc, "root", lambda c, extra="", timeout=60: pedido.append(c) or (0, "Guardado.", "")), \
                mock.patch.object(self.pc, "ejecutar", lambda c, entrada=None, timeout=60: pedido.append((c, entrada)) or (0, "Guardado.", "")):
            for cambios in ({"respaldo_diario": True, "hora_respaldo": "21:30"}, {"respaldo_diario": False}, {"conservar": 9}):
                self.assertEqual(self.S.accion({"tipo": "opciones_respaldos", "cambios": cambios}), (0, "Guardado."))
            guion = f"python3 /home/{self.pc.usuario}/BlockHost/respaldo_diario.py "
            self.assertEqual(pedido, [guion + f"poner {self.pc.usuario} 21:30", guion + "quitar",
                                      ("python3 ~/BlockHost/respaldo.py --opciones", '{"conservar": 9}')])
            for malo in ({}, None, {"hora_respaldo": "21:30; id"}, {"hora_respaldo": "25:00"}, {"respaldo_diario": "si"}):
                with self.subTest(malo=malo), self.assertRaises(ValueError):
                    self.S.accion({"tipo": "opciones_respaldos", "cambios": malo})
            self.assertEqual(len(pedido), 3)


class CerrarBlockDeck(Base):
    def test_la_ventana_espera_a_que_termine_el_cambio(self):
        ventana, pedidos = mock.Mock(), []
        c = self.S.CierreConCuidado(ventana, self.S.esperar)
        self.assertTrue(c.al_cerrar())                         # sin nada en curso se cierra ya
        with self.S.OPERACION:
            self.assertFalse(c.al_cerrar())
            self.assertFalse(c.al_cerrar())                    # insistir solo repite el aviso
            casa.esperar(lambda: ventana.run_js.call_count == 2)
            pedidos.append(ventana.destroy.called)
        casa.esperar(lambda: ventana.destroy.called)
        self.assertEqual(pedidos, [False])
        self.assertIn("se cierra solo cuando termine", json.loads("[" + ventana.run_js.call_args[0][0].split("aviso(")[1].split(", 'mal'")[0] + "]")[0])
        self.assertTrue(c.al_cerrar())

    def test_no_espera_para_siempre(self):
        with self.S.OPERACION:
            self.assertFalse(self.S.esperar(0.05))


class ArchivosDeEstado(Base):
    def setUp(self):
        super().setUp()
        self.ruta = os.path.join(self.S.DATOS, "prueba.json")
        self.addCleanup(lambda: [os.remove(os.path.join(self.S.DATOS, n)) for n in os.listdir(self.S.DATOS) if n.startswith("prueba.json")])

    def test_uno_danado_se_aparta_y_no_tira_la_app(self):
        for texto in ("", '[{"id": "a', '{"no": "es una lista"}', "\x00\x00\x00"):
            with self.subTest(texto=texto):
                with open(self.ruta, "w", encoding="utf-8") as f:
                    f.write(texto)
                self.assertEqual(self.S.cargar(self.ruta, []), [])
                self.S.guardar(self.ruta, ["nuevo"])
                with open(self.ruta + ".danado", encoding="utf-8") as f:
                    self.assertEqual(f.read(), texto)          # lo que habia no se pierde
                self.assertEqual(self.S.cargar(self.ruta, []), ["nuevo"])

    def test_si_no_se_puede_guardar_queda_el_de_antes(self):
        self.S.guardar(self.ruta, ["antes"])
        with mock.patch("os.fsync", side_effect=OSError("disco lleno")), self.assertRaises(OSError):
            self.S.guardar(self.ruta, ["despues"])
        self.assertEqual(self.S.cargar(self.ruta, []), ["antes"])
        self.assertEqual([n for n in os.listdir(self.S.DATOS) if n.startswith("prueba.json")], ["prueba.json"])

    def test_si_otro_programa_no_deja_leerlo_no_se_pisa(self):
        """El antivirus tapando config.json no es "no hay nada guardado": devolver el defecto haria que el siguiente guardar lo pisara."""
        self.S.guardar(self.ruta, {"host": "mio"})
        abrir = open
        def tapado(ruta, *a, **k):
            if str(ruta) == self.ruta:
                raise PermissionError(13, "lo usa otro programa")
            return abrir(ruta, *a, **k)
        with mock.patch("builtins.open", tapado), mock.patch("time.sleep"), self.assertRaises(PermissionError) as e:
            self.S.cargar(self.ruta, {})
        self.assertEqual(self.S.para_la_persona(e.exception), self.S.NO_SE_PUEDE_LEER)
        self.assertEqual(self.S.cargar(self.ruta, {}), {"host": "mio"})
        self.assertEqual(self.S.cargar(self.ruta + ".no-existe", {"x": 1}), {"x": 1})        # no estar si es el defecto

    def test_un_registro_que_no_se_puede_escribir_no_rompe_nada(self):
        """Disco lleno: lo que ya se hizo no responde error, y deshacer un cambio no se corta por no poder anotarlo."""
        with mock.patch("builtins.open", side_effect=OSError(28, "No queda espacio")):
            self.S.anotar("algo")

    def test_uno_privado_nace_solo_para_este_usuario(self):
        """El archivo con el token no pasa ni un momento con los permisos de siempre: se crea ya con 600."""
        modos, abrir = [], os.open
        def espia(ruta, flags, modo=0o777, *a, **k):
            modos.append((os.path.basename(ruta).startswith("prueba.json"), modo))
            return abrir(ruta, flags, modo, *a, **k)
        with mock.patch("os.open", espia):
            self.S.guardar(self.ruta, {"token": "x"}, privado=True)
        self.assertIn((True, 0o600), modos)
        self.assertEqual(self.S.cargar(self.ruta, {}), {"token": "x"})
        if os.name != "nt":
            self.assertEqual(os.stat(self.ruta).st_mode & 0o777, 0o600)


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


class MotorEnOtroLugar(OtroLugar, Motor):
    def test_no_toca_el_primer_servidor(self):
        self.prender()
        self.cambiar("ajustes_servidor", cambios={"pvp": "false"})
        self.assertEqual(self.cambiar("respaldo_ahora")[0], 0)
        self.assertFalse(os.path.exists(os.path.join(casa.raiz, "minecraft-server")))
        self.assertFalse(os.path.exists(os.path.join(casa.raiz, "respaldos")))
        self.assertEqual(os.listdir(os.path.join(casa.raiz, "BlockHost")), ["servidores.json"])


class ReglasEnOtroLugar(OtroLugar, Reglas):
    def test_las_ordenes_nombran_su_servicio(self):
        self.assertEqual((self.pc.servicio, self.pc.en_servidor("mods")), ("minecraft-amigos", "BlockHost/servidores/amigos/minecraft-server/mods"))


class NadaAMediasEnOtroLugar(OtroLugar, NadaAMedias):
    pass


if __name__ == "__main__":
    unittest.main()
