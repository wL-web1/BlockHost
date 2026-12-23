"""De lo que dijo el servidor a lo que paso, en palabras simples. Solo lee texto: ni archivos, ni red, ni ordenes.

`fuentes` es {"log": latest.log, "crash": crash-reports, "salida": journal o consola, "java": hs_err}, ya de este arranque.
"""
import re
from typing import Any, Callable, NamedTuple, Optional, Tuple

from privacidad import limpiar

# Lo de arriba suele causar lo de abajo: con un Java que no sirve no carga ningun mod. La primera es la causa principal.
SISTEMA, DEPENDENCIAS, CARGA, MUNDO, EJECUCION = range(5)
NIVELES = {"mal": 0, "aviso": 1, "info": 2}
MAXIMO = 8


class Regla(NamedTuple):
    id: str
    capa: int
    nivel: str
    ancla: Tuple[str, ...]          # el texto tiene que traer alguna: sin ella ni se prueba el patron, que es lo caro
    patron: Any
    hacer: Callable                 # (m) -> (titulo, texto, arreglo o None); arreglo = {"ir": pagina} | {"accion": {...}, "texto": boton, "confirmar": pregunta}
    fuentes: Optional[Tuple[str, ...]] = None          # None = en todas
    cargadores: Optional[Tuple[str, ...]] = None       # None = en todos. Si no se sabe cual es, se prueban todas
    varias: bool = False            # una por cada m.group(1) distinto (los jugadores), no solo la primera


def anclas(*textos):
    return textos          # con nombre para que las pruebas de idiomas sepan que esto lo escribe el servidor, no BlockHost


def _java_de_clase(n):
    try:
        return int(float(n)) - 44
    except ValueError:
        return "?"


# el jugador de una linea del registro: "]: Ana (/1.2.3.4:5) ..." o "...[id=..., name=Ana, ...] ..."; nunca "Server" de "[Server thread/INFO]"
QUIEN = re.compile(r"(?:name=|\]: (?:Disconnecting )?)(?!Disconnecting\b)(\w{3,16})(?![\w.@])[^\n]*?").pattern
MAX_LINEA = 2000          # una linea larguisima traba las reglas que buscan varios pedazos en ella; lo que importa va al principio
# lo que escribe un jugador, despues de "[hora] [hilo]: ": <Ana> hola, * Ana saluda, /say, y los plugins de chat de Paper (con su propio hilo)
CHAT = re.compile(r"(?:\[[^\]]*\] ?)*\[Async Chat Thread|(?:\[[^\]]*\] ?)+: (?:\[Not Secure\] |<[^>]{1,80}> |\* \.?\w{3,16} |\[Server\] |\.?\w{3,16} issued server command: )")
REGLAS = [
    Regla("java_vieja", SISTEMA, "mal", anclas("class file version"),
          re.compile(r"class file version (\d+(?:\.\d+)?)\)?, this version of the Java Runtime only recognizes class file versions up to (\d+(?:\.\d+)?)"),
          lambda m: ("Java es muy viejo para este servidor",
                f"El servidor necesita Java {_java_de_clase(m.group(1))} y la PC tiene Java {_java_de_clase(m.group(2))}. "
                f"Instala el nuevo: en la PC del servidor escribe  sudo apt install openjdk-{_java_de_clase(m.group(1))}-jre-headless", None)),
    Regla("sin_java", SISTEMA, "mal", anclas("not found", "203/EXEC", "Failed to locate executable"),
          re.compile(r"(java: (?:command )?not found|status=203/EXEC|Failed to locate executable \S*java)"),
          lambda m: ("No se encuentra Java", "La PC del servidor no tiene Java instalado (o se movió). Sin Java, Minecraft no puede prender. "
                "Instálalo con  sudo apt install openjdk-21-jre-headless  (o la versión que pida tu Minecraft).", None)),
    Regla("eula", SISTEMA, "mal", anclas("agree to the EULA"),
          re.compile(r"You need to agree to the EULA"),
          lambda m: ("Falta aceptar la licencia de Minecraft (EULA)", "Mojang pide aceptar su licencia antes de prender un servidor. Léela y, si estás de acuerdo, acéptala.",
                {"accion": {"tipo": "aceptar_eula"}, "texto": "Leer y aceptar",
                 "confirmar": "Al aceptar, confirmas que leíste y aceptas la licencia de Minecraft (EULA) de Mojang: https://aka.ms/MinecraftEULA . El servidor se prende después."})),
    Regla("puerto", SISTEMA, "mal", anclas("FAILED TO BIND TO PORT", "Address already in use", "BindException"),
          re.compile(r"(FAILED TO BIND TO PORT|Address already in use|java\.net\.BindException)"),
          lambda m: ("El puerto del servidor ya está ocupado", "Otro programa está usando el puerto de Minecraft (normalmente 25565). Casi siempre es una copia del servidor que se quedó abierta. "
                "Reiniciar la PC del servidor lo arregla.", {"ir": "ajustes/energia", "texto": "Ir a Energía"})),
    Regla("direccion_mala", SISTEMA, "mal", anclas("Cannot assign requested address"),
          re.compile(r"Cannot assign requested address"),
          lambda m: ("El servidor pide una dirección que su PC no tiene", "Casi siempre es porque cambió la IP de la PC. En Archivos abre server.properties y deja vacío server-ip. "
                "Después prende el servidor.", {"ir": "ajustes/archivos", "texto": "Ir a Archivos"})),
    Regla("ram_config", SISTEMA, "mal", anclas("Could not reserve enough space", "heap size"),
          re.compile(r"(Could not reserve enough space for object heap|Invalid (?:maximum|initial) heap size|Initial heap size set to a larger value than the maximum)"),
          lambda m: ("La memoria RAM está mal configurada", "Le diste al servidor más RAM de la que la PC puede darle, o un número no válido. Bájala un poco en Servidor, Memoria RAM.",
                {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})),
    Regla("sin_ram", SISTEMA, "mal", anclas("OutOfMemoryError"),
          re.compile(r"java\.lang\.OutOfMemoryError"),
          lambda m: ("El servidor se quedó sin memoria", "Minecraft usó toda la RAM que tenía. Dale un poco más en Servidor, Memoria RAM, baja la distancia de visión o quita mods pesados.",
                {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})),
    Regla("oom_linux", SISTEMA, "mal", anclas("oom-kill", "Out of memory: Killed process", "KILL"),
          re.compile(r"(oom-kill|Out of memory: Killed process|status=9/KILL|code=killed, signal=KILL)"),
          lambda m: ("Linux cerró el servidor por falta de memoria", "La PC entera se quedó sin RAM y Linux cerró Minecraft a la fuerza. Dale menos RAM al servidor "
                "(deja 1 GB libre para la PC) o cierra otros programas.", {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})),
    Regla("mod_falta", DEPENDENCIAS, "mal", anclas("which is missing"),
          re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? requires [^\n]*?of '?([^',\n]+?)'? ?(?:\(([\w\-.]+)\))?, which is missing"),
          lambda m: ("Falta un mod que otro necesita", f"El mod {m.group(1)} necesita {m.group(3).strip()} para funcionar y no está instalado. "
                f"Búscalo en Contenido e instálalo, o desactiva {m.group(1)}.", {"ir": "contenido/mods", "texto": "Ir a Mods"})),
    Regla("mod_version", DEPENDENCIAS, "mal", anclas("wrong version is present"),
          re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? requires [^\n]*?of (?:'Minecraft'|minecraft)[^\n]*?, but only the wrong version is present"),
          lambda m: ("Un mod es para otra versión de Minecraft", f"El mod {m.group(1)} no es para la versión de tu servidor. Desactívalo o instala la versión correcta desde Contenido.",
                {"ir": "contenido/mods", "texto": "Ir a Mods"})),
    Regla("mod_conflicto", DEPENDENCIAS, "mal", anclas("is incompatible with", "breaks"),
          re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? (?:is incompatible with|breaks) [^\n]*?'([^']+)'"),
          lambda m: ("Dos mods no se llevan bien", f"{m.group(1)} no funciona junto con {m.group(3)}. Desactiva uno de los dos en Contenido.", {"ir": "contenido/mods", "texto": "Ir a Mods"})),
    Regla("mod_cliente", CARGA, "mal", anclas("net/minecraft/client", "CLIENT", "client-only"),
          re.compile(r"(attempted to load class net/minecraft/client|Environment type CLIENT|EnvType\.CLIENT|net/minecraft/client/[\w/$]+|is a client-only mod)"),
          lambda m: ("Hay un mod que es solo para el juego, no para servidores", "Un mod solo sirve en el Minecraft de los jugadores (minimapas, shaders, menús) y no deja prender el servidor. "
                "Quítalo en Contenido.", {"ir": "contenido/mods", "texto": "Ir a Mods"})),
    Regla("mods_incompatibles", DEPENDENCIAS, "mal", anclas("Incompatible mod", "Mod resolution failed", "Mod discovery failed"),
          re.compile(r"(Incompatible mods? found|Mod resolution failed|Mod discovery failed)"),
          lambda m: ("Los mods no son compatibles", "Hay mods que no funcionan juntos o con esta versión. Abajo está lo que dijo el servidor. Desactiva el último mod que instalaste o vuelve a una copia de los mods.",
                {"ir": "contenido/mods", "texto": "Ir a Mods"})),
    Regla("jar", SISTEMA, "mal", anclas("jarfile", "Could not find or load main class"),
          re.compile(r"(Unable to access jarfile|Could not find or load main class|Error: Invalid or corrupt jarfile)"),
          lambda m: ("Falta el archivo del servidor", "No se encontró el programa del servidor (el archivo .jar). Tal vez se borró o se movió. Restaura un respaldo o crea el servidor de nuevo.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    Regla("disco", SISTEMA, "mal", anclas("No space left on device"),
          re.compile(r"No space left on device"),
          lambda m: ("El disco está lleno", "No queda espacio en la PC del servidor y el mundo no se puede guardar. Borra respaldos viejos o mundos que ya no uses.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    Regla("mundo_danado", MUNDO, "mal", anclas("Failed to load", "Failed to read level data", "Exception reading", "Couldn't load world data"),
          re.compile(r"(Failed to load level|Failed to load world data|Exception reading \S*level\.dat|Failed to read level data|Couldn't load world data)"),
          lambda m: ("El mundo parece dañado", "El servidor no pudo leer los datos del mundo (pasa si la PC se apaga de golpe). Lo más seguro es restaurar el último respaldo.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    Regla("trabado", EJECUCION, "aviso", anclas("A single server tick took", "The server has stopped responding", "Considering it to be crashed"),
          re.compile(r"(A single server tick took [\d.]+ seconds|The server has stopped responding|Considering it to be crashed)"),
          lambda m: ("El servidor se trabó", "Minecraft dejó de responder por mucho tiempo y se cerró solo. Suele ser un mod con problemas, una zona con demasiadas cosas (granjas, animales) o poca RAM.", None)),
    Regla("no_lista", EJECUCION, "info", anclas("You are not white"),
          re.compile(QUIEN + r"You are not white-?listed"),
          lambda m: (f"{m.group(1)} intentó entrar y no está en la lista blanca", f"{m.group(1)} no pudo entrar porque solo pueden jugar los de la lista. Si es tu amigo, agrégalo.",
                {"accion": {"tipo": "whitelist", "op": "add", "nombre": m.group(1)}, "texto": f"Dejar entrar a {m.group(1)}"}), varias=True),
    Regla("version_distinta", EJECUCION, "info", anclas("Outdated ", "Incompatible client"),
          re.compile(QUIEN + r"lost connection: (?:Outdated (client|server)|Incompatible client)[^\n]*"),
          lambda m: (f"{m.group(1)} tiene otra versión de Minecraft", f"{m.group(1)} no pudo entrar porque su juego y el servidor tienen versiones distintas. "
                "Tiene que abrir Minecraft en la misma versión que el servidor.", None), varias=True),
    Regla("mods_amigo", EJECUCION, "info", anclas("lost connection", "disconnected"),
          re.compile(QUIEN + r"(?:lost connection|disconnected)[^\n]*?(?:requires? (?:you to have )?(?:Fabric|Quilt|FML|Forge|NeoForge)|running NeoForge, but you are not|channel mismatch|[Mm]ismatched mod|missing mods|Incompatible mod|registry entr)[^\n]*"),
          lambda m: (f"A {m.group(1)} le faltan mods", f"El servidor sacó a {m.group(1)} porque su juego no tiene los mods que usa. En Invitar amigos está el paquete para mandárselo.",
                {"ir": "invitar/pc", "texto": "Ver qué necesita"}), varias=True),
    Regla("cuenta", EJECUCION, "info", anclas("Failed to verify username"),
          re.compile(QUIEN + r"lost connection: Failed to verify username"),
          lambda m: (f"No se pudo verificar la cuenta de {m.group(1)}", "Los servidores de Microsoft no confirmaron su cuenta. Que abra Minecraft con su cuenta oficial y pruebe en unos minutos.", None), varias=True),
]


def recortar(texto):
    return "\n".join(linea[:MAX_LINEA] for linea in texto.split("\n"))


def _sin_chat(texto):
    return "\n".join(linea for linea in recortar(texto).split("\n") if not CHAT.match(linea))


def _aplicar(regla, texto):
    """Los problemas que esa regla ve en ese texto."""
    if not any(a in texto for a in regla.ancla):
        return []
    problemas, vistos = [], set()
    for m in regla.patron.finditer(texto):
        clave = m.group(1) if regla.varias else None
        if clave in vistos:
            continue
        vistos.add(clave)
        titulo, explicacion, arreglo = regla.hacer(m)
        problemas.append({"id": regla.id, "nivel": regla.nivel, "titulo": titulo, "texto": explicacion, "linea": limpiar(m.group(0).strip(), jugadores=False)[:240],
                          **({"arreglo": arreglo} if arreglo else {})})
        if not regla.varias:
            break
    return problemas


def _sin_repetir(problemas, texto):
    """Lo general sobra cuando ya hay una explicacion mas concreta."""
    ids = {p["id"] for p in problemas}
    sobran = set()
    if ids & {"mod_falta", "mod_version", "mod_conflicto", "mod_cliente"}:
        sobran.add("mods_incompatibles")
    if "direccion_mala" in ids and "Address already in use" not in texto:
        sobran.add("puerto")          # Minecraft dice "FAILED TO BIND TO PORT" en los dos casos
    return [p for p in problemas if p["id"] not in sobran]


def _lento(texto):
    veces = len(re.findall(r"Can't keep up!", texto))
    return [{"id": "lag", "nivel": "aviso", "titulo": "El servidor va lento",
             "texto": f"Se atrasó {veces} veces desde que prendió. Baja la distancia de visión, dale más RAM o prepara el mundo por adelantado."}] if veces >= 5 else []


def analizar(fuentes, tipo=None, resultado=""):
    """Los problemas conocidos, de la causa a las consecuencias. `tipo` es el del servidor (fabric, paper...). El chat no cuenta."""
    limpias = {k: _sin_chat(v) for k, v in fuentes.items() if v}
    todo = "\n".join(limpias.values())
    problemas = []
    for r in sorted(REGLAS, key=lambda r: r.capa):
        if r.cargadores and tipo and tipo not in r.cargadores:
            continue
        problemas += _aplicar(r, todo if r.fuentes is None else "\n".join(limpias.get(f, "") for f in r.fuentes))
    problemas = _sin_repetir(problemas, todo) + _lento(todo)
    problemas.sort(key=lambda p: NIVELES[p["nivel"]])
    freno = [{"id": "freno", "nivel": "mal", "titulo": "El servidor se cayó varias veces seguidas y se quedó apagado",
              "texto": "Se quedó apagado para no caerse una y otra vez. Abajo está la causa probable. Cuando la arregles, toca Prender."}] if resultado == "start-limit-hit" else []
    return (freno + problemas)[:MAXIMO]


def sin_causa(crash):
    """El servidor se cayo y ninguna regla dice por que: lo que senala el informe de Minecraft o, si no, que no se sabe."""
    desc = re.search(r"^Description: .+$", crash, re.M)
    bloque = re.search(r"Suspected Mods?:([^\n]*(?:\n[ \t]{2,}[^\n]+)*)", crash)
    linea = {"linea": limpiar(desc.group(0).strip(), jugadores=False)[:240]} if desc else {}
    mods = [n.strip() for n, _ in re.findall(r"([^\n\t,:]+?) \(([\w\-.]+)\)", bloque.group(1))][:3] if bloque else []
    if mods:
        return {"id": "crash", "nivel": "mal", "titulo": "Minecraft se cerró de golpe", "texto": "Su informe dice que puede ser culpa de: " + ", ".join(mods) + ".", **linea,
                "arreglo": {"ir": "contenido/mods", "texto": "Ir a Mods"}}
    return {"id": "desconocido", "nivel": "aviso", "titulo": "Minecraft se cerró y no reconocemos la causa",
            "texto": "El registro no coincide con ningún problema que BlockHost conozca, así que no vamos a adivinar. Copia el informe y pégalo donde pidas ayuda: ya no lleva IPs ni contraseñas.", **linea}
