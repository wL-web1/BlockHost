"""El tunel de playit.gg desde la app: solo se abren sus paginas fijas y solo se prueban direcciones bien escritas."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paso  # noqa: E402
import permisos  # noqa: E402


class PruebaTunelApp(unittest.TestCase):
    def probar(self, d, salida='{"contesta": true, "motivo": ""}'):
        sesion = mock.Mock(sh=lambda t: f"'{t}'")
        sesion.ejecutar.return_value = (0, salida, "")
        with mock.patch.object(paso, "SESION", sesion), mock.patch.object(paso, "anotar"):
            r = paso.probar_tunel(d)
        return sesion.ejecutar.call_args[0][0], r

    def test_la_orden_y_la_respuesta(self):
        orden, r = self.probar({"direccion": "Primos.joinmc.link", "puerto": "", "bedrock": False})
        self.assertEqual(orden, "python3 ~/BlockHost/tunel.py probar java 'primos.joinmc.link'")
        self.assertTrue(r["contesta"])
        orden, r = self.probar({"direccion": "a.tun.ply.gg", "puerto": 19132, "bedrock": True}, '{"contesta": false, "motivo": "callada"}')
        self.assertTrue(orden.endswith("bedrock 'a.tun.ply.gg' 19132"))
        self.assertTrue(r["dudoso"])                          # no se le dice que esta mal algo que no se pudo saber
        self.assertFalse(self.probar({"direccion": "a.joinmc.link"}, '{"contesta": false, "motivo": "callada"}')[1]["dudoso"])

    def test_nada_raro_llega_a_la_pc(self):
        for d in ({}, {"direccion": 5}, {"direccion": "a.com; reboot"}, {"direccion": "$(id).com"}, {"direccion": "-x.com"}, {"direccion": "a.com\n"},
                  {"direccion": "a.com", "puerto": "0"}, {"direccion": "a.com", "puerto": "99999"}, {"direccion": "a.com", "puerto": "1 2"}):
            with self.subTest(d), self.assertRaises(ValueError):
                self.probar(d)

    def test_si_la_pc_no_contesta_se_dice(self):
        with self.assertRaisesRegex(RuntimeError, "playit.gg"):
            self.probar({"direccion": "a.joinmc.link"}, "Traceback")

    def test_instalar_dice_como_quedo(self):
        for salida, codigo, dice in (('{"ok": true, "motivo": ""}', 0, "quedó instalado"), ('{"ok": false, "motivo": "no_quedo"}', 1, "Descárgalo tú"),
                                     ('{"ok": false, "motivo": "sin_tienda"}', 1, "Descárgalo tú")):
            sesion = mock.Mock(modo="windows")
            sesion.ejecutar.return_value = (0, salida, "")
            with self.subTest(salida), mock.patch.object(paso, "SESION", sesion), mock.patch.object(paso, "anotar"):
                r = paso.instalar_tunel()
                self.assertEqual((r[0], dice in r[1]), (codigo, True))
                self.assertEqual(sesion.ejecutar.call_args.args[0], "python3 ~/BlockHost/tunel.py instalar")

    def test_instalar_es_solo_en_windows_y_del_dueno(self):
        with mock.patch.object(paso, "SESION", mock.Mock(modo="remoto")) as sesion, self.assertRaises(ValueError):
            paso.instalar_tunel()
        sesion.ejecutar.assert_not_called()
        self.assertFalse(permisos.puede("ayudante", "/api/accion", "tunel_instalar"))
        self.assertTrue(permisos.puede("dueno", "/api/accion", "tunel_instalar"))

    def test_solo_paginas_de_playit(self):
        for url in paso.TUNEL_URLS.values():
            self.assertTrue(url.startswith("https://playit.gg/"))
        for raro in ("https://otra.com", None, ""):
            with self.assertRaises(ValueError):
                paso.pagina_tunel(raro)

    def test_solo_mirar_ve_pero_no_prueba(self):
        self.assertTrue(permisos.puede("mirar", "/api/tunel"))
        self.assertFalse(permisos.puede("mirar", "/api/tunel/probar"))
        self.assertTrue(permisos.puede("ayudante", "/api/tunel/probar"))


if __name__ == "__main__":
    unittest.main()
