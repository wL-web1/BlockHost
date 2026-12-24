"""Pruebas del controlador (SesionAgente + rutas de servidor.py) contra un agente real en 127.0.0.1.

    cd app && python -m unittest pruebas.prueba_controlador -v
"""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
_TMP_IMPORT = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = _TMP_IMPORT          # servidor calcula DATOS al importarse
os.environ["USERPROFILE"] = _TMP_IMPORT
import agente  # noqa: E402
import pareo  # noqa: E402
from pruebas.programa import S  # noqa: E402


class _FalsoManejador(BaseHTTPRequestHandler):
    """Lo minimo del Manejador del lado del agente: unas pocas /api/*."""
    protocolo = S.PROTOCOLO

    def log_message(self, *a):
        pass

    def _json(self, d, codigo=200):
        b = json.dumps(d).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _permitido(self):
        return False

    def _api_ok(self):
        return False

    def do_GET(self):
        if not self._permitido() or not self._api_ok():
            return self._json({"error": "prohibido"}, 403)
        ruta = self.path.split("?")[0]
        if ruta == "/api/ping":
            return self._json({"ok": True, "desde": "agente"})
        if ruta == "/api/sesion":
            return self._json({"conectado": True, "modo": "windows", "protocolo": self.protocolo})
        if ruta == "/api/estado":
            return self._json({"salud": "OK", "query": self.path.partition("?")[2]})
        return self._json({"error": "no encontrado"}, 404)

    def do_POST(self):
        largo = int(self.headers.get("Content-Length") or 0)
        d = json.loads(self.rfile.read(largo) or b"{}")
        if self.path == "/api/accion" and d.get("tipo") == "raiz":     # como una accion de root del agente de Linux
            caja = agente._PETICION.caja
            caja["pide"] = True
            if caja["pw"] == "buena":
                caja["pide"] = False
                return self._json({"ok": True, "mensaje": "hecho con root", "vio_pw_en_cuerpo": "pw_root" in d})
            caja["mala"] = bool(caja["pw"])
            return self._json({"ok": False, "mensaje": "Escribe la contraseña de Linux para hacer esto."})
        if self.path == "/api/accion":
            return self._json({"ok": True, "mensaje": "eco " + str(d.get("tipo"))})
        return self._json({"error": "no encontrado"}, 404)


class PruebaControlador(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.datos_agente = os.path.join(self.tmp, "agente")
        self.datos_ctl = os.path.join(self.tmp, "ctl")
        os.makedirs(self.datos_ctl)
        # el controlador usa su propia carpeta temporal (aunque servidor ya se hubiera importado antes)
        self.parches = [
            mock.patch.object(S, "DATOS", self.datos_ctl),
            mock.patch.object(S, "CONFIG_F", os.path.join(self.datos_ctl, "config.json")),
            mock.patch.object(S, "LOG_F", os.path.join(self.datos_ctl, "acciones.log")),
            mock.patch.object(S, "PROYECTO_F", os.path.join(self.datos_ctl, "proyecto.json")),
            mock.patch.object(S, "AGENTE_LOCAL_F", os.path.join(self.datos_ctl, "agente-local.json")),
            mock.patch.object(S, "CONOCIDOS", pareo.ServidoresConocidos(os.path.join(self.datos_ctl, "servidores-agente.json"))),
            mock.patch.dict(S.CONFIG, dict(S.DEFAULT), clear=True),
        ]
        for p in self.parches:
            p.start()
        S.SESION.usar(S.REMOTA)
        self._arrancar_agente()
        self.ctl = ThreadingHTTPServer(("127.0.0.1", 0), S.Manejador)
        S.PUERTO[0] = self.ctl.server_address[1]
        threading.Thread(target=self.ctl.serve_forever, daemon=True).start()

    def tearDown(self):
        S.SESION.usar(S.REMOTA)
        self.ctl.shutdown()
        self.ctl.server_close()
        self._parar_agente()
        for p in reversed(self.parches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---------- agente ----------
    def _arrancar_agente(self):
        self.app = types.SimpleNamespace(
            Manejador=_FalsoManejador, DATOS=self.datos_agente, VERSION="9.9.9",
            RESPALDO_OK=S.RESPALDO_OK, SESION=None, anotar=lambda t: None)
        self.srv, self.estado = agente.crear_servidor(self.app, self.datos_agente, puerto=0, host="127.0.0.1")
        self.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def _parar_agente(self):
        self.srv.shutdown()
        self.srv.server_close()

    # ---------- controlador ----------
    def _llamar(self, metodo, ruta, cuerpo=None):
        con = http.client.HTTPConnection("127.0.0.1", S.PUERTO[0], timeout=30)
        try:
            cab = {"X-Token": S.TOKEN}
            if metodo == "POST":
                cab["Content-Type"] = "application/json"
            con.request(metodo, ruta, body=None if cuerpo is None else json.dumps(cuerpo).encode("utf-8"), headers=cab)
            r = con.getresponse()
            return r.status, json.loads(r.read() or b"{}")
        finally:
            con.close()

    def test_abrir_las_paginas_de_la_red_privada_y_ninguna_otra(self):
        with mock.patch.object(S, "abrir_url") as abrir:
            for pagina, st in (("bajar", 200), ("compartir", 200), ("https://malo.example", 400), (["bajar"], 400), (None, 400)):
                self.assertEqual(self._llamar("POST", "/api/abrir_privada", {"pagina": pagina})[0], st)
        self.assertEqual([c.args[0] for c in abrir.call_args_list], ["https://tailscale.com/download", "https://login.tailscale.com/admin/machines"])

    def test_abrir_descargas_sin_sesion_y_con_agente(self):
        """El inicio abre la pagina de descargas sin haber entrado, y con una PC por codigo no se reenvia al agente."""
        with mock.patch.object(S, "abrir_url") as abrir:
            st, r = self._llamar("POST", "/api/abrir_descargas", {})
            self.assertEqual((st, r), (200, {"ok": True}))
            abrir.assert_called_once_with("https://github.com/wL-web1/BlockHost/releases/latest")
            self._emparejar_y_entrar()
            st, r = self._llamar("POST", "/api/abrir_descargas", {})
            self.assertEqual((st, r), (200, {"ok": True}))
            self.assertEqual(abrir.call_count, 2)

    def test_controlador_reenvia_pw_root(self):
        self._emparejar_y_entrar()
        st, r = self._llamar("POST", "/api/accion", {"tipo": "raiz"})
        self.assertEqual(st, 200)
        self.assertTrue(r["pide_pw_root"])
        st, r = self._llamar("POST", "/api/accion", {"tipo": "raiz", "pw_root": "mala"})
        self.assertTrue(r["pide_pw_root"])
        self.assertEqual(r["error"], "La contraseña no es correcta.")
        st, r = self._llamar("POST", "/api/accion", {"tipo": "raiz", "pw_root": "buena"})
        self.assertEqual((st, r), (200, {"ok": True, "mensaje": "hecho con root", "vio_pw_en_cuerpo": False}))
        with open(S.LOG_F, encoding="utf-8") as f:
            self.assertNotIn("buena", f.read())

    def _emparejar(self, codigo=None):
        codigo = codigo or self.estado["codigos"].nuevo()
        return self._llamar("POST", "/api/agente/emparejar", {"codigo": codigo, "ip": "127.0.0.1", "puerto": self.puerto})

    def _emparejar_y_entrar(self):
        st, r = self._emparejar()
        self.assertEqual(st, 200, r)
        self.assertTrue(r.get("ok"), r)
        st, r2 = self._llamar("POST", "/api/login", {"modo": "agente", "id": r["id"]})
        self.assertEqual(st, 200, r2)
        self.assertTrue(r2.get("ok"), r2)
        return r["id"]

    # ---------- pruebas ----------
    def test_emparejar_por_ip_y_entrar(self):
        id_ag = self._emparejar_y_entrar()
        self.assertEqual(id_ag, self.estado["id"])
        guardado = S.CONOCIDOS.obtener(id_ag)
        self.assertEqual(guardado["huella"], self.estado["huella"])
        self.assertEqual(guardado["puerto"], self.puerto)
        st, r = self._llamar("GET", "/api/ping")            # local, igual que siempre
        self.assertEqual((st, r), (200, {"ok": True}))
        st, r = self._llamar("GET", "/api/estado?x=1")      # reenviado al agente, con su query
        self.assertEqual((st, r), (200, {"salud": "OK", "query": "x=1"}))
        st, r = self._llamar("POST", "/api/accion", {"tipo": "respaldo_ahora"})
        self.assertEqual(r, {"ok": True, "mensaje": "eco respaldo_ahora"})
        st, r = self._llamar("GET", "/api/sesion")
        self.assertEqual(r["modo"], "agente")
        self.assertEqual(r["agente"], {"id": id_ag, "nombre": self.estado["nombre"], "modo_real": "windows", "permiso": "dueno", "medida": [], "protocolo_ok": True})
        self.assertEqual(r["protocolo"], S.PROTOCOLO)
        self.assertEqual(r["ultimo_agente"], {"id": id_ag, "nombre": self.estado["nombre"]})
        self.assertEqual(r["agente_local"], {"activo": False})
        self.assertIn({"id": id_ag, "nombre": self.estado["nombre"]}, r["agentes"])
        self.assertEqual(S.clave_servidor(), "agente:" + id_ag)
        st, r = self._llamar("POST", "/api/logout", {})      # se cierra aqui, no en el agente
        self.assertEqual((st, r), (200, {"ok": True}))
        self.assertIsNone(S.SESION._pw)
        self.assertNotIn("ultimo_agente", S.CONFIG)              # salio a proposito: no entra sola

    def test_recuerda_ultimo_agente(self):
        id_ag = self._emparejar_y_entrar()
        self.assertEqual(S.CONFIG["ultimo_agente"], id_ag)
        with open(S.CONFIG_F, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["ultimo_agente"], id_ag)
        S.SESION.usar(S.REMOTA)                                   # como al cerrar y abrir BlockDeck
        st, r = self._llamar("GET", "/api/sesion")
        self.assertEqual(r["ultimo_agente"]["id"], id_ag)
        st, r = self._llamar("POST", "/api/logout", {"inactividad": True})
        self.assertEqual(S.CONFIG.get("ultimo_agente"), id_ag)

    def test_protocolo_distinto(self):
        _FalsoManejador.protocolo = None                          # agente viejo: no manda protocolo
        self.addCleanup(setattr, _FalsoManejador, "protocolo", S.PROTOCOLO)
        self._emparejar_y_entrar()
        st, r = self._llamar("GET", "/api/sesion")
        self.assertFalse(r["agente"]["protocolo_ok"])

    def test_registro_e_iconos_van_al_agente(self):
        self._emparejar_y_entrar()
        self.assertNotIn("/api/registro", S.RUTAS_LOCALES)
        self.assertNotIn("/api/iconos_mods", S.RUTAS_LOCALES)
        st, r = self._llamar("GET", "/api/registro")
        self.assertEqual(st, 404)                                 # el agente falso no la tiene: se reenvio

    def test_codigo_con_espacios(self):
        c = self.estado["codigos"].nuevo()
        st, r = self._emparejar(f"{c[:3]} {c[3:]}")
        self.assertEqual(st, 200, r)
        self.assertTrue(r.get("ok"), r)
        with mock.patch.object(S, "buscar_agentes", side_effect=AssertionError("no debe buscar")), \
                mock.patch.object(S.SesionAgente, "_conexion", side_effect=AssertionError("no debe conectar")):
            for malo in ("48291", "48291a", "1234567", 482913):
                st, r = self._llamar("POST", "/api/agente/emparejar", {"codigo": malo})
                self.assertEqual((st, r), (400, {"error": "El código tiene 6 números."}))

    def test_codigo_equivocado(self):
        self.estado["codigos"].nuevo()
        with mock.patch.object(pareo, "ESPERA_FALLO_S", 0):
            st, r = self._emparejar("000000" if self.estado["codigos"].vigente() != "000000" else "111111")
        self.assertEqual(st, 200)
        self.assertIn("error", r)
        self.assertIsNone(S.CONOCIDOS.obtener(self.estado["id"]))

    def test_emparejar_por_busqueda(self):
        codigo = self.estado["codigos"].nuevo()
        abierto = {"id": self.estado["id"], "nombre": "PC-SALA", "ip": "127.0.0.1", "puerto": self.puerto,
                   "version": "9.9.9", "codigo_abierto": True, "macs": []}
        otro = dict(abierto, id="otro", nombre="PC-OTRA")
        with mock.patch.object(S, "buscar_agentes", return_value=[abierto, otro]):
            st, r = self._llamar("POST", "/api/agente/emparejar", {"codigo": codigo})
            self.assertEqual(r, {"elegir": [{"id": self.estado["id"], "nombre": "PC-SALA"}, {"id": "otro", "nombre": "PC-OTRA"}]})
            st, r = self._llamar("POST", "/api/agente/emparejar", {"codigo": codigo, "id": self.estado["id"]})
            self.assertTrue(r.get("ok"), r)
            st, r = self._llamar("POST", "/api/agente/buscar", {})
        self.assertEqual(r["agentes"][0], {"id": self.estado["id"], "nombre": "PC-SALA", "ip": "127.0.0.1", "puerto": self.puerto,
                                           "version": "9.9.9", "codigo_abierto": True, "emparejado": True})
        self.assertFalse(r["agentes"][1]["emparejado"])

    def test_huella_cambiada(self):
        id_ag = self._emparejar_y_entrar()
        S.SESION.usar(S.REMOTA)
        self._parar_agente()
        os.remove(os.path.join(self.datos_agente, "agente-cert.pem"))
        os.remove(os.path.join(self.datos_agente, "agente-llave.pem"))
        self._arrancar_agente()                                   # mismo id, otro certificado
        S.CONOCIDOS.actualizar_ip(id_ag, "127.0.0.1", self.puerto)
        intentos = []
        validar = self.estado["pcs"].validar
        self.estado["pcs"].validar = lambda c: intentos.append(c) or validar(c)
        st, r = self._llamar("POST", "/api/login", {"modo": "agente", "id": id_ag})
        self.assertTrue(r.get("huella"), r)
        self.assertTrue(r["error"].startswith("Peligro"))
        self.assertEqual(intentos, [])                            # la credencial nunca salio
        self.assertIsNone(S.SESION._pw)

    def test_ip_cambiada(self):
        id_ag = self._emparejar_y_entrar()
        S.SESION.usar(S.REMOTA)
        S.CONOCIDOS.actualizar_ip(id_ag, "127.0.0.2", self.puerto)   # ahi no contesta nadie
        visto = {"id": id_ag, "nombre": "PC-SALA", "ip": "127.0.0.1", "puerto": self.puerto, "codigo_abierto": False}
        with mock.patch.object(S, "buscar_agentes", return_value=[visto]):
            st, r = self._llamar("POST", "/api/login", {"modo": "agente", "id": id_ag})
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(S.CONOCIDOS.obtener(id_ag)["ip"], "127.0.0.1")

    def test_respuesta_falsa_se_ignora(self):
        id_ag = self._emparejar_y_entrar()
        S.SESION.usar(S.REMOTA)
        app2 = types.SimpleNamespace(Manejador=_FalsoManejador, DATOS=os.path.join(self.tmp, "falso"), VERSION="9.9.9",
                                     RESPALDO_OK=S.RESPALDO_OK, SESION=None, anotar=lambda t: None)
        srv2, _ = agente.crear_servidor(app2, app2.DATOS, puerto=0, host="127.0.0.1")   # otro equipo: otro certificado
        threading.Thread(target=srv2.serve_forever, daemon=True).start()
        self.addCleanup(srv2.server_close)
        self.addCleanup(srv2.shutdown)
        S.CONOCIDOS.actualizar_ip(id_ag, "127.0.0.2", self.puerto)       # ahi no contesta nadie
        falsa = {"id": id_ag, "ip": "127.0.0.1", "puerto": srv2.server_address[1]}
        buena = {"id": id_ag, "ip": "127.0.0.1", "puerto": self.puerto}
        with mock.patch.object(S, "buscar_agentes", return_value=[falsa, buena]):
            st, r = self._llamar("POST", "/api/login", {"modo": "agente", "id": id_ag})
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(S.SESION.puerto, self.puerto)
        S.SESION.usar(S.REMOTA)
        S.CONOCIDOS.actualizar_ip(id_ag, "127.0.0.2", self.puerto)
        with mock.patch.object(S, "buscar_agentes", return_value=[falsa]):
            st, r = self._llamar("POST", "/api/login", {"modo": "agente", "id": id_ag})
        self.assertTrue(r.get("huella"), r)                       # solo contesto la falsa: PELIGRO
        self.assertIsNone(S.SESION._pw)

    def test_apagada(self):
        id_ag = self._emparejar_y_entrar()
        S.SESION.usar(S.REMOTA)
        S.CONOCIDOS.actualizar_ip(id_ag, "127.0.0.2", self.puerto)
        with mock.patch.object(S, "buscar_agentes", return_value=[]):
            st, r = self._llamar("POST", "/api/login", {"modo": "agente", "id": id_ag})
        self.assertTrue(r.get("dormida"), r)
        self.assertIn("puede_prender", r)

    def test_quitado_vuelve_401(self):
        self._emparejar_y_entrar()
        self.assertTrue(self.estado["pcs"].quitar(S.CONFIG["id_pc"]))
        st, r = self._llamar("GET", "/api/estado")
        self.assertEqual((st, r), (401, {"error": "sin_acceso"}))
        self.assertIsNone(S.SESION._pw)
        self.assertNotIn("ultimo_agente", S.CONFIG)

    def test_en_pausa_no_se_olvida_la_pc(self):
        id_ag = self._emparejar_y_entrar()
        self.estado["pcs"].pausar(S.CONFIG["id_pc"], True)
        st, r = self._llamar("GET", "/api/estado")
        self.assertEqual((st, r), (401, {"error": "sin_acceso", "motivo": "pausa"}))
        self.assertIsNone(S.SESION._pw)
        self.assertEqual(S.CONFIG["ultimo_agente"], id_ag)
        st, r = self._llamar("POST", "/api/login", {"modo": "agente", "id": id_ag})
        self.assertEqual((st, r), (401, {"error": "sin_acceso", "motivo": "pausa"}))
        self.estado["pcs"].pausar(S.CONFIG["id_pc"], False)
        self.assertTrue(self._llamar("POST", "/api/login", {"modo": "agente", "id": id_ag})[1].get("ok"))

    def test_olvidar(self):
        id_ag = self._emparejar_y_entrar()
        st, r = self._llamar("POST", "/api/agente/olvidar", {"id": id_ag})
        self.assertEqual(r, {"ok": True})
        self.assertIsNone(S.CONOCIDOS.obtener(id_ag))
        self.assertIsNone(S.SESION._pw)
        self.assertNotIn("ultimo_agente", S.CONFIG)

    def test_un_solo_cerebro(self):
        shutil.copyfile(os.path.join(self.datos_agente, "agente-local.json"), S.AGENTE_LOCAL_F)
        s = S.elegir_sesion_inicial()
        self.assertIsInstance(s, S.SesionAgente)
        self.assertEqual((s.modo, s.id, s.modo_real, s._pw), ("agente", "local", "windows", ""))
        s.cerrar()
        with mock.patch.object(S, "PUEDE_WINDOWS", True):
            st, r = self._llamar("POST", "/api/login", {"modo": "windows"})
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(S.SESION.modo, "agente")                 # nunca una SesionWindows propia
        st, r = self._llamar("GET", "/api/ping")
        st, r = self._llamar("GET", "/api/sesion")
        self.assertEqual(r["agente"]["id"], "local")
        self.assertEqual(r["agente_local"], {"activo": True})
        # la PC del servidor sigue con su nombre y direcciones de siempre
        self.assertEqual(S.clave_servidor(), "windows" if S.SISTEMA == "windows" else "local")

    def _entrar_local(self):
        shutil.copyfile(os.path.join(self.datos_agente, "agente-local.json"), S.AGENTE_LOCAL_F)
        st, r = self._llamar("POST", "/api/login", {"modo": "agente", "id": "local"})
        self.assertTrue(r.get("ok"), r)

    def test_agente_local_reiniciado_sigue_con_acceso(self):
        self._entrar_local()
        self.estado["credencial_local"] = "n" * 43               # el agente se reinicio con otra credencial
        with open(S.AGENTE_LOCAL_F, encoding="utf-8") as f:
            d = json.load(f)
        d["credencial"] = "n" * 43
        with open(S.AGENTE_LOCAL_F, "w", encoding="utf-8") as f:
            json.dump(d, f)
        st, r = self._llamar("GET", "/api/estado")
        self.assertEqual((st, r), (200, {"salud": "OK", "query": ""}))
        self.assertEqual(S.SESION._credencial, "n" * 43)

    def test_agente_local_sin_credencial_nueva_401(self):
        self._entrar_local()
        self.estado["credencial_local"] = "n" * 43               # agente-local.json sigue con la vieja
        st, r = self._llamar("GET", "/api/estado")
        self.assertEqual((st, r), (401, {"error": "sin_acceso"}))
        self.assertIsNone(S.SESION._pw)

    def test_huella_local_no_valida(self):
        with open(os.path.join(self.datos_agente, "agente-local.json"), encoding="utf-8") as f:
            d = json.load(f)
        intentos = []
        validar = self.estado["pcs"].validar
        self.estado["pcs"].validar = lambda c: intentos.append(c) or validar(c)
        for mala in ("zz" * 32, "abc", 12345, None):
            d["huella"] = mala
            with open(S.AGENTE_LOCAL_F, "w", encoding="utf-8") as f:
                json.dump(d, f)
            self.assertIsNone(S.elegir_sesion_inicial())          # no tumba main(), no conecta
        self.assertEqual(intentos, [])

    def test_reenvio_con_error_da_502(self):
        self._emparejar_y_entrar()
        with mock.patch.object(S.SesionAgente, "pedir", side_effect=AttributeError("otra sesion")):
            st, r = self._llamar("GET", "/api/estado")
        self.assertEqual((st, r), (502, {"error": "La PC del servidor no contesta. Revisa que esté prendida y en la misma red."}))

    def test_agentes_solo_para_la_ventana(self):
        self._emparejar_y_entrar()

        class DesdeAgente(S.Manejador):
            def _permitido(self):
                return True
        self.assertEqual(object.__new__(DesdeAgente)._info_sesion(True)["agentes"], [])
        self.assertEqual(len(object.__new__(S.Manejador)._info_sesion(True)["agentes"]), 1)

    def test_codigo_malo_con_ip_sin_red(self):
        with mock.patch.object(http.client.HTTPSConnection, "connect", side_effect=AssertionError("no debe conectar")), \
                mock.patch.object(S, "buscar_agentes", side_effect=AssertionError("no debe buscar")):
            st, r = self._llamar("POST", "/api/agente/emparejar", {"codigo": "12 345", "ip": "127.0.0.1", "puerto": self.puerto})
        self.assertEqual((st, r), (400, {"error": "El código tiene 6 números."}))

    def test_sin_agente_local(self):
        self.assertIsNone(S.elegir_sesion_inicial())

    def test_activar_linux_pide_pw(self):
        with mock.patch.object(S, "SISTEMA", "linux"):
            st, r = self._llamar("POST", "/api/agente/activar", {})
            self.assertEqual(r, {"pide_pw": True})
            st, r = self._llamar("POST", "/api/agente/activar", {"pw": "x"})
            self.assertIn("error", r)


class PruebaRootRealPorAgente(unittest.TestCase):
    """C1: acciones de root reales de servidor.py (que lanzan excepcion si falta la contrasena) por el agente de Linux.
    Se mira el codigo HTTP y la forma de verdad: el panel solo abre el cuadro de contrasena si recibe 200 con pide_pw_root."""
    PW = "clave-linux"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.llamadas = []
        prueba = self

        class _Base(S.SesionLocal):
            def ejecutar(self, comando, entrada=None, timeout=60):
                prueba.llamadas.append((comando, entrada))
                if "sudo -k -S" in comando:
                    if entrada and entrada.startswith(prueba.PW + "\n"):
                        return 0, '{"ok": true}\n', ""
                    return 1, "", "sudo: Sorry, try again.\nsudo: 1 incorrect password attempt\n"
                if comando.startswith("printf"):
                    return 0, "/home/nova", ""
                return 0, "", ""

        self.sesion = agente.SesionLocalAgente(types.SimpleNamespace(SesionLocal=_Base))
        self.sesion.usuario = "nova"
        self.parches = [mock.patch.object(S, "LOG_F", os.path.join(self.tmp, "acciones.log")),
                        mock.patch.object(S, "estado_instalacion", return_value={"carpeta": False, "servicio": False, "instalando": False, "puede": True})]
        for p in self.parches:
            p.start()
        S.SESION.usar(self.sesion)
        self.app = types.SimpleNamespace(Manejador=S.Manejador, DATOS=self.tmp, VERSION="9.9.9",
                                         RESPALDO_OK=S.RESPALDO_OK, SESION=self.sesion, anotar=lambda t: None)
        self.srv, self.estado = agente.crear_servidor(self.app, self.tmp, puerto=0, host="127.0.0.1")
        self.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        with open(os.path.join(self.tmp, "agente-local.json"), encoding="utf-8") as f:
            self.cred = json.load(f)["credencial"]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        S.SESION.usar(S.REMOTA)
        for p in reversed(self.parches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, cuerpo):
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        con = http.client.HTTPSConnection("127.0.0.1", self.puerto, context=ctx, timeout=10)
        try:
            con.request("POST", "/api/accion", body=json.dumps(cuerpo).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-BlockHost-Credencial": self.cred})
            r = con.getresponse()
            return r.status, json.loads(r.read())
        finally:
            con.close()

    def test_despertador_sin_pw_pide_con_200(self):
        st, r = self._post({"tipo": "despertador", "activo": True, "minutos": 30})
        self.assertEqual(st, 200, r)
        self.assertTrue(r["pide_pw_root"])
        self.assertIs(r["ok"], False)
        self.assertNotIn("error", r)                         # sin contrasena todavia: no es un error, solo se pide

    def test_despertador_pw_mala_pide_otra_vez(self):
        st, r = self._post({"tipo": "despertador", "activo": True, "minutos": 30, "pw_root": "mala"})
        self.assertEqual(st, 200, r)
        self.assertTrue(r["pide_pw_root"])
        self.assertEqual(r["error"], "La contraseña no es correcta.")

    def test_despertador_con_pw_funciona(self):
        st, r = self._post({"tipo": "despertador", "activo": True, "minutos": 30, "pw_root": self.PW})
        self.assertEqual(st, 200, r)
        self.assertTrue(r["ok"], r)
        self.assertNotIn("pide_pw_root", r)
        self.assertTrue(any("sudo -k -S" in c and "despertador.py --instalar nova 30" in c for c, _ in self.llamadas))
        self.assertFalse([c for c, _ in self.llamadas if self.PW in c])

    def test_crear_servidor_sin_pw_pide_con_200(self):
        cuerpo = {"tipo": "instalar_servidor", "servidor": "vanilla", "version": "1.21.4", "loader": "", "motd": "Hola",
                  "jugador": "", "dificultad": "normal", "modo": "survival", "max_jugadores": 10, "ram_mb": 2048,
                  "eula": True, "reemplazar": False}
        st, r = self._post(cuerpo)
        self.assertEqual(st, 200, r)
        self.assertTrue(r["pide_pw_root"])
        st, r = self._post({**cuerpo, "pw_root": self.PW})
        self.assertEqual(st, 200, r)
        self.assertTrue(r["ok"], r)
        self.assertNotIn("pide_pw_root", r)

    def test_error_normal_sin_root_sigue_igual(self):
        st, r = self._post({"tipo": "despertador", "activo": "si"})
        self.assertEqual((st, r), (400, {"error": S.OPCION_RARA}))


if __name__ == "__main__":
    unittest.main()
