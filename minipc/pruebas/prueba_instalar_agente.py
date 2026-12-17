"""Pruebas de minipc/instalar_agente.py (con raiz falsa; no tocan systemd ni sudo).

    cd minipc && python -m unittest pruebas.prueba_instalar_agente -v
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.dirname(AQUI)
sys.path.insert(0, MINIPC)
sys.path.insert(0, os.path.join(os.path.dirname(MINIPC), "app"))
import instalar_agente as I  # noqa: E402


def visudo_ok(ruta):
    return True, ""


class PruebaInstalarAgente(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, True)
        self.unidad = os.path.join(self.raiz, "etc/systemd/system/blockhost-agente.service")
        self.sudoers = os.path.join(self.raiz, "etc/sudoers.d/blockhost-agente")

    def leer(self, ruta):
        with open(ruta, encoding="utf-8", newline="") as f:
            return f.read()

    def test_genera_unidad_exacta(self):
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.leer(self.unidad), (
            "[Unit]\nDescription=BlockHost agente (acceso desde otras PCs)\n"
            "After=network-online.target\nWants=network-online.target\n\n"
            "[Service]\nUser=walid\nExecStart=/usr/bin/python3 /home/walid/app/servidor.py --agente\n"
            "Restart=on-failure\nRestartSec=5\n\n[Install]\nWantedBy=multi-user.target\n"))

    def test_genera_sudoers_exacto(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        t = self.leer(self.sudoers)
        self.assertTrue(t.startswith("walid ALL=(root) NOPASSWD: /usr/bin/python3 /home/walid/BlockHost/*.py, "))
        self.assertEqual(t.count("\n"), 1)
        for a in ("start", "stop", "restart", "reset-failed"):
            for s in ("minecraft", "playit", "viaproxy"):
                self.assertIn(f", /usr/bin/systemctl {a} {s}", t)
        self.assertEqual(t.count("/usr/bin/systemctl"), 12)

    def test_sudoers_pasa_por_visudo_antes_de_instalarse(self):
        vistos = []

        def visudo(ruta):
            vistos.append(self.leer(ruta))
            return False, "error de sintaxis"
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo)
        self.assertFalse(r["ok"])
        self.assertEqual(vistos, [I.sudoers("walid")])
        self.assertFalse(os.path.exists(self.sudoers))
        self.assertFalse(os.path.exists(self.unidad))
        self.assertEqual(os.listdir(os.path.dirname(self.sudoers)), [])

    def test_rechaza_usuarios_invalidos(self):
        for u in ("", "Root", "1abc", "a b", "a;b", "a\nb", "a" * 33, "../x", "x$", None):
            r = I.cmd_instalar(u, "/home/x/app", self.raiz, validar_sudoers=visudo_ok)
            self.assertFalse(r["ok"], u)
        self.assertFalse(os.path.exists(self.unidad))
        self.assertFalse(os.path.exists(self.sudoers))

    def test_acepta_usuarios_validos(self):
        for u in ("_a", "walid", "a-b_c9", "a" * 32):
            self.assertTrue(I.cmd_instalar(u, "/home/x/app", self.raiz, validar_sudoers=visudo_ok)["ok"], u)

    def test_rechaza_rutas_invalidas(self):
        for ruta in ("", "app", "/home/x/a b", "/home/x/a\nExecStart=/bin/sh", "/home/../etc", "/a;b"):
            r = I.cmd_instalar("walid", ruta, self.raiz, validar_sudoers=visudo_ok)
            self.assertFalse(r["ok"], ruta)
        self.assertFalse(os.path.exists(self.unidad))

    def test_quitar_borra_ambos(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        self.assertTrue(os.path.exists(self.unidad) and os.path.exists(self.sudoers))
        self.assertTrue(I.cmd_quitar(self.raiz)["ok"])
        self.assertFalse(os.path.exists(self.unidad))
        self.assertFalse(os.path.exists(self.sudoers))
        self.assertTrue(I.cmd_quitar(self.raiz)["ok"])    # repetirlo no falla

    def test_reglas_ufw_solo_lan(self):
        reglas = I.reglas_ufw()
        self.assertEqual(len(reglas), 6)
        for r in reglas:
            self.assertIn(r[1], ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
        self.assertIn(["from", "192.168.0.0/16", "to", "any", "port", "25590:25599", "proto", "tcp"], reglas)
        self.assertIn(["from", "192.168.0.0/16", "to", "any", "port", "25591", "proto", "udp"], reglas)

    def test_ufw_activo_se_detecta_por_su_estado(self):
        self.assertTrue(I._ufw_activo(lambda *a: (0, "Status: active\n\nTo  Action")))
        self.assertFalse(I._ufw_activo(lambda *a: (0, "Status: inactive")))
        self.assertFalse(I._ufw_activo(lambda *a: (127, "")))

    def test_main_uso(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(I.main(["--instalar", "x"]), 1)

    def test_sesion_local_agente_usa_sudo_sin_contrasena(self):
        import agente

        class SesionLocal:
            def __init__(self):
                self._pw = None

            def ejecutar(self, comando, entrada=None, timeout=60):
                self.visto = (comando, entrada)
                return 0, "", ""

        class App:
            pass
        App.SesionLocal = SesionLocal
        s = agente.SesionLocalAgente(App)
        self.assertIsInstance(s, SesionLocal)
        self.assertIsNotNone(s._pw)
        s.root("systemctl restart minecraft")
        self.assertEqual(s.visto, ("sudo -n systemctl restart minecraft", ""))


if __name__ == "__main__":
    unittest.main()
