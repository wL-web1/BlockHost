#!/usr/bin/env python3
"""BlockHost - que entren desde consola y celular (Minecraft Bedrock): instala Geyser y Floodgate.

  bedrock.py --ver                   lo que hay y si este servidor puede (JSON)
  bedrock.py --revisar               sale con 1 y dice por que, si no se puede
  bedrock.py --poner --copia X       instala o actualiza las piezas (X: la copia de los mods de antes) y prepara su puerto
  bedrock.py --quitar --copia X      las quita
  bedrock.py --abierto si|no         apunta si su puerto ya esta abierto en el firewall de Linux

Geyser traduce entre los dos Minecraft y Floodgate deja entrar con la cuenta de Xbox, sin comprar Java. Solo existen para
Paper, Purpur, Fabric y NeoForge. Se bajan de Modrinth y de GeyserMC, y cada archivo se compara con la huella que publican.
Usa el mismo numero de puerto por TCP (para encontrar el servidor) y por UDP (para jugar).
"""
import hashlib
import json
import os
import re
import socket
import sys
import tempfile
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras  # noqa: E402
import internet  # noqa: E402
import perfil  # noqa: E402

GEYSERMC = "https://download.geysermc.org/v2/projects/floodgate/versions"
# tipo -> (carpeta de su .jar, su config, el nombre de Geyser para ese tipo)
PIEZAS = {"paper": ("plugins", "plugins/Geyser-Spigot/config.yml"), "purpur": ("plugins", "plugins/Geyser-Spigot/config.yml"),
          "fabric": ("mods", "config/Geyser-Fabric/config.yml"), "neoforge": ("mods", "config/Geyser-NeoForge/config.yml")}
SON_GEYSER = re.compile(r"geyser[-_](spigot|fabric|neoforge)", re.I)
PUERTO_MAX = perfil.PUERTO_BEDROCK + 67                  # 19199: bedrock_puertos.py no abre otros
VERSION_CONFIG = 12                                      # la forma del config de Geyser 2.12
CONFIG_NUEVA = """# Lo escribió BlockHost. Geyser agrega lo que falte al prender.
bedrock:
  port: {puerto}
  transport: nethernet
java:
  auth-type: floodgate
config-version: {version}
"""
CLAVE_CHAT = "enforce-secure-profile"                    # con esto prendido, los de Bedrock no pueden escribir en el chat
RARO = "GeyserMC contestó algo raro. Prueba otra vez."


# ---------------------------------------------------------------- lo que hay
def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _numeros(version):
    return tuple(int(n) for n in version.split("."))


def puestas(srv, tipo):
    """{"geyser": archivo, "floodgate": archivo, "viaversion": archivo} de lo que esta activo."""
    hay, carpeta = {}, os.path.join(srv, PIEZAS[tipo][0]) if tipo in PIEZAS else ""
    for n in extras.jars(carpeta) if carpeta else []:
        ident = str((extras.leer_jar(os.path.join(carpeta, n), tipo) or {}).get("id") or "")
        cual = "geyser" if SON_GEYSER.fullmatch(ident) else ident.lower()
        if cual in ("geyser", "floodgate", "viaversion"):
            hay[cual] = n
    return hay


def _puerto_de(srv, tipo):
    """El puerto que dice la config de Geyser. None si todavia no hay config."""
    texto = _leer(os.path.join(srv, PIEZAS[tipo][1]))
    if texto is None:
        return None
    m = re.search(r"^bedrock:\s*$.*?^\s+port:\s*(\d+)", texto, re.M | re.S)
    n = int(m.group(1)) if m else 0
    return n if 0 < n < 65536 else perfil.PUERTO_BEDROCK


def puerto_puesto(srv):
    """El puerto por el que entran desde Bedrock, o None si ese servidor no tiene Geyser."""
    for tipo in ("paper", "fabric", "neoforge"):
        puerto = _puerto_de(srv, tipo)
        if puerto and "geyser" in puestas(srv, tipo):
            return puerto
    return None


def _ocupado(puerto):
    """Otro programa ya usa ese puerto. Solo se mira en 127.0.0.1: asi Windows no pregunta por el firewall."""
    for clase in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        with socket.socket(socket.AF_INET, clase) as s:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                s.bind(("127.0.0.1", puerto))
            except OSError:
                return True
    return False


def _puerto_para(p):
    """El de siempre, o el primero que no use otro servidor de BlockHost: las consolas y celulares prueban ese primero."""
    otros = {puerto_puesto(o.carpeta) for o in perfil.todos() if o.id != p.id}
    return next(n for n in range(perfil.PUERTO_BEDROCK, PUERTO_MAX + 1) if n not in otros)


# ---------------------------------------------------------------- lo que hay que bajar
class NoSePuede(ValueError):
    """str() es lo que lee la persona."""


def _geyser(tipo, version):
    """(la version de Modrinth, el Minecraft para el que esta hecha). NoSePuede si no sirve en este servidor.

    Solo la mas nueva: Bedrock se actualiza solo en cada consola y celular, y una vieja ya no los deja entrar."""
    q = json.dumps(list(extras.LOADERS[tipo])).replace(" ", "").replace('"', "%22")
    todas = [v for v in extras.pedir(f"/project/geyser/version?loaders={q}") if v.get("game_versions")]
    if not todas:
        raise NoSePuede("Geyser no tiene una versión para este servidor.")
    nueva = max(todas, key=lambda v: str(v.get("date_published", "")))
    sirven = sorted((v for v in nueva["game_versions"] if re.fullmatch(r"\d+(\.\d+){1,2}", v)), key=_numeros)
    if version in sirven:
        return nueva, sirven[-1]
    nombre = extras.NOMBRES[tipo]
    if _numeros(version) > _numeros(sirven[-1]):
        raise NoSePuede(f"Geyser todavía no funciona con Minecraft {version}. Por ahora llega hasta {sirven[-1]}.")
    if len(sirven) == 1:
        raise NoSePuede(f"Con {nombre}, Geyser solo funciona en Minecraft {sirven[0]}, y tu servidor tiene {version}.")
    raise NoSePuede(f"Geyser necesita Minecraft {sirven[0]} o más nuevo, y tu servidor tiene {version}.")


def _floodgate_plugin():
    """{url, archivo, sha256} de Floodgate para Paper: Modrinth no lo tiene, lo publica GeyserMC."""
    d = internet.leer_json(GEYSERMC + "/latest/builds/latest", timeout=30)
    try:
        f, version, numero = d["downloads"]["spigot"], str(d["version"]), int(d["build"])
        if not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) or not re.fullmatch(r"\d+(\.\d+){1,3}", version):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise NoSePuede(RARO) from None
    return {"url": f"{GEYSERMC}/{version}/builds/{numero}/downloads/spigot", "archivo": "floodgate-spigot.jar", "sha256": f["sha256"]}


def _bajar_floodgate(f, carpeta):
    datos = internet.leer(f["url"], timeout=60)
    if hashlib.sha256(datos).hexdigest() != f["sha256"]:
        raise NoSePuede(f"{f['archivo']} llegó dañado y no se instaló. Prueba otra vez.")
    with open(os.path.join(carpeta, f["archivo"]), "wb") as s:
        s.write(datos)


def plan(srv, tipo, version):
    """(versiones de Modrinth en orden, Floodgate de GeyserMC o None): lo que hay que bajar para este servidor."""
    if tipo not in PIEZAS:
        raise NoSePuede("Vanilla no deja instalar lo que hace falta. Crea otro servidor con plugins o con mods." if not extras.que_usa(tipo)
                        else f"Geyser no tiene versión oficial para {extras.NOMBRES[tipo]}. Funciona con Paper, Purpur, Fabric y NeoForge.")
    geyser, hecha_para = _geyser(tipo, version)
    hay = puestas(srv, tipo)
    nuestros = {hay.get("geyser"), hay.get("floodgate")}
    # lo que ya esta no se baja otra vez, menos estas dos: se vuelven a poner para que queden al dia
    puestos = {p: a for p, a in extras.ya_puestos(os.path.join(srv, PIEZAS[tipo][0])).items() if a not in nuestros}
    visto = set()
    try:
        lista = extras.cadena(geyser, tipo, version, puestos, visto)
        if tipo not in extras.DE_PLUGINS:
            return lista + extras.cadena("floodgate", tipo, version, puestos, visto), None
        if version != hecha_para and "viaversion" not in hay:          # traduce entre versiones de Java
            lista += extras.cadena("viaversion", tipo, version, puestos, visto)
    except LookupError:
        raise NoSePuede(f"Falta una de las piezas para Minecraft {version} con {extras.NOMBRES[tipo]}. Prueba otra vez en unos días.") from None
    return lista, _floodgate_plugin()


def _huella(ruta, clase):
    with open(ruta, "rb") as f:
        return hashlib.new(clase, f.read()).hexdigest()


def al_dia(srv, tipo, lista, floodgate, hay):
    """Lo instalado es lo mas nuevo que hay para este servidor."""
    if "geyser" not in hay or "floodgate" not in hay:
        return False
    carpeta = os.path.join(srv, PIEZAS[tipo][0])
    nuevas = {extras.archivo_de(v)["sha512"] for v in lista}
    if _huella(os.path.join(carpeta, hay["geyser"]), "sha512") not in nuevas:
        return False
    ruta = os.path.join(carpeta, hay["floodgate"])
    return _huella(ruta, "sha256") == floodgate["sha256"] if floodgate else _huella(ruta, "sha512") in nuevas


# ---------------------------------------------------------------- lo que se recuerda
def _apuntes(p):
    try:
        d = json.loads(_leer(os.path.join(p.datos, "bedrock.json")) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _apuntar(p, **cambios):
    os.makedirs(p.datos, exist_ok=True)
    ruta = os.path.join(p.datos, "bedrock.json")
    with open(ruta + ".nuevo", "w", encoding="utf-8") as f:
        json.dump({"version": 1, **_apuntes(p), **cambios}, f)
    os.replace(ruta + ".nuevo", ruta)


def configurar(srv, tipo, puerto):
    """Escribe la config de Geyser antes de su primer arranque. Si ya hay una, solo se asegura de que use Floodgate."""
    ruta = os.path.join(srv, PIEZAS[tipo][1])
    texto = _leer(ruta)
    if texto is None:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        texto = CONFIG_NUEVA.format(puerto=puerto, version=VERSION_CONFIG)
    else:
        texto = re.sub(r"(?m)^(\s+auth-type:[ \t]*)[^\s#]+", r"\g<1>floodgate", texto, count=1)
    with open(ruta + ".nuevo", "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(ruta + ".nuevo", ruta)


# ---------------------------------------------------------------- ordenes
def _motivo(e):
    if isinstance(e, internet.SinInternet) or type(e) in (NoSePuede, ValueError):
        return str(e)
    return RARO


def ver(p, tipo, version):
    hay, apuntes = puestas(p.carpeta, tipo), _apuntes(p)
    puesto = "geyser" in hay
    puerto = (_puerto_de(p.carpeta, tipo) if puesto else None) or (_puerto_para(p) if tipo in PIEZAS else perfil.PUERTO_BEDROCK)
    d = {"puesto": puesto, "floodgate": "floodgate" in hay, "puerto": puerto, "version": version, "mods": tipo in PIEZAS and tipo not in extras.DE_PLUGINS,
         "abierto": apuntes.get("abierto") is True, "archivo": PIEZAS[tipo][1] if puesto else "", "puede": True, "motivo": "", "sin_revisar": False, "novedad": False}
    try:
        lista, floodgate = plan(p.carpeta, tipo, version)
        if puesto:
            d["novedad"] = not al_dia(p.carpeta, tipo, lista, floodgate, hay)
        elif _ocupado(puerto):
            raise NoSePuede(f"Otro programa de la PC del servidor ya usa el puerto {puerto}. Si es ViaProxy, tus amigos de Bedrock ya pueden entrar.")
    except (OSError, ValueError, KeyError) as e:
        d.update(puede=False, motivo=_motivo(e))
        d["sin_revisar"] = type(e) is not NoSePuede or d["motivo"] == RARO          # no se sabe: conviene probar otra vez
    return d


def poner(p, tipo, version, copia):
    import instalar_mod as I
    antes = puestas(p.carpeta, tipo)
    lista, floodgate = plan(p.carpeta, tipo, version)
    puerto = _puerto_de(p.carpeta, tipo) or _puerto_para(p)
    if not antes.get("geyser") and _ocupado(puerto):
        raise NoSePuede(f"Otro programa de la PC del servidor ya usa el puerto {puerto}. No se instaló nada.")
    with tempfile.TemporaryDirectory(prefix=".bajando-", dir=p.carpeta) as tmp:
        I.bajar(lista, tmp)
        if floodgate:
            _bajar_floodgate(floodgate, tmp)
        I.copiar_mods(copia)
        I.poner(tmp, [antes[k] for k in ("geyser", "floodgate") if k in antes])
    configurar(p.carpeta, tipo, puerto)
    chat = perfil.leer_props(p.carpeta).get(CLAVE_CHAT, "true")
    if "geyser" not in antes:
        _apuntar(p, chat=chat)
    return {"puerto": puerto, "abierto": _apuntes(p).get("abierto") is True, "chat": "false" if chat != "false" else None}


def quitar(p, tipo, version, copia):
    import instalar_mod as I
    antes, apuntes = puestas(p.carpeta, tipo), _apuntes(p)
    puerto = (_puerto_de(p.carpeta, tipo) if tipo in PIEZAS else None) or perfil.PUERTO_BEDROCK
    if antes.get("geyser") or antes.get("floodgate"):
        I.copiar_mods(copia)
        for k in ("geyser", "floodgate"):
            if k in antes:
                os.remove(os.path.join(p.carpeta, PIEZAS[tipo][0], antes[k]))
    return {"puerto": puerto, "abierto": apuntes.get("abierto") is True, "chat": "true" if apuntes.get("chat") == "true" else None}


def main(a):
    p = perfil.actual()
    if a in (["--abierto", "si"], ["--abierto", "no"]):
        _apuntar(p, abierto=a[1] == "si")
        return
    tipo = extras.tipo_servidor(p.carpeta)
    from instalar_mod import COPIA_OK, VERSION_MC
    if a == ["--ver"]:
        print(json.dumps(ver(p, tipo, VERSION_MC), ensure_ascii=False))
        return
    if a == ["--revisar"]:
        d = ver(p, tipo, VERSION_MC)
        if not d["puede"]:
            raise SystemExit(d["motivo"])
        return
    if len(a) != 3 or a[0] not in ("--poner", "--quitar") or a[1] != "--copia" or not COPIA_OK.fullmatch(a[2]):
        raise SystemExit("Uso: bedrock.py --ver | --revisar | --poner --copia X | --quitar --copia X | --abierto si|no")
    try:
        r = (poner if a[0] == "--poner" else quitar)(p, tipo, VERSION_MC, a[2])
    except urllib.error.HTTPError:
        raise SystemExit(RARO) from None
    except (internet.SinInternet, ValueError, KeyError) as e:
        raise SystemExit(_motivo(e)) from None
    print(json.dumps(r))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
