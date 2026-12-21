"""Pruebas de servidor.activar_agente_windows() sin agente real, sin registro ni firewall.

    cd app && python -m unittest pruebas.prueba_activar_agente -v
"""
import json
import os
import socket
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
from pruebas.programa import S  # noqa: E402


class FalsoWin:
    def __init__(self, firewall_error=None, al_lanzar=None, abiertos=(25590, 25591), abre=True, ok=True):
        self.llamadas = []
        self.abiertos = set(abiertos)
        self.ok = ok                        # regla del programa y sin bloqueos
        self.abre = abre
        self.firewall_error = firewall_error
        self.al_lanzar = al_lanzar

    def poner_inicio_agente(self, activo):
        self.llamadas.append(("inicio", activo))

    def firewall_agente_ok(self):
        return self.ok and {25590, 25591} <= self.abiertos

    def abrir_firewall(self):
        self.llamadas.append(("firewall",))
        if self.abre:
            self.abiertos |= {25590, 25591}
            self.ok = True
        if self.firewall_error:
            raise RuntimeError(self.firewall_error)

    def lanzar_agente(self):
        self.llamadas.append(("lanzar",))
        if self.al_lanzar:
            self.al_lanzar()


class PruebaActivar(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.f = os.path.join(self.d.name, "agente-local.json")
        self.p = mock.patch.object(S, "AGENTE_LOCAL_F", self.f)
        self.p.start()
        self.log = []                       # nunca el acciones.log real del usuario
        self.p_log = mock.patch.object(S, "anotar", self.log.append)
        self.p_log.start()
        self.srv = socket.socket()          # "agente" que solo acepta conexiones
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(5)
        self.puerto = self.srv.getsockname()[1]

    def tearDown(self):
        self.p_log.stop()
        self.p.stop()
        self.srv.close()
        self.d.cleanup()

    def escribir(self):
        with open(self.f, "w") as fh:
            json.dump({"puerto": self.puerto, "huella": "ab", "credencial": "c"}, fh)

    def test_agente_ya_corriendo_devuelve_codigo(self):
        self.escribir()
        w = FalsoWin()
        r = S.activar_agente_windows(w=w, pedir=lambda d: "123456", espera_s=1)
        self.assertEqual(r, {"ok": True, "codigo": "123456", "nombre": socket.gethostname(), "expira_s": 300})
        self.assertEqual(w.llamadas, [("inicio", True)])        # reglas ya abiertas: sin UAC; no relanza uno que ya vive

    def test_lanza_y_espera_el_archivo(self):
        w = FalsoWin(al_lanzar=self.escribir)
        r = S.activar_agente_windows(w=w, pedir=lambda d: "654321", espera_s=5)
        self.assertTrue(r["ok"])
        self.assertIn(("lanzar",), w.llamadas)

    def test_sin_respuesta_del_agente_da_error_simple(self):
        w = FalsoWin()
        r = S.activar_agente_windows(w=w, pedir=lambda d: "x", espera_s=0.5)
        self.assertFalse(r["ok"])
        self.assertIn("no pudo prepararse", r["error"])
        self.assertIn(("lanzar",), w.llamadas)

    def test_archivo_viejo_sin_agente_vivo_se_ignora(self):
        self.srv.close()                    # nadie escucha en ese puerto
        self.escribir()
        r = S.activar_agente_windows(w=FalsoWin(), pedir=lambda d: "x", espera_s=0.5)
        self.assertFalse(r["ok"])

    def test_firewall_rechazado(self):
        w = FalsoWin(abiertos=(), firewall_error='No se abrio el puerto. Hay que tocar "Si".')
        r = S.activar_agente_windows(w=w, pedir=lambda d: "x", espera_s=0.5)
        self.assertFalse(r["ok"])
        self.assertIn("No se abrio el puerto", r["error"])
        self.assertNotIn(("lanzar",), w.llamadas)
        self.assertNotIn(("inicio", True), w.llamadas)          # sin firewall no queda arrancando con Windows

    def test_abre_firewall_si_faltan_reglas(self):
        self.escribir()
        w = FalsoWin(abiertos=())
        self.assertTrue(S.activar_agente_windows(w=w, pedir=lambda d: "1", espera_s=1)["ok"])
        self.assertIn(("firewall",), w.llamadas)
        self.assertLess(w.llamadas.index(("firewall",)), w.llamadas.index(("inicio", True)))

    def test_bloqueado_se_repara_aunque_esten_los_puertos(self):
        self.escribir()
        w = FalsoWin(ok=False)
        self.assertTrue(S.activar_agente_windows(w=w, pedir=lambda d: "1", espera_s=1)["ok"])
        self.assertEqual(w.llamadas[:2], [("firewall",), ("inicio", True)])

    def test_firewall_sigue_cerrado_tras_uac(self):
        w = FalsoWin(abiertos=(), abre=False)
        r = S.activar_agente_windows(w=w, pedir=lambda d: "1", espera_s=0.5)
        self.assertEqual(r, {"ok": False, "error": "Windows no dejó abrir la conexión. Acepta el permiso y prueba otra vez."})
        self.assertNotIn(("lanzar",), w.llamadas)
        self.assertNotIn(("inicio", True), w.llamadas)

    def test_codigo_fallido_no_revienta(self):
        self.escribir()

        def mal(d):
            raise RuntimeError("El agente no pudo crear el codigo.")
        r = S.activar_agente_windows(w=FalsoWin(), pedir=mal, espera_s=1)
        self.assertEqual(r, {"ok": False, "error": "El agente no pudo crear el codigo."})
        self.assertEqual(self.log, ["activar agente: El agente no pudo crear el codigo."])

    def test_agente_sin_respuesta_de_red_pide_reabrir(self):
        self.escribir()

        def cuelga(d):
            raise ConnectionResetError("reset")
        r = S.activar_agente_windows(w=FalsoWin(), pedir=cuelga, espera_s=1)
        self.assertFalse(r["ok"])
        self.assertIn("Cierra BlockHost por completo", r["error"])


class PruebaPedirCodigo(unittest.TestCase):
    """_pedir_codigo_local: explica por que fallo y reintenta con la credencial nueva si el agente la cambio."""
    D = {"puerto": 1, "huella": "ab", "credencial": "vieja"}

    def pedir(self, respuestas, releer=lambda: None):
        llamadas = []

        def post(d):
            llamadas.append(d["credencial"])
            return respuestas.pop(0)
        with mock.patch.object(S, "_post_codigo", post):
            try:
                return S._pedir_codigo_local(dict(self.D), releer=releer), llamadas
            except RuntimeError as e:
                return e, llamadas

    def test_ok(self):
        self.assertEqual(self.pedir([(200, {"codigo": "123456"})]), ("123456", ["vieja"]))

    def test_401_relee_credencial_y_reintenta(self):
        nuevo = dict(self.D, credencial="nueva")
        r, llamadas = self.pedir([(401, {"error": "sin_acceso"}), (200, {"codigo": "654321"})], releer=lambda: nuevo)
        self.assertEqual((r, llamadas), ("654321", ["vieja", "nueva"]))

    def test_401_sin_credencial_nueva_explica_y_pide_reabrir(self):
        r, llamadas = self.pedir([(401, {})], releer=lambda: dict(self.D))
        self.assertEqual(llamadas, ["vieja"])                   # misma credencial: no se reintenta
        self.assertIn("Quedó abierto un BlockHost viejo", str(r))
        self.assertIn("Cierra BlockHost por completo", str(r))

    def test_200_sin_codigo(self):
        r, _ = self.pedir([(200, {})])
        self.assertIn("sin código", str(r))

    def test_otro_error_dice_el_numero(self):
        r, _ = self.pedir([(500, {})])
        self.assertIn("(500)", str(r))


class PruebaScriptActualizar(unittest.TestCase):
    def gen(self, **kw):
        a = dict(pid=42, raiz_nueva="C:/t m/it's/nuevo", base="C:/Mi App/app", raiz="C:/Mi App", exe="C:/Mi App/app/BlockHost.exe")
        a.update(kw)
        return S._script_actualizar(**a)

    def test_relanzar_con_comillas(self):
        s = self.gen(relanzar=["--agente", "a b", "it's"])
        self.assertIn("Start-Process -FilePath 'C:/Mi App/app/BlockHost.exe' -ArgumentList @('--agente', 'a b', 'it''s')", s)
        self.assertIn("'C:/t m/it''s/nuevo'", s)
        self.assertEqual(s.count("Start-Process"), 1)

    def test_sin_relanzar_abre_normal(self):
        s = self.gen()
        self.assertTrue(s.rstrip().endswith("Start-Process -FilePath 'C:/Mi App/app/BlockHost.exe'"))
        self.assertNotIn("--agente", s)

    def test_agente_activo_se_para_y_se_relanza(self):
        s = self.gen(agente_vivo=True)
        self.assertIn("Stop-Process", s)
        self.assertTrue(s.rstrip().endswith("-ArgumentList @('--agente')"))
        self.assertLess(s.index("Stop-Process"), s.index("robocopy"))

    def test_para_todo_blockhost_de_la_carpeta(self):
        s = self.gen(relanzar=["--agente"])
        self.assertIn("$_.ExecutablePath -eq 'C:/Mi App/app/BlockHost.exe'", s)
        self.assertLess(s.index("Stop-Process"), s.index("robocopy"))
        self.assertLess(s.index("Wait-Process"), s.index("Stop-Process"))

    def test_robocopy_fallido_no_relanza(self):
        s = self.gen(log="C:/datos/acciones.log")
        self.assertEqual(s.count("$LASTEXITCODE"), 2)
        i = s.index("if ($r1 -ge 8 -or $r2 -ge 8)")
        self.assertLess(s.rindex("/NJS"), i)
        self.assertLess(i, s.index("Start-Process"))
        bloque = s[i:s.index("Start-Process")]
        self.assertIn("'C:/datos/acciones.log'", bloque)
        self.assertIn("exit 1", bloque)


class PruebaVentanaAbierta(unittest.TestCase):
    def test_sin_lock_o_sin_respuesta(self):
        with tempfile.TemporaryDirectory() as d:
            lock = os.path.join(d, "app.lock")
            with mock.patch.object(S, "LOCK_F", lock):
                self.assertFalse(S.ventana_abierta())
                with open(lock, "w", encoding="utf-8") as f:
                    json.dump({"puerto": 9, "token": "x"}, f)
                with mock.patch.object(S.urllib.request, "urlopen", side_effect=OSError):
                    self.assertFalse(S.ventana_abierta())
                with mock.patch.object(S.urllib.request, "urlopen") as abrir:
                    self.assertTrue(S.ventana_abierta())
                self.assertEqual(abrir.call_args[0][0].full_url, "http://127.0.0.1:9/api/ping")


if __name__ == "__main__":
    unittest.main()
