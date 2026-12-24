#!/usr/bin/env python3
"""Abre y cierra en el router la entrada de Minecraft para los amigos de otras casas (UPnP), sin entrar a su pagina.

  router.py ver         como esta la entrada (no cambia nada)
  router.py abrir       la abre y lo recuerda (con la lista blanca apagada no, salvo `abrir sin-lista`). `abrir otra`: con otro
                        numero si el de siempre lo usa otra PC de la casa
  router.py cerrar      la cierra y lo olvida
  router.py olvidar     cierra lo que BlockDeck dejo abierto, aunque el servidor ya no este (al borrarlo o desinstalar)
  router.py mantener    si estaba abierta y el router la olvido (se reinicio) o esta PC cambio de IP, la vuelve a abrir
  router.py renovar     lo mismo, y le pone un plazo de un dia: si esta PC desaparece, la entrada se cierra sola. Solo lo llama quien
                        vuelve cada media hora aunque BlockDeck este cerrado (winsrv.py o entrada_systemd.py)
  router.py mantener-todos   lo mismo, con cada servidor de esta PC

Si tambien se entra desde consola y celular (bedrock.py), abre y cierra con ella su puerto, por TCP y por UDP.
Solo los puertos de Minecraft: nunca la consola interna (RCON), SSH ni BlockDeck. Solo se habla con un router de la red de casa.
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
import lugares  # noqa: E402
import novamc  # noqa: E402
import perfil  # noqa: E402

BUSCAR = ("239.255.255.250", 1900)
ESPERA_S = 2.5
SERVICIOS = ("WANIPConnection:2", "WANIPConnection:1", "WANPPPConnection:1")
NOMBRE, DE_ANTES = "BlockDeck", "BlockHost"
MAX_RESPUESTA = 200_000
GUARDADO = os.path.join(novamc.PERFIL.datos, "router.json")
NO_EXISTE, OCUPADO = 714, 718
SIN_PLAZOS = (402, 725)          # solo acepta entradas para siempre
PLAZO_S = 24 * 3600
OTRAS = range(25566, 25576)          # si otra PC de la casa usa la de siempre
TURNO_S = 45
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


def _numero(v):
    return int(v) if (v or "").isdecimal() else 0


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

    def entrada(self, puerto, por="TCP"):
        """A donde lleva esa entrada: {"ip", "dentro": puerto en esa PC, "nombre", "resta": segundos (0: para siempre)}, o None."""
        try:
            d = self.orden("GetSpecificPortMappingEntry", NewRemoteHost="", NewExternalPort=puerto, NewProtocol=por)
        except ErrorRouter as e:
            if e.codigo in (NO_EXISTE, 713, 402):
                return None
            raise
        if not d.get("NewInternalClient"):
            return None
        return {"ip": d["NewInternalClient"], "dentro": _numero(d.get("NewInternalPort")) or puerto, "nombre": d.get("NewPortMappingDescription", ""),
                "resta": _numero(d.get("NewLeaseDuration"))}

    def duenno(self, puerto, por="TCP"):
        """IP de casa a la que ya entra ese puerto, o None."""
        return (self.entrada(puerto, por) or {}).get("ip")

    def abrir(self, puerto, por="TCP", dentro=None, plazo=0):
        self.orden("AddPortMapping", NewRemoteHost="", NewExternalPort=puerto, NewProtocol=por, NewInternalPort=dentro or puerto,
                   NewInternalClient=self.mi_ip, NewEnabled=1, NewPortMappingDescription=NOMBRE, NewLeaseDuration=plazo)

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


# ---------------------------------------------------------------- lo que pide BlockDeck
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


def _contesta(ip, puerto):
    try:
        with socket.create_connection((ip, puerto), 1):
            return True
    except OSError:
        return False


def _de_antes(router, entrada, guardado):
    """Esa entrada la abrio BlockDeck para esta PC cuando tenia otra IP. Con la menor duda es de otro: no se toca."""
    return bool(guardado.get("abierto") and entrada["ip"] == guardado.get("pc") != router.mi_ip and entrada["nombre"].startswith((NOMBRE, DE_ANTES))
                and _de_casa(entrada["ip"]) and not _contesta(entrada["ip"], entrada["dentro"]))


def _de_esta_pc():
    """Los puertos de los servidores de esta PC: cada uno abre el suyo."""
    return {perfil.puerto(perfil.leer_props(p.carpeta)) for p in perfil.todos()}


def _de_otro_de_aqui(router, entrada, dentro):
    """Esa entrada lleva a otro servidor de esta misma PC: tampoco se le quita."""
    return entrada["ip"] == router.mi_ip and entrada["dentro"] != dentro and entrada["dentro"] in _de_esta_pc()


def _libre(router):
    usados = _de_esta_pc()
    return next((n for n in OTRAS if n not in usados and router.entrada(n) is None), None)


def como_esta(router, puerto, dentro=None, guardado=None):
    """estado: sin_router (no deja o no contesta) | proveedor (la compania de internet comparte su direccion entre varias casas) |
    dos_routers (la direccion se la dio otro router) | sin_internet | ocupado (otra PC de la casa usa esa entrada) | abierto | cerrado

    puerto: el de afuera; dentro: el del servidor. Cerrada tambien es si lleva a donde esta PC ya no esta."""
    if router is None:
        return {"estado": "sin_router"}
    ip = router.ip_publica()
    if not _publica(ip):
        return {"estado": donde_se_corta(ip)}
    x = router.entrada(puerto)
    if x and (_de_otro_de_aqui(router, x, dentro or puerto) or x["ip"] != router.mi_ip and not _de_antes(router, x, guardado or {})):
        return {"estado": "ocupado", "libre": _libre(router)}
    return {"estado": "abierto" if x and x["ip"] == router.mi_ip and x["dentro"] == (dentro or puerto) else "cerrado", "ip": ip, "puerto": puerto}


def _riesgo(sin_lista):
    """Por que no conviene abrir la entrada a todo internet, o None."""
    p = novamc._props_servidor()
    if p.get("online-mode", "true").strip() == "false":
        return "sin_cuentas"            # cualquiera podria entrar con el nombre de otro, tambien de la lista blanca
    return "sin_lista" if p.get("white-list", "false").strip() != "true" and not sin_lista else None


def _bedrock_abierto(router, puerto):
    return bool(puerto) and all(router.duenno(puerto, por) == router.mi_ip for por in ("TCP", "UDP"))


def _bedrock(router, puerto, viejo, guardado):
    """Deja abierto el de consola y celular (None: ninguno) y cierra el que ya no se usa. -> el que quedo abierto, o None.

    Si el router no quiere, la entrada de Java sigue igual."""
    try:
        for por in ("TCP", "UDP"):
            if viejo and viejo != puerto and router.duenno(viejo, por) == router.mi_ip:
                router.cerrar(viejo, por)
            if puerto:
                _dejar_abierta(router, puerto, puerto, guardado, por)
        return puerto if _bedrock_abierto(router, puerto) else None
    except ErrorRouter as x:
        print("router:", x, "(Bedrock)", file=sys.stderr)
        return None


def _dejar_abierta(router, puerto, dentro, guardado, por="TCP"):
    """La abre si no esta, o la mueve si quedo con la IP o el puerto de antes. La de otro no se toca."""
    x = router.entrada(puerto, por)
    if x and x["ip"] == router.mi_ip and x["dentro"] == dentro:
        return
    if x:
        if x["ip"] != router.mi_ip and not _de_antes(router, x, guardado):
            return
        try:
            router.cerrar(puerto, por)
        except ErrorRouter as e:          # muchos routers solo dejan que cada PC borre las suyas
            raise ErrorRouter(OCUPADO) from e
    router.abrir(puerto, por, dentro)


def _plazo(router, que, guardado, puertos):
    """Pone, renueva o quita el plazo. -> lo que hay que recordar. `puertos`: [(afuera, dentro, TCP o UDP)]

    Solo lleva plazo si lo pide quien va a volver a tiempo (renovar). Si ese ya no vuelve, la app lo quita antes de que venza."""
    recordar = {k: guardado[k] for k in ("renovada", "sin_plazos") if k in guardado}
    renueva = que == "renovar"
    if renueva and recordar.get("sin_plazos"):
        return recordar
    resta = (router.entrada(puertos[0][0]) or {}).get("resta", 0)
    lleva = abs(time.time() - recordar.get("renovada", 0))          # hay routers que siempre contestan el plazo entero
    toca = (resta < PLAZO_S / 2 or lleva > PLAZO_S / 2) if renueva else 0 < resta and (resta < PLAZO_S / 4 or lleva > PLAZO_S * 3 / 4)
    if not toca:
        return recordar
    try:
        for afuera, dentro, por in puertos:
            router.abrir(afuera, por, dentro, PLAZO_S if renueva else 0)
    except ErrorRouter as e:
        print("router:", e, "(plazo)", file=sys.stderr)
        return {"sin_plazos": True} if renueva and e.codigo in SIN_PLAZOS else recordar
    if renueva and not (router.entrada(puertos[0][0]) or {}).get("resta"):          # dijo que si, pero la dejo para siempre
        return {"sin_plazos": True}
    return {"renovada": int(time.time())} if renueva else {}


def _abrir(router, que, e, guardado, afuera, dentro, consolas):
    """Con la entrada libre o ya nuestra: la deja abierta, cierra la que ya no se usa y lo recuerda."""
    viejo = guardado.get("puerto")
    x = router.entrada(viejo) if viejo and viejo != afuera else None
    if x and x["ip"] == router.mi_ip and not _de_otro_de_aqui(router, x, dentro):      # cambio el puerto del servidor
        router.cerrar(viejo)
    if e["estado"] == "cerrado":
        _dejar_abierta(router, afuera, dentro, guardado)
        e = como_esta(router, afuera, dentro, guardado)
    if e["estado"] != "abierto":
        return e
    e["bedrock"] = _bedrock(router, consolas, guardado.get("bedrock"), guardado)
    puertos = [(afuera, dentro, "TCP")] + ([(e["bedrock"], e["bedrock"], por) for por in ("TCP", "UDP")] if e["bedrock"] else [])
    _guardar({"version": 1, "abierto": True, "puerto": afuera, "dentro": dentro, "pc": router.mi_ip, "ip": e["ip"],
              "bedrock": consolas or guardado.get("bedrock"), **_plazo(router, que, guardado, puertos)})
    return e


def _cerrar(router, guardado, afuera, dentro, consolas):
    nuestras, b_viejo = {afuera, guardado.get("puerto")} - {None}, guardado.get("bedrock") or consolas
    nuestras = {p for p in nuestras if not ((x := router.entrada(p)) and _de_otro_de_aqui(router, x, dentro))}
    for p in nuestras:
        if router.duenno(p) == router.mi_ip:             # la de otra PC no se toca
            router.cerrar(p)
    _bedrock(router, None, b_viejo, guardado)
    quedan = [p for p in nuestras if router.duenno(p) == router.mi_ip] + \
             [b_viejo for por in ("TCP", "UDP") if b_viejo and router.duenno(b_viejo, por) == router.mi_ip]
    if quedan:                    # el router dijo que si pero sigue ahi: no se guarda como cerrada
        print(f"router: {sorted(set(quedan))}", file=sys.stderr)
        return {"estado": "sin_router"}
    _guardar({"version": 1, "abierto": False})
    return {"estado": "cerrado"}


def hacer(que, puerto=None, sin_lista=False, otra=False):
    """otra: si la de siempre la usa otra PC, abrir la primera libre de OTRAS."""
    if que == "ver":
        return _hacer(que, puerto, sin_lista, otra)
    if que in ("mantener", "renovar") and not _leer().get("abierto"):
        return {"ok": True, "estado": "cerrado"}
    with lugares.turno(GUARDADO, TURNO_S):          # si se cruza con cerrar, renovar la dejaria abierta
        return _hacer(que, puerto, sin_lista, otra)


def _hacer(que, puerto, sin_lista, otra):
    guardado = _leer()
    riesgo = _riesgo(sin_lista) if que == "abrir" else None
    if riesgo:
        return {"ok": False, "estado": riesgo}
    if que in ("mantener", "renovar") and not guardado.get("abierto"):
        return {"ok": True, "estado": "cerrado"}
    if que in ("mantener", "renovar") and guardado.get("por_cerrar"):          # la persona pidio cerrarla y el router no contesto
        que = "cerrar"
    dentro, consolas = puerto or novamc.puerto_mc(), bedrock.puerto_puesto(novamc.CONFIG["server_dir"])
    # la que se abrio con otro numero lo conserva: es el que tienen los amigos
    afuera = guardado["puerto"] if guardado.get("abierto") and guardado.get("puerto") != guardado.get("dentro", guardado.get("puerto")) else dentro
    try:
        router = buscar()
        e = como_esta(router, afuera, dentro, guardado)
        if que == "abrir" and otra and e.get("libre"):
            afuera = e["libre"]
            e = como_esta(router, afuera, dentro, guardado)
        if que in ("abrir", "mantener", "renovar") and e["estado"] in ("abierto", "cerrado"):
            e = _abrir(router, que, e, guardado, afuera, dentro, consolas)
        elif que == "cerrar" and router is not None:          # sin router que conteste sigue abierta
            e = _cerrar(router, guardado, afuera, dentro, consolas)
        elif que == "ver" and e["estado"] == "abierto":
            e["bedrock"] = consolas if _bedrock_abierto(router, consolas) else None
    except ErrorRouter as x:
        print(f"router: {x}", file=sys.stderr)
        e = {"estado": "ocupado" if x.codigo == OCUPADO else "sin_router"}
    except (OSError, ValueError, ET.ParseError) as x:
        print(f"router: {type(x).__name__}: {x}", file=sys.stderr)
        e = {"estado": "sin_router"}
    ok = que in ("ver", "mantener", "renovar") or e["estado"] == ("abierto" if que == "abrir" else "cerrado")
    if que == "cerrar" and not ok and guardado.get("abierto"):
        _guardar({**_leer(), "por_cerrar": True})
    pendiente = {"por_cerrar": True} if que == "ver" and guardado.get("por_cerrar") else {}
    return {"ok": ok, **e, **pendiente, "ip_antes": guardado.get("ip")}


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
    _extras = _args[1:] if _args[:1] == ["abrir"] else []
    if not set(_extras) <= {"sin-lista", "otra"} or (not _extras and _args not in (["ver"], ["abrir"], ["cerrar"], ["olvidar"], ["mantener"], ["renovar"], ["mantener-todos"])):
        print("Uso: router.py ver|abrir [sin-lista] [otra]|cerrar|olvidar|mantener|renovar|mantener-todos", file=sys.stderr)
        sys.exit(2)
    if _args == ["mantener-todos"]:
        mantener_todos()
        print(json.dumps({"ok": True}))
        sys.exit(0)
    print(json.dumps(olvidar() if _args == ["olvidar"] else hacer(_args[0], sin_lista="sin-lista" in _extras, otra="otra" in _extras)))
