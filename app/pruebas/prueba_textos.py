"""Vigila que todo lo que lee la persona siga docs/TEXTOS.md: palabras del glosario, tildes, ¿ y ¡, frases cortas.
(Que todo tenga traduccion lo revisan prueba_idiomas.py y prueba_mensajes.py.)

    cd app && python -m unittest pruebas.prueba_textos
    cd app && python pruebas/prueba_textos.py --lista [pantallas|programa]     los textos que faltan por arreglar, con su archivo

Si un texto cae por error (un comando, un nombre propio), agregalo a PERMITIDOS con su motivo.
"""
import os
import re
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import extraer_mensajes  # noqa: E402
import extraer_textos  # noqa: E402

LARGO_MAXIMO = 120
# pantallas donde si se habla de lo tecnico
TECNICAS = {"rendimiento.js", "consola.js"}


def _re(patron):
    return re.compile(patron, re.I)


# ---------------------------------------------------------------- "No se dice" -> que decir
GLOSARIO = (
    (_re(r"\b(inici(ar|a|an|ado|ada|ando|e|arlo|arla)|encend\w+|enciend\w+|deten\w+|deti[ée]n\w*|detuv\w+|parar(lo|la)?|"
         r"parad[oa]|arran(c|qu)\w+|levantar(lo)?)\b"), "se dice prender, apagar o reiniciar"),
    (_re(r"\b(computador(a|as|es)?|equipos?|ordenador(es)?|m[aá]quinas?|dispositivos?)\b"), "se dice PC"),
    (_re(r"\b(copias? de seguridad|backups?)\b"), "se dice respaldo"),
    (_re(r"\b(whitelist|lista de permitidos)\b"), "se dice lista blanca"),
    (_re(r"\b(servers?|servicios?|instancias?)\b"), "se dice servidor"),
    (_re(r"\b(saves?|complementos?)\b"), "se dice mundo o plugin"),
    (_re(r"\b(desconect\w+|loguear\w*|log ?in|jugador(es)? (ya )?conectad\w+|nadie (est[aá] )?conectado|conectados ahora)\b"), "se dice entrar, salir o jugando"),
    (_re(r"\b(ips? p[uú]blicas?|host(name)?s?)\b"), "se dice dirección para entrar"),
    (_re(r"\b(ops?|admins?)\b|\b(?<!permisos de )(?<!permiso de )(?<!como )administrador(es)?\b(?! de tareas)"), "se dice operador"),
    (_re(r"\b(passwords?|tokens?|claves?)\b"), "se dice contraseña o código"),
    (_re(r"\b(port forwarding|nat)\b|\bfirewall\b(?! de windows)"), "explica: abrir el puerto, o Firewall de Windows"),
    (_re(r"^fall(o|ó) |^(fallo|atenci[oó]n)[.:!]?$|\b(error(es)?|excepci[oó]n(es)?|fallid[oa]s?)\b"), 'se dice "No se pudo..." y que hacer'),
    (_re(r"\b(por favor|simplemente|f[aá]cilmente|de forma|correctamente|exitosamente|con [eé]xito)\b"), "relleno: quitalo"),
)
JERGA = _re(r"\b(tps|ticks?|lag|rcon|swap|pid|xmx|xms|kernel|crash|(?<!fabric )(?<!quilt )loader)\b")
# en modo simple no sale ninguna (prueba_interfaz.py la busca en cada pantalla). "IP" y "RAM" no estan: quien juega Minecraft las dice
TECNICAS_SIMPLE = _re(r"\b(tps|ticks?|lag|rcon|swap|pid|pss|xmx|xms|jvm|kernel|crash|loader|chunks?|spawn|cpu|ssh|dhcp|nat|upnp|tcp|udp|tls|uuid|sha-?\d*|"
                      r"scripts?|root|sudo|systemd|daemon|firewall(?! de windows)|proxy|socket|token|api|log|server\.properties)\b")


def palabras_tecnicas(texto):
    """Las lineas de `texto` que dicen algo tecnico."""
    return sorted({linea.strip()[:120] for linea in texto.splitlines() if TECNICAS_SIMPLE.search(linea)})


# nombres propios, comandos y archivos: no cuentan como palabras fuera del glosario
NO_SON_PALABRAS = re.compile(
    r"[\w./~-]*\w\.(properties|json|jar|zip|sh|py|txt|log|gg)\b|minecraft-server[\w-]*|\[Server\]|--\w[\w-]*|https?://\S+|"
    r"Restore on AC Power Loss = Power On|\bServidor dormido\b", re.I)

# ---------------------------------------------------------------- tildes
SIN_TILDE = (
    # terminaciones y raices que siempre la llevan
    r"\w+[cs]ion", r"(contrasen|montan|manan|tamano|danad|dano|senal|pestan|companer|ensen|pequen|espanol|duen|anad|enganad)\w*", r"(ningun|algun|segun|comun)",
    r"\w+(ologia|afia)", r"\w{2,}(ar|er|ir|dr)ia(n|s|mos)?",
    # futuro: activara, podras, saldran
    r"\w{2,}(ar|er|ir)(a|as|an)", r"(podr|tendr|pondr|saldr|vendr|habr|har|querr|sabr|valdr)(a|an|as)", r"(pregunt|avis|empez)are",
    # la orden con "lo" pegado: agregalo, revisalo
    r"(peg|agreg|guard|repit|busc|instal|quit|abr|descarg|acept|mir|borr|prend|apag|actualiz|revis|copi|dej|emparej|olvid|conect|aplic|desactiv|activ|"
    r"escrib|compart|cre|ejecut|marc|elig|toc|pid|cambi|reinici|cierr|anot|prueb|apunt|llev|manej|restaur)[aei](lo|la|los|las|le|les|me)",
    # palabras sueltas
    r"(codigo|numero|pagina|ultim[oa]|dia|proxim[oa]|rapid[oa]|maxim[oa]|minim[oa]|basic[oa]|automatic[oa]|unic[oa]|tecnic[oa]|mecanica|"
    r"grafic[oa]|estadistica|valid[oa]|invalid[oa]|vaci[oa]|oceanic[oa]|pacific[oa]|camara|area|util|movil|limite|nucleo|periodo|"
    r"trafico|metodo|practic[oa]|especific[oa]|electric[oa]|historic[oa]|musica|logic[oa]|fisic[oa]|bateria)s?",
    r"(facil|dificil|inutil|debil)(es)?", r"(asi|aqui|alli|alla|ahi|mas|tambien|ademas|todavia|despues|detras|atras|quiza|quizas|jamas|demas|traves|"
    r"tunel|boton|ingles|raton|razon|jardin|adios|arbol|lapiz|cesped|energia|guia|estan|esten|sera|seras|seran|dara|daran|leera|veras|vera|veran|ira|iran)",
    # pasado: el servidor contesto, volvio
    r"(contesto|respondio|vencio|volvio|prendio|salio|llego|dejo|murio|funciono|encontro|encontre|aparecio|perdio|devolvio|rompio|eligio|escribio|"
    r"empezo|abrio|pidio|siguio|sirvio|lei|cayo|leyo|detecto|tardo|fallo (?=la\b|el\b))",
)
# caen en las reglas de arriba pero estan bien escritas
SIN_TILDE_BIEN = set("""
    cara para rara clara primera era fuera cualquiera quiera espera mira tira gira manera madera cartera carrera barrera compara prepara separa
    entera dispara repara declara tijera retira prefiera requiera adquiera pantera esfera pera cera frontera escalera bandera nevera caldera verdadera
    caras raras claras primeras eran fueran cualquieras esperas miras maneras enteras paras preparas comparas esperan miran preparan comparan separan quieran quieras quieres
    minera cámara cámaras afuera
    diaria diarias varia varias necesaria necesarias memoria historia seria serias materia materias feria bacteria obligatoria victoria secundaria primaria
    """.split())
FRASES_SIN_TILDE = tuple((re.compile(p), bien) for p, bien in (
    (r"\b[Ee]sta (?!entrada|salida|partida|medida|jugada|llamada)(\w+(ad|id)[oa]s?|\w+ndo|list[oa]|en|al|por|muy|bien|mal|vac[ií][oa]|abiert[oa]|cerca|"
     r"activ[oa]|dentro|fuera|lejos|sol[oa]|llen[oa]|escrit[oa])\b", "está"),
    (r"\b([Nn]o|[Yy]a|[Tt]odav[ií]a|qui[eé]n|d[oó]nde) estas?\b(?! (PC|vez|versi))", "está"),
    (r"\b([Nn]o|[Yy]a|[Cc]uando|[Qq]ue|[Ss]i) este \w+(ad|id)[oa]\b|\beste (activo|vac[ií]o|list[oa])\b", "esté"),
    (r"\b(sin|en|a|con|de|para|por) el(?=[.,;:?!)]|$)|\ba el\b", "él"),
    (r"\w tu(?=[.,;:?!)]|$)", "tú"),
    (r"^Si([.,!]|$)|[\"“¿¡]Si[\"”.,!]", "sí"),
    (r"¿(Que|Como|Cual|Cuales|Cuando|Donde|Quien|Quienes|Cuant[oa]s?|A que|De que|Por que|En que|Con que)\b", "la pregunta lleva tilde"),
    (r"\b[Qq]ue paso\b|\b[Qq]ue tan\b|^Que (tipo|versi[oó]n)", "qué"),
    (r"\b([Dd]ice|[Ss]abes?|[Ss]aber|[Vv]er|[Mm]ostrar|[Rr]evisa|[Pp]regunto|[Mm]ira) (que(?= (pas|hac))|como|donde|cual|cuando|cuant[oa]s?|quien)\b", "qué, cómo, dónde... con tilde"),
    (r"^(Cuant[oa]s?|Cual|Donde)\b|^Como [a-zñ]+(ar|er|ir)\b|\b[Cc]ada cuanto\b|^Quien (puede|tiene)\b", "la pregunta lleva tilde"),
    (r"\b[Ss]e (?!lo\b|solo\b|como\b|todo\b|poco\b|nuevo\b|cuando\b|cuanto\b|uno\b|mismo\b|pudo\b|puso\b|dijo\b|quiso\b|vino\b|\w*(hizo|tuvo|dujo|trajo)\b)[a-z]+[^aeiou\s]i?o\b", "pasado con tilde: se cerró"),
    (r"\b[Aa]un\b(?! (as[ií]|cuando))", "aún"),
    (r"\b[Pp]or que\b(?=[.?)]|$)", "por qué"),
))
_SIN_TILDE = re.compile(r"\b(" + "|".join(SIN_TILDE) + r")\b", re.I)

# ---------------------------------------------------------------- mayusculas, botones
SIGLAS = set("""WAV OGG PC IP QR PIN RAM CPU GB MB KB TB PVP EULA USB LAN BIOS SHA URL PNG HTTPS HTTP SSH SFTP UUID TPS RCON PID PSS TLS
    DHCP AC UDP TCP DNS UTC II III IV""".split())
FRASES_GENERICAS = {"aceptar", "ok", "si, continuar", "sí, continuar", "continuar", "confirmar", "hecho", "atención", "error", "aviso", "¿seguro?", "¿estás seguro?",
                    "trabajando...", "trabajando…", "procesando...", "espera...", "operación fallida"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")

# textos que rompen una regla a proposito: {texto: motivo}
PERMITIDOS = {
    "salio": "es un dato que manda novamc.py; la pantalla muestra \"salió\"",
    "detenido": "es el estado de un proceso, en Rendimiento",
    "Escribe RESTAURAR para confirmar": "es la palabra que hay que escribir, en mayusculas",
    "Casi siempre es porque cambió la IP de la PC. En Archivos abre server.properties y deja vacío server-ip. Después prende el servidor.": "asi se llama esa linea en el archivo",
    "Llama a tu compañía y pide una \"IP pública\". Algunas la dan gratis y otras la cobran.": "asi lo tiene que pedir para que le entiendan",
    "Hola. Quiero abrir un servidor de juegos en mi casa, pero mi conexión comparte la dirección con otras casas (CGNAT). ¿Me pueden dar una dirección IP pública? ¿Cuánto cuesta?":
        "se lo manda a su compania de internet, que lo llama asi",
    "La consola (RCON) está apagada. Pon enable-rcon=true en server.properties y reinicia.": "hay que escribir esa linea tal cual",
}


def _es_comando(texto):
    """"gamerule keepInventory {valor}", "tellraw @a": van a la consola de Minecraft, no a la persona."""
    return bool(re.match(r"^[a-z]\w* .*[{@\[]|^[a-z]+/[a-z]", texto)) or bool(re.fullmatch(r"\{\w+\}", texto))


# lo que alguien podria escribir en el buscador: no se lee en pantalla ("whitelist, solo mis amigos")
BUSCABLES = re.compile(r"[^A-Z.¿?¡!]+(, [^A-Z.¿?¡!]+)*")


def problemas(texto, archivo="", etiqueta=False):
    """Lo que `texto` tiene mal segun docs/TEXTOS.md (lista vacia = bien)."""
    if texto in PERMITIDOS or _es_comando(texto) or (archivo == "buscador.js" and BUSCABLES.fullmatch(texto)):
        return []
    limpio = NO_SON_PALABRAS.sub(" ", texto)
    malos = []
    for patron, consejo in GLOSARIO:
        m = patron.search(limpio)
        if m:
            malos.append(f'"{m.group(0).strip()}": {consejo}')
    m = JERGA.search(re.sub(r"(?<=\w )\(\w+\)", "", limpio))          # "la consola (RCON)": ya esta explicada
    if m and archivo not in TECNICAS:
        malos.append(f'"{m.group(0)}": palabra tecnica')
    for m in _SIN_TILDE.finditer(limpio):
        if m.group(0).lower() not in SIN_TILDE_BIEN:
            malos.append(f'"{m.group(0)}": falta la tilde o la ñ')
    for patron, bien in FRASES_SIN_TILDE:
        m = patron.search(limpio)
        if m:
            malos.append(f'"{m.group(0).strip()}": {bien}')
    for cierre, abre in (("?", "¿"), ("!", "¡")):
        if re.search(r"(?<=[\w\"”)…])" + re.escape(cierre) + r"(?=[\s.,)\"”]|$)", texto) and abre not in texto:
            malos.append(f"falta {abre}")
    for frase in re.split(r"(?<=[.!?])\s+", texto):
        if len(frase) > LARGO_MAXIMO:
            malos.append(f"frase de {len(frase)} letras: parte en dos o quita palabras")
    for m in re.finditer(r"\b[A-ZÁÉÍÓÚÑ]{2,}\b", limpio):
        if m.group(0) not in SIGLAS:
            malos.append(f'"{m.group(0)}": sin gritar, en minusculas')
    if texto.lower() in FRASES_GENERICAS:
        malos.append("frase generica: di que hace o que pasa")
    if EMOJI.search(texto):
        malos.append("sin emojis")
    if etiqueta and re.search(r"[^.]\.$", texto):
        malos.append("un boton o titulo va sin punto final")
    return malos


def _revisar(textos):
    """[(archivo, linea, texto, etiqueta)] -> "archivo:linea  texto  -> problemas", una vez por archivo y texto."""
    vistos, malos = set(), []
    for archivo, linea, texto, etiqueta in textos:
        p = problemas(" ".join(texto.split()), archivo, etiqueta)
        if p and (archivo, texto) not in vistos:
            vistos.add((archivo, texto))
            malos.append(f"{archivo}{':%d' % linea if linea else ''}  {texto}\n      -> " + "; ".join(p))
    return malos


def malos_de_pantallas():
    return _revisar([(a, 0, t, False) for a, t in extraer_textos.textos_por_archivo()] + [(a, 0, t, True) for a, t in extraer_textos.etiquetas()])


def malos_del_programa():
    return _revisar([(a, n, t, False) for a, n, t in extraer_mensajes.mensajes()]
                    + [("en-servidor.js", 0, t, False) for t in extraer_textos.claves_de("en-servidor.js")])


class PruebaReglas(unittest.TestCase):
    """Las reglas notan lo que esta mal y dejan pasar lo que esta bien."""

    def test_notan_lo_que_esta_mal(self):
        for texto in ("Iniciar servidor", "El servidor se detuvo.", "Esta computadora", "Otro equipo", "Copia de seguridad", "Apagar la whitelist", "Reinicia el server",
                      "Los jugadores conectados saldrán.", "Es admin", "La clave no sirve", "Hay lag", "Contrasena nueva", "La version nueva", "Todavia no",
                      "Se guardara solo.", "Podras entrar", "Agregalo a la lista", "¿Que versión quieres?", "¿Cual quieres?", "Quieres seguir?", "Listo!",
                      "El servidor esta apagado.", "No esta aquí.", "Se cerro solo.", "Lo haces tu.", "Si, borrar", "Ver que paso", "El mundo NO se borra.",
                      "Sí, continuar", "Error al guardar", "Por favor espera.", "Trabajando...", "Listo \U0001F389", "Se pone lento y " + "largo " * 20,
                      "Memoria swap", "Cambiar el loader"):
            self.assertTrue(problemas(texto), texto)
        self.assertTrue(problemas("Guardar.", etiqueta=True))

    def test_dejan_pasar_lo_que_esta_bien(self):
        for texto in ("Prender el servidor", "Inicio", "Esta PC", "¿Qué versión quieres?", "Listo.", "Para jugar con mods, Fabric o Forge.", "Primera vez en esta PC",
                      "El mundo se guarda solo.", "Como Paper, con más opciones", "Quien rechace el paquete no podrá entrar.", "Espera 1 o 2 minutos.", "Fabric Loader",
                      "gamerule keepInventory {valor}", "Sale como [Server] en el chat.", "Está en server.properties", "Se instala solo.", "En esta entrada no hay nada",
                      "La carpeta pasa a minecraft-server-anterior", "Firewall de Windows", "Sí", "¡Es el único respaldo que tienes!", "Si nadie juega, se apaga.",
                      "Windows pide permiso de administrador.", "Cambia el final a ?dl=1.", "¿Borrar \"casa\"?", "Al reiniciar se aplica.", "Horas diarias"):
            self.assertEqual(problemas(texto), [], texto)
        self.assertEqual(problemas("Memoria swap", "rendimiento.js"), [])
        self.assertEqual(problemas("La consola (RCON) está apagada."), [])

    def test_hay_que_revisar(self):
        self.assertGreater(len(extraer_textos.etiquetas()), 100)
        self.assertGreater(len(extraer_mensajes.mensajes()), 200)
        self.assertGreater(len(extraer_textos.claves_de("en-servidor.js")), 400)


class PruebaTextos(unittest.TestCase):
    maxDiff = None

    def test_pantallas(self):
        malos = malos_de_pantallas()
        self.assertFalse(malos, f"{len(malos)} textos no siguen docs/TEXTOS.md:\n" + "\n".join(malos))

    def test_mensajes_del_programa(self):
        malos = malos_del_programa()
        self.assertFalse(malos, f"{len(malos)} mensajes no siguen docs/TEXTOS.md:\n" + "\n".join(malos))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--lista"]:
        sys.stdout.reconfigure(encoding="utf-8")
        cuales = sys.argv[2:] or ["pantallas", "programa"]
        lista = (malos_de_pantallas() if "pantallas" in cuales else []) + (malos_del_programa() if "programa" in cuales else [])
        print("\n".join(lista) + f"\n# {len(lista)} textos por arreglar")
        sys.exit(1 if lista else 0)
    unittest.main()
