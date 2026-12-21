"""Nada fijo por dentro: los nombres y puertos de siempre solo son valores por defecto, y cada servidor va a lo suyo."""
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402
import perfil  # noqa: E402
import raiz_agente  # noqa: E402
import raiz_cliente  # noqa: E402
import respaldo_diario  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIJOS = re.compile(r"minecraft-server\b(?!-)|\b(?:25565|25575)\b")
# los unicos sitios que los pueden nombrar: perfil.py y los que corre root sueltos, sin importar nada
PERMITIDOS = {"minipc/perfil.py", "minipc/despertador.py", "minipc/raiz_agente.py", "minipc/rcon_local.py", "minipc/restaurar.sh", "minipc/seguridad.sh"}
CONSTANTE = re.compile(r"^(?:[A-Z_]+(?:, [A-Z_]+)* = |CARPETA=|SRV=)")


def sin_comentarios(texto):
    texto = re.sub(r'"""[\s\S]*?"""', lambda m: "\n" * m.group().count("\n"), texto)
    return [re.sub(r"(^|\s)#.*$", "", l) for l in texto.splitlines()]


class SoloPorDefecto(unittest.TestCase):
    def test_los_nombres_fijos_solo_estan_en_su_sitio(self):
        malos = []
        for carpeta in ("app", "minipc"):
            for n in sorted(os.listdir(os.path.join(RAIZ, carpeta))):
                if not n.endswith((".py", ".sh")):
                    continue
                with open(os.path.join(RAIZ, carpeta, n), encoding="utf-8") as f:
                    lineas = sin_comentarios(f.read())
                for i, l in enumerate(lineas, 1):
                    ruta = f"{carpeta}/{n}"
                    if FIJOS.search(l) and not (ruta in PERMITIDOS and CONSTANTE.match(l)) and "normalmente 25565" not in l:
                        malos.append(f"{ruta}:{i}: {l.strip()[:120]}")
        self.assertEqual(malos, [])

    def test_ningun_servicio_escrito_a_mano(self):
        malo = re.compile(r"systemctl [^\"']*\bminecraft\b|journalctl -u minecraft\b|minecraft\.service")
        for n in sorted(os.listdir(os.path.join(RAIZ, "app"))):
            if n.endswith(".py"):
                with open(os.path.join(RAIZ, "app", n), encoding="utf-8") as f:
                    for i, l in enumerate(sin_comentarios(f.read()), 1):
                        self.assertIsNone(malo.search(l), f"{n}:{i}: {l.strip()}")


class Perfiles(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.hogar = t.name
        p = mock.patch.dict(os.environ)
        p.start()
        self.addCleanup(p.stop)
        for v in (perfil.VARIABLE, "NOVAMC_DIR"):
            os.environ.pop(v, None)

    def lista(self, *fichas):
        os.makedirs(perfil.comun(self.hogar), exist_ok=True)
        with open(perfil.registro(self.hogar), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "servidores": list(fichas)}, f)

    def test_sin_lista_es_el_de_siempre(self):
        p = perfil.actual(self.hogar)
        self.assertEqual((p.id, p.servicio, p.carpeta), ("principal", "minecraft", os.path.join(self.hogar, "minecraft-server")))

    def test_otro_vive_en_su_carpeta(self):
        self.lista({"id": "amigos", "nombre": "Amigos"})
        p = perfil.actual(self.hogar, "amigos")
        self.assertEqual((p.servicio, p.respaldos), ("minecraft-amigos", os.path.join(self.hogar, "BlockHost", "servidores", "amigos", "respaldos")))

    def test_uno_que_no_esta_no_cae_en_otro(self):
        self.lista({"id": "amigos"})
        with self.assertRaises(ValueError):
            perfil.actual(self.hogar, "borrado")

    def test_lista_danada_o_con_ids_raros(self):
        self.lista({"id": "../fuera"}, {"id": 7}, "x", {"id": "bien"})
        self.assertEqual([p.id for p in perfil.todos(self.hogar)], ["bien"])
        with open(perfil.registro(self.hogar), "w", encoding="utf-8") as f:
            f.write("{roto")
        self.assertEqual([p.id for p in perfil.todos(self.hogar)], ["principal"])

    def test_puertos_nuevos_no_chocan(self):
        self.lista({"id": "principal"}, {"id": "dos"})
        os.makedirs(os.path.join(self.hogar, "minecraft-server"))
        with open(os.path.join(self.hogar, "minecraft-server", "server.properties"), "w", encoding="utf-8") as f:
            f.write("server-port=25565\nrcon.port=25575\n")
        self.assertEqual(perfil.puertos_para("dos", self.hogar), (25566, 25576))
        self.assertEqual(perfil.puertos_para("principal", self.hogar), (25565, 25575))


class Ordenes(unittest.TestCase):
    def sesion(self, ident=None, casa=None):
        s = S.Lugar()
        s.servidor, s.casa_servidor = ident, casa
        return s

    def test_las_rutas_van_citadas(self):
        s = self.sesion("amigos", "/mnt/otro disco")
        self.assertEqual(s.sh(s.en_servidor("mods")), "'/mnt/otro disco/minecraft-server/mods'")
        self.assertEqual(s._con_servidor("x"), "export BLOCKHOST_SERVIDOR=amigos; x")

    def test_el_primero_queda_igual_que_antes(self):
        s = self.sesion("principal")
        self.assertEqual((s.sh(s.en_servidor()), s._con_servidor("x"), s.servicio), ("~/minecraft-server", "x", "minecraft"))


class DeRoot(unittest.TestCase):
    """Root solo acepta servicios de BlockHost, bien escritos."""

    @mock.patch.object(raiz_agente, "ruta_bin", lambda n: "/usr/bin/" + n)
    def test_servicio(self):
        for bien in ("minecraft", "minecraft-amigos", "playit"):
            raiz_agente.construir(["servicio", "restart", bien], {}, None)
        for malo in ("minecraft-", "minecraft-A", "minecraft-a;rm", "ssh", "minecraft-../x", "minecraft\n"):
            with self.subTest(malo), self.assertRaises(raiz_agente.Rechazo):
                raiz_agente.construir(["servicio", "restart", malo], {}, None)

    def test_ruta_del_respaldo(self):
        ok, n = raiz_agente.RE_RESPALDO, "novamc-2026-01-01_0400.tar.gz"
        self.assertEqual(ok.fullmatch(f"/home/ana/respaldos/{n}").groups(), ("ana", None))
        self.assertEqual(ok.fullmatch(f"/home/ana/BlockHost/servidores/amigos/respaldos/{n}").groups(), ("ana", "amigos"))
        for malo in (f"/home/ana/BlockHost/servidores/../respaldos/{n}", f"/home/ana/otra/respaldos/{n}", f"/home/ana/respaldos/{n}\n"):
            self.assertIsNone(ok.fullmatch(malo), malo)

    def test_respaldo_diario_por_servidor(self):
        self.assertEqual(respaldo_diario.unidades(), ("novamc-respaldo.service", "novamc-respaldo.timer"))
        self.assertEqual(respaldo_diario.unidades("minecraft-amigos")[1], "novamc-respaldo-amigos.timer")
        with self.assertRaises(ValueError):
            respaldo_diario.unidades("ssh")

    def test_el_ayudante_recibe_el_servicio(self):
        t = "python3 /home/ana/BlockHost/respaldo_diario.py poner ana 04:00 minecraft-amigos"
        self.assertEqual(raiz_cliente.traducir(t), [["respaldo", "poner", "04:00", "minecraft-amigos"]])


if __name__ == "__main__":
    unittest.main()
