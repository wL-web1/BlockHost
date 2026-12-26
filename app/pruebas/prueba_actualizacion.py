"""Actualizar como Modrinth: se baja sola en segundo plano, "Reiniciar para actualizar", o se aplica al abrir."""
import contextlib
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import firma
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pruebas.programa import S as servidor

REL = f"https://github.com/{servidor.REPO}/releases/download/v9.9.9/"
DATOS_PAQUETE = b"paquete de prueba"
SHA = hashlib.sha256(DATOS_PAQUETE).hexdigest()


LLAVE, AJENA = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()


def _firmas(version="9.9.9", sha=SHA, llave=LLAVE, paquete=servidor.ASSET_WINDOWS):
    texto = firma.mensaje(version, {paquete: sha})
    return json.dumps({"mensaje": texto, "firma": base64.b64encode(llave.sign(texto.encode())).decode()}).encode()


def _info(nueva="9.9.9", puede=True):
    return {"actual": servidor.VERSION, "nueva": nueva, "hay": True, "notas": "", "url": "", "puede_instalar": puede, "error": None}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(servidor, "DATOS", self.tmp), mock.patch.object(servidor, "anotar"),
                  mock.patch.object(servidor, "SISTEMA", "windows"),
                  mock.patch.object(firma, "LLAVES", (LLAVE.public_key().public_bytes_raw().hex(),)),
                  mock.patch.dict(servidor._ACT, {"assets": {servidor.ASSET_WINDOWS: REL + servidor.ASSET_WINDOWS,
                                                             firma.ARCHIVO: REL + firma.ARCHIVO}}),
                  mock.patch.dict(servidor._DESC, {"descargando": False, "lista": False, "error": None, "intentado": None})):
            p.start()
            self.addCleanup(p.stop)
        self.carpeta = os.path.join(self.tmp, "actualizacion")

    def _github(self, firmas=None, datos=DATOS_PAQUETE):
        def g(url, binario=False, timeout=20, maximo=None):
            return (firmas or _firmas()) if url.endswith(firma.ARCHIVO) else datos
        pedido = mock.Mock(side_effect=g)
        p = mock.patch.object(servidor, "_bajar_paquete", lambda url: pedido(url))
        p.start()
        self.addCleanup(p.stop)
        return mock.patch.object(servidor, "_github", pedido)

    def _dejar_listo(self, version="9.9.9", datos=DATOS_PAQUETE, sha=None):
        os.makedirs(self.carpeta, exist_ok=True)
        with open(os.path.join(self.carpeta, servidor.ASSET_WINDOWS), "wb") as f:
            f.write(datos)
        with open(os.path.join(self.carpeta, firma.ARCHIVO), "wb") as f:
            f.write(_firmas(version, sha or hashlib.sha256(datos).hexdigest()))
        with open(os.path.join(self.carpeta, "listo.json"), "w", encoding="utf-8") as f:
            json.dump({"version": version, "paquete": servidor.ASSET_WINDOWS, "sha256": sha or hashlib.sha256(datos).hexdigest(),
                       "sistema": "windows"}, f)


class PruebaDescargaEnFondo(Base):
    def test_arranca_sola_una_vez_y_queda_lista(self):
        hilos = []
        with self._github() as g, mock.patch.object(servidor, "ES_VENTANA", [True]):
            self.assertTrue(servidor.descargar_en_fondo(_info(), iniciar=hilos.append))
            self.assertFalse(servidor.descargar_en_fondo(_info(), iniciar=hilos.append))     # ya esta bajando
            self.assertEqual(len(hilos), 1)
            self.assertTrue(servidor._estado_actualizacion()["descargando"])
            hilos[0]()
            self.assertFalse(servidor.descargar_en_fondo(_info(), iniciar=hilos.append))     # ya esta lista
        est = servidor._estado_actualizacion()
        self.assertEqual((est["descargando"], est["lista"], est["error"]), (False, True, None))
        self.assertEqual(servidor._paquete_listo()["version"], "9.9.9")
        self.assertEqual(g.call_count, 2)

    def test_huella_distinta_borra_y_da_error(self):
        with self._github(_firmas(sha="0" * 64)), mock.patch.object(servidor, "ES_VENTANA", [True]):
            servidor.descargar_en_fondo(_info(), iniciar=lambda f: f())
        est = servidor._estado_actualizacion()
        self.assertFalse(est["lista"])
        self.assertTrue(est["error"])
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, servidor.ASSET_WINDOWS)))
        self.assertIsNone(servidor._paquete_listo())

    def test_paquete_cambiado_en_disco_no_cuenta(self):
        self._dejar_listo(sha="1" * 64)
        self.assertIsNone(servidor._paquete_listo())

    def test_sin_permiso_de_escritura_no_descarga(self):
        rel = {"tag_name": "v9.9.9", "body": "", "html_url": "",
               "assets": [{"name": n, "browser_download_url": REL + n} for n in (servidor.ASSET_WINDOWS, firma.ARCHIVO)]}
        with mock.patch.object(servidor.sys, "frozen", True, create=True), mock.patch.object(servidor, "_github", return_value=rel), \
                mock.patch.object(servidor, "_se_puede_escribir", return_value=False):
            info = servidor.buscar_actualizacion(forzar=True)
        self.assertTrue(info["hay"])
        self.assertFalse(info["puede_instalar"])               # queda "Descargar" (abre la pagina)
        hilos = []
        with mock.patch.object(servidor, "ES_VENTANA", [True]):
            self.assertFalse(servidor.descargar_en_fondo(info, iniciar=hilos.append))
        self.assertEqual(hilos, [])

    def test_el_agente_no_descarga_en_fondo(self):
        hilos = []
        with mock.patch.object(servidor, "ES_VENTANA", [False]):
            self.assertFalse(servidor.descargar_en_fondo(_info(), iniciar=hilos.append))
        self.assertEqual(hilos, [])

    def test_otro_proceso_actualizando_no_descarga(self):
        self.assertTrue(servidor._tomar_cerrojo_act())
        with self._github() as g, mock.patch.object(servidor, "ES_VENTANA", [True]):
            servidor.descargar_en_fondo(_info(), iniciar=lambda f: f())
        g.assert_not_called()
        self.assertFalse(servidor._estado_actualizacion()["lista"])


class PruebaCerrojo(Base):
    def _cerrojo_de(self, pid):
        with open(os.path.join(self.tmp, "actualizacion.lock"), "w") as f:
            f.write(str(pid))

    def test_cerrojo_de_proceso_que_ya_no_existe_se_suelta(self):
        # la version vieja aplico la actualizacion y salio con os._exit sin soltar el cerrojo
        self._cerrojo_de(999999)
        with mock.patch("psutil.pid_exists", return_value=False):
            self.assertTrue(servidor._tomar_cerrojo_act())

    def test_cerrojo_de_proceso_vivo_se_respeta(self):
        self._cerrojo_de(999999)
        with mock.patch("psutil.pid_exists", return_value=True):
            self.assertFalse(servidor._tomar_cerrojo_act())

    def test_cerrojo_ilegible_se_respeta_hasta_que_vence(self):
        self._cerrojo_de("basura")
        self.assertFalse(servidor._tomar_cerrojo_act())


class PruebaReiniciar(Base):
    def _zip_listo(self, version="9.9.9"):
        import io
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("BlockDeck/app/BlockDeck.exe", b"exe")
            z.writestr("BlockDeck/app/_internal/x.txt", b"x")
        self._dejar_listo(version, datos=b.getvalue())

    def test_usa_el_paquete_bajado_y_relanza_en_la_seccion(self):
        self._zip_listo()
        with mock.patch.object(servidor, "ES_VENTANA", [True]), \
                mock.patch.object(servidor, "_github", side_effect=AssertionError("no debe bajar otra vez")), \
                mock.patch.object(servidor.subprocess, "Popen") as popen, mock.patch.object(servidor, "_agente_local", return_value=None), \
                mock.patch.object(servidor, "_winsrv"), mock.patch.object(servidor.threading, "Timer") as timer:
            codigo, msg = servidor.accion({"tipo": "reiniciar_actualizacion", "seccion": "contenido/mods"})
        self.assertEqual(codigo, 0)
        popen.assert_called_once()
        timer.return_value.start.assert_called_once()
        with open(os.path.join(self.carpeta, "actualizar.ps1"), encoding="utf-8-sig") as f:
            ps = f.read()
        self.assertIn("'--seccion', 'contenido/mods'", ps)
        self.assertIn("robocopy", ps)

    def test_seccion_rara_se_ignora(self):
        self._zip_listo()
        with mock.patch.object(servidor, "ES_VENTANA", [True]), mock.patch.object(servidor.subprocess, "Popen"), \
                mock.patch.object(servidor, "_agente_local", return_value=None), mock.patch.object(servidor, "_winsrv"), \
                mock.patch.object(servidor.threading, "Timer"):
            servidor.accion({"tipo": "reiniciar_actualizacion", "seccion": "x'; Remove-Item C:\\"})
        with open(os.path.join(self.carpeta, "actualizar.ps1"), encoding="utf-8-sig") as f:
            ps = f.read()
        self.assertNotIn("--seccion", ps)
        self.assertNotIn("Remove-Item C:", ps)

    def test_sin_paquete_listo_no_hace_nada(self):
        with mock.patch.object(servidor, "ES_VENTANA", [True]), mock.patch.object(servidor.subprocess, "Popen") as popen:
            with self.assertRaises(ValueError):
                servidor.accion({"tipo": "reiniciar_actualizacion"})
        popen.assert_not_called()

    def test_en_el_agente_no_se_puede(self):
        self._zip_listo()
        with mock.patch.object(servidor, "ES_VENTANA", [False]), mock.patch.object(servidor.subprocess, "Popen") as popen:
            with self.assertRaises(ValueError):
                servidor.accion({"tipo": "reiniciar_actualizacion"})
        popen.assert_not_called()

    def test_linux_relanza_con_la_seccion(self):
        os.makedirs(self.carpeta)
        tar = os.path.join(self.carpeta, "BlockDeck-linux-x86_64.tar.gz")
        with open(tar, "wb") as f:
            f.write(DATOS_PAQUETE)
        with open(os.path.join(self.carpeta, firma.ARCHIVO), "wb") as f:
            f.write(_firmas(paquete=os.path.basename(tar)))
        with open(os.path.join(self.carpeta, "listo.json"), "w", encoding="utf-8") as f:
            json.dump({"version": "9.9.9", "paquete": os.path.basename(tar), "sha256": SHA, "sistema": "linux"}, f)
        with mock.patch.object(servidor, "SISTEMA", "linux"), mock.patch.object(servidor, "ES_VENTANA", [True]), \
                mock.patch("actualizar_linux.nombre_paquete", return_value=os.path.basename(tar)), \
                mock.patch("actualizar_linux.lanzar", return_value=True) as lz, \
                mock.patch.object(servidor, "_agente_local", return_value=None), mock.patch.object(servidor.threading, "Timer"):
            codigo, _ = servidor.reiniciar_actualizacion("ajustes")
        self.assertEqual(codigo, 0)
        lz.assert_called_once()
        with open(os.path.join(self.carpeta, "actualizar.sh"), encoding="utf-8") as f:
            sh = f.read()
        self.assertIn("\"$exe\" --seccion ajustes", sh)
        self.assertIn("sha256sum", sh)


class PruebaAlAbrir(Base):
    def test_version_mayor_se_aplica(self):
        self._dejar_listo("9.9.9")
        with mock.patch.object(servidor, "_aplicar_paquete") as ap:
            self.assertTrue(servidor.aplicar_al_abrir())
        ap.assert_called_once()
        self.assertEqual(ap.call_args[0][0]["version"], "9.9.9")
        self.assertTrue(ap.call_args[1].get("al_abrir"))

    def test_version_igual_o_menor_se_borra(self):
        for v in (servidor.VERSION, "0.0.1"):
            self._dejar_listo(v)
            with mock.patch.object(servidor, "_aplicar_paquete") as ap:
                self.assertFalse(servidor.aplicar_al_abrir())
            ap.assert_not_called()
            self.assertFalse(os.path.exists(self.carpeta))

    def test_si_ya_fallo_no_se_repite(self):
        # se intento 9.9.9 desde esta version y se volvio a abrir la misma: fallo; no entrar en un bucle
        self._dejar_listo("9.9.9")
        with open(os.path.join(self.carpeta, "intento.json"), "w", encoding="utf-8") as f:
            json.dump({"desde": servidor.VERSION, "hacia": "9.9.9"}, f)
        with mock.patch.object(servidor, "_aplicar_paquete") as ap:
            self.assertFalse(servidor.aplicar_al_abrir())
        ap.assert_not_called()
        self.assertFalse(os.path.exists(self.carpeta))
        self.assertIn(servidor.VERSION, servidor._estado_actualizacion()["error"])
        self.assertEqual(servidor._DESC["intentado"], "9.9.9")       # esta vez no se vuelve a bajar sola

    def test_si_ya_fallo_avisa_aunque_el_cerrojo_siga_tomado(self):
        # Linux: volver() abre la version vieja enseguida, con el cerrojo del intento aun tomado
        self._dejar_listo("9.9.9")
        servidor.guardar(os.path.join(self.carpeta, "intento.json"), {"desde": servidor.VERSION, "hacia": "9.9.9"})
        self.assertTrue(servidor._tomar_cerrojo_act())
        with mock.patch.object(servidor, "_aplicar_paquete") as ap:
            self.assertFalse(servidor.aplicar_al_abrir())
        ap.assert_not_called()
        self.assertIn(servidor.VERSION, servidor._estado_actualizacion()["error"])
        self.assertEqual(servidor._DESC["intentado"], "9.9.9")
        hilos = []
        with mock.patch.object(servidor, "ES_VENTANA", [True]):
            self.assertFalse(servidor.descargar_en_fondo(_info(), iniciar=hilos.append))
        self.assertEqual(hilos, [])

    def test_bajar_no_reusa_un_paquete_que_fallo(self):
        self._dejar_listo("9.9.9", datos=b"viejo que fallo")
        servidor.guardar(os.path.join(self.carpeta, "intento.json"), {"desde": servidor.VERSION, "hacia": "9.9.9"})
        with self._github() as g, mock.patch.object(servidor, "ES_VENTANA", [True]):
            servidor.descargar_en_fondo(_info(), iniciar=lambda f: f())
        self.assertEqual(g.call_count, 2)                     # se bajo de nuevo
        self.assertTrue(servidor._estado_actualizacion()["lista"])
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, "intento.json")))

    def test_sin_paquete_no_hace_nada(self):
        with mock.patch.object(servidor, "_aplicar_paquete") as ap:
            self.assertFalse(servidor.aplicar_al_abrir())
        ap.assert_not_called()

    def test_al_abrir_no_programa_salida(self):
        self._dejar_listo("9.9.9")
        listo = servidor._paquete_listo()
        with mock.patch.object(servidor, "_preparar_windows", return_value="script.ps1"), \
                mock.patch.object(servidor.subprocess, "Popen") as popen, mock.patch.object(servidor, "_winsrv"), \
                mock.patch.object(servidor.threading, "Timer") as timer:
            servidor._aplicar_paquete(listo, al_abrir=True)
        popen.assert_called_once()
        timer.assert_not_called()
        with open(os.path.join(self.carpeta, "intento.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"desde": servidor.VERSION, "hacia": "9.9.9"})


class PruebaAgente(Base):
    def test_instalar_reusa_el_paquete_ya_bajado(self):
        self._dejar_listo("9.9.9")
        with mock.patch.object(servidor, "buscar_actualizacion", return_value=_info()), \
                mock.patch.object(servidor, "_se_puede_escribir", return_value=True), \
                mock.patch.object(servidor, "_github", side_effect=AssertionError("no debe bajar otra vez")), \
                mock.patch.object(servidor, "_aplicar_paquete", return_value=(0, "ok")) as ap:
            self.assertEqual(servidor.instalar_actualizacion(relanzar=["--agente"]), (0, "ok"))
        self.assertEqual(ap.call_args[0][0]["version"], "9.9.9")
        self.assertEqual(ap.call_args[0][1], ["--agente"])

    def test_instalar_con_otro_actualizando_no_toca_nada(self):
        self.assertTrue(servidor._tomar_cerrojo_act())
        with mock.patch.object(servidor, "buscar_actualizacion", return_value=_info()), \
                mock.patch.object(servidor, "_se_puede_escribir", return_value=True), \
                mock.patch.object(servidor, "_github") as g:
            with self.assertRaises(RuntimeError):
                servidor.instalar_actualizacion(relanzar=["--agente"])
        g.assert_not_called()

    def test_descarga_usa_los_assets_de_su_info(self):
        info = {**_info(), "assets": {servidor.ASSET_WINDOWS: REL + "propio.zip", firma.ARCHIVO: REL + firma.ARCHIVO}}
        urls = []
        def g(url, binario=False, timeout=20, maximo=None):
            urls.append(url)
            return _firmas() if url.endswith(firma.ARCHIVO) else DATOS_PAQUETE
        with mock.patch.object(servidor, "_github", side_effect=g), mock.patch.object(servidor, "_bajar_paquete", g):
            servidor._descargar_paquete(info)
        self.assertEqual(urls, [REL + firma.ARCHIVO, REL + "propio.zip"])


class PruebaFirma(Base):
    def _bajar(self, firmas):
        with self._github(firmas) as g, self.assertRaises(firma.FirmaMala):
            servidor._descargar_paquete(_info())
        self.assertEqual(g.call_count, 1)                    # el paquete ni se baja
        self.assertIsNone(servidor._paquete_listo())

    def test_firma_ajena_se_rechaza(self):
        self._bajar(_firmas(llave=AJENA))

    def test_firma_buena_de_otra_version_se_rechaza(self):
        self._bajar(_firmas(version="1.0.0"))                # un paquete viejo presentado como nuevo

    def test_huellas_cambiadas_despues_de_firmar(self):
        d = json.loads(_firmas())
        self._bajar(json.dumps({**d, "mensaje": d["mensaje"].replace(SHA, "0" * 64)}).encode())

    def test_archivo_roto_se_rechaza(self):
        for datos in (b"x", b"[]", b"{}", b'{"mensaje": 1, "firma": "a"}', b'{"mensaje": "{}", "firma": "%"}', b" " * 30000):
            self._bajar(datos)

    def test_firma_sin_el_paquete_de_este_sistema(self):
        self._bajar(_firmas(paquete="otro.zip"))

    def test_firma_cambiada_en_el_disco_no_se_aplica(self):
        self._dejar_listo()
        self.assertIsNotNone(servidor._paquete_listo())
        with open(os.path.join(self.carpeta, firma.ARCHIVO), "wb") as f:
            f.write(_firmas(llave=AJENA))
        self.assertIsNone(servidor._paquete_listo())

    def test_version_menor_o_sin_firmar_no_se_ofrece(self):
        for etiqueta, nombres in (("v0.0.1", [servidor.ASSET_WINDOWS, firma.ARCHIVO]), ("v9.9.9", [servidor.ASSET_WINDOWS])):
            rel = {"tag_name": etiqueta, "assets": [{"name": n, "browser_download_url": REL + n} for n in nombres]}
            with mock.patch.object(servidor, "_github", return_value=rel):
                self.assertFalse(servidor.buscar_actualizacion(forzar=True)["hay"], etiqueta)

    def test_las_llaves_de_verdad_estan_bien(self):
        mock.patch.stopall()
        with open(firma.__file__, encoding="utf-8") as f:
            llaves = re.findall(r'"([0-9a-f]{64})"', f.read())
        self.assertEqual(len(set(llaves)), 2)


class PruebaApagarla(Base):
    def test_apagada_no_baja_ni_aplica_sola_pero_a_mano_si(self):
        self.assertTrue(servidor.actualiza_sola())
        servidor.accion({"tipo": "actualizar_solo", "activo": False})
        self.assertFalse(servidor.actualiza_sola())
        with self._github() as g, mock.patch.object(servidor, "ES_VENTANA", [True]):
            self.assertFalse(servidor.descargar_en_fondo(_info(), iniciar=lambda f: f()))
            g.assert_not_called()
            self.assertTrue(servidor.descargar_en_fondo(_info(), iniciar=lambda f: f(), pedida=True))
        with mock.patch.object(servidor, "_aplicar_paquete") as ap:
            self.assertFalse(servidor.aplicar_al_abrir())
        ap.assert_not_called()
        self.assertTrue(servidor._estado_actualizacion()["lista"])       # sigue el boton "Reiniciar para actualizar"
        servidor.accion({"tipo": "actualizar_solo", "activo": True})
        self.assertTrue(servidor.actualiza_sola())

    def test_valor_raro(self):
        with self.assertRaises(ValueError):
            servidor.accion({"tipo": "actualizar_solo", "activo": "no"})


@unittest.skipUnless(os.name == "nt", "es el script de Windows")
class PruebaVolverAtras(unittest.TestCase):
    """Corre de verdad el .ps1 con un BlockDeck.exe de mentira (copias de programas de Windows)."""
    BUENA, NO = (os.path.join(os.environ.get("SystemRoot", ""), "System32", x) for x in ("curl.exe", "where.exe"))

    def _correr(self, nuevo):
        tmp = tempfile.mkdtemp(prefix="bh ñ' ")
        self.addCleanup(shutil.rmtree, tmp, True)
        raiz, paquete = os.path.join(tmp, "BlockDeck"), os.path.join(tmp, "act", "nuevo", "BlockDeck")
        for d, exe, marca in ((raiz, self.BUENA, "vieja"), (paquete, nuevo, "nueva")):
            os.makedirs(os.path.join(d, "app", "_internal"))
            if exe:
                shutil.copy(exe, os.path.join(d, "app", "BlockDeck.exe"))
            with open(os.path.join(d, "app", "_internal", marca + ".txt"), "w") as f:
                f.write(marca)
        base = os.path.join(raiz, "app")
        texto = servidor._script_actualizar(999999, paquete, base, raiz, os.path.join(base, "BlockDeck.exe"), ["--x"], False, os.path.join(tmp, "log.txt"))
        texto = texto.replace("function Arranca {", "function Start-Sleep {}\nfunction Arranca {").replace("/R:10 /W:1", "/R:1 /W:1")
        ps = os.path.join(tmp, "a.ps1")
        with open(ps, "w", encoding="utf-8-sig") as f:
            f.write(texto)
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps], capture_output=True, text=True, timeout=90)
        log = os.path.join(tmp, "log.txt")
        self.assertFalse(os.path.exists(os.path.join(tmp, "act", "nuevo", "anterior")))
        return r.returncode, os.listdir(os.path.join(base, "_internal")), open(log, encoding="utf-8").read() if os.path.exists(log) else ""

    def test_version_buena_se_queda(self):
        codigo, dentro, log = self._correr(self.BUENA)
        self.assertEqual((codigo, dentro, log), (0, ["nueva.txt"], ""))

    def test_si_la_nueva_no_arranca_vuelve_la_anterior(self):
        codigo, dentro, log = self._correr(self.NO)
        self.assertEqual((codigo, dentro), (1, ["vieja.txt"]))
        self.assertIn("se dejo la version anterior", log)


class PruebaApi(Base):
    def test_info_con_estado_sin_tocar_la_cache(self):
        servidor._DESC.update(descargando=True)
        with mock.patch.dict(servidor._ACT, {"info": _info(), "hora": servidor.time.time()}), \
                mock.patch.object(servidor, "descargar_en_fondo"):
            r = servidor.info_actualizacion(False)
            self.assertTrue(r["descargando"])
            self.assertNotIn("descargando", servidor._ACT["info"])

    def test_api_no_manda_los_assets(self):
        with mock.patch.dict(servidor._ACT, {"info": {**_info(), "assets": {"a": "b"}}, "hora": servidor.time.time()}), \
                mock.patch.object(servidor, "descargar_en_fondo"):
            self.assertNotIn("assets", servidor.info_actualizacion(False))


class _Respuesta:
    """Una respuesta que no se acaba nunca (o tan larga como diga `largo`): leer sin tope llenaria la memoria."""
    def __init__(self, largo=None, status=200, cabeceras=None):
        self.largo, self.status, self.cabeceras, self.leido = largo, status, cabeceras or {}, 0

    def read(self, n=-1):
        if n is None or n < 0:
            raise AssertionError("leyo sin tope")
        n = min(n, self.largo - self.leido) if self.largo is not None else n
        self.leido += n
        return b"x" * n

    @property
    def headers(self):
        return self.cabeceras

    def getheader(self, nombre, defecto=None):
        return self.cabeceras.get(nombre, defecto)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class PruebaLecturasConTope(unittest.TestCase):
    def test_github_no_lee_sin_tope(self):
        import actualizar
        for binario, maximo in ((False, None), (True, firma.MAX_BYTES)):
            with self.subTest(binario=binario), mock.patch("urllib.request.urlopen", return_value=_Respuesta()), self.assertRaises(RuntimeError):
                actualizar._github("https://api.github.com/x", binario=binario, **({"maximo": maximo} if maximo else {}))
        with mock.patch("urllib.request.urlopen", return_value=_Respuesta(largo=100)):
            self.assertEqual(actualizar._github("https://x", binario=True, maximo=100), b"x" * 100)

    def test_busca_aunque_windows_guarde_un_certificado_vencido(self):
        import actualizar
        vencido = urllib.error.URLError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired")
        with mock.patch("urllib.request.urlopen", side_effect=[vencido, _Respuesta(largo=100)]):
            self.assertEqual(actualizar._github("https://x", binario=True, maximo=100), b"x" * 100)

    def test_el_paquete_cuenta_el_porcentaje_y_tiene_tope(self):
        import actualizar
        largo = 1 << 20
        with mock.patch("urllib.request.urlopen", return_value=_Respuesta(largo=largo, cabeceras={"Content-Length": str(largo)})), \
                mock.patch.dict(actualizar._DESC, pct=None):
            self.assertEqual(len(actualizar._bajar_paquete("https://x")), largo)
            self.assertEqual(servidor._estado_actualizacion()["pct"], 100)
        with mock.patch("urllib.request.urlopen", return_value=_Respuesta()), mock.patch.object(actualizar, "MAX_PAQUETE", 1000), self.assertRaises(RuntimeError):
            actualizar._bajar_paquete("https://x")

    def test_la_pc_del_servidor_no_manda_sin_fin(self):
        import sesiones
        s = sesiones.SesionAgente({"id": "a", "ip": "127.0.0.1", "puerto": 1, "huella": "0" * 64, "credencial": "c"})
        con = mock.Mock()
        con.getresponse.return_value = _Respuesta()
        with mock.patch.object(s, "_conexion", return_value=con), self.assertRaises(ConnectionError):
            s._pedir("GET", "/api/estado", None, 5)
        with tempfile.TemporaryDirectory() as t:
            for cab in ({}, {"Content-Length": "abc"}, {"Content-Length": "-5"}):
                con.getresponse.return_value = _Respuesta(cabeceras=cab)
                with self.subTest(cab), mock.patch.object(s, "_conexion", return_value=con), self.assertRaises(RuntimeError):
                    s.bajar("respaldos/novamc-2026-01-01_0000.tar.gz", os.path.join(t, "r.tar.gz"))

    def test_una_copia_cortada_o_distinta_no_se_acepta(self):
        import hashlib
        import io
        import sesiones
        s = sesiones.SesionAgente({"id": "a", "ip": "127.0.0.1", "puerto": 1, "huella": "0" * 64, "credencial": "c"})

        def contesta(datos, largo=None, tipo="application/octet-stream"):
            r = io.BytesIO(datos)
            r.status, cab = 200, {"Content-Length": str(len(datos) if largo is None else largo), "Content-Type": tipo}
            r.getheader = lambda n, defecto=None: cab.get(n, defecto)
            return r
        buena, bien = json.dumps({"huella": hashlib.sha256(b"respaldo").hexdigest()}).encode(), {"tipo": "application/json; charset=utf-8"}
        casos = {"entera": (contesta(b"respaldo"), contesta(buena, **bien), True), "cortada": (contesta(b"resp", 8), contesta(buena, **bien), False),
                 "distinta": (contesta(b"RESPALDO"), contesta(buena, **bien), False),
                 "de un BlockDeck de antes": (contesta(b"respaldo"), contesta(b"respaldo"), True)}          # no sabe decir la huella: manda el archivo otra vez
        for nombre, (archivo, huella, vale) in casos.items():
            con = mock.Mock()
            con.getresponse.side_effect = [archivo, huella]
            with self.subTest(nombre), tempfile.TemporaryDirectory() as t, mock.patch.object(s, "_conexion", return_value=con):
                with contextlib.nullcontext() if vale else self.assertRaisesRegex(RuntimeError, "no llegó completa"):
                    s.bajar("respaldos/novamc-2026-01-01_0000.tar.gz", os.path.join(t, "r"))


if __name__ == "__main__":
    unittest.main()
