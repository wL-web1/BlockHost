"""Pruebas de las piezas de Windows del agente (minipc/winsrv.py). Sin tocar registro ni firewall reales.

    cd minipc && python -m unittest pruebas.prueba_winsrv_agente -v
"""
import base64
import os
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import winsrv as W  # noqa: E402


class PruebaOpciones(unittest.TestCase):
    def test_opcion_nunca_dormir(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(W, "OPCIONES_F", os.path.join(d, "o.json")), \
                mock.patch.object(W, "inicio_activado", return_value=False):
            self.assertIs(W.opciones()["nunca_dormir"], False)
            W.guardar_opciones({"nunca_dormir": True})
            o = W.opciones()
            self.assertIs(o["nunca_dormir"], True)
            self.assertIsInstance(o["nunca_dormir"], bool)
            with self.assertRaises(ValueError):
                W.guardar_opciones({"nunca_dormir": "si"})

    def _paso(self, nunca, no_dormir, activo, jugadores):
        o = {"nunca_dormir": nunca, "no_dormir": no_dormir, "respaldo_diario": False, "hora_respaldo": "04:00"}
        e = {"caido": False, "frenado": False, "activo": activo, "instalado": False}
        with mock.patch.object(W, "estado", return_value=e), mock.patch.object(W, "opciones", return_value=o), \
                mock.patch.object(W, "jugadores_conectados", return_value=jugadores), \
                mock.patch.object(W, "_mantener_despierta") as md:
            W.vigilar_paso({})
        return md

    def test_guardian_nunca_dormir_siempre_despierta(self):
        self._paso(True, False, False, 0).assert_called_once_with(True)

    def test_guardian_sin_opcion_y_sin_jugadores_deja_dormir(self):
        self._paso(False, True, True, 0).assert_called_once_with(False)

    def test_guardian_no_dormir_con_jugadores(self):
        self._paso(False, True, True, 2).assert_called_once_with(True)


class PruebaAgente(unittest.TestCase):
    def test_comando_agente_fuente(self):
        c = W.comando_agente()
        self.assertEqual([os.path.basename(c[-2]), c[-1]], ["servidor.py", "--agente"])

    def test_comando_agente_congelado(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", "C:/x/BlockHost.exe"):
            self.assertEqual(W.comando_agente(), ["C:/x/BlockHost.exe", "--agente"])

    def test_inicio_agente(self):
        reg = {}
        W.poner_inicio_agente(True, escribir=lambda n, v: reg.__setitem__(n, v) if v is not None else reg.pop(n, None))
        self.assertEqual(list(reg), ["BlockHostAgente"])
        self.assertIn("--agente", reg["BlockHostAgente"])
        self.assertTrue(W.inicio_agente_activado(leer=reg.get))
        W.poner_inicio_agente(False, escribir=lambda n, v: reg.__setitem__(n, v) if v is not None else reg.pop(n, None))
        self.assertEqual(reg, {})
        self.assertFalse(W.inicio_agente_activado(leer=reg.get))

    def test_lanzar_agente_separado_sin_ventana(self):
        with mock.patch.object(W.subprocess, "Popen") as p:
            W.lanzar_agente()
        args, kw = p.call_args
        self.assertEqual(args[0], W.comando_agente())
        self.assertEqual(kw["creationflags"], W.FLAGS)


class PruebaFirewall(unittest.TestCase):
    def test_reglas_incluyen_agente(self):
        salidas = {
            "BlockHost Minecraft": b"LocalPort:   25565\r\n",
            "BlockHost Agente": b"LocalPort:   25590-25599\r\nLocalPort:   25591\r\n",
        }

        def falso(cmd, **kw):
            nombre = cmd[5].split("=", 1)[1]
            return mock.Mock(stdout=salidas[nombre])
        with mock.patch.object(W.subprocess, "run", side_effect=falso):
            p = W.reglas_firewall()
        self.assertIn(25565, p)
        self.assertTrue({25590, 25591, 25599} <= p)
        self.assertEqual(W.REGLA_FW_AGENTE, "BlockHost Agente")

    def test_abrir_firewall_agrega_regla_agente(self):
        capturado = []

        def falso(cmd, **kw):
            capturado.append(cmd)
            return mock.Mock(stdout=b"", stderr=b"")
        with mock.patch.object(W.subprocess, "run", side_effect=falso), \
                mock.patch.object(W, "_puerto_juego", return_value=25565), mock.patch.object(W, "_puerto_bedrock", return_value=None), \
                mock.patch.object(W, "estado_firewall", return_value={"abierto": True, "puertos": [25565], "faltan": []}):
            W.abrir_firewall()
        ps = capturado[0][-1]
        interno = ps.split("'")[-2]
        script = base64.b64decode(interno).decode("utf-16-le")
        self.assertEqual(len(capturado), 1)                      # una sola elevacion UAC
        self.assertIn('name="BlockHost Agente"', script)
        self.assertIn("protocol=TCP localport=25590-25599 profile=private", script)
        self.assertIn("protocol=UDP localport=25591 profile=private", script)
        self.assertIn('name="BlockHost Minecraft"', script)


if __name__ == "__main__":
    unittest.main()
