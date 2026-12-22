"""Fase 37: botones con tus comandos y avisos a Discord o a esta PC. Discord es un servidor de mentira en esta misma PC."""
import http.client
import json
import os
import shutil
import ssl
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import agente  # noqa: E402
from pruebas.prueba_dos_pcs import cargar_copia  # noqa: E402

SECRETO = "Abc-123_" * 8 + "XyZ9"
ENLACE = "https://discord.com/api/webhooks/123456789012345678/" + SECRETO


def estado(activo=True, dentro=None, caidas=0, hace=100, jugadores=(), servicio="", quieren=(), respaldo="novamc-2026-01-01_0400.tar.gz", dias=0.0, pid=70):
    dentro = activo if dentro is None else dentro
    return {"servicios": {"minecraft": {"activo": activo, "estado": servicio or ("active (running)" if activo else "inactive (dead)"), "reinicios": caidas,
                                        "activo_s": hace if activo else None, "pid": pid if activo else None}},
            "minecraft": {"estado": {"en_linea": dentro, "jugadores": len(jugadores), "nombres": list(jugadores)},
                          "quieren": {"lista": [{"nombre": n, "hace_s": 5} for n in quieren], "total": len(quieren)}},
            "respaldos": {"ultimo": "/home/ana/respaldos/" + respaldo, "dias_desde_ultimo": dias}}


class ConCopia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.S = cargar_copia(os.path.join(self.tmp, "A"))
        self.A = self.S.modulos["avisos"]
        self.addCleanup(lambda: self.A.ESTADO["lock"] and self.A.ESTADO["lock"].close())
        sesion = self.S.SesionWindows()
        sesion.json_remoto = lambda args: self.vistazo
        self.S.SESION.usar(sesion)
        self.vistazo = estado()

    def escrito(self):
        """Todo lo que el programa dejo en su carpeta, menos el archivo del secreto."""
        texto = ""
        for raiz, _, archivos in os.walk(self.tmp):
            for a in archivos:
                if a != "avisos.json" and not a.endswith(".lock"):
                    with open(os.path.join(raiz, a), encoding="utf-8", errors="replace") as f:
                        texto += f.read()
        return texto


class PruebaVigia(unittest.TestCase):
    def pasar(self, *vistazos, cada=15):
        from pruebas.programa import S
        v = S.modulos["avisos"].Vigia()
        return [[t if not d else f"{t} {d}" for t, d in v.mirar(e, i * cada)] for i, e in enumerate(vistazos)]

    def test_cada_cosa_se_dice_una_sola_vez(self):
        nada, no = [], estado(False)
        casos = {
            "lo que ya estaba no es noticia": ([estado(jugadores=["Ana"])] * 3, [nada, nada, nada]),
            "prender": ([no, estado(dentro=False, hace=5), estado(hace=20), estado(hace=35)], [nada, nada, ["prendio"], nada]),
            "apagar": ([estado(), no, no, no], [nada, nada, ["apago"], nada]),
            "reiniciar": ([estado(), no, estado(dentro=False, hace=5), estado(hace=20)], [nada, nada, nada, ["prendio"]]),
            "reiniciar muy rapido": ([estado(hace=900), estado(hace=9, pid=71)], [nada, ["prendio"]]),
            "la PC corrige su reloj": ([estado(hace=900), estado(hace=2), estado(hace=17)], [nada, nada, nada]),
            "no se pudo leer el proceso": ([estado(), estado(hace=None, pid=None), estado()], [nada, nada, nada]),
            "se ve apagado un momento pero contesta": ([estado(), estado(False, dentro=True, servicio="failed (failed)"), estado()], [nada, nada, nada]),
            "reinicia y entre medio no se pudo leer": ([estado(), estado(hace=None, pid=None), estado(hace=3, pid=71)], [nada, nada, ["prendio"]]),
            "va lento y no contesta": ([estado(), estado(dentro=False, hace=115), estado(hace=130)], [nada, nada, nada]),
            "se cae y vuelve": ([estado(), estado(False, servicio="failed (failed)"), estado(dentro=False, hace=3, caidas=1), estado(hace=20, caidas=1), estado(hace=400)],
                                [nada, ["cayo"], nada, ["prendio"], nada]),
            "se cae y se queda apagado": ([estado(), estado(False, servicio="failed (failed)"), estado(False, caidas=1, servicio="failed (failed)"), no, no],
                                          [nada, ["cayo"], nada, nada, nada]),
            "se cae sin que se vea apagado": ([estado(hace=900, caidas=2), estado(hace=5, caidas=3, pid=71)], [nada, ["cayo", "prendio"]]),
            "entra alguien": ([estado(), estado(jugadores=["Ana"]), estado(jugadores=["Ana"]), estado(jugadores=["Ana", ".Beto"])], [nada, ["entro Ana"], nada, ["entro .Beto"]]),
            "sale y vuelve enseguida": ([estado(jugadores=["Ana"]), estado(), estado(jugadores=["Ana"])], [nada, nada, nada]),
            "un nombre raro": ([estado(), estado(jugadores=["Anonymous Player", "@everyone"])], [nada, nada]),
            "quiere entrar y no esta en la lista": ([estado(), estado(quieren=["Leo"]), estado(quieren=["Leo"]), estado(), estado(quieren=["LEO", "Ana"])], [nada, ["quiere Leo"], nada, nada, ["quiere Ana"]]),
            "quiso entrar antes de que se vigilara": ([estado(quieren=["Leo"]), estado(quieren=["Leo"])], [nada, nada]),
            "un programa prueba cien nombres": ([estado(), estado(quieren=[f"Bot{i}" for i in range(50)]), estado(quieren=[f"Bot{i}" for i in range(50, 100)])], [nada, ["quiere Bot0", "quiere Bot1", "quiere Bot2"], nada]),
            "un nombre que no es de Minecraft": ([estado(), estado(quieren=["@everyone", "a b", "x" * 17])], [nada, nada]),
            "un BlockHost anterior no lo dice": ([estado(), {**estado(), "minecraft": {"estado": estado()["minecraft"]["estado"]}}], [nada, nada]),
            "respaldo": ([estado(), estado(respaldo="novamc-2026-01-02_0400.tar.gz"), estado(respaldo="novamc-2026-01-02_0400.tar.gz")], [nada, ["respaldo"], nada]),
            "borrar el ultimo respaldo": ([estado(respaldo="novamc-2026-01-02_0400.tar.gz"), estado(dias=1.0)], [nada, nada]),
        }
        for nombre, (vistazos, dicho) in casos.items():
            with self.subTest(nombre):
                self.assertEqual(self.pasar(*vistazos), dicho)

    def test_quien_vuelve_mas_tarde_si_se_anuncia(self):
        self.assertEqual(self.pasar(estado(jugadores=["Ana"]), estado(), estado(jugadores=["Ana"]), cada=700)[2], ["entro Ana"])

    def test_con_mucha_gente_no_se_inventa_quien_entro(self):
        e = estado(jugadores=["Ana", "Beto"])
        e["minecraft"]["estado"]["jugadores"] = 30          # Minecraft solo dice unos cuantos, y cada vez otros
        self.assertEqual(self.pasar(estado(), e), [[], []])


class PruebaDiscord(ConCopia):
    def setUp(self):
        super().setUp()
        self.recibido, self.responde = [], (204, {})
        prueba = self

        class Falso(BaseHTTPRequestHandler):
            def do_POST(self):
                prueba.recibido.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                codigo, cabeceras = prueba.responde
                self.send_response(codigo)
                for k, v in cabeceras.items():
                    self.send_header(k, v)
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.aqui = f"http://127.0.0.1:{srv.server_address[1]}"
        real = urllib.request.Request
        p = mock.patch.object(self.A.urllib.request, "Request", lambda url, *a: real(url.replace("https://discord.com", self.aqui), *a))
        p.start()
        self.addCleanup(p.stop)

    def conectar(self, **extra):
        self.assertEqual(self.S.accion({"tipo": "avisos_guardar", "discord": ENLACE, "cuando": ["prendio", "cayo", "entro"], **extra})[0], 0)

    def vueltas(self, *vistazos):
        vigias = {}
        for self.vistazo in vistazos:
            vigias = self.A.una_vuelta(vigias)
        return [c["content"] for _, c in self.recibido]

    def test_cada_evento_manda_un_solo_aviso(self):
        self.conectar()
        dicho = self.vueltas(estado(False), estado(), estado(), estado(jugadores=["Ana_1"]), estado(jugadores=["Ana_1"]), estado(False), estado(False),
                             estado(respaldo="novamc-2026-01-09_0400.tar.gz"))
        self.assertEqual(dicho, ["El servidor ya está prendido.", "Ana\\_1 entró a jugar.", "El servidor ya está prendido."])          # apagar y respaldar no estan elegidos
        self.assertEqual(self.recibido[0][0], ENLACE.replace("https://discord.com", ""))
        self.assertEqual(self.recibido[0][1]["allowed_mentions"], {"parse": []})

    def test_en_ingles_y_con_el_nombre_del_servidor(self):
        self.conectar(idioma="en")
        self.S.guardar_proyecto({"nombre": "Los *primos*", "direcciones": []})
        self.assertEqual(self.vueltas(estado(False), estado()), ["Los \\*primos\\*: The server is on."])

    def test_dos_programas_en_la_misma_pc_avisan_una_vez(self):
        self.conectar()
        otra = cargar_copia(os.path.join(self.tmp, "A"))
        sesion = otra.SesionWindows()
        sesion.json_remoto = lambda args: self.vistazo
        otra.SESION.usar(sesion)
        mios, suyos = {}, {}
        for self.vistazo in (estado(False), estado(), estado()):
            mios, suyos = self.A.una_vuelta(mios), otra.modulos["avisos"].una_vuelta(suyos)
        self.assertEqual((len(self.recibido), suyos), (1, {}))

    def test_al_pasarse_al_agente_de_esta_pc_vigila_el_agente(self):
        """La ventana vigilaba; se prende el agente y ella pasa a usarlo: suelta el candado, o no avisaria nadie."""
        self.conectar()
        agente_pc = cargar_copia(os.path.join(self.tmp, "A"))
        sesion = agente_pc.SesionWindows()
        sesion.json_remoto = lambda args: self.vistazo
        agente_pc.SESION.usar(sesion)
        avisos = agente_pc.modulos["avisos"]
        self.addCleanup(lambda: avisos.ESTADO["lock"] and avisos.ESTADO["lock"].close())
        mios = self.A.una_vuelta({})
        self.assertEqual(avisos.una_vuelta({}), {})
        self.S.SESION.usar(mock.Mock(modo="agente", _pw="", ip="192.168.1.50", id="x1", id_servidor="principal"))
        self.assertEqual(self.A.una_vuelta(mios), {})
        suyos = {}
        for self.vistazo in (estado(False), estado()):
            suyos = avisos.una_vuelta(suyos)
        self.assertEqual(len(self.recibido), 1)

    def test_si_falla_no_se_repite_y_se_dice(self):
        self.conectar()
        self.responde = (500, {})
        self.assertEqual(len(self.vueltas(estado(False), estado(), estado())), 1)
        self.assertEqual(self.A.ver_avisos()["error"], "Discord no aceptó el aviso. Prueba otra vez.")

    def test_probar(self):
        with self.assertRaisesRegex(ValueError, "Primero conecta Discord"):
            self.S.accion({"tipo": "avisos_probar"})
        self.conectar()
        self.assertEqual(self.S.accion({"tipo": "avisos_probar"}), (0, "Aviso de prueba mandado a Discord."))
        self.assertEqual(len(self.recibido), 1)
        self.responde = (404, {})
        self.assertEqual(self.S.accion({"tipo": "avisos_probar"}), (1, "Discord ya no acepta ese enlace. Crea otro y conéctalo."))

    def test_un_desvio_no_se_lleva_el_secreto(self):
        self.conectar()
        self.responde = (307, {"Location": self.aqui + "/otro"})
        self.assertEqual(self.S.accion({"tipo": "avisos_probar"})[0], 1)
        self.assertEqual(len(self.recibido), 1)

    def test_solo_enlaces_de_discord(self):
        malos = ("http://discord.com/api/webhooks/123456789012345678/" + SECRETO, "https://discord.com.malo.net/api/webhooks/123456789012345678/" + SECRETO,
                 "https://discord.com@malo.net/api/webhooks/123456789012345678/" + SECRETO, "https://ptb.discord.com/api/webhooks/123456789012345678/" + SECRETO,
                 ENLACE + "?wait=true", ENLACE + "/../x", ENLACE + "\nHost: malo", "https://discord.com/api/webhooks/1/x", "file:///etc/passwd", "hola", 7, None, [ENLACE])
        for malo in malos:
            with self.subTest(malo), self.assertRaisesRegex(ValueError, "Ese enlace no es de Discord"):
                self.S.accion({"tipo": "avisos_guardar", "discord": malo})
        self.assertFalse(self.A.ver_avisos()["discord"])
        self.assertEqual(self.recibido, [])

    def test_el_enlace_nunca_sale_del_archivo(self):
        self.conectar()
        self.S.accion({"tipo": "avisos_probar"})
        self.responde = (404, {})
        self.S.accion({"tipo": "avisos_probar"})
        with mock.patch.object(self.A.urllib.request.OpenerDirector, "open", side_effect=OSError(f"no se pudo abrir {ENLACE}")):
            self.S.accion({"tipo": "avisos_probar"})
        visto = json.dumps(self.A.ver_avisos()) + json.dumps(self.A.ver_eventos()) + self.S.armar() + self.escrito()
        self.assertNotIn(SECRETO[:12], visto)
        ruta = os.path.join(self.S.DATOS, "avisos.json")
        if os.name != "nt":
            self.assertEqual(os.stat(ruta).st_mode & 0o777, 0o600)
        with open(ruta, "rb") as f:
            antes = f.read()
        with mock.patch.object(self.A.pareo, "_solo_usuario", return_value=False), self.assertRaisesRegex(RuntimeError, "no se guardó"):
            self.S.accion({"tipo": "avisos_guardar", "discord": ENLACE, "cuando": ["prendio"]})          # si no se puede cerrar el archivo, no se queda
        with open(ruta, "rb") as f:
            self.assertEqual(f.read(), antes)                  # lo de antes sigue entero, sin el cambio
        self.assertEqual([n for n in os.listdir(self.S.DATOS) if n.startswith("avisos.json.")], [])

    def test_quitar_discord_conserva_lo_elegido(self):
        self.conectar()
        self.S.accion({"tipo": "avisos_guardar", "discord": ""})
        self.assertEqual({k: v for k, v in self.A.ver_avisos().items() if k != "error"}, {"discord": False, "cuando": ["prendio", "cayo", "entro"]})
        self.assertEqual(self.vueltas(estado(False), estado()), [])

    def test_si_la_pc_de_linux_ya_avisa_de_las_caidas_no_se_repite(self):
        self.conectar()
        mirado = []
        self.S.SESION.usar(mock.Mock(modo="local", _pw="x", id_servidor="principal", json_remoto=lambda args: self.vistazo, ejecutar=lambda c: (mirado.append(c), (0, "", ""))[1]))
        self.assertEqual(self.vueltas(estado(), estado(False, servicio="failed (failed)")), [])
        self.assertEqual((len(mirado), self.A.ver_eventos()["eventos"][0]["tipo"]), (1, "cayo"))          # en las ventanas si sale


class PruebaEstaPC(ConCopia):
    def setUp(self):
        super().setUp()
        self.globos = []
        burbuja = self.S.modulos["burbuja"]
        for nombre, valor in (("mostrar", lambda *a: self.globos.append(a)), ("puede_avisar", lambda: True)):
            p = mock.patch.object(burbuja, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def test_salen_una_vez_y_solo_los_elegidos(self):
        self.A.usar_avisos_pc({"cuando": ["prendio", "entro", "inventado"], "idioma": "es"})
        self.assertEqual(self.A.ver_avisos_pc()["cuando"], ["prendio", "entro"])
        visto, vigias = self.A.mostrar_nuevos(None), {}
        for self.vistazo in (estado(False), estado(), estado(jugadores=["Ana"]), estado(False, servicio="failed (failed)")):
            vigias = self.A.una_vuelta(vigias)
            visto = self.A.mostrar_nuevos(visto)
        self.assertEqual(self.globos, [("BlockHost", "El servidor ya está prendido."), ("BlockHost", "Ana entró a jugar.")])
        self.assertEqual(self.A.mostrar_nuevos(visto), visto)

    def test_con_la_ventana_en_otra_pc_los_eventos_se_piden_alla(self):
        self.A.usar_avisos_pc({"cuando": ["cayo"], "idioma": "en"})
        r = {"vez": "a", "n": 7, "eventos": [{"n": 7, "tipo": "cayo", "dato": ""}]}
        pedidos = []
        self.S.SESION.usar(mock.Mock(modo="agente", _pw="", ip="192.168.1.50", id="x1", id_servidor="principal", pedir=lambda m, ruta, timeout: (pedidos.append(ruta), (200, "", json.dumps(r)))[1]))
        visto = self.A.mostrar_nuevos(None)          # lo de antes de abrir no se cuenta
        self.assertEqual((visto, self.globos), (("a", 7), []))
        r.update(n=8, eventos=[*r["eventos"], {"n": 8, "tipo": "cayo", "dato": ""}])
        self.A.mostrar_nuevos(visto)
        self.assertEqual((self.globos, set(pedidos)), ([("BlockHost", "The server crashed.")], {"/api/avisos/eventos"}))
        self.assertEqual(self.A.una_vuelta({}), {})          # vigila la otra PC, no esta

    def test_sin_nadie_que_quiera_avisos_no_se_mira_nada(self):
        self.S.SESION.json_remoto = mock.Mock(side_effect=AssertionError("no habia que mirar"))
        self.assertEqual(self.A.una_vuelta({}), {})
        self.assertIsNone(self.A.mostrar_nuevos(None))

    def test_probar(self):
        self.A.usar_avisos_pc({"probar": True, "idioma": "en"})
        self.assertEqual(self.globos, [("BlockHost", "This is how BlockHost notices will reach you.")])


@unittest.skipUnless(os.name == "nt", "el globo de Windows")
class PruebaGlobo(unittest.TestCase):
    def test_windows_acepta_el_icono(self):
        """Sin texto no sale ningun globo: solo se comprueba que Windows entiende lo que se le manda."""
        from pruebas.programa import S
        self.assertTrue(S.modulos["burbuja"]._en_windows("", "", 0.05))


class PruebaBotones(ConCopia):
    def setUp(self):
        super().setUp()
        self.mandados = []
        p = mock.patch.object(self.S, "_rcon", lambda c: self.mandados.append(c) or "Set the time to 1000")
        p.start()
        self.addCleanup(p.stop)

    def guardar(self, *botones):
        self.assertEqual(self.S.accion({"tipo": "botones_guardar", "botones": list(botones)})[0], 0)
        return self.S.ver_botones()["botones"]

    def test_manda_el_comando_exacto(self):
        exacto = 'tellraw @a {"text":"¡A  dormir!","color":"gold"}'
        b, otro = self.guardar({"nombre": "Dormir", "comando": "/" + exacto}, {"nombre": "Día", "comando": "time set day"})
        self.assertEqual(self.S.accion({"tipo": "boton", "id": b["id"], "comando": "op Malo"}), (0, "Set the time to 1000"))
        self.S.accion({"tipo": "boton", "id": otro["id"]})
        self.assertEqual(self.mandados, [exacto, "time set day"])

    def test_al_cambiarlo_sigue_siendo_el_mismo(self):
        b, = self.guardar({"nombre": "Día", "comando": "time set day"})
        self.assertEqual(self.guardar({**b, "comando": "time set noon"})[0]["id"], b["id"])
        self.S.accion({"tipo": "boton", "id": b["id"]})
        self.guardar()
        with self.assertRaisesRegex(ValueError, "ya no existe"):
            self.S.accion({"tipo": "boton", "id": b["id"]})
        self.assertEqual(self.mandados, ["time set noon"])

    def test_no_se_guarda_cualquier_cosa(self):
        bien = {"nombre": "a", "comando": "list"}
        for malo in ({"nombre": "", "comando": "list"}, {"nombre": "x" * 31, "comando": "list"}, {"nombre": "a", "comando": "/"}, {"nombre": "a", "comando": "list\nop Malo"},
                     {"nombre": "a", "comando": "x" * 301}, {"nombre": "a\x1b[1m", "comando": "list"}, "x", None):
            with self.subTest(malo), self.assertRaises(ValueError):
                self.S.accion({"tipo": "botones_guardar", "botones": [malo]})
        with self.assertRaisesRegex(ValueError, "Caben hasta 24"):
            self.S.accion({"tipo": "botones_guardar", "botones": [bien] * 25})
        self.assertEqual(self.S.ver_botones(), {"botones": []})
        self.assertEqual(len({b["id"] for b in self.guardar({**bien, "id": "00000000"}, {**bien, "id": "00000000"}, {**bien, "id": "../x"})}), 3)

    def test_desde_otra_pc_segun_su_permiso(self):
        """El agente de verdad: un Ayudante solo ve y toca los suyos; Solo mirar, ninguno; y nadie mas los cambia."""
        suyo, mio = self.guardar({"nombre": "Día", "comando": "time set day", "ayudante": True}, {"nombre": "Parar", "comando": "stop"})
        srv, e = agente.crear_servidor(self.S, self.S.DATOS, puerto=0, host="127.0.0.1")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        cred = {p: e["pcs"].agregar("pc" + p, p, p) for p in ("dueno", "ayudante", "mirar")}

        def llamar(quien, metodo, ruta, d=None):
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
            con = http.client.HTTPSConnection("127.0.0.1", srv.server_address[1], context=ctx, timeout=10)
            con.request(metodo, ruta, d and json.dumps(d), {"Content-Type": "application/json", agente.CABECERA: cred[quien]})
            r = con.getresponse()
            datos = json.loads(r.read())
            con.close()
            return r.status, datos
        self.assertEqual(llamar("ayudante", "GET", "/api/botones"), (200, {"botones": [{"id": suyo["id"], "nombre": "Día", "confirmar": False}]}))
        self.assertEqual(llamar("mirar", "GET", "/api/botones")[0], 403)
        self.assertEqual(len(llamar("dueno", "GET", "/api/botones")[1]["botones"]), 2)
        tocar = {(q, b["nombre"]): llamar(q, "POST", "/api/accion", {"tipo": "boton", "id": b["id"]})[0] for q in cred for b in (suyo, mio)}
        self.assertEqual(tocar, {("dueno", "Día"): 200, ("dueno", "Parar"): 200, ("ayudante", "Día"): 200, ("ayudante", "Parar"): 403, ("mirar", "Día"): 403, ("mirar", "Parar"): 403})
        self.assertEqual(self.mandados, ["time set day", "stop", "time set day"])
        for quien in ("ayudante", "mirar"):
            for d in ({"tipo": "botones_guardar", "botones": []}, {"tipo": "avisos_guardar", "discord": ENLACE}, {"tipo": "avisos_probar"}):
                self.assertEqual(llamar(quien, "POST", "/api/accion", d)[0], 403, (quien, d["tipo"]))
            self.assertEqual(llamar(quien, "GET", "/api/avisos")[0], 403)
            self.assertEqual(llamar(quien, "GET", "/api/avisos/eventos")[0], 200)
        self.assertEqual(llamar("dueno", "POST", "/api/accion", {"tipo": "avisos_guardar", "discord": ENLACE})[0], 200)
        self.assertNotIn(SECRETO[:12], json.dumps([llamar("dueno", "GET", r)[1] for r in ("/api/avisos", "/api/agente/bitacora", "/api/registro")]))
        self.assertEqual(llamar("dueno", "GET", "/api/avisos/pc")[0], 404)          # eso es de cada ventana


if __name__ == "__main__":
    unittest.main()
