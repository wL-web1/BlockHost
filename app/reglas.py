"""Los fallos conocidos y como se explican. Es solo la tabla: la recorre analizador.py. Cada regla tiene su ejemplo real en prueba_reglas.py o prueba_analizador.py."""
import re
from typing import Any, Callable, NamedTuple, Optional, Tuple

# Lo de arriba suele causar lo de abajo: con un Java que no sirve no carga ningun mod. La primera es la causa principal.
SISTEMA, DEPENDENCIAS, CARGA, MUNDO, EJECUCION = range(5)


class Regla(NamedTuple):
    id: str
    capa: int
    nivel: str
    ancla: Tuple[str, ...]          # el texto tiene que traer alguna: sin ella ni se prueba el patron, que es lo caro
    patron: Any
    # (m) -> (titulo, texto, arreglo o None[, datos]). arreglo = {"ir": pagina} | {"accion": {...}, "texto": boton, "confirmar": pregunta}
    # datos = {"culpable": {"id", "nombre"} | {"archivo"}, "falta": id del que falta, "segura": True si basta con quitar al culpable}
    hacer: Callable
    fuentes: Optional[Tuple[str, ...]] = None          # None = en todas
    cargadores: Optional[Tuple[str, ...]] = None       # None = en todos. Si no se sabe cual es, se prueban todas
    varias: bool = False            # una por cada titulo distinto (un jugador, un mod), no solo la primera


# con nombre para que las pruebas de idiomas sepan que esto lo escribe el servidor, no BlockDeck
def anclas(*textos):
    return textos


def trozo(patron):
    return patron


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
MODS = ("fabric", "quilt", "forge", "neoforge")
FORGE = ("forge", "neoforge")
PLUGINS = ("paper", "purpur")
REPARAR_JAVA = {"accion": {"tipo": "reparar_java"}, "texto": "Reparar Java"}
IR_MODS = {"ir": "contenido/mods", "texto": "Ir a Mods"}
# clases del propio servidor; las demas son de un mod o de un plugin
DEL_SERVIDOR = trozo(r"(?:net/minecraft|com/mojang|org/bukkit|io/papermc|org/purpurmc|net/fabricmc|org/quiltmc|cpw/mods|net/neoforged)")
CLASE = trozo(r" has been compiled by a more recent version of the Java Runtime \(class file version (\d+(?:\.\d+)?)\)?, this version of the Java Runtime only recognizes class file versions up to (\d+(?:\.\d+)?)")
# "Mod 'Sodium' (sodium) 0.6.13 requires version 1 or later of mod 'Otro' (otro), ..."
FABRIC_PIDE = trozo(r"Mod '([^'\n]+)' \(([\w\-.]+)\)(?: \S+)? requires [^\n]*?\bof (?:mod )?")
MAL_VERSION = trozo(r", but only the wrong versions? (?:is|are) present: ([^\n]+?)!")
FORGE_PIDE = trozo(r"Mod ID: '({})', Requested by: '([^'\n]+)', Expected range: '[^'\n]*', Actual version: '({})'")
PLUGIN_MAL = trozo(r"Could not load (?:plugin )?'([^'\n]+)' in(?: folder)? '[^'\n]*'\n[^\n]*?")
SOLO_JUEGO = trozo(r"(?:Cannot load class \S+ in environment type SERVER|[Aa]ttempted to load class \S+ for invalid dist DEDICATED_SERVER)")


def _archivo(ruta):
    return re.split(r"[\\/]", ruta.strip())[-1]


def _archivos(lista):
    return ", ".join(_archivo(a) for a in lista.split(","))


def _de(id_, nombre=None):
    return {"id": id_, "nombre": nombre or id_}


def _java_vieja(pide, hay):
    return ("Java es muy viejo para este servidor", f"El servidor necesita Java {pide} y usa Java {hay}. BlockDeck baja el que hace falta. El Java de tus otros programas no se toca.", REPARAR_JAVA)


def _falta(id_, nombre, quien):
    return (f"Falta el mod {nombre}", f"{quien['nombre']} lo necesita para funcionar y no está instalado. Búscalo en Contenido e instálalo, o desactiva {quien['nombre']}.",
            IR_MODS, {"falta": id_, "falta_nombre": nombre, "culpable": quien, "segura": True})


def _otra_version(quien, otro, hay):
    return (f"{quien['nombre']} no funciona con tu versión de {otro}", f"Tienes {otro} {hay} y {quien['nombre']} pide otra. Actualiza los dos en Contenido, o desactiva uno.", IR_MODS)


def _otro_minecraft(quien):
    return ("Un mod es para otra versión de Minecraft", f"El mod {quien['nombre']} no es para la versión de tu servidor. Desactívalo o instala la versión correcta desde Contenido.",
            IR_MODS, {"culpable": quien, "segura": True})


def _otro_cargador(quien, cual, hay):
    return (f"{quien['nombre']} necesita otra versión de {cual}", f"Tu servidor tiene {cual} {hay}. Actualiza {cual}, o busca una versión de {quien['nombre']} para la que tienes.",
            IR_MODS, {"culpable": quien, "segura": True})


def _necesita(m):
    faltan = ", ".join(x.strip() for x in re.sub(r"@[\[(][^\])]*[\])]|@[^,]+", "", m.group(3)).split(","))
    return (f"{m.group(2)} necesita otros mods", f"Pide {faltan}. Alguno no está instalado o es de otra versión. Búscalos en Contenido, o desactiva {m.group(2)}.",
            IR_MODS, {"culpable": _de(m.group(1), m.group(2)), "segura": True})


def _solo_juego(id_, nombre):
    return (f"{nombre} es solo para el juego, no para servidores", f"{nombre} solo sirve en el Minecraft de los jugadores y no deja prender el servidor. Desactívalo en Contenido.",
            IR_MODS, {"culpable": _de(id_, nombre), "segura": True})


def _plugin(titulo, texto, ruta):
    return titulo, texto, IR_MODS, {"culpable": {"archivo": _archivo(ruta)}}


def _repetido(nombre, archivos, plugin=False):
    return f"El plugin {nombre} está repetido" if plugin else f"El mod {nombre} está repetido", f"Está en más de un archivo: {_archivos(archivos)}. Deja solo el más nuevo.", IR_MODS


def _ajeno(archivos):
    return f"{archivos}: es para otro tipo de servidor", "No se cargó. Busca en Contenido la versión para tu servidor, o quítalo.", IR_MODS


REGLAS = [
    Regla("sin_java", SISTEMA, "mal", anclas("not found", "203/EXEC", "Failed to locate executable"),
          re.compile(r"(java: (?:command )?not found|status=203/EXEC|Failed to locate executable \S*java)"),
          lambda m: ("No se encuentra Java", "La PC del servidor no tiene el Java que usaba, y sin él Minecraft no puede prender. BlockDeck baja uno para este servidor.", REPARAR_JAVA)),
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
          lambda m: ("La memoria RAM está mal configurada", "Le diste al servidor más RAM de la que la PC puede darle, o un número no válido. Bájala un poco en Ajustes, Memoria RAM.",
                {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})),
    Regla("sin_ram", SISTEMA, "mal", anclas("OutOfMemoryError"),
          re.compile(r"java\.lang\.OutOfMemoryError"),
          lambda m: ("El servidor se quedó sin memoria", "Minecraft usó toda la RAM que tenía. Dale un poco más en Ajustes, Memoria RAM, baja la distancia de visión o quita mods pesados.",
                {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})),
    Regla("oom_linux", SISTEMA, "mal", anclas("oom-kill", "Out of memory: Killed process", "KILL"),
          # cerrarlo a la fuerza por tardar en guardar tambien sale como KILL: systemd termina diciendo que fue por tiempo
          re.compile(r"(oom-kill|Out of memory: Killed process|(?:status=9/KILL|code=killed, signal=KILL)(?![\s\S]*?Failed with result 'timeout'))"),
          lambda m: ("Linux cerró el servidor por falta de memoria", "La PC entera se quedó sin RAM y Linux cerró Minecraft a la fuerza. Dale menos RAM al servidor "
                "(deja 1 GB libre para la PC) o cierra otros programas.", {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})),
    Regla("mod_conflicto", DEPENDENCIAS, "mal", anclas("is incompatible with", "breaks"),
          re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? (?:is incompatible with|breaks) [^\n]*?'([^']+)'"),
          lambda m: ("Dos mods no se llevan bien", f"{m.group(1)} no funciona junto con {m.group(3)}. Desactiva uno de los dos en Contenido.", {"ir": "contenido/mods", "texto": "Ir a Mods"})),
    Regla("mods_incompatibles", DEPENDENCIAS, "mal", anclas("Incompatible mod", "Mod resolution failed", "Mod discovery failed"),
          re.compile(r"(Incompatible mods? found|Mod resolution failed|Mod discovery failed)"),
          lambda m: ("Los mods no son compatibles", "Hay mods que no funcionan juntos o con esta versión. Abajo está lo que dijo el servidor. Desactiva el último mod que instalaste o vuelve a una copia de los mods.",
                {"ir": "contenido/mods", "texto": "Ir a Mods"})),
    Regla("jar", SISTEMA, "mal", anclas("jarfile", "Could not find or load main class", "clase principal"),
          re.compile(r"(Unable to access jarfile|(?:Could not find or load main class|no se ha encontrado o cargado la clase principal)(?! @)|Error: Invalid or corrupt jarfile)"),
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
    # ---- Java
    Regla("java_vieja", SISTEMA, "mal", anclas("class file version"), re.compile(DEL_SERVIDOR + r"\S*" + CLASE),
          lambda m: _java_vieja(_java_de_clase(m.group(1)), _java_de_clase(m.group(2)))),
    Regla("java_vieja", SISTEMA, "mal", anclas("Current Java is"), re.compile(r"Current Java is (\d+) but we require at least (\d+)"),
          lambda m: _java_vieja(m.group(2), m.group(1)), cargadores=FORGE),
    # Java 8 no entiende @archivo y cree que es una clase; lo dice en el idioma de la PC
    Regla("java_vieja", SISTEMA, "mal", anclas("@libraries.net."), re.compile(r"@libraries\.net\.\S+_args\.txt"),
          lambda m: ("Java es muy viejo para este servidor", "La PC tiene Java 8 y este servidor necesita uno más nuevo.", REPARAR_JAVA), cargadores=FORGE),
    Regla("java_nueva", SISTEMA, "mal", anclas("java.net.URLClassLoader", "ManifestEntryVerifier", "Unsupported Java detected"),
          re.compile(r"AppClassLoader cannot be cast to class java\.net\.URLClassLoader|cpw\.mods\.modlauncher\.SecureJarHandler[^\n]*cannot access class|Unsupported Java detected \([\d.]+\)\. Only up to Java \d+"),
          lambda m: ("Java es demasiado nuevo para este servidor", "Esta versión de Minecraft es de antes y necesita un Java más viejo que el que tiene.", REPARAR_JAVA)),
    Regla("mod_java", DEPENDENCIAS, "mal", anclas("class file version"), re.compile(r"(?<!\S)(?:§.)?(?:java\.lang\.UnsupportedClassVersionError: )(?!" + DEL_SERVIDOR + r")\S+" + CLASE),
          lambda m: ("Un mod necesita un Java más nuevo", f"Hay un mod que pide Java {_java_de_clase(m.group(1))} y tu servidor usa Java {_java_de_clase(m.group(2))}. "
                     "Busca una versión de ese mod para tu Minecraft, o desactívalo.", IR_MODS), cargadores=MODS),
    Regla("mod_java", DEPENDENCIAS, "mal", anclas("(java), but"), re.compile(FABRIC_PIDE + r"'[^'\n]+' \(java\)" + MAL_VERSION),
          lambda m: (f"{m.group(1)} necesita otra versión de Java", f"Tu servidor usa Java {m.group(3)}, el que pide tu Minecraft. Busca una versión de {m.group(1)} para ese Minecraft, o desactívalo.",
                     IR_MODS, {"culpable": _de(m.group(2), m.group(1)), "segura": True}), varias=True),
    # ---- mods que necesitan otros
    Regla("mod_falta", DEPENDENCIAS, "mal", anclas("which is missing"), re.compile(FABRIC_PIDE + r"(?:'([^'\n]+)' \(([\w\-.]+)\)|([\w\-.]+)), which is missing"),
          lambda m: _falta(m.group(4) or m.group(5), m.group(3) or m.group(5), _de(m.group(2), m.group(1))), varias=True),
    Regla("mod_falta", DEPENDENCIAS, "mal", anclas("Requested by"), re.compile(FORGE_PIDE.format(r"[^'\n]+", r"\[MISSING\]")),
          lambda m: _falta(m.group(1), m.group(1), _de(m.group(2))), cargadores=FORGE, varias=True),
    Regla("mod_falta", DEPENDENCIAS, "mal", anclas("not installed"), re.compile(r"\bMod (?:§.)?([\w\-.]+)(?:§.)* requires (?:§.)*([\w\-.]+)[^\n]*\n\s*(?:§.)*Currently, [^\n]*\bis (?:§.)*not installed"),
          lambda m: _falta(m.group(2), m.group(2), _de(m.group(1))), cargadores=FORGE, varias=True),
    Regla("mod_version", DEPENDENCIAS, "mal", anclas("wrong version"), re.compile(FABRIC_PIDE + r"(?:'Minecraft' \(minecraft\)|minecraft)" + MAL_VERSION),
          lambda m: _otro_minecraft(_de(m.group(2), m.group(1)))),
    Regla("mod_version", DEPENDENCIAS, "mal", anclas("Requested by"), re.compile(FORGE_PIDE.format("minecraft", r"(?!\[MISSING)[^'\n]+")), lambda m: _otro_minecraft(_de(m.group(2))), cargadores=FORGE),
    Regla("mod_loader", DEPENDENCIAS, "mal", anclas("(fabricloader), but"), re.compile(FABRIC_PIDE + r"'[^'\n]+' \(fabricloader\)" + MAL_VERSION),
          lambda m: _otro_cargador(_de(m.group(2), m.group(1)), "Fabric Loader", m.group(3))),
    Regla("mod_loader", DEPENDENCIAS, "mal", anclas("Requested by"), re.compile(FORGE_PIDE.format("(?:neo)?forge", r"(?!\[MISSING)[^'\n]+")),
          lambda m: _otro_cargador(_de(m.group(2)), "NeoForge" if m.group(1) == "neoforge" else "Forge", m.group(3)), cargadores=FORGE),
    Regla("mod_otra_version", DEPENDENCIAS, "mal", anclas("wrong version"), re.compile(FABRIC_PIDE + r"'([^'\n]+)' \((?!(?:minecraft|java|fabricloader)\))[\w\-.]+\)" + MAL_VERSION),
          lambda m: _otra_version(_de(m.group(2), m.group(1)), m.group(3), m.group(4)), varias=True),
    Regla("mod_otra_version", DEPENDENCIAS, "mal", anclas("Requested by"), re.compile(FORGE_PIDE.format(r"(?!(?:minecraft|forge|neoforge)')[^'\n]+", r"(?!\[MISSING)[^'\n]+")),
          lambda m: _otra_version(_de(m.group(2)), m.group(1), m.group(3)), cargadores=FORGE, varias=True),
    Regla("mod_necesita", DEPENDENCIAS, "mal", anclas("MissingModsException", "to be available"),
          re.compile(r"(?:MissingModsException: Mod|The mod) (\S+) \(([^\n]+?)\) requires (?:mods )?\[([^\n]+)\]"), _necesita, cargadores=FORGE, varias=True),
    # ---- plugins: Paper prende sin ellos
    Regla("plugin_falta", DEPENDENCIAS, "aviso", anclas("UnknownDependencyException"),
          re.compile(PLUGIN_MAL + r"UnknownDependencyException: (?:Unknown/missing dependency plugins: \[([^\]\n]+)\]|Unknown dependency (\S+?)\. )"),
          lambda m: _plugin(f"{_archivo(m.group(1))} no se cargó: le falta otro plugin", f"Necesita {m.group(2) or m.group(3)}. Búscalo en Contenido e instálalo.", m.group(1)), cargadores=PLUGINS, varias=True),
    Regla("plugin_version", DEPENDENCIAS, "aviso", anclas("API version"), re.compile(PLUGIN_MAL + r"InvalidPluginException: (?:Unsupported API version|Plugin API version \S+ is lower than)"),
          lambda m: _plugin(f"{_archivo(m.group(1))} es para otra versión de Minecraft", "No se cargó. Busca en Contenido la versión para tu servidor.", m.group(1)), cargadores=PLUGINS, varias=True),
    Regla("plugin_java", DEPENDENCIAS, "aviso", anclas("InvalidPluginException"), re.compile(PLUGIN_MAL + r"UnsupportedClassVersionError: \S+" + CLASE),
          lambda m: _plugin(f"{_archivo(m.group(1))} necesita un Java más nuevo", f"Pide Java {_java_de_clase(m.group(2))} y tu servidor usa Java {_java_de_clase(m.group(3))}. Busca una versión para tu Minecraft.",
                            m.group(1)), cargadores=PLUGINS, varias=True),
    Regla("plugin_repetido", CARGA, "aviso", anclas("Ambiguous plugin name"), re.compile(r"Ambiguous plugin name [`']([^'\n]+)' for files [`']([^'\n]+)' and [`']([^'\n]+)'"),
          lambda m: _repetido(m.group(1), m.group(2) + "," + m.group(3), plugin=True), cargadores=PLUGINS, varias=True),
    Regla("plugin_no_es", CARGA, "aviso", anclas("Error loading plugin"),
          re.compile(r"Error loading plugin: (?:[^\n']*'([^'\n]+)' does not contain a |([^\n]+?) appears to be a server jar)"),
          lambda m: _plugin(f"{_archivo(m.group(1) or m.group(2))} no es un plugin", "Está en la carpeta de plugins y no se cargó. Quítalo de ahí.", m.group(1) or m.group(2)), cargadores=PLUGINS, varias=True),
    Regla("plugin_danado", CARGA, "aviso", anclas("Error loading plugin"), re.compile(r"Error loading plugin: (?:zip END header not found|error in opening zip file|[^\n]*ZipException)"),
          lambda m: ("Hay un plugin dañado", "Un archivo de la carpeta de plugins llegó incompleto y no se cargó. Instala otra vez el último que agregaste.", IR_MODS), cargadores=PLUGINS),
    # ---- archivos de mods
    Regla("mod_repetido", CARGA, "mal", anclas("from mod files", "present in multiple files", "Found a duplicate mod"),
          re.compile(r"(?:Mod ID: '|Mod (?:§.)?|Found a duplicate mod )([\w\-.]+)(?:'|§.)?(?: from mod files: | is present in multiple files: | at \[)([^\n\]]+)"),
          lambda m: _repetido(m.group(1), m.group(2)), cargadores=FORGE, varias=True),
    Regla("mod_danado", CARGA, "mal", anclas("Error analyzing", "Zip Error", "Failed to create secure jar"),
          re.compile(r"(?:Error analyzing \[|Zip Error when loading jar file |Failed to create secure jar for \")([^\n\]\"]+?\.jar)"),
          lambda m: (f"El mod {_archivo(m.group(1))} está dañado", "El archivo llegó incompleto y no deja prender el servidor. Instálalo otra vez, o desactívalo.", IR_MODS,
                     {"culpable": {"archivo": _archivo(m.group(1))}, "segura": True}), cargadores=MODS, varias=True),
    Regla("danado_sin_nombre", CARGA, "mal", anclas("zip END header not found"), re.compile(r"ZipException: zip END header not found"),
          lambda m: ("Hay un mod dañado", "Un archivo de la carpeta de mods llegó incompleto y el registro no dice cuál. Instala otra vez el último que agregaste.", IR_MODS), cargadores=MODS),
    Regla("mod_invalido", CARGA, "mal", anclas("Invalid mod file found"), re.compile(r"Invalid mod file found ([^\n]+?\.jar)"),
          lambda m: (f"{_archivo(m.group(1))} no es un mod para este servidor", "No deja prender el servidor. Desactívalo, o busca la versión correcta en Contenido.", IR_MODS,
                     {"culpable": {"archivo": _archivo(m.group(1))}, "segura": True}), cargadores=FORGE, varias=True),
    Regla("mod_no_es", CARGA, "aviso", anclas("is not a valid mod file", "Unable to read the jar file"), re.compile(r"(?:File ([^\n]+?\.jar) is not a valid mod file|Unable to read the jar file ([^\n]+?\.jar) - ignoring)"),
          lambda m: (f"{_archivo(m.group(1) or m.group(2))} no es un mod o está dañado", "El servidor prende sin él. Quítalo, o instálalo otra vez desde Contenido.", IR_MODS,
                     {"culpable": {"archivo": _archivo(m.group(1) or m.group(2))}}), cargadores=FORGE, varias=True),
    Regla("mod_ajeno", CARGA, "aviso", anclas("cannot be loaded", "incompatible version of OptiFine"),
          re.compile(r"File ([^\n]+?\.jar) is (?:[^\n]*?cannot be loaded|an incompatible version of OptiFine)"), lambda m: _ajeno(_archivo(m.group(1))), cargadores=FORGE, varias=True),
    Regla("mod_ajeno", CARGA, "aviso", anclas("non-fabric mod"), re.compile(r"Found \d+ non-fabric mods?:((?:\n\t- [^\n]+)+)"),
          lambda m: _ajeno(", ".join(re.findall(r"\t- ([^\n]+)", m.group(1)))), cargadores=("fabric", "quilt")),
    # ---- mods solo para el juego: primero los que dicen cual
    Regla("mod_cliente", CARGA, "mal", anclas("has failed to load correctly"), re.compile(r"([^\n:(]+?) \(([\w\-.]+)\) has failed to load correctly\n\s*(?:§.)?java\.lang\.RuntimeException: " + SOLO_JUEGO),
          lambda m: _solo_juego(m.group(2), m.group(1).strip(" \t-")), varias=True),
    Regla("mod_cliente", CARGA, "mal", anclas("environment type SERVER"),
          re.compile(r"(?:provided by '([\w\-.]+)' at [^\n]*\n(?:[^\n]*\n){0,40}?|Mixin prepare for mod ([\w\-.]+) failed preparing )[^\n]*" + SOLO_JUEGO), lambda m: _solo_juego(*[m.group(1) or m.group(2)] * 2), varias=True),
    Regla("mod_cliente", CARGA, "mal", anclas("environment type", "net/minecraft/client", "net.minecraft.client", "invalid dist", "client-only"),
          re.compile(SOLO_JUEGO + r"|[Aa]ttempted to load class net/minecraft/client|(?:NoClassDefFoundError|ClassNotFoundException): net[/.]minecraft[/.]client[/.]|is a client-only mod"),
          lambda m: ("Hay un mod que es solo para el juego, no para servidores", "Un mod solo sirve en el Minecraft de los jugadores (minimapas, shaders, menús) y no deja prender el servidor. "
                     "Quítalo en Contenido.", IR_MODS)),
]
