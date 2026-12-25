#!/usr/bin/env python3
"""BlockDeck - de cual servidor se trata: donde vive y como se llama su servicio. Es el unico sitio con los nombres fijos.

Cada servidor tiene una casa con lo mismo adentro:
  CASA/minecraft-server   el servidor     CASA/BlockHost   sus datos     CASA/respaldos   sus respaldos
La casa del primero es la carpeta personal. La de los demas es ~/BlockHost/servidores/ID, o la que diga
~/BlockHost/servidores.json: {"version": 1, "servidores": [{"id", "nombre", "casa"}]}
Los programas de BlockDeck y Java son de todos y estan en ~/BlockHost.

Que servidor es lo dice BLOCKHOST_SERVIDOR=ID; sin eso, el primero. Los puertos los dice su server.properties.
"""
import json
import os
import re
import tempfile
from typing import NamedTuple

CARPETA, DATOS, RESPALDOS = "minecraft-server", "BlockHost", "respaldos"
SERVICIO, PRINCIPAL = "minecraft", "principal"
PUERTO, PUERTO_RCON, PUERTO_BEDROCK = 25565, 25575, 19132
VARIABLE = "BLOCKHOST_SERVIDOR"
ID_OK = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?")
SERVICIO_OK = re.compile(r"minecraft(?:-[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?)?")
VERSION = 1
PAPELERA, PAPELERA_EN_SERVIDOR = "papelera", ".papelera-blockhost"          # mundos borrados; la segunda si los datos estan en otro disco
DIAS_PAPELERA = 7
EN_PAPELERA = re.compile(r"(\d{10})-")
EMPACADO, HORAS_EMPACADO = re.compile(r"mundo-para-llevar-[0-9a-f]{16}\.zip(?:\.parcial)?"), 6


class Perfil(NamedTuple):
    id: str
    nombre: str
    casa: str
    servicio: str

    @property
    def carpeta(self):
        propia = os.environ.get("NOVAMC_DIR") if self.id == PRINCIPAL else None     # la de siempre, solo para el primero
        return propia or os.path.join(self.casa, CARPETA)

    @property
    def datos(self):
        return os.path.join(self.casa, DATOS)

    @property
    def respaldos(self):
        return os.path.join(self.casa, RESPALDOS)

    @property
    def papeleras(self):
        """Donde quedan los mundos borrados una semana. La segunda, dentro del servidor, si sus datos estan en otro disco
        (mover ahi es solo cambiar un nombre); los respaldos no la copian."""
        return os.path.join(self.datos, PAPELERA), os.path.join(self.carpeta, PAPELERA_EN_SERVIDOR)


def a_la_papelera(p, ruta, momento=None):
    """Mueve esa carpeta a la papelera del servidor y vacia lo que lleva ahi mas de una semana. -> donde quedo"""
    import errno
    import time
    vaciar_papelera(p)
    nombre = f"{momento or int(time.time())}-{os.path.basename(ruta)}"
    for papelera in p.papeleras:
        os.makedirs(papelera, exist_ok=True)
        try:
            os.rename(ruta, os.path.join(papelera, nombre))
            return os.path.join(papelera, nombre)
        except OSError as e:
            if e.errno != errno.EXDEV and getattr(e, "winerror", None) != 17 or papelera == p.papeleras[-1]:          # 17: otro disco
                raise


def vaciar_papelera(p, ahora=None):
    import shutil
    import time
    limite = (ahora or time.time()) - DIAS_PAPELERA * 86400
    for papelera in p.papeleras:
        try:
            hay = os.listdir(papelera)
        except OSError:
            continue
        for n in hay:
            m = EN_PAPELERA.match(n)
            if m and int(m.group(1)) < limite:
                shutil.rmtree(os.path.join(papelera, n), ignore_errors=True)


def quitar_empacados(p, ahora=None):
    """Los .zip de empacar.py que nadie bajo: cada uno pesa como un mundo."""
    import time
    limite = (ahora or time.time()) - HORAS_EMPACADO * 3600
    for n in os.listdir(p.datos) if os.path.isdir(p.datos) else []:
        ruta = os.path.join(p.datos, n)
        try:
            if EMPACADO.fullmatch(n) and os.path.getmtime(ruta) < limite:
                os.remove(ruta)
        except OSError:          # lo estan bajando ahora
            continue


def comun(hogar=None):
    """~/BlockHost: los programas, Java y la lista de servidores."""
    return os.path.join(hogar or os.path.expanduser("~"), DATOS)


def registro(hogar=None):
    return os.path.join(comun(hogar), "servidores.json")


def casa_normal(ident, hogar=None):
    return (hogar or os.path.expanduser("~")) if ident == PRINCIPAL else os.path.join(comun(hogar), "servidores", ident)


def servicio_de(ident):
    return SERVICIO if ident == PRINCIPAL else f"{SERVICIO}-{ident}"


def leer_registro(hogar=None):
    """Las fichas validas de servidores.json. Sin archivo, o si esta danado, solo el primero."""
    try:
        with open(registro(hogar), encoding="utf-8") as f:
            fichas = json.load(f)["servidores"]
        return [f for f in fichas if isinstance(f, dict) and isinstance(f.get("id"), str) and ID_OK.fullmatch(f["id"])]
    except (OSError, ValueError, KeyError, TypeError):
        return [{"id": PRINCIPAL}]


def _de_ficha(ficha, hogar):
    ident, casa = ficha["id"], ficha.get("casa")
    return Perfil(ident, str(ficha.get("nombre") or ""), casa if isinstance(casa, str) and os.path.isabs(casa) else casa_normal(ident, hogar), servicio_de(ident))


def todos(hogar=None):
    return [_de_ficha(f, hogar) for f in leer_registro(hogar)]


def actual(hogar=None, ident=None):
    """El servidor que se pide. Uno que no esta en la lista es un error: nunca se toca otro por equivocacion."""
    ident = ident or os.environ.get(VARIABLE) or PRINCIPAL
    p = next((p for p in todos(hogar) if p.id == ident), None)
    if p:
        return p
    if ident == PRINCIPAL:
        return _de_ficha({"id": PRINCIPAL}, hogar)
    raise ValueError("Ese servidor ya no está en la lista.")


def escribir_json(ruta, datos, **como):
    escribir_texto(ruta, json.dumps(datos, **como))


def escribir_texto(ruta, texto, modo=None):
    """Guarda el archivo de una vez: un temporal propio en la misma carpeta y luego os.replace.
    Si se va la luz queda el archivo de antes o el nuevo, nunca medio; y dos que guardan a la vez no se pisan el temporal.
    Sin `modo` solo lo lee su dueno."""
    carpeta = os.path.dirname(ruta) or "."
    os.makedirs(carpeta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(ruta) + ".", suffix=".tmp", dir=carpeta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texto)
            f.flush()
            os.fsync(f.fileno())
        if modo is not None:
            os.chmod(tmp, modo)
        os.replace(tmp, ruta)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def copiar_entero(de, a):
    """Como shutil.copy2, pero `a` queda entero o como estaba: una copia a medias, al volver a ella, romperia lo que estaba bien."""
    import shutil
    tmp = f"{a}.{os.getpid()}.tmp"
    try:
        shutil.copy2(de, tmp)
        with open(tmp, "r+b") as f:
            os.fsync(f.fileno())
        os.replace(tmp, a)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def leer_props(carpeta):
    import enlaces          # aqui: enlaces usa este archivo
    try:
        lineas = enlaces.leer_texto("server.properties", carpeta, "replace").split("\n")
    except OSError:
        return {}
    return {k.strip(): v.strip() for k, _, v in (l.partition("=") for l in lineas if "=" in l and l[0] not in "#!")}


def puerto(props, clave="server-port", normal=PUERTO):
    """El puerto que dice server.properties, o el normal si falta o no es un puerto."""
    v = (props.get(clave) or "").strip()
    return int(v) if v.isdigit() and 0 < int(v) < 65536 else normal


def puerto_rcon(props):
    return puerto(props, "rcon.port", PUERTO_RCON)


def puertos_para(ident, hogar=None):
    """(juego, consola) para un servidor nuevo: los de siempre, o los primeros que no usa otro servidor de la lista."""
    prueba = os.environ.get("BLOCKHOST_PRUEBA_PUERTO") or ""          # build/probar_minecraft.py: que no choque con un servidor de esta PC
    if prueba.isdigit():
        return int(prueba), int(prueba) + 1
    usados = set()
    for p in todos(hogar):
        if p.id != ident:
            props = leer_props(p.carpeta)
            usados |= {puerto(props), puerto_rcon(props)} if props else set()
    juego = next(n for n in range(PUERTO, 65536) if n not in usados and n != PUERTO_RCON)
    return juego, next(n for n in range(PUERTO_RCON, 65536) if n not in usados and n != juego)
