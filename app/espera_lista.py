"""A quien se dejo entrar con el servidor apagado o dormido: espera aqui y entra a la lista blanca al prender.

Minecraft tiene que buscar la cuenta para agregarla, y eso solo lo hace prendido. La espera es de cada servidor y vive en la PC que le manda
las ordenes: con codigo, la del servidor, asi que se aplica aunque quien lo aprobo ya se haya ido.
"""
import os
import threading

from nucleo import DATOS, NOMBRE_OK, anotar, cargar, guardar
from ordenes import RCON_APAGADO, _lista_agregar, _lista_quitar
from proyecto import clave_servidor
from sesiones import SESION

ESPERA_F = os.path.join(DATOS, "lista_espera.json")
MAX = 50
CERROJO = threading.RLock()


def _todas():
    d = cargar(ESPERA_F, {})
    return d if isinstance(d, dict) else {}


def ver():
    """[{"nombre", "fallo"?}] de este servidor, en el orden en que se aprobaron."""
    lista = _todas().get(clave_servidor())
    return [x for x in lista if isinstance(x, dict) and isinstance(x.get("nombre"), str) and NOMBRE_OK.match(x["nombre"])] if isinstance(lista, list) else []


def _guardar(lista):
    guardar(ESPERA_F, {k: v for k, v in {**_todas(), clave_servidor(): lista}.items() if v})


def _es(x, nombre):
    return x["nombre"].lower() == nombre.lower()


def quitar(nombre):
    """True si estaba esperando."""
    with CERROJO:
        lista = ver()
        quedan = [x for x in lista if not _es(x, nombre)]
        if len(quedan) == len(lista):
            return False
        _guardar(quedan)
        return True


def agregar(nombre):
    """A la lista blanca ya, o al prender si esta apagado. -> (codigo, lo que se dice)"""
    try:
        codigo, dice = _lista_agregar(nombre)
    except RuntimeError as e:
        if str(e) != RCON_APAGADO:
            raise
        with CERROJO:
            otros = [x for x in ver() if not _es(x, nombre)]
            if len(otros) >= MAX:
                raise ValueError(f"Ya hay {MAX} jugadores esperando. Prende el servidor para que entren a la lista.") from None
            if len(otros) == len(ver()) or any(x.get("fallo") for x in ver() if _es(x, nombre)):
                _guardar([*otros, {"nombre": nombre}])
        return 0, f"{nombre} entra a la lista blanca al prender el servidor."
    if codigo == 0:
        quitar(nombre)
    return codigo, dice


def sacar(nombre):
    """De la espera y de la lista blanca."""
    esperaba = quitar(nombre)
    try:
        _lista_quitar(nombre)
    except RuntimeError:
        if not esperaba:          # quien esperaba todavia no estaba en la lista: ya quedo fuera
            raise


def aplicar():
    """Una vuelta de vigilar_pendientes. Apagado: siguen esperando. Una cuenta que no existe no se intenta otra vez: se dice."""
    if SESION._pw is None or SESION.modo == "agente":
        return
    for x in [x for x in ver() if not x.get("fallo")]:
        nombre = x["nombre"]
        try:
            codigo, dice = _lista_agregar(nombre)
        except RuntimeError:          # apagado, dormido o la consola no contesta: a la vuelta siguiente
            return
        if codigo:
            with CERROJO:
                _guardar([{"nombre": nombre, "fallo": str(dice)[:300]} if _es(y, nombre) else y for y in ver()])
        elif not quitar(nombre):          # lo quitaron mientras Minecraft buscaba la cuenta
            _lista_quitar(nombre)
        anotar(f"lista blanca {'sin cuenta' if codigo else 'add'} {nombre} (esperaba)")


def sin_los_que_esperan(estado):
    """El estado sin "Quiere entrar" de quien ya se aprobo."""
    q = (estado.get("minecraft") or {}).get("quieren") if isinstance(estado, dict) else None
    esperan = {x["nombre"].lower() for x in ver()} if q and q.get("lista") else set()
    if not esperan:
        return estado
    lista = [x for x in q["lista"] if str(x.get("nombre")).lower() not in esperan]
    return {**estado, "minecraft": {**estado["minecraft"], "quieren": {**q, "lista": lista, "total": q["total"] - len(q["lista"]) + len(lista)}}}
