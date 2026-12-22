"""Con medidas simuladas sale el veredicto correcto; y las medidas se leen bien del registro."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fluidez  # noqa: E402

NORMAL = {"encendido": True, "mspt": 12.0, "atraso_ticks": 0, "sin_memoria": False, "cpu_pct": 30, "otros_cpu_pct": 8, "otro_programa": None, "xmx_mb": 4096,
          "disponible_mb": 6000, "total_mb": 16000, "espera_disco_pct": 1, "temp_c": 60, "mods": 5, "vision": 10, "simulacion": 8}


class PruebaVeredicto(unittest.TestCase):
    def ver(self, **cambios):
        return fluidez.veredicto({**NORMAL, **cambios})

    def test_todo_normal(self):
        v = self.ver()
        self.assertEqual((v["estado"], v["causa"], v["arreglo"]), ("bien", None, None))

    def test_apagado_no_opina(self):
        self.assertEqual(fluidez.veredicto({"encendido": False})["estado"], "apagado")

    def test_la_causa_segun_las_medidas(self):
        for cambios, estado, causa in (
                ({"disponible_mb": 200}, "justo", "memoria_pc"),
                ({"disponible_mb": 200, "mspt": 70}, "lento", "memoria_pc"),
                ({"mspt": 80, "cpu_pct": 97, "otros_cpu_pct": 60, "otro_programa": "chrome.exe"}, "lento", "otros_programas"),
                ({"mspt": 45, "espera_disco_pct": 40}, "justo", "disco"),
                ({"mspt": 60, "temp_c": 95}, "lento", "calor"),
                ({"sin_memoria": True}, "lento", "memoria_servidor"),
                ({"mspt": 60, "xmx_mb": 1024}, "lento", "memoria_servidor"),
                ({"mspt": 60, "xmx_mb": 2048, "mods": 80}, "lento", "memoria_servidor"),
                ({"mspt": 60, "vision": 16}, "lento", "distancia"),
                ({"mspt": 60, "mods": 80}, "lento", "mods"),
                ({"mspt": 60}, "lento", "mundo"),
                ({"mspt": None, "atraso_ticks": 60}, "justo", "mundo"),          # Minecraft viejo: solo se sabe por el registro
                ({"mspt": None, "atraso_ticks": 900}, "lento", "mundo")):
            with self.subTest(cambios):
                v = self.ver(**cambios)
                self.assertEqual((v["estado"], v["causa"]), (estado, causa))
                self.assertTrue(v["titulo"] and v["texto"] and v["arreglo"]["texto"])

    def test_el_procesador_lleno_por_el_propio_juego_no_culpa_a_otros(self):
        self.assertEqual(self.ver(mspt=60, cpu_pct=98, otros_cpu_pct=5)["causa"], "mundo")

    def test_dice_que_programa_es(self):
        self.assertIn("chrome.exe", self.ver(mspt=80, cpu_pct=97, otros_cpu_pct=60, otro_programa="chrome.exe")["texto"])

    def test_solo_baja_la_distancia_que_esta_alta(self):
        self.assertEqual(self.ver(mspt=60, vision=16)["arreglo"]["cambio"]["cambios"], {"view-distance": "8"})


class PruebaMedidas(unittest.TestCase):
    AHORA = time.struct_time((2026, 1, 15, 0, 2, 0, 3, 15, 0))

    def test_solo_cuentan_los_atrasos_recientes_tambien_a_medianoche(self):
        registro = "\n".join((
            "[23:40:00] [Server thread/WARN]: Can't keep up! Is the server overloaded? Running 9000ms or 180 ticks behind",
            "[23:59:10] [Server thread/WARN]: Can't keep up! Is the server overloaded? Running 2500ms or 50 ticks behind",
            "[00:01:00] [Server thread/WARN]: Can't keep up! Is the server overloaded? Running 1500ms or 30 ticks behind"))
        self.assertEqual(fluidez.atrasos(registro, self.AHORA), (80, False))

    def test_sin_memoria_en_un_error_de_varias_lineas(self):
        self.assertEqual(fluidez.atrasos("[00:01:00] [Server thread/ERROR]: Exception\njava.lang.OutOfMemoryError: Java heap space", self.AHORA), (0, True))
        self.assertEqual(fluidez.atrasos("[20:01:00] [Server thread/ERROR]: Exception\njava.lang.OutOfMemoryError: Java heap space", self.AHORA), (0, False))

    def test_memoria_que_se_le_dio(self):
        for texto, mb in (("java -Xms1G -Xmx4G -jar x", 4096), ("java -Xmx2500M", 2500), ("java -jar x", None)):
            self.assertEqual(fluidez._mb(texto), mb)

    def _linux(self, principal_pid):
        procesos = [{"pid": 100, "ppid": 1, "nombre": "java", "cmd": "java -Xmx2G -jar server.jar", "cpu_pct": 50.0},
                    {"pid": 200, "ppid": 1, "nombre": "java", "cmd": "java -Xmx6G -jar server.jar", "cpu_pct": 5.0}]
        with mock.patch.object(fluidez.novamc, "lista_procesos", return_value={"procesos": procesos, "cpu_total_pct": 60, "memoria": {"disponible_mb": 4000, "total_mb": 16000}}), \
                mock.patch.object(fluidez.novamc, "uso_cpu", return_value={"iowait_pct": 0}), mock.patch.object(fluidez.novamc, "temperaturas", return_value={"max_c": 50}), \
                mock.patch.object(fluidez.novamc, "PERFIL", fluidez.novamc.PERFIL._replace(servicio="minecraft-amigos")), \
                mock.patch.object(fluidez.novamc, "cmd", side_effect=lambda *a, **k: str(principal_pid) if "minecraft-amigos" in a else "999") as cmd:
            m = fluidez._pc_linux()
        return m, cmd

    def test_en_linux_mide_el_java_de_este_servidor(self):
        """Con dos servidores en la PC, el otro Java cuenta como otro programa."""
        m, _ = self._linux(200)
        self.assertEqual((m["encendido"], m["xmx_mb"], m["otro_programa"]), (True, 6144, "java"))

    def test_en_linux_si_este_esta_apagado_no_mira_el_de_otro(self):
        m, _ = self._linux(0)
        self.assertFalse(m["encendido"])

    def test_mide_esta_pc_sin_servidor(self):
        if sys.platform.startswith("win"):               # sin mirar si hay un servidor de verdad en esta PC
            import winsrv
            with mock.patch.object(winsrv, "proceso", return_value=None):
                m = fluidez.medir()
        else:
            m = fluidez.medir()
        self.assertFalse(m["encendido"] and not m["xmx_mb"])
        self.assertGreater(m["total_mb"], 100)


if __name__ == "__main__":
    unittest.main()
