"""Lo que se comparte para pedir ayuda no lleva datos privados, y sigue sirviendo para ayudar."""
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402
from privacidad import limpiar  # noqa: E402

REGISTRO = """\
[18:30:01] [User Authenticator #1/INFO]: UUID of player Ana_Maria is 8667ba71-b85a-4004-af54-457a9734eed7
[18:30:02] [Server thread/INFO]: Ana_Maria[/189.203.14.77:51123] logged in with entity id 311 at (-1204.53, 71.0, 388.2)
[18:30:02] [Server thread/INFO]: Ana_Maria joined the game
[18:30:09] [Server thread/INFO]: <Ana_Maria> mi casa esta en Calle Roble 12
[18:30:10] [Server thread/INFO]: [Not Secure] <Beto99> ok llego en un rato
[18:30:11] [Server thread/INFO]: [Server] la clave del wifi es gatito
[18:31:00] [Server thread/INFO]: Beto99 issued server command: /login miClave123
[18:31:05] [Server thread/INFO]: Ana_Maria was slain by Zombie
[18:31:06] [Server thread/INFO]: Disconnecting CarlaPro (/[2806:2f0:9000:1f::a4b]:50111): You are not white-listed on this server!
[18:31:07] [Server thread/INFO]: CarlaPro lost connection: You are not white-listed on this server!
[18:32:00] [Server thread/ERROR]: Could not pass event at C:\\Users\\Luisito\\minecraft-server\\plugins
[18:32:01] [main/WARN]: rcon.password=Zx81kfj20dk enable-rcon=true
[18:32:02] [main/WARN]: "forwarding-secret": "s3cr3to-largo", api_key: abcd-1234
[18:32:03] [main/INFO]: Starting backup to /home/luisito/respaldos on 192.168.1.246
[18:32:04] [main/INFO]: webhook https://discord.com/api/webhooks/1199/AbCdEfGh-ijk
[18:32:05] [main/INFO]: contacto luisito.r@correo.com.mx desde aa:bb:cc:dd:ee:0f
[18:32:06] [main/INFO]: huella SHA256:q83vEjRWeJASNFZ4kBI0VniQEjRWeJASNFZ4kBI0Vng
2026-01-15 18:40:00  consola: say nos vemos en 100 64 200
2026-01-15 18:40:01  codigo para entrar: 482 913
2026-01-15 18:40:02  sesion iniciada en luisito@casa-roble.duckdns.org
2026-01-15 18:40:03  rol de DonPepe -> op
2026-01-15 18:40:04  emparejada con la PC TORRE-LUIS (192.168.1.20)
2026-01-15 18:40:05  emparejada con la PC MESA-NUEVA (192.168.1.21)
2026-01-15 18:40:06  lista blanca de 'world': +['PepaDos'] -['memo77']
2026-01-15 18:40:07  lista blanca sin cuenta Nachito9
"""
PRIVADO = {
    "IP v4": ("189.203.14.77", "192.168.1.246", "192.168.1.20"), "IP v6": ("2806:2f0", "a4b"), "MAC": ("aa:bb:cc",), "UUID": ("8667ba71",),
    "jugadores": ("Ana_Maria", "Beto99", "CarlaPro", "DonPepe", "PepaDos", "memo77", "Nachito9"), "chat": ("Roble 12", "llego en un rato", "gatito", "nos vemos"),
    "claves": ("Zx81kfj20dk", "miClave123", "s3cr3to", "abcd-1234"), "codigo": ("482 913", "482913"), "usuario": ("Luisito", "luisito"),
    "PC y dominio": ("TORRE-LUIS", "MESA-NUEVA", "casa-roble"), "correo": ("correo.com",), "webhook": ("AbCdEfGh", "1199"),
    "coordenadas": ("-1204", "388.2"), "huella": ("q83vEj",),
}


class PruebaLimpiar(unittest.TestCase):
    def setUp(self):
        self.t = limpiar(REGISTRO, {"casa-roble.duckdns.org": "[PC del servidor]", "TORRE-LUIS": "[otra PC]"})

    def test_no_queda_ningun_dato_privado(self):
        for tipo, datos in PRIVADO.items():
            for d in datos:
                with self.subTest(tipo=tipo, dato=d):
                    self.assertNotIn(d.lower(), self.t.lower())

    def test_lo_que_ayuda_se_queda(self):
        for util in ("18:30:01", "You are not white-listed on this server!", "was slain by Zombie", "enable-rcon=true", "minecraft-server\\plugins",
                     "issued server command: /login", "consola: say", "-> op", "Could not pass event"):
            self.assertIn(util, self.t)

    def test_la_misma_persona_tiene_siempre_el_mismo_nombre(self):
        self.assertIn("jugador1 joined the game", self.t)
        self.assertIn("jugador1 was slain", self.t)
        self.assertEqual(len(set(re.findall(r"jugador\d", self.t))), 5)

    def test_no_rompe_versiones_ni_horas_ni_clases(self):
        t = "[12:30:45] [main/INFO]: Loading Minecraft 1.21.4 with Fabric Loader 0.16.10\n\tat net.minecraft.class_3176::method_1 (server.jar:1.21.4)\n127.0.0.1:25565 ::1"
        self.assertEqual(limpiar(t), t)

    def test_limpiar_dos_veces_da_lo_mismo(self):
        self.assertEqual(limpiar(self.t), self.t)

    def test_texto_enorme_no_se_atora(self):
        t0 = time.perf_counter()
        limpiar(REGISTRO * 300 + "a:" * 20000 + "1." * 20000 + "x@" * 20000)
        self.assertLess(time.perf_counter() - t0, 5)


class PruebaReporte(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log = os.path.join(self.tmp, "acciones.log")
        with open(self.log, "w", encoding="utf-8") as f:
            f.write(REGISTRO)
        for p in (mock.patch.object(S, "LOG_F", self.log), mock.patch.object(S, "carpeta_descargas", return_value=self.tmp)):
            p.start()
            self.addCleanup(p.stop)

    def _sesion(self, **kw):
        s = mock.Mock(modo="agente", conectado=True, host="192.168.1.9", usuario="", nombre="TORRE-LUIS", **kw)
        return mock.patch.object(S, "SESION", s)

    def test_por_codigo_lo_pide_a_la_otra_pc(self):
        def pedir(metodo, ruta, cuerpo=None, timeout=60):
            if ruta == "/api/diagnostico":
                return 200, "", '{"problemas": [{"titulo": "Falta un mod", "texto": "Instala Fabric API."}], "registro": "TORRE-LUIS 10.0.0.4 hola"}'
            return 200, "", '{"minecraft": {"mods": ["lithium.jar"], "estado": {"version": "1.21.4", "en_linea": 2}}}'
        with self._sesion(pedir=pedir):
            t = S.armar()
        for util in ("Falta un mod", "lithium.jar", "1.21.4", S.VERSION):
            self.assertIn(util, t)
        for d in ("TORRE-LUIS", "10.0.0.4", "Ana_Maria", "189.203"):
            self.assertNotIn(d, t)

    def test_si_la_otra_pc_no_contesta_sale_igual(self):
        with self._sesion(pedir=mock.Mock(side_effect=ConnectionError("no contesta 192.168.1.9"))):
            t = S.armar()
        self.assertIn("no se pudo leer", t)
        self.assertNotIn("192.168.1.9", t)

    def test_se_guarda_lo_mismo_que_se_vio(self):
        ruta = S.guardar_reporte("texto\ncon ñ")
        with open(ruta, encoding="utf-8-sig") as f:
            self.assertEqual(f.read(), "texto\ncon ñ")

    def test_el_registro_no_crece_sin_fin(self):
        S.rotar(self.log, 100)
        self.assertTrue(os.path.exists(self.log + ".anterior"))
        S.anotar("nuevo")
        self.assertLess(os.path.getsize(self.log), 100)


if __name__ == "__main__":
    unittest.main()
