"""novamc.py: a que puerto mira cada servidor, y que la consola (RCON) no deje conexiones abiertas.

    python -B -m unittest minipc/pruebas/prueba_novamc.py
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import novamc  # noqa: E402


class PruebaPuertos(unittest.TestCase):
    """Un servidor que no usa 25565 (o el segundo de la PC) no puede mirar el puerto de otro."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d, True)
        with open(os.path.join(self.d, "server.properties"), "w", encoding="utf-8") as f:
            f.write("server-port=25570\nrcon.port=25580\n")
        self.config = mock.patch.dict(novamc.CONFIG, {"server_dir": self.d, "puerto_java": None, "puerto_bedrock": None})
        self.config.start()
        self.addCleanup(self.config.stop)

    def test_el_ping_va_al_puerto_de_server_properties(self):
        vistos = []

        def conectar(direccion, timeout=None):
            vistos.append(direccion)
            raise OSError("no")
        with mock.patch.object(novamc.socket, "create_connection", side_effect=conectar):
            novamc.ping_minecraft(intentos=1)
        self.assertEqual(vistos, [("127.0.0.1", 25570)])

    def test_el_puerto_que_puso_la_app_manda(self):
        novamc.CONFIG["puerto_java"] = 25600
        self.assertEqual(novamc.puerto_java(), 25600)

    def test_los_puertos_que_escuchan_son_los_de_este_servidor(self):
        salidas = {"-Htln": "LISTEN 0 50 *:25570 *:*\nLISTEN 0 50 *:22 *:*", "-Huln": "UNCONN 0 0 *:19140 *:*"}
        with mock.patch.object(novamc, "cmd", side_effect=lambda *a, **k: salidas[a[1]]), \
                mock.patch.object(novamc, "puerto_bedrock", return_value=19140):
            p = novamc.puertos()
        self.assertEqual(p, {"25570/tcp (Java)": True, "19140/udp (Bedrock)": True, "22/tcp (SSH)": True})

    def test_sin_geyser_no_se_inventa_el_de_bedrock(self):
        with mock.patch.object(novamc, "cmd", return_value=""):
            self.assertEqual(list(novamc.puertos()), ["25570/tcp (Java)", "22/tcp (SSH)"])


class PruebaRconCierra(unittest.TestCase):
    def test_con_la_clave_mala_cierra_la_conexion(self):
        con = mock.MagicMock()
        con.recv.side_effect = [b"\x0a\x00\x00\x00", b"\xff\xff\xff\xff\x02\x00\x00\x00\x00\x00"]     # id -1: clave mala
        with mock.patch.object(novamc.socket, "create_connection", return_value=con), self.assertRaises(PermissionError):
            novamc.Rcon(25575, "mala")
        con.close.assert_called_once_with()

    def test_si_se_corta_al_entrar_tambien_la_cierra(self):
        con = mock.MagicMock()
        con.recv.return_value = b""
        with mock.patch.object(novamc.socket, "create_connection", return_value=con), self.assertRaises(ConnectionError):
            novamc.Rcon(25575, "clave")
        con.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
