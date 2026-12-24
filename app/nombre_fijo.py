"""Un nombre fijo gratis (primos.duckdns.org) para el servidor: la compania de internet cambia la direccion de la casa y el nombre la sigue.

La persona crea el nombre en DuckDNS o Dynu y pega aqui el nombre y su codigo. BlockDeck le avisa a ese servicio cuando cambia la direccion.
El codigo es un secreto: se guarda solo para este usuario, y no se devuelve ni se anota nunca. Solo se manda por HTTPS a su servicio.
"""
import hashlib
import http.client
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pareo
from avisos import _SinDesvios
from nucleo import DATOS, OPCION_RARA, anotar
from proyecto import clave_servidor
from sesiones import SESION

ARCHIVO = os.path.join(DATOS, "nombre-fijo.json")          # {"la PC del servidor": {servicio, nombre, codigo, ip, hora, intento, problema}}
SITIOS = {"duckdns": "https://www.duckdns.org/update", "dynu": "https://api.dynu.com/nic/update", "dynu_a_ciegas": "https://api-ipv4.dynu.com/nic/update"}
PAGINAS = {"duckdns": "https://www.duckdns.org/", "dynu": "https://www.dynu.com/en-US/ControlPanel/CreateAccount",
           "dynu_nombre": "https://www.dynu.com/en-US/ControlPanel/AddDDNS", "dynu_clave": "https://www.dynu.com/en-US/ControlPanel/ManageCredentials"}
PARTE = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
DUCK_OK, DYNU_OK = re.compile(rf"({PARTE})(?:\.duckdns\.org)?"), re.compile(rf"(?!.{{100}}){PARTE}(?:\.{PARTE})+")
CODIGO_DUCK = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
CLAVE_DYNU = re.compile(r"[^\x00-\x1f\x7f]{1,100}")
OTRA_VEZ_S = 10 * 60             # despues de un fallo
A_CIEGAS_S = 25 * 60             # sin saber la direccion se pregunta en cada vuelta de media hora
REPASO_S = 7 * 86400             # aunque no cambie: que el servicio no lo de por abandonado
NO_SIRVE = "El nombre o el código no son correctos. Cópialos otra vez."
NO_CONTESTA = "No se pudo hablar con la página de tu nombre fijo. Prueba en unos minutos."
_CERROJO = threading.RLock()
_ahora = time.time


def pagina(cual):
    if cual not in PAGINAS:
        raise ValueError(OPCION_RARA)
    return PAGINAS[cual]


def _pc():
    """La direccion es de la casa: el nombre vale para todos los servidores de esa PC."""
    return clave_servidor().partition("/")[0]


def _leer():
    d = pareo._leer_json(ARCHIVO, {})
    return d if isinstance(d, dict) else {}


def _guardar(conf):
    todo = {k: v for k, v in _leer().items() if k != _pc()}
    if conf:
        todo[_pc()] = conf
    if not todo:
        pareo._guardar_json(ARCHIVO, todo)
    elif not pareo._guardar_json_privado(ARCHIVO, todo):          # lo de antes (y lo de otras PCs) sigue entero
        raise RuntimeError("No se pudo guardar el código solo para tu usuario, así que no se guardó.")


def _mandar(c, ip):
    """'' si el servicio quedo al dia; si no, que decirle a la persona. Sin `ip`, el servicio usa la direccion desde la que se le habla."""
    if c["servicio"] == "duckdns":
        url, datos = SITIOS["duckdns"], {"domains": c["nombre"].removesuffix(".duckdns.org"), "token": c["codigo"], "ip": ip}
    else:
        url, datos = SITIOS["dynu" if ip else "dynu_a_ciegas"], {"hostname": c["nombre"], **({"myip": ip} if ip else {}), "myipv6": "no", "password": c["codigo"]}
    p = urllib.request.Request(url + "?" + urllib.parse.urlencode(datos), headers={"User-Agent": "BlockDeck"})
    try:
        with urllib.request.build_opener(_SinDesvios).open(p, timeout=12) as r:
            dice = r.read(200).decode("utf-8", "replace").split()[:1]
    except (OSError, http.client.HTTPException) as e:          # el error no se anota entero: la direccion lleva el codigo
        anotar(f"nombre fijo: no se pudo avisar ({type(e).__name__})")
        return NO_CONTESTA
    if dice in (["OK"], ["good"], ["nochg"]):
        return ""
    rechazado = dice in (["KO"], ["badauth"], ["nohost"], ["notfqdn"], ["abuse"])          # ya no se insiste
    anotar("nombre fijo: " + ("el servicio no acepta el nombre o el codigo" if rechazado else "el servicio contesto algo raro"))
    return NO_SIRVE if rechazado else NO_CONTESTA


def revisar(d):
    servicio, nombre, codigo = d.get("servicio"), d.get("nombre"), d.get("codigo")
    if servicio not in ("duckdns", "dynu") or not isinstance(nombre, str) or not isinstance(codigo, str):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    nombre, codigo = nombre.strip().lower(), codigo.strip()
    if servicio == "duckdns":
        m = DUCK_OK.fullmatch(nombre)
        if not m or not CODIGO_DUCK.fullmatch(codigo.lower()):
            raise ValueError(NO_SIRVE)
        return {"servicio": servicio, "nombre": m.group(1) + ".duckdns.org", "codigo": codigo.lower()}
    if not DYNU_OK.fullmatch(nombre) or not CLAVE_DYNU.fullmatch(codigo):
        raise ValueError(NO_SIRVE)
    return {"servicio": servicio, "nombre": nombre, "codigo": hashlib.sha256(codigo.encode("utf-8")).hexdigest()}          # Dynu acepta la huella: la contrasena no se guarda


def guardar(d, ip):
    """`ip`: la de internet de la casa segun el router, o "" si no la dijo. Solo se guarda si el servicio lo acepta."""
    c = revisar(d)
    if not ip and SESION.modo == "remoto":
        raise ValueError("BlockDeck no pudo saber la dirección de internet de esa PC. Instala BlockDeck ahí y conéctate con código.")
    with _CERROJO:
        problema = _mandar(c, ip)
        if problema:
            raise ValueError(problema) if problema == NO_SIRVE else RuntimeError(problema)
        _guardar({**c, "ip": ip, "hora": _ahora(), "intento": _ahora(), "problema": ""})
    anotar("nombre fijo: puesto")
    return 0, "Listo. Tus amigos ya pueden usar ese nombre, y no cambia."


def quitar():
    with _CERROJO:
        _guardar(None)
    anotar("nombre fijo: quitado")
    return 0, "Nombre fijo quitado."


def ver():
    c = _leer().get(_pc())
    return {k: str(c.get(k) or "") for k in ("servicio", "nombre", "problema")} if isinstance(c, dict) else None


def _toca(c, ip):
    if c.get("problema") == NO_SIRVE or _ahora() - c.get("intento", 0) < (OTRA_VEZ_S if ip else A_CIEGAS_S) and (c.get("problema") or not ip):
        return False
    if not ip:
        return SESION.modo != "remoto"          # desde aqui se veria la direccion de esta PC, no la del servidor
    return ip != c.get("ip") or _ahora() - c.get("hora", 0) > REPASO_S


def al_dia(ip):
    """Le avisa al servicio si la direccion cambio. -> ver() con "listo": si el nombre lleva a la casa. None si no hay nombre."""
    with _CERROJO:
        c = _leer().get(_pc())
        if not isinstance(c, dict):
            return None
        if _toca(c, ip):
            problema = _mandar(c, ip)
            c = {**c, "intento": _ahora(), "problema": problema, **({} if problema else {"ip": ip, "hora": _ahora()})}
            _guardar(c)
        return {**ver(), "listo": not c.get("problema") and (not ip or c.get("ip") in (ip, ""))}
