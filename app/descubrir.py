"""Descubrimiento de PCs con BlockDeck en la red local (UDP).

No importa `servidor`: quien lo usa le pasa lo que necesita.
"""
import json
import socket
import threading
import time

PUERTO_TLS = 25590
PUERTO_UDP = 25591
MAX_PAQUETE = 512
_BUFFER = 2048  # mayor que MAX_PAQUETE para detectar paquetes largos sin error
ENTRE_RESPUESTAS_S = 1.0    # a cada direccion se le contesta como mucho una vez por segundo: una busqueda manda 2 o 3 paquetes juntos
MAX_DIRECCIONES = 1024      # cuantas direcciones se recuerdan para eso


class Anunciador:
    """Responde a las búsquedas de otras PCs con los datos de este agente. info(ip de quien pregunta) -> datos, o None para callar."""

    def __init__(self, info, puerto=PUERTO_UDP, ahora=time.monotonic):
        self._info = info
        self._ahora = ahora
        self._ultima = {}                 # ip -> cuando se le contesto
        self._puerto = puerto
        self._sock = None
        self._hilo = None
        self._activo = threading.Event()

    def iniciar(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", self._puerto))
        s.settimeout(0.3)
        self._sock = s
        self._activo.set()
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def parar(self):
        self._activo.clear()
        if self._hilo:
            self._hilo.join(2)
        if self._sock:
            self._sock.close()
            self._sock = None

    def _bucle(self):
        while self._activo.is_set():
            try:
                datos, origen = self._sock.recvfrom(_BUFFER)
            except socket.timeout:
                continue
            except OSError:
                # Windows avisa de ICMP rechazados con un error; seguimos.
                if not self._activo.is_set():
                    return
                continue
            try:
                self._responder(datos, origen)
            except Exception:
                pass  # nunca dejar morir el hilo por un paquete raro

    def _responder(self, datos, origen):
        if len(datos) > MAX_PAQUETE:
            return
        msg = json.loads(datos.decode("utf-8"))
        if not (isinstance(msg, dict) and msg.get("blockhost") == "buscar"
                and msg.get("v") == 1):
            return
        if not self._toca(origen[0]):
            return
        info = self._info(origen[0])
        if info is None:                  # a ese no se le contesta (no es su red de casa): como si no estuviera
            return
        resp = {"blockhost": "agente", "v": 1, **info}
        self._sock.sendto(json.dumps(resp).encode("utf-8"), origen)


    def _toca(self, ip):
        """True si a esa direccion ya se le puede contestar otra vez (sin tope, el agente serviria para inundar la red de casa)."""
        ahora = self._ahora()
        if ahora - self._ultima.get(ip, float("-inf")) < ENTRE_RESPUESTAS_S:
            return False
        if len(self._ultima) >= MAX_DIRECCIONES:
            self._ultima = {i: t for i, t in self._ultima.items() if ahora - t < ENTRE_RESPUESTAS_S}
            if len(self._ultima) >= MAX_DIRECCIONES:
                return False
        self._ultima[ip] = ahora
        return True


def _ips_propias():
    ips = set()
    try:
        for r in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(r[4][0])
    except OSError:
        pass
    try:  # IP de salida por defecto (no envía nada)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return [i for i in ips if not i.startswith("127.")]


def _destinos_por_defecto():
    destinos = ["255.255.255.255"]
    for ip in _ips_propias():
        # Se asume máscara /24 (lo habitual en redes de casa).
        d = ip.rsplit(".", 1)[0] + ".255"
        if d not in destinos:
            destinos.append(d)
    return destinos


def buscar(espera=1.5, puerto=PUERTO_UDP, destinos=None, ademas=()):
    """Busca agentes; devuelve una respuesta por `id`, con la `ip` del remitente.
    ademas: direcciones sueltas a las que un aviso a toda la red no llega (las de la red privada)."""
    if destinos is None:
        destinos = _destinos_por_defecto()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        s.bind(("", 0))
        paquete = json.dumps({"blockhost": "buscar", "v": 1}).encode("utf-8")
        for d in dict.fromkeys([*destinos, *ademas]):
            try:
                s.sendto(paquete, (d, puerto))
            except OSError:
                pass
        encontrados = {}
        limite = time.monotonic() + espera
        while True:
            resta = limite - time.monotonic()
            if resta <= 0:
                break
            s.settimeout(resta)
            try:
                datos, origen = s.recvfrom(_BUFFER)
            except socket.timeout:
                break
            except OSError:
                continue
            try:
                msg = json.loads(datos.decode("utf-8"))
            except ValueError:
                continue
            if (isinstance(msg, dict) and msg.get("blockhost") == "agente"
                    and isinstance(msg.get("id"), str) and msg["id"]
                    and msg["id"] not in encontrados):
                msg["ip"] = origen[0]
                encontrados[msg["id"]] = msg
    finally:
        s.close()
    return list(encontrados.values())
