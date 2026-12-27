"""Los respaldos: uno danado se detecta, restaurar deja el mundo identico y la copia llega a la segunda carpeta.

Todo con una carpeta personal temporal; la consola de Minecraft es de mentira.
"""
import contextlib
import datetime
import gzip
import hashlib
import importlib.util
import io
import json
import os
import random
import shutil
import sys
import tarfile
import tempfile
import time
import types
import unittest
from unittest import mock

MINIPC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, MINIPC)
import raiz_agente  # noqa: E402
import respaldo_diario  # noqa: E402
import winsrv  # noqa: E402

TAR = next((t for t in (r"C:\Program Files\Git\usr\bin\tar.exe", "/usr/bin/tar", "/bin/tar") if os.path.exists(t)), None)
VIEJOS = [f"novamc-2026-01-{d:02d}_0400.tar.gz" for d in range(1, 6)]


def foto(carpeta):
    r = {}
    for raiz, subcarpetas, archivos in os.walk(carpeta):
        for n in subcarpetas:
            r[os.path.relpath(os.path.join(raiz, n), carpeta)] = "carpeta"
        for n in archivos:
            with open(os.path.join(raiz, n), "rb") as f:
                r[os.path.relpath(os.path.join(raiz, n), carpeta)] = hashlib.sha256(f.read()).hexdigest()
    return r


class Consola:
    """RCON de mentira. `se_cae`: el servidor se apaga justo al empezar a copiar esas veces."""

    def __init__(self, se_cae=0):
        self.ordenes, self.se_cae, self.viva = [], se_cae, True

    def cmd(self, texto, espera=10):
        if not self.viva:
            raise ConnectionError("la consola cerró la conexión")
        self.ordenes.append(texto)
        if texto.startswith("save-all") and self.se_cae:
            self.se_cae, self.viva = self.se_cae - 1, False
        return ""

    def cerrar(self):
        pass


class ConCasa(unittest.TestCase):
    def setUp(self):
        self.casa = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.srv, self.respaldos = os.path.join(self.casa, "minecraft-server"), os.path.join(self.casa, "respaldos")
        entorno = mock.patch.dict(os.environ, {"HOME": self.casa, "USERPROFILE": self.casa, "OneDrive": ""})
        entorno.start()
        self.addCleanup(entorno.stop)
        os.environ.pop("NOVAMC_DIR", None)
        spec = importlib.util.spec_from_file_location("respaldo_de_prueba", os.path.join(MINIPC, "respaldo.py"))
        self.R = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.R)
        self.assertTrue(self.R.DESTINO.startswith(self.casa))
        self.R.ESPERA_GUARDADO_S = self.R.PAUSA_MOVER_S = 0
        for n in ("_discos_windows", "_discos_linux"):          # sin mirar los discos de verdad
            quieto = mock.patch.object(self.R.lugares, n, lambda: [])
            quieto.start()
            self.addCleanup(quieto.stop)
        self.escribir("server.properties", b"level-name=Mi mundo\nmotd=Hola\n")
        self.escribir("Mi mundo/level.dat", gzip.compress(b"datos del mundo"))
        self.escribir("Mi mundo/region/r.0.0.mca", random.Random(1).randbytes(300_000))
        self.escribir("Mi mundo/region/vacio.mca", b"")
        self.escribir("Mi mundo/datapacks/ñandú/pack.mcmeta", "¡Hola!".encode())
        os.makedirs(os.path.join(self.srv, "Mi mundo", "playerdata"))
        self.escribir("mods/lithium.jar", b"PK")
        self.escribir("logs/latest.log", b"no se respalda")

    def escribir(self, ruta, datos):
        ruta = os.path.join(self.srv, ruta)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "wb") as f:
            f.write(datos)

    def correr(self, funcion, *args):
        """-> (codigo, lo que imprimio)"""
        salida, codigo = io.StringIO(), 0
        with contextlib.redirect_stdout(salida):
            try:
                funcion(*args)
            except SystemExit as e:
                codigo = e.code
        return codigo, salida.getvalue()

    def respaldar(self, consola=None, bien=True):
        with mock.patch.object(self.R, "conectar_rcon", lambda avisar=True: consola if consola and consola.viva else None):
            codigo, salida = self.correr(self.R.main)
        self.assertEqual(codigo == 0, bien, salida)
        return salida

    def lista(self):
        return json.loads(self.correr(self.R.lista)[1])

    def nombres(self, carpeta=None):
        return sorted(os.listdir(carpeta or self.respaldos))

    def poner_viejos(self, cuantos=5, carpeta=None, bueno=True):
        carpeta = carpeta or self.respaldos
        os.makedirs(carpeta, exist_ok=True)
        for n in VIEJOS[:cuantos]:
            with tarfile.open(os.path.join(carpeta, n), "w:gz") as t:
                t.add(os.path.join(self.srv, "Mi mundo"), "minecraft-server/Mi mundo")
            if not bueno:
                self.danar(os.path.join(carpeta, n))

    @staticmethod
    def danar(ruta):
        with open(ruta, "r+b") as f:
            f.seek(os.path.getsize(ruta) // 2)
            trozo = f.read(50)
            f.seek(-len(trozo), 1)
            f.write(bytes(b ^ 0xFF for b in trozo))

    def opciones(self, **cambios):
        return self.correr(self.R.guardar_opciones, json.dumps(cambios))


class PruebaRespaldo(ConCasa):
    def test_uno_danado_se_detecta(self):
        self.respaldar()
        nombre = self.nombres()[0]
        ruta = os.path.join(self.respaldos, nombre)
        self.assertEqual((self.R.revisar(ruta, "Mi mundo"), self.lista()["respaldos"][0]["bien"]), ("", True))
        with open(ruta, "rb") as f:
            bueno = f.read()
        for caso, datos in (("cortado", bueno[:len(bueno) // 2]), ("sin el final", bueno[:-8]), ("vacio", b""), ("otra cosa", b"hola" * 100)):
            with self.subTest(caso=caso):
                with open(ruta, "wb") as f:
                    f.write(datos)
                self.assertNotEqual(self.R.revisar(ruta), "")
        with open(ruta, "wb") as f:
            f.write(bueno)
        self.danar(ruta)
        self.assertIn(self.lista()["respaldos"][0]["bien"], (True, None))          # la lista no lee gigas; revisar si
        codigo, texto = self.correr(self.R.revisar_uno, nombre)
        self.assertEqual((codigo, self.lista()["respaldos"][0]["bien"]), (1, False))
        self.assertIn("está dañado", texto)

    def test_uno_que_sale_mal_no_cuenta_y_no_borra_los_buenos(self):
        self.poner_viejos()
        self.opciones(conservar=1)
        comprimir = "_comprimir_windows" if self.R.WINDOWS else "_comprimir_linux"
        original = getattr(self.R, comprimir)

        def cortado(ruta):
            original(ruta)
            self.danar(ruta)

        def sin_mundo(ruta):
            with tarfile.open(ruta, "w:gz") as t:
                t.add(os.path.join(self.srv, "mods"), "minecraft-server/mods")

        def lleno(ruta):
            raise OSError(28, "No space left on device")
        for falla in (cortado, sin_mundo, lleno):
            with self.subTest(falla=falla.__name__), mock.patch.object(self.R, comprimir, falla):
                self.respaldar(bien=False)
                self.assertEqual(self.nombres(), VIEJOS)
                self.assertFalse(self.lista()["ultimo"]["bien"])
                self.assertTrue(self.lista()["ultimo"]["error"])
        self.respaldar()
        self.assertTrue(self.lista()["ultimo"]["bien"])
        self.assertEqual(len(self.nombres()), 1)

    def test_sin_level_dat_no_hay_respaldo_que_desplace_a_los_buenos(self):
        self.poner_viejos()
        self.opciones(conservar=1)
        os.remove(os.path.join(self.srv, "Mi mundo", "level.dat"))
        self.assertIn("Falta el mundo Mi mundo", self.respaldar(bien=False))
        self.assertEqual(self.nombres(), VIEJOS)
        shutil.rmtree(os.path.join(self.srv, "Mi mundo"))          # la carpeta entera tampoco
        self.respaldar(bien=False)
        self.assertEqual(self.nombres(), VIEJOS)
        for n in VIEJOS:
            os.remove(os.path.join(self.respaldos, n))
        self.respaldar()          # un servidor que todavia no se prende no tiene mundo: se respalda igual

    @unittest.skipUnless(os.name == "nt", "en Linux lo hace tar")
    def test_un_archivo_que_no_se_puede_leer(self):
        original = self.R._abrir

        def abrir(ruta):
            if ruta.endswith(no_se_lee):
                raise PermissionError("en uso")
            return original(ruta)
        with mock.patch.object(self.R, "_abrir", abrir):
            no_se_lee = ".mca"
            self.assertRegex(self.respaldar(bien=False), r"No se pudo leer .*r\.0\.0\.mca")          # a un mundo no le puede faltar nada
            no_se_lee = "lithium.jar"
            self.assertIn("No se pudo copiar mods", self.respaldar())

    def test_restaurar_deja_el_mundo_identico(self):
        antes = foto(os.path.join(self.srv, "Mi mundo"))
        self.respaldar()
        nombre = self.nombres()[0]
        for modo in ("windows", "agente") if os.name == "nt" else ("agente",):
            with self.subTest(modo=modo):
                self.escribir("Mi mundo/region/r.0.0.mca", b"explotado")
                self.escribir("Mi mundo/region/nuevo.mca", b"nuevo")
                os.remove(os.path.join(self.srv, "Mi mundo", "level.dat"))
                if modo == "agente":
                    raiz_agente.restaurar_como_usuario(os.path.join(self.respaldos, nombre), self.casa, os.lstat(self.srv).st_uid, fecha="F", salida=lambda t: None)
                else:
                    falso = types.SimpleNamespace(_props=lambda: {"level-name": "Mi mundo"}, proceso=lambda: None, detener=lambda: True, prender=self.fail)
                    with mock.patch.dict(sys.modules, winsrv=falso):
                        self.assertEqual(self.correr(self.R.restaurar_windows, nombre)[0], 0)
                self.assertEqual(foto(os.path.join(self.srv, "Mi mundo")), antes)
        apartado = next(n for n in os.listdir(self.srv) if "-antes-de-restaurar-" in n)
        self.assertIn(os.path.join("region", "nuevo.mca"), foto(os.path.join(self.srv, apartado)))

    def restaurar_win(self, nombre, estaba=False):
        falso = types.SimpleNamespace(_props=lambda: {"level-name": "Mi mundo"}, proceso=lambda: estaba, detener=lambda: True, prender=lambda: None)
        with mock.patch.dict(sys.modules, winsrv=falso):
            return self.correr(self.R.restaurar_windows, nombre)

    def test_restaurar_con_un_respaldo_en_curso_no_toca_nada(self):
        self.respaldar()
        self.escribir("Mi mundo/level.dat", b"de ahora")
        with self.R._uno_a_la_vez():
            codigo, salida = self.restaurar_win(self.nombres()[0])
        self.assertEqual(codigo, 1)
        self.assertIn("Ya se está haciendo un respaldo", salida)
        with open(os.path.join(self.srv, "Mi mundo", "level.dat"), "rb") as f:
            self.assertEqual(f.read(), b"de ahora")

    def test_restaurar_sin_espacio_no_toca_nada(self):
        self.respaldar()
        self.escribir("Mi mundo/level.dat", b"de ahora")
        libre = types.SimpleNamespace(free=self.R.MARGEN_DISCO + 1000, total=1, used=1)
        with mock.patch.object(self.R.shutil, "disk_usage", return_value=libre):
            codigo, salida = self.restaurar_win(self.nombres()[0])
        self.assertEqual(codigo, 1)
        self.assertIn("No hay espacio en la PC del servidor para abrir ese respaldo. No se cambió nada.", salida)
        with open(os.path.join(self.srv, "Mi mundo", "level.dat"), "rb") as f:
            self.assertEqual(f.read(), b"de ahora")
        self.assertEqual([n for n in os.listdir(self.casa) if "restaurando" in n], [])

    def test_las_copias_de_antes_de_restaurar_no_van_en_el_respaldo_y_las_viejas_se_quitan(self):
        self.escribir("Mi mundo_nether/level.dat", b"nether del respaldo")
        self.escribir("Mi mundo-antes-de-restaurar-20200101-000000/level.dat", b"vieja")
        self.respaldar()
        nombre = self.nombres()[0]
        with tarfile.open(os.path.join(self.respaldos, nombre)) as t:
            nombres = t.getnames()
        self.assertIn("minecraft-server/Mi mundo_nether/level.dat", nombres)
        self.assertFalse([n for n in nombres if "-antes-de-restaurar-" in n], nombres)
        self.assertIn("--exclude=minecraft-server/Mi mundo-antes-de-restaurar-20200101-000000", self.R._orden_tar("x"))
        self.escribir("Mi mundo_nether/level.dat", b"nether de ahora")
        self.escribir("Mi mundo/level.dat", b"de ahora")
        self.assertEqual(self.restaurar_win(nombre)[0], 0)
        with open(os.path.join(self.srv, "Mi mundo_nether", "level.dat"), "rb") as f:          # en Paper el Nether va aparte
            self.assertEqual(f.read(), b"nether del respaldo")
        apartados = sorted(n for n in os.listdir(self.srv) if "-antes-de-restaurar-" in n)
        self.assertEqual([a.split("-antes-")[0] for a in apartados], ["Mi mundo", "Mi mundo_nether"])
        self.assertNotIn("20200101", " ".join(apartados))
        self.escribir("server.properties", f"level-name={apartados[0]}\n".encode())          # si se usa uno de esos, si va
        self.assertNotIn(f"--exclude=minecraft-server/{apartados[0]}", self.R._orden_tar("x"))

    def test_restaurar_el_equivocado_y_luego_otro_no_pierde_el_mundo_de_verdad(self):
        self.respaldar()
        nombre = self.nombres()[0]
        self.escribir("Mi mundo/level.dat", b"el de verdad")
        for n in range(3):
            with mock.patch.object(self.R, "datetime", mock.Mock(now=lambda n=n: datetime.datetime.now() + datetime.timedelta(seconds=n))):
                self.assertEqual(self.restaurar_win(nombre)[0], 0)
        guardados = sorted(n for n in os.listdir(self.srv) if "-antes-de-restaurar-" in n)
        self.assertEqual(len(guardados), 3)
        with open(os.path.join(self.srv, guardados[0], "level.dat"), "rb") as f:
            self.assertEqual(f.read(), b"el de verdad")

    def prendido_sin_consola(self, props=b"enable-rcon=true\nrcon.password=x\n"):
        self.poner_viejos()
        antes = self.nombres()
        with open(os.path.join(self.srv, "server.properties"), "ab") as f:
            f.write(b"\n" + props)
        with mock.patch.object(self.R, "_prendido", lambda: True), mock.patch.multiple(self.R, ESPERA_CONSOLA_S=0.05, OTRA_CONSOLA_S=0.01):
            self.respaldar(bien=False)
        self.assertEqual(self.nombres(), antes)          # ni uno dudoso, ni se borro uno bueno por el
        return self.lista()["ultimo"]["error"]

    def test_prendido_pero_sin_contestar_no_hace_uno_que_puede_salir_roto(self):
        self.assertIn("está prendido pero no contesta", self.prendido_sin_consola())

    def test_prendido_y_con_la_consola_apagada_dice_que_hacer(self):
        self.assertIn("Apaga el servidor", self.prendido_sin_consola(b"enable-rcon=false\n"))

    def test_si_esta_arrancando_espera_a_que_conteste(self):
        consola, veces = Consola(), []

        def conectar(avisar=True):
            veces.append(avisar)
            return consola if len(veces) > 2 else None
        self.escribir("server.properties", b"level-name=Mi mundo\nenable-rcon=true\nrcon.password=x\n")
        with mock.patch.object(self.R, "_prendido", lambda: True), mock.patch.object(self.R, "conectar_rcon", conectar), mock.patch.object(self.R, "OTRA_CONSOLA_S", 0):
            self.assertEqual(self.correr(self.R.main)[0], 0)
        self.assertEqual(veces[:3], [True, False, False])          # se queja una sola vez
        self.assertIn("save-off", consola.ordenes)

    def test_con_el_disco_lleno_queda_anotado_que_fallo(self):
        """El .parcial llena el disco: se quita antes de anotar, o la pantalla seguiria diciendo que el ultimo salio bien."""
        hay, anotar = [], self.R._anotar

        def comprimir(parcial):
            with open(parcial, "wb") as f:
                f.write(b"x")
            raise OSError(28, "No space left on device")

        def mirar(**d):
            hay.append([n for n in self.nombres() if n.endswith(".parcial")])
            return anotar(**d)
        with mock.patch.object(self.R, "_comprimir_windows" if self.R.WINDOWS else "_comprimir_linux", comprimir), mock.patch.object(self.R, "_anotar", mirar):
            self.respaldar(bien=False)
        self.assertEqual(hay, [[]])
        self.assertFalse(self.lista()["ultimo"]["bien"])

    def cuenta(self, salida):
        """[(paso, pct)] de las lineas de avance, en orden."""
        return [(d["paso"], d.get("pct")) for d in (json.loads(x.split(" ", 1)[1]) for x in salida.splitlines() if x.startswith("@@AVANCE "))]

    def test_respaldar_y_restaurar_cuentan_lo_que_llevan_de_verdad(self):
        for i in range(20):
            self.escribir(f"Mi mundo/region/r.{i}.1.mca", random.Random(i).randbytes(400_000))
        otra = os.path.join(self.casa, "usb")
        os.makedirs(otra)
        self.R.guardar_opciones(json.dumps({"carpeta": otra}))
        self.assertEqual(self.cuenta(self.respaldar()), [])          # el diario no llena el registro
        os.remove(os.path.join(self.respaldos, self.nombres()[0]))
        self.R.avance.ACTIVO[0] = True
        self.addCleanup(self.R.avance.ACTIVO.__setitem__, 0, False)
        salida = self.respaldar(Consola())
        self.assertIn('"pasos": ["guardar", "copiar", "comprobar", "segunda"]', salida)
        cuenta = self.cuenta(salida)
        self.assertEqual(list(dict.fromkeys(p for p, _ in cuenta)), ["guardar", "copiar", "comprobar", "segunda"])
        for paso in ("copiar", "comprobar", "segunda"):
            pct = [n for p, n in cuenta if p == paso]
            self.assertEqual((pct[0], pct[-1], pct), (0, 100, sorted(set(pct))), paso)
            self.assertGreater(len(pct), 6, paso)
        falso = types.SimpleNamespace(_props=lambda: {"level-name": "Mi mundo"}, proceso=lambda: 1, detener=lambda: True, prender=lambda: None)
        with mock.patch.dict(sys.modules, winsrv=falso):
            cuenta = self.cuenta(self.correr(self.R.restaurar_windows, self.nombres()[0])[1])
        self.assertEqual(list(dict.fromkeys(p for p, _ in cuenta)), ["sacar", "apagar", "cambiar", "prender"])
        pct = [n for p, n in cuenta if p == "sacar"]
        self.assertEqual((pct[0], pct[-1] >= 99, pct), (0, True, sorted(set(pct))))
        self.assertGreater(len(pct), 6)

    @unittest.skipUnless(TAR, "sin tar de GNU")
    def test_en_linux_tar_dice_por_donde_va(self):
        for i in range(12):
            self.escribir(f"Mi mundo/region/r.{i}.1.mca", random.Random(i).randbytes(1_000_000))
        self.escribir("logs/viejo.log", bytes(3_000_000))          # no se copia: tampoco cuenta en el total
        self.R.avance.ACTIVO[0] = True
        self.addCleanup(self.R.avance.ACTIVO.__setitem__, 0, False)
        orden, archivo = self.R._orden_tar, os.path.join(self.casa, "r.tar.gz")

        def con_git(a):          # el mismo tar, sin nice ni ionice; en Windows el que trae Git
            partes = [x.replace("\\", "/") for x in orden(a)[5:]]
            return [TAR, *(["--force-local"] if os.name == "nt" else []), *partes[1:]]
        with mock.patch.object(self.R, "_orden_tar", con_git), mock.patch.dict(os.environ, PATH=os.path.dirname(TAR) + os.pathsep + os.environ["PATH"]):
            codigo, salida = self.correr(self.R._comprimir_linux, archivo)
        self.R.avance.ACTIVO[0] = False
        self.assertEqual((codigo, self.R.revisar(archivo, "Mi mundo")), (0, ""), salida)
        pct = [n for p, n in self.cuenta(salida) if p == "copiar"]
        self.assertEqual((pct[0], pct), (0, sorted(set(pct))))
        self.assertTrue(len(pct) > 6 and 85 <= pct[-1] <= 100, pct)

    def test_nunca_se_borra_el_ultimo_bueno(self):
        self.poner_viejos()
        self.opciones(conservar=2)
        self.respaldar()
        nuevo = self.nombres()[-1]
        self.assertEqual(self.nombres(), [VIEJOS[-1], nuevo])
        self.danar(os.path.join(self.respaldos, VIEJOS[-1]))
        codigo, texto = self.correr(self.R.borrar, nuevo)
        self.assertEqual((codigo, self.nombres()), (1, [VIEJOS[-1], nuevo]))
        self.assertIn("último respaldo bueno", texto)
        self.assertEqual(self.correr(self.R.borrar, VIEJOS[-1])[0], 0)          # el danado si
        self.assertEqual(self.correr(self.R.borrar, nuevo)[0], 1)
        self.poner_viejos(1)
        self.assertEqual(self.correr(self.R.borrar, nuevo)[0], 0)

    def test_con_el_reloj_atrasado_el_nuevo_no_se_borra(self):
        self.poner_viejos()
        self.opciones(conservar=2)
        with mock.patch.object(self.R, "datetime") as d:
            d.now.return_value.__format__ = lambda s, f: "2000-01-01_0000" if "%H%M" in f and "_" in f else "hora"
            self.respaldar()
        self.assertEqual(self.nombres(), ["novamc-2000-01-01_0000.tar.gz", VIEJOS[-1]])

    def test_los_danados_no_ocupan_el_lugar_de_uno_bueno(self):
        self.poner_viejos()
        self.opciones(conservar=3)
        for n in VIEJOS[-2:]:
            self.danar(os.path.join(self.respaldos, n))
            self.correr(self.R.revisar_uno, n)
        self.respaldar()
        self.assertEqual(self.nombres()[:2], VIEJOS[1:3])

    def test_sin_espacio_se_dice_y_no_se_empieza(self):
        self.poner_viejos(1)
        with mock.patch.object(self.R.shutil, "disk_usage", return_value=types.SimpleNamespace(free=1000)):
            self.assertIn("No hay espacio para otro respaldo", self.respaldar(bien=False))
        self.assertEqual(self.nombres(), VIEJOS[:1])

    def test_si_no_se_lee_cuales_estan_fijados_no_se_borra_ninguno(self):
        self.poner_viejos()
        self.opciones(conservar=1)
        self.correr(self.R._fijar, VIEJOS[0], True)
        estado = os.path.join(self.casa, "BlockHost", "respaldos.json")
        abrir = open

        def bloqueado(ruta, *a, **k):
            if os.path.abspath(str(ruta)) == estado:
                raise PermissionError(13, "lo tiene un antivirus")
            return abrir(ruta, *a, **k)
        for caso in ("dañado", "bloqueado"):
            with self.subTest(caso=caso):
                if caso == "dañado":
                    with open(estado, "rb") as f:
                        bien = f.read()
                    with open(estado, "wb") as f:
                        f.write(bien[:len(bien) // 2])
                with open(estado, "rb") as f:
                    antes = f.read()
                with mock.patch("builtins.open", bloqueado) if caso == "bloqueado" else contextlib.nullcontext():
                    salida = self.respaldar()
                    self.assertEqual(self.correr(self.R._fijar, VIEJOS[1], True)[0], 1)
                self.assertIn("No borré respaldos viejos", salida)
                self.assertEqual([n for n in VIEJOS if n in self.nombres()], VIEJOS)
                with open(estado, "rb") as f:
                    self.assertEqual(f.read(), antes)          # no se escribe encima lo que no se pudo leer
                for n in self.nombres():
                    if n not in VIEJOS:
                        os.remove(os.path.join(self.respaldos, n))
                if caso == "dañado":
                    with open(estado, "wb") as f:
                        f.write(bien)

    def test_el_respaldo_diario_vacia_la_papelera_de_mundos(self):
        vieja, nueva = (os.path.join(self.casa, "BlockHost", "papelera", n) for n in ("1000000000-viejo", f"{int(time.time())}-nuevo"))
        for c in (vieja, nueva):
            os.makedirs(c)
        self.respaldar()
        self.assertEqual((os.path.exists(vieja), os.path.exists(nueva)), (False, True))

    def test_dos_a_la_vez_no(self):
        with self.R._uno_a_la_vez():
            self.assertIn("Ya se está haciendo un respaldo", self.respaldar(bien=False))


class PruebaConsola(ConCasa):
    def test_pausa_el_guardado_y_lo_reanuda_aunque_falle(self):
        consola = Consola()
        self.respaldar(consola)
        self.assertEqual([o for o in consola.ordenes if o.startswith("save")], ["save-off", "save-all flush", "save-on"])
        consola = Consola()
        with mock.patch.object(self.R, "_comprimir_windows" if self.R.WINDOWS else "_comprimir_linux", side_effect=OSError("disco")):
            self.respaldar(consola, bien=False)
        self.assertEqual(consola.ordenes[-2], "save-on")

    def pausado(self):
        return os.path.exists(self.R.PAUSA)

    def con(self, consola, funcion, *args):
        with mock.patch.object(self.R, "conectar_rcon", lambda avisar=True: consola), mock.patch.object(self.R, "_puerto_cerrado", lambda: consola is None):
            return self.correr(funcion, *args)

    def test_si_tarda_en_guardar_no_se_queda_sin_guardar(self):
        """save-all puede tardar mas de lo que se espera: save-off ya se habia hecho."""
        consola = Consola()
        original = consola.cmd

        def lenta(texto, espera=10):
            if texto.startswith("save-all"):
                raise TimeoutError("timed out")
            return original(texto, espera)
        consola.cmd = lenta
        self.respaldar(consola, bien=False)
        self.assertIn("save-on", consola.ordenes)
        self.assertFalse(self.pausado())

    def test_cortado_a_la_fuerza_se_reanuda_despues(self):
        """Lo cierran sin avisar (paso el tiempo, se actualizo BlockDeck): nadie llego a mandar save-on."""
        class Matado(BaseException):
            pass
        consola = Consola()
        with mock.patch.object(self.R, "_comprimir_windows" if self.R.WINDOWS else "_comprimir_linux", side_effect=Matado), \
                mock.patch.object(self.R, "_reanudar_guardado"), self.assertRaises(Matado):
            self.con(consola, self.R.main)
        self.assertTrue(self.pausado())
        with self.R._uno_a_la_vez():          # otro respaldo en marcha: esa pausa es suya
            self.assertEqual(self.con(consola, self.R.reanudar)[1].strip(), "EN_USO")
        self.assertNotIn("save-on", consola.ordenes)
        self.con(consola, self.R.reanudar)
        self.assertEqual((consola.ordenes[-1], self.pausado()), ("save-on", False))

    def test_apagado_no_hay_nada_que_reanudar_y_si_no_contesta_se_insiste(self):
        os.makedirs(self.R.NOVA, exist_ok=True)
        for cerrado, queda in ((True, False), (False, True)):
            with open(self.R.PAUSA, "w"):
                pass
            with mock.patch.object(self.R, "conectar_rcon", lambda avisar=True: None), mock.patch.object(self.R, "_puerto_cerrado", lambda c=cerrado: c):
                self.correr(self.R.reanudar)
            self.assertEqual(self.pausado(), queda)

    def test_el_mundo_quieto_para_duplicarlo(self):
        consola = Consola()
        with mock.patch.object(self.R, "conectar_rcon", lambda avisar=True: consola), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(OSError), self.R.mundo_quieto():
                raise OSError("disco lleno")
            self.assertIn("save-on", consola.ordenes)
            with self.R.mundo_quieto():
                self.assertTrue(self.pausado())
            with self.R._uno_a_la_vez(), self.assertRaisesRegex(RuntimeError, "Ya se está haciendo un respaldo"), self.R.mundo_quieto():
                self.fail("no debia empezar")
            with self.assertRaisesRegex(RuntimeError, "se prendió o se apagó"), self.R.mundo_quieto():
                consola.viva = False
        self.assertEqual([o for o in consola.ordenes if o == "save-off"], ["save-off"] * 3)

    def test_si_el_servidor_se_apaga_a_la_mitad_se_copia_otra_vez(self):
        copias = []
        nombre = "_comprimir_windows" if self.R.WINDOWS else "_comprimir_linux"
        original = getattr(self.R, nombre)
        with mock.patch.object(self.R, nombre, lambda ruta: (copias.append(1), original(ruta))):
            self.respaldar(Consola(se_cae=1))
        self.assertEqual((len(copias), len(self.nombres())), (2, 1))


class PruebaSegundaCarpeta(ConCasa):
    def setUp(self):
        super().setUp()
        self.usb = os.path.join(self.casa, "usb")
        os.makedirs(self.usb)
        self.copias = os.path.join(self.usb, "novamc-respaldos")

    def test_la_copia_llega_y_ahi_tambien_se_conservan_los_ultimos(self):
        self.assertEqual(self.opciones(carpeta=self.usb, conservar=3)[0], 0)
        self.poner_viejos(carpeta=self.copias)
        self.respaldar()
        nuevo = self.nombres()[-1]
        self.assertEqual(self.R.lugares.nombres(self.copias), [*VIEJOS[-2:], nuevo])
        self.assertEqual(self.R.lugares.huella(os.path.join(self.copias, nuevo)), self.R.lugares.huella(os.path.join(self.respaldos, nuevo)))
        self.assertTrue(self.lista()["copia"]["bien"])

    def test_con_el_disco_desconectado_el_respaldo_se_hace_y_se_avisa(self):
        self.opciones(carpeta=self.usb)
        shutil.rmtree(self.copias)          # /mnt/usb sigue ahi, pero vacia: es el disco de siempre
        self.assertIn("Conéctalo o quítalo de la lista", self.respaldar())
        self.assertEqual((os.listdir(self.usb), len(self.nombres())), ([], 1))
        d = self.lista()
        self.assertEqual((d["ultimo"]["bien"], d["copia"]["bien"]), (True, False))
        self.opciones(carpeta="")
        self.assertIsNone(self.lista()["copia"])

    def test_una_copia_que_no_queda_igual_no_reemplaza_a_las_de_antes(self):
        self.opciones(carpeta=self.usb, conservar=1)
        self.poner_viejos(carpeta=self.copias)
        with mock.patch.object(self.R.lugares, "huella", side_effect=["a", "b"]):
            self.assertIn("La copia no quedó igual", self.respaldar())
        self.assertEqual(self.R.lugares.nombres(self.copias), VIEJOS)

    def test_opciones_validas(self):
        config = os.path.join(self.casa, "BlockHost", "config.json")
        self.assertEqual(self.opciones(conservar=10)[0], 0)
        with open(config, "w", encoding="utf-8") as f:
            json.dump({"dormir": 1, "respaldos": {"conservar": 10}}, f)
        for malo in ({"conservar": 0}, {"conservar": 61}, {"conservar": "7"}, {"conservar": True}, {"otra": 1}, {}, {"carpeta": "usb"}, {"carpeta": 5},
                     {"carpeta": os.path.join(self.casa, "no-esta")}, {"carpeta": self.srv}, {"carpeta": self.casa + "/respaldos/../minecraft-server/Mi mundo"}):
            with self.subTest(malo=malo):
                codigo, texto = self.opciones(**malo)
                self.assertEqual(codigo, 1)
                self.assertTrue(texto.strip())
        self.assertEqual(self.correr(self.R.guardar_opciones, "no es json")[0], 1)
        self.opciones(carpeta=self.usb)
        with open(config, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual((d["dormir"], [x["ruta"] for x in d["respaldos"]["lugares"]]), (1, [self.usb]))
        self.assertEqual({k: self.lista()["opciones"][k] for k in ("conservar", "carpeta")}, {"conservar": 10, "carpeta": self.usb})

    def test_cambiar_a_una_carpeta_que_no_sirve_deja_la_de_antes(self):
        self.assertEqual(self.opciones(carpeta=self.usb)[0], 0)
        self.assertEqual(self.opciones(carpeta=os.path.join(self.casa, "no-esta"))[0], 1)
        self.assertEqual([x["ruta"] for x in self.lista()["lugares"]], [self.usb])

    def test_config_se_escribe_en_su_turno(self):
        turnos, original = [], self.R.lugares.turno

        @contextlib.contextmanager
        def anotado(ruta, espera=10):
            turnos.append(os.path.basename(ruta))
            with original(ruta, espera):
                yield
        with mock.patch.object(self.R.lugares, "turno", anotado):
            self.opciones(conservar=4)
        self.assertIn("config.json", turnos)

    def test_ofrece_las_carpetas_de_la_nube(self):
        os.makedirs(os.path.join(self.casa, "Dropbox"))
        self.assertEqual(self.lista()["opciones"]["lugares"], [{"ruta": os.path.join(self.casa, "Dropbox"), "tipo": "nube", "nombre": "Dropbox"}])


class PruebaDiario(unittest.TestCase):
    def test_linux_programa_la_hora_que_se_elige(self):
        with tempfile.TemporaryDirectory() as systemd:
            ordenes = []

            def systemctl(*a):
                ordenes.append(a)
                quieto = os.path.join(systemd, "timers.target.wants")
                if a[0] == "enable":
                    os.makedirs(quieto, exist_ok=True)
                    open(os.path.join(quieto, a[1]), "w").close()
                return 0
            self.assertEqual(respaldo_diario.estado(systemd), {"respaldo_diario": False, "hora_respaldo": "04:00"})
            self.assertFalse(respaldo_diario.programado(systemd))
            self.assertEqual(respaldo_diario.poner("ana", "/home/ana", "21:30", systemd, systemctl), "")
            self.assertEqual(respaldo_diario.estado(systemd), {"respaldo_diario": True, "hora_respaldo": "21:30"})
            self.assertEqual([o[0] for o in ordenes], ["daemon-reload", "enable", "restart"])
            with open(os.path.join(systemd, respaldo_diario.unidades()[0]), encoding="utf-8") as f:
                servicio = f.read()
            self.assertIn("\nUser=ana\nExecStart=/usr/bin/python3 /home/ana/BlockHost/respaldo.py --diario\n", servicio)
            for usuario, casa, hora in (("root", "/root", "04:00"), ("ana", "/home/ana\nUser=root", "04:00"), ("ana", "/home/ana", "4:00"),
                                        ("ana\n", "/home/ana", "04:00"), ("ana", "/home/ana", "04:00\n"), ("ana", "/home/ana", "25:00")):
                self.assertTrue(respaldo_diario.poner(usuario, casa, hora, systemd, systemctl), (usuario, casa, hora))
            self.assertEqual(len(ordenes), 3)
            self.assertTrue(respaldo_diario.poner("ana", "/home/ana", "04:00", systemd, lambda *a: 1))

    def test_windows_si_el_diario_falla_se_prueba_mas_tarde(self):
        opciones = {**winsrv.OPCIONES_DEF, "no_dormir": False, "hora_respaldo": "00:00"}
        termino_bien = mock.Mock(**{"poll.return_value": 0})          # el respaldo corre aparte: el vigilante solo lo lanza y lo revisa
        resultados = [None, termino_bien]
        with tempfile.TemporaryDirectory() as nova, mock.patch.multiple(winsrv, NOVA=nova, _anotar=mock.Mock(), _horarios=lambda: None, _preparar_mundo=lambda: False,
                                                                        cambiando=lambda: False, estado=lambda: {"caido": False, "frenado": False, "activo": False, "instalado": True},
                                 opciones=lambda: opciones, _ultimo_respaldo_dia=lambda: "2000-01-01", _respaldar=lambda: resultados.pop(0)):
            e = winsrv.vigilar_paso({"despierta": False})
            winsrv.vigilar_paso(e)
            self.assertEqual(resultados, [termino_bien])          # todavia no ha pasado una hora
            e = winsrv.vigilar_paso({**e, "otro_intento": 0})
            e = winsrv.vigilar_paso({**e, "otro_intento": 0})
        self.assertEqual(resultados, [])
        self.assertEqual(e["respaldo"], winsrv.time.strftime("%Y-%m-%d"))


if __name__ == "__main__":
    unittest.main()
