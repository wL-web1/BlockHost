"""Pruebas de minipc/alerta_discord.py (corren en Windows o Linux, sin systemd ni red).

    cd minipc && python -m unittest pruebas.prueba_alerta -v
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.dirname(AQUI)
sys.path.insert(0, MINIPC)
import alerta_discord as A  # noqa: E402

URL = "https://discord.com/api/webhooks/123456789/abc_DEF-ghi"


class Falso:
    """Registra comandos y POSTs; devuelve salidas preparadas."""

    def __init__(self, journal="", show="Result=exit-code\nNRestarts=1\n", codigo=204):
        self.journal, self.show, self.codigo = journal, show, codigo
        self.comandos, self.posts, self.headers = [], [], []
        self.t = 1_000_000.0

    def correr(self, cmd):
        self.comandos.append(cmd)
        if cmd[0] == "journalctl":
            return self.journal
        if cmd[0] == "systemctl" and cmd[1] == "show":
            return self.show
        return ""

    def http_post(self, url, cuerpo, timeout, headers=None):
        self.posts.append((url, cuerpo, timeout))
        self.headers.append(headers)
        return self.codigo

    def reloj(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alerta_")
        self.f = Falso()
        self.chowns = []
        self.ent = A.Entorno(raiz=self.tmp, correr=self.f.correr, http_post=self.f.http_post,
                             reloj=self.f.reloj, es_root=True,
                             chown=lambda p, u, g: self.chowns.append((p, u, g)))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def poner_config(self, datos, usuario="nova"):
        ruta = self.ent.ruta(A.ruta_config(usuario))
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(datos if isinstance(datos, str) else json.dumps(datos))

    def correr(self, argv):
        salida = io.StringIO()
        with redirect_stdout(salida):
            rc = A.main(argv, self.ent)
        return rc, salida.getvalue()


class PruebaValidacion(Base):
    def test_usuarios(self):
        for u in ("nova", "_x", "a-b_1", "root"):
            self.assertEqual(A.validar_usuario(u), u)
        for u in ("Nova", "1abc", "", "a/b", "../x", "a" * 33, "nova;rm"):
            with self.assertRaises(A.ErrorAlerta):
                A.validar_usuario(u)

    def test_webhooks(self):
        for u in (URL, "https://discordapp.com/api/webhooks/1/x",
                  "https://ptb.discord.com/api/webhooks/1/x-y",
                  "https://canary.discord.com/api/webhooks/1/x_y"):
            self.assertEqual(A.validar_webhook(u), u)
        for u in ("http://discord.com/api/webhooks/1/x", "https://evil.com/api/webhooks/1/x",
                  "https://discord.com.evil.com/api/webhooks/1/x",
                  "https://discord.com/api/webhooks/abc/x", "https://discord.com/api/webhooks/1/x?y=1",
                  "https://discord.com/api/webhooks/1/x/../..", "", None):
            with self.assertRaises(A.ErrorAlerta):
                A.validar_webhook(u)

    def test_unidades(self):
        self.assertEqual(A.normalizar_unidad("minecraft"), "minecraft")
        self.assertEqual(A.normalizar_unidad("minecraft.service"), "minecraft")
        self.assertEqual(A.normalizar_unidad("mc@uno.service"), "mc@uno")
        for u in ("", "a/b", "a b", "x" * 61, ".service", "..", "mine;craft"):
            with self.assertRaises(A.ErrorAlerta):
                A.normalizar_unidad(u)

    def test_ruta_config(self):
        self.assertEqual(A.ruta_config("nova"), "/home/nova/BlockHost/alertas.json")
        self.assertEqual(A.ruta_config("root"), "/root/BlockHost/alertas.json")

    def test_config_ok_y_mala(self):
        self.poner_config({"discord_webhook": URL, "nombre": "Nova`MC@everyone"})
        cfg = A.leer_config("nova", self.ent)
        self.assertEqual(cfg["discord_webhook"], URL)
        self.assertEqual(cfg["nombre"], "NovaMCeveryone")
        self.poner_config({"discord_webhook": "https://evil.com/api/webhooks/1/x"})
        with self.assertRaises(A.ErrorAlerta):
            A.leer_config("nova", self.ent)
        self.poner_config("{no json")
        with self.assertRaises(A.ErrorAlerta):
            A.leer_config("nova", self.ent)

    def test_config_falta(self):
        rc, out = self.correr(["--probar", "nova"])
        self.assertEqual(rc, 1)
        self.assertIn("alertas.json", out)

    def test_nunca_imprime_webhook(self):
        self.poner_config({"discord_webhook": URL, "nombre": "NovaMC"})
        for codigo in (204, 404, 0):
            self.f.codigo = codigo
            _, out = self.correr(["--probar", "nova"])
            self.assertNotIn("abc_DEF", out)
            self.assertNotIn("webhooks/123", out)


class PruebaMensaje(unittest.TestCase):
    def test_enmascara_ips(self):
        self.assertEqual(A.enmascarar_ips("de 192.168.1.50:25565 y 10.0.0.7"),
                         "de 192.168.x.x:25565 y 10.0.x.x")

    def test_filtra_errores(self):
        journal = "\n".join([
            "[12:00:00 INFO]: Done",
            "[12:00:01 ERROR]: algo fallo desde 203.0.113.9",
            "java.lang.NullPointerException",
            "Caused by: java.io.IOException",
            "[12:00:02 INFO]: normal",
            "FATAL: OutOfMemoryError",
        ] + ["[x ERROR]: linea %d" % i for i in range(10)])
        errores = A.lineas_error(journal)
        self.assertEqual(len(errores), 8)
        self.assertEqual(errores[-1], "[x ERROR]: linea 9")
        todos = A.lineas_error(journal, maximo=100)
        self.assertIn("[12:00:01 ERROR]: algo fallo desde 203.0.x.x", todos)
        self.assertFalse(any("INFO" in l for l in todos))

    def revisar_forma(self, e, titulo, color):
        self.assertEqual(set(e), {"title", "color", "description", "timestamp"})  # sin fields/footer
        self.assertEqual(e["title"], titulo)
        self.assertEqual(e["color"], color)
        self.assertRegex(e["timestamp"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertLessEqual(len(e["description"]), 4096)

    def test_embed_normal(self):
        e = A.embed_caida(["ERROR uno"], {"Result": "exit-code", "NRestarts": "2"}, 0)
        self.revisar_forma(e, "Servidor caído", 0xE5484D)
        self.assertEqual(e["timestamp"], "1970-01-01T00:00:00Z")
        self.assertEqual(e["description"],
                         "Motivo: Se cerró por un problema \u00b7 Prendiendo otra vez\n```\nERROR uno\n```")

    def test_embed_freno(self):
        e = A.embed_caida([], {"Result": "start-limit-hit"}, 0)
        self.revisar_forma(e, "Servidor caído", 0xE5484D)
        self.assertEqual(e["description"], "Se cayó varias veces seguidas y se quedó apagado.\n"
                         "Motivo: Se cayó demasiadas veces seguidas \u00b7 Se quedó apagado")

    def test_embed_prueba(self):
        e = A.embed_prueba(0)
        self.revisar_forma(e, "Alertas activadas", 0x30A46C)
        self.assertEqual(e["description"], "Este canal recibirá un aviso si el servidor se cae.")

    def test_motivos(self):
        for r, t in (("exit-code", "Se cerró por un problema"), ("signal", "Otro programa lo cerró"),
                     ("core-dump", "Se cerró de golpe"), ("timeout", "No contestó a tiempo"),
                     ("start-limit-hit", "Se cayó demasiadas veces seguidas"), ("oom-kill", "Se quedó sin RAM"),
                     ("watchdog", "watchdog"), ("", "Desconocido"), ("success", "Desconocido")):
            self.assertEqual(A.traducir_motivo(r), t)

    def test_maximo_3_lineas_y_120(self):
        errores = ["ERROR %02d " % i + "x" * 500 for i in range(8)]
        e = A.embed_caida(errores, {"Result": "signal"}, 0)
        bloque = e["description"].split("```\n", 1)[1].rsplit("\n```", 1)[0]
        lineas = bloque.split("\n")
        self.assertEqual(len(lineas), 3)
        self.assertTrue(lineas[0].startswith("ERROR 05"))
        self.assertTrue(lineas[-1].startswith("ERROR 07"))  # la mas nueva
        self.assertTrue(all(len(l) <= 120 for l in lineas))

    def test_triple_comilla_no_rompe_bloque(self):
        self.assertEqual(A.lineas_error("ERROR ```x```"), ["ERROR '''x'''"])


class PruebaCaida(Base):
    def setUp(self):
        super().setUp()
        self.poner_config({"discord_webhook": URL, "nombre": "NovaMC"})
        self.f.journal = "[ERROR]: crash en 192.168.0.10\nnormal\n"

    def test_caida_envia(self):
        rc, _ = self.correr(["--caida", "nova", "minecraft.service"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(self.f.posts), 1)
        url, cuerpo, timeout = self.f.posts[0]
        self.assertEqual(url, URL)
        self.assertEqual(timeout, 15)
        self.assertNotIn("username", cuerpo)
        self.assertNotIn("content", cuerpo)
        self.assertEqual(cuerpo["allowed_mentions"], {"parse": []})
        texto = json.dumps(cuerpo, ensure_ascii=False)
        self.assertIn("192.168.x.x", texto)
        self.assertNotIn("192.168.0.10", texto)
        self.assertNotIn("BlockHost", texto)
        self.assertNotIn("NovaMC", texto)
        self.assertIn(["journalctl", "-u", "minecraft.service", "-n", "40", "--no-pager", "-o", "cat"],
                      self.f.comandos)
        self.assertIn(["systemctl", "show", "minecraft.service", "-p", "Result", "-p", "NRestarts"],
                      self.f.comandos)

    def test_freno_de_reinicios(self):
        self.f.show = "Result=start-limit-hit\nNRestarts=5\n"
        self.correr(["--caida", "nova", "minecraft"])
        self.assertIn(A.MSG_FRENO, self.f.posts[0][1]["embeds"][0]["description"])

    def test_limite_120s(self):
        self.assertEqual(self.correr(["--caida", "nova", "minecraft"])[0], 0)
        self.f.t += 60
        rc, out = self.correr(["--caida", "nova", "minecraft"])
        self.assertEqual(rc, 0)
        self.assertIn("No se mandó otra alerta", out)
        self.assertEqual(len(self.f.posts), 1)
        self.f.t += 61
        self.correr(["--caida", "nova", "minecraft"])
        self.assertEqual(len(self.f.posts), 2)

    def test_fallo_no_marca_limite(self):
        self.f.codigo = 500
        self.assertEqual(self.correr(["--caida", "nova", "minecraft"])[0], 1)
        self.f.codigo = 204
        self.assertEqual(self.correr(["--caida", "nova", "minecraft"])[0], 0)
        self.assertEqual(len(self.f.posts), 2)

    def test_probar(self):
        rc, _ = self.correr(["--probar", "nova"])
        self.assertEqual(rc, 0)
        cuerpo = self.f.posts[0][1]
        self.assertEqual(cuerpo["embeds"][0]["description"], A.MSG_PRUEBA)
        texto = json.dumps(cuerpo, ensure_ascii=False)
        self.assertNotIn("BlockHost", texto)
        self.assertNotIn("NovaMC", texto)
        self.f.codigo = 401
        self.assertEqual(self.correr(["--probar", "nova"])[0], 1)

    def test_uso(self):
        self.assertEqual(self.correr([])[0], 2)
        self.assertEqual(self.correr(["--caida", "nova"])[0], 2)


TOKEN = "MTIzNDU2.Gabc12.secreto-del-bot_XYZ"
CANAL = "1548741636048289852"
ENV = "/home/nova/discord-smp-bot/.env"


class PruebaToken(unittest.TestCase):
    def test_variantes(self):
        casos = [
            ("DISCORD_TOKEN=abc", "abc"),
            ('export TOKEN="abc"', "abc"),
            ("BOT_TOKEN = 'abc' ", "abc"),
            ("# TOKEN=no\nMY_SECRET_TOKEN=abc", "abc"),
            ("discord_bot_token=abc", "abc"),            # minusculas: contiene TOKEN
            ("APP_TOKEN=otro\nDISCORD_TOKEN=abc", "abc"),  # nombre exacto gana
            ("BOT_TOKEN=b\nTOKEN=a", "a"),               # orden de preferencia
            ("TOKEN=abc # comentario", "abc"),
            ("GUILD_ID=1\nPREFIX=!", None),
            ("TOKEN=", None),
            ("", None),
        ]
        for texto, esperado in casos:
            self.assertEqual(A.extraer_token(texto), esperado, texto)

    def test_canal(self):
        self.assertEqual(A.validar_canal(CANAL), CANAL)
        for c in ("123", "1" * 23, "abc548741636048289852", "", None, "15487416360482898 2"):
            with self.assertRaises(A.ErrorAlerta):
                A.validar_canal(c)

    def test_ruta_env(self):
        self.assertEqual(A.validar_bot_env("nova", ENV), ENV)
        for r in ("discord-smp-bot/.env", "/home/otro/.env", "/home/nova/../root/.env",
                  "/etc/passwd", "/home/novax/.env", "/home/nova/", "/home/nova/a/../../x"):
            with self.assertRaises(A.ErrorAlerta):
                A.validar_bot_env("nova", r)


class PruebaBot(Base):
    def setUp(self):
        super().setUp()
        ruta = self.ent.ruta(ENV)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write("# bot\nexport DISCORD_TOKEN=\"%s\"\nGUILD=1\n" % TOKEN)
        self.f.codigo = 200

    def test_peticion_bot(self):
        self.poner_config({"canal_id": CANAL, "bot_env": ENV, "nombre": "NovaMC"})
        rc, out = self.correr(["--probar", "nova"])
        self.assertEqual(rc, 0)
        url, cuerpo, timeout = self.f.posts[0]
        self.assertEqual(url, "https://discord.com/api/v10/channels/%s/messages" % CANAL)
        self.assertEqual(cuerpo, {"embeds": [A.embed_prueba(self.f.t)],
                                  "allowed_mentions": {"parse": []}})
        self.assertEqual(timeout, 15)
        h = self.f.headers[0]
        self.assertEqual(h["Authorization"], "Bot " + TOKEN)
        self.assertEqual(h["Content-Type"], "application/json")
        self.assertEqual(h["User-Agent"], "BlockHost (https://github.com/wL-web1/BlockHost, 1.0)")
        self.assertNotIn(TOKEN, out)

    def test_modo_bot_gana_y_webhook_respaldo(self):
        self.poner_config({"canal_id": CANAL, "bot_env": ENV, "discord_webhook": URL})
        self.assertEqual(A.leer_config("nova", self.ent)["modo"], "bot")
        self.correr(["--probar", "nova"])
        self.assertTrue(self.f.posts[0][0].startswith("https://discord.com/api/v10/"))
        self.poner_config({"canal_id": CANAL, "discord_webhook": URL})  # falta bot_env
        self.assertEqual(A.leer_config("nova", self.ent)["modo"], "webhook")
        self.poner_config({"nombre": "x"})
        with self.assertRaises(A.ErrorAlerta):
            A.leer_config("nova", self.ent)

    def test_errores_bot(self):
        self.poner_config({"canal_id": CANAL, "bot_env": ENV})
        for codigo, texto in ((401, "la contraseña del bot no sirve"), (403, "no puede escribir"),
                              (404, "canal no existe"), (204, "código 204")):
            self.f.codigo = codigo
            rc, out = self.correr(["--probar", "nova"])
            self.assertEqual(rc, 1)
            self.assertIn(texto, out)
            self.assertNotIn(TOKEN, out)

    def test_caida_por_bot(self):
        self.poner_config({"canal_id": CANAL, "bot_env": ENV, "nombre": "NovaMC"})
        self.f.journal = "[ERROR]: boom\n"
        self.assertEqual(self.correr(["--caida", "nova", "minecraft.service"])[0], 0)
        cuerpo = self.f.posts[0][1]
        self.assertEqual(cuerpo["embeds"][0]["title"], "Servidor caído")
        texto = json.dumps(cuerpo, ensure_ascii=False)
        self.assertNotIn("BlockHost", texto)
        self.assertNotIn("NovaMC", texto)

    def test_sin_token(self):
        with open(self.ent.ruta(ENV), "w") as fh:
            fh.write("GUILD=1\n")
        self.poner_config({"canal_id": CANAL, "bot_env": ENV})
        rc, out = self.correr(["--probar", "nova"])
        self.assertEqual(rc, 1)
        self.assertIn("no tiene su contraseña", out)
        self.assertEqual(self.f.posts, [])

    def test_configurar_bot(self):
        self.poner_config({"discord_webhook": URL, "nombre": "NovaMC"})
        rc, out = self.correr(["--configurar-bot", "nova", CANAL])
        self.assertEqual(rc, 0)
        ruta = self.ent.ruta(A.ruta_config("nova"))
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        self.assertEqual(datos, {"nombre": "NovaMC", "canal_id": CANAL, "bot_env": ENV})
        if os.name == "posix":
            self.assertEqual(os.stat(ruta).st_mode & 0o777, 0o600)
        self.assertNotIn("abc_DEF", out)
        # BOT_ENV propio y archivo nuevo
        os.remove(ruta)
        otro = "/home/nova/bots/smp/.env"
        self.assertEqual(self.correr(["--configurar-bot", "nova", CANAL, otro])[0], 0)
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        self.assertEqual(datos["bot_env"], otro)
        self.assertEqual(datos["nombre"], "Minecraft")
        # validacion
        self.assertEqual(self.correr(["--configurar-bot", "nova", "12"])[0], 1)
        self.assertEqual(self.correr(["--configurar-bot", "nova", CANAL, "/etc/x.env"])[0], 1)


class PruebaInstalar(Base):
    def leer(self, ruta):
        with open(self.ent.ruta(ruta), encoding="utf-8") as fh:
            return fh.read()

    def test_instalar_y_desinstalar(self):
        rc, out = self.correr(["--instalar", "nova", "minecraft"])
        self.assertEqual(rc, 0)
        self.assertIn("Aviso", out)  # no hay alertas.json todavia
        plantilla = self.leer("/etc/systemd/system/blockhost-alerta@.service")
        self.assertIn("Type=oneshot\n", plantilla)
        self.assertIn("ExecStart=/usr/bin/python3 /usr/local/lib/blockhost/alerta_discord.py "
                      "--caida nova %i\n", plantilla)
        dropin = self.leer("/etc/systemd/system/minecraft.service.d/blockhost-alerta.conf")
        self.assertEqual(dropin, "[Unit]\nOnFailure=blockhost-alerta@%n.service\n")
        copia = self.ent.ruta("/usr/local/lib/blockhost/alerta_discord.py")
        with open(copia, encoding="utf-8") as fh, open(A.__file__, encoding="utf-8") as orig:
            self.assertEqual(fh.read(), orig.read())
        self.assertEqual(self.chowns, [(copia, 0, 0)])
        if os.name == "posix":
            self.assertEqual(os.stat(copia).st_mode & 0o777, 0o755)
        self.assertIn(["systemctl", "daemon-reload"], self.f.comandos)

        self.f.comandos.clear()
        rc, _ = self.correr(["--desinstalar", "minecraft.service"])
        self.assertEqual(rc, 0)
        for r in ("/etc/systemd/system/blockhost-alerta@.service",
                  "/etc/systemd/system/minecraft.service.d",
                  "/usr/local/lib/blockhost/alerta_discord.py"):
            self.assertFalse(os.path.exists(self.ent.ruta(r)), r)
        self.assertIn(["systemctl", "daemon-reload"], self.f.comandos)

    def test_desinstalar_respeta_otros_dropins(self):
        self.correr(["--instalar", "nova", "minecraft"])
        otro = self.ent.ruta("/etc/systemd/system/minecraft.service.d/otro.conf")
        with open(otro, "w") as fh:
            fh.write("[Service]\n")
        self.correr(["--desinstalar", "minecraft"])
        self.assertTrue(os.path.exists(otro))

    def test_requiere_root_y_valida(self):
        self.ent.es_root = False
        rc, out = self.correr(["--instalar", "nova", "minecraft"])
        self.assertEqual(rc, 1)
        self.assertIn("Falta permiso de administrador", out)
        self.ent.es_root = True
        self.assertEqual(self.correr(["--instalar", "Nova", "minecraft"])[0], 1)
        self.assertEqual(self.correr(["--instalar", "nova", "../etc"])[0], 1)
        self.assertEqual(self.f.comandos, [])


if __name__ == "__main__":
    unittest.main()
