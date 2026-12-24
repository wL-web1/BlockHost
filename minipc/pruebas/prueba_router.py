"""Contra un router de mentira: la entrada se abre, se recuerda, se vuelve a abrir y se cierra. Solo la de Minecraft."""
import http.server
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import novamc  # noqa: E402
import router as R  # noqa: E402

DESCRIPCION = """<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device><deviceList><device><serviceList><service>
<serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType><controlURL>{control}</controlURL></service></serviceList></device></deviceList></device></root>"""


class RouterFalso:
    """Contesta la busqueda (UDP) y las ordenes (HTTP) como un router de casa."""

    def __init__(self, ip="203.0.113.9", permite=True, control="/ctl", location=None):
        self.ip, self.permite, self.control = ip, permite, control
        self.entradas = {}                          # puerto (TCP) o (puerto, "UDP") -> ip de casa
        self.detalle = {}                           # la misma llave -> {"dentro", "nombre", "resta"}
        self.plazos, self.solo_suyas = True, False  # acepta entradas con plazo; no deja borrar la de otra PC
        falso = self

        class Pagina(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self._contestar(200, DESCRIPCION.format(control=falso.control))

            def do_POST(self):
                cuerpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
                nombre = re.search(r"#(\w+)", self.headers["SOAPAction"]).group(1)
                d = dict(re.findall(r"<(New\w+)>([^<]*)</", cuerpo))
                self._contestar(*falso.orden(nombre, d))

            def _contestar(self, codigo, texto):
                self.send_response(codigo)
                self.end_headers()
                self.wfile.write(texto.encode())

            def log_message(self, *a):
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pagina)
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind(("127.0.0.1", 0))
        self.location = location or f"http://127.0.0.1:{self.http.server_address[1]}/d.xml"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        threading.Thread(target=self._buscar, daemon=True).start()

    def _buscar(self):
        while True:
            try:
                _, quien = self.udp.recvfrom(2048)
                self.udp.sendto(f"HTTP/1.1 200 OK\r\nLOCATION: {self.location}\r\n\r\n".encode(), quien)
            except OSError:
                return

    def orden(self, nombre, d):
        falla = lambda n: (500, f"<e><errorCode>{n}</errorCode></e>")
        puerto = int(d.get("NewExternalPort") or 0)
        puerto = (puerto, "UDP") if d.get("NewProtocol") == "UDP" else puerto
        if nombre == "GetExternalIPAddress":
            return 200, f"<r><NewExternalIPAddress>{self.ip}</NewExternalIPAddress></r>"
        if nombre == "GetSpecificPortMappingEntry":
            if puerto not in self.entradas:
                return falla(714)
            x = self.detalle.get(puerto, {})
            return 200, (f"<r><NewInternalClient>{self.entradas[puerto]}</NewInternalClient><NewInternalPort>{x.get('dentro', d['NewExternalPort'])}</NewInternalPort>"
                         f"<NewPortMappingDescription>{x.get('nombre', '')}</NewPortMappingDescription><NewLeaseDuration>{x.get('resta', 0)}</NewLeaseDuration></r>")
        if not self.permite:
            return falla(606)
        if nombre == "AddPortMapping":
            if self.entradas.get(puerto, d["NewInternalClient"]) != d["NewInternalClient"]:
                return falla(718)
            if int(d["NewLeaseDuration"]) and not self.plazos:
                return falla(725)
            self.entradas[puerto] = d["NewInternalClient"]
            self.detalle[puerto] = {"dentro": int(d["NewInternalPort"]), "nombre": d["NewPortMappingDescription"], "resta": int(d["NewLeaseDuration"])}
        else:
            if self.solo_suyas and self.entradas.get(puerto) != "127.0.0.1":
                return falla(606)
            self.entradas.pop(puerto, None)
            self.detalle.pop(puerto, None)
        return 200, "<r/>"

    def cerrar(self):
        self.http.shutdown()
        self.http.server_close()
        self.udp.close()


class PruebaRouter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.props(puerto=25570)
        for p in (mock.patch.dict(novamc.CONFIG, server_dir=self.tmp), mock.patch.object(R, "GUARDADO", os.path.join(self.tmp, "b", "router.json")),
                  mock.patch.object(R, "ESPERA_S", 0.6), mock.patch.object(R, "_publica", lambda ip: ip == "203.0.113.9")):
            p.start()
            self.addCleanup(p.stop)

    def props(self, puerto=25565, lista="true", cuentas="true"):
        with open(os.path.join(self.tmp, "server.properties"), "w") as f:
            f.write(f"server-port={puerto}\nwhite-list={lista}\nonline-mode={cuentas}\nrcon.port=25575\n")

    def con(self, **k):
        r = RouterFalso(**k)
        self.addCleanup(r.cerrar)
        p = mock.patch.object(R, "BUSCAR", r.udp.getsockname())
        p.start()
        self.addCleanup(p.stop)
        return r

    def test_abre_y_cierra_solo_el_puerto_de_minecraft(self):
        r = self.con()
        self.assertEqual(R.hacer("ver")["estado"], "cerrado")
        self.assertEqual(r.entradas, {})
        d = R.hacer("abrir")
        self.assertEqual((d["ok"], d["estado"], d["ip"], d["puerto"]), (True, "abierto", "203.0.113.9", 25570))
        self.assertEqual(r.entradas, {25570: "127.0.0.1"})
        self.assertEqual(R.hacer("ver")["estado"], "abierto")
        self.assertTrue(R.hacer("cerrar")["ok"])
        self.assertEqual(r.entradas, {})

    def test_consola_y_celular_abre_su_puerto_por_tcp_y_por_udp(self):
        r = self.con()
        with mock.patch.object(R.bedrock, "puerto_puesto", lambda srv: 19132):
            self.assertEqual(R.hacer("abrir")["bedrock"], 19132)
            self.assertEqual(set(r.entradas), {25570, 19132, (19132, "UDP")})
            self.assertEqual(R.hacer("ver")["bedrock"], 19132)
            r.entradas.clear()
            self.assertEqual(R.hacer("mantener")["bedrock"], 19132)
            r.entradas[19132, "UDP"] = "192.168.1.77"                        # otra PC de la casa ya la usa
            d = R.hacer("mantener")
            self.assertEqual((d["ok"], d["estado"], d["bedrock"]), (True, "abierto", None))
            r.entradas[19132, "UDP"] = "127.0.0.1"
        R.hacer("mantener")                                                 # ya se quito: se cierra sola
        self.assertEqual(set(r.entradas), {25570})
        with mock.patch.object(R.bedrock, "puerto_puesto", lambda srv: 19132):
            R.hacer("mantener")
            R.hacer("cerrar")
        self.assertEqual(r.entradas, {})

    def test_si_el_router_se_reinicia_se_vuelve_a_abrir_solo_si_estaba_abierta(self):
        r = self.con()
        R.hacer("mantener")
        self.assertEqual(r.entradas, {})
        R.hacer("abrir")
        r.entradas.clear()
        self.assertEqual(R.hacer("mantener")["estado"], "abierto")
        self.assertEqual(list(r.entradas), [25570])
        R.hacer("cerrar")
        R.hacer("mantener")
        self.assertEqual(r.entradas, {})

    def test_si_cambia_el_puerto_del_servidor_se_cierra_el_viejo(self):
        r = self.con()
        R.hacer("abrir")
        self.props(puerto=25580)
        R.hacer("mantener")
        self.assertEqual(list(r.entradas), [25580])

    # ---- la PC cambio de IP
    def cambio_de_ip(self, r, nombre="BlockHost"):
        """La entrada que abrio BlockDeck quedo apuntando a la IP que esta PC tenia antes."""
        R.hacer("abrir")
        r.entradas[25570], r.detalle[25570]["nombre"] = "192.168.1.40", nombre
        R._guardar({**R._leer(), "pc": "192.168.1.40"})

    def test_si_la_pc_cambia_de_ip_la_entrada_la_sigue(self):
        r = self.con()
        self.cambio_de_ip(r)
        with mock.patch.object(R, "_contesta", lambda ip, puerto: False):
            self.assertEqual(R.hacer("ver")["estado"], "cerrado")           # hoy no entra nadie: no se dice "abierta"
            self.assertEqual(r.entradas, {25570: "192.168.1.40"})           # ver no cambia nada
            self.assertEqual(R.hacer("mantener")["estado"], "abierto")
        self.assertEqual(r.entradas, {25570: "127.0.0.1"})
        self.assertEqual(R._leer()["pc"], "127.0.0.1")

    def test_consola_y_celular_tambien_sigue_a_la_pc(self):
        r = self.con()
        with mock.patch.object(R.bedrock, "puerto_puesto", lambda srv: 19132), mock.patch.object(R, "_contesta", lambda ip, puerto: False):
            self.cambio_de_ip(r)
            r.entradas[19132] = r.entradas[19132, "UDP"] = "192.168.1.40"
            self.assertEqual(R.hacer("mantener")["bedrock"], 19132)
        self.assertEqual(set(r.entradas.values()), {"127.0.0.1"})

    def test_la_ip_de_antes_puede_ser_ahora_de_otra_pc(self):
        """Si ahi contesta alguien, si la entrada no la puso BlockDeck o si no consta que esa IP fuera nuestra, no se toca."""
        for caso, nombre, contesta, pc in (("contesta", "BlockHost", True, "192.168.1.40"), ("de otro", "Xbox", False, "192.168.1.40"),
                                           ("sin saber", "BlockHost", False, None)):
            with self.subTest(caso):
                r = self.con()
                self.cambio_de_ip(r, nombre)
                R._guardar({**R._leer(), "pc": pc})
                with mock.patch.object(R, "_contesta", lambda ip, puerto, c=contesta: c):
                    self.assertEqual(R.hacer("mantener")["estado"], "ocupado")
                self.assertEqual(r.entradas, {25570: "192.168.1.40"})

    def test_si_el_router_no_deja_mover_la_de_antes_queda_ocupada(self):
        r = self.con()
        self.cambio_de_ip(r)
        r.solo_suyas = True
        with mock.patch.object(R, "_contesta", lambda ip, puerto: False):
            self.assertEqual(R.hacer("abrir")["estado"], "ocupado")

    # ---- otro numero de entrada
    def test_ocupada_ofrece_la_primera_libre_y_la_abre_si_se_pide(self):
        r = self.con()
        r.entradas.update({25570: "192.168.1.77", 25566: "192.168.1.77"})
        self.assertEqual(R.hacer("ver")["libre"], 25567)
        self.assertEqual(R.hacer("abrir")["estado"], "ocupado")             # sin pedirlo no se cambia la direccion
        d = R.hacer("abrir", otra=True)
        self.assertEqual((d["ok"], d["estado"], d["puerto"]), (True, "abierto", 25567))
        self.assertEqual((r.entradas[25567], r.detalle[25567]["dentro"]), ("127.0.0.1", 25570))
        self.assertEqual((R.hacer("ver")["estado"], R.hacer("ver")["puerto"]), ("abierto", 25567))
        self.assertTrue(R.hacer("cerrar")["ok"])
        self.assertEqual(r.entradas, {25570: "192.168.1.77", 25566: "192.168.1.77"})

    def test_la_otra_entrada_se_mantiene_y_sigue_al_servidor(self):
        r = self.con()
        r.entradas[25570] = "192.168.1.77"
        R.hacer("abrir", otra=True)
        del r.entradas[25566]
        self.assertEqual(R.hacer("mantener")["puerto"], 25566)              # el router se reinicio
        self.props(puerto=25580)
        self.assertEqual(R.hacer("mantener")["puerto"], 25566)              # cambio el puerto del servidor: la direccion de los amigos no
        self.assertEqual((set(r.entradas), r.detalle[25566]["dentro"]), ({25570, 25566}, 25580))
        self.assertTrue(R.olvidar()["ok"])
        self.assertEqual(r.entradas, {25570: "192.168.1.77"})

    def test_no_ofrece_la_de_otro_servidor_de_esta_pc_ni_si_no_queda_ninguna(self):
        r = self.con()
        r.entradas[25570] = "192.168.1.77"
        with mock.patch.object(R, "_de_esta_pc", lambda: {25566, 25567}):
            self.assertEqual(R.hacer("ver")["libre"], 25568)
        r.entradas.update({n: "192.168.1.77" for n in range(25566, 25576)})
        self.assertIsNone(R.hacer("ver")["libre"])
        self.assertEqual(R.hacer("abrir", otra=True)["estado"], "ocupado")

    def test_dos_servidores_de_esta_pc_no_se_quitan_la_entrada(self):
        r = self.con()
        r.entradas[25570] = "127.0.0.1"
        r.detalle[25570] = {"dentro": 25566, "nombre": R.NOMBRE, "resta": 0}
        R._guardar({"version": 1, "abierto": True, "puerto": 25570, "dentro": 25570, "pc": "127.0.0.1"})
        with mock.patch.object(R, "_de_esta_pc", lambda: {25566, 25570}):
            self.assertEqual(R.hacer("abrir")["estado"], "ocupado")
            R.hacer("cerrar")
            self.props(puerto=25580)          # y al cambiar de puerto tampoco cierra la que ahora es del otro
            R._guardar({"version": 1, "abierto": True, "puerto": 25570, "dentro": 25570, "pc": "127.0.0.1"})
            self.assertEqual(R.hacer("abrir")["estado"], "abierto")
        self.assertEqual(r.detalle[25570]["dentro"], 25566)

    # ---- el plazo
    def test_solo_quien_renueva_pone_plazo(self):
        """Con plazo y sin nadie que la renueve, los amigos se caerian al cerrar BlockDeck."""
        r = self.con()
        R.hacer("renovar")
        self.assertEqual(r.entradas, {})                                    # nadie la abrio: renovar no abre nada
        R.hacer("abrir")
        R.hacer("mantener")
        self.assertEqual(r.detalle[25570]["resta"], 0)
        R.hacer("renovar")
        self.assertEqual(r.detalle[25570]["resta"], R.PLAZO_S)

    def test_se_renueva_a_la_mitad_y_no_a_cada_rato(self):
        r = self.con()
        R.hacer("abrir")
        R.hacer("renovar")
        for resta, queda in ((R.PLAZO_S * 3 // 4, R.PLAZO_S * 3 // 4), (R.PLAZO_S // 3, R.PLAZO_S)):
            r.detalle[25570]["resta"] = resta
            R.hacer("renovar")
            self.assertEqual(r.detalle[25570]["resta"], queda)

    def test_un_router_que_siempre_dice_el_plazo_entero_tambien_se_renueva(self):
        self.con()
        R.hacer("abrir")
        R.hacer("renovar")
        R._guardar({**R._leer(), "renovada": R.time.time() - R.PLAZO_S * 0.6})
        with mock.patch.object(R.Router, "abrir", autospec=True) as abrir:
            R.hacer("renovar")
        abrir.assert_called_once()

    def test_si_ya_nadie_renueva_la_app_le_quita_el_plazo(self):
        r = self.con()
        R.hacer("abrir")
        R.hacer("renovar")
        R.hacer("mantener")
        self.assertEqual(r.detalle[25570]["resta"], R.PLAZO_S)              # va bien: no se toca
        r.detalle[25570]["resta"] = R.PLAZO_S // 5
        R.hacer("mantener")
        self.assertEqual(r.detalle[25570]["resta"], 0)

    def test_un_router_sin_plazos_se_queda_como_estaba(self):
        r = self.con()
        r.plazos = False
        R.hacer("abrir")
        self.assertEqual(R.hacer("renovar")["estado"], "abierto")
        self.assertEqual((r.entradas, r.detalle[25570]["resta"]), ({25570: "127.0.0.1"}, 0))
        with mock.patch.object(R.Router, "abrir", side_effect=AssertionError("ya se sabe que no acepta")):
            self.assertEqual(R.hacer("renovar")["estado"], "abierto")

    def test_dos_ordenes_a_la_vez_no_se_pisan(self):
        """El vigilante renueva mientras la persona cierra: si se cruzan, quedaria abierta despues de cerrarla."""
        r = self.con()
        R.hacer("abrir")
        dentro, sigue, de_verdad = threading.Event(), threading.Event(), R.buscar

        def lento():
            dentro.set()
            sigue.wait(5)
            return de_verdad()
        with mock.patch.object(R, "buscar", lento):
            uno = threading.Thread(target=R.hacer, args=("renovar",))
            uno.start()
            dentro.wait(5)
            dos = threading.Thread(target=R.hacer, args=("cerrar",))
            dos.start()
            dos.join(0.3)
            self.assertTrue(dos.is_alive(), "cerro sin esperar a la que iba primero")
            sigue.set()
            uno.join(20)
            dos.join(20)
        self.assertEqual((r.entradas, R._leer()["abierto"]), ({}, False))

    def test_cerrar_sin_que_conteste_el_router_no_la_da_por_cerrada(self):
        """UPnP sin tiempo de vida deja la entrada para siempre: si el router no contesto, sigue abierta y se dice."""
        r = self.con()
        R.hacer("abrir")
        with mock.patch.object(R, "BUSCAR", ("127.0.0.1", 9)):
            d = R.hacer("cerrar")
        self.assertEqual((d["ok"], d["estado"]), (False, "sin_router"))
        self.assertEqual(R._leer()["abierto"], True)
        self.assertEqual(r.entradas, {25570: "127.0.0.1"})
        self.assertTrue(R.hacer("cerrar")["ok"])          # cuando contesta, se cierra de verdad
        self.assertEqual((r.entradas, R._leer()["abierto"]), ({}, False))

    def test_si_no_se_pudo_cerrar_no_se_vuelve_a_abrir_sola_y_se_sigue_intentando(self):
        r = self.con()
        R.hacer("abrir")
        with mock.patch.object(R, "BUSCAR", ("127.0.0.1", 9)):
            R.hacer("cerrar")
            self.assertIs(R.hacer("ver")["por_cerrar"], True)
        self.assertIs(R.hacer("ver")["por_cerrar"], True)
        R.hacer("mantener")
        self.assertEqual((r.entradas, R._leer()["abierto"]), ({}, False))
        self.assertNotIn("por_cerrar", R.hacer("ver"))
        R.hacer("abrir")
        self.assertNotIn("por_cerrar", R.hacer("ver"))

    def test_si_el_router_dice_que_si_pero_no_la_cierra(self):
        r = self.con()
        R.hacer("abrir")
        with mock.patch.object(R.Router, "cerrar", lambda *a, **k: None):
            self.assertFalse(R.hacer("cerrar")["ok"])
        self.assertEqual(R._leer()["abierto"], True)
        self.assertEqual(r.entradas, {25570: "127.0.0.1"})

    def test_la_entrada_de_otra_pc_no_se_toca(self):
        r = self.con()
        r.entradas[25570] = "192.168.1.77"
        self.assertEqual(R.hacer("abrir"), {"ok": False, "estado": "ocupado", "libre": 25566, "ip_antes": None})
        R.hacer("cerrar")
        self.assertEqual(r.entradas, {25570: "192.168.1.77"})

    def test_olvidar_cierra_lo_que_quedo_abierto_aunque_el_servidor_ya_no_este(self):
        r = self.con()
        R.hacer("abrir")
        r.entradas[25565] = "127.0.0.1"          # el puerto de siempre es de otro servidor de esta PC
        os.remove(os.path.join(self.tmp, "server.properties"))
        self.assertTrue(R.olvidar()["ok"])
        self.assertEqual(r.entradas, {25565: "127.0.0.1"})
        self.assertFalse(R._leer()["abierto"])

    def test_olvidar_no_toca_la_de_otra_pc(self):
        r = self.con()
        R.hacer("abrir")
        r.entradas[25570] = "192.168.1.77"
        self.assertTrue(R.olvidar()["ok"])
        self.assertEqual(r.entradas, {25570: "192.168.1.77"})

    def test_olvidar_sin_nada_abierto_ni_busca_el_router(self):
        with mock.patch.object(R, "buscar", side_effect=AssertionError("no hacia falta")):
            self.assertTrue(R.olvidar()["ok"])
            R._guardar({"version": 1, "abierto": False})
            self.assertTrue(R.olvidar()["ok"])

    def test_olvidar_sin_router_que_conteste_lo_dice(self):
        self.con()
        R.hacer("abrir")
        with mock.patch.object(R, "BUSCAR", ("127.0.0.1", 9)):
            self.assertFalse(R.olvidar()["ok"])
        self.assertTrue(R._leer()["abierto"])

    def _de(self, contesta=None, falla=None):
        """olvidar_de con el proceso de mentira: el de verdad buscaria el router de esta casa."""
        p = mock.Mock(id="amigos", datos=os.path.join(self.tmp, "b"))
        with mock.patch.object(R.subprocess, "run", return_value=mock.Mock(stdout=contesta), side_effect=falla) as correr:
            return R.olvidar_de(p), correr

    def test_olvidar_de_otro_servidor(self):
        self.assertEqual(self._de()[1].call_count, 0)          # nunca se abrio: ni un proceso
        self.assertTrue(self._de()[0])
        R._guardar({"version": 1, "abierto": True, "puerto": 25570})
        bien, correr = self._de(b'{"ok": true, "estado": "cerrado"}')
        self.assertTrue(bien)
        self.assertEqual((correr.call_args.args[0][-1], correr.call_args.kwargs["env"]["BLOCKHOST_SERVIDOR"]), ("olvidar", "amigos"))
        for k in ({"contesta": b'{"ok": false, "estado": "sin_router"}'}, {"contesta": b""}, {"falla": R.subprocess.TimeoutExpired("x", 1)}, {"falla": OSError()}):
            with self.subTest(k):
                self.assertFalse(self._de(**k)[0])

    def test_si_no_se_puede_dice_por_que(self):
        r = self.con(ip="100.72.1.4")
        self.assertEqual(R.hacer("abrir")["estado"], "proveedor")
        r.ip, r.permite = "203.0.113.9", False
        self.assertEqual(R.hacer("abrir")["estado"], "sin_router")
        with mock.patch.object(R, "BUSCAR", ("127.0.0.1", 9)):
            self.assertEqual(R.hacer("ver")["estado"], "sin_router")
        self.assertFalse(R._leer().get("abierto"))

    def test_segun_la_direccion_que_da_el_router_se_sabe_donde_se_corta(self):
        r = self.con()
        router = R.buscar()
        for ip, estado in (("100.64.0.1", "proveedor"), ("100.127.255.254", "proveedor"), ("192.0.0.4", "proveedor"),          # compartida por la compania
                           ("192.168.100.2", "dos_routers"), ("10.0.0.7", "dos_routers"), ("172.16.5.1", "dos_routers"),       # la dio otro router
                           ("", "sin_internet"), ("0.0.0.0", "sin_internet"), ("169.254.3.4", "sin_internet"), ("(null)", "sin_internet")):
            with self.subTest(ip):
                r.ip = ip
                self.assertEqual(R.como_esta(router, 25565), {"estado": estado})
        for r.ip, estado in (("192.168.100.2", "dos_routers"), ("", "sin_internet")):
            d = R.hacer("abrir")
            self.assertEqual((d["ok"], d["estado"], r.entradas), (False, estado, {}), "por ahi no se llega: no se abre nada")

    def test_un_corte_de_internet_no_olvida_la_entrada(self):
        r = self.con()
        R.hacer("abrir")
        r.ip = ""
        r.entradas.clear()
        self.assertEqual(R.hacer("mantener")["estado"], "sin_internet")
        r.ip = "203.0.113.9"
        self.assertEqual(R.hacer("mantener")["estado"], "abierto")

    def test_sin_lista_blanca_o_sin_cuentas_no_se_abre(self):
        r = self.con()
        self.props(lista="false")
        self.assertEqual(R.hacer("abrir")["estado"], "sin_lista")
        self.props(cuentas="false")
        self.assertEqual(R.hacer("abrir", sin_lista=True)["estado"], "sin_cuentas")
        self.assertEqual(r.entradas, {})

    def test_no_se_habla_con_una_direccion_de_afuera(self):
        """Un aparato que miente no puede mandar a BlockDeck a pedir otra pagina."""
        for k in ({"location": "http://198.51.100.7/d.xml"}, {"control": "http://198.51.100.7/ctl"}):
            with self.subTest(k), mock.patch.object(R, "_pedir", wraps=R._pedir) as pedir:
                self.con(**k)
                self.assertIsNone(R.buscar())
                self.assertFalse([c for c in pedir.call_args_list if "198.51" in c.args[0]])


class PruebaIpPublica(unittest.TestCase):
    def test_que_direcciones_sirven(self):
        for ip, sirve in (("8.8.8.8", True), ("10.1.2.3", False), ("100.64.0.9", False), ("192.168.0.2", False), ("0.0.0.0", False), ("", False)):
            self.assertEqual(R._publica(ip), sirve, ip)


if __name__ == "__main__":
    unittest.main()
