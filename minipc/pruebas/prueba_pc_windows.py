"""pc_windows.py: la lista de programas de Windows no gasta de mas, y pausar uno se ve enseguida.

    python -B -m unittest minipc/pruebas/prueba_pc_windows.py
"""
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

MEMORIA = {"total_mb": 16000}


@unittest.skipUnless(sys.platform == "win32", "solo existe en Windows")
class PruebaLista(unittest.TestCase):
    def setUp(self):
        import pc_windows
        self.m = pc_windows
        self.m._ANTES = {}
        self.hijo = subprocess.Popen([sys.executable, "-c", "import time\nprint(flush=True)\nwhile True: time.sleep(.05)"], stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(self.hijo.communicate, timeout=10)
        self.addCleanup(self.hijo.kill)
        self.hijo.stdout.readline()          # ya termino de abrirse
        # solo este y su hijo: con todos los de la PC, el tiempo dependeria de lo que haya abierto
        suyos = [self.m.psutil.Process(os.getpid()), self.m.psutil.Process(self.hijo.pid)]
        p = mock.patch.object(self.m.psutil, "process_iter", lambda *a: iter(suyos))
        p.start()
        self.addCleanup(p.stop)

    def ver(self):
        return {f["pid"]: f for f in self.m.lista_procesos(MEMORIA, intervalo=0)["procesos"]}

    def test_pausar_y_seguir_se_ven_enseguida(self):
        self.assertNotEqual(self.ver()[self.hijo.pid]["estado"], "T")
        self.m.terminar([self.hijo.pid], 19, mock.Mock(proceso=lambda: None))
        self.assertEqual(self.ver()[self.hijo.pid]["estado_txt"], "Pausado")
        self.m.terminar([self.hijo.pid], 18, mock.Mock(proceso=lambda: None))
        self.assertNotEqual(self.ver()[self.hijo.pid]["estado"], "T")

    def test_dice_lo_mismo_que_psutil(self):
        uno, f = self.m.psutil.Process(self.hijo.pid), self.m.foto()[self.hijo.pid]
        self.assertEqual((f["ppid"], f["status"]), (os.getpid(), "running"))
        self.assertEqual((f["num_threads"], f["num_handles"]), (uno.num_threads(), uno.num_handles()))
        self.assertAlmostEqual(f["memory_info"].rss / 1e6, uno.memory_info().rss / 1e6, delta=2)
        self.assertAlmostEqual(f["memory_info"].vms / 1e6, uno.memory_info().vms / 1e6, delta=2)
        yo, mio = self.m.psutil.Process(), self.m.foto()[os.getpid()]
        self.assertAlmostEqual(sum(mio["cpu_times"]), sum(yo.cpu_times()[:2]), delta=0.2)
        self.assertAlmostEqual(mio["io_counters"].read_bytes / 1e6, yo.io_counters().read_bytes / 1e6, delta=1)

    def test_si_windows_no_contesta_se_sigue_con_psutil(self):
        self.ver()
        con = self.ver()[self.hijo.pid]
        with mock.patch.object(self.m, "foto", dict):
            sin = self.ver()[self.hijo.pid]
        self.assertEqual(set(con), set(sin))
        self.assertEqual([con[k] for k in ("ppid", "nombre", "hilos", "estado")], [sin[k] for k in ("ppid", "nombre", "hilos", "estado")])

    def test_no_se_pregunta_de_uno_en_uno_lo_que_sale_de_la_foto(self):
        """Pedirlo a cada programa costaba 4 s de procesador cada 5 s."""
        pedidos, real = set(), self.m.psutil.Process.as_dict

        def contar(p, attrs, **k):
            pedidos.update(attrs)
            return real(p, attrs, **k)
        with mock.patch.object(self.m.psutil.Process, "as_dict", contar):
            self.ver()
        self.assertEqual(pedidos & set(self.m.DE_LA_FOTO), set())


if __name__ == "__main__":
    unittest.main()
