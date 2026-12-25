# revisar: 240 s por prueba
# revisar: 1 por proceso
"""En Windows funciona lo mismo que en Linux: ninguna funcion contesta "todavia no funciona", salvo apagar la PC."""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

import psutil

AQUI = os.path.dirname(os.path.abspath(__file__))
for carpeta in (os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "minipc")):
    sys.path.insert(0, carpeta)
from pruebas.falso import panel  # noqa: E402
from pruebas.falso.casa import WINDOWS, Casa  # noqa: E402

PNG = "iVBORw0KGgo="
# solo de Linux: apagar la PC desde aqui y su contrasena
SOLO_LINUX = {"energia", "password"}
# lo que se le manda a cada accion; las que faltan se mandan sin datos
DATOS = {"servicio": {"nombre": "minecraft", "accion": "stop"}, "whitelist": {"op": "add", "nombre": "Ana"}, "rol": {"nombre": "Ana", "rol": "jugador"},
         "modo_jugador": {"nombre": "Ana", "modo": "creative"}, "rcon": {"comando": "list"}, "mensaje": {"destino": "@a", "texto": "hola"}, "expulsar": {"nombre": "Ana"},
         "teleport": {"jugador": "Ana", "destino": {"tipo": "jugador", "jugador": "Beto"}}, "borrar_respaldo": {"archivo": "novamc-2026-01-01_0400.tar.gz"},
         "copiar_respaldo": {"archivo": "novamc-2026-01-01_0400.tar.gz"}, "restaurar": {"archivo": "novamc-2026-01-01_0400.tar.gz"}, "lugares_respaldos": {"op": "quitar", "id": "00000000"}, "opciones_respaldos": {"cambios": {"diario": False}},
         "opciones_windows": {"cambios": {"inicio": False, "sin_sesion": True}}, "despertador": {"activo": True, "minutos": 10}, "aceptar_eula": {"acepto": True},
         "matar": {"pids": [999999], "senal": 15}, "prioridad": {"pids": [999999], "valor": 10}, "regla": {"nombre": "keep_inventory", "valor": "true"},
         "nombre_mensajes": {"valor": "Casa"}, "ajustes_vivo": {"clave": "difficulty", "valor": "easy"}, "lista_mundo": {"nombre": "world", "op": "guardar"},
         "mundo_duplicar": {"nombre": "world", "nuevo": "copia"}, "mundo_empaquetar": {"nombre": "world"}, "mundo_a_esta_pc": {"nombre": "world"}, "mundo_borrar": {"nombre": "copia"}, "mundo_recuperar": {"id": "1700000000-copia"}, "mundo_renombrar": {"nombre": "copia", "nuevo": "otro"},
         "mod_borrar": {"archivo": "x-1.0.jar"}, "archivo_guardar": {"ruta": "server.properties", "huella": "x", "texto": "a=1"}, "archivo_deshacer": {"ruta": "server.properties", "huella": "x"},
         "datapack_estado": {"mundo": "world", "archivo": "x.zip", "activo": True}, "datapack_quitar": {"mundo": "world", "archivo": "x.zip"}, "preparar_mundo": {"que": "empezar", "tamano": "pequeno"}}
ENTRADA = b"\x10\x00\xfd\x05\x09localhost\x63\xdd\x02" + b"\x05\x00\x03Ana"          # saludo y nombre de quien toca Unirse


@unittest.skipUnless(WINDOWS, "solo en Windows")          # cada prueba cuenta como saltada, no como que no corrio
class ConCasa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.casa = Casa()
        cls.addClassCleanup(cls.casa.borrar)

    def setUp(self):
        self.casa.entrar(self)
        self.S, self.W = self.casa.S, self.casa.W
        self.poner(self.casa.modulos["ordenes"], "AVISO_S", 0)
        self.poner(self.W, "PASO_APAGADO_S", 0.1)
        self.tarea = False
        for nombre, valor in (("poner_inicio", mock.Mock()), ("inicio_activado", lambda: False), ("tarea_activada", lambda: self.tarea), ("lanzar_guardian", mock.Mock()), ("guardian_vivo", lambda: os.getpid()),
                              ("abrir_firewall", lambda: {"puertos": [1]}), ("prender_firewall", mock.Mock()), ("cerrar_consola", mock.Mock()), ("_como_administrador", self.administrador)):
            self.poner(self.W, nombre, valor)

    def administrador(self, orden):
        self.ordenes = [*getattr(self, "ordenes", []), orden]
        self.tarea = orden.startswith("$a = New-ScheduledTaskAction")
        return ""

    def poner(self, donde, nombre, valor):
        p = mock.patch.object(donde, nombre, valor)
        p.start()
        self.addCleanup(p.stop)


class TodoFunciona(ConCasa):
    def test_ninguna_funcion_responde_que_no_esta_disponible(self):
        sesion, faltan = type(self.S.SESION._real if hasattr(self.S.SESION, "_real") else self.S.SesionWindows()), []
        ejecutar = sesion.ejecutar
        no = self.casa.modulos["nucleo"].NO_WIN

        def mirar(s, comando, *a, **k):
            r = ejecutar(s, comando, *a, **k)
            if r[2] == no:
                faltan.append((actual[0], comando))
            return r

        actual = [None]
        self.poner(sesion, "ejecutar", mirar)
        self.poner(sesion, "root", lambda s, comando, *a, **k: faltan.append((actual[0], comando)) or (1, "", no))
        acciones = sorted(panel.ACCIONES - SOLO_LINUX - {"actualizar_blockhost", "reiniciar_actualizacion", "descargar_actualizacion", "abrir_pagina_blockhost", "abrir_tunel", "abrir_nombre_fijo", "abrir_guia_consolas", "instalar_servidor", "cambiar_version"})
        navegador = mock.patch("webbrowser.open")          # que ninguna abra el navegador de verdad
        navegador.start()
        self.addCleanup(navegador.stop)
        for tipo in acciones:
            actual[0] = tipo
            try:
                self.S.accion({"tipo": tipo, **DATOS.get(tipo, {})})
            except Exception as e:
                self.assertNotEqual(str(e), no, tipo)
        self.assertEqual(faltan, [])

    def test_lo_que_se_ve(self):
        S = self.S
        estado = S.SESION.json_remoto("--json")
        self.assertTrue(estado["sistema"]["uptime"] and estado["red"]["ips"] is not None)
        self.assertEqual(list(estado["red"]["puertos"].values()), [False])
        self.assertTrue(S.SESION.json_remoto("--jugadores --json") and S.SESION.json_remoto("--seguridad"))
        self.assertNotIn("no_disponible", S.despertador_estado())
        self.assertTrue(S.seguridad_completa())

    def test_no_queda_ningun_aviso_de_que_falta(self):
        """El texto solo vive en la sesion de Windows, por si alguien pide algo de Linux."""
        app = os.path.join(AQUI, "..")
        usan = [n for n in os.listdir(app) if n.endswith(".py") and re.search(r"\bNO_WIN\b|no_disponible", open(os.path.join(app, n), encoding="utf-8").read())]
        self.assertEqual(sorted(usan), ["nucleo.py", "sesiones.py"])

    def test_licencia_imagen_y_su_vuelta_atras(self):
        self.casa.escribir("eula.txt", "eula=false")
        self.poner(self.casa.modulos["acciones"], "_mc", mock.Mock())
        self.S.accion({"tipo": "aceptar_eula", "acepto": True})
        self.assertIn("\neula=true", self.casa.leer("eula.txt"))
        pasos, apuntado = self.casa.modulos["pasos"], []
        pasos.aplicar_paso("icono_servidor", {"png": PNG}, apuntado.append)
        self.assertTrue(os.path.isfile(self.casa.ruta("server-icon.png")))
        pasos.deshacer_paso(apuntado[0])
        self.assertFalse(os.path.exists(self.casa.ruta("server-icon.png")))
        self.casa.escribir("server-icon.png", "la de antes")
        pasos.aplicar_paso("icono_servidor", {"png": PNG}, apuntado.append)
        pasos.deshacer_paso(apuntado[1])
        self.assertEqual(self.casa.leer("server-icon.png"), "la de antes")

    def test_prender_sin_entrar_al_usuario(self):
        self.S.accion({"tipo": "opciones_windows", "cambios": {"sin_sesion": True}})
        orden = self.ordenes[0]
        for pedazo in ("-LogonType S4U", "-RunLevel Limited", "-AtStartup", "guardian --prender", "'BlockHost'"):
            self.assertIn(pedazo, orden)
        self.assertTrue(self.W.opciones()["sin_sesion"])
        self.S.accion({"tipo": "opciones_windows", "cambios": {"sin_sesion": True}})
        self.assertEqual(len(self.ordenes), 1)          # ya estaba: no se pide permiso otra vez
        self.S.accion({"tipo": "opciones_windows", "cambios": {"sin_sesion": False}})
        self.assertIn("Unregister-ScheduledTask", self.ordenes[1])
        self.assertFalse(self.W.opciones()["sin_sesion"])

    def test_si_no_da_permiso_no_queda_guardado(self):
        self.poner(self.W, "_como_administrador", lambda orden: "cancelado")
        with self.assertRaisesRegex(RuntimeError, "Windows no lo guardó"):
            self.S.accion({"tipo": "opciones_windows", "cambios": {"sin_sesion": True}})
        self.assertFalse(self.W.opciones()["sin_sesion"])

    def test_la_orden_es_powershell_valido(self):
        for activo in (True, False):
            orden = "$e = $null; [void][System.Management.Automation.Language.Parser]::ParseInput(" + self.W._ps_texto(self.W._ps_tarea(activo)) + ", [ref]$null, [ref]$e); $e.Count"
            r = subprocess.run(["powershell", "-NoProfile", "-Command", orden], capture_output=True, text=True, creationflags=0x08000000)
            self.assertEqual(r.stdout.strip(), "0", r.stderr)


class Programas(ConCasa):
    def nuevo(self):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], creationflags=0x08000000 | 0x20)          # prioridad normal, aunque quien prueba tenga otra
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return psutil.Process(p.pid)

    def test_verlos_pausarlos_y_cerrarlos(self):
        p = self.nuevo()
        r = self.S.SESION.json_remoto("--procesos")
        ficha = next(x for x in r["procesos"] if x["pid"] == p.pid)
        self.assertEqual((ficha["ppid"], ficha["nice"], ficha["usuario"]), (os.getpid(), 0, os.environ["USERNAME"]))
        self.assertIn("time.sleep(60)", ficha["cmd"])
        self.assertTrue(0 <= r["cpu_total_pct"] <= 100 and len(r["nucleos"]) == psutil.cpu_count())
        json.dumps(r)
        pedir = lambda **d: self.S.accion({"pids": [p.pid], **d})
        pedir(tipo="prioridad", valor=10)
        self.assertEqual(p.nice(), psutil.BELOW_NORMAL_PRIORITY_CLASS)
        pedir(tipo="matar", senal=19)
        limite = time.monotonic() + 10          # con la PC ocupada, Windows tarda un momento en decirlo
        while p.status() != psutil.STATUS_STOPPED and time.monotonic() < limite:
            time.sleep(0.1)
        self.assertEqual(p.status(), psutil.STATUS_STOPPED)
        pedir(tipo="matar", senal=18)
        self.assertNotEqual(p.status(), psutil.STATUS_STOPPED)
        pedir(tipo="matar", senal=9)
        self.assertEqual(psutil.wait_procs([p], timeout=10)[1], [])

    def test_ni_windows_ni_blockhost(self):
        windows = next(p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "lsass.exe")
        for pid, frase in ((os.getpid(), "es BlockDeck"), (windows, "es parte de Windows"), (4, "es parte de Windows")):
            with self.subTest(pid), self.assertRaisesRegex(ValueError, frase):
                self.S.accion({"tipo": "matar", "pids": [pid], "senal": 9})

    def test_cerrar_el_servidor_guarda_el_mundo(self):
        pid = self.W.prender()
        with mock.patch.object(self.W, "detener", wraps=self.W.detener) as detener:
            self.S.accion({"tipo": "matar", "pids": [pid], "senal": 15})
        detener.assert_called_once()
        self.assertIsNone(self.W.proceso())


class Dormir(ConCasa):
    """El vigilante de verdad (Dormilon) con el reloj y los jugadores de mentira."""

    def setUp(self):
        super().setUp()
        import dormir_windows
        self.D = dormir_windows
        self.hora, self.jugadores = time.time(), 0
        self.S.accion({"tipo": "despertador", "activo": True, "minutos": 5})
        self.d = self.nuevo_dormilon()

    def nuevo_dormilon(self):
        d = self.D.Dormilon(self.W, reloj=lambda: self.hora, ping=lambda *a: self.jugadores, host_escucha="127.0.0.1")
        self.addCleanup(d.cerrar_escucha)
        self.poner(self.W, "DORMILON", d)
        d.iniciar()
        return d

    def pasa(self, segundos):
        self.hora += segundos
        self.d.evaluar()

    def dormido(self):
        self.W.prender()
        self.d.iniciar()
        self.pasa(1)
        self.pasa(301)
        self.assertEqual((self.d.estado, self.W.proceso()), ("durmiendo", None))

    def unirse(self):
        with socket.create_connection(("127.0.0.1", self.casa.puerto), timeout=5) as s:
            s.sendall(ENTRADA)
            fin = time.monotonic() + 5
            while self.d.estado == "durmiendo" and time.monotonic() < fin:
                self.d.tick()
            return s.recv(4096).decode("utf-8", "replace")

    def test_duerme_sin_nadie_y_despierta_al_unirse(self):
        self.dormido()
        e = self.W.estado()
        self.assertTrue(e["parado"] and not e["caido"])          # el vigilante no lo toma por una caida
        self.assertEqual(self.S.despertador_estado()["estado"], "durmiendo")
        self.assertIn("Vuelve a entrar en 1 minuto", self.unirse())
        self.assertTrue(self.W.proceso())
        self.assertEqual((self.d.estado, self.d.escucha), ("despertando", None))

    def test_con_gente_no_duerme(self):
        self.W.prender()
        self.d.iniciar()
        self.jugadores = 2
        for _ in range(4):
            self.pasa(400)
        self.assertEqual((self.d.estado, bool(self.W.proceso())), ("despierto", True))

    def test_prenderlo_desde_la_ventana_libera_el_puerto(self):
        self.dormido()
        with open(self.d.ruta_run, encoding="utf-8") as f:
            info = json.load(f)
        with open(self.d.ruta_run, "w", encoding="utf-8") as f:          # para la ventana, el vigilante es otro programa
            json.dump({**info, "pid": 4}, f)
        self.poner(self.W, "DORMILON", None)
        self.assertFalse(self.D.despertador.puerto_libre(self.casa.puerto))
        listo = threading.Thread(target=self.W.prender)
        listo.start()
        while listo.is_alive():
            self.d.tick()
        listo.join()
        self.assertTrue(self.W.proceso() and self.d.escucha is None)

    def test_a_mitad_de_un_cambio_ni_duerme_ni_despierta(self):
        self.dormido()
        self.W.marcar_cambio(True)
        self.addCleanup(self.W.marcar_cambio, False)
        self.unirse_y_nada()
        self.assertIsNone(self.W.proceso())

    def unirse_y_nada(self):
        self.d.atender_ahora = self.d.despertar("prueba", forzar=True)
        self.assertFalse(self.d.atender_ahora)
        self.assertEqual(self.d.estado, "durmiendo")

    def test_al_volver_el_vigilante_sigue_dormido(self):
        self.dormido()
        self.d.cerrar_escucha()
        self.d = self.nuevo_dormilon()
        self.assertEqual((self.d.estado, bool(self.d.escucha)), ("durmiendo", True))

    def test_apagarlo_a_mano_no_lo_despierta(self):
        self.W.prender()
        self.d.iniciar()
        self.W.detener()
        self.pasa(30)
        self.assertEqual((self.d.estado, self.d.escucha), ("apagado", None))

    def test_desactivarlo_dormido_lo_prende(self):
        self.dormido()
        self.S.accion({"tipo": "despertador", "activo": False, "minutos": 5})
        self.pasa(5)
        self.assertTrue(self.W.proceso())
        self.assertFalse(self.S.despertador_estado()["activo"])

    def test_dos_programas_no_comparten_el_puerto(self):
        a = self.D.despertador.Escucha(0, "127.0.0.1")
        self.addCleanup(a.cerrar)
        self.assertFalse(self.D.despertador.puerto_libre(a.puerto, "127.0.0.1"))
        with self.assertRaises(OSError):
            self.D.despertador.Escucha(a.puerto, "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
