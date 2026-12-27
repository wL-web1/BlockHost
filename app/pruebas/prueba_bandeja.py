"""El icono junto al reloj. La ventana escondida y sus mensajes son de verdad; el icono, el menu y el foco nunca (los anota FalsoWindows)."""
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402

B, G = S.modulos["bandeja"], S.modulos["burbuja"]
MENU = [("abrir", "Abrir BlockDeck", True, True), None, (None, "Tom & Jerry juegan", False, False), ("salir", "Salir de BlockDeck", True, False)]


class FalsoWindows(B.Windows):
    """`acepta` dice que contesta Windows a cada intento de poner el icono (el ultimo se repite)."""

    def __init__(self, *acepta, toca=0):
        super().__init__()
        self.acepta, self.toca, self.pedido, self.vivos, self.frente = list(acepta) or [True], toca, [], [], 0
        for nombre in ("CreatePopupMenu", "DestroyMenu", "LoadImageW", "DestroyIcon", "AppendMenuW", "PostMessageW"):
            setattr(self.u, nombre, self._contar(nombre, getattr(self.u, nombre)))

    def _contar(self, nombre, real):
        def f(*a):
            r = real(*a)
            if nombre in ("CreatePopupMenu", "LoadImageW"):
                self.vivos.append(r)
            elif nombre in ("DestroyMenu", "DestroyIcon"):
                self.vivos.remove(a[0])
            elif nombre == "AppendMenuW":
                self.pedido.append(("menu", a[1], a[3]))
            elif a[1] == B.WM_NULL:
                self.pedido.append(("nada",))
            return r
        return f

    def notificar(self, que, d):
        self.pedido.append((que, d.uFlags, d.szTip, d.szInfoTitle, d.szInfo))
        if que == B.NIM_ADD:
            self.esta = self.acepta.pop(0) if len(self.acepta) > 1 else self.acepta[0]
        return self.esta

    def elegir_en(self, menu, x, y, ventana):
        self.donde = (x, y)
        return self.toca

    def al_frente(self, ventana):
        self.pedido.append(("frente",))

    def ceder_el_frente(self):
        self.frente += 1

    def ordenes(self):
        return [p[0] for p in self.pedido if isinstance(p[0], int)]


@unittest.skipUnless(sys.platform == "win32", "el icono junto al reloj es de Windows")
class ConBandeja(unittest.TestCase):
    def bandeja(self, *acepta, espera_s=0, **mas):
        self.w = FalsoWindows(*acepta, toca=mas.pop("toca", 0))
        self.hecho, self.paso = [], threading.Event()

        def anota(*a):
            self.hecho.append((a, threading.current_thread()))
            self.paso.set()
        b = B.Bandeja(lambda: anota("abrir"), anota, lambda: MENU, api=self.w)
        self.addCleanup(b.quitar)
        self.quedo = b.poner(espera_s=espera_s)
        return b

    def mandar(self, b, w, lp, mensaje=None):
        self.w.u.SendMessageW.argtypes = self.w.u.DefWindowProcW.argtypes
        self.w.u.SendMessageW(b.ventana, B.WM_ICONO if mensaje is None else mensaje, w, lp)


class ElIcono(ConBandeja):
    def test_se_pone_con_la_version_4_y_se_quita(self):
        b = self.bandeja()
        self.assertTrue(self.quedo and B.PUESTA[0] is b)
        self.assertEqual(self.w.ordenes(), [B.NIM_ADD, B.NIM_SETVERSION])
        self.assertEqual(self.w.pedido[0][2], "BlockDeck")
        hilo = b.hilo
        b.quitar()
        self.assertEqual(self.w.ordenes()[-1], B.NIM_DELETE)
        self.assertEqual((B.PUESTA[0], b.ventana, hilo.is_alive(), self.w.vivos), (None, None, False, []))
        b.quitar()          # otra vez no hace nada
        self.assertEqual(self.w.ordenes().count(B.NIM_DELETE), 1)

    def test_si_windows_no_lo_acepta_lo_dice_y_no_deja_nada(self):
        b = self.bandeja(False)
        self.assertEqual((self.quedo, B.PUESTA[0], b.ventana, self.w.vivos), (False, None, None, []))
        self.assertFalse(b.avisar("a", "b"))

    def test_al_prender_la_pc_insiste_hasta_que_la_barra_este_lista(self):
        with mock.patch.object(B, "OTRO_INTENTO_MS", 20):
            self.bandeja(False, False, True, espera_s=10)
        self.assertTrue(self.quedo)
        self.assertEqual(self.w.ordenes().count(B.NIM_ADD), 3)

    def test_vuelve_si_se_reinicia_el_explorador(self):
        b = self.bandeja()
        self.mandar(b, 0, 0, self.w.u.RegisterWindowMessageW("TaskbarCreated"))
        self.assertEqual(self.w.ordenes(), [B.NIM_ADD, B.NIM_SETVERSION] * 2)
        self.assertEqual(self.w.vivos, [])

    def test_si_el_explorador_tarda_insiste_hasta_volver(self):
        b = self.bandeja()
        self.mandar(b, 0, 0, self.w.u.RegisterWindowMessageW("TaskbarCreated"))
        self.assertEqual(b.hasta, float("inf"))

    def test_lo_que_dice_y_lo_que_avisa(self):
        b = self.bandeja()
        b.decir("Los primos: prendido, 2 jugando")
        self.assertEqual(self.w.pedido[-1][:3], (B.NIM_MODIFY, B.NIF_TIP | B.NIF_SHOWTIP, "Los primos: prendido, 2 jugando"))
        self.assertTrue(b.avisar("T" * 90, "x" * 400))          # cabe lo que Windows deja, nunca falla por largo
        self.assertEqual([len(t) for t in self.w.pedido[-1][3:]], [63, 255])
        self.assertEqual(self.w.vivos, [])


class LosClics(ConBandeja):
    def test_un_clic_el_teclado_o_tocar_el_aviso_abren(self):
        for que in (B.NIN_SELECT, B.NIN_KEYSELECT, B.NIN_BALLOONUSERCLICK):
            with self.subTest(que):
                b = self.bandeja()
                self.mandar(b, 0, 1 << 16 | que)
                self.assertTrue(self.paso.wait(5))
                self.assertEqual((self.hecho[0][0], self.w.frente), (("abrir",), 1))
                self.assertIsNot(self.hecho[0][1], b.hilo)          # si tarda, el icono sigue contestando
                b.quitar()

    def test_el_menu_dice_lo_que_hay_y_no_deja_nada_abierto(self):
        b = self.bandeja(toca=4)
        self.mandar(b, (200 << 16) | (-15 & 0xFFFF), 1 << 16 | B.WM_CONTEXTMENU)          # un monitor a la izquierda: x negativa
        self.assertTrue(self.paso.wait(5))
        self.assertEqual(self.hecho[0][0], ("salir",))
        self.assertEqual(self.w.donde, (-15, 200))
        i = self.w.pedido.index(("frente",))
        self.assertEqual(self.w.pedido[i - 4:i + 2], [("menu", 0, "Abrir BlockDeck"), ("menu", B.MF_SEPARATOR, None), ("menu", B.MF_GRAYED, "Tom && Jerry juegan"),
                                                      ("menu", 0, "Salir de BlockDeck"), ("frente",), ("nada",)])
        self.assertEqual(self.w.vivos, [])

    def test_cerrar_el_menu_sin_elegir_no_hace_nada(self):
        b = self.bandeja(toca=0)
        self.mandar(b, 0, B.WM_CONTEXTMENU)
        time.sleep(0.05)
        self.assertEqual((self.hecho, self.w.vivos), ([], []))

    def test_si_el_menu_falla_el_icono_sigue(self):
        b = self.bandeja()
        with mock.patch.object(b, "menu", side_effect=RuntimeError("roto")), mock.patch.object(B, "anotar") as anotar:
            self.mandar(b, 0, B.WM_CONTEXTMENU)
        self.assertIn("roto", anotar.call_args[0][0])
        self.mandar(b, 0, B.NIN_SELECT)
        self.assertTrue(self.paso.wait(5))


class LosAvisos(ConBandeja):
    def test_salen_por_el_icono_que_ya_esta(self):
        self.bandeja()
        with mock.patch.object(B, "Windows", side_effect=AssertionError("puso un segundo icono")):
            self.assertTrue(G._en_windows("Los primos", "Ana quiere entrar", 0))
        self.assertEqual(self.w.pedido[-1][3:], ("Los primos", "Ana quiere entrar"))

    def test_sin_icono_sale_uno_suelto_y_se_quita(self):
        w = FalsoWindows()
        with mock.patch.object(B, "Windows", return_value=w):
            self.assertTrue(G._en_windows("Hola", "Texto", 0))
        self.assertEqual(w.ordenes(), [B.NIM_ADD, B.NIM_SETVERSION, B.NIM_MODIFY, B.NIM_DELETE])
        self.assertIsNone(B.PUESTA[0])


if __name__ == "__main__":
    unittest.main()
