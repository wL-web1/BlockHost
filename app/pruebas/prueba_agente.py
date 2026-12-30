import base64
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import sys
import tempfile
import threading
import types
import time
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import acciones
import agente
import pareo
import permisos
import raiz_cliente


class _FalsoManejador(BaseHTTPRequestHandler):
    """Lo minimo del Manejador de servidor.py: /api/ping con _api_ok."""
    def log_message(self, *a):
        pass

    def _json(self, d, codigo=200):
        b = json.dumps(d).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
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
        if self.path == "/api/ping":
            return self._json({"ok": True})
        if self.path == "/api/paso":
            return self._json({"estado": "cerrado", "casa": "93.184.216.34"})
        return self._json({"error": "no encontrado"}, 404)

    def do_POST(self):
        if self._api_ok() and self.path == "/api/accion":          # devuelve lo que recibio
            return self._json({"recibido": json.loads(self.rfile.read(int(self.headers["Content-Length"])))})
        return self.do_GET()

    def _de_otro_servidor(self, ruta):
        return False


class _FalsaSesion:
    modo = "windows"

    def __init__(self, casa):
        self.casa = casa

    def _ruta(self, ruta):
        return os.path.join(self.casa, ruta)

    def en_casa(self, *partes):
        return "/".join(partes)


def _b64(b):
    return base64.b64encode(b).decode("ascii")


class _SesionBase:
    """Lo minimo de SesionLocal para armar la sesion de Linux del agente sin tocar el sistema."""
    def __init__(self):
        self.llamadas = []
        self.respuesta = (0, "listo\n", "")

    def ejecutar(self, comando, entrada=None, timeout=60):
        self.llamadas.append((comando, entrada))
        return self.respuesta


class PruebaPwMalaSudo(unittest.TestCase):
    """Solo los mensajes del propio sudo cuentan como contrasena mala (no los del comando que corrio)."""

    def test_mensajes_de_sudo(self):
        for err in ("Sorry, try again.\nsudo: 1 incorrect password attempt\n", "sudo: 3 incorrect password attempts",
                    "sudo: no password was provided", "sudo: a password is required\n"):
            self.assertTrue(raiz_cliente.PW_MALA_SUDO.search(err), err)

    def test_mensajes_del_comando_no_cuentan(self):
        for err in ("E: Could not get lock /var/lib/dpkg/lock. Please try again later.",
                    "curl: (6) Could not resolve host; try again", "Error: incorrect password for the database",
                    "apt: sudo: something went wrong, try again"):
            self.assertIsNone(raiz_cliente.PW_MALA_SUDO.search(err), err)


class PruebaRootConPw(unittest.TestCase):
    """Acciones de root desde otra PC: la contrasena de Linux vive solo en la peticion."""
    PW = "secreto-de-linux"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cajas = []
        self.log = []
        self.fallar = False
        prueba = self

        class Manejador(_FalsoManejador):
            def _api_ok(self):
                return True

            def do_POST(self):
                largo = int(self.headers["Content-Length"])
                d = json.loads(self.rfile.read(largo))
                prueba.cajas.append(agente._PETICION.caja)
                prueba.cuerpo = d
                if prueba.fallar:
                    raise RuntimeError("falla")
                c, o, e = prueba.sesion.root(d.get("cmd", "apt-get update"))
                return self._json({"ok": c == 0, "mensaje": o or e})

        self.sesion = agente.SesionLocalAgente(types.SimpleNamespace(SesionLocal=_SesionBase))
        self.app = types.SimpleNamespace(Manejador=Manejador, DATOS=self.tmp, VERSION="9.9.9", SESION=self.sesion,
                                         RESPALDO_OK=re.compile("x"), anotar=self.log.append)
        self.srv, self.estado = agente.crear_servidor(self.app, self.tmp, puerto=0, host="127.0.0.1")
        self.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        with open(os.path.join(self.tmp, "agente-local.json"), encoding="utf-8") as f:
            self.cred = json.load(f)["credencial"]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, cuerpo):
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

    def test_root_sin_pw_pide(self):
        st, r = self._post({"tipo": "x"})
        self.assertEqual(st, 200)
        self.assertTrue(r["pide_pw_root"])
        self.assertEqual(r["mensaje"], raiz_cliente.PIDE_PW)
        self.assertEqual(self.sesion.llamadas, [])
        self.assertEqual(raiz_cliente.PIDE_PW, "Escribe la contraseña de Linux para hacer esto.")

    def test_root_con_pw_usa_sudo_S(self):
        st, r = self._post({"tipo": "x", "pw_root": self.PW})
        self.assertEqual((st, r), (200, {"ok": True, "mensaje": "listo\n"}))
        (comando, entrada), = self.sesion.llamadas
        self.assertIn("sudo -k -S -p '' apt-get update", comando)
        self.assertEqual(entrada, self.PW + "\n")
        self.assertNotIn(self.PW, comando)
        self.assertNotIn("pw_root", self.cuerpo)             # el Manejador no la ve en el cuerpo

    def test_pw_mala(self):
        self.sesion.respuesta = (1, "", "sudo: Sorry, try again.\nsudo: 3 incorrect password attempts\n")
        st, r = self._post({"tipo": "x", "pw_root": "mala"})
        self.assertEqual(st, 200)
        self.assertTrue(r["pide_pw_root"])
        self.assertEqual(r["error"], "La contraseña no es correcta.")

    def test_root_con_pw_y_fallo_normal_no_pide(self):
        self.sesion.respuesta = (100, "", "E: algo fallo")
        st, r = self._post({"tipo": "x", "pw_root": self.PW})
        self.assertNotIn("pide_pw_root", r)
        self.assertEqual(r["mensaje"], "E: algo fallo")

    def _quedo_borrada(self):
        self.assertEqual(len(self.cajas), 1)
        fin = time.monotonic() + 3              # se borra justo despues de contestar: la respuesta puede llegar antes
        while self.cajas[0]["pw"] is not None and time.monotonic() < fin:
            time.sleep(0.01)
        self.assertIsNone(self.cajas[0]["pw"])

    def test_pw_se_borra_tras_peticion(self):
        self._post({"tipo": "x", "pw_root": self.PW})
        self._quedo_borrada()

    def test_pw_se_borra_si_la_accion_lanza_excepcion(self):
        self.fallar = True
        try:
            self._post({"tipo": "x", "pw_root": self.PW})
        except Exception:
            pass                                              # el servidor corta la conexion; lo que importa es el borrado
        self._quedo_borrada()

    def test_pw_no_en_log(self):
        self.sesion.respuesta = (1, "", "sudo: Sorry, try again.")
        self._post({"tipo": "x", "pw_root": self.PW})
        self.assertFalse([t for t in self.log if self.PW in t])
        self.assertNotIn(self.PW, json.dumps(self.sesion.llamadas[0][0]))

    def test_verbo_fijo_no_pide_pw(self):
        st, r = self._post({"tipo": "x", "cmd": "systemctl restart minecraft"})
        self.assertNotIn("pide_pw_root", r)
        (comando, entrada), = self.sesion.llamadas
        self.assertTrue(comando.startswith("sudo -n "))
        self.assertIsNone(entrada)

    def test_root_fuera_de_peticion_no_pide_pw(self):
        self.assertEqual(self.sesion.root("apt-get update"), (1, "", raiz_cliente.NO_REMOTO))

    def test_largo_negativo_o_sin_numero_no_se_lee(self):
        """Con -1, leer el cuerpo esperaria hasta que la otra punta cierre: una PC con solo mirar llenaria la memoria."""
        import socket
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        for ruta in ("/api/accion", "/api/otra"):
            for largo in ("-1", "abc"):
                with self.subTest(ruta=ruta, largo=largo), ctx.wrap_socket(socket.create_connection(("127.0.0.1", self.puerto), timeout=5)) as s:
                    s.sendall(f"POST {ruta} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: {largo}\r\n"
                              f"X-BlockHost-Credencial: {self.cred}\r\n\r\n{{}}".encode())
                    self.assertIn(b" 400 ", s.recv(200).split(b"\r\n", 1)[0] + b" ")
        self.assertEqual(self.cajas, [])

    def test_pw_invalida_se_ignora(self):
        st, r = self._post({"tipo": "x", "pw_root": "a\nb"})
        self.assertTrue(r["pide_pw_root"])
        self.assertEqual(self.sesion.llamadas, [])


class PruebaLoQueRecibe(unittest.TestCase):
    def test_la_app_de_verdad_tiene_todo_lo_que_se_le_pide(self):
        """Las demas pruebas usan una app de mentira: si a la de verdad le falta algo, solo se nota en la PC de la persona."""
        import servidor
        carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        for archivo in ("agente.py", "agente_accesos.py", "linux_agente.py", "puerta.py"):
            with open(os.path.join(carpeta, archivo), encoding="utf-8") as f:
                pide = set(re.findall(r"\bapp\.([A-Za-z_]\w*)", f.read()))
            with self.subTest(archivo):
                self.assertEqual(sorted(n for n in pide if not hasattr(servidor, n)), [])


class PruebaAgente(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.casa = os.path.join(self.tmp, "casa")
        os.makedirs(os.path.join(self.casa, "respaldos"))
        self.app = types.SimpleNamespace(
            Manejador=_FalsoManejador, DATOS=self.tmp, VERSION="9.9.9",
            RESPALDO_OK=re.compile(r"^novamc-\d{4}-\d{2}-\d{2}_\d{4}\.tar\.gz$"), MUNDO_EMPACADO_OK=re.compile(r"mundo-para-llevar-[0-9a-f]{16}\.zip"),
            SESION=_FalsaSesion(self.casa), anotar=lambda t: None, tipos_pendientes=lambda ident: [],
            instalar_actualizacion=mock.Mock(return_value=(0, "Actualizando a la version 9.9.10.")))
        self.srv, self.estado = agente.crear_servidor(self.app, self.tmp, puerto=0, host="127.0.0.1")
        self.puerto = self.srv.server_address[1]
        self.hilo = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.hilo.start()
        with open(os.path.join(self.tmp, "agente-local.json"), encoding="utf-8") as f:
            self.local = json.load(f)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---------- ayudas ----------
    def _llamar(self, metodo, ruta, cuerpo=None, cred=None, crudo=False):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        con = http.client.HTTPSConnection("127.0.0.1", self.puerto, context=ctx, timeout=10)
        try:
            con.connect()
            vista = hashlib.sha256(con.sock.getpeercert(binary_form=True)).hexdigest()
            cab = {"Content-Type": "application/json"}
            if cred:
                cab["X-BlockHost-Credencial"] = cred
            con.request(metodo, ruta, body=None if cuerpo is None else json.dumps(cuerpo).encode("utf-8"), headers=cab)
            r = con.getresponse()
            datos = r.read()
            if crudo:
                return r.status, datos, vista
            return r.status, json.loads(datos or b"{}"), vista
        finally:
            con.close()

    def _emparejar(self, codigo, id_pc="pc1", nombre="Laptop"):
        co = pareo.PareoControlador(codigo)
        st, r, vista = self._llamar("POST", "/pareo/inicio", {"id_pc": id_pc, "nombre_pc": nombre, "msg": _b64(co.paso1())})
        if st != 200:
            return st, r
        prueba_c = co.paso2(base64.b64decode(r["msg"]), vista)
        st, r2, _ = self._llamar("POST", "/pareo/confirmar", {"sesion": r["sesion"], "prueba": _b64(prueba_c)})
        if st != 200:
            return st, r2
        self.assertTrue(co.verificar(base64.b64decode(r2["prueba"])))
        return st, json.loads(co.descifrar(base64.b64decode(r2["datos"])))

    # ---------- permisos ----------
    def _con_permiso(self, permiso, id_pc="pc1", nombre="Laptop"):
        st, r, _ = self._llamar("POST", "/api/agente/codigo", {"permiso": permiso}, cred=self.local["credencial"])
        self.assertEqual((st, r["permiso"]), (200, permiso))
        return self._emparejar(r["codigo"], id_pc, nombre)[1]["credencial"]

    def _accion(self, cred, tipo, **datos):
        return self._llamar("POST", "/api/accion", {"tipo": tipo, **datos}, cred=cred)[:2]

    def test_solo_mirar_no_cambia_nada(self):
        cred = self._con_permiso("mirar")
        self.assertEqual(self._llamar("GET", "/api/ping", cred=cred)[0], 200)
        for tipo in permisos.FRASES:
            with self.subTest(tipo):
                st, r = self._accion(cred, tipo)
                self.assertEqual((st, r["sin_permiso"]), (403, True))
        for ruta in ("/api/agente/codigo", "/api/agente/quitar", "/api/agente/permiso", "/api/agente/emparejar", "/api/proyecto/guardar", "/api/loquesea"):
            with self.subTest(ruta):
                self.assertEqual(self._llamar("POST", ruta, {"id": "pc1", "permiso": "dueno"}, cred=cred)[0], 403)
        self.assertEqual(self._llamar("GET", "/api/agente/bajar?archivo=novamc-2026-01-01_0000.tar.gz", cred=cred)[0], 403)

    def test_solo_descarta_un_cambio_quien_puede_hacerlo(self):
        """Quien solo puede prender borraba el mod o el mundo que otro dejo pendiente."""
        self.app.tipos_pendientes = lambda ident: {"mod": ["mod_instalar"], "ram": ["memoria_servidor"], "todos": ["mod_instalar", "memoria_servidor"]}.get(ident, [])
        dueno = self.local["credencial"]
        for permiso, puede, si, no in (("medida", ["prender"], (), ("mod", "ram", "todos")), ("medida", ["prender", "contenido"], ("mod",), ("ram", "todos")),
                                       ("ayudante", [], ("mod",), ("ram", "todos")), ("dueno", [], ("mod", "ram", "todos"), ())):
            ident = f"pc-{permiso}-{len(puede)}"
            cred = self._con_permiso("ayudante", ident)
            st, r, _ = self._llamar("POST", "/api/agente/permiso", {"id": ident, "permiso": permiso, "puede": puede}, cred=dueno)
            self.assertEqual(st, 200, r)
            for x in si:
                with self.subTest(permiso=permiso, puede=puede, descarta=x):
                    self.assertEqual(self._accion(cred, "pendientes_quitar", id=x)[0], 200)
            for x in no:
                with self.subTest(permiso=permiso, puede=puede, no_descarta=x):
                    st, r = self._accion(cred, "pendientes_quitar", id=x)
                    self.assertEqual((st, r.get("sin_permiso")), (403, True))

    def test_la_direccion_de_la_casa_no_es_para_quien_solo_mira(self):
        for permiso, sale in (("mirar", ""), ("ayudante", "93.184.216.34")):
            with self.subTest(permiso):
                self.assertEqual(self._llamar("GET", "/api/paso", cred=self._con_permiso(permiso, "pc-" + permiso))[1]["casa"], sale)

    def test_ayudante_no_da_acceso_ni_restaura_ni_borra(self):
        cred = self._con_permiso("ayudante")
        self.assertEqual(self._accion(cred, "servicio", nombre="minecraft", accion="start")[0], 200)
        for tipo in ("restaurar", "borrar_respaldo", "mundo_borrar", "mod_borrar", "actualizar_blockhost", "energia", "password", "rcon", "instalar_servidor", "algo_nuevo"):
            with self.subTest(tipo):
                self.assertEqual(self._accion(cred, tipo)[0], 403)
        for ruta in ("/api/agente/codigo", "/api/agente/quitar", "/api/agente/permiso"):
            with self.subTest(ruta):
                self.assertEqual(self._llamar("POST", ruta, {"id": "pc1", "permiso": "dueno"}, cred=cred)[0], 403)
        self.app.instalar_actualizacion.assert_not_called()

    def test_el_dueno_cambia_el_permiso_y_vale_al_momento(self):
        cred = self._con_permiso("mirar")
        self.assertEqual(self._accion(cred, "servicio")[0], 403)
        st, r, _ = self._llamar("POST", "/api/agente/permiso", {"id": "pc1", "permiso": "ayudante"}, cred=self.local["credencial"])
        self.assertEqual((st, r), (200, {"ok": True}))
        self.assertEqual(self._accion(cred, "servicio", nombre="minecraft", accion="start")[0], 200)
        self.assertEqual(self._llamar("POST", "/api/agente/permiso", {"id": "pc1", "permiso": "rey"}, cred=self.local["credencial"])[0], 400)

    def test_una_pc_de_antes_sigue_siendo_duena(self):
        cred = self.estado["pcs"].agregar("vieja", "Vieja")
        with open(os.path.join(self.tmp, "agente-pcs.json"), encoding="utf-8") as f:
            pcs = json.load(f)
        with open(os.path.join(self.tmp, "agente-pcs.json"), "w", encoding="utf-8") as f:
            json.dump([{k: v for k, v in p.items() if k != "permiso"} for p in pcs], f)
        self.assertEqual(self._accion(cred, "restaurar")[0], 200)

    def test_queda_escrito_quien_hizo_que(self):
        cred = self._con_permiso("ayudante", nombre="PC de Ana")
        self._accion(cred, "whitelist", op="add", nombre="Beto")
        self._accion(cred, "restaurar", archivo="x")                      # no pudo: no se hizo, no se anota
        self._accion(self.local["credencial"], "respaldo_ahora")
        st, r, _ = self._llamar("GET", "/api/agente/bitacora", cred=self.local["credencial"])
        self.assertEqual([(x["pc"], x["tipo"], x["dato"]) for x in r["lineas"]],
                         [(self.estado["nombre"], "respaldo_ahora", ""), ("PC de Ana", "whitelist", "Beto"),
                          ("PC de Ana", "pc_nueva", "Ayudante"), (self.estado["nombre"], "codigo", "")])
        self.assertEqual(r["lineas"][1]["frase"], "Cambió la lista blanca")
        self.assertEqual(self._llamar("GET", "/api/agente/bitacora", cred=cred)[0], 403)

    def test_prender_y_apagar_se_dicen_con_palabras(self):
        b = permisos.Bitacora(os.path.join(self.tmp, "b.jsonl"))
        for accion in ("start", "stop"):
            b.anotar("x", "PC", "servicio", {"accion": accion})
        self.assertEqual([(x["frase"], x["dato"]) for x in b.ultimas()], [("Apagó el servidor", ""), ("Prendió el servidor", "")])

    def test_la_lista_no_crece_sin_fin_ni_se_rompe(self):
        b = permisos.Bitacora(os.path.join(self.tmp, "b.jsonl"))
        with mock.patch.object(permisos, "MAX_LINEAS", 5):
            for i in range(23):
                b.anotar("x", "PC", "rcon", {"comando": f"say {i}" + "z" * 500})
        with open(os.path.join(self.tmp, "b.jsonl"), "a", encoding="utf-8") as f:
            f.write('{"a medi')
        self.assertLessEqual(len(b.ultimas()), 10)
        self.assertTrue(b.ultimas()[0]["dato"].startswith("say 22"))
        self.assertLessEqual(len(b.ultimas()[0]["dato"]), permisos.MAX_DATO)

    def test_todas_las_acciones_tienen_frase(self):
        """Una accion nueva tiene que decidir su frase (y su permiso: prueba_permisos)."""
        app_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        texto = ""
        for n in ("acciones.py", "cambios.py", "varios.py"):
            with open(os.path.join(app_dir, n), encoding="utf-8") as f:
                texto += f.read()
        con_reinicio = re.findall(r'"([a-z_]+)"', re.search(r"^CON_REINICIO = \((.*?)\)", texto, re.S | re.M).group(1))
        tipos = {t for m in re.findall(r"\btipo (?:== (\"[a-z_]+\")|in \(([^)]*)\))", texto) for t in re.findall(r'"([a-z_]+)"', "".join(m))} | set(con_reinicio)
        tipos |= set(acciones.ACCIONES)
        solo_locales = {"abrir_guia_consolas", "abrir_nombre_fijo", "abrir_pagina_blockhost", "abrir_tunel", "actualizar_solo", "copiar_respaldo", "descargar_actualizacion", "mundo_a_esta_pc", "reiniciar_actualizacion"}
        self.assertEqual(tipos - solo_locales - set(permisos.FRASES), set())

    # ---------- a medida ----------
    def _medida(self, *puede, id_pc="pc1"):
        cred = self._con_permiso("mirar", id_pc)
        self.assertEqual(self._local("/api/agente/permiso", id=id_pc, permiso="medida", puede=list(puede)), (200, {"ok": True}))
        return cred

    def test_cada_interruptor_lo_hace_cumplir_el_servidor(self):
        """Todas las acciones y rutas que existen, por la red: las de otro interruptor dan 403 aunque la pantalla las mandara."""
        cred = self._medida()
        pasan = lambda m: m._enviar({"ok": True})
        with mock.patch.object(self.app.Manejador, "do_POST", pasan), mock.patch.object(self.app.Manejador, "do_GET", pasan), \
             mock.patch.object(self.app, "puede_tocar", lambda permiso, i: permiso == "ayudante", create=True):
            for uno in permisos.INTERRUPTORES:
                self._local("/api/agente/permiso", id="pc1", permiso="medida", puede=[uno])
                pueden = {uno} | ({"botones"} if uno == "consola" else set())
                for grupo, tipos in permisos.ACCIONES.items():
                    for tipo in sorted(tipos):
                        with self.subTest(interruptor=uno, accion=tipo):
                            self.assertEqual(self._accion(cred, tipo, nombre="minecraft", accion="start")[0], 200 if grupo in pueden else 403)
                for ruta in ("/api/mods/buscar", "/api/texturas/buscar", "/api/agente/permiso", "/api/agente/codigo", "/api/algo_nuevo"):
                    with self.subTest(interruptor=uno, ruta=ruta):
                        self.assertEqual(self._llamar("POST", ruta, {}, cred=cred)[0], 200 if permisos.puede("medida", ruta, medida=[uno]) else 403)

    def test_a_medida_se_guarda_se_ve_y_una_app_de_antes_lo_toma_como_mirar(self):
        cred = self._medida("mundos", "consola")
        pc, = self.estado["pcs"].lista()
        self.assertEqual((pc["permiso"], pc["puede"]), ("medida", ["consola", "mundos"]))
        r = self._llamar("GET", "/api/sesion", cred=cred)[1]
        self.assertEqual((r["permiso"], r["medida"]), ("mirar", ["consola", "mundos"]))
        for mal in ({"puede": ["todo"]}, {"puede": "consola"}, {}):
            self.assertEqual(self._local("/api/agente/permiso", id="pc1", permiso="medida", **mal)[0], 400)
        self._local("/api/agente/permiso", id="pc1", permiso="mirar")
        self.assertEqual((self._accion(cred, "rcon", comando="list")[0], "medida" in self._llamar("GET", "/api/sesion", cred=cred)[1]), (403, False))

    def test_un_permiso_guardado_que_no_se_conoce_es_mirar(self):
        cred = self._con_permiso("ayudante")
        self.estado["pcs"].poner_permiso("pc1", "capitan")
        self.assertEqual(self._llamar("GET", "/api/sesion", cred=cred)[1]["permiso"], "mirar")
        self.assertEqual((self._accion(cred, "servicio")[0], self._llamar("GET", "/api/ping", cred=cred)[0]), (403, 200))

    # ---------- pausar, quitar y salirse ----------
    def _local(self, ruta, **datos):
        return self._llamar("POST", ruta, datos, cred=self.local["credencial"])[:2]

    def test_pausar_corta_al_instante_y_se_reanuda_con_la_misma_credencial(self):
        cred = self._con_permiso("ayudante")
        self.assertEqual(self._local("/api/agente/pausar", id="pc1", pausada=True), (200, {"ok": True}))
        for metodo, ruta in (("GET", "/api/ping"), ("POST", "/api/accion"), ("POST", "/api/agente/salir")):
            self.assertEqual(self._llamar(metodo, ruta, {"tipo": "servicio"} if metodo == "POST" else None, cred=cred)[:2], (401, {"error": "sin_acceso", "motivo": "pausa"}))
        pc, = self.estado["pcs"].lista()
        self.assertEqual((pc["pausada"], pc["permiso"]), (True, "ayudante"))
        self._local("/api/agente/pausar", id="pc1", pausada=False)
        self.assertEqual(self._llamar("GET", "/api/ping", cred=cred)[0], 200)
        frases = [x["frase"] for x in self.estado["bitacora"].ultimas()]
        self.assertEqual(frases[:2], ["Le devolvió el acceso a una PC", "Pausó el acceso de una PC"])

    def test_pausar_corta_lo_que_estaba_bajando(self):
        cred = self._con_permiso("dueno")
        nombre = "novamc-2026-12-17_0300.tar.gz"
        with open(os.path.join(self.casa, "respaldos", nombre), "wb") as f:
            f.truncate(300 << 20)                            # no cabe en la red de una vez: la bajada se queda a medias
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        for cortar in (lambda: self._local("/api/agente/pausar", id="pc1", pausada=True), lambda: self._local("/api/agente/quitar", id="pc1")):
            self.estado["pcs"].pausar("pc1", False)
            con = http.client.HTTPSConnection("127.0.0.1", self.puerto, context=ctx, timeout=10)
            self.addCleanup(con.close)
            con.request("GET", "/api/agente/bajar?archivo=" + nombre, headers={"X-BlockHost-Credencial": cred})
            r = con.getresponse()
            self.assertEqual(len(r.read(1000)), 1000)
            self.assertEqual(cortar()[0], 200)
            with self.assertRaises((OSError, http.client.HTTPException)):
                r.read()
            fin = time.monotonic() + 5
            while self.estado["conexiones"]._de and time.monotonic() < fin:
                time.sleep(0.02)
            self.assertEqual(self.estado["conexiones"]._de, {})

    def test_pausar_justo_mientras_entra_una_peticion(self):
        """Entre mirar la credencial y empezar no queda hueco: o se corta la conexion o la peticion no pasa."""
        cred = self._con_permiso("ayudante")
        entrar = self.estado["conexiones"].entrar
        def en_medio(id_pc, *resto):
            self.estado["pcs"].pausar(id_pc, True)             # la pausa llega despues de la primera mirada
            entrar(id_pc, *resto)
        with mock.patch.object(self.estado["conexiones"], "entrar", en_medio):
            self.assertEqual(self._llamar("GET", "/api/ping", cred=cred)[0], 401)

    def test_no_se_pausa_lo_que_no_se_debe(self):
        cred = self._con_permiso("dueno")
        self.assertEqual(self._llamar("POST", "/api/agente/pausar", {"id": "pc1", "pausada": True}, cred=cred)[0], 400)      # ella misma
        self.assertEqual(self._local("/api/agente/pausar", id="local", pausada=True)[0], 400)      # la del servidor, desde ella misma...
        self.assertEqual(self._llamar("POST", "/api/agente/pausar", {"id": "local", "pausada": True}, cred=cred)[:2], (200, {"ok": False}))      # ...y desde otra
        for mal in ({"id": "pc1"}, {"id": "pc1", "pausada": "si"}, {"id": ["pc1"], "pausada": True}):
            self.assertEqual(self._local("/api/agente/pausar", **mal)[0], 400)
        self.assertEqual(self._llamar("POST", "/api/agente/pausar", {"id": "pc1", "pausada": True}, cred=self._con_permiso("ayudante", "pc2"))[0], 403)

    def test_quien_ayuda_se_sale_solo(self):
        cred = self._con_permiso("mirar", nombre="PC de Ana")
        self.assertEqual(self._llamar("POST", "/api/agente/salir", {}, cred=cred)[:2], (200, {"ok": True}))
        self.assertEqual(self._llamar("GET", "/api/ping", cred=cred)[:2], (401, {"error": "sin_acceso"}))
        self.assertEqual((self.estado["pcs"].lista(), self.estado["bitacora"].ultimas()[0]["frase"]), ([], "Dejó de ayudar"))
        self.assertEqual(self._local("/api/agente/salir")[0], 400)

    def test_quien_hizo_que_de_una_sola_persona(self):
        ana, beto = self._con_permiso("ayudante", "a1", "PC de Ana"), self._con_permiso("ayudante", "b1", "PC de Beto")
        for cred in (ana, beto, ana):
            self._accion(cred, "respaldo_ahora")
        ver = lambda de: self._llamar("GET", "/api/agente/bitacora" + de, cred=self.local["credencial"])[1]
        self.assertEqual({x["pc"] for x in ver("?de=b1")["lineas"]}, {"PC de Beto"})
        self.assertEqual(ver("?de=nadie")["lineas"], [])
        self.assertEqual([p["nombre"] for p in ver("")["personas"]], ["PC de Ana", "PC de Beto", self.estado["nombre"]])

    def test_nadie_se_esconde_de_la_lista_con_letras_raras(self):
        b = permisos.Bitacora(os.path.join(self.tmp, "b.jsonl"))
        for raro in ("say a\u2028b", "say a\x85b", "say a\x1cb", "say \u202eabc", "say " + "z" * 500):
            b.anotar("x", "PC", "rcon", {"comando": raro})
        with open(os.path.join(self.tmp, "b.jsonl"), "a", encoding="utf-8") as f:
            f.write('{"a medi')                              # se fue la luz: la que sigue no se pierde
        b = permisos.Bitacora(os.path.join(self.tmp, "b.jsonl"))
        b.anotar("x", "PC", "respaldo_ahora")
        lineas = b.ultimas()
        self.assertEqual((len(lineas), lineas[0]["tipo"], lineas[1]["dato"][-1]), (6, "respaldo_ahora", "…"))
        self.assertTrue(all(x["dato"].isprintable() and len(x["dato"]) <= permisos.MAX_DATO for x in lineas))

    # ---------- pruebas ----------
    def test_emparejar_y_llamar(self):
        codigo = self.estado["codigos"].nuevo()
        st, d = self._emparejar(codigo)
        self.assertEqual(st, 200)
        self.assertEqual(d["id"], self.estado["id"])
        self.assertIn("macs", d)
        st, r, _ = self._llamar("GET", "/api/ping", cred=d["credencial"])
        self.assertEqual((st, r), (200, {"ok": True}))
        self.assertIsNone(self.estado["codigos"].vigente())           # un solo uso

    def test_sin_credencial_401(self):
        st, r, _ = self._llamar("GET", "/api/ping")
        self.assertEqual((st, r), (401, {"error": "sin_acceso"}))
        st, r, _ = self._llamar("GET", "/api/ping", cred="inventada")
        self.assertEqual(st, 401)

    def test_quitar_corta_acceso(self):
        st, d = self._emparejar(self.estado["codigos"].nuevo())
        self.assertEqual(st, 200)
        st, r, _ = self._llamar("GET", "/api/agente/pcs", cred=self.local["credencial"])
        self.assertEqual([p["id"] for p in r["pcs"]], ["pc1"])
        self.assertEqual(r["yo"], "local")
        st, r, _ = self._llamar("POST", "/api/agente/quitar", {"id": "pc1"}, cred=self.local["credencial"])
        self.assertEqual((st, r), (200, {"ok": True}))
        st, r, _ = self._llamar("GET", "/api/ping", cred=d["credencial"])
        self.assertEqual((st, r), (401, {"error": "sin_acceso"}))

    def test_tres_fallos_matan_codigo(self):
        codigo = self.estado["codigos"].nuevo()
        malo = f"{(int(codigo) + 1) % 1000000:06d}"
        for _ in range(3):
            st, r = self._emparejar(malo)
            self.assertEqual(st, 403)
        co = pareo.PareoControlador(codigo)
        st, r, _ = self._llamar("POST", "/pareo/inicio", {"id_pc": "pc1", "nombre_pc": "x", "msg": _b64(co.paso1())})
        self.assertIsNone(self.estado["codigos"].vigente())
        self.assertEqual((st, r), (429, {"error": "espera"}))

    def test_el_cuarto_intento_queda_bloqueado_diez_minutos(self):
        reloj = [1000.0]
        self.estado["intentos"]._ahora = lambda: reloj[0]
        with mock.patch.object(pareo, "ESPERA_FALLO_S", 0):
            for _ in range(3):
                codigo = self.estado["codigos"].nuevo()              # un codigo nuevo cada vez no borra la cuenta
                self.assertEqual(self._emparejar(f"{(int(codigo) + 1) % 1000000:06d}")[0], 403)
        self.assertEqual(self._emparejar(self.estado["codigos"].nuevo())[0], 429)     # ni con el codigo bueno
        reloj[0] += pareo.BLOQUEO_S - 1
        self.assertEqual(self._emparejar(self.estado["codigos"].nuevo())[0], 429)
        reloj[0] += 2
        self.assertEqual(self._emparejar(self.estado["codigos"].nuevo())[0], 200)

    def test_los_fallos_de_una_pc_no_bloquean_a_otra(self):
        i = pareo.IntentosPorPC()
        for _ in range(3):
            i.fallo("192.168.1.50")
        self.assertTrue(i.bloqueada("192.168.1.50"))
        self.assertFalse(i.bloqueada("192.168.1.51"))

    def test_una_pc_no_llena_los_pareos(self):
        self.estado["codigos"].nuevo()
        def abrir():
            co = pareo.PareoControlador("123456")
            return self._llamar("POST", "/pareo/inicio", {"id_pc": "x", "nombre_pc": "x", "msg": _b64(co.paso1())})[0]
        self.assertEqual([abrir() for _ in range(agente.MAX_SESIONES_POR_PC + 1)], [200] * agente.MAX_SESIONES_POR_PC + [503])

    def test_sin_acceso_no_espera_el_cuerpo(self):
        import socket
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        with ctx.wrap_socket(socket.create_connection(("127.0.0.1", self.puerto), timeout=5)) as s:
            s.sendall(b"POST /api/accion HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 90000\r\n\r\n")
            self.assertIn(b"401", s.recv(200))               # contesta sin que llegue el cuerpo

    def test_el_codigo_que_entra_sin_aceptar_solo_sale_en_esta_pc(self):
        """Es para una PC sin pantalla: lo pide la terminal. Ni otro dueno puede, y sin decir el permiso no hay codigo."""
        st, d = self._emparejar(self.estado["codigos"].nuevo())
        for cred, cuerpo in ((d["credencial"], {"permiso": "dueno"}), (d["credencial"], {}), (self.local["credencial"], {})):
            self.assertEqual(self._llamar("POST", "/api/agente/codigo", cuerpo, cred=cred)[0], 400)
        self.assertIsNone(self.estado["codigos"].vigente())
        st, r, _ = self._llamar("POST", "/api/agente/codigo", {"permiso": "dueno"}, cred=self.local["credencial"])
        self.assertEqual((st, r["expira_s"], self.estado["codigos"].vigente()), (200, 300, r["codigo"]))

    def test_prender_es_solo_minecraft_y_no_si_arranca_solo(self):
        medida = self.estado["pcs"].agregar("m", "M", "medida", ["prender"])
        dueno = self.estado["pcs"].agregar("d", "D")
        malos = [{"nombre": "minecraft", "accion": a} for a in ("enable", "disable", "mask", None, ["start"])] + [
            {"nombre": n, "accion": "stop"} for n in ("playit", "viaproxy", "minecraft\n", None)] + [{}]
        for cred in (self._con_permiso("ayudante"), medida):
            for accion in ("start", "stop", "restart"):
                self.assertEqual(self._accion(cred, "servicio", nombre="minecraft", accion=accion)[0], 200)
            for malo in malos:
                with self.subTest(malo):
                    self.assertEqual(self._accion(cred, "servicio", **malo)[0], 403)
        self.assertEqual(self._accion(dueno, "servicio", nombre="minecraft", accion="disable")[0], 200)

    def test_el_nombre_de_otra_pc_no_se_disfraza(self):
        for dice, sale in (("ＰＣ-ＳＡＬＡ", "PC-SALA"), ("a" + "\u0301" * 40 + "b", "á\u0301\u0301b"), ("\u0301\u0301x", "x"), ("PC\u202eALAS", "PCALAS"), ("PC \n\t  de\u200b Ana", "PC de Ana"),
                           ("José", "José"), ("x" * 900, "x" * 64), ("\u0301\u200b", "")):
            with self.subTest(dice):
                self.assertEqual(agente.nombre_limpio(dice), sale)

    def test_bajar_respaldo_valida_nombre(self):
        st, r, _ = self._llamar("GET", "/api/agente/bajar?archivo=../x", cred=self.local["credencial"])
        self.assertEqual(st, 400)

    # ---------- extras del contrato ----------
    def test_bajar_respaldo(self):
        nombre = "novamc-2026-12-17_0300.tar.gz"
        with open(os.path.join(self.casa, "respaldos", nombre), "wb") as f:
            f.write(b"datos" * 1000)
        st, datos, _ = self._llamar("GET", "/api/agente/bajar?archivo=" + nombre, cred=self.local["credencial"], crudo=True)
        self.assertEqual((st, datos), (200, b"datos" * 1000))
        st, r, _ = self._llamar("GET", f"/api/agente/bajar?archivo={nombre}&huella=1", cred=self.local["credencial"])
        self.assertEqual((st, r), (200, {"huella": __import__("hashlib").sha256(b"datos" * 1000).hexdigest()}))
        with mock.patch.object(self.app.SESION, "en_casa", lambda *p: os.path.join(self.casa, "otro", *p)):          # el abierto es otro servidor
            self.assertEqual(self._llamar("GET", "/api/agente/bajar?archivo=" + nombre, cred=self.local["credencial"])[0], 404)
            os.makedirs(os.path.join(self.casa, "otro", "respaldos"))
            with open(os.path.join(self.casa, "otro", "respaldos", nombre), "wb") as f:
                f.write(b"del otro")
            self.assertEqual(self._llamar("GET", "/api/agente/bajar?archivo=" + nombre, cred=self.local["credencial"], crudo=True)[:2], (200, b"del otro"))
        for cred in (self._con_permiso("ayudante", "pc2"), self.estado["pcs"].agregar("m", "M", "medida", list(permisos.INTERRUPTORES))):
            self.assertEqual(self._llamar("GET", "/api/agente/bajar?archivo=" + nombre, cred=cred, crudo=True)[0], 403)      # lleva la clave de la consola

    def test_bajar_un_mundo_empaquetado(self):
        ruta = "/api/agente/bajar?archivo=mundo-para-llevar-0123456789abcdef.zip"
        self.assertEqual(self._llamar("GET", ruta, cred=self.local["credencial"])[0], 404)
        os.makedirs(os.path.join(self.casa, "BlockHost"), exist_ok=True)
        with open(os.path.join(self.casa, "BlockHost", "mundo-para-llevar-0123456789abcdef.zip"), "wb") as f:
            f.write(b"mundo" * 1000)
        self.assertEqual(self._llamar("GET", ruta, cred=self.local["credencial"], crudo=True)[:2], (200, b"mundo" * 1000))
        self.assertEqual(self._llamar("GET", ruta, cred=self._con_permiso("ayudante", "pc2"), crudo=True)[0], 403)

    def test_nadie_se_esconde_de_quien_hizo_que(self):
        """Solo no se anota borrar el .zip que ya se bajo: agregar "quitar" a otra cosa no la esconde."""
        cred = self._con_permiso("dueno")
        for datos in ({"tipo": "mundo_cambiar", "nombre": "x", "quitar": True}, {"tipo": "mundo_empaquetar", "quitar": "x"}, {"tipo": "mundo_empaquetar", "nombre": "x"}):
            self._llamar("POST", "/api/accion", datos, cred=cred)
        esperado, limite = ["Se llevó una copia de un mundo", "Cambió de mundo"], time.monotonic() + 5
        while [x["frase"] for x in self.estado["bitacora"].ultimas()][:2] != esperado and time.monotonic() < limite:
            time.sleep(0.02)          # se anota despues de contestar: hace falta saber si salio bien
        self.assertEqual([x["frase"] for x in self.estado["bitacora"].ultimas()][:2], esperado)

    def test_confirmar_rechaza_si_el_codigo_cambio(self):
        codigo = self.estado["codigos"].nuevo()
        co = pareo.PareoControlador(codigo)
        st, r, vista = self._llamar("POST", "/pareo/inicio", {"id_pc": "pc1", "nombre_pc": "x", "msg": _b64(co.paso1())})
        self.estado["codigos"].nuevo()                                # otro codigo antes de confirmar
        prueba_c = co.paso2(base64.b64decode(r["msg"]), vista)
        st, r, _ = self._llamar("POST", "/pareo/confirmar", {"sesion": r["sesion"], "prueba": _b64(prueba_c)})
        self.assertNotEqual(st, 200)
        self.assertNotIn("datos", r)
        self.assertEqual(self.estado["pcs"].lista(), [])

    def test_archivos_y_anuncio(self):
        with open(os.path.join(self.tmp, "agente.json"), encoding="utf-8") as f:
            a = json.load(f)
        self.assertRegex(a["id"], r"^[0-9a-f]{32}$")
        self.assertEqual(self.local["huella"], self.estado["huella"])
        self.assertEqual(self.local["puerto"], self.puerto)
        info = agente.info_anuncio(self.app, self.estado)
        self.assertEqual((info["id"], info["puerto"], info["version"], info["codigo_abierto"]),
                         (a["id"], self.puerto, "9.9.9", False))
        self.assertIsInstance(info["macs"], list)
        self.estado["codigos"].nuevo()
        self.assertTrue(agente.info_anuncio(self.app, self.estado)["codigo_abierto"])

    def test_no_sirve_paginas_ni_login(self):
        st, r, _ = self._llamar("GET", "/", cred=self.local["credencial"])
        self.assertEqual(st, 404)
        st, r, _ = self._llamar("POST", "/api/login", {"modo": "remoto"}, cred=self.local["credencial"])
        self.assertEqual(st, 400)

    # ---------- correcciones de la revision ----------
    def test_fallos_concurrentes_cuentan(self):
        codigo = self.estado["codigos"].nuevo()
        malo = f"{(int(codigo) + 1) % 1000000:06d}"
        pendientes = []
        for i in range(4):                                       # 4 sesiones abiertas antes de fallar
            co = pareo.PareoControlador(malo)
            st, r, vista = self._llamar("POST", "/pareo/inicio", {"id_pc": f"pc{i}", "nombre_pc": "x", "msg": _b64(co.paso1())})
            self.assertEqual(st, 200)
            pendientes.append((r["sesion"], co.paso2(base64.b64decode(r["msg"]), vista)))
        buena = pareo.PareoControlador(codigo)
        st, rb, vista = self._llamar("POST", "/pareo/inicio", {"id_pc": "buena", "nombre_pc": "x", "msg": _b64(buena.paso1())})
        resultados = []
        hilos = [threading.Thread(target=lambda s=s, p=p: resultados.append(
            self._llamar("POST", "/pareo/confirmar", {"sesion": s, "prueba": _b64(p)})[0])) for s, p in pendientes]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertTrue(all(x in (403, 409) for x in resultados))
        prueba_c = buena.paso2(base64.b64decode(rb["msg"]), vista)
        st, r, _ = self._llamar("POST", "/pareo/confirmar", {"sesion": rb["sesion"], "prueba": _b64(prueba_c)})
        self.assertEqual((st, r), (409, {"error": "sin_codigo"}))
        self.assertEqual(self.estado["pcs"].lista(), [])

    def test_accion_actualizar_relanza_agente(self):
        st, r, _ = self._llamar("POST", "/api/accion", {"tipo": "actualizar_blockhost"}, cred=self.local["credencial"])
        self.assertEqual((st, r), (200, {"ok": True, "mensaje": "Actualizando a la version 9.9.10."}))
        self.app.instalar_actualizacion.assert_called_once_with(relanzar=["--agente"])

    def test_accion_abrir_pagina_rechazada(self):
        st, r, _ = self._llamar("POST", "/api/accion", {"tipo": "abrir_pagina_blockhost"}, cred=self.local["credencial"])
        self.assertEqual((st, r), (400, {"error": "Esto se abre en tu PC, no en la del servidor."}))

    def test_firewall_desde_otra_pc_rechazado(self):
        st, d = self._emparejar(self.estado["codigos"].nuevo())
        self.assertEqual(st, 200)
        st, r, _ = self._llamar("POST", "/api/accion", {"tipo": "firewall_windows"}, cred=d["credencial"])
        self.assertEqual((st, r), (400, {"error": "Hazlo en la PC del servidor."}))

    def test_firewall_desde_esta_pc_sigue(self):
        st, r, _ = self._llamar("POST", "/api/accion", {"tipo": "firewall_windows"}, cred=self.local["credencial"])
        self.assertEqual((st, r), (200, {"recibido": {"tipo": "firewall_windows"}}))

    def test_accion_otra_sigue_al_manejador(self):
        st, r, _ = self._llamar("POST", "/api/accion", {"tipo": "prender"}, cred=self.local["credencial"])
        self.assertEqual((st, r), (200, {"recibido": {"tipo": "prender"}}))   # el Manejador recibe el cuerpo entero

    def test_credencial_local_se_conserva(self):
        srv2, estado2 = agente.crear_servidor(self.app, self.tmp, puerto=0, host="127.0.0.1")
        srv2.server_close()
        self.assertEqual(estado2["credencial_local"], self.estado["credencial_local"])
        pareo._guardar_json(os.path.join(self.tmp, "agente-local.json"), {"credencial": "corta"})
        srv3, estado3 = agente.crear_servidor(self.app, self.tmp, puerto=0, host="127.0.0.1")
        srv3.server_close()
        self.assertNotEqual(estado3["credencial_local"], "corta")
        self.assertGreaterEqual(len(estado3["credencial_local"]), 43)

    def _actualizar_una_vez(self, ventana, sola=True, fallo=False):
        class Fin(Exception):
            pass
        self.app.buscar_actualizacion = mock.Mock(return_value={"hay": True, "puede_instalar": True, "nueva": "9.9.10"})
        self.app.ventana_abierta = mock.Mock(return_value=ventana)
        self.app.actualiza_sola = mock.Mock(return_value=sola)
        self.app.fallo_antes = mock.Mock(return_value=fallo)
        self.app.SESION.json_remoto = mock.Mock(return_value={"en_linea": 0})
        def dormir(seg):
            if seg == 0.002:                                     # fin de la primera vuelta
                raise Fin()
        with mock.patch.object(agente.time, "sleep", side_effect=dormir):
            with self.assertRaises(Fin):
                agente._actualizar_solo(self.app, 0.001, 0.002)

    def test_no_se_actualiza_con_ventana_abierta(self):
        self._actualizar_una_vez(True)
        self.app.instalar_actualizacion.assert_not_called()

    def test_no_se_actualiza_si_la_persona_lo_apago(self):
        self._actualizar_una_vez(False, sola=False)
        self.app.buscar_actualizacion.assert_not_called()
        self.app.instalar_actualizacion.assert_not_called()

    def test_la_que_ya_fallo_no_se_repite_sola(self):
        self._actualizar_una_vez(False, fallo=True)
        self.app.fallo_antes.assert_called_with("9.9.10")
        self.app.instalar_actualizacion.assert_not_called()

    def test_se_actualiza_sin_ventana(self):
        self._actualizar_una_vez(False)
        self.app.instalar_actualizacion.assert_called_once_with(relanzar=["--agente"])

    def test_lock_de_instancia(self):
        f = agente._tomar_lock(self.tmp)
        self.assertIsNotNone(f)
        try:
            import subprocess
            codigo = ("import sys; sys.path.insert(0, sys.argv[1]); import agente; "
                      "sys.exit(0 if agente._tomar_lock(sys.argv[2]) is None else 1)")
            r = subprocess.run([sys.executable, "-c", codigo, os.path.dirname(agente.__file__), self.tmp])
            self.assertEqual(r.returncode, 0)                    # la segunda instancia no lo consigue
        finally:
            f.close()


if __name__ == "__main__":
    unittest.main()
