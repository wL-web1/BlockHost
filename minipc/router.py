#!/usr/bin/env python3
"""Abre y cierra en el router la entrada de Minecraft para los amigos de otras casas (UPnP), sin entrar a su pagina.

  router.py ver         como esta la entrada (no cambia nada)
  router.py abrir       la abre y lo recuerda (con la lista blanca apagada no, salvo `abrir sin-lista`)
  router.py cerrar      la cierra y lo olvida
  router.py olvidar     cierra lo que BlockHost dejo abierto, aunque el servidor ya no este (al borrarlo o desinstalar)
  router.py mantener    si estaba abierta y el router la olvido (se reinicio), la vuelve a abrir
  router.py mantener-todos   lo mismo, con cada servidor de esta PC

Si tambien se entra desde consola y celular (bedrock.py), abre y cierra con ella su puerto, por TCP y por UDP.
Solo los puertos de Minecraft: nunca la consola interna (RCON), SSH ni BlockHost. Solo se habla con un router de la red de casa.
"""
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bedrock  # noqa: E402
import novamc  # noqa: E402
import perfil  # noqa: E402

BUSCAR = ("239.255.255.250", 1900)
ESPERA_S = 2.5
SERVICIOS = ("WANIPConnection:2", "WANIPConnection:1", "WANPPPConnection:1")
NOMBRE = "BlockHost"
MAX_RESPUESTA = 200_000
GUARDADO = os.path.join(novamc.PERFIL.datos, "router.json")
NO_EXISTE, OCUPADO = 714, 718
DE_CASA = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))          # las que reparte un router
SOBRE = (b'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
         b'<s:Body><u:%s xmlns:u="%s">%s</u:%s></s:Body></s:Envelope>')


class ErrorRouter(Exception):
    def __init__(self, codigo):
        super().__init__(f"el router contesto {codigo}")
        self.codigo = codigo


# ---------------------------------------------------------------- hablar con el router
def _de_casa(ip):
    try:
        return ipaddress.ip_address(ip).is_private
    except ValueError:
        return False


def _pedir(url, cuerpo=None, cabeceras=None):
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open        # al router se va directo, sin proxy
    with abrir(urllib.request.Request(url, data=cuerpo, headers=cabeceras or {}), timeout=5) as r:
        return r.read(MAX_RESPUESTA)


def _xml(datos):
    if b"<!DOCTYPE" in datos or b"<!ENTITY" in datos:            # un router no lo manda; sirve para ahogar al que lo lee
        raise ValueError
    return ET.fromstring(datos)


def _paginas_de_routers():
    """Direcciones de la descripcion de cada router que contesta. Se descarta la que no sea del mismo que contesto."""
    pregunta = "\r\n".join(("M-SEARCH * HTTP/1.1", "HOST: 239.255.255.250:1900", 'MAN: "ssdp:discover"', "MX: 2",
                            "ST: {}", "", "")).format
    vistas = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.3)
        for tipo in ("urn:schemas-upnp-org:device:InternetGatewayDevice:1", "urn:schemas-upnp-org:device:InternetGatewayDevice:2"):
            try:
                s.sendto(pregunta(tipo).encode(), BUSCAR)
            except OSError:
                return []
        limite = time.monotonic() + ESPERA_S
        while time.monotonic() < limite:
            try:
                datos, (ip, _) = s.recvfrom(4096)
            except socket.timeout:
                if vistas:
                    break
                continue
            except OSError:            # Windows: "puerto cerrado" de un envio anterior
                continue
            m = re.search(rb"^location:\s*(http://\S+)", datos, re.I | re.M)
            url = m.group(1).decode("ascii", "replace") if m else ""
            if url and urllib.parse.urlsplit(url).hostname == ip and _de_casa(ip) and url not in vistas:
                vistas.append(url)
    return vistas


def _control(url):
    """(direccion de control, tipo de servicio) del router, o None si no deja abrir entradas."""
    raiz = _xml(_pedir(url))
    limpio = lambda t: t.rsplit("}", 1)[-1]
    hallados = {}
    for s in raiz.iter():
        if limpio(s.tag) != "service":
            continue
        d = {limpio(x.tag): (x.text or "").strip() for x in s}
        for tipo in SERVICIOS:
            if d.get("serviceType", "").endswith(tipo) and d.get("controlURL"):
                hallados[tipo] = (urllib.parse.urljoin(url, d["controlURL"]), d["serviceType"])
    for tipo in SERVICIOS:
        if tipo in hallados and urllib.parse.urlsplit(hallados[tipo][0]).hostname == urllib.parse.urlsplit(url).hostname:
            return hallados[tipo]
    return None


class Router:
    def __init__(self, control, servicio):
        self.control, self.servicio = control, servicio
        p = urllib.parse.urlsplit(control)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:      # con que IP ve el router a esta PC (no se envia nada)
            s.connect((p.hostname, p.port or 80))
            self.mi_ip = s.getsockname()[0]

    def orden(self, nombre, **datos):
        cuerpo = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in datos.items())
        n, s = nombre.encode(), self.servicio.encode()
        try:
            r = _pedir(self.control, SOBRE % (n, s, cuerpo.encode(), n), {"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{self.servicio}#{nombre}"'})
        except urllib.error.HTTPError as e:
            m = re.search(rb"<errorCode>\s*(\d+)", e.read(MAX_RESPUESTA))
            raise ErrorRouter(int(m.group(1)) if m else e.code) from e
        return {x.tag.rsplit("}", 1)[-1]: (x.text or "").strip() for x in _xml(r).iter()}

    def ip_publica(self):
        return self.orden("GetExternalIPAddress").get("NewExternalIPAddress", "")

    def duenno(self, puerto, por="TCP"):
        """IP de casa a la que ya entra ese puerto, o None."""
        try:
            return self.orden("GetSpecificPortMappingEntry", NewRemoteHost="", NewExternalPort=puerto, NewProtocol=por).get("NewInternalClient") or None
        except ErrorRouter as e:
            if e.codigo in (NO_EXISTE, 713, 402):
                return None
            raise

    def abrir(self, puerto, por="TCP"):
        self.orden("AddPortMapping", NewRemoteHost="", NewExternalPort=puerto, NewProtocol=por, NewInternalPort=puerto,
                   NewInternalClient=self.mi_ip, NewEnabled=1, NewPortMappingDescription=NOMBRE, NewLeaseDuration=0)

    def cerrar(self, puerto, por="TCP"):
        self.orden("DeletePortMapping", NewRemoteHost="", NewExternalPort=puerto, NewProtocol=por)


def buscar():
    for url in _paginas_de_routers():
        try:
            c = _control(url)
            if c:
                return Router(*c)
        except (OSError, ValueError, ET.ParseError):
            continue
    return None


# ---------------------------------------------------------------- lo que pide BlockHost
def _leer():
    try:
        with open(GUARDADO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(d):
    perfil.escribir_json(GUARDADO, d)


def _publica(ip):
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def donde_se_corta(ip):
    """La direccion que da el router no es de internet: por que no se llega desde afuera."""
    try:
        d = ipaddress.ip_address(ip)
    except ValueError:
        return "sin_internet"
    if d.is_unspecified or d.is_link_local or d.is_loopback:
        return "sin_internet"
    return "dos_routers" if any(d in r for r in DE_CASA) else "proveedor"


def como_esta(router, puerto):
    """estado: sin_router (no deja o no contesta) | proveedor (la compania de internet comparte su direccion entre varias casas) |
    dos_routers (la direccion se la dio otro router) | sin_internet | ocupado (otra PC de la casa usa esa entrada) | abierto | cerrado"""
    if router is None:
        return {"estado": "sin_router"}
    ip = router.ip_publica()
    if not _publica(ip):
        return {"estado": donde_se_corta(ip)}
    duenno = router.duenno(puerto)
    if duenno and duenno != router.mi_ip:
        return {"estado": "ocupado"}
    return {"estado": "abierto" if duenno else "cerrado", "ip": ip, "puerto": puerto}


def _riesgo(sin_lista):
    """Por que no conviene abrir la entrada a todo internet, o None."""
    p = novamc._props_servidor()
    if p.get("online-mode", "true").strip() == "false":
        return "sin_cuentas"            # cualquiera podria entrar con el nombre de otro, tambien de la lista blanca
    return "sin_lista" if p.get("white-list", "false").strip() != "true" and not sin_lista else None


def _bedrock_abierto(router, puerto):
    return bool(puerto) and all(router.duenno(puerto, por) == router.mi_ip for por in ("TCP", "UDP"))


def _bedrock(router, puerto, viejo):
    """Deja abierto el de consola y celular (None: ninguno) y cierra el que ya no se usa. -> el que quedo abierto, o None.

    Si el router no quiere, la entrada de Java sigue igual."""
    try:
        for por in ("TCP", "UDP"):
            if viejo and viejo != puerto and router.duenno(viejo, por) == router.mi_ip:
                router.cerrar(viejo, por)
            if puerto and not router.duenno(puerto, por):
                router.abrir(puerto, por)
        return puerto if _bedrock_abierto(router, puerto) else None
    except ErrorRouter as x:
        print("router:", x, "(Bedrock)", file=sys.stderr)
        return None


def hacer(que, puerto=None, sin_lista=False):
    guardado = _leer()
    riesgo = _riesgo(sin_lista) if que == "abrir" else None
    if riesgo:
        return {"ok": False, "estado": riesgo}
    if que == "mantener" and not guardado.get("abierto"):
        return {"ok": True, "estado": "cerrado"}
    puerto, consolas = puerto or novamc.puerto_mc(), bedrock.puerto_puesto(novamc.CONFIG["server_dir"])
    try:
        router = buscar()
        e = como_esta(router, puerto)
        viejo = guardado.get("puerto")
        if que in ("abrir", "mantener") and e["estado"] in ("abierto", "cerrado"):
            if viejo and viejo != puerto and router.duenno(viejo) == router.mi_ip:      # cambio el puerto del servidor
                router.cerrar(viejo)
            if e["estado"] == "cerrado":
                router.abrir(puerto)
                e = como_esta(router, puerto)
            if e["estado"] == "abierto":
                e["bedrock"] = _bedrock(router, consolas, guardado.get("bedrock"))
                _guardar({"version": 1, "abierto": True, "puerto": puerto, "ip": e["ip"], "bedrock": consolas or guardado.get("bedrock")})
        elif que == "cerrar" and router is not None:          # sin router que conteste sigue abierta (UPnP la deja para siempre)
            nuestras, b_viejo = {puerto, viejo} - {None}, guardado.get("bedrock") or consolas
            for p in nuestras:
                if router.duenno(p) == router.mi_ip:             # la de otra PC no se toca
                    router.cerrar(p)
            _bedrock(router, None, b_viejo)
            quedan = [p for p in nuestras if router.duenno(p) == router.mi_ip] + \
                     [b_viejo for por in ("TCP", "UDP") if b_viejo and router.duenno(b_viejo, por) == router.mi_ip]
            if quedan:                    # el router dijo que si pero sigue ahi: no se guarda como cerrada
                print(f"router: {sorted(set(quedan))}", file=sys.stderr)
                e = {"estado": "sin_router"}
            else:
                _guardar({"version": 1, "abierto": False})
                e = {"estado": "cerrado"}
        elif que == "ver" and e["estado"] == "abierto":
            e["bedrock"] = consolas if _bedrock_abierto(router, consolas) else None
    except ErrorRouter as x:
        print(f"router: {x}", file=sys.stderr)
        e = {"estado": "ocupado" if x.codigo == OCUPADO else "sin_router"}
    except (OSError, ValueError, ET.ParseError) as x:
        print(f"router: {type(x).__name__}: {x}", file=sys.stderr)
        e = {"estado": "sin_router"}
    ok = que in ("ver", "mantener") or e["estado"] == ("abierto" if que == "abrir" else "cerrado")
    return {"ok": ok, **e, "ip_antes": guardado.get("ip")}


def olvidar():
    """Cierra solo el puerto guardado: sin server.properties, el de siempre podria ser el de otro servidor de esta PC."""
    guardado = _leer()
    if not guardado.get("abierto") or not guardado.get("puerto"):
        return {"ok": True, "estado": "cerrado"}
    return hacer("cerrar", puerto=guardado["puerto"])


def _de_otro(p, orden):
    """Corre este archivo para ese servidor (ver perfil.py) y devuelve lo que contesto."""
    yo = [sys.executable, "--script", "router.py"] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(__file__)]
    return subprocess.run([*yo, orden], env={**os.environ, perfil.VARIABLE: p.id}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          timeout=60, creationflags=0x08000000 if os.name == "nt" else 0).stdout


def olvidar_de(p):
    """Antes de perder router.json: la entrada no caduca sola. -> False si puede seguir abierta (el router no contesto)."""
    if not os.path.isfile(os.path.join(p.datos, "router.json")):
        return True
    try:
        return json.loads(_de_otro(p, "olvidar"))["ok"] is True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        print(f"router: {type(e).__name__}: {e}", file=sys.stderr)
        return False


def mantener_todos():
    for p in perfil.todos():
        if os.path.isfile(os.path.join(p.datos, "router.json")):
            _de_otro(p, "mantener")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    _args = sys.argv[1:]
    _sin_lista = _args == ["abrir", "sin-lista"]
    if not _sin_lista and _args not in (["ver"], ["abrir"], ["cerrar"], ["olvidar"], ["mantener"], ["mantener-todos"]):
        print("Uso: router.py ver|abrir [sin-lista]|cerrar|olvidar|mantener|mantener-todos", file=sys.stderr)
        sys.exit(2)
    if _args == ["mantener-todos"]:
        mantener_todos()
        print(json.dumps({"ok": True}))
        sys.exit(0)
    print(json.dumps(olvidar() if _args == ["olvidar"] else hacer(_args[0], sin_lista=_sin_lista)))
