"""Al apagar la PC, Minecraft guarda antes de cerrarse. La ventana es de verdad (nunca se ve) y los avisos de Windows se le mandan aqui:
no se apaga nada, y a Windows no se le pide que espere."""
import ctypes
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import al_apagar as A  # noqa: E402
import winsrv as W  # noqa: E402


@unittest.skipUnless(os.name == "nt", "es de Windows")
class AlApagar(unittest.TestCase):
    def setUp(self):
        self.pasos, self.log, self.prendido = [], [], True
        self.a = A.AlApagar(lambda: self.prendido, lambda: self.pasos.append("apagar") or True, self.log.append)
        preparar = self.a._preparar

        def sin_tocar_windows():
            clase = preparar()
            self.a.k = mock.Mock(wraps=self.a.k)
            self.a.k.SetProcessShutdownParameters = mock.Mock()
            u = self.a.u
            self.a.u = mock.Mock(wraps=u)
            self.a.u.ShutdownBlockReasonCreate = mock.Mock(side_effect=lambda v, t: self.pasos.append("espera"))
            self.a.u.ShutdownBlockReasonDestroy = mock.Mock(side_effect=lambda v: self.pasos.append("ya"))
            return clase
        self.a._preparar = sin_tocar_windows
        self.assertTrue(self.a.empezar())
        self.addCleanup(self.a.terminar)
        self.u = ctypes.WinDLL("user32")
        self.u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        self.u.SendMessageW.restype = ctypes.c_ssize_t

    def windows(self, mensaje, w=0, lp=0):
        return self.u.SendMessageW(self.a.ventana, mensaje, w, lp)

    def test_guarda_y_hasta_que_termina_no_contesta(self):
        self.assertEqual(self.windows(A.WM_QUERYENDSESSION), 1)
        self.assertEqual(self.pasos, ["espera"])
        self.windows(A.WM_ENDSESSION, 1)
        self.assertEqual(self.pasos, ["espera", "apagar", "ya"])
        self.a.k.SetProcessShutdownParameters.assert_called_once_with(A.DE_LOS_PRIMEROS, 0)

    def test_si_la_persona_cancela_todo_sigue(self):
        self.windows(A.WM_QUERYENDSESSION)
        self.windows(A.WM_ENDSESSION, 0)
        self.assertEqual(self.pasos, ["espera", "ya"])

    def test_con_el_servidor_apagado_no_estorba(self):
        self.prendido = False
        self.assertEqual(self.windows(A.WM_QUERYENDSESSION), 1)
        self.windows(A.WM_ENDSESSION, 1)
        self.assertEqual(self.pasos, ["ya"])

    def test_un_instalador_que_cierra_programas_no_apaga_el_servidor(self):
        self.assertEqual(self.windows(A.WM_QUERYENDSESSION, 0, A.CIERRA_UN_PROGRAMA), 1)
        self.windows(A.WM_ENDSESSION, 1, A.CIERRA_UN_PROGRAMA)
        self.assertNotIn("apagar", self.pasos)

    def test_un_fallo_no_deja_la_pc_colgada(self):
        self.a.apagar = mock.Mock(side_effect=OSError("x"))
        self.windows(A.WM_ENDSESSION, 1)
        self.assertIn("OSError", self.log[-1])

    def test_se_quita_sin_dejar_el_hilo(self):
        self.a.terminar()
        self.assertFalse(self.a.hilo.is_alive())
        self.assertIsNone(self.a.ventana)


class ElVigilante(unittest.TestCase):
    def test_no_lo_vuelve_a_prender_mientras_se_apaga_la_pc(self):
        with mock.patch.object(W, "SE_APAGA_LA_PC", [False]), mock.patch.object(W, "detener", return_value=True) as detener, mock.patch.object(W, "prender") as prender, \
                mock.patch.object(W, "estado", return_value={"caido": True, "frenado": False}):
            self.assertTrue(W._apagar_con_la_pc())
            detener.assert_called_once_with(a_proposito=False)
            self.assertEqual(W.vigilar_paso({"a": 1}), {"a": 1})
            prender.assert_not_called()

    def test_cada_vigilante_pone_y_quita_el_suyo(self):
        with mock.patch.object(A, "AlApagar") as clase, mock.patch.object(W.os, "name", "nt"):
            self.assertIs(W._cuidar_al_apagar(), clase.return_value)
        clase.return_value.empezar.assert_called_once_with()


if __name__ == "__main__":
    unittest.main(verbosity=2)
