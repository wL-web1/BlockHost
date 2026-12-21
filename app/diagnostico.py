"""Explica en palabras simples por que el servidor no prende o se cayo."""
import os
import re
import time

from sesiones import SESION, _winsrv


# Cada regla: (id, nivel, expresion, funcion(m) -> (titulo, texto, arreglo o None)).
# arreglo = {"ir": pagina} | {"accion": {...para /api/accion}, "texto": boton, "confirmar": pregunta}
def _java_de_clase(n):
    try:
        return int(float(n)) - 44
    except ValueError:
        return "?"


REGLAS_DIAG = [
    ("java_vieja", "mal", re.compile(r"class file version (\d+(?:\.\d+)?)\)?, this version of the Java Runtime only recognizes class file versions up to (\d+(?:\.\d+)?)"),
     lambda m: ("Java es muy viejo para este servidor",
                f"El servidor necesita Java {_java_de_clase(m.group(1))} y la computadora tiene Java {_java_de_clase(m.group(2))}. "
                f"Instala el nuevo: en la PC del servidor escribe  sudo apt install openjdk-{_java_de_clase(m.group(1))}-jre-headless", None)),
    ("sin_java", "mal", re.compile(r"(java: (?:command )?not found|status=203/EXEC|Failed to locate executable \S*java)"),
     lambda m: ("No se encuentra Java", "La computadora del servidor no tiene Java instalado (o se movio). Sin Java, Minecraft no puede prender. "
                "Instalalo con  sudo apt install openjdk-21-jre-headless  (o la version que pida tu Minecraft).", None)),
    ("eula", "mal", re.compile(r"You need to agree to the EULA"),
     lambda m: ("Falta aceptar la licencia de Minecraft (EULA)", "Mojang pide aceptar su licencia antes de prender un servidor. Leela y, si estas de acuerdo, aceptala.",
                {"accion": {"tipo": "aceptar_eula"}, "texto": "Leer y aceptar",
                 "confirmar": "Al aceptar, confirmas que leiste y aceptas la licencia de Minecraft (EULA) de Mojang: https://aka.ms/MinecraftEULA . El servidor se prendera despues."})),
    ("puerto", "mal", re.compile(r"(FAILED TO BIND TO PORT|Address already in use|java\.net\.BindException)"),
     lambda m: ("El puerto del servidor ya esta ocupado", "Otro programa esta usando el puerto de Minecraft (normalmente 25565). Casi siempre es una copia del servidor que se quedo abierta. "
                "Reiniciar la computadora del servidor lo arregla.", {"ir": "ajustes", "texto": "Ir a Energia"})),
    ("ram_config", "mal", re.compile(r"(Could not reserve enough space for object heap|Invalid (?:maximum|initial) heap size|Initial heap size set to a larger value than the maximum)"),
     lambda m: ("La memoria RAM esta mal configurada", "Le diste al servidor mas RAM de la que la computadora puede darle, o un numero no valido. Bajala un poco en Ajustes > Memoria RAM.",
                {"ir": "ajustes", "texto": "Cambiar la RAM"})),
    ("sin_ram", "mal", re.compile(r"java\.lang\.OutOfMemoryError"),
     lambda m: ("El servidor se quedo sin memoria", "Minecraft uso toda la RAM que tenia. Dale un poco mas en Ajustes > Memoria RAM, baja la distancia de vision o quita mods pesados.",
                {"ir": "ajustes", "texto": "Cambiar la RAM"})),
    ("oom_linux", "mal", re.compile(r"(oom-kill|Out of memory: Killed process|status=9/KILL|code=killed, signal=KILL)"),
     lambda m: ("Linux cerro el servidor por falta de memoria", "La computadora entera se quedo sin RAM y Linux cerro Minecraft a la fuerza. Dale MENOS RAM al servidor "
                "(deja al menos 1 GB libre para el sistema) o cierra otros programas.", {"ir": "ajustes", "texto": "Cambiar la RAM"})),
    ("mod_falta", "mal", re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? requires [^\n]*?of '?([^',\n]+?)'? ?(?:\(([\w\-.]+)\))?, which is missing"),
     lambda m: ("Falta un mod que otro necesita", f"El mod {m.group(1)} necesita {m.group(3).strip()} para funcionar y no esta instalado. "
                f"Buscalo en Contenido e instalalo, o desactiva {m.group(1)}.", {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mod_version", "mal", re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? requires [^\n]*?of (?:'Minecraft'|minecraft)[^\n]*?, but only the wrong version is present"),
     lambda m: ("Un mod es para otra version de Minecraft", f"El mod {m.group(1)} no es para la version de tu servidor. Desactivalo o instala la version correcta desde Contenido.",
                {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mod_conflicto", "mal", re.compile(r"Mod '([^']+)' \(([\w\-.]+)\)[^\n]*? (?:is incompatible with|breaks) [^\n]*?'([^']+)'"),
     lambda m: ("Dos mods no se llevan bien", f"{m.group(1)} no funciona junto con {m.group(3)}. Desactiva uno de los dos en Contenido.", {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mod_cliente", "mal", re.compile(r"(attempted to load class net/minecraft/client|Environment type CLIENT|EnvType\.CLIENT|net/minecraft/client/[\w/$]+|is a client-only mod)"),
     lambda m: ("Hay un mod que es solo para el juego, no para servidores", "Algun mod instalado solo sirve en el Minecraft de los jugadores (por ejemplo minimapas, shaders o menus) y hace que el servidor no prenda. "
                "Quitalo en Contenido.", {"ir": "contenido", "texto": "Ir a Mods"})),
    ("mods_incompatibles", "mal", re.compile(r"(Incompatible mods? found|Mod resolution failed|Mod discovery failed)"),
     lambda m: ("Los mods no son compatibles", "Hay mods que no funcionan juntos o con esta version. Abajo esta lo que dijo el servidor. Desactiva el ultimo mod que instalaste o vuelve a una copia de los mods.",
                {"ir": "contenido", "texto": "Ir a Mods"})),
    ("jar", "mal", re.compile(r"(Unable to access jarfile|Could not find or load main class|Error: Invalid or corrupt jarfile)"),
     lambda m: ("Falta el archivo del servidor", "No se encontro el programa del servidor (el archivo .jar). Pudo borrarse o moverse. Puedes restaurar una copia o crear el servidor de nuevo.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    ("disco", "mal", re.compile(r"No space left on device"),
     lambda m: ("El disco esta lleno", "No queda espacio en el disco de la computadora del servidor y no puede guardar el mundo. Borra respaldos viejos o mundos que ya no uses.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    ("mundo_danado", "mal", re.compile(r"(Failed to load level|Failed to load world data|Exception reading \S*level\.dat|Failed to read level data|Couldn't load world data)"),
     lambda m: ("El mundo parece danado", "El servidor no pudo leer los datos del mundo (puede pasar si la computadora se apago de golpe). Lo mas seguro es restaurar el ultimo respaldo.",
                {"ir": "deshacer", "texto": "Ver respaldos"})),
    ("trabado", "aviso", re.compile(r"(A single server tick took [\d.]+ seconds|The server has stopped responding|Considering it to be crashed)"),
     lambda m: ("El servidor se trabo", "Minecraft dejo de responder por mucho tiempo y se cerro solo. Suele ser un mod con problemas, demasiadas cosas en una zona (granjas, animales) o poca RAM.", None)),
    ("no_lista", "info", re.compile(r"(?:name=|\]: (?:Disconnecting )?)(?!Disconnecting\b)(\w{3,16})(?![\w.@])[^\n]*?You are not white-?listed"),
     lambda m: (f"{m.group(1)} intento entrar y no esta en la lista blanca", f"{m.group(1)} no pudo entrar porque solo pueden jugar los de la lista. Si es tu amigo, agregalo.",
                {"accion": {"tipo": "whitelist", "op": "add", "nombre": m.group(1)}, "texto": f"Dejar entrar a {m.group(1)}"})),
    ("version_distinta", "info", re.compile(r"(\w{3,16}) lost connection: (?:Outdated (client|server)|Incompatible client)[^\n]*"),
     lambda m: (f"{m.group(1)} tiene otra version de Minecraft", f"{m.group(1)} no pudo entrar porque su juego y el servidor tienen versiones distintas. "
                "Debe abrir Minecraft en la misma version que el servidor (se elige en el launcher).", None)),
    ("cuenta", "info", re.compile(r"(\w{3,16})[^\n]*?lost connection: Failed to verify username"),
     lambda m: (f"No se pudo verificar la cuenta de {m.group(1)}", "Los servidores de Microsoft no confirmaron su cuenta. Suele ser temporal: que lo intente en unos minutos y que abra Minecraft con su cuenta oficial.", None)),
]


def _limpiar_registro(texto):
    """Quita datos privados antes de mostrar o copiar un registro para pedir ayuda."""
    texto = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b", "[IP]", texto)
    texto = re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "[UUID]", texto, flags=re.I)
    texto = re.sub(r"(?i)\b(rcon\.password|password|contrasena|token|secret|key)\s*[=:]\s*\S+", r"\1=[oculto]", texto)
    texto = re.sub(r"/home/[^/\s]+", "/home/[usuario]", texto)
    return texto


def explicar_errores(texto, resultado=""):
    """Busca problemas conocidos en el texto del registro y los explica en espanol."""
    problemas, vistos = [], set()
    if resultado == "start-limit-hit":
        problemas.append({"id": "freno", "nivel": "mal", "titulo": "El servidor se cayo varias veces seguidas y se detuvo",
                          "texto": "Para no quedarse prendiendo y cayendo sin parar, se dejo apagado. Abajo esta la causa probable. Cuando la arregles, pulsa Prender."})
        vistos.add("freno")
    for id_, nivel, rx, hacer in REGLAS_DIAG:
        for m in rx.finditer(texto):
            clave = id_ + ":" + (m.group(1) if id_ in ("no_lista", "version_distinta", "cuenta", "mod_falta", "mod_version") and m.groups() else "")
            if clave in vistos:
                continue
            vistos.add(clave)
            titulo, explicacion, arreglo = hacer(m)
            p = {"id": id_, "nivel": nivel, "titulo": titulo, "texto": explicacion, "linea": _limpiar_registro(m.group(0).strip())[:240]}
            if arreglo:
                p["arreglo"] = arreglo
            problemas.append(p)
            if id_ not in ("no_lista", "version_distinta", "cuenta"):
                break      # una vez basta para los errores del servidor
    if any(p["id"] in ("mod_falta", "mod_version", "mod_conflicto", "mod_cliente") for p in problemas):
        problemas = [p for p in problemas if p["id"] != "mods_incompatibles"]      # ya hay una explicacion mas concreta
    lag = len(re.findall(r"Can't keep up!", texto))
    if lag >= 5:
        problemas.append({"id": "lag", "nivel": "aviso", "titulo": "El servidor va lento",
                          "texto": f"Se atraso {lag} veces en el registro actual. Prueba bajar la distancia de vision, darle mas RAM o pregenerar el mundo."})
    orden = {"mal": 0, "aviso": 1, "info": 2}
    problemas.sort(key=lambda p: orden.get(p["nivel"], 3))
    return problemas[:8]


def _diag_windows():
    """Lo mismo que diagnostico() pero leyendo los archivos de esta PC (servidor en Windows)."""
    import glob as _glob
    w = _winsrv()
    e = w.estado()
    def cola(ruta, n):
        try:
            with open(ruta, encoding="utf-8", errors="replace") as f:
                return "\n".join(f.read().splitlines()[-n:])
        except OSError:
            return ""
    log = cola(os.path.join(w.DIR, "logs", "latest.log"), 800)
    consola = cola(w.CONSOLA, 120)       # errores de Java antes de que Minecraft abra su registro
    crash = ""
    reportes = sorted(_glob.glob(os.path.join(w.DIR, "crash-reports", "*.txt")), key=os.path.getmtime)
    if reportes and time.time() - os.path.getmtime(reportes[-1]) < 86400:
        with open(reportes[-1], encoding="utf-8", errors="replace") as f:
            crash = os.path.basename(reportes[-1]) + "\n" + f.read(30000)
    estado = {"activo": "active" if e["activo"] else "failed" if (e["frenado"] or e["caido"]) else "inactive",
              "sub": "running" if e["activo"] else "dead", "resultado": "start-limit-hit" if e["frenado"] else "success",
              "reinicios": e["caidas"]}
    return estado, log, crash, consola


def diagnostico():
    if SESION.modo == "windows":
        est, log, crash, journal = _diag_windows()
        return _armar_diagnostico(est["activo"], est["sub"], est["resultado"], str(est["reinicios"]), log, crash, journal)
    _, out, _ = SESION.ejecutar(
        "systemctl show minecraft -p ActiveState -p SubState -p Result -p NRestarts 2>/dev/null; echo '@@BH@@'; "
        "cd ~/minecraft-server 2>/dev/null && { tail -n 800 logs/latest.log 2>/dev/null; echo '@@BH@@'; "
        "f=$(ls -t crash-reports/*.txt 2>/dev/null | head -n 1); "
        "if [ -n \"$f\" ] && [ $(( $(date +%s) - $(stat -c %Y \"$f\") )) -lt 86400 ]; then basename \"$f\"; head -c 30000 \"$f\"; fi; }", timeout=40)
    partes = (out.split("@@BH@@") + ["", "", ""])[:3]
    est = dict(l.split("=", 1) for l in partes[0].splitlines() if "=" in l)
    activo, sub, resultado, reinicios = (est.get(k, "") for k in ("ActiveState", "SubState", "Result", "NRestarts"))
    log, crash = partes[1], partes[2].strip()
    try:
        _, journal, _ = SESION.root("journalctl -u minecraft -n 120 --no-pager -o cat")
    except Exception:
        journal = ""
    return _armar_diagnostico(activo, sub, resultado, reinicios, log, crash, journal)


def _armar_diagnostico(activo, sub, resultado, reinicios, log, crash, journal):
    crash_nombre = crash.splitlines()[0] if crash else ""
    texto = "\n".join((crash, log, journal))
    problemas = explicar_errores(texto, resultado)
    if crash_nombre and not any(p["nivel"] == "mal" for p in problemas):
        desc = re.search(r"^Description: (.+)$", crash, re.M)
        bloque = re.search(r"Suspected Mods?:([^\n]*(?:\n[ \t]{2,}[^\n]+)*)", crash)
        sosp = [n.strip() for n, _ in re.findall(r"([^\n\t,:]+?) \(([\w\-.]+)\)", bloque.group(1))][:3] if bloque else []
        problemas.insert(0, {"id": "crash", "nivel": "mal", "titulo": "El servidor tuvo un fallo (crash)",
                             "texto": "Minecraft se cerro por un error" + (f": \"{desc.group(1).strip()[:120]}\"." if desc else ".") +
                                      (" Mods sospechosos: " + ", ".join(s.strip() for s in sosp) + "." if sosp else
                                       " Si pasa seguido, desactiva el ultimo mod que instalaste."),
                             "arreglo": {"ir": "contenido", "texto": "Ir a Mods"} if sosp else None})
    # lo que se copia para pedir ayuda: lo importante del crash + el final del registro, sin datos privados
    registro = _limpiar_registro(((crash[:6000] + "\n...\n") if crash else "") + "\n".join(log.splitlines()[-120:]))
    return {"servicio": {"activo": activo, "sub": sub, "resultado": resultado, "reinicios": int(reinicios) if reinicios.isdigit() else 0},
            "problemas": problemas, "crash": crash_nombre, "registro": registro[-15000:]}
