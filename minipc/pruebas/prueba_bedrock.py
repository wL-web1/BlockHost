# revisar: 1 por proceso
"""Consola y celular: la pieza correcta para cada tipo de servidor, con su huella comprobada, y su puerto por TCP y UDP."""
import hashlib
import io
import json
import os
import socket
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CASA = tempfile.TemporaryDirectory()
os.environ["NOVAMC_DIR"] = SRV = os.path.join(CASA.name, "minecraft-server")
import bedrock as B  # noqa: E402
import bedrock_puertos as BP  # noqa: E402
import extras  # noqa: E402
import instalar_mod  # noqa: E402
import internet  # noqa: E402
import perfil  # noqa: E402

COPIA = "mods-respaldo-20261221-101010"
FABRIC_API = "P7dR8mSH"
P = perfil.Perfil("principal", "", CASA.name, "minecraft")
OCUPADO = B._ocupado
CONFIG = {"paper": "plugins/Geyser-Spigot/config.yml", "fabric": "config/Geyser-Fabric/config.yml", "neoforge": "config/Geyser-NeoForge/config.yml"}


def jar(ident, tipo, extra=""):
    """Un .jar que dice ser `ident`."""
    dentro = {"paper": ("plugin.yml", f"name: {ident}\nversion: 1\n#{extra}"), "fabric": ("fabric.mod.json", json.dumps({"id": ident, "version": "1", "x": extra})),
              "neoforge": ("META-INF/neoforge.mods.toml", f'[[mods]]\nmodId="{ident}"\nversion="1"\n#{extra}')}[tipo]
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(zipfile.ZipInfo(dentro[0], (2026, 1, 1, 0, 0, 0)), dentro[1])
    return b.getvalue()


class Internet:
    """Modrinth y GeyserMC de mentira, con las mismas formas que los de verdad."""

    def __init__(self):
        self.archivos, self.versiones, self.pedido, self.numero = {}, {}, [], 0
        for tipo, ident, para in (("paper", "Geyser-Spigot", ["26.3", "1.20.5", "1.21.11"]), ("fabric", "geyser-fabric", ["26.3"]), ("neoforge", "geyser_neoforge", ["26.3"])):
            self.publicar("geyser", tipo, ident, para, "2026-12-21", [FABRIC_API] if tipo == "fabric" else [])
        self.publicar("geyser", "fabric", "geyser-fabric", ["1.21.11"], "2026-03-01", [FABRIC_API], "vieja")
        self.publicar(FABRIC_API, "fabric", "fabric-api", ["26.3"], "2026-12-01")
        for tipo in ("fabric", "neoforge"):
            self.publicar("floodgate", tipo, "floodgate", ["26.3"], "2026-09-17")
        self.publicar("viaversion", "paper", "ViaVersion", ["26.3", "1.21.11", "1.20.5"], "2026-12-01")
        self.floodgate, self.huella = jar("floodgate", "paper"), None

    def publicar(self, proyecto, tipo, ident, para, fecha, pide=(), extra=""):
        datos, self.numero = jar(ident, tipo, extra), self.numero + 1
        nombre = f"{ident}-{self.numero}.jar"
        url = f"https://cdn.modrinth.com/data/{proyecto}/{nombre}"
        self.archivos[url] = datos
        self.versiones.setdefault(proyecto, []).append({"id": f"v{self.numero}", "project_id": proyecto, "version_type": "beta", "loaders": [tipo], "game_versions": para,
            "date_published": fecha, "dependencies": [{"dependency_type": "required", "project_id": p} for p in pide],
            "files": [{"primary": True, "url": url, "filename": nombre, "hashes": {"sha512": hashlib.sha512(datos).hexdigest()}}]})

    def leer(self, url, timeout=20, datos=None, cabeceras=None, intentos=3, maximo=None):
        self.pedido.append(url)
        if url in self.archivos:
            return self.archivos[url]
        if url.startswith("https://download.geysermc.org/"):
            if url.endswith("/versions/2.2.5/builds/143/downloads/spigot"):
                return self.floodgate
            return json.dumps({"version": "2.2.5", "build": 143, "downloads": {"spigot": {"name": "floodgate-spigot.jar",
                               "sha256": self.huella or hashlib.sha256(self.floodgate).hexdigest()}}}).encode()
        assert url.startswith("https://api.modrinth.com/v2/"), url
        if url.endswith("/version_files"):
            por_huella = {v["files"][0]["hashes"]["sha512"]: v for vs in self.versiones.values() for v in vs}
            return json.dumps({h: por_huella[h] for h in json.loads(datos)["hashes"] if h in por_huella}).encode()
        partes = urllib.parse.urlsplit(url)
        q = {k: json.loads(v[0]) for k, v in urllib.parse.parse_qs(partes.query).items()}
        vs = [v for v in self.versiones.get(partes.path.split("/")[3], []) if set(v["loaders"]) & set(q["loaders"])]
        return json.dumps([v for v in vs if "game_versions" not in q or set(v["game_versions"]) & set(q["game_versions"])]).encode()


class ConServidor(unittest.TestCase):
    def setUp(self):
        self.red = Internet()
        self.casa = tempfile.TemporaryDirectory()
        self.addCleanup(self.casa.cleanup)
        self.srv = os.path.join(self.casa.name, "minecraft-server")
        self.p = P._replace(casa=self.casa.name)
        for x in (mock.patch.object(internet, "leer", self.red.leer), mock.patch.object(internet, "bajar", self.red.leer), mock.patch.dict(os.environ, NOVAMC_DIR=self.srv), mock.patch.object(B, "_ocupado", lambda n: False),
                  mock.patch.object(instalar_mod, "revisar_requisitos", lambda *a: None)):
            x.start()
            self.addCleanup(x.stop)

    def servidor(self, tipo, version="26.3"):
        carpeta = os.path.join(self.srv, extras.que_usa(tipo) or "mods")
        os.makedirs(carpeta, exist_ok=True)
        for x in (mock.patch.object(instalar_mod, "SRV", self.srv), mock.patch.object(instalar_mod, "MODS", carpeta), mock.patch.object(instalar_mod, "TIPO", tipo)):
            x.start()
            self.addCleanup(x.stop)
        self.tipo, self.version, self.carpeta = tipo, version, carpeta

    def poner(self):
        return B.poner(self.p, self.tipo, self.version, COPIA)

    def ver(self):
        return B.ver(self.p, self.tipo, self.version)

    def ids(self):
        return sorted(extras.leer_jar(os.path.join(self.carpeta, n), self.tipo)["id"] for n in extras.jars(self.carpeta))

    def config(self):
        with open(os.path.join(self.srv, CONFIG["paper" if self.tipo == "purpur" else self.tipo]), encoding="utf-8") as f:
            return f.read()


class PruebaPiezas(ConServidor):
    def test_cada_tipo_recibe_su_pieza(self):
        for tipo, piezas in (("paper", ["Geyser-Spigot", "floodgate"]), ("fabric", ["fabric-api", "floodgate", "geyser-fabric"]), ("neoforge", ["floodgate", "geyser_neoforge"])):
            with self.subTest(tipo):
                self.setUp()
                self.servidor(tipo)
                self.assertEqual((self.ver()["puesto"], self.ver()["puede"], self.ver()["motivo"]), (False, True, ""))
                self.assertEqual(self.poner(), {"puerto": 19132, "abierto": False, "chat": "false"})
                self.assertEqual(self.ids(), piezas)
                d = self.ver()
                self.assertEqual((d["puesto"], d["floodgate"], d["puerto"], d["novedad"]), (True, True, 19132, False))
                for linea in ("  port: 19132", "  transport: nethernet", "  auth-type: floodgate"):
                    self.assertIn(linea + "\n", self.config())

    def test_purpur_usa_la_de_paper(self):
        self.servidor("purpur")
        self.red.versiones["geyser"][0]["loaders"] = ["paper", "spigot"]
        self.poner()
        self.assertEqual(self.ids(), ["Geyser-Spigot", "floodgate"])

    def test_solo_baja_de_modrinth_y_de_geysermc(self):
        for tipo in ("paper", "fabric", "neoforge"):
            self.setUp()
            self.servidor(tipo)
            self.poner()
            self.assertEqual({urllib.parse.urlsplit(u).hostname for u in self.red.pedido} - {"api.modrinth.com", "cdn.modrinth.com", "download.geysermc.org"}, set())

    def test_una_huella_que_no_coincide_no_instala_nada(self):
        self.servidor("paper")
        self.red.huella = "0" * 64
        with self.assertRaisesRegex(ValueError, "floodgate-spigot.jar llegó dañado"):
            self.poner()
        self.red.huella = None
        url = next(u for u in self.red.archivos if "Geyser-Spigot" in u)
        self.red.archivos[url] = b"PK otra cosa"
        with self.assertRaisesRegex(ValueError, "llegó dañado"):
            self.poner()
        self.assertEqual((self.ids(), os.listdir(self.srv)), ([], ["plugins"]))

    def test_un_servidor_mas_viejo_que_geyser_lleva_viaversion(self):
        self.servidor("paper", "1.21.11")
        self.poner()
        self.assertEqual(self.ids(), ["Geyser-Spigot", "ViaVersion", "floodgate"])
        self.assertFalse(self.ver()["novedad"])

    def test_donde_no_hay_pieza_oficial_lo_dice_y_no_baja_nada(self):
        for tipo, version, dice in (("vanilla", "26.3", "Vanilla no deja"), ("forge", "26.3", "versión oficial para Forge"), ("quilt", "26.3", "versión oficial para Quilt"),
                                    ("fabric", "1.21.11", "Con Fabric, Geyser solo funciona en Minecraft 26.3"), ("neoforge", "26.4", "todavía no funciona con Minecraft 26.4"),
                                    ("paper", "26.4.1", "Por ahora llega hasta 26.3"), ("paper", "1.20.4", "necesita Minecraft 1.20.5 o más nuevo")):
            with self.subTest(tipo=tipo, version=version):
                self.setUp()
                self.servidor(tipo, version)
                d = self.ver()
                self.assertEqual((d["puede"], d["puesto"], d["sin_revisar"]), (False, False, False))
                self.assertIn(dice, d["motivo"])
                with self.assertRaises(B.NoSePuede):
                    self.poner()
                self.assertFalse([u for u in self.red.pedido if u.endswith((".jar", "/spigot"))])

    def test_sin_internet_lo_dice_pero_lo_puesto_se_ve(self):
        self.servidor("paper")
        self.poner()
        with mock.patch.object(internet, "leer", side_effect=internet.SinInternet("No hay internet. Revísalo y prueba otra vez.")):
            d = self.ver()
        self.assertEqual((d["puesto"], d["puede"], d["sin_revisar"], d["motivo"]), (True, False, True, "No hay internet. Revísalo y prueba otra vez."))

    def test_una_respuesta_rara_no_sale_cruda(self):
        self.servidor("paper")
        for falla in (json.JSONDecodeError("x", "y", 0), urllib.error.HTTPError("u", 500, "m", None, None), KeyError("k")):
            with mock.patch.object(internet, "leer", side_effect=falla):
                self.assertEqual(self.ver()["motivo"], B.RARO)

    def test_se_actualiza_y_se_guarda_la_copia_de_antes(self):
        self.servidor("paper")
        self.poner()
        viejos = extras.jars(self.carpeta)
        self.red.publicar("geyser", "paper", "Geyser-Spigot", ["26.3"], "2026-12-24", extra="nueva")
        self.assertTrue(self.ver()["novedad"])
        self.assertIsNone(self.poner_otra("mods-respaldo-20261224-101010")["chat"])
        self.assertEqual((self.ids(), self.ver()["novedad"]), (["Geyser-Spigot", "floodgate"], False))
        self.assertEqual(extras.jars(os.path.join(self.srv, "mods-respaldo-20261224-101010")), viejos)

    def poner_otra(self, copia):
        with open(os.path.join(self.srv, "server.properties"), "w") as f:
            f.write("enforce-secure-profile=false\n")
        return B.poner(self.p, self.tipo, self.version, copia)

    def test_quitar_deja_lo_demas_y_devuelve_el_chat(self):
        self.servidor("fabric")
        self.poner()
        self.assertEqual(B.quitar(self.p, self.tipo, self.version, "mods-respaldo-20261225-101010"), {"puerto": 19132, "abierto": False, "chat": "true"})
        self.assertEqual((self.ids(), self.ver()["puesto"]), (["fabric-api"], False))
        self.assertIsNone(B.puerto_puesto(self.srv))


class PruebaPuerto(ConServidor):
    def test_la_config_que_ya_habia_se_respeta(self):
        self.servidor("paper")
        os.makedirs(os.path.join(self.srv, "plugins/Geyser-Spigot"))
        with open(os.path.join(self.srv, CONFIG["paper"]), "w") as f:
            f.write("bedrock:\n  address: 0.0.0.0\n  port: 19140\njava:\n  auth-type: online # x\nmax-players: 5\n")
        self.assertEqual(self.poner()["puerto"], 19140)
        self.assertEqual(self.config(), "bedrock:\n  address: 0.0.0.0\n  port: 19140\njava:\n  auth-type: floodgate # x\nmax-players: 5\n")
        self.assertEqual(B.puerto_puesto(self.srv), 19140)

    def test_otro_servidor_de_blockhost_usa_el_siguiente(self):
        self.servidor("paper")
        otro = P._replace(id="amigos", casa=os.path.join(self.casa.name, "amigos"))
        with mock.patch.object(perfil, "todos", lambda: [self.p, otro]), mock.patch.object(B, "puerto_puesto", lambda srv: 19132):
            self.assertEqual(self.poner()["puerto"], 19133)

    def test_si_otro_programa_usa_el_puerto_no_se_instala(self):
        self.servidor("paper")
        with mock.patch.object(B, "_ocupado", lambda n: n == 19132):
            self.assertIn("ViaProxy", self.ver()["motivo"])
            with self.assertRaisesRegex(ValueError, "ya usa el puerto 19132"):
                self.poner()
        self.assertEqual(self.ids(), [])

    def test_ve_un_puerto_ocupado_por_tcp_o_por_udp(self):
        for clase in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            with socket.socket(socket.AF_INET, clase) as s:
                s.bind(("127.0.0.1", 0))
                self.assertTrue(OCUPADO(s.getsockname()[1]))


class PruebaFirewall(unittest.TestCase):
    def correr(self, ufw="status: active", firewalld="running", falla=()):
        self.hecho = []

        def correr(*orden):
            if orden == ("ufw", "status"):
                return (0, ufw) if ufw else (127, "")
            if orden == ("firewall-cmd", "--state"):
                return (0, firewalld) if firewalld else (127, "")
            self.hecho.append(" ".join(orden))
            return (1 if orden[-1] in falla else 0), ""
        return correr

    def test_abre_y_cierra_por_tcp_y_por_udp(self):
        self.assertTrue(BP.cambiar("abrir", "19132", self.correr(firewalld="")))
        self.assertEqual(self.hecho, ["ufw allow 19132/tcp", "ufw allow 19132/udp"])
        self.assertTrue(BP.cambiar("cerrar", "19132", self.correr(firewalld="")))
        self.assertEqual(self.hecho, ["ufw delete allow 19132/tcp", "ufw delete allow 19132/udp"])
        self.assertTrue(BP.cambiar("abrir", "19133", self.correr(ufw="")))
        self.assertEqual(self.hecho, ["firewall-cmd --permanent --add-port=19133/tcp", "firewall-cmd --permanent --add-port=19133/udp", "firewall-cmd --reload"])

    def test_sin_firewall_no_hace_nada_y_si_falla_lo_dice(self):
        self.assertTrue(BP.cambiar("abrir", "19132", self.correr(ufw="status: inactive", firewalld="")))
        self.assertEqual(self.hecho, [])
        self.assertFalse(BP.cambiar("abrir", "19132", self.correr(firewalld="", falla=("19132/udp",))))

    def test_nunca_abre_otro_puerto(self):
        with mock.patch.object(BP, "cambiar") as cambiar, mock.patch("builtins.print"):
            for malo in (["abrir", "22"], ["abrir", "25575"], ["abrir", "19131"], ["abrir", "19200"], ["abrir", "19132; id"], ["abrir", "19132\n"], ["mirar", "19132"], ["abrir"], []):
                self.assertEqual(BP.main(malo), 1, malo)
            cambiar.assert_not_called()
            self.assertEqual((BP.main(["abrir", "19132"]), BP.main(["cerrar", "19199"])), (0, 0))


class PruebaFirewallJava(unittest.TestCase):
    """El puerto de Java: solo TCP, solo entre 25565 y 25574, y al quitarlo nunca se quita uno que puso la persona."""

    def pc(self, ufw=None, firewalld=None):
        self.hecho = []

        def correr(*orden):
            if orden == ("ufw", "status"):
                return (0, "status: active\n" + ufw) if ufw is not None else (127, "")
            if orden == ("firewall-cmd", "--state"):
                return (0, "running") if firewalld else (127, "")
            self.hecho.append(" ".join(orden))
            return 0, ""
        return correr

    def test_ufw(self):
        self.assertTrue(BP.cambiar("abrir", "25565", self.pc(ufw="")))
        self.assertEqual(self.hecho, ["ufw allow 25565/tcp comment BlockDeck"])

    def test_si_la_persona_ya_lo_abrio_no_se_toca(self):
        for linea in ("25565/tcp  allow  anywhere", "25565  allow in  anywhere", "25565/tcp  allow  192.168.1.0/24  # mi regla"):
            with self.subTest(linea):
                correr = self.pc(ufw=linea)
                BP.cambiar("cerrar", "25565", correr)
                self.assertEqual(self.hecho, [])
        BP.cambiar("abrir", "25565", self.pc(ufw="25565/tcp  allow  anywhere"))
        self.assertEqual(self.hecho, [])                    # otra vez encima le cambiaria el nombre a su regla
        BP.cambiar("abrir", "25565", self.pc(ufw="25565/tcp  allow  192.168.1.0/24"))
        self.assertEqual(len(self.hecho), 1)                # esa solo deja pasar a su casa

    def test_cierra_el_que_abrio_blockhost(self):
        BP.cambiar("cerrar", "25565", self.pc(ufw="25565/tcp  allow  anywhere  # blockhost"))
        self.assertEqual(self.hecho, ["ufw delete allow 25565/tcp"])

    def test_firewalld(self):
        regla = 'rule family="ipv4" port port="25565" protocol="tcp" accept'
        for que, orden in (("abrir", "add"), ("cerrar", "remove")):
            self.assertTrue(BP.cambiar(que, "25565", self.pc(firewalld=True)))
            self.assertEqual(self.hecho, [f"firewall-cmd --permanent --{orden}-rich-rule={regla}", "firewall-cmd --reload"])

    def test_nunca_la_consola_ssh_ni_el_agente(self):
        for puerto in ("22", "25575", "25576", "25590", "25564", "80", "25565\n", "25565/udp"):
            with self.subTest(puerto), mock.patch.object(BP, "cambiar", side_effect=AssertionError("no")), mock.patch("builtins.print"):
                self.assertEqual(BP.main(["abrir", puerto]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
