"""Lo que sube a una nube no lleva contrasenas ni llaves, y lo demas llega igual."""
import io
import os
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sin_secretos as S  # noqa: E402

SECRETO = "Zx81-kfj20.dk/AA"
# ruta -> (contenido, como tiene que quedar; None = no va)
ARCHIVOS = {
    "server.properties": (f"motd=Hola: token de amigos\nrcon.password={SECRETO}\nmanagement-server-secret={SECRETO}\nrcon.port=25575\nserver-port=25565\n",
                          "motd=Hola: token de amigos\nrcon.password=\nmanagement-server-secret=\nrcon.port=25575\nserver-port=25565\n"),
    "config/paper-global.yml": (f"proxies:\n  velocity:\n    enabled: true\n    secret: '{SECRETO}'\n    online-mode: true\n",
                                "proxies:\n  velocity:\n    enabled: true\n    secret: ''\n    online-mode: true\n"),
    "config/FabricProxy-Lite.toml": (f'hackOnlineMode = true\nsecret = "{SECRETO}"\n', 'hackOnlineMode = true\nsecret = ""\n'),
    "plugins/DiscordSRV/config.yml": (f'BotToken: "{SECRETO}"\nChannels: {{"global": "1"}}\nExperiment_Webhook: https://discord.com/api/webhooks/1/{SECRETO}\n',
                                      'BotToken: ""\nChannels: {"global": "1"}\nExperiment_Webhook: \n'),
    "plugins/Geyser/key.pem": (SECRETO, None),
    "forwarding.secret": (SECRETO, None),
    "plugins/Datos/config.yml.bak": (f"uri: mongodb://ana:{SECRETO.replace('/', '')}@base.ejemplo.com/x\nlicense: {SECRETO}\npagina: https://ejemplo.com/a@b\n", "uri: mongodb://base.ejemplo.com/x\nlicense: \npagina: https://ejemplo.com/a@b\n"),
    "plugins/Votos/credentials.json": (f'{{"a": "{SECRETO}"}}', None),
    "plugins/Tienda/datos.json": (f'{{"apiKey": "{SECRETO}", "nombre": "Tienda", "token": "a\\"b{SECRETO}", "n": 3}}', '{"apiKey": "", "nombre": "Tienda", "token": "", "n": 3}'),
    "plugins/Essentials/userdata/u.yml": (f"last-account-name: Ana\nip-address: 187.190.1.2\nmysql:\n  password: {SECRETO}   # la de la base\n",
                                          "last-account-name: Ana\nip-address: \nmysql:\n  password: \n"),
}


def tar(archivos):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        carpeta = tarfile.TarInfo("minecraft-server/vacia")
        carpeta.type = tarfile.DIRTYPE
        t.addfile(carpeta)
        for ruta, datos in archivos.items():
            i = tarfile.TarInfo("minecraft-server/" + ruta)
            i.size, i.mtime = len(datos), 1700000000
            t.addfile(i, io.BytesIO(datos))
    return b.getvalue()


class PruebaSinSecretos(unittest.TestCase):
    def pasar(self, archivos):
        with tempfile.TemporaryDirectory() as d:
            origen, destino = os.path.join(d, "a.tar.gz"), os.path.join(d, "b.tar.gz")
            with open(origen, "wb") as f:
                f.write(tar(archivos))
            S.copiar(origen, destino)
            with tarfile.open(destino) as t:
                return {m.name[17:]: t.extractfile(m).read() if m.isfile() else None for m in t}, {m.name: m.mtime for m in tarfile.open(destino)}

    def test_ningun_secreto_sale_y_lo_demas_queda_igual(self):
        region = os.urandom(300_000)
        hay, fechas = self.pasar({**{k: v[0].encode() for k, v in ARCHIVOS.items()}, "world/region/r.0.0.mca": region, "world/level.dat": b"\x1f\x8bnivel", "mods/a.jar": SECRETO.encode()})
        self.assertIn("vacia", hay)
        for ruta, (_, queda) in ARCHIVOS.items():
            with self.subTest(ruta):
                self.assertEqual(hay.get(ruta), queda.encode() if queda is not None else None)
        self.assertEqual((hay["world/region/r.0.0.mca"], hay["mods/a.jar"]), (region, SECRETO.encode()))          # programas y mundos no se tocan
        self.assertEqual(fechas["minecraft-server/server.properties"], 1700000000)

    def test_no_toca_lo_que_solo_se_parece(self):
        for texto in ("password-reset-message: Escribe tu correo\n", "tokens-per-day: 5\n", "secret:\n  a: 1\n", "token: {}\n", "# password: ejemplo\n", "passwords: [a, b]\n", "motd=el secreto = 5\n"):
            self.assertEqual(S.limpiar(texto.encode(), "a.yml").decode(), texto)

    def test_lo_que_va_sin_comillas_sale_entero(self):
        for texto, queda in (("rcon.password=ab,cd#ef\n", "rcon.password=\n"), ("password: abc#def\n", "password: \n"), ("token: a b, c # d\r\n", "token: \r\n"), ('secret="ab"cd\n', 'secret=""\n'),
                             ("<config>\n  <password>x&amp;y</password>\n  <Api-Key a=\"1\">k</Api-Key>\n</config>\n", "<config>\n  <password></password>\n  <Api-Key a=\"1\"></Api-Key>\n</config>\n")):
            with self.subTest(texto=texto):
                self.assertEqual(S.limpiar(texto.encode(), "a.yml").decode(), queda)
        self.assertEqual(S.limpiar(b'<db user="ana" password="x1"/>\n', "a.xml").decode(), '<db user="ana" password=""/>\n')
        self.assertEqual(S.limpiar(b'{"Password": 123, "token": -4.5e3, "n": 3}', "a.json").decode(), '{"Password": null, "token": null, "n": 3}')

    def test_un_texto_demasiado_grande_no_va(self):
        grande = ("x: 1\n" * (S.MAX_TEXTO // 5 + 10) + f"password: {SECRETO}\n").encode()
        hay, _ = self.pasar({"plugins/Enorme/config.yml": grande, "world/region/r.0.0.mca": grande})
        self.assertFalse("plugins/Enorme/config.yml" in hay)
        self.assertTrue(hay["world/region/r.0.0.mca"] == grande)          # lo que no es texto va igual

    def test_tambien_se_limpia_lo_que_no_esta_en_utf8(self):
        texto = f"password: {SECRETO}\nmotd: Año nuevo\ntoken: {SECRETO}\n"
        for codigo in ("cp1252", "utf-16", "utf-8-sig", "utf-16-le", "utf-16-be"):
            with self.subTest(codigo):
                self.assertEqual(S.limpiar(texto.encode(codigo), "a.yml"), "password: \nmotd: Año nuevo\ntoken: \n".encode(codigo))

    def test_lo_que_no_se_puede_leer_no_sale(self):
        malo = b"token: \xff\xfe\x00"
        self.assertIsNone(S.limpiar(malo, "a.yml"))
        self.assertNotIn("plugins/a/config.yml", self.pasar({"plugins/a/config.yml": malo})[0])


if __name__ == "__main__":
    unittest.main()
