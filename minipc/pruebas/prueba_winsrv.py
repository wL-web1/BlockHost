"""winsrv.py: un solo Java por servidor, apagar sin perder el mundo, no dormir con gente jugando y el respaldo aparte.
Sin Java ni Minecraft de verdad.

    python -B -m unittest minipc/pruebas/prueba_winsrv.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import perfil  # noqa: E402
import encierro  # noqa: E402
import winsrv as W  # noqa: E402


class ConCasa(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.antes = W.PERFIL
        W.usar(perfil.Perfil("pruebawin", "", self.casa, "minecraft-pruebawin"))
        self.addCleanup(W.usar, self.antes)
        os.makedirs(W.NOVA)
        self.log = []
        p = mock.patch.object(W, "_anotar", side_effect=self.log.append)
        p.start()
        self.addCleanup(p.stop)


class PruebaJavaAlPrender(ConCasa):
    """El Java que bajo BlockHost se revisa cada vez; si esta danado se cambia solo, y sin internet se intenta con lo que hay."""
    def prender(self, java, asegurar):
        os.makedirs(os.path.dirname(java), exist_ok=True)
        W._guardar_json(W.ARRANQUE, {"java": java, "args": []})
        with mock.patch.object(W.java_propio, "asegurar", side_effect=asegurar) as f, mock.patch.object(W.java_propio, "de_blockhost", lambda r: 21 if "java" in r.split(os.sep)[-4:-3] else None), \
                mock.patch.object(W, "_soltar_puerto"), mock.patch.object(encierro, "prender", return_value=77, create=True), mock.patch.object(encierro, "como_fue"):
            W.prender()
        return f.call_args_list

    def test_se_revisa_el_de_blockhost_y_no_el_de_la_persona(self):
        propio, ajeno = os.path.join(self.casa, "java", "21", "bin", "java.exe"), os.path.join(self.casa, "otro", "java.exe")
        self.assertEqual(self.prender(propio, lambda n: open(propio, "w").close()), [mock.call(21)])
        os.makedirs(os.path.dirname(ajeno))
        open(ajeno, "w").close()
        self.assertEqual(self.prender(ajeno, None), [])

    def test_si_no_se_pudo_arreglar(self):
        propio = os.path.join(self.casa, "java", "21", "bin", "java.exe")
        falla = W.java_propio.NoSePudo("No hay internet. Revísalo y prueba otra vez.")
        with self.assertRaisesRegex(RuntimeError, "No hay internet"):
            self.prender(propio, falla)
        open(propio, "w").close()
        self.prender(propio, falla)          # esta, aunque algo no cuadre: mejor intentarlo que no prender
        self.assertIn("No hay internet", " ".join(self.log))


class PruebaUnSoloJava(ConCasa):
    def _arranque(self):
        java = os.path.join(self.casa, "java.exe")
        open(java, "w").close()
        W._guardar_json(W.ARRANQUE, {"java": java, "args": ["-jar", "server.jar"]})

    def test_dos_que_prenden_a_la_vez_lanzan_un_solo_java(self):
        self._arranque()
        lanzados = []

        def popen(*a, **k):
            lanzados.append(a)
            time.sleep(0.3)          # lo que tarda Windows en crear el proceso: el otro mira justo ahora
            return mock.Mock(pid=4242)
        enc = mock.Mock(prender=mock.Mock(return_value=None))
        with mock.patch.object(W, "proceso", side_effect=lambda: True if os.path.exists(W.PID_F) else None), \
                mock.patch.object(W, "_soltar_puerto"), mock.patch.dict(sys.modules, {"encierro": enc}), \
                mock.patch.object(W.subprocess, "Popen", side_effect=popen):
            hilos = [threading.Thread(target=W.prender) for _ in range(2)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join(10)
        self.assertEqual(len(lanzados), 1)

    def test_si_otro_esta_prendiendo_y_no_termina_avisa(self):
        self._arranque()
        otro = W._candado(W.PRENDIENDO_F)
        self.addCleanup(W._soltar_candado, otro)
        with mock.patch.object(W, "ESPERA_PRENDER_S", 0.3), mock.patch.object(W, "proceso", return_value=None), \
                mock.patch.object(W.subprocess, "Popen") as popen, self.assertRaisesRegex(RuntimeError, "Otro programa"):
            W.prender()
        popen.assert_not_called()

    def test_el_candado_se_suelta_al_terminar(self):
        with W._prendiendo():
            self.assertIsNone(W._candado(W.PRENDIENDO_F))
        f = W._candado(W.PRENDIENDO_F)
        self.assertIsNotNone(f)
        W._soltar_candado(f)

    def test_un_segundo_vigilante_no_arranca(self):
        otro = W._candado(W.CANDADO_GUARDIAN_F)
        self.addCleanup(W._soltar_candado, otro)
        with mock.patch.object(W, "_guardar_json") as guardar, mock.patch.object(W, "_vigilar") as vigilar:
            W.guardian()
        vigilar.assert_not_called()
        guardar.assert_not_called()


class PruebaCaidas(ConCasa):
    """Que cuenta como caida y cuando se deja de intentar."""
    def setUp(self):
        super().setUp()
        self.inicio = time.time() - 60
        for ruta, d in ((W.PID_F, {"pid": 7, "inicio": self.inicio}), (os.path.join(W.NOVA, "arranque.json"), {"java": "java", "args": []})):
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(d, f)
        self.prendio = 0
        for nombre, valor in (("proceso", lambda: None), ("_como_termino", lambda pid: (time.time(), self.codigo)), ("termino_de_prender", lambda: self.termino),
                              ("psutil", mock.Mock(Error=OSError, boot_time=lambda: self.prendio))):
            p = mock.patch.object(W, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.codigo, self.termino = 1, True
        W.arranques.empezo(W.PERFIL, 7, self.inicio)

    def test_escribir_stop_no_es_una_caida(self):
        self.assertTrue(W.estado()["caido"])
        self.codigo = 0
        self.assertFalse(W.estado()["caido"])
        os.makedirs(os.path.join(W.DIR, "crash-reports"))
        open(os.path.join(W.DIR, "crash-reports", "crash-1.txt"), "w").close()
        self.assertTrue(W.estado()["caido"])          # termino con 0, pero dejo un informe de error

    def test_apagar_la_pc_no_es_una_caida(self):
        self.prendio = time.time() - 10
        self.assertFalse(W.estado()["caido"])

    def test_un_modpack_que_tarda_en_caerse_tambien_se_frena(self):
        for termino, frenado in ((False, True), (True, False)):
            with self.subTest(termino=termino):
                self.termino = termino
                W.quitar_freno()
                for hace in (1500, 1000, 500, 0):
                    with mock.patch.object(W.time, "time", return_value=time.time() - hace):
                        W.anotar_caida()
                self.assertEqual(W.frenado(), frenado)

    def test_lee_las_caidas_de_una_version_de_antes(self):
        W._guardar_json(W.CAIDAS_F, [time.time() - 400, time.time() - 5, "x", None])
        self.assertEqual(len(W.caidas_recientes()), 1)


class PruebaApagar(ConCasa):
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.dirname(W.CONSOLA))
        open(W.CONSOLA, "wb").close()
        self.proc = mock.MagicMock()
        for nombre, valor in (("PASO_APAGADO_S", 0.01), ("SIGUE_GUARDANDO_S", 0.3), ("APAGADO_MAX_S", 3),
                              ("psutil", mock.Mock(Error=OSError))):
            p = mock.patch.object(W, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def test_mientras_guarda_el_mundo_se_le_espera(self):
        vueltas = []

        def proceso():
            vueltas.append(1)
            if len(vueltas) > 40:
                return None
            with open(W.CONSOLA, "ab") as f:
                f.write(b"[Server thread/INFO]: Saving chunks for level 'world'\n")
            return self.proc
        with mock.patch.object(W, "proceso", side_effect=proceso), mock.patch.object(W, "_rcon"):
            self.assertTrue(W.detener(espera=0.05))
        self.proc.kill.assert_not_called()

    def test_si_hay_que_cerrarlo_a_la_fuerza_queda_anotado(self):
        vivo = [True]
        self.proc.kill.side_effect = lambda: vivo.__setitem__(0, False)
        with mock.patch.object(W, "proceso", side_effect=lambda: self.proc if vivo[0] else None), \
                mock.patch.object(W, "_rcon", side_effect=ConnectionRefusedError("sin consola")):
            self.assertTrue(W.detener(espera=0.05))
        self.proc.kill.assert_called_once_with()
        self.assertTrue(any("consola no contestó" in x for x in self.log))
        self.assertTrue(any("a la fuerza" in x for x in self.log))
        with open(W.CONSOLA, "rb") as f:
            self.assertIn(W.MARCA_FORZADO, f.read())


class PruebaNoDormirConGente(ConCasa):
    def test_sin_consola_pregunta_al_juego(self):
        with mock.patch.object(W, "_rcon", side_effect=OSError("no")), mock.patch.object(W, "_puerto_juego", return_value=25570), \
                mock.patch("novamc.ping_minecraft", return_value={"en_linea": True, "jugadores": 3}) as ping:
            self.assertEqual(W.jugadores_conectados(), 3)
        self.assertEqual(ping.call_args.args[:2], ("127.0.0.1", 25570))

    def test_si_no_se_sabe_no_dice_cero(self):
        with mock.patch.object(W, "_rcon", side_effect=OSError("no")), mock.patch("novamc.ping_minecraft", return_value={"en_linea": False}):
            self.assertIsNone(W.jugadores_conectados())

    def test_si_no_se_sabe_la_pc_sigue_despierta(self):
        o = {**W.OPCIONES_DEF, "respaldo_diario": False}
        e = {"caido": False, "frenado": False, "activo": True, "instalado": True}
        with mock.patch.object(W, "cambiando", return_value=False), mock.patch.object(W, "_horarios"), \
                mock.patch.object(W, "_preparar_mundo", return_value=False), mock.patch.object(W, "estado", return_value=e), \
                mock.patch.object(W, "opciones", return_value=o), mock.patch.object(W, "jugadores_conectados", return_value=None), \
                mock.patch.object(W, "_mantener_despierta") as md:
            W.vigilar_paso({})
        md.assert_called_once_with(True)


class PruebaRespaldoAparte(ConCasa):
    def _vuelta(self, previo, proc=None):
        o = {**W.OPCIONES_DEF, "respaldo_diario": True, "hora_respaldo": "00:00", "nunca_dormir": True}
        e = {"caido": False, "frenado": False, "activo": True, "instalado": True}
        with mock.patch.object(W, "cambiando", return_value=False), mock.patch.object(W, "_horarios"), \
                mock.patch.object(W, "_preparar_mundo", return_value=False), mock.patch.object(W, "estado", return_value=e), \
                mock.patch.object(W, "opciones", return_value=o), mock.patch.object(W, "_mantener_despierta"), \
                mock.patch.object(W, "_ultimo_respaldo_dia", return_value=None), \
                mock.patch.object(W.subprocess, "Popen", return_value=proc) as popen, \
                mock.patch.object(W.subprocess, "run", side_effect=AssertionError("el vigilante no debe esperar al respaldo")):
            return W.vigilar_paso(previo), popen

    def test_el_vigilante_no_espera_al_respaldo(self):
        proc = mock.Mock()
        proc.poll.return_value = None
        previo, popen = self._vuelta({}, proc)
        popen.assert_called_once()
        self.assertIs(previo["respaldando"]["proc"], proc)
        previo, popen = self._vuelta(previo, proc)          # sigue respaldando: no lanza otro
        popen.assert_not_called()
        proc.poll.return_value = 0
        previo, _ = self._vuelta(previo, proc)
        self.assertNotIn("respaldando", previo)
        self.assertEqual(previo["respaldo"], time.strftime("%Y-%m-%d"))
        self.assertIn("respaldo diario -> ok", self.log)

    def test_si_se_cuelga_lo_cierra_y_prueba_mas_tarde(self):
        proc = mock.Mock()
        proc.poll.return_value = None
        previo = {"respaldando": {"proc": proc, "dia": "2026-01-01", "desde": time.time() - W.RESPALDO_MAX_S - 1}}
        previo, _ = self._vuelta(previo, proc)
        proc.kill.assert_called_once_with()
        self.assertNotIn("respaldando", previo)
        self.assertGreater(previo["otro_intento"], time.time())


class PruebaTemporal(ConCasa):
    def test_guardar_no_choca_con_el_temporal_de_otro(self):
        ruta = os.path.join(W.NOVA, "opciones-windows.json")
        os.makedirs(ruta + ".tmp")          # el temporal de otro que esta guardando lo mismo
        W._guardar_json(ruta, {"a": 1})
        self.assertEqual(W._leer_json(ruta), {"a": 1})
        self.assertEqual(sorted(os.listdir(W.NOVA)), ["opciones-windows.json", "opciones-windows.json.tmp"])


if __name__ == "__main__":
    unittest.main()
