"""La entrada para los amigos de otras casas: BlockHost la abre en el router (minipc/router.py) o guia para usar un tunel."""
import json
import threading
import time

from lugar import EN_USO
from nucleo import anotar
from sesiones import SESION

CADA_S = 30 * 60
TUNEL_URL = "https://playit.gg/download"
PASO_MENSAJES = {
    "abierto": "Listo, tus amigos ya pueden entrar desde su casa.",
    "cerrado": "Listo, la entrada quedó cerrada.",
    "sin_router": "Tu router no deja abrir la entrada solo. Usa un túnel.",
    "proveedor": "Tu compañía de internet no deja abrir la entrada. Usa un túnel.",
    "ocupado": "Otra PC de tu casa ya usa esa entrada. Usa un túnel.",
    "sin_lista": "Primero activa la lista blanca. Así solo entran tus amigos.",
    "sin_cuentas": "Tu servidor no revisa las cuentas de Minecraft, así que no es seguro abrirlo a internet.",
}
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
    e = r["estado"]
    return {"estado": e, "texto": PASO_MENSAJES[e] if e in ("sin_router", "proveedor", "ocupado") else "",
            "ip": r["ip"] if e == "abierto" else "", "puerto": str(r["puerto"]) if e == "abierto" else "", "bedrock": str(r.get("bedrock") or "")}


def cambiar_paso(d):
    abrir = d.get("abrir")
    if not isinstance(abrir, bool):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    r = _router(*(["abrir"] + (["sin-lista"] if d.get("sin_lista") is True else []) if abrir else ["cerrar"]))
    anotar(f"entrada del router: {'abrir' if abrir else 'cerrar'} -> {r['estado']}")
    return 0 if r["ok"] else 1, PASO_MENSAJES[r["estado"]]


def mantener_paso():
    """Un router que se reinicia olvida la entrada: cada media hora se comprueba y se vuelve a abrir (solo si la persona la abrio)."""
    while True:
        time.sleep(60)
        try:
            if SESION._pw is not None and SESION.modo != "agente":        # con agente, lo hace la PC del servidor
                with EN_USO.usando():
                    _router("mantener-todos")
        except Exception as e:
            anotar(f"router: no se pudo comprobar la entrada ({type(e).__name__})")
        ROUTER_YA.wait(CADA_S)
        ROUTER_YA.clear()
