"""Prueba de punta a punta: dos PCs (A = la del servidor, B = la otra) en este mismo equipo.

Cada "programa" es una copia propia de servidor.py con su carpeta de datos (LOCALAPPDATA/USERPROFILE
temporales), igual que si fueran procesos distintos:
  - A ventana: la ventana de BlockDeck en la PC del servidor (pulsa "activar" y luego "quitar").
  - A agente:  `BlockDeck --agente` de la PC del servidor (TLS en 127.0.0.1 + respuesta a busquedas).
  - B ventana: la otra PC (empareja por codigo buscando en la red y maneja el servidor).
Sin cambios reales en el sistema: el firewall y el arranque con Windows son falsos, el descubrimiento usa
un puerto UDP al azar solo hacia 127.0.0.1 y el servidor de Minecraft es falso (se anota el "start").

    cd app && python -m unittest pruebas.prueba_dos_pcs -v
"""
import functools
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(AQUI)
sys.path.insert(0, APP)
import agente  # noqa: E402
import descubrir  # noqa: E402
from pruebas import programa  # noqa: E402


def cargar_copia(carpeta):
    """Una copia nueva de servidor.py que calcula DATOS desde `carpeta` (como otro proceso en otra PC)."""
    os.makedirs(carpeta, exist_ok=True)
    antes = {k: os.environ.get(k) for k in ("LOCALAPPDATA", "USERPROFILE", "XDG_CONFIG_HOME", "HOME")}
    os.environ["LOCALAPPDATA"] = os.environ["USERPROFILE"] = os.environ["XDG_CONFIG_HOME"] = carpeta   # Windows y Linux
    if os.name != "nt":
        os.environ["HOME"] = carpeta
    try:
        mod = programa.cargar_copia()
    finally:
        for k, v in antes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    assert os.path.normcase(mod.DATOS).startswith(os.path.normcase(carpeta)), mod.DATOS
    return mod


class PruebaDosPCs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.a_ventana = cargar_copia(os.path.join(self.tmp, "A"))
        self.a_agente = cargar_copia(os.path.join(self.tmp, "A"))
        self.b = cargar_copia(os.path.join(self.tmp, "B"))
        self.mc = []                                   # lo que le llego al servidor de Minecraft (falso) de A
        self.srv_agente = self.anunciador = None
        self.ventanas = []
        self.parches = [
            mock.patch.object(self.a_ventana, "SISTEMA", "windows"),
            mock.patch.object(self.a_ventana, "_winsrv", lambda: self._winsrv_falso()),
            mock.patch.object(self.a_agente, "_mc_windows", self.mc.append),
        ]
        for p in self.parches:
            p.start()
        self.puerto_a = self._abrir_ventana(self.a_ventana)
        self.puerto_b = self._abrir_ventana(self.b)

    def tearDown(self):
        for m in (self.a_ventana, self.b):
            m.SESION.usar(m.REMOTA)
        for srv in self.ventanas:
            srv.shutdown()
            srv.server_close()
        if self.anunciador:
            self.anunciador.parar()
        if self.srv_agente:
            self.srv_agente.shutdown()
            self.srv_agente.server_close()
        for p in reversed(self.parches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---------- PC A: lo que haria Windows y `BlockDeck --agente` ----------
    def _winsrv_falso(self):
        prueba = self

        class WinsrvFalso:
            def poner_inicio_agente(self, si):
                pass                                    # nada en HKCU\...\Run

            def firewall_agente_ok(self):
                return True                             # como si ya estuviera abierto: no se toca el firewall

            def abrir_firewall(self):
                raise AssertionError("no debe tocar el firewall")

            def lanzar_agente(self):
                prueba._lanzar_agente()
        return WinsrvFalso()

    def _lanzar_agente(self):
        """Lo mismo que agente.main_agente, pero en 127.0.0.1, puerto TCP y UDP al azar, y sin bucle infinito."""
        app = self.a_agente
        app_sesion = app.SesionWindows()
        app_sesion.json_remoto = lambda args: {"salud": "OK", "pc": "A", "args": args}
        app.SESION.usar(app_sesion)
        self.srv_agente, self.estado = agente.crear_servidor(app, app.DATOS, puerto=0, host="127.0.0.1")
        threading.Thread(target=self.srv_agente.serve_forever, daemon=True).start()
        self.anunciador = descubrir.Anunciador(lambda ip: agente.contestar_busqueda(app, self.estado, ip), puerto=0)
        self.anunciador.iniciar()
        self.puerto_udp = self.anunciador._sock.getsockname()[1]

    # ---------- ventanas ----------
    def _abrir_ventana(self, mod):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), mod.Manejador)
        mod.PUERTO[0] = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.ventanas.append(srv)
        return mod.PUERTO[0]

    def _llamar(self, mod, metodo, ruta, cuerpo=None):
        con = http.client.HTTPConnection("127.0.0.1", mod.PUERTO[0], timeout=30)
        try:
            cab = {"X-Token": mod.TOKEN}
            if metodo == "POST":
                cab["Content-Type"] = "application/json"
            con.request(metodo, ruta, body=None if cuerpo is None else json.dumps(cuerpo).encode("utf-8"), headers=cab)
            r = con.getresponse()
            return r.status, json.loads(r.read() or b"{}")
        finally:
            con.close()

    # ---------- prueba ----------
    def test_emparejar_manejar_y_quitar(self):
        a, b = self.a_ventana, self.b
        # 1) A activa el acceso desde otras PCs: arranca el agente y da un codigo
        st, r = self._llamar(a, "POST", "/api/agente/activar", {})
        self.assertEqual(st, 200, r)
        self.assertTrue(r.get("ok"), r)
        self.assertIsNone(self.estado["codigos"].vigente())        # preparar la PC no deja un codigo abierto
        st, r = self._llamar(a, "POST", "/api/agente/invitar", {"permiso": "dueno"})
        codigo = r["codigo"]
        self.assertRegex(codigo, r"^\d{6}$")
        self.assertEqual(a.SESION.modo, "agente")                  # la ventana de A usa el agente (un solo cerebro)
        self.assertTrue(os.path.isfile(os.path.join(a.DATOS, "agente-local.json")))

        # 2) B escribe el codigo (con espacio) y encuentra a A buscando en la red (solo 127.0.0.1)
        buscar_local = functools.partial(descubrir.buscar, destinos=["127.0.0.1"], puerto=self.puerto_udp)
        with mock.patch.object(descubrir, "buscar", buscar_local):
            st, r = self._llamar(b, "POST", "/api/agente/emparejar", {"codigo": f"{codigo[:3]} {codigo[3:]}"})
        self.assertEqual(st, 200, r)
        self.assertTrue(r.get("ok") and r["espera"], r)
        self.assertEqual(r["id"], self.estado["id"])
        guardado = b.CONOCIDOS.obtener(r["id"])
        self.assertEqual((guardado["ip"], guardado["puerto"], guardado["huella"]),
                         ("127.0.0.1", self.estado["puerto"], self.estado["huella"]))
        self.assertIsNone(self.estado["codigos"].vigente())         # un solo uso

        # 3) hasta que A acepta, B espera y no se olvida de A
        entrar = {"modo": "agente", "id": self.estado["id"]}
        self.assertEqual(self._llamar(b, "POST", "/api/login", entrar), (401, {"error": "sin_acceso", "motivo": "espera"}))
        self.assertIsNotNone(b.CONOCIDOS.obtener(self.estado["id"]))
        p, = self._llamar(a, "GET", "/api/agente/invitacion")[1]["piden"]
        self.assertTrue(self._llamar(a, "POST", "/api/agente/aceptar", {"id": p["id"], "si": True})[1]["ok"])

        # B entra y maneja el servidor de A
        st, r = self._llamar(b, "POST", "/api/login", {"modo": "agente", "id": self.estado["id"]})
        self.assertEqual(st, 200, r)
        self.assertTrue(r.get("ok"), r)
        st, r = self._llamar(b, "GET", "/api/sesion")
        self.assertEqual((r["modo"], r["agente"]["modo_real"]), ("agente", "windows"))
        st, r = self._llamar(b, "GET", "/api/estado")
        self.assertEqual((st, r), (200, {"salud": "OK", "pc": "A", "args": "--json"}))
        st, r = self._llamar(b, "POST", "/api/accion", {"tipo": "servicio", "nombre": "minecraft", "accion": "start"})
        self.assertEqual(st, 200, r)
        self.assertEqual(self.mc, ["start"])                       # llego al Minecraft de A
        self.assertIn("Prendiendo", json.dumps(r, ensure_ascii=False))

        # copiar un respaldo de A en B: con el agente de verdad, no con uno de mentira
        nombre, casa = "novamc-2026-01-02_0400.tar.gz", os.path.join(self.tmp, "casa de A")
        os.makedirs(os.path.join(casa, "respaldos"))
        with open(os.path.join(casa, "respaldos", nombre), "wb") as f:
            f.write(b"mundo" * 1000)
        with mock.patch.object(self.a_agente.SESION._actual, "casa", casa), mock.patch.object(b, "COPIAS_PC", os.path.join(self.tmp, "copias de B")):
            st, r = self._llamar(b, "POST", "/api/accion", {"tipo": "copiar_respaldo", "archivo": nombre})
        self.assertEqual((st, r.get("ok")), (200, True), r)
        with open(os.path.join(self.tmp, "copias de B", nombre), "rb") as f:
            self.assertEqual(f.read(), b"mundo" * 1000)

        # 4) A ve a B en su lista y le quita el acceso
        st, r = self._llamar(a, "GET", "/api/agente/pcs")
        ids = [pc["id"] for pc in r["pcs"]]
        self.assertEqual(ids, [b.CONFIG["id_pc"]])
        st, r = self._llamar(a, "POST", "/api/agente/quitar", {"id": b.CONFIG["id_pc"]})
        self.assertEqual((st, r), (200, {"ok": True}))

        # 5) B ya no tiene acceso
        st, r = self._llamar(b, "GET", "/api/estado")
        self.assertEqual((st, r), (401, {"error": "sin_acceso"}))
        self.assertIsNone(b.SESION._pw)
        st, r = self._llamar(b, "POST", "/api/login", {"modo": "agente", "id": self.estado["id"]})
        self.assertEqual((st, r), (401, {"error": "sin_acceso"}))
        self.assertEqual(self.mc, ["start"])

        # 6) otra invitacion, pero esta vez A dice que no: B se olvida de A
        codigo = self._llamar(a, "POST", "/api/agente/invitar", {"permiso": "mirar"})[1]["codigo"]
        with mock.patch.object(descubrir, "buscar", buscar_local):
            self._llamar(b, "POST", "/api/agente/emparejar", {"codigo": codigo})
        p, = self._llamar(a, "GET", "/api/agente/invitacion")[1]["piden"]
        self._llamar(a, "POST", "/api/agente/aceptar", {"id": p["id"], "si": False})
        self.assertEqual(self._llamar(b, "POST", "/api/login", entrar), (401, {"error": "sin_acceso", "motivo": "rechazada"}))
        self.assertIsNone(b.CONOCIDOS.obtener(self.estado["id"]))


if __name__ == "__main__":
    unittest.main()
