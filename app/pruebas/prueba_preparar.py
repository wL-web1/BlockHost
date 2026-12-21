# revisar: 1 por proceso
"""Preparar el mundo: empieza, muestra el avance, se pausa con jugadores, sobrevive a un reinicio y se puede cancelar. Con el Minecraft y el Chunky de mentira."""
import json
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas import prueba_motor as motor  # noqa: E402
from pruebas.falso.casa import MINIPC, WINDOWS  # noqa: E402

sys.path.insert(0, MINIPC)
import preparar as P  # noqa: E402

setUpModule, tearDownModule = motor.setUpModule, motor.tearDownModule
PROGRESO = "[Chunky] Task running for world. Processed: 1200 chunks (12.34%), ETA: 1:02:05, Rate: 30.0 cps, Current: 3, -4"


class Numeros(unittest.TestCase):
    def test_lee_el_avance_en_cualquier_idioma(self):
        self.assertEqual(P._avance(PROGRESO), {"pct": 12.34, "falta_s": 3725})
        self.assertEqual(P._avance("[Chunky] Aufgabe: 1200 (12,34%), ETA: 0:00:09")["pct"], 12.34)
        self.assertIsNone(P._avance("[Chunky] No tasks running."))
        self.assertIsNone(P._avance(PROGRESO.replace("1:02:05", "0:00:00"))["falta_s"])

    def test_mira_el_suyo_si_hay_dos(self):
        self.assertEqual(P._avance(PROGRESO.replace("world", "world_nether") + "\n" + PROGRESO.replace("12.34", "50.00"), "world.")["pct"], 50)


@unittest.skipUnless(WINDOWS, "BlockHost maneja el proceso de Java directamente solo en Windows; en Linux lo hace systemd")
class Preparar(motor.Base):
    prender = motor.Motor.prender

    def setUp(self):
        super().setUp()
        self.casa = motor.casa
        self.p = self.W.PERFIL
        self.casa.poner_mod("chunky", carpeta="mods")
        libre = mock.patch.object(P, "_libre_mb", return_value=100_000)
        self.libre = libre.start()
        self.addCleanup(libre.stop)
        vigilante = mock.patch.object(self.W, "lanzar_guardian")          # aqui las vueltas las da la prueba
        self.vigilante = vigilante.start()
        self.addCleanup(vigilante.stop)

    def pedir(self, que, **datos):
        return self.S.accion({"tipo": "preparar_mundo", "que": que, **datos})

    def trabajo(self):
        return P.ver(self.p)["trabajo"]

    def vuelta(self):
        P.paso(self.p, espera=5)
        return self.trabajo()

    def ordenes(self):
        return self.casa.leer("chunky.log").split("\n")[:-1]

    def test_empieza_avanza_y_termina(self):
        self.casa.falso(chunky_por_s=4000)
        self.prender()
        self.assertEqual(self.pedir("empezar", tamano="pequeno")[0], 0)
        self.vigilante.assert_called_once()
        self.assertIn("radius 1000", self.ordenes())
        self.assertIn("world minecraft:overworld", self.ordenes())
        time.sleep(1)
        t = self.vuelta()
        self.assertEqual((t["estado"], t["falta_s"]), ("avanza", 65))
        self.assertTrue(0 < t["pct"] < 100, t)
        self.assertGreater(P.despertador.despierto_hasta(self.p.datos, time.time()), time.time() + 3000)          # el que apaga solo no lo duerme a la mitad
        self.assertTrue(P.avanza(self.p))
        self.casa.falso(chunky_por_s=100_000)
        time.sleep(0.5)
        t = self.vuelta()
        self.assertEqual((t["estado"], t["pct"]), ("listo", 100))
        self.assertFalse(P.avanza(self.p))
        self.assertFalse(P.paso(self.p))

    def test_con_gente_se_pausa_y_luego_sigue(self):
        self.casa.falso(chunky_por_s=500)
        self.prender()
        self.pedir("empezar", tamano="mediano")
        time.sleep(0.5)
        self.casa.falso(chunky_por_s=500, jugadores=["Ana"])
        t = self.vuelta()
        self.assertEqual(t["estado"], "jugadores")
        self.assertEqual(self.ordenes()[-1], "pause minecraft:overworld")
        self.assertFalse(P.avanza(self.p))
        self.casa.falso(chunky_por_s=500)
        self.assertEqual(self.vuelta()["estado"], "avanza")
        self.assertIn("continue minecraft:overworld", self.ordenes())

    def test_con_gente_no_empieza_hasta_que_se_vayan(self):
        self.casa.falso(jugadores=["Ana"])
        self.prender()
        self.pedir("empezar", tamano="pequeno")
        self.assertEqual(self.trabajo()["estado"], "jugadores")
        self.assertNotIn("start", self.ordenes())
        self.casa.falso(chunky_por_s=10)
        self.assertEqual(self.vuelta()["estado"], "avanza")
        self.assertIn("start", self.ordenes())

    def test_pausar_seguir_y_cancelar(self):
        self.casa.falso(chunky_por_s=100)
        self.prender()
        self.pedir("empezar", tamano="mediano")
        self.pedir("pausar")
        self.assertEqual(self.vuelta()["estado"], "pausa")          # ni el vigilante lo despierta
        self.assertEqual(self.ordenes()[-1], "pause minecraft:overworld")
        self.pedir("seguir")
        self.assertEqual(self.trabajo()["estado"], "avanza")
        self.pedir("cancelar")
        self.assertIsNone(self.trabajo())
        self.assertEqual(self.ordenes()[-2:], ["cancel minecraft:overworld", "confirm"])
        self.assertIn("cancelled=true", self.casa.leer("config", "chunky", "tasks", "minecraft", "overworld.properties"))
        self.pedir("empezar", tamano="pequeno")          # y se puede empezar otra vez
        self.assertEqual(self.trabajo()["estado"], "avanza")

    def test_sobrevive_a_un_reinicio(self):
        self.casa.falso(chunky_por_s=500)
        self.prender()
        self.pedir("empezar", tamano="mediano")
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "stop"})
        self.assertEqual(self.vuelta()["estado"], "apagado")
        tarea = self.casa.ruta("config", "chunky", "tasks", "minecraft", "overworld.properties")
        self.assertTrue(os.path.isfile(tarea))
        self.prender()
        self.assertEqual(self.vuelta()["estado"], "avanza")

    def test_el_vigilante_da_las_vueltas(self):
        self.casa.falso(chunky_por_s=100)
        self.prender()
        self.pedir("empezar", tamano="mediano")
        self.casa.falso(chunky_por_s=100, jugadores=["Ana"])
        opciones = {**self.W.OPCIONES_DEF, "no_dormir": True, "respaldo_diario": False}
        with mock.patch.object(self.W, "opciones", return_value=opciones), mock.patch.object(self.W, "_mantener_despierta") as despierta:
            self.W.vigilar_paso({"despierta": False})
            self.assertEqual(self.trabajo()["estado"], "jugadores")
            self.casa.falso(chunky_por_s=100)
            self.W.vigilar_paso({"despierta": False})
        self.assertEqual(self.trabajo()["estado"], "avanza")
        self.assertEqual(despierta.call_args.args, (True,))          # la PC tampoco se duerme a la mitad

    def test_el_de_linux_da_vueltas_hasta_terminar(self):
        self.casa.falso(chunky_por_s=20_000)
        self.prender()
        self.pedir("empezar", tamano="pequeno")
        with mock.patch.object(P, "VUELTA_S", 0.2):
            P.cuidar(self.p)
        self.assertEqual(self.trabajo()["estado"], "listo")

    def test_dice_que_falta(self):
        def no(tamano="pequeno"):
            with self.assertRaises((RuntimeError, ValueError)) as e:
                self.pedir("empezar", tamano=tamano)
            return str(e.exception)
        self.assertIn("todavía no existe", no())          # nunca se ha prendido
        self.prender()
        self.libre.return_value = 3000
        self.assertEqual([t["cabe"] for t in P.ver(self.p)["tamanos"]], [True, False, False])
        with self.assertRaisesRegex(ValueError, "No hay espacio"):
            P.empezar(self.p, "grande")
        os.remove(self.casa.ruta("mods", "chunky-1.0.jar"))
        self.assertIn("Falta instalar Chunky", no())
        for malo in ("enorme", None, "pequeno; stop"):
            with self.subTest(malo), self.assertRaises(ValueError):
                self.pedir("empezar", tamano=malo)
        with open(os.path.join(self.casa.nova, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"servidor": {"tipo": "vanilla"}}, f)
        self.assertEqual(P.ver(self.p)["usa"], "")
        self.assertIn("no acepta mods ni plugins", no())

    def test_si_chunky_no_contesta_lo_dice(self):
        os.remove(self.casa.ruta("mods", "chunky-1.0.jar"))
        self.prender()
        self.casa.poner_mod("chunky", carpeta="mods-desactivados")          # instalado pero sin reiniciar
        with mock.patch.object(P, "_puesto", return_value=True):
            P.empezar(self.p, "pequeno")
        self.assertEqual((self.trabajo()["estado"], self.trabajo()["motivo"]), ("error", P.SIN_CHUNKY))
        self.assertFalse(P.paso(self.p))

    def test_sin_disco_se_detiene(self):
        self.casa.falso(chunky_por_s=100)
        self.prender()
        self.pedir("empezar", tamano="pequeno")
        self.libre.return_value = 100
        self.assertEqual((self.vuelta()["estado"], self.trabajo()["motivo"]), ("error", P.SIN_ESPACIO))
        self.assertTrue(self.ordenes()[-1].startswith("pause"))
        self.libre.return_value = 100_000
        P.seguir(self.p)
        self.assertEqual(self.trabajo()["estado"], "avanza")


if __name__ == "__main__":
    unittest.main()
