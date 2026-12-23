"""Varios servidores en la misma PC: cual esta abierto, y abrir, crear o borrar otro (la lista la lleva minipc/servidores.py).

Se maneja uno a la vez: el "abierto". Los demas siguen prendidos por su cuenta (cada uno tiene su vigilante o su servicio).
El abierto se recuerda por PC en abierto.json: {"esta-pc": id, "ip:192.168.1.5": id}
"""
import json
import os
import shlex

import diario
import perfil
from cambios import ESTADO_CAMBIOS, REVISAR_YA, _pendientes, _servidor_prendido, pendientes_de, turno
from crear import estado_instalacion
from lugar import ESPERA_CAMBIO_S, EN_USO
from nucleo import CONFIG, DATOS, OPCION_RARA, OPERACION, anotar, cargar, guardar
from ordenes import _mc
from proyecto import olvidar_proyecto
from sesiones import SESION

ABIERTO_F = os.path.join(DATOS, "abierto.json")
BORRAR_S = 3900             # respaldarlo antes puede tardar
ACCIONES_VARIOS = ("servidor_abrir", "servidor_crear", "servidor_nombrar", "servidor_borrar")


def _orden(*args, timeout=60):
    codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/servidores.py " + " ".join(map(shlex.quote, args)), timeout=timeout)
    try:
        r = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        anotar(f"servidores {args[0]}: {codigo} {(err or out).strip()[-200:]}")
        raise RuntimeError("No se pudo ver la lista de servidores. Prueba otra vez.") from None
    if err.strip():
        anotar(f"servidores {args[0]}: {err.strip()[-300:]}")
    if not r.get("ok"):
        raise ValueError(r.get("error") or "No se pudo hacer. Prueba otra vez.")
    return r


def _lista():
    return [x for x in _orden("ver")["servidores"] if isinstance(x, dict) and perfil.ID_OK.fullmatch(str(x.get("id")))]


def ver_servidores():
    return {"abierto": SESION.id_servidor,
            "servidores": [{**{k: x.get(k) for k in ("id", "nombre", "instalado", "prendido", "puerto")}, "pendientes": len(_pendientes(x["id"]))} for x in _lista()]}


# ---------------------------------------------------------------- cual esta abierto
def _pc():
    return "ip:" + (CONFIG.get("host") or "") if SESION.modo == "remoto" else "esta-pc"


def _poner(x):
    SESION.servidor = x["id"]
    if SESION.modo == "remoto":            # en esta PC lo dice la lista (ver sesiones.py)
        SESION.casa_servidor = x.get("casa")


def _recordar(ident):
    guardar(ABIERTO_F, {**(cargar(ABIERTO_F, {}) or {}), _pc(): ident})


def retomar():
    """Al entrar a una PC: el servidor que estaba abierto la ultima vez, o el primero de su lista."""
    if SESION.modo == "agente" or SESION._pw is None:
        return
    _poner({"id": perfil.PRINCIPAL})
    try:
        lista = _lista()
    except (RuntimeError, ValueError, OSError) as e:
        return anotar(f"no se pudo ver la lista de servidores: {type(e).__name__}")
    ultimo = (cargar(ABIERTO_F, {}) or {}).get(_pc())
    elegido = next((x for x in lista if x["id"] == ultimo), lista[0] if lista else None)
    if elegido:
        _poner(elegido)


def _abrir(x, espera_s=ESPERA_CAMBIO_S):
    with EN_USO.solo(espera_s):
        _poner(x)
        _recordar(x["id"])
        ESTADO_CAMBIOS["ultimo"] = None
    REVISAR_YA.set()             # si a ese le quedo un cambio a medias, se arregla ahora
    anotar(f"servidor abierto: {x['id']}")


class _SinCambios:
    """Nada se puede estar cambiando ni instalando mientras se cambia de servidor."""
    def __enter__(self):
        if not OPERACION.acquire(blocking=False):
            raise ValueError(diario.YA_HAY)
        try:
            if estado_instalacion()["instalando"]:
                raise ValueError("Se está instalando un servidor. Espera a que termine.")
        except BaseException:
            OPERACION.release()
            raise

    def __exit__(self, *_):
        OPERACION.release()


def abrir(ident):
    x = next((x for x in _lista() if x["id"] == ident), None)
    if x is None:
        raise ValueError("Ese servidor ya no está en la lista.")
    with _SinCambios():
        _abrir(x)
    return 0, "Servidor abierto."


def crear(nombre):
    if not isinstance(nombre, str):
        raise ValueError("Escribe un nombre de hasta 40 letras.")
    with _SinCambios():
        nuevo = _orden("crear", nombre)
        _abrir(nuevo)
    return 0, "Listo. Ahora elige cómo va a ser."


def nombrar(ident, nombre):
    if not isinstance(ident, str) or not isinstance(nombre, str):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    _orden("nombrar", ident, nombre)
    return 0, "Guardado."


def borrar(ident):
    """Solo el que esta abierto: asi se ve cual es. Antes se apaga y se respalda; si algo falla, no se borra nada."""
    if ident != SESION.id_servidor:
        raise ValueError("Abre primero el servidor que quieres borrar.")
    windows = SESION.modo == "windows"
    if not windows and SESION.root("true")[0]:            # que la contrasena de Linux se pida antes de empezar, no a la mitad
        raise RuntimeError("No se pudo borrar. Falta permiso de administrador en la PC del servidor.")
    with turno():
        est = estado_instalacion()
        if est["instalando"]:
            raise ValueError("Se está instalando un servidor. Espera a que termine.")
        prendido = est["servicio"] and _servidor_prendido()
        if est["servicio"]:
            _mc("stop")
        try:
            r = _orden("quitar", ident, timeout=BORRAR_S)
        except Exception:                 # no se borro nada: queda como estaba, prendido si lo estaba
            if prendido:
                try:
                    _mc("start")
                except Exception as e:
                    anotar(f"no se pudo volver a prender {ident} tras no poder borrarlo: {str(e)[:200]}")
            raise
        if not windows:
            codigo, out, err = SESION.root(f"python3 /home/{SESION.usuario}/BlockHost/servidores.py servicio {ident}", timeout=300)
            if codigo:                    # el servidor ya se borro: su servicio sin carpeta no prende, pero queda anotado
                anotar(f"no se pudo quitar el servicio de {ident}: {(err or out).strip()[-200:]}")
        otro = next((x for x in _lista() if x["id"] != ident), {"id": perfil.PRINCIPAL})
        try:
            _abrir(otro, 60)
        except ValueError:               # alguien sigue preguntando por el que ya no existe: se cambia igual
            _poner(otro)
            _recordar(otro["id"])
    for f in (pendientes_de(ident), diario.ruta_de(ident)):
        try:
            os.remove(f)
        except OSError:
            pass
    olvidar_proyecto(ident)
    anotar(f"SERVIDOR BORRADO: {ident} (respaldos: {r.get('respaldos') or 'no habia'})")
    if r.get("router") is False:
        anotar(f"la entrada del router de {ident} puede seguir abierta: no contesto")
    return 0, "Servidor borrado." + (" Tu router no contestó, así que la entrada para tus amigos puede seguir abierta. Reinícialo para cerrarla."
                                    if r.get("router") is False else "") + (f" Sus respaldos siguen en {r['respaldos']}" if r.get("respaldos") else "")


def accion_varios(d):
    tipo, ident = d["tipo"], d.get("servidor")
    if tipo == "servidor_abrir":
        return abrir(ident)
    if tipo == "servidor_crear":
        return crear(d.get("nombre"))
    if tipo == "servidor_nombrar":
        return nombrar(ident, d.get("nombre"))
    if tipo == "servidor_borrar":
        return borrar(ident)
    raise ValueError(OPCION_RARA)
