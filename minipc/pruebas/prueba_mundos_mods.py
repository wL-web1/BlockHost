"""mundos_mods.py como lo corre el panel: un proceso que contesta JSON, con una carpeta personal temporal.

    python -m unittest minipc/pruebas/prueba_mundos_mods.py
"""
import json
import os
import subprocess
import sys
import errno
import tempfile
import time
import unittest
from unittest import mock

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mundos_mods.py")
PROPS = "motd=\\u00a1Hola\\: ñandú\\!\nlevel-name=world\nresource-pack=https\\://ejemplo.com/a.zip\nview-distance=32\nrcon.password=secreta\n"


class PruebaMundosMods(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = os.path.realpath(tmp.name)
        self.srv = os.path.join(self.casa, "minecraft-server")
        self.entorno = {**os.environ, "HOME": self.casa, "USERPROFILE": self.casa, "PYTHONIOENCODING": "utf-8"}
        self.escribir("server.properties", PROPS)
        self.escribir("world/level.dat", "")
        self.escribir("mods/bueno.jar", "")

    def escribir(self, ruta, texto):
        destino = os.path.join(self.srv, ruta)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8") as f:
            f.write(texto)

    def props(self):
        with open(os.path.join(self.srv, "server.properties"), encoding="utf-8") as f:
            return f.read()

    def correr(self, *args):
        r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, env=self.entorno, timeout=60)
        self.assertEqual(r.stderr.decode("utf-8", "replace"), "")
        return json.loads(r.stdout.decode("utf-8"))

    def test_info_muestra_los_textos_como_los_escribio_la_persona(self):
        d = self.correr("info")
        self.assertEqual(d["ajustes"]["motd"], "¡Hola: ñandú!")
        self.assertEqual(d["ajustes"]["resource-pack"], "https://ejemplo.com/a.zip")
        self.assertEqual(sorted(d["carpetas"]), ["mods", "world"])

    def test_los_colores_del_mensaje_se_guardan_como_los_escribe_minecraft(self):
        self.assertTrue(self.correr("props", "motd=§6Hola§r a §lñandú")["ok"])
        self.assertIn("motd=\\u00A76Hola\\u00A7r a \\u00A7lñandú\n", self.props())
        self.assertEqual(self.correr("info")["ajustes"]["motd"], "§6Hola§r a §lñandú")
        self.assertTrue(self.correr("props", "motd=" + "§6" + "x" * 59)["ok"])
        for malo in ("§6" + "x" * 60, "§zHola", "Hola§", "§6" * 400 + "a"):
            self.assertFalse(self.correr("props", "motd=" + malo)["ok"], malo[:10])

    def test_la_lista_blanca_no_toca_lo_demas(self):
        """CRLF, bytes latin-1 y sin salto final se respetan."""
        ruta = os.path.join(self.srv, "server.properties")
        for antes, valor, despues in ((b"motd=se\xf1or\r\nwhite-list=false\r\nenforce-whitelist=true\r\n", "true", b"motd=se\xf1or\r\nwhite-list=true\r\nenforce-whitelist=true\r\n"),
                                      (b"motd=x\r\nlevel-name=world", "true", b"motd=x\r\nlevel-name=world\r\nwhite-list=true\r\n"),
                                      (b"white-list=true\nmotd=x\n", "false", b"white-list=false\nmotd=x\n")):
            with open(ruta, "wb") as f:
                f.write(antes)
            self.assertTrue(self.correr("lista-blanca", valor)["ok"])
            with open(ruta, "rb") as f:
                self.assertEqual(f.read(), despues)

    def test_borrar_un_mundo_lo_deja_una_semana_en_la_papelera(self):
        self.escribir("viejo/level.dat", "del viejo")
        papelera = os.path.join(self.casa, "BlockHost", "papelera")
        os.makedirs(os.path.join(papelera, "1000000000-otro"))          # de hace años: ya se vacia
        os.makedirs(os.path.join(papelera, "no-es-de-blockhost"))
        self.assertTrue(self.correr("borrar-mundo", "viejo")["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.srv, "viejo")))
        hay = sorted(os.listdir(papelera))
        self.assertEqual(len(hay), 2, hay)
        self.assertRegex(hay[0], r"^\d{10}-viejo$")
        with open(os.path.join(papelera, hay[0], "level.dat"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "del viejo")
        self.assertEqual(hay[1], "no-es-de-blockhost")

    def _paper(self):
        """viejo, con su Nether y su End al lado, como los guarda Paper."""
        self.escribir("config/paper-global.yml", "")
        os.rename(os.path.join(self.srv, "mods"), os.path.join(self.srv, "plugins"))
        for r, texto in (("viejo/level.dat", "mundo"), ("viejo_nether/level.dat", "x"), ("viejo_nether/DIM-1/region/a.mca", "fuego"), ("viejo_the_end/level.dat", "x"), ("viejo_the_end/DIM1/region/a.mca", "fin")):
            self.escribir(r, texto)

    def _tres(self, nombre):
        res = []
        for r in (f"{nombre}/level.dat", f"{nombre}_nether/DIM-1/region/a.mca", f"{nombre}_the_end/DIM1/region/a.mca"):
            ruta = os.path.join(self.srv, r)
            if os.path.exists(ruta):
                with open(ruta, encoding="utf-8") as f:
                    res.append(f.read())
        return res

    TRES = ["mundo", "fuego", "fin"]

    def test_en_paper_los_tres_son_un_solo_mundo(self):
        self._paper()
        d = self.correr("info")
        self.assertEqual([m["nombre"] for m in d["mundos"]], ["viejo", "world"])
        self.assertTrue(self.correr("renombrar", "viejo", "casa")["ok"])
        self.assertEqual((self._tres("viejo"), self._tres("casa")), ([], self.TRES))
        self.assertTrue(self.correr("duplicar", "casa", "copia")["ok"])
        self.assertEqual((self._tres("casa"), self._tres("copia")), (self.TRES, self.TRES))
        self.assertTrue(self.correr("borrar-mundo", "casa")["ok"])
        self.assertEqual(self._tres("casa"), [])
        b, = self.correr("info")["borrados"]
        self.escribir("casa/level.dat", "otro")          # mientras tanto se creo uno con ese nombre
        r = self.correr("recuperar-mundo", b["id"])
        self.assertEqual((r["nombre"], self._tres("casa-2"), self._tres("casa")), ("casa-2", self.TRES, ["otro"]))
        self.assertEqual(self.correr("info")["borrados"], [])

    def test_renombrar_no_se_queda_con_el_nether_de_otro(self):
        self._paper()
        self.escribir("casa_nether/DIM-1/region/a.mca", "ajeno")
        self.assertFalse(self.correr("renombrar", "viejo", "casa")["ok"])
        self.assertFalse(self.correr("duplicar", "viejo", "casa")["ok"])
        self.assertEqual(self._tres("viejo"), self.TRES)

    def test_sin_paper_un_mundo_que_termina_en_nether_es_otro_mundo(self):
        self.escribir("viejo/level.dat", "a")
        self.escribir("viejo_nether/level.dat", "b")
        self.escribir("viejo_nether/DIM-1/x", "b")
        self.assertEqual([m["nombre"] for m in self.correr("info")["mundos"]], ["viejo", "viejo_nether", "world"])

    def test_un_empacado_que_nadie_bajo_se_borra_solo(self):
        sys.path.insert(0, os.path.dirname(SCRIPT))
        import perfil
        p = perfil.Perfil("principal", "", self.casa, "minecraft")
        os.makedirs(p.datos, exist_ok=True)
        for n in ("mundo-para-llevar-0123456789abcdef.zip", "mundo-para-llevar-0123456789abcdef.zip.parcial", "mio.zip"):
            open(os.path.join(p.datos, n), "w").close()
        perfil.quitar_empacados(p)
        self.assertEqual(len(os.listdir(p.datos)), 3)          # recien hecho: quizas lo estan bajando
        perfil.quitar_empacados(p, ahora=time.time() + 86400)
        self.assertEqual(os.listdir(p.datos), ["mio.zip"])

    def test_si_los_datos_estan_en_otro_disco_la_papelera_va_dentro_del_servidor(self):
        sys.path.insert(0, os.path.dirname(SCRIPT))
        import perfil
        p = perfil.Perfil("principal", "", self.casa, "minecraft")
        self.escribir("viejo/level.dat", "")
        rename = os.rename

        def otro_disco(de, a):
            if a.startswith(p.papeleras[0]):
                raise OSError(errno.EXDEV, "otro disco")
            return rename(de, a)
        with mock.patch.dict(os.environ, NOVAMC_DIR=""), mock.patch.object(perfil.os, "rename", otro_disco):
            perfil.a_la_papelera(p, os.path.join(self.srv, "viejo"))
        self.assertRegex(os.listdir(os.path.join(self.srv, ".papelera-blockhost"))[0], r"^\d{10}-viejo$")

    def test_props_volver_deja_el_archivo_igual(self):
        antes = self.correr("props", "motd=Otro", "resource-pack=", "view-distance=5", "pvp=false")["antes"]
        self.assertIn("pvp=false\n", self.props())
        self.assertTrue(self.correr("props-volver", json.dumps(antes))["ok"])
        self.assertEqual(self.props(), PROPS)

    def test_props_volver_no_toca_lo_que_el_panel_no_puede_cambiar(self):
        for malo in ('{"rcon.password": "x"}', '{"motd": "a\\nrcon.password=x"}', '{"motd": 5}', "[]", "no es json"):
            with self.subTest(malo=malo):
                self.assertFalse(self.correr("props-volver", malo)["ok"])
        self.assertEqual(self.props(), PROPS)

    def poner_crudo(self, crudo):
        with open(os.path.join(self.srv, "server.properties"), "wb") as f:
            f.write(crudo)

    def leer_crudo(self):
        with open(os.path.join(self.srv, "server.properties"), "rb") as f:
            return f.read().replace(b"\r\n", b"\n")

    # lo que alguien escribio a mano: comentarios, huecos, repetidos, una letra vieja y un separador raro
    A_MANO = ("#Minecraft server properties\n! otra nota = no es un ajuste\n\nmotd=Hola\nmax-tick-time=60000\nallow-flight=false\n"
              "# max-tick-time=1 (no tocar)\ngenerator-settings={}\ninitial-disabled-packs=\nraro=a\u2028b\n").encode() + b"viejo=caf\xe9\nrcon.password=secreta\nlevel-name=world\n\n"

    def test_el_modo_experto_no_pierde_ajustes_ni_comentarios(self):
        self.poner_crudo(self.A_MANO)
        antes = self.correr("props-ver", "max-tick-time", "generator-settings", "initial-disabled-packs")["antes"]
        self.assertTrue(self.correr("props-libres", json.dumps({"max-tick-time": "-1", "generator-settings": '{"a": "ñ\\\\😀"}', "initial-disabled-packs": " x"}))["ok"])
        esperado = (self.A_MANO.replace(b"\nmax-tick-time=60000", b"\nmax-tick-time=-1").replace(b"generator-settings={}", b'generator-settings={"a": "\\u00F1\\\\\\\\\\uD83D\\uDE00"}')
                    .replace(b"initial-disabled-packs=", b"initial-disabled-packs=\\ x"))
        self.assertEqual(self.leer_crudo(), esperado)
        dice = {a["clave"]: a["valor"] for a in self.correr("props-todos")["ajustes"]}
        self.assertEqual((dice["generator-settings"], dice["initial-disabled-packs"]), ('{"a": "ñ\\\\😀"}', " x"))
        self.assertTrue(self.correr("props-volver", json.dumps(antes))["ok"])
        self.assertEqual(self.leer_crudo(), self.A_MANO)

    def test_el_modo_experto_ensena_todo_menos_los_secretos(self):
        self.poner_crudo(self.A_MANO)
        d = self.correr("props-todos")
        self.assertEqual([a["clave"] for a in d["ajustes"]],
                         ["motd", "max-tick-time", "allow-flight", "generator-settings", "initial-disabled-packs", "raro", "viejo", "rcon.password", "level-name"])
        self.assertEqual([a["clave"] for a in d["ajustes"] if a["fijo"]], ["raro", "viejo", "rcon.password", "level-name"])
        self.assertNotIn("secreta", json.dumps(d))

    def test_el_modo_experto_no_deja_poner_cualquier_cosa(self):
        self.poner_crudo(self.A_MANO)
        for malo in ({"rcon.password": "x"}, {"level-name": "otro"}, {"inventado": "1"}, {"max-tick-time": "mucho"}, {"allow-flight": "quiza"}, {"motd": "a\nrcon.password=x"},
                     {"generator-settings": "x" * 501}, {"max-tick-time": 5}, {}, []):
            with self.subTest(malo=malo):
                self.assertFalse(self.correr("props-libres", json.dumps(malo))["ok"])
        self.assertEqual(self.leer_crudo(), self.A_MANO)

    def test_borrar_mundo_solo_borra_mundos(self):
        self.escribir("a-medias/session.lock", "")          # Minecraft se cayo antes de escribir level.dat
        self.assertTrue(self.correr("borrar-mundo", "a-medias")["ok"])
        self.assertFalse(self.correr("borrar-mundo", "mods")["ok"])
        self.assertFalse(self.correr("borrar-mundo", "world")["ok"])
        self.assertEqual(sorted(os.listdir(self.srv)), ["mods", "server.properties", "world"])

    def test_mods_volver_deshace_restaurar_mods(self):
        self.escribir("mods-respaldo-20260101-0000/viejo.jar", "")
        fallido = self.correr("restaurar-mods", "mods-respaldo-20260101-0000")["fallido"]
        self.assertEqual(os.listdir(os.path.join(self.srv, "mods")), ["viejo.jar"])
        self.assertTrue(self.correr("mods-volver", fallido)["ok"])
        self.assertEqual(os.listdir(os.path.join(self.srv, "mods")), ["bueno.jar"])
        self.assertFalse(self.correr("mods-volver", "../world")["ok"])


if __name__ == "__main__":
    unittest.main()
