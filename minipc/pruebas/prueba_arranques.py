"""arranques.py: cada vez que prende Minecraft es una sesion aparte, con su principio, su final y sus registros.

    python -B -m unittest minipc/pruebas/prueba_arranques.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import arranques as A  # noqa: E402
import novamc  # noqa: E402
import perfil  # noqa: E402
import winsrv as W  # noqa: E402

AHORA = 1_800_000_000


class Base(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.p = perfil.Perfil("pruebaarr", "", self.casa, "minecraft-pruebaarr")
        os.makedirs(self.p.datos)
        os.makedirs(self.p.carpeta)
        reloj = mock.patch.object(A.time, "time", return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)

    def poner(self, ruta, texto, hace):
        ruta = os.path.join(self.p.carpeta, *ruta.split("/"))
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)
        os.utime(ruta, (AHORA - hace, AHORA - hace))


class EnWindows(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(A, "WINDOWS", True)
        p.start()
        self.addCleanup(p.stop)

    def test_un_arranque_entero(self):
        with open(os.path.join(self.p.datos, "config.json"), "w") as f:
            json.dump({"servidor": {"tipo": "fabric", "version": "1.21.11", "loader": "0.18"}}, f)
        A.empezo(self.p, 77, AHORA - 60)
        a = A.actual(self.p)
        self.assertEqual((a["pid"], a["inicio"], a["fin"], a["motivo"], a["tipo"], a["version"]), (77, AHORA - 60, None, None, "fabric", "1.21.11"))
        A.termino(self.p, 77, AHORA - 5, 1)
        a = A.actual(self.p)
        self.assertEqual((a["fin"], a["codigo"], a["motivo"]), (AHORA - 5, 1, "cayo"))

    def test_por_que_termino(self):
        for antes, codigo, sale in ((None, 0, "cerro"), (None, None, "cayo"), (None, 1, "cayo"), ("apagado", 0, "apagado"), ("apagado", 1, "apagado"), ("forzado", 1, "forzado")):
            with self.subTest(antes=antes, codigo=codigo):
                A.empezo(self.p, 5, AHORA - 9)
                if antes:
                    A.anotar_motivo(self.p, antes)
                A.termino(self.p, 5, AHORA, codigo)
                self.assertEqual(A.actual(self.p)["motivo"], sale)

    def test_quien_sepa_el_codigo_despues_lo_completa_y_nadie_lo_borra(self):
        """La app y el vigilante miran el mismo proceso, y solo uno puede saber con que codigo salio."""
        A.empezo(self.p, 5, AHORA - 9)
        A.termino(self.p, 5, AHORA - 3, None)
        A.termino(self.p, 5, AHORA - 2, 0)
        A.termino(self.p, 5, AHORA - 1, None)
        a = A.actual(self.p)
        self.assertEqual((a["fin"], a["codigo"], a["motivo"]), (AHORA - 3, 0, "cerro"))

    def test_el_final_de_otro_proceso_no_cuenta(self):
        A.empezo(self.p, 5, AHORA - 9)
        A.termino(self.p, 4, AHORA, 1)
        self.assertIsNone(A.actual(self.p)["fin"])

    def test_solo_se_guardan_los_ultimos(self):
        for i in range(A.GUARDADOS + 5):
            A.empezo(self.p, i + 1, AHORA + i)
        self.assertEqual(len(A.leer(self.p)), A.GUARDADOS)
        self.assertEqual(A.actual(self.p)["pid"], A.GUARDADOS + 5)

    def test_un_archivo_roto_no_estorba(self):
        for texto in ("{roto", "{}", "[1, null]", ""):
            with open(os.path.join(self.p.datos, "arranques.json"), "w") as f:
                f.write(texto)
            self.assertEqual(A.leer(self.p), [])
            A.empezo(self.p, 3, AHORA)
            self.assertEqual(A.actual(self.p)["pid"], 3)

    def test_uno_que_prendio_antes_de_actualizar_blockhost(self):
        self.assertIsNone(A.actual(self.p))
        with open(os.path.join(self.p.datos, "servidor.pid"), "w") as f:
            json.dump({"pid": 9, "inicio": AHORA - 100}, f)
        self.assertEqual((A.actual(self.p)["pid"], A.actual(self.p)["inicio"]), (9, AHORA - 100))

    def test_si_volvio_a_prender_tras_una_caida_se_mira_tambien_la_anterior(self):
        A.empezo(self.p, 1, AHORA - 500)
        A.termino(self.p, 1, AHORA - 60, 1)
        A.empezo(self.p, 2, AHORA - 40)
        self.assertEqual(A.actual(self.p)["desde"], AHORA - 500)

    def test_si_lleva_rato_bien_o_la_anterior_se_apago_no(self):
        A.empezo(self.p, 1, AHORA - 9000)
        A.termino(self.p, 1, AHORA - 8000, 1)
        A.empezo(self.p, 2, AHORA - 7990)
        self.assertEqual(A.actual(self.p)["desde"], AHORA - 7990)
        A.empezo(self.p, 3, AHORA - 500)
        A.anotar_motivo(self.p, "apagado")
        A.termino(self.p, 3, AHORA - 60, 0)
        A.empezo(self.p, 4, AHORA - 40)
        self.assertEqual(A.actual(self.p)["desde"], AHORA - 40)


class EnLinux(Base):
    def setUp(self):
        super().setUp()
        for quien, que, valor in ((A, "WINDOWS", False), (A, "_reloj", lambda: 10_000.0)):
            p = mock.patch.object(quien, que, valor)
            p.start()
            self.addCleanup(p.stop)

    def systemd(self, empezo=0, termino=0, codigo=0, estado=0, reinicios=0):
        dicho = (f"ExecMainStartTimestampMonotonic={int(empezo * 1e6)}\nExecMainExitTimestampMonotonic={int(termino * 1e6)}\n"
                 f"ExecMainCode={codigo}\nExecMainStatus={estado}\nExecMainPID=44\nNRestarts={reinicios}\n")
        with mock.patch.object(A.subprocess, "run", return_value=mock.Mock(stdout=dicho.encode())) as correr:
            a = A.actual(self.p)
        self.assertIn("minecraft-pruebaarr", correr.call_args.args[0])
        return a

    def test_corriendo(self):
        a = self.systemd(empezo=9_900)
        self.assertEqual((a["inicio"], a["fin"], a["codigo"], a["motivo"], a["desde"]), (AHORA - 100, None, None, None, AHORA - 100))

    def test_terminado(self):
        for codigo, estado, motivo in ((1, 0, "apagado"), (1, 143, "apagado"), (2, 15, "apagado"), (1, 1, "cayo"), (2, 9, "cayo"), (3, 6, "cayo")):
            with self.subTest(codigo=codigo, estado=estado):
                a = self.systemd(empezo=9_000, termino=9_500, codigo=codigo, estado=estado)
                self.assertEqual((a["fin"], a["codigo"], a["motivo"]), (AHORA - 500, estado, motivo))

    def test_el_final_de_la_vez_anterior_no_cuenta(self):
        self.assertIsNone(self.systemd(empezo=9_900, termino=9_800, codigo=1, estado=1)["fin"])

    def test_si_systemd_lo_acaba_de_volver_a_prender_se_mira_un_poco_antes(self):
        self.assertEqual(self.systemd(empezo=9_900, reinicios=2)["desde"], AHORA - 100 - A.REBOTE_S)
        self.assertEqual(self.systemd(empezo=5_000, reinicios=2)["desde"], AHORA - 5_000)

    def test_nunca_prendio_o_no_hay_systemd(self):
        self.assertIsNone(self.systemd())
        for falla in (OSError(), subprocess.TimeoutExpired("x", 1)):
            with mock.patch.object(A.subprocess, "run", side_effect=falla):
                self.assertIsNone(A.actual(self.p))


class LoQueDijo(Base):
    """Cada registro cuenta solo si es de este arranque."""
    def dicho(self, arranque):
        with mock.patch.object(A, "actual", return_value=arranque), mock.patch.object(novamc, "PERFIL", self.p), \
                mock.patch.dict(novamc.CONFIG, server_dir=self.p.carpeta):
            return novamc.registros()

    def test_lo_de_otro_arranque_no_sale(self):
        self.poner("logs/latest.log", "viejo", 3600)
        self.poner("crash-reports/crash-1.txt", "viejo", 3600)
        self.poner("hs_err_pid3.log", "# viejo", 3600)
        r = self.dicho({"inicio": AHORA - 60, "desde": AHORA - 60})
        self.assertEqual((r["log"], r["crash"], r["java"]), ("", "", ""))

    def test_lo_de_este_si(self):
        self.poner("logs/latest.log", "nuevo", 10)
        self.poner("crash-reports/crash-1.txt", "algo", 10)
        self.poner("hs_err_pid3.log", "#\n# EXCEPTION_ACCESS_VIOLATION\n\nUSERNAME=ana\n", 10)
        a = {"inicio": AHORA - 60, "desde": AHORA - 60, "fin": None}
        r = self.dicho(a)
        self.assertEqual((r["log"], r["crash"], r["arranque"]), ("nuevo", "crash-1.txt\nalgo", a))
        self.assertIn("EXCEPTION_ACCESS_VIOLATION", r["java"])
        self.assertNotIn("ana", r["java"])          # lo de abajo trae variables y rutas de la PC

    def test_sin_saber_cuando_prendio_vale_lo_de_hoy_como_antes(self):
        self.poner("logs/latest.log", "x", 90_000)
        self.poner("crash-reports/crash-1.txt", "hoy", 3600)
        r = self.dicho(None)
        self.assertEqual((r["log"], r["crash"], r["arranque"]), ("x", "crash-1.txt\nhoy", None))
        self.poner("crash-reports/crash-1.txt", "ayer", 90_000)
        self.assertEqual(self.dicho(None)["crash"], "")


class ElVigilante(unittest.TestCase):
    """winsrv.py anota cada arranque y como termino, con procesos de verdad."""
    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.addCleanup(W.usar, W.PERFIL)
        W.usar(perfil.Perfil("pruebaarr", "", self.casa, "minecraft-pruebaarr"))
        os.makedirs(W.NOVA)
        os.makedirs(W.DIR)
        for quien, que, valor in ((W, "_anotar", mock.Mock()), (A, "WINDOWS", True), (W, "_soltar_puerto", mock.Mock()), (W, "PASO_APAGADO_S", 0.05),
                                  (W, "_rcon", mock.Mock(side_effect=OSError()))):
            p = mock.patch.object(quien, que, valor)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, BLOCKHOST_PRUEBA_SIN_ENCIERRO="1")
        p.start()
        self.addCleanup(p.stop)

    def prender(self, codigo):
        W._guardar_json(W.ARRANQUE, {"java": sys.executable, "args": []})
        real = subprocess.Popen
        with mock.patch.object(W.subprocess, "Popen", side_effect=lambda cmd, **k: real([sys.executable, "-c", codigo], **k)) as popen:
            pid = W.prender()
        self.assertTrue(popen.called)
        return pid

    def esperar_final(self):
        fin = time.monotonic() + 10
        while time.monotonic() < fin:
            with mock.patch.object(W, "proceso", return_value=None if not W._vivo_win(W._leer_json(W.PID_F)["pid"]) else True):
                W.estado()
            if A.actual(W.PERFIL)["fin"]:
                return A.actual(W.PERFIL)
            time.sleep(0.05)
        self.fail("no termino")

    @unittest.skipUnless(os.name == "nt", "el codigo de salida se pide a Windows")
    def test_se_sabe_con_que_codigo_salio(self):
        pid = self.prender("import sys, time; time.sleep(0.5); sys.exit(7)")
        a = self.esperar_final()
        self.assertEqual((a["pid"], a["codigo"], a["motivo"]), (pid, 7, "cayo"))
        self.assertGreater(a["fin"], a["inicio"])
        self.assertLess(abs(a["fin"] - time.time()), 10)

    @unittest.skipUnless(os.name == "nt", "winsrv es de Windows")
    def test_apagarlo_no_es_una_caida(self):
        self.prender("import time; time.sleep(0.6)")
        with mock.patch.object(W, "proceso", side_effect=lambda: True if W._vivo_win(W._leer_json(W.PID_F)["pid"]) else None):
            self.assertTrue(W.detener(5, a_proposito=False))
            W.estado()
        self.assertEqual(A.actual(W.PERFIL)["motivo"], "apagado")


if __name__ == "__main__":
    unittest.main()
