"""Actualizar como Modrinth: se baja sola en segundo plano, "Reiniciar para actualizar", o se aplica al abrir."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S as servidor

REL = f"https://github.com/{servidor.REPO}/releases/download/v9.9.9/"
DATOS_PAQUETE = b"paquete de prueba"
SHA = hashlib.sha256(DATOS_PAQUETE).hexdigest()


def _info(nueva="9.9.9", puede=True):
    return {"actual": servidor.VERSION, "nueva": nueva, "hay": True, "notas": "", "url": "", "puede_instalar": puede, "error": None}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(servidor, "DATOS", self.tmp), mock.patch.object(servidor, "anotar"),
                  mock.patch.object(servidor, "SISTEMA", "windows"),
                  mock.patch.dict(servidor._ACT, {"assets": {servidor.ASSET_WINDOWS: REL + servidor.ASSET_WINDOWS,
                                                             servidor.ASSET_WINDOWS + ".sha256": REL + servidor.ASSET_WINDOWS + ".sha256"}}),
                  mock.patch.dict(servidor._DESC, {"descargando": False, "lista": False, "error": None, "intentado": None})):
            p.start()
            self.addCleanup(p.stop)
        self.carpeta = os.path.join(self.tmp, "actualizacion")

    def _github(self, sha=SHA, datos=DATOS_PAQUETE):
        def g(url, binario=False, timeout=20):
            if url.endswith(".sha256"):
                return (sha + "  " + servidor.ASSET_WINDOWS + "\n").encode()
            return datos
        return mock.patch.object(servidor, "_github", side_effect=g)

    def _dejar_listo(self, version="9.9.9", datos=DATOS_PAQUETE, sha=None):
        os.makedirs(self.carpeta, exist_ok=True)
        with open(os.path.join(self.carpeta, servidor.ASSET_WINDOWS), "wb") as f:
            f.write(datos)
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
        with self._github(sha="0" * 64), mock.patch.object(servidor, "ES_VENTANA", [True]):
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
               "assets": [{"name": n, "browser_download_url": REL + n} for n in (servidor.ASSET_WINDOWS, servidor.ASSET_WINDOWS + ".sha256")]}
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
            z.writestr("BlockHost/app/BlockHost.exe", b"exe")
            z.writestr("BlockHost/app/_internal/x.txt", b"x")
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
        self.assertNotIn("Remove-Item", ps)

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
        tar = os.path.join(self.carpeta, "BlockHost-linux-x86_64.tar.gz")
        with open(tar, "wb") as f:
            f.write(DATOS_PAQUETE)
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
        info = {**_info(), "assets": {servidor.ASSET_WINDOWS: REL + "propio.zip", servidor.ASSET_WINDOWS + ".sha256": REL + "propio.zip.sha256"}}
        urls = []
        def g(url, binario=False, timeout=20):
            urls.append(url)
            return (SHA + "\n").encode() if url.endswith(".sha256") else DATOS_PAQUETE
        with mock.patch.object(servidor, "_github", side_effect=g):
            servidor._descargar_paquete(info)
        self.assertEqual(urls, [REL + "propio.zip.sha256", REL + "propio.zip"])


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


if __name__ == "__main__":
    unittest.main()
