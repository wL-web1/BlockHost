"""La entrada para los amigos de otras casas: BlockHost la abre en el router (minipc/router.py) o guia para usar un tunel."""
import json
import re
import threading
import time

import nombre_fijo
from lugar import EN_USO
from nucleo import OPCION_RARA, anotar
from ordenes import de_servicio, puerto_servidor
from sesiones import SESION, _winsrv

CADA_S = 30 * 60
TUNEL_URLS = {
    "bajar": "https://playit.gg/download",
    "cuenta": "https://playit.gg/login/create",
    "tuneles": "https://playit.gg/account/tunnels",
    "geyser": "https://playit.gg/support/use-geyser-with-playit/",
}
DIRECCION_TUNEL = re.compile(r"[a-z0-9][a-z0-9.-]{2,98}[a-z0-9]")
TUNEL_SIN_VER = "No se pudo revisar playit.gg. Prueba otra vez."
PROBADO = {
    "": "Contesta. Tus amigos ya pueden entrar.",
    "no_existe": "Esa dirección no existe. Cópiala otra vez de playit.gg.",
    "de_casa": "Esa dirección es de tu casa. Copia la que te da playit.gg.",
    "callada": "No contestó. Revisa que el servidor y playit estén prendidos.",
}
PASO_MENSAJES = {
    "abierto": "Listo, tus amigos ya pueden entrar desde su casa.",
    "cerrado": "Listo, la entrada quedó cerrada.",
    "sin_router": "Tu router no deja abrir la entrada solo. Usa un túnel.",
    "proveedor": "Tu compañía de internet no deja abrir la entrada. Usa un túnel.",
    "dos_routers": "Tienes dos routers, uno detrás del otro, y BlockHost solo puede abrir uno. Usa un túnel.",
    "sin_internet": "Tu router no tiene internet. Prueba otra vez cuando vuelva.",
    "ocupado": "Otra PC de tu casa ya usa esa entrada. Usa un túnel.",
    "sin_lista": "Primero activa la lista blanca. Así solo entran tus amigos.",
    "sin_cuentas": "Tu servidor no revisa las cuentas de Minecraft, así que no es seguro abrirlo a internet.",
}
PASO_SIN_PUERTO = "Listo, la entrada quedó abierta. Si no pueden entrar, abre el puerto de Minecraft en la PC del servidor."
PASO_SIN_CERRAR = "Tu router no contestó y la entrada puede seguir abierta. BlockHost lo sigue intentando; tú también puedes probar otra vez."
PASO_NO_DEJA = ("sin_router", "proveedor", "dos_routers", "sin_internet", "ocupado")
SIN_ENTRADA = ("proveedor", "dos_routers")          # aunque el router quiera, de afuera no se llega: un nombre fijo no sirve
ROUTER_YA = threading.Event()       # cambio un puerto del servidor: mantener_paso no espera a su media hora
_CERROJO = threading.Lock()          # dos ordenes a la vez al router se pisan


def _router(*orden):
    with _CERROJO:
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/router.py " + " ".join(orden), timeout=60 if orden[0] != "mantener-todos" else 600)
    if err.strip():
        anotar("router: " + err.strip()[-200:])
    try:
        r = json.loads(out)
    except ValueError as e:
        raise RuntimeError("No se pudo revisar el router. Prueba otra vez.") from e
    return r


def ver_paso():
    r = _router("ver")
    e, casa = r["estado"], r.get("ip") or ""
    return {"estado": e, "casa": casa, "fijo": nombre_fijo.al_dia(casa) if e not in SIN_ENTRADA else nombre_fijo.ver(), "texto": PASO_MENSAJES[e] if e in PASO_NO_DEJA else "",
            "ip": r["ip"] if e == "abierto" else "", "puerto": str(r["puerto"]) if e == "abierto" else "", "bedrock": str(r.get("bedrock") or ""),
            "libre": str(r.get("libre") or ""), "por_cerrar": r.get("por_cerrar") is True}


def cambiar_paso(d):
    abrir = d.get("abrir")
    if not isinstance(abrir, bool):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    extras = [e for k, e in (("sin_lista", "sin-lista"), ("otra", "otra")) if d.get(k) is True]
    r = _router("abrir", *extras) if abrir else _router("cerrar")
    anotar(f"entrada del router: {'abrir' if abrir else 'cerrar'} -> {r['estado']}")
    if r["ok"]:
        permitido = not abrir or permitir_puerto(puerto_servidor(), True)
        _reloj(abrir)
        if not permitido:
            return 0, PASO_SIN_PUERTO
    elif not abrir:
        return 1, PASO_SIN_CERRAR
    return 0 if r["ok"] else 1, PASO_MENSAJES[r["estado"]]


def permitir_puerto(puerto, abrir):
    """El firewall de Linux (en Windows es winsrv.abrir_firewall, que pide permiso: aqui solo se mira). Sin ninguno prendido no hace falta nada. -> True si quedo."""
    if SESION.modo == "windows":
        try:
            return not abrir or bool(_winsrv().estado_firewall()["abierto"])
        except Exception as e:
            anotar(f"no se pudo mirar el firewall de Windows ({type(e).__name__})")
            return True
    try:
        codigo, out, err = SESION.root(f"python3 /home/{SESION.usuario}/BlockHost/bedrock_puertos.py {'abrir' if abrir else 'cerrar'} {int(puerto)}")
    except Exception as e:
        codigo, out, err = 1, "", str(e)
    if codigo:
        anotar(f"puerto {int(puerto)} sin cambiar en el firewall: {(err or out).strip()[-200:]}")
    return not codigo


def _reloj(poner):
    """Quien renueva la entrada con BlockHost cerrado: en Windows, el vigilante. Sin el reloj tampoco se cae: queda sin plazo."""
    if SESION.modo == "windows":
        return
    u = SESION.usuario
    try:
        codigo, out, err = SESION.root(" ".join([f"python3 /home/{u}/BlockHost/entrada_systemd.py", *(["poner", u] if poner else ["quitar"]), *de_servicio()]))
    except Exception as e:
        codigo, out, err = 1, "", type(e).__name__
    if codigo:
        anotar(f"entrada del router sin reloj: {(out or err).strip()[-200:]}")


def cambiar_nombre(d):
    """Pone o quita el nombre fijo (nombre_fijo.py)."""
    if d.get("quitar") is True:
        return nombre_fijo.quitar()
    nombre_fijo.revisar(d)          # lo mal escrito se dice sin ir al router
    r = _router("ver")
    if r["estado"] == "proveedor":
        raise ValueError("Tu compañía de internet no deja entrar directo a tu casa, así que un nombre fijo no sirve. Usa un túnel.")
    if r["estado"] in SIN_ENTRADA:
        raise ValueError("Tienes dos routers, uno detrás del otro, así que un nombre fijo no sirve. Usa un túnel.")
    return nombre_fijo.guardar(d, r.get("ip") or "")


def mantener_paso():
    """Un router que se reinicia olvida la entrada: cada media hora se comprueba y se vuelve a abrir (solo si la persona la abrio)."""
    while True:
        time.sleep(60)
        try:
            if SESION._pw is not None and SESION.modo != "agente":        # con agente, lo hace la PC del servidor
                with EN_USO.usando():
                    _router("mantener-todos")
                    if nombre_fijo.ver():
                        ver_paso()          # de paso le avisa al nombre fijo si cambio la direccion
        except Exception as e:
            anotar(f"router: no se pudo comprobar la entrada ({type(e).__name__})")
        ROUTER_YA.wait(CADA_S)
        ROUTER_YA.clear()


# ------------------------------------------------------------ el tunel de playit.gg (minipc/tunel.py)
def _tunel(*orden, timeout=60):
    _, out, err = SESION.ejecutar("python3 ~/BlockHost/tunel.py " + " ".join(orden), timeout=timeout)
    try:
        return json.loads(out)
    except ValueError as e:
        anotar("tunel: " + (err or out).strip()[-200:])
        raise RuntimeError(TUNEL_SIN_VER) from e


def ver_tunel():
    """Que pasos ya estan hechos en la PC del servidor: {"puesto", "prendido", "unido"}"""
    return _tunel("ver")


def instalar_tunel():
    """El boton "Instalar playit.gg". La cuenta y el tunel los crea la persona en la pagina de playit."""
    if SESION.modo != "windows":
        raise ValueError("Esto solo se puede cuando el servidor está en una PC con Windows.")
    r = _tunel("instalar", timeout=660)
    anotar(f"instalar playit.gg -> {r['motivo'] or 'ok'}")
    return (0, "playit.gg quedó instalado.") if r["ok"] else (1, "playit.gg no se instaló. Descárgalo tú desde su página.")


def probar_tunel(d):
    """El boton "Probar": la PC del servidor sale a internet y vuelve a entrar por esa direccion."""
    direccion, puerto, bedrock = d.get("direccion"), str(d.get("puerto") or ""), d.get("bedrock") is True
    if not isinstance(direccion, str) or not DIRECCION_TUNEL.fullmatch(direccion.lower()) or not (puerto == "" or (puerto.isdecimal() and 1 <= int(puerto) <= 65535)):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    r = _tunel("probar", "bedrock" if bedrock else "java", SESION.sh(direccion.lower()), *([str(int(puerto))] if puerto else []))
    # el tunel de consola y celular no siempre contesta a una PC: no se dice que esta mal
    dudoso = bedrock and r["motivo"] == "callada"
    return {"contesta": r["contesta"], "dudoso": dudoso,
            "texto": "No se pudo comprobar desde aquí. Pide a un amigo que pruebe con su celular." if dudoso else PROBADO[r["motivo"]]}


def pagina_tunel(cual):
    if cual not in TUNEL_URLS:
        raise ValueError(OPCION_RARA)
    return TUNEL_URLS[cual]
