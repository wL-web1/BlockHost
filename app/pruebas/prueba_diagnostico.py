"""El diagnostico no se atasca con lineas larguisimas ni se cree lo que escriben los jugadores en el chat.

    cd app && python -m unittest pruebas.prueba_diagnostico
"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402

HORA = "[12:00:00] [Server thread/INFO]: "
OCUPADO = "[12:00:00] [Server thread/WARN]: **** FAILED TO BIND TO PORT!\n[12:00:00] [Server thread/WARN]: The exception was: java.net.BindException: "


def ids(texto):
    return [p["id"] for p in S.explicar_errores(texto)]


class LineasLargas(unittest.TestCase):
    MAX_S = 10         # de procesador, para que no dependa de lo ocupada que este la PC; sin recortar tarda minutos

    def rapido(self, hacer):
        antes = time.process_time()
        r = hacer()
        self.assertLess(time.process_time() - antes, self.MAX_S)
        return r

    def test_una_linea_enorme_no_atasca(self):
        """La regla del mod que falta busca tres pedazos en la misma linea: con el doble de letras tarda 8 veces mas."""
        self.rapido(lambda: S.explicar_errores("Mod 'a' (a)" + " requires of a" * 800))

    def test_el_informe_entero_tampoco(self):
        crash = "crash-1.txt\nDescription: " + "x" * 12000 + "\nSuspected Mods: " + "a" * 12000 + "\n"
        r = self.rapido(lambda: S._armar_diagnostico("failed", "dead", "", "0", HORA + "b" * 12000, crash, "Mod 'a' (a)" + " requires of a" * 800))
        self.assertEqual(r["problemas"][0]["id"], "desconocido")

    def test_lo_que_va_al_principio_de_una_linea_larga_se_sigue_viendo(self):
        self.assertEqual(ids("You need to agree to the EULA " + "x" * 9000 + "\n" + OCUPADO + "Address already in use: bind"), ["eula", "puerto"])


class ElChatNoCuenta(unittest.TestCase):
    MIENTE = "java.net.BindException: Address already in use"

    def test_lo_que_escribe_un_jugador_no_es_un_error(self):
        for linea in (HORA + "<Ana> ", HORA + "[Not Secure] <Ana> ", HORA + "<[Admin] Ana> ", HORA + "<.Ana de Xbox> ", HORA + "* Ana ", HORA + "[Not Secure] * Ana ", HORA + "[Server] ", HORA + "[Not Secure] [Ana] ",
                      HORA + "Ana issued server command: /say ", "[12:00:00 INFO]: <Ana> ", "[12:00:00] [Async Chat Thread - #0/INFO]: [VIP] Ana: ",
                      "[22Dec2026 12:00:00.123] [Server thread/INFO] [net.minecraft.server.MinecraftServer/]: <Ana> "):
            with self.subTest(linea):
                self.assertEqual(ids(linea + self.MIENTE), [])

    def test_ni_cuenta_como_ir_lento(self):
        self.assertEqual(ids((HORA + "<Ana> Can't keep up!\n") * 9), [])

    def test_los_errores_de_verdad_siguen_saliendo(self):
        for linea in (HORA, "[12:00:00 WARN]: ", "[12:00:00] [Server thread/WARN] [minecraft/DedicatedServer]: ", HORA + "[Geyser-Fabric] ", ""):
            with self.subTest(linea):
                self.assertEqual(ids(linea + self.MIENTE), ["puerto"])
        self.assertEqual(ids(OCUPADO + "Address already in use: bind\n" + HORA + "<Ana> hola"), ["puerto"])


class PuertoODireccion(unittest.TestCase):
    def test_una_direccion_que_no_es_de_esta_pc_no_es_un_puerto_ocupado(self):
        for dice in ("Cannot assign requested address: bind", "Cannot assign requested address"):
            self.assertEqual(ids(OCUPADO + dice), ["direccion_mala"])

    def test_un_puerto_ocupado_no_es_una_direccion(self):
        self.assertEqual(ids(OCUPADO + "Address already in use: bind"), ["puerto"])
        self.assertEqual(ids(OCUPADO.splitlines()[0]), ["puerto"])          # sin mas datos, lo mas comun

    def test_si_pasaron_las_dos_salen_las_dos(self):
        self.assertEqual(set(ids(OCUPADO + "Cannot assign requested address: bind\n" + OCUPADO + "Address already in use: bind")), {"direccion_mala", "puerto"})


    def test_si_minecraft_ya_prendio_el_puerto_es_de_un_mod(self):
        r = S.explicar_errores("[12:00:00] [Server thread/INFO]: Done (3.1s)! For help, type \"help\"\n[12:00:01] [web/ERROR]: java.net.BindException: Address already in use: bind")
        self.assertEqual([(p["id"], p["nivel"], p.get("arreglo")) for p in r], [("puerto_mod", "aviso", None)])

    def test_cerrarlo_por_tardar_en_guardar_no_es_falta_de_memoria(self):
        kill = "minecraft.service: Main process exited, code=killed, status=9/KILL\nminecraft.service: Failed with result '%s'.\n"
        self.assertEqual(ids("State 'stop-sigterm' timed out. Killing.\n" + kill % "timeout"), [])
        self.assertEqual(ids(kill % "signal"), ["oom_linux"])

    def test_en_windows_no_se_ofrece_ir_a_energia(self):
        e = {"activo": False, "frenado": False, "caido": True, "caidas": 1}
        sesion = mock.Mock(modo="windows", json_remoto=lambda a: {"log": OCUPADO + "Address already in use: bind", "crash": ""})
        with mock.patch.object(S, "SESION", sesion), mock.patch.object(S, "_winsrv", lambda: mock.Mock(estado=lambda: e, _dicho_al_prender=lambda n: b"")):
            p, = S.diagnostico()["problemas"]
        self.assertEqual((p["id"], p["arreglo"]), ("puerto", None))


class DeCadaArranque(unittest.TestCase):
    """Lo de un arranque de antes no sale como si acabara de pasar."""
    def en_linux(self, journal, arranque=None, **dicho):
        sesion = mock.Mock(modo="remoto", servicio="minecraft", json_remoto=lambda a: {"log": "", "crash": "", "arranque": arranque, **dicho},
                           ejecutar=lambda c, **k: (0, "ActiveState=active\nSubState=running\nResult=success\nNRestarts=0\n", ""), root=lambda c: (0, journal, ""))
        with mock.patch.object(S, "SESION", sesion):
            return S.diagnostico()

    JOURNAL = ("java.net.BindException: Address already in use\nStopped minecraft.service - Servidor de Minecraft Paper 1.21.11 (BlockHost).\n"
               "Started minecraft.service - Servidor de Minecraft Paper 1.21.11 (BlockHost).\nTodo bien\n")

    def test_el_journal_empieza_en_este_arranque(self):
        a = {"inicio": 100, "desde": 100}
        self.assertEqual(self.en_linux(self.JOURNAL, a)["problemas"], [])
        self.assertEqual(self.en_linux(self.JOURNAL, {"inicio": 100, "desde": 40})["problemas"][0]["id"], "puerto")          # acaba de caerse: cuenta la vez anterior
        self.assertEqual(self.en_linux(self.JOURNAL)["problemas"][0]["id"], "puerto")          # un agente de antes no lo dice

    def test_se_lee_lo_que_dijo_java_al_romperse_y_se_devuelve_el_arranque(self):
        a = {"inicio": 100, "desde": 100}
        r = self.en_linux("", a, java="# java.lang.OutOfMemoryError: x")
        self.assertEqual((r["problemas"][0]["id"], r["arranque"]), ("sin_ram", a))


if __name__ == "__main__":
    unittest.main()
