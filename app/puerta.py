"""La puerta del agente: que gente desconocida no pueda llenarla, tenerla ocupada ni hacerla leer de mas.

Hasta que alguien muestra una credencial buena es un extrano: tiene pocos lugares, pocos segundos y pocos bytes.
Esta PC y las que ya se identificaron tienen lugares aparte, asi que cientos de extranos no le quitan el suyo al dueno.
No importa `servidor` ni `agente`: lo usa el agente.
"""
import collections
import io
import socket
import socketserver
import ssl
import sys
import threading
import time
from http.server import ThreadingHTTPServer

# cuantas conexiones a la vez: (en total, de una sola direccion)
LUGARES = {"local": (64, 64), "conocida": (32, 16), "extrana": (24, 8)}
PLAZO_S = 10                                     # para el saludo TLS, las cabeceras y el cuerpo, todo junto: ir a gotas no lo alarga
RITMO, RITMO_S = 60, 10                          # conexiones nuevas de una direccion extrana en ese tiempo
MAX_DIRECCIONES = 1000                           # de las que se recuerda el ritmo
MAX_CONOCIDAS = 64
MAX_SALIENDO = 48                                # extranos ya cortados cuyo hilo todavia no se entera
VUELTA_S = 0.5                                   # cada cuanto un hilo que espera a un extrano mira si ya lo cortaron (en Windows el corte no lo despierta)
MAX_LINEA = 4096
MAX_CABECERAS = 8192
VIGILAR_CADA_S = 2                               # a quien se le acaba el acceso se le corta lo que tenga abierto


def es_local(ip):
    return ip.startswith("127.")


def cortar(sock):
    """Corta una conexion que otro hilo esta usando. Directo al sistema: el shutdown de TLS la dejaria a medias en ese hilo."""
    try:
        socket.socket.shutdown(sock, socket.SHUT_RDWR)
    except OSError:
        pass                              # ya se habia cerrado


class Lugar:
    """Una conexion abierta. `extrano`: todavia no mostro una credencial buena."""
    def __init__(self, ip, clase, desde):
        self.ip, self.clase, self.desde, self.sock = ip, clase, desde, None
        self.extrano, self.abierto = True, True


class Lugares:
    def __init__(self, ahora=time.monotonic):
        self._ahora, self._lock = ahora, threading.Lock()
        self._abiertas = {}                              # Lugar -> None, de la mas vieja a la mas nueva
        self._saliendo = set()
        self._conocidas = collections.OrderedDict()      # direcciones desde donde ya entro alguien con acceso
        self._ritmo = {}                                 # direccion extrana -> [desde cuando, cuantas]

    def entra(self, ip):
        """Un Lugar, o None si no hay. Si los extranos llenaron los suyos, sale el que lleva mas tiempo sin identificarse."""
        with self._lock:
            clase = "local" if es_local(ip) else "conocida" if ip in self._conocidas else "extrana"
            total, por_ip = LUGARES[clase]
            suyas = [x for x in self._abiertas if x.clase == clase]
            if sum(x.ip == ip for x in suyas) >= por_ip or clase == "extrana" and (len(self._saliendo) >= MAX_SALIENDO or not self._va_despacio(ip)):
                return None
            if len(suyas) >= total:
                viejo = next((x for x in suyas if x.extrano), None) if clase == "extrana" else None
                if not viejo:
                    return None
                self._soltar(viejo)
            lugar = Lugar(ip, clase, self._ahora())
            self._abiertas[lugar] = None
            return lugar

    def _va_despacio(self, ip):
        ahora = self._ahora()
        if ip not in self._ritmo and len(self._ritmo) >= MAX_DIRECCIONES:
            self._ritmo = {i: r for i, r in self._ritmo.items() if ahora - r[0] < RITMO_S}
            if len(self._ritmo) >= MAX_DIRECCIONES:
                return False
        r = self._ritmo.get(ip)
        if not r or ahora - r[0] >= RITMO_S:
            r = self._ritmo[ip] = [ahora, 0]
        r[1] += 1
        return r[1] <= RITMO

    def _soltar(self, lugar):
        lugar.abierto = False
        self._abiertas.pop(lugar, None)
        self._saliendo.add(lugar)
        if lugar.sock:
            cortar(lugar.sock)

    def sale(self, lugar):
        with self._lock:
            self._abiertas.pop(lugar, None)
            self._saliendo.discard(lugar)

    def identificada(self, lugar):
        """Mostro una credencial buena: ya no es extrana, y su direccion tampoco."""
        with self._lock:
            lugar.extrano = False
            if lugar.clase != "local":
                lugar.clase = "conocida"
                self._conocidas[lugar.ip] = None
                self._conocidas.move_to_end(lugar.ip)
                if len(self._conocidas) > MAX_CONOCIDAS:
                    self._conocidas.popitem(last=False)

    def desconocer(self, ip):
        """Vino sin una credencial buena (o no dijo nada): esa direccion vuelve a ser extrana."""
        with self._lock:
            self._conocidas.pop(ip, None)

    def cortar_de(self, es_suya, salvo):
        """Corta ya las que vienen de esas direcciones, menos la que lo esta pidiendo."""
        with self._lock:
            for x in [x for x in self._abiertas if x is not salvo and es_suya(x.ip)]:
                self._soltar(x)

    def cortar_lentas(self):
        with self._lock:
            for x in [x for x in self._abiertas if x.extrano and self._ahora() - x.desde >= PLAZO_S]:
                self._soltar(x)
                self._conocidas.pop(x.ip, None)

    def __len__(self):
        with self._lock:
            return len(self._abiertas)


class Entrada(io.RawIOBase):
    """Lo que manda la otra PC. Mientras es un extrano se espera de a poco, para soltar el hilo si lo cortan."""
    def __init__(self, lugar):
        self._lugar = lugar

    def readable(self):
        return True

    def readinto(self, b):
        while True:
            try:
                return self._lugar.sock.recv_into(b)
            except TimeoutError:
                if not (self._lugar.extrano and self._lugar.abierto):
                    raise


class CabeceraConTope:
    """Lee el pedido y sus cabeceras sin guardar mas de lo que hace falta. Quien manda de mas se queda sin conexion."""
    def __init__(self, archivo):
        self._archivo, self._quedan = archivo, MAX_CABECERAS

    def readline(self, _maximo=-1):
        tope = min(MAX_LINEA, self._quedan)
        linea = self._archivo.readline(tope + 1)
        if len(linea) > tope:
            raise ConnectionAbortedError
        self._quedan -= len(linea)
        return linea


class ServidorAgente(ThreadingHTTPServer):
    allow_reuse_address = False           # en Windows SO_REUSEADDR deja que otro programa use el mismo puerto
    daemon_threads = True
    request_queue_size = 128              # las que llegan de golpe esperan su turno, no se pierden
    vigilar, _vigilar_a_las = None, 0     # corta a quien se le acabo el acceso
    casa = None                           # RedDeCasa, si solo se atiende en las redes de la persona
    privada = None                        # RedPrivada, si ademas se puede entrar desde otra casa

    def __init__(self, direccion, manejador, ctx, anotar=None):
        self._ctx, self._anotar = ctx, anotar
        self.lugares = Lugares()
        super().__init__(direccion, manejador)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)      # sin getfqdn (puede tardar en Windows)
        self.server_name, self.server_port = self.server_address[:2]

    def service_actions(self):            # serve_forever la llama cada medio segundo, y despues de cada conexion
        self.lugares.cortar_lentas()
        if self.vigilar and time.monotonic() >= self._vigilar_a_las:
            self._vigilar_a_las = time.monotonic() + VIGILAR_CADA_S
            self.vigilar()

    def process_request(self, request, client_address):
        lugar = self.lugares.entra(client_address[0])
        if not lugar:                     # sin lugar no se gasta nada en ella: ni TLS ni un hilo
            return self.shutdown_request(request)
        try:
            request.settimeout(VUELTA_S)
            # el saludo TLS se hace en el hilo de cada conexion (finish_request), no aqui
            lugar.sock = self._ctx.wrap_socket(request, server_side=True, do_handshake_on_connect=False)
            lugar.sock.lugar = lugar
            threading.Thread(target=self._en_su_hilo, args=(lugar, client_address), daemon=True).start()
        except Exception:
            self.lugares.sale(lugar)
            if lugar.sock:                # wrap_socket ya se quedo con la conexion
                self.shutdown_request(lugar.sock)
            raise

    def _en_su_hilo(self, lugar, client_address):
        try:
            self.process_request_thread(lugar.sock, client_address)
        finally:
            self.lugares.sale(lugar)

    def finish_request(self, request, client_address):
        if not self._se_atiende(request.getsockname()[0], client_address[0]):
            raise ConnectionAbortedError
        while True:
            try:
                request.do_handshake()
                break
            except TimeoutError:          # sigue donde iba, si no la cortaron
                if not request.lugar.abierto:
                    raise
        super().finish_request(request, client_address)

    def _se_atiende(self, propia, remota):
        """Por la red privada, solo con su interruptor. Fuera de ella, nadie mas que esta misma PC si no se esta en casa."""
        if self.privada and self.privada.es_de_ella(propia, remota):
            return self.privada.atiende(propia, remota)
        return not self.casa or es_local(remota) or self.casa.en_casa()

    def handle_error(self, request, client_address):
        e = sys.exc_info()[1]
        if isinstance(e, (ssl.SSLError, ConnectionError, TimeoutError)):
            return                        # conexiones rotas o saludos TLS fallidos: normal en la red
        if self._anotar:
            try:
                self._anotar(f"agente: error con {client_address[0]}: {type(e).__name__}: {str(e)[:150]}")
            except Exception:
                pass


def contexto_tls(cert, llave):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.options |= ssl.OP_NO_RENEGOTIATION       # repetir el saludo una y otra vez gasta procesador de esta PC
    ctx.load_cert_chain(cert, llave)
    return ctx
