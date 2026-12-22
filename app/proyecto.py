"""El nombre del servidor y las direcciones para entrar, guardados por servidor."""
import json
import os
import re
import threading

import perfil
from nucleo import CONFIG, DATOS, SISTEMA, anotar, cargar, guardar
from ordenes import puerto_servidor
from red import ip_local
from sesiones import SESION


PROYECTO_F = os.path.join(DATOS, "proyecto.json")
CERROJO = threading.RLock()          # la pantalla lee mientras otra parte guarda: sin esto, uno borra lo del otro
CASA_JAVA = {"para": "Java (en casa)", "nota": "Solo conectado a la misma red"}
# como la guardaba BlockHost cuando habia que agregarla a mano (en el idioma de cada quien)
NOTA_CASA = re.compile(r".*\b(misma red|same network|mesma rede)")
DIR_OK = re.compile(r"^[A-Za-z0-9.\-:_@\[\]]{1,100}$")


def clave_servidor():
    """Cada servidor tiene sus propios datos (nombre, direcciones): esta PC con Windows, esta PC con Linux o una IP."""
    return _clave(SESION.id_servidor)


def _clave(ident):
    """La PC y, si no es el primero de esa PC, cual servidor: "windows", "windows/amigos", "ip:192.168.1.5/amigos"..."""
    modo, cual = SESION.modo if SESION._pw is not None else CONFIG.get("modo"), "" if ident == perfil.PRINCIPAL else "/" + ident
    if modo == "agente":
        # el agente de esta misma PC: se siguen usando sus datos de siempre
        return ("agente:" + SESION.id if SESION.id != "local" else "windows" if SISTEMA == "windows" else "local") + cual
    return ("windows" if modo == "windows" else "local" if modo == "local" else "ip:" + (CONFIG.get("host") or "")) + cual


def olvidar_proyecto(ident):
    """Se borro ese servidor: su nombre y sus direcciones ya no sirven."""
    todo = _proyectos()
    if todo["servidores"].pop(_clave(ident), None) is not None:
        guardar(PROYECTO_F, todo)


def nombres():
    """Como se llama cada servidor en esta PC: clave -> nombre."""
    return {k: v["nombre"] for k, v in _proyectos()["servidores"].items() if isinstance(v, dict) and isinstance(v.get("nombre"), str)}


def _proyectos():
    todo = cargar(PROYECTO_F, {}) or {}
    if not isinstance(todo.get("servidores"), dict):      # version anterior: un solo servidor (el de la IP guardada)
        viejo = {k: todo[k] for k in ("nombre", "direcciones") if k in todo}
        todo = {"servidores": {"ip:" + (CONFIG.get("host") or ""): viejo} if viejo else {}}
        guardar(PROYECTO_F, todo)
    return todo


def _macs_actuales():
    """MAC de la PC del servidor de ESTA sesion (vacio si las guardadas son de otro host)."""
    if CONFIG.get("macs_de") != CONFIG.get("host"):
        return []
    return sorted({str(m.get("mac", "")).lower() for m in CONFIG.get("macs") or [] if isinstance(m, dict) and m.get("mac")})


RE_IP_CASA = re.compile(r"^(?P<u>[\w.-]+@)?(?P<ip>(?:192\.168|10|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2})$")


def _adoptar_por_ip_cambiada(todo, clave):
    """La PC del servidor cambio de IP (el router se la cambia): se busca su ficha vieja por las MAC y se pasa
    a la IP nueva, con las direcciones de casa al dia. Ficha de antes de v1.3 (sin MAC) y unica: se COPIA
    (no se sabe si es la misma PC; la original queda intacta)."""
    if not clave.startswith("ip:"):
        return None
    pc, _, cual = clave.partition("/")
    macs = set(_macs_actuales())
    fichas = {k: v for k, v in todo["servidores"].items() if k.startswith("ip:") and k != clave and k.partition("/")[2] == cual and isinstance(v, dict)}
    vieja = next((k for k, v in fichas.items() if macs and macs & set(v.get("macs") or [])), None)
    if vieja is not None:
        datos = todo["servidores"].pop(vieja)
    else:
        sin_mac = [k for k, v in fichas.items() if not v.get("macs")]
        vieja = sin_mac[0] if len(sin_mac) == 1 and len(fichas) == 1 else None
        if vieja is None:
            return None
        datos = json.loads(json.dumps(todo["servidores"][vieja]))
    ip_nueva = pc[3:]
    if RE_IP_CASA.match(ip_nueva):
        for x in datos.get("direcciones") or []:
            m = RE_IP_CASA.match(str(x.get("direccion", ""))) if isinstance(x, dict) else None
            if m:
                x["direccion"] = (m.group("u") or "") + ip_nueva
    if macs:
        datos["macs"] = sorted(macs)
    todo["servidores"][clave] = datos
    guardar(PROYECTO_F, todo)
    anotar(f"proyecto: la PC del servidor cambio de IP ({vieja[3:]} -> {ip_nueva}); direcciones pasadas")
    return datos


def _es_casa(x):
    return bool(RE_IP_CASA.match(str(x.get("direccion", ""))))


def _solo_la_automatica(datos):
    return not datos.get("nombre") and all(x.get("auto") for x in datos.get("direcciones") or [] if isinstance(x, dict))


def _con_la_de_casa(direcciones, ip, puerto):
    """La direccion de casa se pone sola y sigue a la PC. La que escribio la persona no se toca."""
    casa = {"direccion": ip, "puerto": puerto, "auto": True}
    mia = next((i for i, x in enumerate(direcciones) if x.get("auto")), None)
    if mia is None:                    # la que se agrego con el boton de antes, sin cambiarle nada
        mia = next((i for i, x in enumerate(direcciones) if NOTA_CASA.fullmatch(str(x.get("nota", ""))) and _es_casa(x)), None)
    if mia is not None:
        return [{**x, **casa} if i == mia else x for i, x in enumerate(direcciones)]
    if any(_es_casa(x) and "@" not in x["direccion"] and "bedrock" not in str(x.get("para", "")).lower() for x in direcciones) or len(direcciones) >= 12:
        return direcciones
    return [*direcciones, {**CASA_JAVA, **casa}]


def _poner_la_de_casa(todo, clave, datos, ip, puerto):
    antes = [x for x in datos.get("direcciones") or [] if isinstance(x, dict)]
    if datos.get("sin_casa") or SESION._pw is None or not RE_IP_CASA.match(ip or ""):
        return antes
    nuevas = _con_la_de_casa(antes, ip, puerto)
    if nuevas != antes:
        todo["servidores"][clave] = {**datos, "direcciones": nuevas}
        guardar(PROYECTO_F, todo)
        anotar("proyecto: direccion de casa al dia")
    return nuevas


def proyecto():
    with CERROJO:
        return _proyecto()


def _proyecto():
    """Datos editables de la pagina Proyecto: nombre y direcciones para conectarse (de este servidor)."""
    todo, clave = _proyectos(), clave_servidor()
    datos = todo["servidores"].get(clave) or {}
    if _solo_la_automatica(datos):
        datos = _adoptar_por_ip_cambiada(todo, clave) or datos
    nombre = datos.get("nombre") if isinstance(datos.get("nombre"), str) else ""
    if SESION.modo == "agente" and SESION._pw is not None:
        ip = ip_local() if SESION.ip == "127.0.0.1" else SESION.ip
    else:
        ip = ip_local() if CONFIG.get("modo") in ("local", "windows") else CONFIG.get("host")
    sugeridas, puerto = [], str(puerto_servidor())
    direcciones = _poner_la_de_casa(todo, clave, datos, ip, puerto)
    if ip:
        sugeridas = [{**CASA_JAVA, "direccion": ip, "puerto": puerto},
                     {"para": "Bedrock (en casa)", "direccion": ip, "puerto": str(perfil.PUERTO_BEDROCK), "nota": "Solo si usas Geyser o ViaProxy"}]
    return {"nombre": nombre or "Mi servidor", "direcciones": direcciones, "sugeridas": sugeridas, "nombres": nombres()}


def guardar_proyecto(d):
    with CERROJO:
        return _guardar_proyecto(d)


def _guardar_proyecto(d):
    nombre = d.get("nombre")
    lista = d.get("direcciones")
    if not isinstance(nombre, str) or not 1 <= len(nombre.strip()) <= 40 or not isinstance(lista, list) or len(lista) > 12:
        raise ValueError("Revisa el nombre (hasta 40 letras) y las direcciones (hasta 12).")
    limpias = []
    for x in lista:
        if not isinstance(x, dict):
            raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
        para, direccion = str(x.get("para", "")).strip(), str(x.get("direccion", "")).strip()
        puerto, nota = str(x.get("puerto", "")).strip(), str(x.get("nota", "")).strip()
        if not para and not direccion:
            continue
        if not 1 <= len(para) <= 40 or "\n" in para:
            raise ValueError("Cada dirección necesita un nombre corto (hasta 40 letras).")
        if not DIR_OK.match(direccion):
            raise ValueError(f"Esa dirección no es válida: {direccion[:40]}" if direccion else "Falta escribir una dirección.")
        if puerto and not (puerto.isascii() and puerto.isdecimal() and 1 <= int(puerto) <= 65535):
            raise ValueError(f"El puerto {puerto[:10]} no es válido. Usa un número del 1 al 65535.")
        if len(nota) > 80 or "\n" in nota:
            raise ValueError("La nota puede tener hasta 80 letras.")
        limpias.append({"para": para, "direccion": direccion, "puerto": puerto, "nota": nota, **({"auto": True} if x.get("auto") is True else {})})
    todo = _proyectos()
    clave = clave_servidor()
    antes = todo["servidores"].get(clave) or {}
    autos = {(x.get("direccion"), x.get("puerto")) for x in antes.get("direcciones") or [] if isinstance(x, dict) and x.get("auto")}
    limpias = [x if (x["direccion"], x["puerto"]) in autos else {k: v for k, v in x.items() if k != "auto"} for x in limpias]      # cambiada a mano: ya es suya
    ficha = {"nombre": nombre.strip(), "direcciones": limpias}
    if antes.get("sin_casa") or (autos and not any(x.get("auto") for x in limpias)):
        ficha["sin_casa"] = True          # la quito a proposito: no vuelve sola
    if clave.startswith("ip:") and _macs_actuales():
        ficha["macs"] = _macs_actuales()      # para reconocerla si el router le cambia la IP
    todo["servidores"][clave] = ficha
    guardar(PROYECTO_F, todo)
    anotar(f"proyecto: {len(limpias)} direcciones guardadas")
    return {"ok": True}
