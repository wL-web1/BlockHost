"""¿Por que no entra mi amigo? Revisa cada causa y da una frase con su boton. `causas()` no lee nada: con los mismos datos dice lo mismo."""
import re

from diagnostico import diagnostico
from nucleo import NOMBRE_OK, anotar
from sesiones import SESION, _winsrv

PRENDER = {"accion": {"tipo": "servicio", "nombre": "minecraft", "accion": "start"}, "texto": "Prender servidor"}


def _causa(id_, titulo, texto, arreglo=None):
    return {"id": id_, "titulo": titulo, "texto": texto, **({"arreglo": arreglo} if arreglo else {})}


def causas(d):
    """d: {nombre, prendido, conectados, maximo, lista_activa, lista, baneados, version, firewall, registro: [ids de su ultimo intento]}"""
    nombre, igual = d.get("nombre") or "", lambda xs: any(str(x).lower() == (d.get("nombre") or "").lower() for x in xs or [])
    if not d.get("prendido"):
        return [_causa("apagado", "El servidor está apagado", "Préndelo y dile que pruebe otra vez en 2 minutos.", PRENDER)]
    if nombre and igual(d.get("conectados")):
        return [_causa("dentro", f"{nombre} ya está jugando", "Su nombre sale en la lista de conectados.")]
    lista, intento = [], d.get("registro") or []
    if nombre and igual(d.get("baneados")):
        lista.append(_causa("bloqueado", f"{nombre} está bloqueado", "Alguien lo bloqueó antes. Puedes dejarlo entrar otra vez.",
                            {"accion": {"tipo": "rol", "nombre": nombre, "rol": "jugador"}, "texto": f"Desbloquear a {nombre}"}))
    if nombre and d.get("lista_activa") and not igual(d.get("lista")):
        lista.append(_causa("lista", f"{nombre} no está en la lista blanca", "Solo entran los de la lista. Agrégalo y dile que pruebe otra vez.",
                            {"accion": {"tipo": "whitelist", "op": "add", "nombre": nombre}, "texto": f"Dejar entrar a {nombre}"}))
    if d.get("firewall") is False:
        lista.append(_causa("windows", "Windows no deja entrar a otras PCs", "Hay que permitir Minecraft en el firewall de Windows.",
                            {"accion": {"tipo": "firewall_windows"}, "texto": "Permitir en Windows"}))
    if d.get("maximo") and len(d.get("conectados") or []) >= d["maximo"]:
        lista.append(_causa("lleno", "El servidor está lleno", f"Caben {d['maximo']} jugadores. Puedes subir el número.", {"ir": "mundo/reglas", "texto": "Cambiar el máximo"}))
    version = d.get("version") or "la misma versión que el servidor"
    if "version_distinta" in intento:
        lista.append(_causa("version", "Tiene otra versión de Minecraft", f"En el launcher tiene que elegir {version} antes de jugar."))
    if "mods_amigo" in intento:
        lista.append(_causa("mods", "Le faltan mods", "El servidor lo saca porque su juego no tiene los mods que usa. Mándale el paquete con lo que necesita.", {"ir": "invitar/pc", "texto": "Ver qué necesita"}))
    if "cuenta" in intento:
        lista.append(_causa("cuenta", "No se pudo comprobar su cuenta", "Que cierre Minecraft y lo abra otra vez con su cuenta oficial."))
    return lista


def _jugador_ok(nombre):
    nombre = str(nombre or "").strip()
    if nombre and not NOMBRE_OK.match(nombre):
        raise ValueError("Ese nombre de Minecraft no es válido. Revisa que esté bien escrito.")
    return nombre


def por_que_no_entra(d):
    nombre = _jugador_ok(d.get("nombre"))
    e, j = SESION.json_remoto("--json"), SESION.json_remoto("--jugadores --json")
    mc = (e.get("minecraft") or {}).get("estado") or {}
    prendido = bool(mc.get("en_linea"))
    problemas = diagnostico()["problemas"] if prendido else []
    de_el = [p["id"] for p in problemas if re.search(rf"(?<!\w){re.escape(nombre)}(?!\w)", p["titulo"], re.I)] if nombre else [p["id"] for p in problemas]
    datos = {"nombre": nombre, "prendido": prendido, "conectados": [c.get("nombre") for c in j.get("conectados") or []], "maximo": mc.get("max_jugadores"),
             "lista_activa": j.get("whitelist_activa"), "lista": j.get("lista_blanca"), "baneados": [b.get("nombre") for b in j.get("baneados") or []],
             "version": f"Minecraft {mc['version']}" if mc.get("version") else "", "registro": de_el,
             "firewall": _winsrv().estado_firewall()["abierto"] if SESION.modo == "windows" else None}
    r = causas(datos)
    anotar(f"por que no entra un amigo: {', '.join(c['id'] for c in r) or 'todo bien'}")
    return {"causas": r, "version": datos["version"]}
