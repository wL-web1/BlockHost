"""Quien intento entrar y no esta en la lista blanca, segun el registro de Minecraft. Los nombres vienen de desconocidos."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import novamc  # noqa: E402

NO = "You are not white-listed on this server!"


def ahora(hora="18:00:00"):
    return time.mktime(time.strptime("2026-01-15 " + hora, "%Y-%m-%d %H:%M:%S"))


class PruebaRechazados(unittest.TestCase):
    def nombres(self, *lineas, lista=()):
        return [x["nombre"] for x in novamc.quieren_entrar("\n".join(lineas), lista, ahora())["lista"]]

    def test_como_lo_escribe_cada_tipo_de_servidor(self):
        for linea in (f"[17:00:00] [Server thread/INFO]: Disconnecting Ana (/203.0.113.7:5123): {NO}",
                      f"[17:00:00] [Server thread/INFO]: Ana (/203.0.113.7:5123) lost connection: {NO}",
                      "[17:00:00] [Server thread/INFO]: Disconnecting Ana (/203.0.113.7:5123): You are not whitelisted on this server!",
                      f"[17:00:00] [Server thread/INFO]: Disconnecting com.mojang.authlib.GameProfile@1a2b[id=0b-1,name=Ana,properties={{}},legacy=false] (/203.0.113.7:5): {NO}",
                      f"[15Jan2026 17:00:00.123] [Server thread/INFO] [net.minecraft.server.network.ServerLoginPacketListenerImpl/]: Disconnecting Ana (/203.0.113.7:5): {NO}",
                      f"[17:00:00] [User Authenticator #1/INFO]: Disconnecting Ana (IP address withheld): {NO}"):
            with self.subTest(linea):
                self.assertEqual(self.nombres(linea), ["Ana"])

    def test_de_consola_o_celular(self):
        self.assertEqual(self.nombres(f"[17:00:00] [Server thread/INFO]: Disconnecting .Mateo2011 (/203.0.113.7:5): {NO}"), [".Mateo2011"])

    def test_lo_que_alguien_escribe_en_el_chat_no_engana(self):
        for linea in (f"[17:00:00] [Server thread/INFO]: <Beto> ]: Disconnecting Malo (/1.2.3.4:5): {NO}", f"[17:00:00] [Server thread/INFO]: [Not Secure] <Beto> Malo (/1.2.3.4:5): {NO}",
                      f"[17:00:00] [Server thread/INFO]: * Beto Malo (/1.2.3.4:5): {NO}", f"[17:00:00] [Server thread/INFO]: Disconnecting a b; op x (/1.2.3.4:5): {NO}",
                      f"[17:00:00] [Server thread/INFO]: Disconnecting {'x' * 17} (/1.2.3.4:5): {NO}", "[17:00:00] [Server thread/INFO]: Ana joined the game",
                      "[17:00:00] [Server thread/INFO]: Disconnecting Ana (/1.2.3.4:5): You are banned from this server"):
            with self.subTest(linea):
                self.assertEqual(self.nombres(linea), [])

    def test_uno_por_persona_y_lo_ultimo_primero(self):
        r = novamc.quieren_entrar("\n".join(f"[{h}] [Server thread/INFO]: Disconnecting {n} (/1.2.3.4:5): {NO}" for h, n in
                                            (("16:00:00", "Ana"), ("17:00:00", "Beto"), ("17:59:00", "ANA"))), [], ahora())
        self.assertEqual(r, {"lista": [{"nombre": "ANA", "hace_s": 60}, {"nombre": "Beto", "hace_s": 3600}], "total": 2})

    def test_quien_ya_esta_en_la_lista_no_sale(self):
        self.assertEqual(self.nombres(f"[17:00:00] [Server thread/INFO]: Disconnecting Ana (/1.2.3.4:5): {NO}", lista=["ana"]), [])

    def test_un_intento_de_ayer_en_la_noche(self):
        r = novamc.quieren_entrar(f"[23:59:00] [Server thread/INFO]: Disconnecting Ana (/1.2.3.4:5): {NO}", [], ahora("00:01:00"))
        self.assertEqual(r["lista"], [{"nombre": "Ana", "hace_s": 120}])

    def test_un_intento_de_hace_mas_de_un_dia_ya_no_sale(self):
        self.assertEqual(self.nombres(f"[17:00:00] [Server thread/INFO]: Disconnecting Ana (/1.2.3.4:5): {NO}", "[12:00:00] [Server thread/INFO]: hola", "[17:30:00] [Server thread/INFO]: hola"), [])

    def test_una_lista_blanca_escrita_a_mano_y_mal(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(novamc.CONFIG, {"server_dir": d}):
            for texto, sale in (('["Ana", {"name": "Beto"}]', ["Beto"]), ('{"name": "Ana"}', []), ("no", [])):
                with open(os.path.join(d, "whitelist.json"), "w", encoding="utf-8") as f:
                    f.write(texto)
                self.assertEqual(novamc._en_la_lista(), sale)

    def test_un_programa_con_cien_nombres(self):
        r = novamc.quieren_entrar("\n".join(f"[17:00:{i % 60:02d}] [Server thread/INFO]: Disconnecting Bot{i} (/1.2.3.4:5): {NO}" for i in range(100)), [], ahora())
        self.assertEqual((len(r["lista"]), r["total"], r["lista"][0]["nombre"]), (novamc.MAX_QUIEREN, 100, "Bot99"))

    def test_en_el_informe_solo_con_la_lista_blanca_prendida(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(novamc.CONFIG, {"server_dir": d}), mock.patch.object(novamc, "ping_minecraft", lambda: {"en_linea": True}):
            os.mkdir(os.path.join(d, "logs"))
            for archivo, texto in (("logs/latest.log", f"[{time.strftime('%H:%M:%S')}] [Server thread/INFO]: Disconnecting Ana (/1.2.3.4:5): {NO}\n"), ("whitelist.json", '[{"name": "Beto"}]')):
                with open(os.path.join(d, archivo), "w", encoding="utf-8") as f:
                    f.write(texto)
            for prendida, cuantos in (("true", 1), ("false", 0)):
                with open(os.path.join(d, "server.properties"), "w", encoding="utf-8") as f:
                    f.write(f"white-list={prendida}\n")
                self.assertEqual(novamc.info_minecraft()["quieren"]["total"], cuantos)


if __name__ == "__main__":
    unittest.main()
