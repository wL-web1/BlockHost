"""Quien renueva la entrada del router aunque BlockDeck este cerrado: un reloj de systemd en Linux y el vigilante en Windows."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import entrada_systemd  # noqa: E402
import winsrv  # noqa: E402


class PruebaLinux(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.systemd = t.name

    def leer(self, nombre):
        with open(os.path.join(self.systemd, nombre), encoding="utf-8") as f:
            return f.read()

    def test_la_renueva_el_usuario_y_root_no_corre_nada_suyo(self):
        llamadas = []
        self.assertEqual(entrada_systemd.poner("ana", "/home/ana", self.systemd, lambda *a: llamadas.append(a) or 0, "minecraft-amigos"), "")
        unidad = self.leer("blockhost-entrada-amigos.service")
        for linea in ("User=ana", "Environment=BLOCKHOST_SERVIDOR=amigos", "ExecStart=/usr/bin/python3 /home/ana/BlockHost/router.py renovar"):
            self.assertIn(linea + "\n", unidad)
        self.assertNotIn("=+", unidad)
        self.assertNotIn("=!", unidad)
        self.assertIn("OnUnitActiveSec=30min\n", self.leer("blockhost-entrada-amigos.timer"))
        self.assertEqual(llamadas, [("daemon-reload",), ("enable", "blockhost-entrada-amigos.timer"), ("restart", "blockhost-entrada-amigos.timer")])

    def test_no_acepta_nombres_raros(self):
        nunca = mock.Mock()
        for usuario, casa in (("root", "/root"), ("ana\nUser=root", "/home/ana"), ("ana", "/home/ana\nx")):
            self.assertTrue(entrada_systemd.poner(usuario, casa, self.systemd, nunca))
        with self.assertRaises(ValueError):
            entrada_systemd.poner("ana", "/home/ana", self.systemd, nunca, "ssh")
        nunca.assert_not_called()
        self.assertEqual(os.listdir(self.systemd), [])

    def test_si_systemd_falla_lo_dice(self):
        self.assertTrue(entrada_systemd.poner("ana", "/home/ana", self.systemd, lambda *a: 1))
        self.assertTrue(entrada_systemd.quitar(lambda *a: 1))
        self.assertEqual(entrada_systemd.quitar(lambda *a: 0), "")

    def test_ordenes_mal_escritas(self):
        for args in ([], ["poner"], ["quitar", "ssh"], ["abrir", "ana"]):
            with self.subTest(args), mock.patch("builtins.print"):
                self.assertEqual(entrada_systemd.main(args), 1)


class PruebaVigilante(unittest.TestCase):
    """En Windows no hay relojes: el vigilante lanza la renovacion aparte cada media hora, sin esperar a que conteste el router."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.nova, self.previo, self.ahora = t.name, {}, 1_800_000_000.0
        self.proceso = mock.Mock(**{"poll.return_value": 0})
        for p in (mock.patch.object(winsrv, "NOVA", self.nova), mock.patch.object(winsrv, "_anotar"),
                  mock.patch.object(winsrv.time, "time", lambda: self.ahora)):
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(winsrv.subprocess, "Popen", return_value=self.proceso)
        self.popen = p.start()
        self.addCleanup(p.stop)

    def con_entrada(self):
        with open(os.path.join(self.nova, "router.json"), "w") as f:
            f.write("{}")

    def vuelta(self, pasan=0):
        self.ahora += pasan
        winsrv.renovar_entrada(self.previo)
        return self.popen.call_count

    def test_sin_entrada_no_lanza_nada(self):
        self.assertEqual(self.vuelta(), 0)

    def test_cada_media_hora_y_no_en_cada_vuelta(self):
        self.con_entrada()
        self.assertEqual([self.vuelta(), self.vuelta(15), self.vuelta(winsrv.RENOVAR_S)], [1, 1, 2])
        self.assertEqual(self.popen.call_args.args[0][-1], "renovar")
        self.assertIn("router.py", self.popen.call_args.args[0][-2])

    def test_no_se_juntan_dos(self):
        self.con_entrada()
        self.vuelta()
        self.proceso.poll.return_value = None
        self.assertEqual(self.vuelta(winsrv.RENOVAR_S), 1)

    def test_si_no_se_puede_lanzar_el_vigilante_sigue(self):
        self.con_entrada()
        self.popen.side_effect = OSError("no")
        self.assertEqual(self.vuelta(), 1)
        self.assertEqual(self.vuelta(15), 1)                 # y no lo intenta en cada vuelta

    def test_va_en_la_vuelta_del_vigilante(self):
        quieto = {"caido": False, "frenado": False, "activo": False, "instalado": False}
        with mock.patch.multiple(winsrv, _horarios=lambda: None, _preparar_mundo=lambda: False, cambiando=lambda: False, estado=lambda: quieto,
                                 opciones=lambda: {**winsrv.OPCIONES_DEF, "respaldo_diario": False}, _mantener_despierta=lambda si: None), \
                mock.patch.object(winsrv, "renovar_entrada") as renovar:
            winsrv.vigilar_paso({})
        renovar.assert_called_once()


if __name__ == "__main__":
    unittest.main()
