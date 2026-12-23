"""Centro de seguridad: cada punto inseguro se detecta, se arregla con su boton y vuelve a salir bien. Y el PIN tapa la app de verdad."""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402

INSEGURO = "white-list=false\nonline-mode=false\nenable-rcon=true\nrcon.password=corta\nserver-port=1\nrcon.port=1\nmotd=Hola\n"


class PruebaServidorInseguro(unittest.TestCase):
    """Con archivos de verdad en una carpeta aparte, y los mismos programas que corren en la PC del servidor."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.casa, self.dir = t.name, os.path.join(t.name, "minecraft-server")
        os.makedirs(os.path.join(self.dir, "mods"))
        with open(os.path.join(self.dir, "server.properties"), "w", encoding="utf-8") as f:
            f.write(INSEGURO)
        with open(os.path.join(self.dir, "ops.json"), "w", encoding="utf-8") as f:
            json.dump([{"name": n} for n in ("Ana", "Beto", "Cami", "Dani")], f)

    def python(self, *args):
        r = subprocess.run([sys.executable, *args], cwd=S.MINIPC, capture_output=True, timeout=60,
                           env={**os.environ, "HOME": self.casa, "USERPROFILE": self.casa, "PYTHONIOENCODING": "utf-8"})
        return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace")

    def revisar(self):
        codigo, out, err = self.python("-c", "import json, novamc; print(json.dumps(novamc.revisar_servidor()))")
        self.assertEqual(codigo, 0, err)
        return {p["id"]: S._con_solucion(p) for p in json.loads(out)}

    def arreglar(self, punto):
        a = punto["arreglo"]["accion"]
        sesion = mock.Mock(modo="windows", ejecutar=lambda orden, timeout=0: self.python("mundos_mods.py", *orden.split("mundos_mods.py ")[1].split()))
        with mock.patch.object(S, "SESION", sesion), mock.patch.object(S, "anotar"), mock.patch.object(S, "_winsrv", lambda: mock.Mock(DIR=self.dir)), \
                mock.patch.object(S, "_rcon", side_effect=RuntimeError(S.RCON_APAGADO)):
            if a["tipo"] == "ajustes_servidor":
                self.assertTrue(punto["arreglo"]["reinicio"])
                return S._poner_props(a["cambios"], lambda paso: None)
            return S.accion(a)

    def test_se_detecta_se_arregla_y_sale_bien(self):
        antes = self.revisar()
        self.assertEqual({i for i, p in antes.items() if p["ok"] is False}, {"whitelist", "online_mode", "rcon", "operadores", "respaldos", "respaldo_usb"})
        for i in ("whitelist", "online_mode", "rcon"):
            self.arreglar(antes[i])
            self.assertIs(self.revisar()[i]["ok"], True, i)
        with open(os.path.join(self.dir, "server.properties"), encoding="utf-8") as f:
            self.assertIn("motd=Hola", f.read())
        self.assertEqual(antes["operadores"]["arreglo"]["ir"], "jugadores/roles")
        self.assertEqual(antes["respaldos"]["arreglo"]["accion"], {"tipo": "respaldo_ahora"})

    def test_desde_la_app_no_se_pueden_aceptar_cuentas_sin_comprar(self):
        codigo, out, _ = self.python("mundos_mods.py", "props", "online-mode=false")
        self.assertNotEqual((codigo, json.loads(out)["ok"]), (0, True))


class PruebaWindows(unittest.TestCase):
    def test_firewall_y_consola(self):
        pc = {"firewall": False, "consola": False, "encerrado": False}
        w = mock.Mock(firewall_encendido=lambda: pc["firewall"], consola_cerrada=lambda: pc["consola"],
                      prender_firewall=lambda: pc.update(firewall=True), cerrar_consola=lambda: pc.update(consola=True),
                      NOVA="", _leer_json=lambda ruta, defecto: {"encerrado": True}, opciones=lambda: pc, guardar_opciones=pc.update)
        with mock.patch.object(S, "SESION", mock.Mock(modo="windows", json_remoto=lambda a: [])), mock.patch.object(S, "anotar"), \
                mock.patch.object(S, "_winsrv", lambda: w), mock.patch.object(S, "_otras_pcs", lambda: {"id": "otras_pcs", "ok": True}):
            malos = [p for p in S.seguridad_completa() if p["ok"] is False]
            self.assertEqual([p["id"] for p in malos], ["firewall", "rcon_local", "encierro"])
            for p in malos:
                self.assertEqual(S.accion(p["arreglo"]["accion"])[0], 0)
            self.assertEqual([p for p in S.seguridad_completa() if not p["ok"]], [])
            with self.assertRaises(ValueError):
                S.accion({"tipo": "arreglar", "id": "ssh_ajustes"})       # los arreglos de Linux no corren en Windows

    @unittest.skipUnless(os.name == "nt", "el registro es de Windows")
    def test_lee_el_firewall_de_verdad(self):
        self.assertIn(S._winsrv().firewall_encendido(), (True, False, None))

    def test_consola_cerrada(self):
        w = S._winsrv()
        for props, tipo, reglas, cerrada in (({"enable-rcon": "false"}, "fabric", set(), True), ({"enable-rcon": "true"}, "fabric", set(), False),
                                             ({"enable-rcon": "true"}, "fabric", {25575}, True), ({"enable-rcon": "true", "rcon.ip": "127.0.0.1"}, "paper", set(), True),
                                             ({"enable-rcon": "true", "rcon.ip": "127.0.0.1"}, "fabric", set(), False)):
            with mock.patch.object(w, "_props", lambda p=props: p), mock.patch.object(w, "_leer_json", lambda *a, t=tipo: {"servidor": {"tipo": t}}), \
                    mock.patch.object(w, "_puerto_rcon", lambda: 25575), mock.patch.object(w, "reglas_firewall", lambda n, r=reglas: r):
                self.assertIs(w.consola_cerrada(), cerrada, (props, tipo, reglas))


class PruebaClavesLinux(unittest.TestCase):
    """nube.json y alertas.json, lejos de los mods (minipc/privado.py)."""
    TAPADO = "FragmentPath=/etc/systemd/system/minecraft.service\nPrivateUsers=yes\nInaccessiblePaths=-/home/ana/.ssh -/home/ana/BlockHost\nTemporaryFileSystem=\n"

    def ver(self, sale):
        sesion = mock.Mock(modo="remoto", usuario="ana", servicio="minecraft", ejecutar=lambda orden: (0, sale, ""))
        with mock.patch.object(S, "SESION", sesion):
            return S._claves()

    def test_dice_como_esta(self):
        dentro = self.TAPADO.replace(" -/home/ana/BlockHost", "").replace("FileSystem=", "FileSystem=/home/ana/BlockHost:ro")
        for sale, ok in ((self.TAPADO, True), (dentro, True), (self.TAPADO + "FALTA_REINICIAR\n", None), (self.TAPADO.replace("Users=yes", "Users=no"), False),
                         (self.TAPADO.replace("ana/BlockHost", "ana/BlockHost/nube.json"), False)):
            p, = self.ver(sale)
            self.assertIs(p["ok"], ok, sale)
            self.assertEqual("arreglo" in p, ok is False)
        self.assertEqual(self.ver("FragmentPath=\nPrivateUsers=no\n"), [])          # sin servidor no hay nada que decir

    def test_una_caida_con_codigo_1_no_puede_contar_como_apagado(self):
        def ver(codigos):
            dice = f"Restart=on-failure\nStartLimitBurst=4\nStartLimitIntervalUSec=5min\nSuccessExitStatus={codigos}\n"
            sesion = mock.Mock(modo="remoto", usuario="ana", servicio="minecraft", root=lambda orden: (1, "", ""), sh=str, en_servidor=str,
                               ejecutar=lambda orden: (0, dice if "-p Restart" in orden else "", ""))
            with mock.patch.object(S, "SESION", sesion), mock.patch.object(S, "estado_instalacion", lambda: {"servidor": None}):
                return next(p for p in S._puntos_linux() if p["id"] == "caidas")["ok"]
        self.assertEqual([ver("143"), ver(""), ver("0 1 143")], [True, True, False])
        self.assertIn("SuccessExitStatus=\\nSuccessExitStatus=143", S.ARREGLOS["caidas"][1])

    def test_el_boton_lo_arregla(self):
        ordenes = []
        sesion = mock.Mock(modo="remoto", usuario="ana", servicio="minecraft", en_servidor=lambda: "mi casa/minecraft-server",
                           root=lambda orden: (ordenes.append(orden), (0, "Listo.", ""))[1])
        with mock.patch.object(S, "SESION", sesion), mock.patch.object(S, "anotar"):
            self.assertEqual(S.accion(S._con_solucion({"arreglo": "claves"})["arreglo"]["accion"]), (0, "Listo."))
        self.assertEqual(ordenes, ["python3 /home/ana/BlockHost/privado.py --proteger /home/ana 'mi casa/minecraft-server' minecraft"])
        self.assertIn("privado.py", S.ARCHIVOS_REMOTOS)


class PruebaOtrasPCs(unittest.TestCase):
    def test_solo_cuentan_las_que_pueden_todo(self):
        pcs = [{"id": "local", "nombre": "yo", "permiso": "dueno"}, {"id": "a", "nombre": "PC-DE-ANA", "permiso": "dueno"}, {"id": "b", "nombre": "PC-B", "permiso": "mirar"}]
        for lista, ok, dice in ((pcs, None, "PC-DE-ANA"), (pcs[:1], True, "Solo esta PC")):
            with mock.patch.object(S, "PCsConAcceso", lambda ruta, x=lista: mock.Mock(lista=lambda: x)):
                p = S._otras_pcs()
            self.assertIs(p["ok"], ok)
            self.assertIn(dice, p["detalle"])
            self.assertNotIn("PC-B", p["detalle"])


class PruebaPin(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for nombre, valor in (("PIN_F", os.path.join(t.name, "pin.json")), ("_bloqueada", [False]), ("anotar", lambda *a: None)):
            p = mock.patch.object(S, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def test_poner_bloquear_y_abrir(self):
        for malo in ("", "123", "123456789", "12a4", None, 1234):
            with self.assertRaises(ValueError):
                S.usar_pin({"op": "poner", "nuevo": malo})
        self.assertEqual(S.usar_pin({"op": "bloquear"}), {"hay": False, "bloqueada": False})        # sin PIN no hay nada que bloquear
        self.assertEqual(S.usar_pin({"op": "poner", "nuevo": "4821"}), {"hay": True, "bloqueada": False})
        with open(S.PIN_F, encoding="utf-8") as f:
            self.assertNotIn("4821", f.read())
        self.assertTrue(S.usar_pin({"op": "bloquear"})["bloqueada"])
        with self.assertRaises(ValueError):
            S.usar_pin({"op": "abrir", "pin": "0000"})
        self.assertTrue(S.bloqueada())
        self.assertFalse(S.usar_pin({"op": "abrir", "pin": "4821"})["bloqueada"])

    def test_cambiar_o_quitar_pide_el_de_ahora(self):
        S.usar_pin({"op": "poner", "nuevo": "4821"})
        for d in ({"op": "poner", "nuevo": "9999"}, {"op": "quitar"}, {"op": "quitar", "pin": "9999"}):
            with self.assertRaises(ValueError):
                S.usar_pin(d)
        S.usar_pin({"op": "poner", "nuevo": "9999", "pin": "4821"})
        self.assertFalse(S.usar_pin({"op": "quitar", "pin": "9999"})["hay"])

    def test_muchos_intentos_hacen_esperar_aunque_se_reinicie(self):
        S.usar_pin({"op": "poner", "nuevo": "4821"})
        for _ in range(S.INTENTOS_LIBRES):
            with self.assertRaisesRegex(ValueError, "no es"):
                S.usar_pin({"op": "abrir", "pin": "0000"}, ahora=1000)
        with self.assertRaisesRegex(ValueError, "Espera"):        # ni con el bueno: la espera vive en el archivo
            S.usar_pin({"op": "abrir", "pin": "4821"}, ahora=1030)
        self.assertFalse(S.usar_pin({"op": "abrir", "pin": "4821"}, ahora=1000 + S.ESPERA_S + 1)["bloqueada"])

    def pedir(self, clase, metodo, ruta, cuerpo=None):
        srv = S.ServidorLocal(("127.0.0.1", 0), clase)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()
        try:
            with mock.patch.object(S, "PUERTO", [srv.server_address[1]]):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
                c.request(metodo, ruta, json.dumps(cuerpo) if cuerpo is not None else None, {"X-Token": S.TOKEN, "Content-Type": "application/json"})
                r = c.getresponse()
                return r.status, r.read()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_bloqueada_el_programa_no_contesta_nada(self):
        S.usar_pin({"op": "poner", "nuevo": "4821"})
        S.usar_pin({"op": "bloquear"})
        for metodo, ruta, cuerpo in (("GET", "/api/sesion", None), ("GET", "/api/registro", None), ("POST", "/api/accion", {"tipo": "servicio"}),
                                     ("POST", "/api/login", {"modo": "windows"}), ("GET", "/api/sesion?x=/api/pin", None)):
            self.assertEqual(self.pedir(S.Manejador, metodo, ruta, cuerpo)[0], 423, ruta)
        self.assertEqual(self.pedir(S.Manejador, "GET", "/")[0], 200)                  # la pagina que pide el PIN si sale
        self.assertEqual(self.pedir(S.Manejador, "POST", "/api/pin", {"op": "abrir", "pin": "4821"})[0], 200)
        self.assertEqual(self.pedir(S.Manejador, "GET", "/api/sesion")[0], 200)

    def test_las_otras_pcs_no_usan_este_pin(self):
        S.usar_pin({"op": "poner", "nuevo": "4821"})
        S.usar_pin({"op": "bloquear"})

        class Agente(S.Manejador):
            def _permitido(self):
                return True
        self.assertEqual(self.pedir(Agente, "GET", "/api/sesion")[0], 200)
        self.assertEqual(self.pedir(Agente, "POST", "/api/pin", {"op": "abrir", "pin": "4821"})[0], 404)


class PruebaLargoMalo(unittest.TestCase):
    """Un Content-Length negativo o que no es un numero se rechaza: con -1, leer el cuerpo esperaria hasta que la otra punta cierre."""
    def setUp(self):
        self.srv = S.ServidorLocal(("127.0.0.1", 0), S.Manejador)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        for nombre, valor in (("PUERTO", [self.srv.server_address[1]]), ("anotar", lambda *a: None)):
            p = mock.patch.object(S, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def _mandar(self, ruta, tipo, largo):
        import socket
        with socket.create_connection(("127.0.0.1", self.srv.server_address[1]), timeout=5) as s:
            s.sendall(f"POST {ruta} HTTP/1.1\r\nHost: 127.0.0.1:{self.srv.server_address[1]}\r\nX-Token: {S.TOKEN}\r\n"
                      f"Content-Type: {tipo}\r\nContent-Length: {largo}\r\n\r\n{{}}".encode())       # sin cerrar: con -1 se quedaria esperando
            return s.recv(300).split(b"\r\n", 1)[0]

    def test_negativo_o_sin_numero_es_400(self):
        sesion = mock.Mock(modo="windows", _pw="")
        for ruta, tipo in (("/api/accion", "application/json"), ("/api/modpack/archivo", "application/octet-stream")):
            for modo in ("windows", "agente"):
                for largo in ("-1", "-99999", "abc", "1e3"):
                    with self.subTest(ruta=ruta, modo=modo, largo=largo), mock.patch.object(S, "SESION", sesion), \
                            mock.patch.object(S, "POR_LA_RED", {"/api/modpack/archivo": 100}):
                        sesion.modo = modo
                        self.assertIn(b" 400 ", self._mandar(ruta, tipo, largo) + b" ")


class PruebaIconosSoloDeModrinth(unittest.TestCase):
    """Un icono de cdn.modrinth.com no puede mandar a la app a otro sitio (de la red de casa, por ejemplo)."""
    def test_solo_sigue_redirecciones_dentro_de_modrinth(self):
        import urllib.request
        import imagenes
        req = urllib.request.Request("https://cdn.modrinth.com/data/abc/icon.png")
        manejador = imagenes._SoloModrinth()
        for afuera in ("https://192.168.1.1/x.png", "http://cdn.modrinth.com/data/a/x.png", "https://cdn.modrinth.com.evil.io/x.png", "file:///etc/passwd"):
            with self.subTest(afuera):
                self.assertIsNone(manejador.redirect_request(req, None, 302, "Found", {}, afuera))
        self.assertIsNotNone(manejador.redirect_request(req, None, 302, "Found", {}, "https://cdn.modrinth.com/data/abc/otro.png"))
        imagenes.IMAGENES.clear()
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("sigue cualquier redireccion")), \
                mock.patch.object(imagenes, "_ABRIR", side_effect=OSError("sin red")) as abrir:
            self.assertEqual(imagenes.imagen_modrinth("https://cdn.modrinth.com/data/abc/icon2.png"), "")
        abrir.assert_called_once()


if __name__ == "__main__":
    unittest.main()
