"""La ficha de "Como entrar" sigue a la PC del servidor aunque el router le cambie la IP."""
import os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402

MAC = [{"interfaz": "wlp1s0", "mac": "aa:bb:cc:00:11:22", "activa": True, "wifi": True}]


class ProyectoIpCambiada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.f = os.path.join(self.tmp, "proyecto.json")
        self.p = [mock.patch.object(S, "PROYECTO_F", self.f), mock.patch.object(S, "anotar", lambda *a: None),
                  mock.patch.dict(S.CONFIG, {"modo": "remoto", "host": "192.168.1.246", "macs": MAC,
                                             "macs_de": "192.168.1.246"}),
                  mock.patch.object(S, "SESION", mock.Mock(modo="remoto", id_servidor="principal")), mock.patch.object(S, "ip_local", lambda: None)]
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

    def test_ficha_vieja_sin_mac_se_copia_a_la_ip_nueva(self):
        self.ficha("ip:192.168.1.244")
        p = S.proyecto()
        self.assertEqual(p["nombre"], "MiServer")
        self.assertEqual([d["direccion"] for d in p["direcciones"]],
                         ["192.168.1.246", "usuario@192.168.1.246", "ejemplo.tun.ply.gg"])
        todo = S.cargar(self.f, {})
        self.assertEqual(sorted(todo["servidores"]), ["ip:192.168.1.244", "ip:192.168.1.246"])
        self.assertEqual(todo["servidores"]["ip:192.168.1.246"]["macs"], ["aa:bb:cc:00:11:22"])
        # la original queda intacta (no se sabia si era la misma PC)
        self.assertEqual(todo["servidores"]["ip:192.168.1.244"]["direcciones"][0]["direccion"], "192.168.1.238")
        self.assertNotIn("macs", todo["servidores"]["ip:192.168.1.244"])

    def test_misma_mac_se_mueve(self):
        self.ficha("ip:192.168.1.244", macs=["aa:bb:cc:00:11:22"])
        self.assertEqual(S.proyecto()["nombre"], "MiServer")
        self.assertEqual(list(S.cargar(self.f, {})["servidores"]), ["ip:192.168.1.246"])

    def test_macs_de_otro_host_no_cuentan(self):
        self.ficha("ip:192.168.1.244", macs=["aa:bb:cc:00:11:22"])
        with mock.patch.dict(S.CONFIG, {"macs_de": "192.168.1.244"}):
            self.assertEqual(self.dirs(), [("192.168.1.246", True)])          # la ficha de otra PC no se copia: solo la de casa
        self.assertIn("ip:192.168.1.244", S.cargar(self.f, {})["servidores"])

    # ---- la direccion de casa se pone sola (fase 6 del plan 2)
    def en_esta_pc(self, ip, direcciones=(), **extra):
        """El servidor esta en esta PC, que ahora tiene esa IP."""
        self.addCleanup(mock.patch.stopall)
        mock.patch.dict(S.CONFIG, {"modo": "windows"}).start()
        mock.patch.object(S.SESION, "modo", "windows").start()
        if direcciones is not None:
            S.guardar(self.f, {"servidores": {"windows": {"nombre": "MiServer", "direcciones": list(direcciones), **extra}}})
        self.mover(ip)

    def mover(self, ip):
        mock.patch.object(S, "ip_local", lambda: ip).start()

    def dirs(self):
        return [(d["direccion"], bool(d.get("auto"))) for d in S.proyecto()["direcciones"]]

    def guardar(self, direcciones):
        S.guardar_proyecto({"nombre": "MiServer", "direcciones": direcciones})

    def test_la_de_casa_se_guarda_y_sigue_a_la_pc(self):
        self.en_esta_pc("192.168.1.50", None)
        self.assertEqual(self.dirs(), [("192.168.1.50", True)])
        self.guardar(S.proyecto()["direcciones"])                       # guardar otra cosa no la vuelve "escrita a mano"
        self.mover("192.168.1.77")
        self.assertEqual(self.dirs(), [("192.168.1.77", True)])
        self.assertEqual(S.cargar(self.f, {})["servidores"]["windows"]["direcciones"][0]["direccion"], "192.168.1.77")

    def test_la_escrita_a_mano_no_se_toca(self):
        mia = {"para": "Casa", "direccion": "192.168.1.9", "puerto": "", "nota": "la mía"}
        self.en_esta_pc("192.168.1.50", [mia])
        self.assertEqual(S.proyecto()["direcciones"], [mia])

    def test_la_que_se_agrego_con_el_boton_de_antes_tambien_sigue(self):
        self.en_esta_pc("192.168.1.50", [{"para": "Java (at home)", "direccion": "192.168.1.9", "puerto": "25565", "nota": "Only when connected to the same network"}])
        self.assertEqual(self.dirs(), [("192.168.1.50", True)])

    def test_cambiada_o_quitada_no_vuelve(self):
        self.en_esta_pc("192.168.1.50", None)
        self.guardar([{**S.proyecto()["direcciones"][0], "direccion": "192.168.1.60"}])
        self.assertEqual(self.dirs(), [("192.168.1.60", False)])
        self.guardar([])
        self.assertEqual(self.dirs(), [])

    def test_una_direccion_de_internet_no_estorba_y_una_vpn_no_cuenta(self):
        self.en_esta_pc("192.168.1.50", [{"para": "Java", "direccion": "x.joinmc.link", "puerto": "", "nota": ""}])
        self.assertEqual(self.dirs(), [("x.joinmc.link", False), ("192.168.1.50", True)])
        self.mover("100.80.1.2")
        self.assertEqual(self.dirs()[1], ("192.168.1.50", True))

    def test_misma_mac_con_varias_fichas(self):
        S.guardar(self.f, {"servidores": {"ip:10.0.0.5": {"nombre": "Otro", "direcciones": []},
                                          "ip:192.168.1.244": {"nombre": "MiServer", "direcciones": [], "macs": ["aa:bb:cc:00:11:22"]}}})
        self.assertEqual(S.proyecto()["nombre"], "MiServer")

    def test_otra_pc_con_otra_mac_no_se_lleva_la_ficha(self):
        self.ficha("ip:192.168.1.244", macs=["ff:ff:ff:00:00:01"])
        self.assertEqual(self.dirs(), [("192.168.1.246", True)])
        self.assertIn("ip:192.168.1.244", S.cargar(self.f, {})["servidores"])


class ListaBlancaWindowsArchivo(unittest.TestCase):
    """server.properties en Windows: CRLF, bytes latin-1 y sin salto final se respetan."""
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ruta = os.path.join(self.dir, "server.properties")
        falso = mock.Mock(DIR=self.dir, _rcon=mock.Mock(side_effect=ConnectionRefusedError("Connection refused")))
        self.p = [mock.patch.object(S, "SESION", mock.Mock(modo="windows")), mock.patch.object(S, "_winsrv", lambda: falso)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def escribir(self, b):
        with open(self.ruta, "wb") as f:
            f.write(b)

    def leer(self):
        with open(self.ruta, "rb") as f:
            return f.read()

    def test_crlf_y_latin1(self):
        self.escribir(b"motd=Hola se\xf1or\r\nwhite-list=false\r\nlevel-name=world\r\n")
        S._lista_blanca_activa(True)
        self.assertEqual(self.leer(), b"motd=Hola se\xf1or\r\nwhite-list=true\r\nlevel-name=world\r\n")

    def test_sin_clave_ni_salto_final(self):
        self.escribir(b"motd=x\r\nlevel-name=world")
        S._lista_blanca_activa(True)
        self.assertEqual(self.leer(), b"motd=x\r\nlevel-name=world\r\nwhite-list=true\r\n")


class ErrorRcon(unittest.TestCase):
    def test_entiende_los_textos_nuevos_y_los_de_una_pc_sin_actualizar(self):
        for texto in ("la consola cerró la conexión", "RCON cerro la conexion"):
            self.assertEqual(S._error_rcon(texto), S.RCON_APAGADO)
        for texto in ("PermissionError: contraseña de la consola incorrecta", "contrasena RCON incorrecta"):
            self.assertIn("no coincide", S._error_rcon(texto))
        for texto in ("RuntimeError: La consola (RCON) está apagada en server.properties", "RCON no esta activado en server.properties"):
            self.assertIn("enable-rcon=true", S._error_rcon(texto))

    def test_apagado(self):
        self.assertEqual(S._error_rcon("Traceback...\nConnectionRefusedError: [Errno 111] Connection refused"), S.RCON_APAGADO)

    def test_nunca_vacio(self):
        self.assertTrue(S._error_rcon(""))


if __name__ == "__main__":
    unittest.main()
