# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Datapacks por mundo: uno bueno queda en su mundo, uno malo se rechaza diciendo por que, y con el servidor prendido lo hace Minecraft."""
import gzip
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas import prueba_motor as motor  # noqa: E402
from pruebas.falso import minecraft as falso  # noqa: E402
from pruebas.falso.casa import MINIPC  # noqa: E402

sys.path.insert(0, MINIPC)
import datapack  # noqa: E402

setUpModule, tearDownModule = motor.setUpModule, motor.tearDownModule
META = {"pack": {"pack_format": 48, "description": "Más cofres"}}
DATOS = {"data/cofres/function/a.mcfunction": "say hola"}


def zip_de(archivos):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n, t in archivos.items():
            z.writestr(n, t if isinstance(t, (str, bytes)) else json.dumps(t))
    return b.getvalue()


BUENO = zip_de({"pack.mcmeta": META, **DATOS})


class PruebaLeer(unittest.TestCase):
    def leer(self, datos):
        with tempfile.TemporaryDirectory() as t:
            ruta = os.path.join(t, "a.zip")
            with open(ruta, "wb") as f:
                f.write(datos if isinstance(datos, bytes) else zip_de(datos))
            return datapack.leer(ruta)

    def malo(self, datos, dice):
        with self.assertRaises(ValueError) as e:
            self.leer(datos)
        self.assertIn(dice, str(e.exception))

    def test_uno_bueno(self):
        self.assertEqual(self.leer(BUENO), {"descripcion": "Más cofres", "rango": (48, 48), "base": ""})

    def test_dentro_de_una_carpeta_tambien(self):
        self.assertEqual(self.leer({"Mi pack/pack.mcmeta": META, "Mi pack/data/a/x.json": "{}"})["base"], "Mi pack")

    def test_los_malos_dicen_por_que(self):
        self.malo(b"esto no es un zip", "no es un .zip")
        self.malo({"readme.txt": "hola"}, "le falta el archivo pack.mcmeta")
        self.malo({"pack.mcmeta": "{roto", **DATOS}, "mal escrito")
        self.malo({"pack.mcmeta": "[]", **DATOS}, "mal escrito")
        self.malo({"pack.mcmeta": META, "assets/x.png": "x"}, "de texturas")
        self.malo({"pack.mcmeta": META}, "vacío")
        self.malo({"fabric.mod.json": "{}"}, "un mod")
        self.malo({"pack.mcmeta": META, **DATOS, "../../fuera.txt": "x"}, "no es seguro")
        self.malo({"pack.mcmeta": META, **DATOS, "/fuera.txt": "x"}, "no es seguro")
        self.malo({"pack.mcmeta": META, **DATOS, "C:/fuera.txt": "x"}, "no es seguro")

    def test_una_bomba_se_rechaza_aunque_mienta(self):
        with mock.patch.object(datapack, "MAX_ABIERTO", 1 << 20):
            bomba = zip_de({"pack.mcmeta": META, "data/a/b.txt": b"\0" * (3 << 20)})
            self.malo(bomba, "demasiado grande por dentro")
            grande, chico = (3 << 20).to_bytes(4, "little"), (10).to_bytes(4, "little")
            self.malo(bomba.replace(grande, chico), "dañado")

    def test_demasiado_grande_o_danado(self):
        with mock.patch.object(datapack, "MAX_ZIP", 100):
            self.malo(BUENO, "MB")
        roto = bytearray(zip_de({"pack.mcmeta": META, "data/a/x.txt": os.urandom(4000)}))
        roto[1500] ^= 255
        self.malo(bytes(roto), "dañado")

    def test_todas_las_formas_de_decir_la_version(self):
        rango = lambda **p: datapack._rango(p)
        self.assertEqual(rango(pack_format=48, supported_formats=[34, 57]), (34, 57))
        self.assertEqual(rango(pack_format=48, supported_formats={"min_inclusive": 41, "max_inclusive": 61}), (41, 61))
        self.assertEqual(rango(min_format=[88, 0], max_format=[94, 1]), (88, 94))
        self.assertIsNone(rango())
        self.assertTrue(datapack.para_otra((4, 7), 48))
        self.assertFalse(datapack.para_otra((41, 61), 48))
        self.assertFalse(datapack.para_otra(None, 48))

    def test_que_formato_pide_el_servidor(self):
        with tempfile.TemporaryDirectory() as t:
            pide = lambda v: datapack.formato_servidor(t, v)
            self.assertEqual([pide(v) for v in ("1.12.2", "1.13", "1.16.1", "1.20.4", "1.21.1", "1.21.11", "26.1")], [None, 4, 5, 26, 48, 94, None])
            with zipfile.ZipFile(os.path.join(t, "server.jar"), "w") as z:
                z.writestr("version.json", json.dumps({"id": "26.1", "pack_version": {"data_major": 101, "data_minor": 1}}))
            self.assertEqual(pide("26.1"), 101)

    def test_el_nombre_queda_limpio(self):
        for antes, despues in (("Más cofres v1.2 [1.21].zip", "M_s_cofres_v1.2_1.21.zip"), ("..\\..\\a.zip", "a.zip"), ("con.zip", "_con.zip"), ("", "datapack.zip"), ('a".ZIP', "a.zip")):
            self.assertEqual(datapack.nombre_limpio(antes), despues)
            self.assertRegex(despues, datapack.NOMBRE_OK)


class Apagado(motor.ConPcLinux):
    """Sin Minecraft: la lista vive en level.dat y lo demas de ese archivo no cambia. Es la PC con Linux por SSH."""
    def setUp(self):
        super().setUp()
        self.addCleanup(self.S.limpiar_datapack)
        self.pc.subir = lambda de, a: shutil.copyfile(de, os.path.join(motor.casa.raiz, a))

    def subir(self, datos=BUENO):
        return self.S.recibir_datapack(io.BytesIO(datos), len(datos))

    def agregar(self, archivo="Más cofres.zip", mundo="world", datos=BUENO):
        return self.S.accion({"tipo": "datapack_agregar", "mundo": mundo, "archivo": archivo, "huella": self.subir(datos)["huella"]})

    def ver(self, mundo="world"):
        return self.S.ver_datapacks({"nombre": mundo})["datapacks"]

    def nivel(self, mundo="world"):
        return falso.leer_nivel(motor.casa.ruta(mundo, "level.dat"))["Data"][1]

    def test_agregar_desactivar_activar_y_quitar(self):
        antes = self.nivel()
        r = self.subir()
        self.assertEqual((r["descripcion"], r["otra_version"], r["huella"]), ("Más cofres", False, hashlib.sha256(BUENO).hexdigest()))
        self.assertEqual(self.agregar()[0], 0)
        self.assertEqual([(d["archivo"], d["nombre"], d["activo"], d["descripcion"], d["otra_version"], d["roto"]) for d in self.ver()], [("M_s_cofres.zip", "M_s_cofres", True, "Más cofres", False, False)])
        self.assertFalse(os.path.exists(os.path.join(motor.casa.nova, "datapack.zip")))
        self.assertEqual(self.nivel(), antes)            # uno nuevo lo activa Minecraft: no hace falta tocar nada
        cambiar = lambda activo: self.S.accion({"tipo": "datapack_estado", "mundo": "world", "archivo": "M_s_cofres.zip", "activo": activo})
        self.assertEqual(cambiar(False)[0], 0)
        self.assertFalse(self.ver()[0]["activo"])
        self.assertEqual({k: v for k, v in self.nivel().items() if k != "DataPacks"}, antes)
        self.assertEqual(cambiar(True)[0], 0)
        self.assertTrue(self.ver()[0]["activo"])
        self.assertEqual(self.nivel()["DataPacks"], (10, {"Enabled": (9, [(8, "file/M_s_cofres.zip")]), "Disabled": (9, [])}))
        self.assertEqual(self.S.accion({"tipo": "datapack_quitar", "mundo": "world", "archivo": "M_s_cofres.zip"}), (0, "Datapack quitado."))
        self.assertEqual((self.ver(), os.listdir(motor.casa.ruta("world", "datapacks"))), ([], []))
        self.assertEqual(self.nivel()["DataPacks"][1]["Enabled"], (9, []))

    def test_cada_mundo_tiene_los_suyos(self):
        motor.crear_mundo("creativo")
        self.agregar(mundo="creativo")
        self.assertEqual((len(self.ver("creativo")), self.ver("world")), (1, []))

    def test_el_que_viene_en_una_carpeta_se_saca_de_ahi(self):
        self.agregar("x.zip", datos=zip_de({"Mi pack/pack.mcmeta": META, "Mi pack/data/a/x.json": "{}", "otro.txt": "x"}))
        with zipfile.ZipFile(motor.casa.ruta("world", "datapacks", "x.zip")) as z:
            self.assertEqual(sorted(z.namelist()), ["data/a/x.json", "pack.mcmeta"])

    def test_uno_malo_no_deja_nada(self):
        with self.assertRaises(ValueError):
            self.subir(b"no es un zip")
        self.assertFalse(os.path.exists(os.path.join(self.S.DATOS, "datapack.zip")))
        with self.assertRaisesRegex(ValueError, "Elige otra vez"):
            self.S.accion({"tipo": "datapack_agregar", "mundo": "world", "archivo": "a.zip", "huella": "0" * 64})
        for largo in (0, datapack.MAX_ZIP + 1):
            with self.assertRaises(ValueError):
                self.S.recibir_datapack(io.BytesIO(b""), largo)

    def test_dos_con_el_mismo_nombre_no(self):
        self.agregar("a.zip")
        with self.assertRaisesRegex(RuntimeError, "ya tiene un datapack con ese nombre"):
            self.agregar("A.zip")

    def test_de_otra_version_se_avisa_pero_deja(self):
        viejo = zip_de({"pack.mcmeta": {"pack": {"pack_format": 4, "description": [{"text": "§aVie"}, "jo"]}}, **DATOS})
        r = self.subir(viejo)
        self.assertEqual((r["otra_version"], r["version"], r["descripcion"]), (True, "1.21.1", "Viejo"))
        self.agregar("viejo.zip", datos=viejo)
        self.assertTrue(self.ver()[0]["otra_version"])

    def test_no_se_toca_nada_de_fuera(self):
        for archivo in ("../level.dat", "..", "a/b.zip", "a\\b.zip", "", None, "x\n.zip"):
            for tipo in ("datapack_quitar", "datapack_estado"):
                with self.subTest(archivo=archivo, tipo=tipo), self.assertRaises(ValueError):
                    self.S.accion({"tipo": tipo, "mundo": "world", "archivo": archivo, "activo": False})
        with self.assertRaisesRegex(RuntimeError, "lo trae el servidor"):
            self.S.accion({"tipo": "datapack_quitar", "mundo": "world", "archivo": "vanilla"})
        for mundo in ("../world", "", None, "no-existe"):
            with self.subTest(mundo=mundo), self.assertRaises((ValueError, RuntimeError)):
                self.S.ver_datapacks({"nombre": mundo})
        self.assertTrue(os.path.exists(motor.casa.ruta("world", "level.dat")))

    def test_un_mundo_danado_o_una_version_vieja_se_dice(self):
        motor.casa.escribir(".novamc-version", "1.12.2")
        self.assertFalse(self.S.ver_datapacks({"nombre": "world"})["hay"])
        motor.casa.escribir(".novamc-version", "1.21.1")
        with open(motor.casa.ruta("world", "level.dat"), "wb") as f:
            f.write(b"roto")
        with self.assertRaisesRegex(RuntimeError, "No se pudo leer ese mundo"):
            self.ver()

    def test_un_mundo_hecho_para_colgarlo(self):
        mucho = struct.pack(">i", 2**31 - 1)
        for valor in (b"\x09\0\1a\1" + mucho, b"\x09\0\1a\x09" + mucho, b"\x07\0\1a" + struct.pack(">i", -9), b"\x09\0\1a\x09\0\0\0\1" * 3000, b"\x0a\0\1a" * 3000, b"\x08\0\1a\xff\xff"):
            with self.subTest(valor[:9]), self.assertRaisesRegex(ValueError, "No se pudo leer ese mundo"):
                with open(motor.casa.ruta("world", "level.dat"), "wb") as f:
                    f.write(gzip.compress(b"\x0a\0\0\x0a\0\4Data" + valor))
                datapack._abrir_nivel(motor.casa.ruta("world"))


@unittest.skipUnless(motor.WINDOWS, "BlockHost maneja el proceso de Java directamente solo en Windows")
class Prendido(motor.Motor):
    def setUp(self):
        super().setUp()
        self.prender()

    def pide(self, tipo, **datos):
        return self.S.accion({"tipo": "datapack_" + tipo, "mundo": "world", "archivo": "a.zip", **datos})

    def poner(self, archivo="a.zip"):
        huella = self.S.recibir_datapack(io.BytesIO(BUENO), len(BUENO))["huella"]
        return self.pide("agregar", archivo=archivo, huella=huella)

    def activos(self):
        return [d["archivo"] for d in self.S.ver_datapacks({"nombre": "world"})["datapacks"] if d["activo"]]

    def test_lo_hace_minecraft_y_sigue_igual_al_reiniciar(self):
        self.assertEqual(self.poner(), (0, "Datapack agregado y activo."))
        self.assertIn("file/a.zip (world)", self.S._rcon("datapack list enabled"))
        self.assertEqual(self.S.ver_datapacks({"nombre": "world"})["de_fabrica"], ["vanilla"])
        self.assertEqual(self.pide("estado", activo=False), (0, "Datapack desactivado."))
        self.assertEqual(self.activos(), [])
        self.S.accion({"tipo": "servicio", "nombre": "minecraft", "accion": "restart"})
        self.S.servidor_arranca(20)
        motor.casa.esperar(lambda: "RCON running" in motor.casa.leer("logs", "latest.log"))
        self.assertEqual(self.activos(), [])
        self.assertEqual(self.pide("estado", activo=True), (0, "Datapack activado."))
        self.assertEqual(self.pide("quitar"), (0, "Datapack quitado."))
        self.assertEqual(os.listdir(motor.casa.ruta("world", "datapacks")), [])
        self.assertNotIn("a.zip", self.S._rcon("datapack list enabled"))

    def test_uno_que_minecraft_no_acepta_se_dice(self):
        with mock.patch.dict(os.environ, {"BLOCKHOST_PRUEBA_ESPERA_DATAPACK": "1"}):
            self.assertIn("no lo quiso activar", self.poner("necesita-algo.zip")[1])
        self.assertEqual(self.activos(), [])

    def test_prendiendo_no_se_toca_nada(self):
        with open(motor.casa.ruta("server.properties"), encoding="utf-8") as f:
            props = f.read()
        self.addCleanup(motor.casa.escribir, "server.properties", props)
        motor.casa.escribir("server.properties", props.replace("rcon.port=", "rcon.port=1"))          # la consola no contesta, pero el mundo esta abierto
        self.assertTrue(self.S.ver_datapacks({"nombre": "world"}).get("prendiendo"))
        with self.assertRaisesRegex(RuntimeError, "todavía no contesta"):
            self.poner()
        self.assertFalse(os.path.isdir(motor.casa.ruta("world", "datapacks")))


for _n in [n for n in dir(motor.Motor) if n.startswith("test_")]:          # las del motor ya corren en prueba_motor
    setattr(Prendido, _n, None)


class Subir(unittest.TestCase):
    """El .zip llega tambien cuando se maneja el servidor desde otra PC con codigo."""
    def pedir(self, sesion, largo=None, ruta="/api/datapacks/archivo"):
        from pruebas.programa import S
        m = S.Manejador.__new__(S.Manejador)
        m.path, m.command, m.rfile, m.close_connection = ruta, "POST", io.BytesIO(BUENO), False
        m.headers = {"Content-Type": "application/octet-stream", "Content-Length": str(len(BUENO) if largo is None else largo)}
        dicho = []
        m._api_ok, m._con_pin = lambda: True, lambda r: False
        m._json = lambda d, codigo=200: dicho.append((codigo, d))
        m._cabeceras = lambda codigo, *a: dicho.append((codigo, None))
        m.wfile = io.BytesIO()
        with mock.patch.object(S, "SESION", sesion):
            m.do_POST()
        return dicho[0], m.wfile.getvalue()

    def test_a_una_pc_con_codigo_se_le_manda(self):
        sesion = mock.Mock(modo="agente", _pw="")
        sesion.pedir.return_value = (200, "application/json", b'{"ok": true}')
        self.assertEqual(self.pedir(sesion), ((200, None), b'{"ok": true}'))
        (metodo, ruta, cuerpo), mas = sesion.pedir.call_args
        self.assertEqual((metodo, ruta, cuerpo, mas["contenido"]), ("POST", "/api/datapacks/archivo", BUENO, "application/octet-stream"))
        self.assertEqual(self.pedir(sesion, datapack.MAX_ZIP + 1)[0][0], 413)
        self.assertEqual(self.pedir(sesion, ruta="/api/traer/archivo")[0][0], 400)          # un servidor entero no va por la red
        self.assertEqual(sesion.pedir.call_count, 1)

    def test_solo_el_dueno_los_cambia(self):
        import permisos
        for tipo in ("datapack_agregar", "datapack_estado", "datapack_quitar"):
            self.assertFalse(permisos.puede("ayudante", "/api/accion", tipo))
            self.assertIn(tipo, permisos.FRASES)
        self.assertFalse(permisos.puede("ayudante", "/api/datapacks/archivo"))
        self.assertTrue(permisos.puede("mirar", "/api/datapacks"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
