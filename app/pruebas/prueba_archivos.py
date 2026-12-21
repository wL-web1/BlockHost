# revisar: 1 por proceso
"""Archivos de configuracion a mano: no se sale de la carpeta del servidor, las contrasenas no se ven y deshacer devuelve lo anterior."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from functools import partial
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas import prueba_motor as motor  # noqa: E402
from pruebas.falso.casa import MINIPC  # noqa: E402

sys.path.insert(0, MINIPC)
import archivos as A  # noqa: E402

setUpModule, tearDownModule = motor.setUpModule, motor.tearDownModule


class Perfil:
    def __init__(self, raiz):
        self.carpeta, self.datos = os.path.join(raiz, "servidor"), os.path.join(raiz, "datos")


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = os.path.realpath(t.name)
        self.p = Perfil(self.raiz)
        self.poner("server.properties", "motd=Hola\nrcon.password=abc123\nserver-port=25565\n")

    def poner(self, ruta, texto):
        completa = os.path.join(self.p.carpeta, *ruta.split("/"))
        os.makedirs(os.path.dirname(completa), exist_ok=True)
        with open(completa, "wb") as f:
            f.write(texto if isinstance(texto, bytes) else texto.encode("utf-8"))

    def tiene(self, ruta):
        with open(os.path.join(self.p.carpeta, *ruta.split("/")), "rb") as f:
            return f.read()

    def guardar(self, ruta, texto, huella=None):
        return A.guardar(self.p, {"ruta": ruta, "texto": texto, "huella": huella or A.leer(self.p, ruta)["huella"]})

    def cambiar(self, ruta, antes, despues):
        d = A.leer(self.p, ruta)
        self.assertIn(antes, d["texto"])
        return self.guardar(ruta, d["texto"].replace(antes, despues), d["huella"])

    def no(self, hacer, dice=""):
        with self.assertRaises(ValueError) as e:
            hacer()
        self.assertIn(dice, str(e.exception))


class Cuales(ConCarpeta):
    def test_solo_los_de_configuracion(self):
        for r in ("plugins/Uno/config.yml", "config/mod.toml", "eula.txt", "server.jar", "run.bat", "user_jvm_args.txt", "libraries/a.json", "logs/x.txt", ".cosa.json", "mods/m.jar",
                  "world/level.dat", "world/paper-world.yml", "world/stats/a.json", "world/serverconfig/m.toml", "plugins/P/logs/a.txt"):
            self.poner(r, "a: 1")
        self.poner("config/grande.txt", b"a" * (A.MAX_BYTES + 1))
        self.assertEqual(sorted(x["ruta"] for x in A.lista(self.p.carpeta)["archivos"]),
                         ["config/mod.toml", "plugins/P/logs/a.txt", "plugins/Uno/config.yml", "server.properties", "world/paper-world.yml", "world/serverconfig/m.toml"])
        for r in ("server.jar", "run.bat", "user_jvm_args.txt", "libraries/a.json", ".cosa.json", "world/stats/a.json", "world/level.dat"):
            with self.subTest(r):
                self.no(partial(A.leer, self.p, r), "no se puede abrir")
        self.no(lambda: A.leer(self.p, "eula.txt"), "reglas de uso")
        self.no(lambda: A.leer(self.p, "EULA.txt"), "reglas de uso")
        self.no(lambda: A.leer(self.p, "config/grande.txt"), "1 MB")
        self.no(lambda: A.leer(self.p, "config/nada.txt"), "ya no está")

    def test_no_se_sale_de_la_carpeta(self):
        with open(os.path.join(self.raiz, "fuera.txt"), "w") as f:
            f.write("secreto")
        os.makedirs(os.path.join(self.p.carpeta, "carpeta.txt"))
        for r in ("../fuera.txt", "a/../../fuera.txt", "./server.properties", "/etc/passwd.txt", os.path.join(self.raiz, "fuera.txt"), "C:/Windows/win.txt", "\\\\pc\\c\\a.txt", "..\\fuera.txt", "server.properties:oculto.txt",
                  "CON.txt", "con", "nul.json", "COM1.cfg", "server.properties.", "server.properties ", "a//b.txt", "a\nb.txt", "carpeta.txt", "", None, 7, "a" * 500 + ".txt"):
            with self.subTest(r):
                self.no(partial(A.leer, self.p, r), "no se puede abrir")
                self.no(partial(A.guardar, self.p, {"ruta": r, "texto": "x", "huella": "x"}))
                self.no(partial(A.deshacer, self.p, r, "x"))

    def test_un_enlace_no_lleva_afuera(self):
        fuera = os.path.join(self.raiz, "fuera")
        os.makedirs(fuera)
        with open(os.path.join(fuera, "a.txt"), "w") as f:
            f.write("secreto")
        enlace = os.path.join(self.p.carpeta, "enlace")
        if os.name == "nt":                    # una union de carpetas no pide permisos de administrador
            subprocess.run(["cmd", "/c", "mklink", "/J", enlace, fuera], check=True, capture_output=True)
            self.addCleanup(os.rmdir, enlace)
        else:
            os.symlink(fuera, enlace)
            os.symlink(os.path.join(fuera, "a.txt"), os.path.join(self.p.carpeta, "b.txt"))
            self.no(lambda: A.leer(self.p, "b.txt"), "no se puede abrir")
        self.no(lambda: A.leer(self.p, "enlace/a.txt"), "no se puede abrir")
        self.assertEqual([x["ruta"] for x in A.lista(self.p.carpeta)["archivos"]], ["server.properties"])

    def test_uno_que_no_es_texto(self):
        self.poner("a.txt", b"MZ\0\1")
        self.no(lambda: A.leer(self.p, "a.txt"), "no es de texto")


class Guardar(ConCarpeta):
    def test_guardar_y_deshacer(self):
        antes = self.tiene("server.properties")
        self.assertEqual(self.cambiar("server.properties", "Hola", "Adiós")["mensaje"], "Guardado.")
        self.assertEqual(self.tiene("server.properties"), "motd=Adiós\nrcon.password=abc123\nserver-port=25565\n".encode())
        d = A.leer(self.p, "server.properties")
        self.assertEqual((d["copias"], d["nota"]), (1, "reinicio"))
        A.deshacer(self.p, "server.properties", d["huella"])
        self.assertEqual(self.tiene("server.properties"), antes)
        self.no(lambda: A.deshacer(self.p, "server.properties", A.leer(self.p, "server.properties")["huella"]), "nada que deshacer")

    def test_quedan_las_ultimas_diez(self):
        self.poner("a.txt", "0")
        for i in range(1, 14):
            self.guardar("a.txt", str(i))
        self.assertEqual(A.leer(self.p, "a.txt")["copias"], 10)
        for _ in range(10):
            A.deshacer(self.p, "a.txt", A.leer(self.p, "a.txt")["huella"])
        self.assertEqual(self.tiene("a.txt"), b"3")

    def test_si_cambio_mientras_tanto_no_se_pisa(self):
        d = A.leer(self.p, "server.properties")
        self.poner("server.properties", "motd=Otro\n")
        for hacer in (lambda: self.guardar("server.properties", "motd=Mio\n", d["huella"]), lambda: A.deshacer(self.p, "server.properties", d["huella"])):
            self.no(hacer, "cambió mientras")
        self.assertEqual(self.tiene("server.properties"), b"motd=Otro\n")

    def test_sin_cambios_no_hace_copia(self):
        d = A.leer(self.p, "server.properties")
        self.assertIn("nada que guardar", self.guardar("server.properties", d["texto"])["mensaje"])
        self.assertEqual(A.leer(self.p, "server.properties")["copias"], 0)

    def test_acentos_y_saltos_de_linea_quedan_igual(self):
        self.poner("viejo.cfg", "a=ñandú\r\nb=1\r\n".encode("latin-1"))
        self.cambiar("viejo.cfg", "b=1", "b=2")
        self.assertEqual(self.tiene("viejo.cfg"), "a=ñandú\r\nb=2\r\n".encode("latin-1"))
        self.no(lambda: self.cambiar("viejo.cfg", "b=2", "b=\U0001f600"), "no acepta")
        self.poner("bom.txt", b"\xef\xbb\xbfuno\n")
        self.cambiar("bom.txt", "uno", "dos")
        self.assertEqual(self.tiene("bom.txt"), b"\xef\xbb\xbfdos\n")

    def test_uno_mal_escrito_no_se_guarda(self):
        casos = [("a.json", '{"a": 1}', '{"a": 1,}'), ("b.properties", "a=1\n# nota\nb=2", "a=1\n# nota\nb"), ("c.yml", "a:\n  b: 1", "a:\n\tb: 1")]
        casos += [("d.toml", "a = 1\n", "a = \n")] if A.tomllib else []
        for ruta, bien, mal in casos:
            with self.subTest(ruta):
                self.poner(ruta, bien)
                self.no(partial(self.guardar, ruta, mal), "mal escrita")
                self.assertEqual(self.tiene(ruta), bien.encode())
                self.assertEqual(A.leer(self.p, ruta)["copias"], 0)
        self.poner("conComentarios.json", '{ // nota\n "a": 1}')          # ya venia asi: el mod lo acepta
        self.guardar("conComentarios.json", '{ // nota\n "a": 2}')

    def test_lo_que_usa_blockhost_no_se_toca(self):
        for antes, despues in (("server-port=25565", "server-port=1"), ("server-port=25565", "enable-rcon=false"), ("motd=Hola", "level-name=../otro"), ("motd=Hola", "rcon.port: 5"), ("motd=Hola", "rcon\\.port=5"),
                               ("server-port=25565", "server-port=25565\n\\u0072con.password=x"), ("motd=Hola", "motd=a\rrcon.port=5"), ("motd=Hola", "motd=a\n\flevel-name=x")):
            with self.subTest(despues):
                self.no(partial(self.cambiar, "server.properties", antes, despues), "BlockHost usa")
        d = A.leer(self.p, "server.properties")
        self.no(lambda: self.guardar("server.properties", d["texto"].replace("•••1•••", "nueva")), "rcon.password")
        self.assertEqual(A._props("a = 1\\\n   2\n#x=1\\\nb:c=d\n\\u0063\\ d  e\na=3"), {"a": "3", "b": "c=d", "c d": "e"})
        self.assertEqual(A._props("rcon.\\\n  password=x"), {"rcon.password": "x"})

    def test_si_no_se_pudo_escribir_no_queda_nada_que_deshacer(self):
        d = A.leer(self.p, "server.properties")
        with mock.patch.object(A.os, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            self.guardar("server.properties", d["texto"].replace("Hola", "Adiós"))
        self.assertEqual((A.leer(self.p, "server.properties"), [n for n in os.listdir(self.p.carpeta) if n.endswith(".nuevo")]), (d, []))

    def test_si_minecraft_lo_cambia_al_ultimo_momento_no_se_pisa(self):
        d = A.leer(self.p, "server.properties")
        with mock.patch.object(A.os, "chmod", lambda *a: self.poner("server.properties", "motd=De Minecraft\n")):
            self.no(lambda: self.guardar("server.properties", d["texto"].replace("Hola", "Adiós")), "cambió mientras")
        self.assertEqual((self.tiene("server.properties"), A.leer(self.p, "server.properties")["copias"]), (b"motd=De Minecraft\n", 0))

    def test_las_listas_lo_avisan(self):
        self.poner("whitelist.json", "[]")
        self.assertEqual(A.leer(self.p, "whitelist.json")["nota"], "listas")


class Contrasenas(ConCarpeta):
    CASOS = {
        "a.properties": ("rcon.password=S1\nmanagement-server-secret=S2\nmotd=hola\nwhite-list=true\ndb.password=S3 con espacios\n", 3),
        "b.yml": ("mysql:\n  host: casa\n  password: 'S1'\n  pass: S2 # nota\n  use-password: true\nbot-token: \"S3\"\ntokens:\n- S4\n- S5\nprivate-key: |\n  S6\n  S7\notra: 1\nvacio-token:\nfin: 2\nurl: mongodb://u:S8@casa/x\n#api-key: S9\n", 7),
        "c.json": ('{"token": "S1", "a": {"clientSecret":"S2","n": 5, "apiKey" : 12345}, "webhookUrl": "https://discord.com/api/webhooks/1/S3", "tokens": ["S4",\n "S5"], "passwords": [], "b": "https://discord.com/api/webhooks/123/S6"}', 6),
        "d.toml": ('a = 1\npassword = "S1"\n[db]\nsecret-key = """\nS2\n"""\nb = 2\ninline = { token = "S3", x = 1 }\n', 3),
        "e.cfg": ("general {\n S:apiToken=S1\n I:max=5\n}\n", 1),
        "f.conf": ("db { password = S1\n user: ana }\n", 1),
    }

    def test_no_se_ven_y_vuelven_al_guardar(self):
        for ruta, (texto, cuantas) in self.CASOS.items():
            with self.subTest(ruta):
                self.poner(ruta, texto)
                d = A.leer(self.p, ruta)
                self.assertNotRegex(d["texto"], r"S\d|12345")
                self.assertEqual(d["tapados"], cuantas, d["texto"])
                self.assertEqual(A.destapar(d["texto"], A.tapar(texto, os.path.splitext(ruta)[1])[1], os.path.splitext(ruta)[1]), texto)
                self.guardar(ruta, d["texto"] + "\n")
                self.assertEqual(self.tiene(ruta).decode(), texto + "\n")
        self.assertIn("motd=hola\nwhite-list=true", A.leer(self.p, "a.properties")["texto"])
        self.assertIn("host: casa", A.leer(self.p, "b.yml")["texto"])
        self.assertIn("otra: 1\nvacio-token:\nfin: 2\n", A.leer(self.p, "b.yml")["texto"])
        self.assertIn("user: ana", A.leer(self.p, "f.conf")["texto"])

    def test_se_puede_poner_una_nueva(self):
        self.poner("b.yml", "token: vieja\npass: otra\n")
        self.cambiar("b.yml", "token: •••1•••", "token: nueva")
        self.assertEqual(self.tiene("b.yml"), b"token: nueva\npass: otra\n")

    def test_una_marca_de_mas_se_rechaza(self):
        for puesta in ("•••9•••", "•••1•••"):          # la segunda si es suya, pero ahi la veria cualquiera
            with self.subTest(puesta):
                self.no(partial(self.cambiar, "server.properties", "Hola", puesta), "contraseña tapada")
        d = A.leer(self.p, "server.properties")
        self.no(lambda: self.guardar("server.properties", d["texto"].replace("rcon.password=•••1•••", "motd=•••1•••")), "contraseña tapada")

    def test_otros_nombres_de_contrasena(self):
        self.poner("x.yml", "key: S1\njwt: S2\nsalt: S3\nsigningKey: S4\nkeyboard: es\nbasalto: si\n")
        self.assertEqual(A.leer(self.p, "x.yml")["texto"], "key: •••1•••\njwt: •••2•••\nsalt: •••3•••\nsigningKey: •••4•••\nkeyboard: es\nbasalto: si\n")

    def test_uno_grande_no_tarda(self):
        grande = json.dumps({f"clave{i}": {"token": "x" * 9, "texto": "a: b, {c} 'd"} for i in range(16000)})
        self.assertGreater(len(grande), 900_000)
        for t, clase in ((grande, ".json"), ("a: 'b\n" * 170_000, ".yml"), (" " * A.MAX_BYTES, ".yml"), ("token: {\n" * 20_000, ".yml"), ('"' * 60_000, ".json")):
            with self.subTest(t[:12]):
                t0 = time.time()
                A.tapar(t, clase)
                self.assertLess(time.time() - t0, 5)


class PorLaApp(motor.ConPcLinux):
    """El camino entero, como lo pide la pantalla, en la PC con Linux y en esta."""
    def recorrido(self):
        S = self.S
        ruta = "config/Más cosas/mod.json"
        os.makedirs(motor.casa.ruta("config", "Más cosas"), exist_ok=True)
        motor.casa.escribir(ruta, '{"token": "SECRETO", "a": "\u2028 raro"}')
        self.assertIn(ruta, [x["ruta"] for x in S.ver_archivos({})["archivos"]])
        d = S.leer_archivo({"ruta": ruta})
        self.assertNotIn("SECRETO", json.dumps(d))
        self.assertEqual(S.accion({"tipo": "archivo_guardar", "ruta": ruta, "huella": d["huella"], "texto": d["texto"].replace("raro", "ñandú $(x) 'y'")}), (0, "Guardado."))
        self.assertEqual(json.loads(motor.casa.leer(ruta)), {"token": "SECRETO", "a": "\u2028 ñandú $(x) 'y'"})
        d = S.leer_archivo({"ruta": ruta})
        self.assertEqual(S.accion({"tipo": "archivo_deshacer", "ruta": ruta, "huella": d["huella"]})[0], 0)
        self.assertEqual(json.loads(motor.casa.leer(ruta))["a"], "\u2028 raro")
        grande = "a" * 900_000
        motor.casa.escribir("config/grande.txt", grande)
        d = S.leer_archivo({"ruta": "config/grande.txt"})
        S.accion({"tipo": "archivo_guardar", "ruta": "config/grande.txt", "huella": d["huella"], "texto": grande + "ñ"})
        self.assertEqual(motor.casa.leer("config/grande.txt"), grande + "ñ")
        for malo in ("../fuera.txt", "$(touch x).txt", "server.jar"):
            with self.assertRaises(RuntimeError):
                S.leer_archivo({"ruta": malo})
        for d in ({}, {"ruta": 5}, {"ruta": "a.txt", "huella": "x"}, {"ruta": "a.txt", "huella": "x", "texto": "a" * (1 << 20) + "b"}):
            with self.assertRaises(ValueError):
                S.accion({"tipo": "archivo_guardar", **d})

    def test_por_ssh(self):
        ejecutar = self.pc._ejecutar
        self.pc.ejecutar = lambda comando, entrada=None, timeout=60: self._con_entrada(comando, entrada) if "archivos.py" in comando else ejecutar(comando, timeout)
        self.recorrido()

    def _con_entrada(self, comando, entrada):
        import shlex
        _, script, *args = shlex.split(comando)
        r = subprocess.run([sys.executable, os.path.join(MINIPC, os.path.basename(script)), *args], input=(entrada or "").encode(), capture_output=True)
        return r.returncode, r.stdout.decode(), r.stderr.decode("utf-8", "replace")

    @unittest.skipUnless(motor.WINDOWS, "solo en Windows")
    def test_en_esta_pc(self):
        from unittest import mock
        with mock.patch.object(self.S, "SESION", self.S.SesionWindows()):
            self.recorrido()

    def test_solo_el_dueno(self):
        import permisos
        for ruta in ("/api/archivos", "/api/archivos/leer"):
            self.assertFalse(permisos.puede("ayudante", ruta) or permisos.puede("mirar", ruta))
        for tipo in ("archivo_guardar", "archivo_deshacer"):
            self.assertFalse(permisos.puede("ayudante", "/api/accion", tipo))


if __name__ == "__main__":
    unittest.main(verbosity=2)
