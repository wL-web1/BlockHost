"""Pruebas de minipc/despertador.py (corren en Windows o Linux, sin systemd real).

    python -m unittest minipc/pruebas/prueba_despertador.py -v
"""
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.dirname(AQUI)
sys.path.insert(0, MINIPC)
import despertador as D  # noqa: E402


# ---------------------------------------------------------------- ayudas
def puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Reloj:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class SystemctlFalso:
    def __init__(self, activo="active"):
        self.llamadas = []
        self.activo = activo
        self.rc_start = 0

    def __call__(self, *args, timeout=300):
        self.llamadas.append(args)
        if args[0] == "is-active":
            return 0 if self.activo == "active" else 3, self.activo
        if args[0] == "stop":
            self.activo = "inactive"
            return 0, ""
        if args[0] == "start":
            if self.rc_start == 0:
                self.activo = "active"
            return self.rc_start, "fallo" if self.rc_start else ""
        return 0, ""

    def cuantas(self, verbo):
        return sum(1 for a in self.llamadas if a[0] == verbo)


def leer_paquete(s):
    def varint():
        n = 0
        for i in range(5):
            b = s.recv(1)
            if not b:
                raise ConnectionError("cerrado")
            n |= (b[0] & 0x7F) << (7 * i)
            if not b[0] & 0x80:
                return n
    largo = varint()
    datos = b""
    while len(datos) < largo:
        p = s.recv(largo - len(datos))
        if not p:
            raise ConnectionError("cerrado")
        datos += p
    pid, pos = D.decodificar_varint(datos)
    return pid, datos[pos:]


def handshake(protocolo, puerto, siguiente):
    cuerpo = D.codificar_varint(protocolo) + D.codificar_string("localhost") + struct.pack(">H", puerto) \
        + D.codificar_varint(siguiente)
    return D.armar_paquete(0x00, cuerpo)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="desp-")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, "BlockHost"))
        os.makedirs(os.path.join(self.home, "minecraft-server"))
        self.puerto = puerto_libre()
        with open(os.path.join(self.home, "minecraft-server", "server.properties"), "w") as f:
            f.write("#Minecraft server properties\nmax-players=7\nserver-port=%d\nenable-rcon=false\n" % self.puerto)
        self.escribir_config({"despertador": {"activo": True, "minutos": 10}})
        self.reloj = Reloj()
        self.sc = SystemctlFalso()
        self.pings = []          # valores que devolvera el ping (el ultimo se repite)
        self.d = D.Demonio("nova", self.home, ejecutar_systemctl=self.sc, reloj=self.reloj,
                           ping=self.ping_falso, ruta_bandera=os.path.join(self.tmp, "bandera"),
                           ruta_run=os.path.join(self.tmp, "run.json"), host_escucha="127.0.0.1",
                           timeout_conexion=0.6, dormir=lambda s: None, log=lambda m: None)

    def tearDown(self):
        self.d.cerrar_escucha()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ping_falso(self, host, puerto):
        if len(self.pings) > 1:
            return self.pings.pop(0)
        return self.pings[0] if self.pings else None

    def escribir_config(self, obj, crudo=None):
        with open(os.path.join(self.home, "BlockHost", "config.json"), "w") as f:
            f.write(crudo if crudo is not None else json.dumps(obj))

    def dormido(self):
        self.d.recargar()
        self.sc.activo = "inactive"
        self.d.entrar_durmiendo("prueba")
        self.assertIsNotNone(self.d.escucha)
        self.assertEqual(self.d.escucha.puerto, self.puerto)

    def con_cliente(self, funcion, ticks=12):
        """Corre funcion(sock) en un hilo mientras el demonio atiende con tick()."""
        res = {}

        def hilo():
            try:
                with socket.create_connection(("127.0.0.1", self.puerto), timeout=5) as s:
                    res["valor"] = funcion(s)
            except Exception as e:
                res["error"] = e
        t = threading.Thread(target=hilo)
        t.start()
        for _ in range(ticks):
            if not t.is_alive():
                break
            self.d.tick()
        t.join(5)
        return res


# ---------------------------------------------------------------- protocolo
class PruebaProtocolo(unittest.TestCase):
    def test_varint_ida_y_vuelta(self):
        for n in (0, 1, 2, 127, 128, 255, 300, 25565, 2097151, 2097152, 2147483647, -1, -2147483648):
            b = D.codificar_varint(n)
            self.assertLessEqual(len(b), 5)
            self.assertEqual(D.decodificar_varint(b + b"\x99"), (n, len(b)))

    def test_varint_valores_conocidos(self):
        self.assertEqual(D.codificar_varint(0), b"\x00")
        self.assertEqual(D.codificar_varint(128), b"\x80\x01")
        self.assertEqual(D.codificar_varint(25565), b"\xdd\xc7\x01")
        self.assertEqual(D.codificar_varint(-1), b"\xff\xff\xff\xff\x0f")

    def test_varint_mal(self):
        with self.assertRaises(D.ErrorProtocolo):
            D.decodificar_varint(b"\xff\xff\xff\xff\xff\x01")
        with self.assertRaises(D.ErrorProtocolo):
            D.decodificar_varint(b"\x80")

    def test_string(self):
        for t in ("", "localhost", "Ñandú ⛏ servidor", "x" * 300):
            b = D.codificar_string(t)
            self.assertEqual(D.decodificar_string(b), (t, len(b)))
        with self.assertRaises(D.ErrorProtocolo):
            D.decodificar_string(D.codificar_string("a" * 50), 0, 16)
        with self.assertRaises(D.ErrorProtocolo):
            D.decodificar_string(b"\x05ab")
        with self.assertRaises(D.ErrorProtocolo):
            D.decodificar_string(b"\x02\xff\xfe")

    def test_handshake(self):
        hs = handshake(774, 25565, 2)
        pid, cuerpo = D.decodificar_varint(hs[1:])[0], hs[2:]
        self.assertEqual(pid, 0)
        r = D.parsear_handshake(cuerpo)
        self.assertEqual(r, {"protocolo": 774, "direccion": "localhost", "puerto": 25565, "siguiente": 2})


# ---------------------------------------------------------------- escucha "durmiendo"
class PruebaDurmiendo(Base):
    def test_status_y_ping(self):
        self.dormido()

        def cliente(s):
            s.sendall(handshake(767, self.puerto, 1) + D.armar_paquete(0x00))
            pid, cuerpo = leer_paquete(s)
            self.assertEqual(pid, 0)
            datos = json.loads(D.decodificar_string(cuerpo)[0])
            carga = struct.pack(">q", 123456789)
            s.sendall(D.armar_paquete(0x01, carga))
            pid2, cuerpo2 = leer_paquete(s)
            return datos, pid2, cuerpo2, carga

        res = self.con_cliente(cliente)
        self.assertNotIn("error", res, res.get("error"))
        datos, pid2, cuerpo2, carga = res["valor"]
        self.assertEqual(datos["version"], {"name": "Durmiendo", "protocol": 767})
        self.assertEqual(datos["players"], {"max": 7, "online": 0})
        self.assertEqual(datos["description"]["text"], "Servidor dormido - entra para despertarlo")
        self.assertEqual((pid2, cuerpo2), (1, carga))
        self.assertEqual(self.sc.cuantas("start"), 0)
        self.assertEqual(self.d.estado, "durmiendo")
        self.assertIsNotNone(self.d.escucha)

    def test_ping_jugadores_contra_dormido(self):
        """ping_jugadores (el que usa el demonio) entiende la respuesta: 0 jugadores."""
        self.dormido()
        res = {}
        t = threading.Thread(target=lambda: res.setdefault("n", D.ping_jugadores("127.0.0.1", self.puerto, 3)))
        t.start()
        for _ in range(10):
            if not t.is_alive():
                break
            self.d.tick()
        t.join(5)
        self.assertEqual(res.get("n"), 0)
        self.assertEqual(self.sc.cuantas("start"), 0)

    def test_login_despierta(self):
        self.dormido()

        def cliente(s):
            login = D.armar_paquete(0x00, D.codificar_string("Steve") + b"\x11" * 16)
            s.sendall(handshake(774, self.puerto, 2) + login)
            return leer_paquete(s)

        res = self.con_cliente(cliente)
        self.assertNotIn("error", res, res.get("error"))
        pid, cuerpo = res["valor"]
        self.assertEqual(pid, 0)
        msg = json.loads(D.decodificar_string(cuerpo)[0])
        self.assertEqual(msg, {"text": "El servidor se está prendiendo. Vuelve a entrar en 1 minuto."})
        self.assertEqual(self.sc.llamadas.count(("start", "minecraft.service")), 1)
        self.assertEqual(self.d.estado, "despertando")
        self.assertIsNone(self.d.escucha)
        # el puerto quedo libre para Minecraft
        self.assertTrue(D.puerto_libre(self.puerto, "127.0.0.1"))
        # cuando Minecraft responde al ping pasa a despierto
        self.pings = [0]
        self.reloj.t += 6
        self.d.evaluar()
        self.assertEqual(self.d.estado, "despierto")

    def test_transfer_tambien_despierta(self):
        self.dormido()
        res = self.con_cliente(lambda s: (s.sendall(handshake(774, self.puerto, 3) +
                                                    D.armar_paquete(0x00, D.codificar_string("Alex") + b"\0" * 16)),
                                          leer_paquete(s))[1])
        self.assertNotIn("error", res, res.get("error"))
        self.assertEqual(self.sc.cuantas("start"), 1)

    def test_legacy_fe_no_despierta(self):
        self.dormido()
        res = self.con_cliente(lambda s: (s.sendall(b"\xfe\x01\xfa"), s.recv(100))[1])
        self.assertIn(res.get("valor", b""), (b"",))     # cerrado sin respuesta
        self.assertEqual(self.sc.cuantas("start"), 0)
        self.assertEqual(self.d.estado, "durmiendo")

    def test_basura_no_despierta(self):
        self.dormido()
        for basura in (b"GET / HTTP/1.1\r\nHost: x\r\n\r\n", b"\x16\x03\x01\x02\x00\x01\x00\x01\xfc\x03\x03",
                       b"\x05\x01\x02\x03\x04\x05", os.urandom(64)):
            res = self.con_cliente(lambda s, basura=basura: (s.sendall(basura), s.recv(100))[1])
            self.assertEqual(res.get("valor", b""), b"")
        self.assertEqual(self.sc.cuantas("start"), 0)
        self.assertEqual(self.d.estado, "durmiendo")

    def test_login_sin_login_start_no_despierta(self):
        """Un escaner que manda handshake de login pero nada mas recibe el mensaje pero no prende nada."""
        self.dormido()
        res = self.con_cliente(lambda s: (s.sendall(handshake(774, self.puerto, 2)), leer_paquete(s))[1])
        self.assertNotIn("error", res, res.get("error"))
        self.assertEqual(res["valor"][0], 0)
        self.assertEqual(self.sc.cuantas("start"), 0)

    def test_paquete_gigante_rechazado(self):
        self.dormido()
        t0 = time.monotonic()
        res = self.con_cliente(lambda s: (s.sendall(D.codificar_varint(1_000_000) + b"\x00" * 100), s.recv(100))[1])
        self.assertEqual(res.get("valor", b""), b"")
        self.assertLess(time.monotonic() - t0, 2.5)     # se corta enseguida, no espera el millon de bytes
        self.assertEqual(self.sc.cuantas("start"), 0)
        r = D.atender_conexion(*self._par_con(D.codificar_varint(5000) + b"\x00"), timeout=1)
        self.assertEqual(r["tipo"], "basura")
        self.assertIn("tamano", r["error"])

    def _par_con(self, datos):
        a, b = socket.socketpair()
        b.sendall(datos)
        b.shutdown(socket.SHUT_WR)
        self.addCleanup(b.close)
        return a, 7

    def test_handshake_mas_de_2kb_rechazado(self):
        hs = D.codificar_varint(774) + D.codificar_string("a" * 3000) + struct.pack(">H", 1) + D.codificar_varint(2)
        r = D.atender_conexion(*self._par_con(D.armar_paquete(0x00, hs)), timeout=1)
        self.assertEqual(r["tipo"], "basura")
        self.assertFalse(r["despertar"])

    def test_rate_limit(self):
        self.dormido()
        self.assertTrue(self.d.despertar("uno"))
        self.assertEqual(self.sc.cuantas("start"), 1)
        # vuelve a dormirse enseguida (p.ej. fallo) y alguien entra a los 10 s: no se repite
        self.sc.activo = "inactive"
        self.d.entrar_durmiendo("prueba")
        self.reloj.t += 10
        self.assertFalse(self.d.despertar("dos"))
        self.assertEqual(self.sc.cuantas("start"), 1)
        self.assertEqual(self.d.estado, "durmiendo")
        self.reloj.t += 51
        self.assertTrue(self.d.despertar("tres"))
        self.assertEqual(self.sc.cuantas("start"), 2)

    def test_fallo_al_prender_vuelve_a_escuchar(self):
        self.dormido()
        self.sc.rc_start = 1
        self.assertFalse(self.d.despertar("x"))
        self.assertEqual(self.d.estado, "durmiendo")
        self.assertIsNotNone(self.d.escucha)

    def test_a_mitad_de_un_cambio_no_se_prende_ni_se_duerme(self):
        """BlockDeck apago Minecraft para cambiarle los mods: que alguien quiera entrar no puede prenderlo a medias."""
        self.dormido()
        for nombre in ("cambio-en-curso", "reemplazo.json"):
            marca = os.path.join(self.home, "BlockHost", nombre)
            open(marca, "w").close()
            os.utime(marca, (self.reloj(), self.reloj()))
            self.assertFalse(self.d.despertar("Ana quiere entrar"))
            self.assertEqual((self.sc.cuantas("start"), self.d.estado), (0, "durmiendo"))
            self.d.dormir_servidor()
            self.assertEqual(self.sc.cuantas("stop"), 0)
            for otra in (-3 * 3600, 3 * 3600):          # se cerro a la mitad, o la hora de la PC estaba mal: la marca deja de valer
                os.utime(marca, (self.reloj() + otra, self.reloj() + otra))
                self.assertFalse(self.d.cambiando())
        self.assertTrue(self.d.despertar("Ana quiere entrar"))

    def test_bandera_soltar(self):
        self.dormido()
        open(self.d.ruta_bandera, "w").close()
        self.d.tick()
        self.assertIsNone(self.d.escucha)
        self.assertEqual(self.d.estado, "despertando")
        self.assertFalse(os.path.exists(self.d.ruta_bandera))
        self.assertEqual(self.sc.cuantas("start"), 0)   # lo prende otro, no nosotros

    def test_desactivar_config_despierta(self):
        self.dormido()
        self.escribir_config({"despertador": {"activo": False, "minutos": 10}})
        self.d.evaluar()
        self.assertEqual(self.sc.cuantas("start"), 1)
        self.assertEqual(self.d.estado, "despertando")


# ---------------------------------------------------------------- estado despierto / vacio
class PruebaVacio(Base):
    def test_decidir_vacio_puro(self):
        f = D.decidir_vacio
        self.assertEqual(f(100, 3, 50, 0, 10), (None, False))
        self.assertEqual(f(100, None, 50, 0, 10), (None, False))
        self.assertEqual(f(100, 0, None, 0, 10), (100, False))
        self.assertEqual(f(699, 0, 100, 0, 10), (100, False))
        self.assertEqual(f(700, 0, 100, 0, 10), (100, True))
        self.assertEqual(f(700, 0, 100, 400, 10), (100, False))   # lo vimos encendido hace poco

    def test_apaga_tras_minutos_vacio(self):
        self.d.iniciar()
        self.assertEqual(self.d.estado, "despierto")
        self.pings = [0]
        for _ in range(20):                       # 20 x 30 s = 10 min exactos desde el primer ping vacio
            self.d.evaluar()
            self.assertEqual(self.d.estado, "despierto")
            self.reloj.t += 30
        self.d.evaluar()
        self.assertEqual(self.sc.cuantas("stop"), 1)
        self.assertEqual(self.d.estado, "durmiendo")
        self.assertIsNotNone(self.d.escucha)
        with open(self.d.ruta_estado) as f:
            e = json.load(f)
        self.assertEqual(set(e), {"estado", "desde", "vacio_desde", "jugadores", "minutos", "activo", "dormir_a"})
        self.assertEqual(e["estado"], "durmiendo")
        with open(self.d.ruta_run) as f:
            self.assertTrue(json.load(f)["durmiendo"])

    def test_dice_cuanto_falta(self):
        self.d.iniciar()
        self.pings = [0]
        self.d.evaluar()
        with open(self.d.ruta_estado) as f:
            e = json.load(f)
        self.assertEqual(D.faltan_para_dormir(e, self.d.dir_bh, self.reloj.t), 600)
        self.assertEqual(D.faltan_para_dormir(e, self.d.dir_bh, self.reloj.t + 240), 360)
        self.pings = [2]                                 # entro gente: ya no hay cuenta
        self.d.evaluar()
        with open(self.d.ruta_estado) as f:
            self.assertIsNone(D.faltan_para_dormir(json.load(f), self.d.dir_bh, self.reloj.t))

    def test_seguir_despierto_da_una_hora_y_luego_si_se_duerme(self):
        self.d.iniciar()
        self.pings = [0]
        self.d.evaluar()
        D.seguir_despierto(self.d.dir_bh, self.reloj.t)
        self.reloj.t += D.SEGUIR_S - 30
        self.d.evaluar()
        self.assertEqual(self.d.estado, "despierto")
        self.reloj.t += 60
        self.d.evaluar()
        self.assertEqual(self.d.estado, "durmiendo")

    def test_un_archivo_raro_no_lo_deja_despierto_para_siempre(self):
        for malo in ('{"hasta": 99999999999}', '{"hasta": true}', '{"hasta": "si"}', "[", "{}"):
            with open(D.ruta_seguir(self.d.dir_bh), "w") as f:
                f.write(malo)
            self.assertEqual(D.despierto_hasta(self.d.dir_bh, self.reloj.t), 0, malo)

    def test_jugador_reinicia_cuenta(self):
        self.d.iniciar()
        self.pings = [0] * 15 + [1] + [0]
        for _ in range(30):
            self.d.evaluar()
            self.reloj.t += 30
        self.assertEqual(self.sc.cuantas("stop"), 0)
        self.assertEqual(self.d.estado, "despierto")

    def test_ping_fallido_no_cuenta_como_vacio(self):
        self.d.iniciar()
        self.pings = [None]
        for _ in range(60):
            self.d.evaluar()
            self.reloj.t += 30
        self.assertEqual(self.sc.cuantas("stop"), 0)
        self.assertIsNone(self.d.vacio_desde)

    def test_minutos_cambian_sin_reinstalar(self):
        self.d.iniciar()
        self.pings = [0]
        self.d.evaluar()
        self.escribir_config({"despertador": {"activo": True, "minutos": 5}})
        self.reloj.t += 300
        self.d.evaluar()
        self.assertEqual(self.d.estado, "durmiendo")

    def test_inactivo_no_apaga_si_desactivado(self):
        self.escribir_config({"despertador": {"activo": False, "minutos": 5}})
        self.d.iniciar()
        self.pings = [0]
        for _ in range(30):
            self.d.evaluar()
            self.reloj.t += 30
        self.assertEqual(self.sc.cuantas("stop"), 0)

    def test_usuario_paro_el_servidor(self):
        self.d.iniciar()
        self.sc.activo = "inactive"
        self.d.evaluar()
        self.assertEqual(self.d.estado, "apagado")
        self.assertIsNone(self.d.escucha)                 # no escucha si lo paro el usuario
        self.sc.activo = "active"
        self.d.evaluar()
        self.assertEqual(self.d.estado, "despierto")

    def test_reinicio_del_demonio_sigue_dormido(self):
        self.d.iniciar()
        self.pings = [0]
        self.d.evaluar()
        self.reloj.t += 600
        self.d.evaluar()
        self.assertEqual(self.d.estado, "durmiendo")
        self.d.cerrar_escucha()
        d2 = D.Demonio("nova", self.home, ejecutar_systemctl=self.sc, reloj=self.reloj, ping=self.ping_falso,
                       ruta_bandera=self.d.ruta_bandera, ruta_run=self.d.ruta_run, host_escucha="127.0.0.1",
                       log=lambda m: None, dormir=lambda s: None)
        try:
            d2.iniciar()
            self.assertEqual(d2.estado, "durmiendo")
            self.assertIsNotNone(d2.escucha)
        finally:
            d2.cerrar_escucha()

    def test_despertando_sin_respuesta_vuelve_a_dormir(self):
        self.dormido()
        self.d.despertar("x")
        self.sc.activo = "failed"
        self.pings = [None]
        self.reloj.t += 30
        self.d.evaluar()
        self.assertEqual(self.d.estado, "despertando")
        self.reloj.t += 40
        self.d.evaluar()
        self.assertEqual(self.d.estado, "durmiendo")
        self.assertIsNotNone(self.d.escucha)


# ---------------------------------------------------------------- config y CLI
class PruebaConfig(Base):
    def setUp(self):
        super().setUp()
        self.avisos = []
        antes = D.log
        D.log = self.avisos.append
        self.addCleanup(setattr, D, "log", antes)

    def test_servicio_raro_se_ignora(self):
        D._AVISADO.clear()
        for raro in ("../../etc/x", "Minecraft", "mc fabric", "mc.service.x", "1mc", "ufw", "ssh", "minecraftx", "mc-" + "a" * 33, "x; rm -rf /", "", 5, ["minecraft"]):
            self.avisos.clear()
            self.assertEqual(D.normalizar_config({"servicio": raro}, "/h")["servicio"], "minecraft", raro)
            self.assertEqual(len(self.avisos), 1, raro)      # lo anota
        self.assertEqual(D.normalizar_config({"servicio": "mc-" + "a" * 32}, "/h")["servicio"], "mc-" + "a" * 32)
        self.assertEqual(D.normalizar_config({"servicio": "mc-fabric.service"}, "/h")["servicio"], "mc-fabric")
        self.avisos.clear()
        D.normalizar_config({"servicio": 5}, "/h")
        self.avisos.clear()
        D.normalizar_config({"servicio": 5}, "/h")      # el mismo valor malo no se vuelve a anotar
        D.normalizar_config({"servicio": 5}, "/h")
        self.assertEqual(self.avisos, [])
        D.normalizar_config({}, "/h")
        self.assertEqual(self.avisos, [])

    def test_config_invalida_defaults(self):
        n = D.normalizar_config
        defecto = {"activo": False, "minutos": 10, "servicio": "minecraft",
                   "carpeta": os.path.join("/h", "minecraft-server"), "idioma": "es"}
        self.assertEqual(n(None, "/h"), defecto)
        self.assertEqual(n([1, 2], "/h"), defecto)
        self.assertEqual(n({"despertador": "si"}, "/h"), defecto)
        mal = {"despertador": {"activo": "true", "minutos": "15"}, "servicio": "x; rm -rf /",
               "carpeta": "relativa/../x"}
        self.assertEqual(n(mal, "/h"), defecto)
        self.assertEqual(n({"despertador": {"activo": 1, "minutos": True}}, "/h"), defecto)
        self.assertEqual(n({"servicio": "--now"}, "/h")["servicio"], "minecraft")
        self.assertEqual(n({"carpeta": "/srv/../etc"}, "/h")["carpeta"], defecto["carpeta"])

    def test_config_valida(self):
        c = D.normalizar_config({"despertador": {"activo": True, "minutos": 30}, "servicio": "mc-fabric",
                                 "carpeta": "/srv/mc"}, "/h")
        self.assertEqual(c, {"activo": True, "minutos": 30, "servicio": "mc-fabric", "carpeta": "/srv/mc", "idioma": "es"})
        self.assertEqual(D.normalizar_config({"despertador": {"idioma": "pt"}}, "/h")["idioma"], "pt")
        for raro in ("xx", ["en"], None):
            self.assertEqual(D.normalizar_config({"despertador": {"idioma": raro}}, "/h")["idioma"], "es")

    def test_los_jugadores_lo_leen_en_el_idioma_elegido(self):
        D.poner_idioma(os.path.join(self.home, "BlockHost"), "en")
        self.d.recargar()
        self.assertEqual(self.d.cfg["idioma"], "en")
        self.assertIn("Server asleep", D.json_status(770, 20, "en"))
        with self.assertRaises(ValueError):
            D.poner_idioma(os.path.join(self.home, "BlockHost"), "../x")
        self.assertEqual(D.normalizar_config({"despertador": {"minutos": 1}}, "/h")["minutos"], 5)
        self.assertEqual(D.normalizar_config({"despertador": {"minutos": 9999}}, "/h")["minutos"], 240)

    def test_config_rota_conserva_ultima_buena(self):
        self.escribir_config({"despertador": {"activo": True, "minutos": 42}})
        self.d.recargar()
        self.assertEqual(self.d.cfg["minutos"], 42)
        self.escribir_config(None, crudo='{"despertador": {"activo": tr')     # a medio escribir
        self.d.recargar()
        self.assertEqual(self.d.cfg["minutos"], 42)
        self.assertTrue(self.d.cfg["activo"])

    def test_config_ausente_defaults(self):
        os.remove(os.path.join(self.home, "BlockHost", "config.json"))
        self.d.recargar()
        self.assertEqual(self.d.cfg["minutos"], 10)
        self.assertFalse(self.d.cfg["activo"])

    def test_propiedades(self):
        p = D.leer_propiedades(os.path.join(self.home, "minecraft-server"))
        self.assertEqual(p, {"puerto": self.puerto, "max_jugadores": 7, "ip": ""})
        self.assertEqual(D.leer_propiedades(os.path.join(self.tmp, "no-existe")),
                         {"puerto": 25565, "max_jugadores": 20, "ip": ""})
        with open(os.path.join(self.home, "minecraft-server", "server.properties"), "w") as f:
            f.write("server-port=99999\nmax-players=abc\nserver-ip=999.1.1.1\n")
        self.assertEqual(D.leer_propiedades(os.path.join(self.home, "minecraft-server")),
                         {"puerto": 25565, "max_jugadores": 20, "ip": ""})

    def test_escritura_atomica(self):
        ruta = os.path.join(self.tmp, "x.json")
        D.escribir_atomico(ruta, '{"a":1}')
        D.escribir_atomico(ruta, '{"a":2}')
        with open(ruta) as f:
            self.assertEqual(json.load(f), {"a": 2})
        self.assertEqual([n for n in os.listdir(self.tmp) if n.endswith(".tmp")], [])

    def test_escribir_en_casa_crea_lo_que_falta(self):
        ruta = os.path.join(self.tmp, "nueva", "BlockHost", "x.json")
        D.escribir_en_casa(ruta, '{"a":1}')
        with open(ruta) as f:
            self.assertEqual(json.load(f), {"a": 1})
        D.borrar_en_casa(ruta)
        self.assertEqual(os.listdir(os.path.dirname(ruta)), [])

    @unittest.skipUnless(D.SIN_ENLACES, "en Windows no escribe root")
    def test_root_no_sigue_un_enlace_que_puso_la_persona(self):
        """~/BlockHost -> /etc: root escribiria sus archivos (de la persona) en otra carpeta."""
        otro, casa = os.path.join(self.tmp, "otro"), os.path.join(self.tmp, "casa2")
        os.makedirs(otro)
        os.makedirs(os.path.join(casa, "minecraft-server"))
        os.symlink(otro, os.path.join(casa, "BlockHost"))
        with open(os.path.join(otro, "despertador-estado.json"), "w") as f:
            f.write("de otro")
        with self.assertRaises(OSError):
            D.escribir_en_casa(os.path.join(casa, "BlockHost", "config.json"), "{}")
        with self.assertRaises(OSError):
            D.borrar_en_casa(os.path.join(casa, "BlockHost", "despertador-estado.json"))
        dijo = []
        d = D.Demonio("nova", casa, ejecutar_systemctl=self.sc, reloj=self.reloj, ping=self.ping_falso,
                      ruta_bandera=os.path.join(self.tmp, "b2"), ruta_run=os.path.join(self.tmp, "r2.json"), log=dijo.append)
        d.guardar()
        self.assertEqual(sorted(os.listdir(otro)), ["despertador-estado.json"])
        with open(os.path.join(otro, "despertador-estado.json")) as f:
            self.assertEqual(f.read(), "de otro")
        self.assertTrue(any("no se pudo guardar" in x for x in dijo))

    def test_estado_cli_no_instalado(self):
        r = D.cmd_estado(ejecutar=self.sc, ruta_unidad=os.path.join(self.tmp, "no.service"), home=self.home)
        self.assertEqual(r["instalado"], False)
        self.assertEqual(r["activo"], False)
        self.assertEqual(r["estado"], "apagado")
        self.assertEqual(r["minutos"], 10)

    def test_estado_cli_instalado(self):
        unidad = os.path.join(self.tmp, "u.service")
        open(unidad, "w").close()
        self.d.iniciar()
        self.pings = [2]
        self.d.evaluar()
        r = D.cmd_estado(ejecutar=self.sc, ruta_unidad=unidad, home=self.home)
        self.assertEqual((r["instalado"], r["activo"], r["estado"], r["jugadores"]), (True, True, "despierto", 2))
        self.sc.activo = "inactive"                       # demonio caido
        r = D.cmd_estado(ejecutar=self.sc, ruta_unidad=unidad, home=self.home)
        self.assertEqual((r["activo"], r["estado"]), (False, "desconocido"))

    def test_cli_siempre_json(self):
        script = os.path.join(MINIPC, "despertador.py")
        for args in (["--estado"], ["--nada"], ["--instalar", "Root;x", "10"], ["--instalar", "nova", "3"],
                     ["--desinstalar"]):
            p = subprocess.run([sys.executable, script] + args, capture_output=True, text=True, timeout=30)
            self.assertNotIn("Traceback", p.stderr, args)
            obj = json.loads(p.stdout)
            self.assertIsInstance(obj, dict)
            if args[0] != "--estado":
                self.assertFalse(obj["ok"])
        p = subprocess.run([sys.executable, script, "--soltar"], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0)

    def test_soltar(self):
        run = os.path.join(self.tmp, "run.json")
        band = os.path.join(self.tmp, "band")
        t0 = time.monotonic()
        self.assertEqual(D.cmd_soltar(run, band), 0)               # sin demonio: sale enseguida
        self.assertFalse(os.path.exists(band))
        with open(run, "w") as f:
            json.dump({"pid": 4242, "puerto": self.puerto, "durmiendo": True}, f)
        estados = [False, False, True]
        self.assertEqual(D.cmd_soltar(run, band, vivo=lambda p: p == 4242,
                                      libre=lambda p: estados.pop(0)), 0)
        self.assertTrue(os.path.exists(band))
        self.assertEqual(D.cmd_soltar(run, band, espera=0.3, vivo=lambda p: True, libre=lambda p: False), 0)
        self.assertLess(time.monotonic() - t0, 3)

    def test_unidad_y_dropin(self):
        u = D._unidad("nova", "minecraft")
        self.assertIn("ExecStart=/usr/bin/python3 /usr/local/lib/blockhost/despertador.py --demonio nova", u)
        self.assertIn("After=network-online.target minecraft.service", u)
        self.assertIn("Restart=on-failure", u)
        self.assertIn("ExecStartPre=-+/usr/bin/python3 /usr/local/lib/blockhost/despertador.py --soltar",
                      D._dropin())


if __name__ == "__main__":
    unittest.main(verbosity=2)
