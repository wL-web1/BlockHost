#!/usr/bin/env python3
"""
BlockDeck - mundos y mods del servidor (lo usa el panel; responde en JSON).

  info                          mundos, mods activos/desactivados, disco libre
  props CLAVE=VALOR ...         cambia server.properties (solo level-name, level-seed, level-type)
  props-ver CLAVE ...           valor tal como esta en el archivo (lo que despues recibe props-volver)
  props-volver JSON             pone los valores de antes tal como estaban (null = esa linea no existia)
  borrar-mundo NOMBRE           borra un mundo que NO es el activo (queda una semana en la papelera, ver perfil.py)
  recuperar-mundo ID            lo saca de la papelera (ID: como sale en `borrados` de info). Si su nombre ya esta en uso, le pone otro
  quitar-mundo-nuevo NOMBRE     deshace la creacion de un mundo: lo borra solo si nadie ha jugado en el
  duplicar ORIGEN DESTINO       copia un mundo (con --avance cuenta por donde va, ver avance.py)
  renombrar ANTES DESPUES       cambia el nombre de la carpeta de un mundo (el panel apaga el servidor si es el activo)
  detalle NOMBRE                todos los datos de un mundo (version, semilla, reglas...) leidos de level.dat
  lista-guardar MUNDO           guarda la lista blanca actual dentro del mundo
  lista-cargar MUNDO copiar|vacia   pone la lista blanca de ese mundo (si no tiene: copia la actual o vacia)
  lista-ver MUNDO               lista blanca de un mundo
  lista-quitar JUGADOR          quita a alguien de whitelist.json del mundo activo
  lista-poner MUNDO NOMBRES     cambia la lista de un mundo que NO es el activo (nombres separados por coma)
  roles                         administradores, baneados y lista blanca
  reglas                        valor actual de las reglas del mundo (gamerules), por RCON
  mod ARCHIVO activar|desactivar   mueve el .jar entre mods/ y mods-desactivados/ (en Paper y Purpur, plugins/)
  borrar-mod ARCHIVO            borra un .jar de mods-desactivados/
  restaurar-mods CARPETA [FALLIDO]  vuelve a una copia mods-respaldo-* (la carpeta actual queda como mods-fallido-*)
  mods-volver CARPETA           deshace lo anterior: mods-fallido-* vuelve a ser mods/
  buscar TEXTO [CATEGORIA]      busca en Modrinth mods o plugins que sirvan en este servidor
  novedades                     mods o plugins que tienen una version mas nueva
  buscar-texturas TEXTO         busca paquetes de texturas (resource packs) en Modrinth
  textura SLUG                  enlace de descarga y firma SHA-1 de un paquete de Modrinth
  loader                        version de Fabric Loader instalada y la ultima estable
  loader-preparar               borra la copia de un cambio de Fabric Loader anterior (antes de anotar como deshacer este)
  loader-actualizar VERSION     instala otra version de Fabric Loader (servidor apagado; guarda copia para deshacer)
  loader-deshacer               vuelve al Fabric Loader anterior
  errores                       lineas de error del ultimo arranque (para saber por que no prendio)

No reinicia el servidor: eso lo hace el panel. Las ordenes que deshacen algo se pueden repetir: si no hay nada que
deshacer, contestan que todo esta bien (BlockDeck las repite si se fue la luz a mitad).
"""
import contextlib, gzip, json, os, re, secrets, shutil, socket, struct, sys, time, urllib.parse, zipfile
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aparte  # noqa: E402
import avance  # noqa: E402
import enlaces  # noqa: E402
import extras  # noqa: E402
import internet  # noqa: E402
import perfil  # noqa: E402

SRV = perfil.actual().carpeta
PROPS = os.path.join(SRV, "server.properties")
TIPO = extras.tipo_servidor(SRV)
MODS, APAGADOS = extras.carpetas(SRV, TIPO)
def detectar_version(srv):
    """Version de Minecraft del servidor: la que guardo el instalador o la que dice server.jar."""
    try:
        with open(os.path.join(srv, ".novamc-version")) as f:
            v = f.read().strip()
            if re.fullmatch(r"\d{1,3}\.\d+(\.\d+)?", v):
                return v
    except OSError:
        pass
    for jar in ("server.jar", "minecraft_server.jar"):
        try:
            with zipfile.ZipFile(os.path.join(srv, jar)) as z:
                v = json.loads(z.read("version.json")).get("id", "")
                if re.fullmatch(r"\d{1,3}\.\d+(\.\d+)?", v):
                    return v
        except Exception:
            pass
    return "1.21.11"


VERSION_MC = detectar_version(SRV)
MUNDO_OK = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")
JAR_OK = re.compile(r"^[\w.+\-]{1,120}\.jar$")
RESPALDO_MODS_OK = re.compile(r"^mods-respaldo-\d{8}-\d{4}(\d{2})?$")
FALLIDO_MODS_OK = re.compile(r"^mods-fallido-\d{8}-\d{6}$")
TIPOS = {"normal": "minecraft\\:normal", "plano": "minecraft\\:flat",
         "grandes": "minecraft\\:large_biomes", "amplificado": "minecraft\\:amplified"}
COLOR, MOTD_MAX = re.compile("§[0-9a-fk-or]", re.I), 400        # codigo de color o estilo del mensaje; largo con todo y codigos
# ajustes de server.properties que se pueden cambiar desde el panel: tipo y limites
AJUSTES = {
    "motd": ("texto", 59), "difficulty": ("opcion", ("peaceful", "easy", "normal", "hard")),
    "gamemode": ("opcion", ("survival", "creative", "adventure", "spectator")),
    "force-gamemode": ("si_no",), "pvp": ("si_no",), "allow-flight": ("si_no",), "hardcore": ("si_no",),
    "allow-nether": ("si_no",), "enable-command-block": ("si_no",), "spawn-monsters": ("si_no",),
    "spawn-animals": ("si_no",), "spawn-npcs": ("si_no",),
    "max-players": ("numero", 1, 100), "spawn-protection": ("numero", 0, 64),
    "view-distance": ("numero", 3, 16), "simulation-distance": ("numero", 3, 16),
    "player-idle-timeout": ("numero", 0, 240),
    "enforce-secure-profile": ("si_no",),        # lo cambia pasos.py con consola y celular: sin apagarlo no pueden escribir en el chat
    "online-mode": ("opcion", ("true",)),          # solo se puede poner seguro, nunca al reves
    "resource-pack": ("url",), "resource-pack-sha1": ("sha1",), "require-resource-pack": ("si_no",),
}
# reglas del mundo: nombre nuevo (1.21.11) y nombre viejo
REGLAS = {
    "keep_inventory": ("keepInventory", "bool"), "mob_griefing": ("mobGriefing", "bool"),
    "advance_time": ("doDaylightCycle", "bool"), "advance_weather": ("doWeatherCycle", "bool"),
    "spawn_mobs": ("doMobSpawning", "bool"), "pvp": (None, "bool"),
    "fire_damage": ("fireDamage", "bool"), "fall_damage": ("fallDamage", "bool"),
    "immediate_respawn": ("doImmediateRespawn", "bool"),
    "players_sleeping_percentage": ("playersSleepingPercentage", "int"),
}
CATEGORIAS = ("optimization", "utility", "management", "game-mechanics", "adventure", "worldgen",
              "storage", "technology", "magic", "social", "decoration", "equipment", "food", "mobs", "economy", "minigame", "transportation")


def salir(datos, codigo=0):
    print(json.dumps(datos, ensure_ascii=False))
    sys.exit(codigo)


def error(texto):
    salir({"ok": False, "error": texto}, 1)


def escribir_seguro(ruta, texto):
    enlaces.escribir(ruta, texto.replace("\n", os.linesep).encode("utf-8", "surrogateescape"), SRV)


def _lineas_props():
    """Tal cual: una letra que no es UTF-8 (archivo viejo) se guarda igual que estaba."""
    texto = enlaces.leer_texto(PROPS, SRV, "surrogateescape")
    return (texto[:-1] if texto.endswith("\n") else texto).split("\n")


def leer_props():
    res = {}
    for l in _lineas_props():
        if "=" in l and l[0] not in "#!":
            k, v = l.split("=", 1)
            res[k.strip()] = v
    return res


def texto_de_java(v):
    """Minecraft guarda los textos con barras (Hola\\: \\u00f1): asi los escribio la persona."""
    v = re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: chr(int(m.group(1)[1:], 16)) if len(m.group(1)) > 1 else {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)), v)
    return v.encode("utf-16", "surrogatepass").decode("utf-16", "replace")          # un emoji va en dos \\u


def texto_a_java(v):
    """Al reves: solo letras de siempre, para que cualquier Java lo lea igual."""
    v = v.replace("\\", "\\\\")
    v = "\\" + v if v.startswith(" ") else v
    crudo = v.encode("utf-16-be")
    unidades = [int.from_bytes(crudo[i:i + 2], "big") for i in range(0, len(crudo), 2)]
    return "".join(chr(u) if 32 <= u < 127 else f"\\u{u:04X}" for u in unidades)


def escribir_props(cambios):
    """Cambia o agrega cada clave; None quita su linea."""
    lineas = _lineas_props()
    vistos = set()
    for i, l in enumerate(lineas):
        k = l.split("=", 1)[0].strip()
        if "=" in l and l[0] not in "#!" and k in cambios:
            lineas[i] = None if cambios[k] is None else f"{k}={cambios[k]}"
            vistos.add(k)
    lineas = [l for l in lineas if l is not None] + [f"{k}={v}" for k, v in cambios.items() if k not in vistos and v is not None]
    escribir_seguro(PROPS, "\n".join(lineas) + "\n")


def lista_blanca(valor):
    """Solo cambia esa linea: lo demas queda byte por byte como estaba."""
    crudo, linea = enlaces.leer(PROPS, SRV), b"white-list=" + valor.encode("ascii")
    nuevo, n = re.subn(rb"(?m)^white-list=[^\r\n]*", linea, crudo)
    if not n:
        fin = b"\r\n" if b"\r\n" in crudo else b"\n"
        nuevo = crudo + (b"" if not crudo or crudo.endswith(b"\n") else fin) + linea + fin
    enlaces.escribir(PROPS, nuevo, SRV)
    salir({"ok": True})


def tamano_mb(ruta):
    total = 0
    for raiz, _, archivos in os.walk(ruta):
        for a in archivos:
            try:
                total += os.lstat(os.path.join(raiz, a)).st_size
            except OSError:
                pass
    return round(total / 1048576, 1)


def carpetas_de(nombre):
    """[(terminacion, ruta)] de un mundo: la suya y, en Paper, las de su Nether y su End."""
    return [(s, os.path.join(SRV, nombre + s)) for s in ("", *aparte.terminaciones(SRV, nombre, TIPO))]


def _tamano_mundo(nombre):
    return round(sum(tamano_mb(r) for _, r in carpetas_de(nombre)), 1)


def mundo_activo():
    return leer_props().get("level-name", "world") or "world"


def ruta_mundo(nombre):
    if not MUNDO_OK.match(nombre or ""):
        error("Ese nombre no sirve. Usa letras, números, - o _, sin espacios ni acentos.")
    ruta = os.path.join(SRV, nombre)
    enlaces.comprobar(ruta, SRV)
    return ruta


def info_jar(ruta):
    d = extras.leer_jar(ruta, TIPO) or {"id": None, "nombre": "", "version": "", "descripcion": "(no se pudo leer la información del archivo)",
                                        "autores": "", "entorno": "*", "depende": [], "provee": [], "pide_loader": None}
    return {"archivo": os.path.basename(ruta), "kb": os.path.getsize(ruta) // 1024, **d, "nombre": d["nombre"] or os.path.basename(ruta)}


def lista_mods(carpeta):
    if not os.path.isdir(carpeta):
        return []
    return sorted((info_jar(os.path.join(carpeta, f)) for f in os.listdir(carpeta) if f.endswith(".jar")),
                  key=lambda m: (m["nombre"] or "").lower())


def info():
    activo = mundo_activo()
    props = leer_props()
    mundos, hay = [], sorted(os.listdir(SRV))
    suyas = {n + s for n in hay for s in aparte.terminaciones(SRV, n, TIPO) if os.path.isfile(os.path.join(SRV, n, "level.dat"))}
    for n in hay:
        if n in suyas:
            continue
        r = os.path.join(SRV, n)
        dat = os.path.join(r, "level.dat")
        if os.path.isdir(r) and os.path.isfile(dat):
            dm = datos_mundo(r)
            mundos.append({"nombre": n, "activo": n == activo, "mb": _tamano_mundo(n),
                           "version": dm.get("version", "?"), "tipo": dm.get("tipo", "?"),
                           "modo": dm.get("modo", "?"), "dificultad": dm.get("dificultad", "?"),
                           "jugado": int(os.path.getmtime(dat)), "creado": int(os.stat(r).st_ctime),
                           "copia": "-antes-de-restaurar-" in n, "valido": bool(MUNDO_OK.match(n))})
    activos = lista_mods(MODS)
    # quien necesita a quien (para no quitar algo que otro mod usa)
    for m in activos:
        m["lo_usan"] = sorted(o["nombre"] for o in activos if m["id"] and m["id"] in o["depende"])
        m["falta"] = []
    ids = {m["id"] for m in activos} | {p for m in activos for p in m["provee"]}
    if any(d not in ids for m in activos for d in m["depende"]):          # abrir lo de dentro tarda: solo si parece que falta algo
        ids |= {i for m in activos for i in extras.dentro(os.path.join(MODS, m["archivo"]), TIPO)}
    for m in activos:
        m["falta"] = [d for d in m["depende"] if d not in ids]
    respaldos = sorted((n for n in os.listdir(SRV) if RESPALDO_MODS_OK.match(n)), reverse=True)
    du = shutil.disk_usage(SRV)
    ajustes = {k: texto_de_java(props[k]) for k in AJUSTES if k in props}
    salir({"ok": True, "mundo_activo": activo, "mundos": mundos, "ajustes": ajustes,
           "semilla": props.get("level-seed", ""), "tipo": props.get("level-type", ""), "borrados": borrados(),
           "mods": activos, "desactivados": lista_mods(APAGADOS), "respaldos_mods": respaldos[:10],
           "tipo_servidor": TIPO, "usa": extras.que_usa(TIPO), "loader": version_loader() if TIPO == "fabric" else None, "carpetas": [n for n in os.listdir(SRV) if os.path.isdir(os.path.join(SRV, n))],
           "disco_libre_mb": du.free // 1048576, "disco_total_mb": du.total // 1048576, "version": VERSION_MC})


def props(pares):
    cambios = {}
    for p in pares:
        k, _, v = p.partition("=")
        if k == "level-name":
            ruta_mundo(v)
        elif k == "level-seed":
            if not re.fullmatch(r"-?[A-Za-z0-9_ ]{0,40}", v):
                error("La semilla solo puede tener letras, números, espacios o _.")
        elif k in AJUSTES:
            v = valor_ajuste(k, v)
        elif k == "level-type":
            if v in TIPOS:
                v = TIPOS[v]
            elif v not in TIPOS.values():     # valor original al deshacer un cambio
                error("Ese tipo de mundo no existe. Elige otro de la lista.")
        else:
            error(f"No se puede cambiar '{k}' desde aquí.")
        cambios[k] = v
    anterior = leer_props()
    escribir_props(cambios)
    salir({"ok": True, "antes": {k: anterior.get(k) for k in cambios}})


def _clave_props(k):
    return k in AJUSTES or k in ("level-name", "level-seed", "level-type") or _clave_libre(k)


# ---------------------------------------------------------------- todos los ajustes (modo experto)
# los lleva BlockDeck en otra pantalla (mundos, lista blanca, puertos) o son secretos: se ven, sin cambiarlos
FIJOS = re.compile(r"level-(name|seed|type)|server-(port|ip)|query\.port|enable-rcon|rcon\..*|white-list|enforce-whitelist|management-server-.*|.*(password|secret).*")
SECRETO = re.compile(r"password|secret")


def _clave_libre(k):
    return bool(isinstance(k, str) and re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,60}", k)) and not FIJOS.fullmatch(k)


def props_todos():
    """Cada ajuste de server.properties, en su orden. Los secretos van sin su valor."""
    lista = []
    for k, crudo in leer_props().items():
        v = "" if SECRETO.search(k) else texto_de_java(crudo)
        lista.append({"clave": k, "valor": v, "fijo": not _clave_libre(k) or not v.isprintable() or "\ufffd" in v})
    salir({"ok": True, "ajustes": lista})


def valor_libre(k, v, actual):
    """El valor nuevo es de la misma clase que el que ya estaba: si/no, numero o texto. No se inventan ajustes."""
    if not _clave_libre(k) or actual is None:
        error(f"No se puede cambiar '{k}' desde aquí.")
    if not isinstance(v, str) or len(v) > 500 or not v.isprintable():
        error("Escribe un texto corto, en una sola línea.")
    if k == "motd" or k in AJUSTES and AJUSTES[k][0] in ("opcion", "url", "sha1"):
        return valor_ajuste(k, v)
    if actual in ("true", "false") and v not in ("true", "false"):
        error(f"Valor no válido para {k}.")
    if re.fullmatch(r"-?\d+", actual) and not re.fullmatch(r"-?\d{1,10}", v):
        error(f"El ajuste {k} tiene que ser un número.")
    return texto_a_java(v)


def props_libres(texto):
    try:
        pedidos = json.loads(texto)
    except ValueError:
        pedidos = None
    if not isinstance(pedidos, dict) or not pedidos:
        error("Esos ajustes no son válidos. Revísalos y prueba otra vez.")
    actual = leer_props()
    escribir_props({k: valor_libre(k, v, actual.get(k)) for k, v in pedidos.items()})
    salir({"ok": True})


def props_ver(claves):
    if not all(map(_clave_props, claves)):
        error("Esos ajustes no son válidos. Revísalos y prueba otra vez.")
    actual = leer_props()
    salir({"ok": True, "antes": {k: actual.get(k) for k in claves}})


def props_volver(texto):
    try:
        antes = json.loads(texto)
    except ValueError:
        antes = None
    if not isinstance(antes, dict) or not all(_clave_props(k) and (v is None or isinstance(v, str) and not re.search(r"[\r\n]", v)) for k, v in antes.items()):
        error("Esos ajustes no son válidos. Revísalos y prueba otra vez.")
    escribir_props(antes)
    salir({"ok": True})


def valor_ajuste(k, v):
    tipo = AJUSTES[k]
    if tipo[0] == "texto":
        letras = COLOR.sub("", v)               # los colores (§6) no cuentan como letras
        if len(letras) > tipo[1] or len(v) > MOTD_MAX or any(c in letras for c in "\r\n\\§") or not v.isprintable():
            error("Escribe un texto corto, en una sola línea.")
        return v.replace("§", "\\u00A7")        # asi se lee igual con cualquier Java
    if tipo[0] == "url":
        if v and not re.fullmatch(r"https?://[^\s\\\"'<>]{5,490}", v):
            error("El enlace del paquete de texturas no es valido (debe empezar con https://).")
        return v
    if tipo[0] == "sha1":
        if v and not re.fullmatch(r"[0-9a-f]{40}", v):
            error("La huella SHA-1 del paquete no es válida. Cópiala otra vez.")
        return v
    if tipo[0] == "opcion":
        if v not in tipo[1]:
            error(f"Valor no válido para {k}.")
        return v
    if tipo[0] == "si_no":
        if v not in ("true", "false"):
            error(f"Valor no válido para {k}.")
        return v
    if not re.fullmatch(r"\d{1,3}", v) or not tipo[1] <= int(v) <= tipo[2]:
        error(f"{k} debe estar entre {tipo[1]} y {tipo[2]}.")
    return v


def clave_consola():
    """Contrasena nueva para la consola interna. Con el servidor prendido no: seguiria usando la de antes."""
    try:
        socket.create_connection(("127.0.0.1", perfil.puerto(leer_props())), timeout=1.5).close()
    except OSError:
        escribir_props({"rcon.password": secrets.token_urlsafe(18)})
        salir({"ok": True, "mensaje": "La consola tiene una contraseña nueva."})
    error("Apaga el servidor y toca Arreglar otra vez.")


def renombrar(antes, despues):
    a, d = ruta_mundo(antes), ruta_mundo(despues)
    if not os.path.isfile(os.path.join(a, "level.dat")):
        error("Ese mundo no existe.")
    if ocupado := aparte.ocupado(SRV, despues):
        error(f"Ya existe algo llamado '{ocupado}'.")
    aparte.mover([(r, d + s) for s, r in carpetas_de(antes)])
    salir({"ok": True, "mensaje": f"'{antes}' ahora se llama '{despues}'."})


LISTA_MUNDO = "novamc-lista-blanca.json"
WHITELIST = os.path.join(SRV, "whitelist.json")


def _escribir_json(ruta, datos):
    escribir_seguro(ruta, json.dumps(datos, ensure_ascii=False, indent=2))


def _leer_lista(ruta):
    try:
        d = json.loads(enlaces.leer(ruta, SRV).decode("utf-8"))
        return [e for e in d if isinstance(e, dict) and e.get("name") and e.get("uuid")]
    except (OSError, ValueError):
        return None


def _mundo_existente(nombre):
    r = ruta_mundo(nombre)
    if not os.path.isfile(os.path.join(r, "level.dat")):
        error(f"El mundo '{nombre}' no existe.")
    return r


def lista_guardar(nombre):
    r = _mundo_existente(nombre)
    _escribir_json(os.path.join(r, LISTA_MUNDO), _leer_lista(WHITELIST) or [])
    salir({"ok": True})


def lista_cargar(nombre, modo):
    r = _mundo_existente(nombre)
    propia = _leer_lista(os.path.join(r, LISTA_MUNDO))
    if propia is None:
        propia = [] if modo == "vacia" else (_leer_lista(WHITELIST) or [])
        _escribir_json(os.path.join(r, LISTA_MUNDO), propia)
    _escribir_json(WHITELIST, propia)
    salir({"ok": True, "jugadores": sorted(e["name"] for e in propia)})


def conocidos_uuid():
    """nombre (minusculas) -> entrada {uuid, name}, de todas las fuentes que hay en el servidor."""
    res = {}
    fuentes = [leer_json("usercache.json"), leer_json("ops.json"), _leer_lista(WHITELIST) or []]
    for n in os.listdir(SRV):
        ruta = os.path.join(SRV, n, LISTA_MUNDO)
        if os.path.isfile(ruta):
            fuentes.append(_leer_lista(ruta) or [])
    for lista in fuentes:
        for e in lista:
            if isinstance(e, dict) and e.get("name") and e.get("uuid"):
                res.setdefault(e["name"].lower(), {"uuid": e["uuid"], "name": e["name"]})
    return res


def lista_ver(nombre):
    r = _mundo_existente(nombre)
    activo = nombre == mundo_activo()
    lista = _leer_lista(WHITELIST if activo else os.path.join(r, LISTA_MUNDO))
    tiene = os.path.isfile(os.path.join(r, LISTA_MUNDO))
    if lista is None:   # mundo sin lista propia todavia: al entrar usara la actual
        lista = _leer_lista(WHITELIST) or []
    salir({"ok": True, "activo": activo, "propia": tiene or activo,
           "jugadores": sorted((e["name"] for e in lista), key=str.lower),
           "conocidos": sorted((e["name"] for e in conocidos_uuid().values()), key=str.lower)})


def lista_quitar(jugador):
    """Quita a alguien de la lista blanca del mundo activo editando el archivo
    (el comando 'whitelist remove' falla con nombres que Minecraft ya no encuentra, por ejemplo de Bedrock o cuentas que cambiaron de nombre)."""
    if not re.fullmatch(r"\.?[A-Za-z0-9_]{1,16}", jugador):
        error("Ese nombre de jugador no es válido. Revisa cómo se escribe.")
    lista = _leer_lista(WHITELIST) or []
    nueva = [e for e in lista if str(e.get("name", "")).lower() != jugador.lower()]
    if len(nueva) == len(lista):
        error(f"{jugador} no está en la lista blanca.")
    _escribir_json(WHITELIST, nueva)
    salir({"ok": True, "quitados": len(lista) - len(nueva)})


def lista_poner(nombre, nombres):
    r = _mundo_existente(nombre)
    if nombre == mundo_activo():
        error("Ese es el mundo activo. Cambia su lista en Jugadores.")
    pedidos = [n for n in nombres.split(",") if n]
    if len(pedidos) > 200 or not all(re.fullmatch(r"\.?[A-Za-z0-9_]{1,16}", n) for n in pedidos):
        error("Hay un nombre mal escrito en la lista. Revísala.")
    conocidos = conocidos_uuid()
    nueva, faltan = [], []
    for n in pedidos:
        e = conocidos.get(n.lower())
        (nueva.append(e) if e else faltan.append(n))
    _escribir_json(os.path.join(r, LISTA_MUNDO), nueva)
    salir({"ok": True, "jugadores": [e["name"] for e in nueva], "sin_datos": faltan})


def leer_json(nombre):
    try:
        return json.loads(enlaces.leer(nombre, SRV).decode("utf-8"))
    except (OSError, ValueError):
        return []


def roles():
    salir({"ok": True,
           "admins": [{"nombre": o.get("name"), "nivel": o.get("level", 4)} for o in leer_json("ops.json") if o.get("name")],
           "baneados": [{"nombre": b.get("name"), "motivo": (b.get("reason") or "")[:100], "desde": b.get("created", "")[:16]}
                        for b in leer_json("banned-players.json") if b.get("name")],
           "lista_blanca": sorted(w.get("name") for w in leer_json("whitelist.json") if w.get("name")),
           "conocidos": sorted({u.get("name") for u in leer_json("usercache.json") if u.get("name")})})


def reglas():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import novamc
        rc = novamc.conectar_rcon()
    except Exception:
        error("La consola del servidor no contesta. Espera un momento y prueba otra vez.")
    res = {}
    try:
        for nuevo, (viejo, tipo) in REGLAS.items():
            for nombre in (nuevo, viejo):
                if not nombre:
                    continue
                m = re.search(r"set to:\s*(\S+)", rc.cmd(f"gamerule {nombre}"))
                if m:
                    res[nuevo] = {"nombre": nombre, "valor": m.group(1).strip("."), "tipo": tipo}
                    break
    finally:
        rc.cerrar()
    salir({"ok": True, "reglas": res})


# ---------------------------------------------------------------- lector NBT (formato de level.dat)
def _nbt(datos):
    pos = [0]

    def leer(fmt):
        v = struct.unpack_from(">" + fmt, datos, pos[0])
        pos[0] += struct.calcsize(">" + fmt)
        return v[0]

    def texto():
        n = leer("H")
        t = datos[pos[0]:pos[0] + n].decode("utf-8", "replace")
        pos[0] += n
        return t

    def valor(tipo):
        if tipo == 1: return leer("b")
        if tipo == 2: return leer("h")
        if tipo == 3: return leer("i")
        if tipo == 4: return leer("q")
        if tipo == 5: return round(leer("f"), 3)
        if tipo == 6: return round(leer("d"), 3)
        if tipo in (7, 11, 12):
            n = leer("i")
            ancho = {7: 1, 11: 4, 12: 8}[tipo]
            pos[0] += n * ancho
            return f"[{n} valores]"
        if tipo == 8: return texto()
        if tipo == 9:
            t, n = leer("b"), leer("i")
            return [valor(t) for _ in range(n)]
        if tipo == 10:
            res = {}
            while True:
                t = leer("b")
                if t == 0:
                    return res
                nombre = texto()
                res[nombre] = valor(t)
        raise ValueError(f"tipo NBT desconocido {tipo}")

    t = leer("b")
    texto()
    return valor(t)


def leer_nbt(ruta):
    crudo = enlaces.leer(ruta, SRV)
    try:
        crudo = gzip.decompress(crudo)
    except OSError:
        pass
    return _nbt(crudo)


def datos_mundo(ruta):
    """Lo importante de level.dat. Si no se puede leer, devuelve lo que haya."""
    try:
        d = leer_nbt(os.path.join(ruta, "level.dat")).get("Data", {})
    except Exception as e:
        return {"error": f"No se pudo leer level.dat: {e}"}
    v = d.get("Version") or {}
    wgs = d.get("WorldGenSettings") or {}
    semilla = wgs.get("seed", d.get("RandomSeed"))
    gen = ((wgs.get("dimensions") or {}).get("minecraft:overworld") or {}).get("generator") or {}
    ajustes_gen = gen.get("settings")
    tipo = gen.get("type", "")
    if tipo == "minecraft:flat":
        tipo_txt = "plano"
    elif isinstance(ajustes_gen, str):
        tipo_txt = {"minecraft:overworld": "normal", "minecraft:large_biomes": "biomas grandes",
                    "minecraft:amplified": "amplificado"}.get(ajustes_gen, ajustes_gen)
    else:
        tipo_txt = tipo or "?"
    reglas = d.get("GameRules") or {}
    if not reglas:   # en versiones nuevas las reglas pueden estar en otro archivo
        for nombre in ("game_rules.dat", "gamerules.dat"):
            r = os.path.join(ruta, "data", "minecraft", nombre)
            if os.path.isfile(r):
                try:
                    datos = leer_nbt(r)
                    datos = datos.get("data", datos)
                    reglas = {k: (str(x).lower() if isinstance(x, (int, bool)) else x)
                              for k, x in datos.items() if not isinstance(x, (dict, list))}
                except Exception:
                    pass
    spawn = d.get("spawn") if isinstance(d.get("spawn"), dict) else None
    if spawn and isinstance(spawn.get("pos"), str):
        spawn_txt = spawn["pos"]
    elif "SpawnX" in d:
        spawn_txt = f"{d.get('SpawnX')} {d.get('SpawnY')} {d.get('SpawnZ')}"
    else:
        spawn_txt = "?"
    tiempo = d.get("DayTime", d.get("Time", 0)) or 0
    return {
        "version": v.get("Name") or "?", "version_datos": d.get("DataVersion") or v.get("Id"),
        "version_snapshot": bool(v.get("Snapshot")),
        "nombre_interno": d.get("LevelName", ""), "semilla": str(semilla) if semilla is not None else "?",
        "tipo": tipo_txt,
        "modo": {0: "survival", 1: "creativo", 2: "aventura", 3: "espectador"}.get(d.get("GameType"), str(d.get("GameType", "?"))),
        "dificultad": {0: "pacifico", 1: "facil", 2: "normal", 3: "dificil"}.get(d.get("Difficulty"), str(d.get("Difficulty", "?"))),
        "dificultad_bloqueada": bool(d.get("DifficultyLocked")),
        "hardcore": bool(d.get("hardcore")), "trucos": bool(d.get("allowCommands")),
        "estructuras": bool(wgs.get("generate_features", d.get("MapFeatures", 1))),
        "spawn": spawn_txt, "dia": int(tiempo) // 24000 + 1,
        "lluvia": bool(d.get("raining")), "tormenta": bool(d.get("thundering")),
        "ultima_vez": int((d.get("LastPlayed") or 0) / 1000),
        "borde_mundo": d.get("BorderSize"),
        "mods_detectados": sorted(set((d.get("ServerBrands") or []))),
        "reglas": {k: str(x) for k, x in sorted(reglas.items())},
    }


def detalle(nombre):
    r = ruta_mundo(nombre)
    if not os.path.isfile(os.path.join(r, "level.dat")):
        error("Ese mundo no existe.")
    # hasta 1.21: DIM-1 / DIM1; desde 26.1: dimensions/minecraft/the_nether / the_end
    suyas = aparte.terminaciones(SRV, nombre, TIPO)
    dims = {n: f"_{nuevo}".replace("_the_nether", "_nether") in suyas or os.path.isdir(os.path.join(r, viejo)) or os.path.isdir(os.path.join(r, "dimensions", "minecraft", nuevo))
            for n, viejo, nuevo in (("nether", "DIM-1", "the_nether"), ("end", "DIM1", "the_end"))}
    jugadores = len([f for f in os.listdir(os.path.join(r, "playerdata")) if f.endswith(".dat")]) \
        if os.path.isdir(os.path.join(r, "playerdata")) else 0
    salir({"ok": True, "nombre": nombre, "mb": _tamano_mundo(nombre), "jugadores_guardados": jugadores,
           "dimensiones": dims, **datos_mundo(r)})


def borrar_mundo(nombre):
    r = ruta_mundo(nombre)
    if nombre == mundo_activo():
        error("No se puede borrar el mundo activo. Cambia primero a otro mundo.")
    # un mundo que no se termino de crear solo tiene session.lock
    if not any(os.path.isfile(os.path.join(r, a)) for a in ("level.dat", "session.lock")):
        error("Esa carpeta no es un mundo.")
    momento, movidas = int(time.time()), []
    try:
        for _, carpeta in reversed(carpetas_de(nombre)):          # el mundo, al final: si algo falla, sigue en la lista
            movidas.append((carpeta, perfil.a_la_papelera(perfil.actual(), carpeta, momento)))
    except OSError:
        aparte.mover([(quedo, carpeta) for carpeta, quedo in movidas])
        raise
    salir({"ok": True, "mensaje": f"Mundo '{nombre}' borrado. Lo puedes recuperar durante {perfil.DIAS_PAPELERA} días."})


def _en_papelera():
    """{id: (nombre, segundos en que se borro, ruta)} de los mundos que todavia se pueden recuperar."""
    res = {}
    for papelera in perfil.actual().papeleras:
        try:          # la segunda esta donde escriben los mods: podrian haber dejado un enlace
            hay = [] if enlaces.es_enlace(papelera) else sorted(os.listdir(papelera))
        except OSError:
            continue
        suyas = {n + s for n in hay for s in aparte.terminaciones(papelera, n, TIPO) if os.path.isfile(os.path.join(papelera, n, "level.dat"))}
        for n in hay:
            m, ruta = perfil.EN_PAPELERA.match(n), os.path.join(papelera, n)
            nombre = n[m.end():] if m else ""
            if n not in suyas and MUNDO_OK.match(nombre) and not enlaces.es_enlace(ruta) and os.path.isfile(os.path.join(ruta, "level.dat")):
                res[n] = (nombre, int(m.group(1)), ruta)
    return res


def borrados():
    return sorted(({"id": i, "nombre": n, "borrado": t, "hasta": t + perfil.DIAS_PAPELERA * 86400, "mb": tamano_mb(r)} for i, (n, t, r) in _en_papelera().items()), key=lambda b: -b["borrado"])


def recuperar(ident):
    hay = _en_papelera().get(ident)
    if not hay:
        error("Ese mundo ya no se puede recuperar. Mira si está en un respaldo.")
    nombre, _, ruta = hay
    for i in range(1, 100):
        nuevo = nombre if i == 1 else f"{nombre[:36]}-{i}"
        if not aparte.ocupado(SRV, nuevo):
            break
    else:
        error("Ya hay muchos mundos con ese nombre. Cámbiale el nombre a uno y prueba otra vez.")
    papelera, destino = os.path.split(ruta)[0], ruta_mundo(nuevo)
    aparte.mover([(ruta + s, destino + s) for s in (*aparte.terminaciones(papelera, ident, TIPO), "")])
    salir({"ok": True, "nombre": nuevo, "mensaje": f"Mundo '{nuevo}' recuperado. Toca Jugar para abrirlo."})


def quitar_mundo_nuevo(nombre):
    """El arranque fallido pudo dejarlo a medias; si se queda, no se puede volver a crear con ese nombre."""
    r = ruta_mundo(nombre)
    jugadores = os.path.join(r, "playerdata")
    if os.path.isdir(jugadores) and any(a.endswith(".dat") for a in os.listdir(jugadores)):
        salir({"ok": True, "borrado": False})          # alguien alcanzo a jugar: se queda en la lista de mundos
    if not os.path.isdir(r):
        salir({"ok": True, "borrado": False})
    borrar_mundo(nombre)


def duplicar(origen, destino):
    o, d = ruta_mundo(origen), ruta_mundo(destino)
    if not os.path.isfile(os.path.join(o, "level.dat")):
        error("El mundo de origen no existe.")
    if ocupado := aparte.ocupado(SRV, destino):
        error(f"Ya existe algo llamado '{ocupado}'.")
    if shutil.disk_usage(SRV).free < _tamano_mundo(origen) * 1048576 * 1.2:
        error("No hay espacio para la copia. Borra respaldos o mundos viejos.")
    medidor = avance.Medidor("mundo", int(_tamano_mundo(origen) * 1048576))

    def copiar(de, a):
        extras.copiar_archivo(de, a)
        medidor.suma(os.path.getsize(a))
    import respaldo
    van = [(r, d + s + ".copiando", d + s) for s, r in reversed(carpetas_de(origen))]          # el mundo, al final: si falta algo, no sale en la lista
    for _, parcial, _ in van:          # de una copia que se corto
        shutil.rmtree(parcial, ignore_errors=True)
    try:
        with respaldo.mundo_quieto() if origen == mundo_activo() else contextlib.nullcontext():
            for de, parcial, _ in van:
                extras.copiar_carpeta(de, parcial, copiar, ignore=shutil.ignore_patterns("session.lock"))
        aparte.mover([(parcial, final) for _, parcial, final in van])
    except enlaces.Enlace:
        raise
    except (OSError, RuntimeError) as e:
        error(str(e) if isinstance(e, RuntimeError) else "No se pudo copiar el mundo. " + internet.motivo(e))
    finally:
        for _, parcial, _ in van:
            shutil.rmtree(parcial, ignore_errors=True)
    salir({"ok": True, "mensaje": f"Copia creada: '{destino}'."})


def mover_mod(archivo, accion):
    if not JAR_OK.match(archivo or ""):
        error("Ese archivo no es válido. Elige otro de la lista.")
    de, a = (APAGADOS, MODS) if accion == "activar" else (MODS, APAGADOS)
    if not os.path.isfile(os.path.join(de, archivo)):
        error("Ese archivo ya no está. Recarga la lista.")
    if os.path.exists(os.path.join(a, archivo)):
        error("Ya hay un archivo con ese nombre en el destino.")
    enlaces.mover(os.path.join(de, archivo), os.path.join(a, archivo), SRV)
    salir({"ok": True})


def borrar_mod(archivo):
    if not JAR_OK.match(archivo or ""):
        error("Ese archivo no es válido. Elige otro de la lista.")
    r = os.path.join(APAGADOS, archivo)
    if not os.path.isfile(r):
        error("Solo se puede borrar lo que está desactivado.")
    enlaces.borrar(r, SRV)
    salir({"ok": True, "mensaje": "Borrado."})


def _archivos(carpeta):
    res = {}
    for raiz, _, archivos in os.walk(carpeta):
        for a in archivos:
            st = os.stat(os.path.join(raiz, a))
            res[os.path.relpath(os.path.join(raiz, a), carpeta)] = (st.st_size, int(st.st_mtime))
    return res


def _fallido_libre():
    cuando = datetime.now()
    while os.path.exists(os.path.join(SRV, f"mods-fallido-{cuando:%Y%m%d-%H%M%S}")):
        cuando += timedelta(seconds=1)
    return f"mods-fallido-{cuando:%Y%m%d-%H%M%S}"


def restaurar_mods(carpeta, fallido=None):
    if not RESPALDO_MODS_OK.match(carpeta or "") or not os.path.isdir(os.path.join(SRV, carpeta)):
        error("Esa copia de mods no es válida. Elige otra de la lista.")
    fallido = fallido or _fallido_libre()
    if not FALLIDO_MODS_OK.match(fallido) or os.path.exists(os.path.join(SRV, fallido)):
        error("Esa copia de mods no es válida. Elige otra de la lista.")
    copia, nueva = os.path.join(SRV, carpeta), MODS + ".copiando"
    if extras.que_usa(TIPO) == "plugins":
        extras.guardar_copia(MODS, os.path.join(SRV, fallido))
        extras.poner_plugins(copia, MODS)
        salir({"ok": True, "mensaje": f"Los plugins volvieron a la copia {carpeta}.", "fallido": fallido})
    if os.path.isdir(MODS) and _archivos(MODS) == _archivos(copia):
        salir({"ok": True, "mensaje": f"Los mods ya estaban como en la copia {carpeta}.", "fallido": None})
    shutil.rmtree(nueva, ignore_errors=True)
    extras.copiar_carpeta(copia, nueva)          # primero la copia entera: si no cabe, la carpeta de mods sigue intacta
    if os.path.isdir(MODS):
        os.rename(MODS, os.path.join(SRV, fallido))
    os.rename(nueva, MODS)
    salir({"ok": True, "mensaje": f"Mods devueltos a la copia {carpeta}.", "fallido": fallido})


def mods_volver(carpeta):
    if not FALLIDO_MODS_OK.match(carpeta or ""):
        error("Esa copia de mods no es válida. Elige otra de la lista.")
    if os.path.isdir(os.path.join(SRV, carpeta)) and extras.que_usa(TIPO) == "plugins":
        extras.poner_plugins(os.path.join(SRV, carpeta), MODS)
        shutil.rmtree(os.path.join(SRV, carpeta))
    elif os.path.isdir(os.path.join(SRV, carpeta)):          # si no esta, los mods no se llegaron a cambiar
        shutil.rmtree(MODS, ignore_errors=True)
        os.rename(os.path.join(SRV, carpeta), MODS)
    salir({"ok": True})


def buscar(texto, categoria=""):
    texto = (texto or "").strip()[:60]
    if not extras.que_usa(TIPO):
        error("Tu servidor es Vanilla: no usa mods ni plugins.")
    facetas = extras.facetas(TIPO, VERSION_MC)
    if categoria:
        if categoria not in CATEGORIAS:
            error("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")
        facetas.append([f"categories:{categoria}"])
    q = urllib.parse.urlencode({"query": texto, "limit": 20, "index": "relevance" if texto else "downloads",
                                "facets": json.dumps(facetas)})
    hits = _modrinth(f"/search?{q}").get("hits", [])
    limpio = lambda t: re.sub(r"[-_]|fabric$", "", t.lower())
    instalados = {limpio(m["id"]) for m in lista_mods(MODS) + lista_mods(APAGADOS) if m["id"]}
    try:
        puestos = extras.ya_puestos(MODS, APAGADOS)
    except (OSError, ValueError):               # queda el parecido del nombre
        puestos = {}
    res = []
    for h in hits:
        slug = h.get("slug") or ""
        if not extras.SLUG_OK.fullmatch(slug):
            continue
        res.append({"slug": slug, "titulo": h.get("title", slug)[:80], "descripcion": (h.get("description") or "")[:240],
                    "descargas": h.get("downloads", 0), "autor": (h.get("author") or "")[:40],
                    "icono": (h.get("icon_url") or "") if str(h.get("icon_url") or "").startswith("https://cdn.modrinth.com/") else "",
                    "cliente": h.get("client_side"), "servidor": h.get("server_side"),
                    "instalado": h.get("project_id") in puestos or limpio(slug) in instalados or limpio(slug.removesuffix("-fabric")) in instalados})
    salir({"ok": True, "resultados": res})


def novedades():
    """Lo que tiene version nueva, con el nombre que se ve en la lista."""
    if not extras.que_usa(TIPO):
        salir({"ok": True, "novedades": []})
    try:
        nuevas = extras.novedades(MODS, TIPO, VERSION_MC)
    except Exception as e:
        error(internet.motivo(e, "Modrinth contestó algo raro. Prueba otra vez."))
    nombres = {m["archivo"]: m["nombre"] for m in lista_mods(MODS)}
    salir({"ok": True, "novedades": [{"archivo": n["archivo"], "nombre": nombres.get(n["archivo"], n["archivo"]), "de": str(n["de"])[:40], "a": str(n["a"])[:40]}
                                     for n in nuevas if JAR_OK.match(n["archivo"])]})


def _modrinth(url):
    try:
        return internet.leer_json("https://api.modrinth.com/v2" + url)
    except Exception as e:
        error(internet.motivo(e, "Modrinth contestó algo raro. Prueba otra vez."))


def buscar_texturas(texto):
    texto = (texto or "").strip()[:60]
    res, exacta = [], True
    for version in ([f"versions:{VERSION_MC}"], None):
        facetas = [["project_type:resourcepack"]] + ([version] if version else [])
        q = urllib.parse.urlencode({"query": texto, "limit": 20, "index": "relevance" if texto else "downloads",
                                    "facets": json.dumps(facetas)})
        hits = _modrinth(f"/search?{q}").get("hits", [])
        if hits:
            exacta = version is not None
            break
    for h in hits:
        slug = h.get("slug") or ""
        if re.fullmatch(r"[a-z0-9\-_]{2,64}", slug):
            res.append({"slug": slug, "id": re.sub(r"[^A-Za-z0-9]", "", h.get("project_id") or "")[:16],
                        "titulo": h.get("title", slug)[:80], "descripcion": (h.get("description") or "")[:240],
                        "descargas": h.get("downloads", 0), "autor": (h.get("author") or "")[:40],
                        "versiones": (h.get("versions") or [])[-3:],
                        "icono": (h.get("icon_url") or "") if str(h.get("icon_url") or "").startswith("https://cdn.modrinth.com/") else ""})
    salir({"ok": True, "resultados": res, "version_exacta": exacta})


def textura(slug):
    if not re.fullmatch(r"[a-z0-9\-_]{2,64}", slug or ""):
        error("Ese paquete no es válido. Elige otro de la lista.")
    proyecto = _modrinth(f"/project/{slug}")
    if proyecto.get("project_type") != "resourcepack":
        error("Eso no es un paquete de texturas.")
    q = urllib.parse.urlencode({"game_versions": json.dumps([VERSION_MC])})
    versiones = _modrinth(f"/project/{slug}/version?{q}")
    exacta = bool(versiones)
    if not versiones:
        versiones = _modrinth(f"/project/{slug}/version")
    if not versiones:
        error("Ese paquete no tiene archivos para descargar.")
    v = versiones[0]
    archivo = next((f for f in v.get("files", []) if f.get("primary")), (v.get("files") or [None])[0])
    if not archivo or not archivo.get("url", "").startswith("https://") or not re.fullmatch(r"[0-9a-f]{40}", archivo.get("hashes", {}).get("sha1", "")):
        error("Ese paquete no trae un archivo que sirva. Elige otro.")
    salir({"ok": True, "titulo": proyecto.get("title", slug), "url": archivo["url"], "sha1": archivo["hashes"]["sha1"],
           "mb": round(archivo.get("size", 0) / 1048576, 1), "version": v.get("version_number", ""),
           "para": ([VERSION_MC] if VERSION_MC in (v.get("game_versions") or []) else (v.get("game_versions") or [])[-3:]),
           "exacta": exacta})


# ---------------------------------------------------------------- Fabric Loader
LANZADOR = os.path.join(SRV, "fabric-server-launch.jar")


def version_loader(carpeta=SRV):
    """Version de Fabric Loader que usa el servidor (leida del lanzador). None si no se sabe."""
    try:
        with enlaces.abrir("fabric-server-launch.jar", carpeta) as f, zipfile.ZipFile(f) as z:
            manifiesto = z.read("META-INF/MANIFEST.MF").decode("utf-8", "replace").replace("\r\n ", "").replace("\n ", "")
        m = re.search(r"fabric-loader[/-](\d+\.\d+\.\d+[\w.+-]*?)(?:/|\.jar)", manifiesto)
        if m:
            return m.group(1)
    except (OSError, KeyError, zipfile.BadZipFile):
        pass
    base = os.path.join(carpeta, "libraries", "net", "fabricmc", "fabric-loader")
    vs = sorted(os.listdir(base), key=_tupla) if os.path.isdir(base) else []
    return vs[-1] if vs else None


def _tupla(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v).split("+")[0].split("-")[0])[:4])


def cumple(version, regla):
    """Revisa una regla de version de fabric.mod.json (>=0.19.0, ~1.2, ^1.0.0, *, lista = cualquiera)."""
    if isinstance(regla, list):
        return any(cumple(version, r) for r in regla) if regla else True
    v = _tupla(version)
    for parte in str(regla).split():
        m = re.fullmatch(r"(>=|<=|>|<|=|~|\^)?(.+)", parte)
        op, objetivo = m.group(1) or "=", m.group(2)
        if objetivo in ("*", "x"):
            continue
        o = _tupla(objetivo)
        if not o:
            continue
        n = max(len(v), len(o))
        vv, oo = v + (0,) * (n - len(v)), o + (0,) * (n - len(o))
        if op == ">=" and not vv >= oo: return False
        if op == ">" and not vv > oo: return False
        if op == "<=" and not vv <= oo: return False
        if op == "<" and not vv < oo: return False
        if op == "=" and vv[:len(o)] != o: return False
        if op == "~" and not (vv >= oo and vv[:2] == oo[:2]): return False
        if op == "^" and not (vv >= oo and vv[0] == oo[0]): return False
    return True


def _url(url):
    return internet.leer(url, timeout=60)


def loader():
    actual = version_loader() if TIPO == "fabric" else None          # al cambiar de tipo quedan las librerias del de antes
    ultima = None
    if not actual:
        salir({"ok": True, "actual": None, "ultima": None, "hay_copia": False, "desactualizado": False})
    try:
        lista = json.loads(_url(f"https://meta.fabricmc.net/v2/versions/loader/{VERSION_MC}"))
        estables = [x["loader"]["version"] for x in lista if x.get("loader", {}).get("stable")]
        ultima = estables[0] if estables else (lista[0]["loader"]["version"] if lista else None)
    except Exception:
        pass
    salir({"ok": True, "actual": actual, "ultima": ultima,
           "hay_copia": os.path.isfile(LANZADOR + ".anterior"),
           "desactualizado": bool(actual and ultima and _tupla(ultima) > _tupla(actual))})


def _java():
    """El Java con el que se prende el servidor; puede no haber otro en la PC."""
    if os.name == "nt":
        import winsrv
        return (winsrv.leer_arranque() or {}).get("java") or "java"
    import memoria
    memoria.SERVICIO = perfil.actual().servicio
    m = re.match(r"ExecStart=(/\S*java)\s", memoria.linea_java()[1] or "")
    return m.group(1) if m and os.path.isfile(m.group(1)) else "java"


def loader_actualizar(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version or ""):
        error("Esa versión no es válida. Elige otra de la lista.")
    if not os.path.isfile(LANZADOR):
        error("Este servidor no se instaló con Fabric, así que no se puede actualizar desde aquí.")
    try:
        instaladores = json.loads(_url("https://meta.fabricmc.net/v2/versions/installer"))
        inst = next((i for i in instaladores if i.get("stable")), instaladores[0])["version"]
        if not re.fullmatch(r"[\d.]+", inst):
            raise ValueError(inst)
        base = f"https://maven.fabricmc.net/net/fabricmc/fabric-installer/{inst}/fabric-installer-{inst}.jar"
        datos = _url(base)
        firma = _url(base + ".sha256").decode().strip().split()[0]
    except Exception as e:
        error(internet.motivo(e, "Fabric contestó algo raro. Prueba otra vez."))
    import hashlib
    if hashlib.sha256(datos).hexdigest() != firma:
        error("El instalador de Fabric llegó dañado. No se instaló nada. Prueba otra vez.")
    import subprocess
    import tempfile
    # el instalador corre sin encierro: trabaja en una carpeta que los mods no alcanzan, y de ahi se pasa lo que hizo
    with tempfile.TemporaryDirectory(prefix="fabric-", dir=perfil.actual().datos) as tmp:
        jar, hecho = os.path.join(tmp, "instalador.jar"), os.path.join(tmp, "hecho")
        os.mkdir(hecho)
        with open(jar, "wb") as f:
            f.write(datos)
        p = subprocess.run([_java(), "-jar", jar, "server", "-mcversion", VERSION_MC, "-loader", version, "-dir", hecho],
                           capture_output=True, text=True, timeout=600, cwd=tmp, creationflags=0x08000000 if os.name == "nt" else 0)
        if p.returncode != 0 or version_loader(hecho) != version:
            error("No se pudo instalar Fabric: " + (p.stdout + p.stderr).strip()[-300:])
        for n in ARCHIVOS_LOADER:
            if enlaces.existe(n, SRV):
                enlaces.copiar(n, n + ".anterior", SRV)
        nuevos = [os.path.relpath(os.path.join(raiz, a), hecho) for raiz, _, archivos in os.walk(hecho) for a in archivos]
        for n in sorted(nuevos, key=lambda n: n in ARCHIVOS_LOADER):          # el lanzador al final: ya tiene todo lo que pide
            enlaces.traer(os.path.join(hecho, n), n, SRV)
    salir({"ok": True, "mensaje": f"Fabric Loader {version} instalado."})


ARCHIVOS_LOADER = ("fabric-server-launch.jar", "fabric-server-launcher.properties")


def loader_preparar():
    for n in ARCHIVOS_LOADER:
        enlaces.borrar(n + ".anterior", SRV)
    salir({"ok": True})


def _volver_loader():
    for n in ARCHIVOS_LOADER:
        if enlaces.existe(n + ".anterior", SRV):
            enlaces.copiar(n + ".anterior", n, SRV)


def loader_deshacer():
    _volver_loader()          # sin copia no se llego a instalar nada: no hay nada que deshacer
    salir({"ok": True, "mensaje": f"Se volvió a Fabric Loader {version_loader()}."})


def errores():
    try:
        lineas = enlaces.leer_texto(os.path.join("logs", "latest.log"), SRV, "replace").splitlines()
    except OSError:
        salir({"ok": True, "lineas": []})
    claves = re.compile(r"(ERROR|FATAL|Incompatible|requires|Mod resolution failed|crash|Caused by|is not compatible|"
                        r"missing|could not|Install |Replace |Remove |wrong version|potential solution|More details)", re.I)
    sel = [l.strip()[:300] for l in lineas if claves.search(l) and not l.lstrip().startswith("at ")]
    salir({"ok": True, "lineas": sel[:40]})


def main():
    a = avance.tomar_opcion(sys.argv[1:])
    if not a:
        error("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")
    orden = a[0]
    if orden == "info":
        info()
    elif orden == "props" and len(a) >= 2:
        props(a[1:])
    elif orden == "props-todos":
        props_todos()
    elif orden == "props-libres" and len(a) == 2:
        props_libres(a[1])
    elif orden == "props-ver" and len(a) >= 2:
        props_ver(a[1:])
    elif orden == "props-volver" and len(a) == 2:
        props_volver(a[1])
    elif orden == "lista-blanca" and len(a) == 2 and a[1] in ("true", "false"):
        lista_blanca(a[1])
    elif orden == "clave-consola" and len(a) == 1:
        clave_consola()
    elif orden == "borrar-mundo" and len(a) == 2:
        borrar_mundo(a[1])
    elif orden == "recuperar-mundo" and len(a) == 2:
        recuperar(a[1])
    elif orden == "quitar-mundo-nuevo" and len(a) == 2:
        quitar_mundo_nuevo(a[1])
    elif orden == "duplicar" and len(a) == 3:
        duplicar(a[1], a[2])
    elif orden == "renombrar" and len(a) == 3:
        renombrar(a[1], a[2])
    elif orden == "detalle" and len(a) == 2:
        detalle(a[1])
    elif orden == "lista-guardar" and len(a) == 2:
        lista_guardar(a[1])
    elif orden == "lista-cargar" and len(a) == 3 and a[2] in ("copiar", "vacia"):
        lista_cargar(a[1], a[2])
    elif orden == "lista-ver" and len(a) == 2:
        lista_ver(a[1])
    elif orden == "lista-quitar" and len(a) == 2:
        lista_quitar(a[1])
    elif orden == "lista-poner" and len(a) == 3:
        lista_poner(a[1], a[2])
    elif orden == "roles":
        roles()
    elif orden == "reglas":
        reglas()
    elif orden == "mod" and len(a) == 3 and a[2] in ("activar", "desactivar"):
        mover_mod(a[1], a[2])
    elif orden == "borrar-mod" and len(a) == 2:
        borrar_mod(a[1])
    elif orden == "restaurar-mods" and len(a) in (2, 3):
        restaurar_mods(*a[1:])
    elif orden == "mods-volver" and len(a) == 2:
        mods_volver(a[1])
    elif orden == "buscar" and 2 <= len(a) <= 3:
        buscar(a[1], a[2] if len(a) == 3 else "")
    elif orden == "novedades" and len(a) == 1:
        novedades()
    elif orden == "buscar-texturas" and len(a) == 2:
        buscar_texturas(a[1])
    elif orden == "textura" and len(a) == 2:
        textura(a[1])
    elif orden == "loader":
        loader()
    elif orden == "loader-preparar":
        loader_preparar()
    elif orden == "loader-actualizar" and len(a) == 2:
        loader_actualizar(a[1])
    elif orden == "loader-deshacer":
        loader_deshacer()
    elif orden == "errores":
        errores()
    else:
        error("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except enlaces.Enlace as e:
        error(str(e))
