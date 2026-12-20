"""La ficha de "Como entrar" sigue a la PC del servidor aunque el router le cambie la IP."""
import os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import servidor as S  # noqa: E402

MAC = [{"interfaz": "wlp1s0", "mac": "aa:bb:cc:00:11:22", "activa": True, "wifi": True}]


class ProyectoIpCambiada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.f = os.path.join(self.tmp, "proyecto.json")
        self.p = [mock.patch.object(S, "PROYECTO_F", self.f), mock.patch.object(S, "anotar", lambda *a: None),
                  mock.patch.dict(S.CONFIG, {"modo": "remoto", "host": "192.168.1.246", "macs": MAC}),
                  mock.patch.object(S, "SESION", mock.Mock(modo="remoto")), mock.patch.object(S, "ip_local", lambda: None)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def ficha(self, clave, **extra):
        S.guardar(self.f, {"servidores": {clave: {"nombre": "MiServer", "direcciones": [
            {"para": "Java (en casa)", "direccion": "192.168.1.238", "puerto": "25565", "nota": ""},
            {"para": "SSH", "direccion": "usuario@192.168.1.238", "puerto": "22", "nota": ""},
            {"para": "Java (Internet)", "direccion": "ejemplo.tun.ply.gg", "puerto": "", "nota": ""}], **extra}}})

    def test_ficha_vieja_sin_mac_se_pasa_a_la_ip_nueva(self):
        self.ficha("ip:192.168.1.244")
        p = S.proyecto()
        self.assertEqual(p["nombre"], "MiServer")
        self.assertEqual([d["direccion"] for d in p["direcciones"]],
                         ["192.168.1.246", "usuario@192.168.1.246", "ejemplo.tun.ply.gg"])
        todo = S.cargar(self.f, {})
        self.assertEqual(list(todo["servidores"]), ["ip:192.168.1.246"])
        self.assertEqual(todo["servidores"]["ip:192.168.1.246"]["macs"], ["aa:bb:cc:00:11:22"])

    def test_misma_mac_con_varias_fichas(self):
        S.guardar(self.f, {"servidores": {"ip:10.0.0.5": {"nombre": "Otro", "direcciones": []},
                                          "ip:192.168.1.244": {"nombre": "MiServer", "direcciones": [], "macs": ["aa:bb:cc:00:11:22"]}}})
        self.assertEqual(S.proyecto()["nombre"], "MiServer")

    def test_otra_pc_con_otra_mac_no_se_lleva_la_ficha(self):
        self.ficha("ip:192.168.1.244", macs=["ff:ff:ff:00:00:01"])
        self.assertEqual(S.proyecto()["direcciones"], [])
        self.assertIn("ip:192.168.1.244", S.cargar(self.f, {})["servidores"])


class ErrorRcon(unittest.TestCase):
    def test_apagado(self):
        self.assertEqual(S._error_rcon("Traceback...\nConnectionRefusedError: [Errno 111] Connection refused"), S.RCON_APAGADO)

    def test_nunca_vacio(self):
        self.assertTrue(S._error_rcon(""))


if __name__ == "__main__":
    unittest.main()
