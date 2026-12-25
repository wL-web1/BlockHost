# revisar: 4 por proceso
"""Un mod encerrado puede dejar enlaces en la carpeta del servidor: nada de lo que BlockDeck hace ahi lee ni escribe a traves de ellos."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.join(AQUI, "..", "..", "minipc")
for carpeta in (os.path.join(AQUI, ".."), MINIPC):
    sys.path.insert(0, carpeta)
import extras  # noqa: E402
from pruebas.falso.casa import WINDOWS, Casa  # noqa: E402

SECRETO = "llave-privada"


def escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)
    return ruta


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


class Enlaces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa, self.srv = os.path.join(tmp.name, "casa"), os.path.join(tmp.name, "srv")
        self.llave = escribir(os.path.join(self.casa, ".ssh", "llave"), SECRETO)
        self.mods, self.plugins = os.path.join(self.srv, "mods"), os.path.join(self.srv, "plugins")
        escribir(os.path.join(self.mods, "bueno.jar"), "mod")
        escribir(os.path.join(self.plugins, "bueno.jar"), "plugin")
        self.copia = os.path.join(self.srv, "copia")

    def enlazar(self, a, ruta, carpeta=False):
        try:
            os.symlink(a, ruta, target_is_directory=carpeta)
        except OSError:
            self.skipTest("esta PC no deja crear enlaces sin administrador")

    def nada_salio(self):
        for raiz, _, archivos in os.walk(self.srv):
            for n in archivos:
                ruta = os.path.join(raiz, n)
                if not os.path.islink(ruta):
                    self.assertNotIn(SECRETO, leer(ruta), ruta)
        self.assertEqual(leer(self.llave), SECRETO)

    def test_la_copia_de_mods_no_trae_lo_de_afuera(self):
        self.enlazar(os.path.dirname(self.llave), os.path.join(self.mods, "x"), True)
        self.enlazar(self.llave, os.path.join(self.mods, "y.jar"))
        extras.guardar_copia(self.mods, self.copia)
        self.nada_salio()
        self.assertEqual(leer(os.path.join(self.copia, "bueno.jar")), "mod")

    def test_la_carpeta_de_mods_misma_es_un_enlace(self):
        os.rename(self.mods, self.mods + "2")
        self.enlazar(os.path.dirname(self.llave), self.mods, True)
        with self.assertRaises(OSError):
            extras.guardar_copia(self.mods, self.copia)
        self.nada_salio()

    def test_la_copia_de_plugins_tampoco(self):
        self.enlazar(self.llave, os.path.join(self.plugins, "x.jar"))
        extras.guardar_copia(self.plugins, self.copia)
        self.nada_salio()
        self.assertEqual(os.listdir(self.copia), ["bueno.jar"])

    def test_volver_a_una_copia_no_escribe_afuera(self):
        extras.guardar_copia(self.plugins, self.copia)
        os.remove(os.path.join(self.plugins, "bueno.jar"))
        for n in ("bueno.jar", "bueno.jar.part", "bueno.jar.copiando"):
            self.enlazar(self.llave, os.path.join(self.plugins, n))
        extras.poner_plugins(self.copia, self.plugins)
        self.nada_salio()
        self.assertEqual(leer(os.path.join(self.plugins, "bueno.jar")), "plugin")
        self.assertFalse(os.path.islink(os.path.join(self.plugins, "bueno.jar")))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "solo en Linux")
    def test_un_tubo_no_deja_la_copia_esperando(self):
        os.mkfifo(os.path.join(self.mods, "tubo"))
        with self.assertRaises(OSError):
            extras.copiar_archivo(os.path.join(self.mods, "tubo"), self.copia)

    def test_copia_igual_con_su_fecha(self):
        de, a = os.path.join(self.mods, "bueno.jar"), os.path.join(self.srv, "otro.jar")
        os.utime(de, (1000, 2000))
        extras.copiar_archivo(de, a)
        self.assertEqual((leer(a), int(os.stat(a).st_mtime)), ("mod", 2000))
        self.assertEqual([n for n in os.listdir(self.srv) if n.endswith(".copiando")], [])


class ConLlave(unittest.TestCase):
    """Una carpeta personal de mentira, con algo que los mods no alcanzan."""
    def preparar(self, casa, srv):
        self.casa, self.srv, self.sobran = casa, srv, []
        self.llave = escribir(os.path.join(casa, "privado", "llave"), SECRETO)
        self.programa = escribir(os.path.join(casa, "privado", "programa.py"), "bueno")

    def enlazar(self, a, *nombre, carpeta=False):
        ruta = os.path.join(self.srv, *nombre)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        if os.path.lexists(ruta):
            os.remove(ruta)
        try:
            os.symlink(a, ruta, target_is_directory=carpeta)
        except OSError:
            self.skipTest("esta PC no deja crear enlaces sin administrador")

    def nada_salio(self):
        self.assertEqual((leer(self.llave), leer(self.programa)), (SECRETO, "bueno"))
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.llave))), ["llave", "programa.py"])
        for raiz, _, archivos in os.walk(self.srv):
            for n in archivos:
                ruta = os.path.join(raiz, n)
                if not os.path.islink(ruta):
                    with open(ruta, "rb") as f:
                        self.assertNotIn(SECRETO.encode(), f.read(), ruta)


class Programas(ConLlave):
    """Los de minipc/, como los corre el panel: cada uno en su proceso."""
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        casa = os.path.realpath(t.name)
        self.preparar(casa, os.path.join(casa, "minecraft-server"))
        escribir(os.path.join(self.srv, "server.properties"), "motd=a\nlevel-name=world\nrcon.password=x\n")
        escribir(os.path.join(self.srv, "world", "level.dat"), "")
        escribir(os.path.join(self.srv, "whitelist.json"), json.dumps([{"uuid": "u", "name": "Ana"}]))

    def correr(self, programa, *args):
        r = subprocess.run([sys.executable, "-B", os.path.join(MINIPC, programa), *args], capture_output=True, timeout=60,
                           env={**os.environ, "HOME": self.casa, "USERPROFILE": self.casa, "PYTHONIOENCODING": "utf-8"})
        return json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])

    def test_los_ajustes_no_pisan_un_programa(self):
        self.enlazar(self.programa, "server.properties.nuevo")
        self.assertTrue(self.correr("mundos_mods.py", "props", "motd=import os")["ok"])
        self.assertIn("motd=import os", leer(os.path.join(self.srv, "server.properties")))
        self.nada_salio()

    def test_un_server_properties_que_es_un_enlace(self):
        self.enlazar(self.llave, "server.properties")
        self.assertIn("no es un archivo o carpeta normal", self.correr("mundos_mods.py", "props", "motd=x")["error"])
        self.assertNotIn(SECRETO, json.dumps(self.correr("mundos_mods.py", "props-todos")))
        self.nada_salio()

    def test_las_listas_blancas(self):
        for nombre in ("whitelist.json.nuevo", "world/novamc-lista-blanca.json.nuevo"):
            self.enlazar(self.programa, *nombre.split("/"))
        self.assertTrue(self.correr("mundos_mods.py", "lista-guardar", "world")["ok"])
        self.assertTrue(self.correr("mundos_mods.py", "lista-cargar", "world", "copiar")["ok"])
        self.nada_salio()

    def test_un_mundo_que_lleva_a_otra_carpeta(self):
        escribir(os.path.join(self.casa, "privado", "level.dat"), "")
        self.enlazar(os.path.dirname(self.llave), "falso", carpeta=True)
        self.assertFalse(self.correr("mundos_mods.py", "lista-guardar", "falso")["ok"])
        os.remove(os.path.join(self.casa, "privado", "level.dat"))
        self.nada_salio()

    def test_el_registro_y_las_listas_no_ensenan_lo_de_afuera(self):
        escribir(self.llave, SECRETO + " ERROR\n")
        self.enlazar(self.llave, "logs", "latest.log")
        self.assertEqual(self.correr("mundos_mods.py", "errores")["lineas"], [])
        dicho = self.correr("novamc.py", "--registros")
        self.assertEqual((dicho["log"], dicho["crash"]), ("", ""))

    def test_un_mod_no_se_borra_ni_se_mueve_en_otra_carpeta(self):
        ajeno = escribir(os.path.join(self.casa, "otra", "x.jar"), "de la persona")
        self.enlazar(os.path.dirname(ajeno), "mods-desactivados", carpeta=True)
        escribir(os.path.join(self.srv, "mods", "y.jar"), "mod")
        self.assertFalse(self.correr("mundos_mods.py", "borrar-mod", "x.jar")["ok"])
        self.assertFalse(self.correr("mundos_mods.py", "mod", "y.jar", "desactivar")["ok"])
        self.assertEqual(os.listdir(os.path.dirname(ajeno)), ["x.jar"])

    def test_lo_que_se_baja(self):
        datos = b"nuevo"
        import hashlib
        v = {"files": [{"primary": True, "url": "https://cdn.modrinth.com/data/a/b.jar", "filename": "b.jar", "hashes": {"sha512": hashlib.sha512(datos).hexdigest()}}]}
        self.enlazar(self.programa, "mods", "b.jar.part")
        with mock.patch.object(extras.internet, "bajar", return_value=datos):
            extras.bajar(v, os.path.join(self.srv, "mods"))
        self.assertEqual(leer(os.path.join(self.srv, "mods", "b.jar")), "nuevo")
        self.nada_salio()

    @unittest.skipUnless(WINDOWS, "las uniones de carpetas son de Windows")
    def test_la_copia_de_los_mods_no_trae_una_carpeta_unida(self):
        """copytree entra en ellas aunque se le pida no seguir enlaces."""
        mods, union = os.path.join(self.srv, "mods"), os.path.join(self.srv, "mods", "sub", "union")
        escribir(os.path.join(mods, "sub", "a.txt"), "a")
        subprocess.run(["cmd", "/c", "mklink", "/J", union, os.path.dirname(self.llave)], capture_output=True, check=True)
        self.addCleanup(os.rmdir, union)
        with self.assertRaises(OSError):
            extras.guardar_copia(mods, os.path.join(self.srv, "copia"))
        self.assertFalse(os.path.exists(os.path.join(self.srv, "copia")))
        with self.assertRaises(OSError):
            extras.guardar_copia(union, os.path.join(self.srv, "copia"))

    def test_el_instalador_de_fabric_no_trabaja_en_la_carpeta_de_los_mods(self):
        import hashlib
        import mundos_mods as mm
        jar = b"instalador"

        def instalar(orden, **k):
            hecho = orden[orden.index("-dir") + 1]
            self.assertFalse(any(os.path.realpath(r).startswith(self.srv + os.sep) for r in (orden[2], hecho, k["cwd"])))
            escribir(os.path.join(hecho, "libraries", "net", "a.jar"), "lib")
            import zipfile
            with zipfile.ZipFile(os.path.join(hecho, "fabric-server-launch.jar"), "w") as z:
                z.writestr("META-INF/MANIFEST.MF", "Class-Path: libraries/fabric-loader-0.16.10.jar\n")
            return mock.Mock(returncode=0, stdout="", stderr="")
        lanzador = escribir(os.path.join(self.srv, "fabric-server-launch.jar"), "viejo")
        self.enlazar(self.programa, "fabric-server-launch.jar.anterior.copiando")
        self.enlazar(self.programa, ".fabric-installer.jar")
        datos = os.path.join(self.casa, "BlockHost")
        os.makedirs(datos)
        url = lambda u: b'[{"version": "1.0.1", "stable": true}]' if u.endswith("installer") else hashlib.sha256(jar).hexdigest().encode() if u.endswith("sha256") else jar
        with mock.patch.multiple(mm, SRV=self.srv, LANZADOR=lanzador, _url=url, _java=lambda: "java"), \
                mock.patch.object(mm.perfil, "actual", return_value=mock.Mock(datos=datos)), mock.patch("subprocess.run", instalar), mock.patch("builtins.print"):
            with self.assertRaises(SystemExit) as e:
                mm.loader_actualizar("0.16.10")
            self.assertEqual(e.exception.code, 0)
            self.assertEqual(mm.version_loader(self.srv), "0.16.10")
        self.assertEqual((leer(os.path.join(self.srv, "libraries", "net", "a.jar")), leer(lanzador + ".anterior")), ("lib", "viejo"))
        self.assertEqual(os.listdir(datos), [])
        self.nada_salio()

    def test_la_config_de_geyser(self):
        import bedrock
        ruta = bedrock.PIEZAS["paper"][1].split("/")
        self.enlazar(self.programa, *ruta[:-1], ruta[-1] + ".nuevo")
        bedrock.configurar(self.srv, "paper", 19132)
        self.nada_salio()
        os.remove(os.path.join(self.srv, *ruta))
        self.enlazar(self.llave, *ruta)
        with self.assertRaises(OSError):
            bedrock.configurar(self.srv, "paper", 19132)
        self.nada_salio()

    def test_los_datapacks(self):
        import datapack
        from pruebas.falso.minecraft import escribir_nivel, nivel_nuevo
        mundo = os.path.join(self.srv, "world")
        escribir_nivel(os.path.join(mundo, "level.dat"), nivel_nuevo({"level-type": "minecraft:normal", "level-name": "world", "gamemode": "survival", "difficulty": "easy",
                                                                       "level-seed": "1"}, "1.21.1"))
        origen = escribir(os.path.join(self.casa, "subido.zip"), "")
        import zipfile
        with zipfile.ZipFile(origen, "w") as z:
            z.writestr("p/pack.mcmeta", json.dumps({"pack": {"pack_format": 48, "description": "x"}}))
            z.writestr("p/data/a/function/b.mcfunction", "say hola")
        self.enlazar(self.programa, "world", "level.dat.nuevo")
        self.enlazar(self.programa, "world", "datapacks", "a.zip.parcial")
        datapack.agregar(self.srv, "1.21.1", "world", "a.zip", origen)
        datapack.estado(self.srv, "world", "a.zip", False)
        self.nada_salio()
        os.rename(os.path.join(mundo, "datapacks"), os.path.join(mundo, "otros"))
        self.enlazar(os.path.dirname(self.llave), "world", "datapacks", carpeta=True)
        with self.assertRaises(ValueError):
            datapack.agregar(self.srv, "1.21.1", "world", "b.zip", origen)
        self.nada_salio()


@unittest.skipUnless(WINDOWS, "solo en Windows")
class EnWindows(ConLlave):
    """La app misma, con el servidor en esta PC."""
    @classmethod
    def setUpClass(cls):
        cls.mentira = Casa()
        cls.addClassCleanup(cls.mentira.borrar)

    def setUp(self):
        self.mentira.entrar(self)
        self.S = self.mentira.S
        self.preparar(self.mentira.raiz, self.mentira.srv)

    def icono(self, texto=b"nuevo"):
        self.mentira.modulos["pasos"].aplicar_paso("icono_servidor", {"png": base64.b64encode(texto).decode()}, lambda p: None)

    def test_cambiar_el_icono_no_trae_una_llave(self):
        self.enlazar(self.llave, "server-icon.png")
        with self.assertRaises((OSError, RuntimeError)):
            self.icono()
        self.nada_salio()

    def test_cambiar_el_icono_no_pisa_un_programa(self):
        for n in ("server-icon.png.nuevo", "server-icon.png.anterior"):
            self.enlazar(self.programa, n)
        self.mentira.escribir("server-icon.png", "viejo")
        try:
            self.icono()
        except (OSError, RuntimeError):
            pass
        self.nada_salio()

    def test_ver_el_icono_no_ensena_una_llave(self):
        self.enlazar(self.llave, "server-icon.png")
        self.assertEqual(self.mentira.modulos["imagenes"].icono_servidor(), {"png": ""})
        os.remove(self.mentira.ruta("server-icon.png"))
        self.mentira.escribir("server-icon.png", "dibujo")
        self.assertEqual(base64.b64decode(self.mentira.modulos["imagenes"].icono_servidor()["png"]), b"dibujo")

    def test_la_lista_blanca(self):
        self.enlazar(self.programa, "server.properties.blockhost-tmp")
        with mock.patch.object(self.S, "_rcon", side_effect=RuntimeError(self.S.RCON_APAGADO)):
            self.S._lista_blanca_activa(False)
            self.assertIn("white-list=false", self.mentira.leer("server.properties"))
            self.nada_salio()
            self.enlazar(self.llave, "server.properties")
            with self.assertRaises(RuntimeError):
                self.S._lista_blanca_activa(True)
        self.nada_salio()

    def test_un_mundo_nuevo_con_lista_vacia(self):
        self.enlazar(self.programa, "whitelist.json")
        with self.assertRaises((OSError, RuntimeError)):
            self.mentira.modulos["pasos"].aplicar_paso("mundo_crear", {"nombre": "otro", "semilla": "", "tipo_mundo": "minecraft\\:normal", "lista": "vacia"}, lambda p: None)
        self.nada_salio()

    def test_aceptar_la_licencia(self):
        self.enlazar(self.programa, "eula.txt")
        with mock.patch.object(self.mentira.modulos["acciones"], "_mc"), self.assertRaises((OSError, RuntimeError)):
            self.S.accion({"tipo": "aceptar_eula", "acepto": True})
        self.nada_salio()

    def test_la_salida_de_minecraft_no_va_a_otro_archivo(self):
        W = self.mentira.W
        self.enlazar(self.programa, "logs", "blockhost-consola.log")
        with W._abrir_consola() as f:
            f.write(b"import os\n")
        W._marcar_consola(b"marca")
        self.assertIn("import os", self.mentira.leer("logs", "blockhost-consola.log"))
        self.assertIn(b"marca", W._dicho_al_prender())
        self.nada_salio()

    def test_el_diagnostico_no_ensena_una_llave(self):
        for nombre in ("logs/latest.log", "crash-reports/crash-1.txt"):
            self.enlazar(self.llave, *nombre.split("/"))
        self.assertNotIn(SECRETO, json.dumps(self.S.diagnostico()))
        os.remove(self.mentira.ruta("logs", "latest.log"))
        escribir(self.mentira.ruta("logs", "latest.log"), "[10:00:00] [Server thread/INFO]: algo de siempre\n")
        self.assertIn("algo de siempre", self.S.diagnostico()["registro"])


if __name__ == "__main__":
    unittest.main()
