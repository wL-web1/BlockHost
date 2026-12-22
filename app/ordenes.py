"""Ordenes al servidor de Minecraft: consola, lista blanca, avisos y esperar a que prenda."""
import json
import os
import re
import shlex
import time

import perfil
import progreso
from nucleo import CONFIG, NOMBRE_OK, REMOTO, anotar
from sesiones import SESION, _winsrv


def _ints(lista, minimo=2):
    if not isinstance(lista, list) or not 0 < len(lista) <= 50:
        raise ValueError("Elige entre 1 y 50 programas de la lista.")
    res = []
    for x in lista:
        if not isinstance(x, int) or x < minimo:
            raise ValueError("Ese programa no se puede tocar. Elige otro de la lista.")
        res.append(x)
    return res


def _texto(v, maximo):
    if not isinstance(v, str) or not v.strip() or len(v) > maximo or "\n" in v or "\r" in v:
        raise ValueError("Escribe un texto corto, en una sola línea.")
    return v.strip()


RCON_APAGADO = "El servidor está apagado o dormido. Préndelo y prueba otra vez."


def _error_rcon(texto):
    """Traduce el error de la consola (RCON) a algo que se entienda; nunca devuelve vacio.

    Acepta tambien los textos de antes, por si la PC del servidor aun tiene los programas viejos."""
    t = (texto or "").strip()
    if re.search(r"Connection refused|ConnectionRefused|timed out|TimeoutError|No route|cerr[oó] la conexi[oó]n|conexi[oó]n cerrada", t, re.I):
        return RCON_APAGADO
    if re.search(r"contrase[nñ]a (RCON|de la consola) incorrecta", t):
        return "La contraseña de la consola no coincide. Reinicia el servidor y prueba otra vez."
    if re.search(r"RCON no est[aá] activado|consola \(RCON\) está apagada", t):
        return "La consola (RCON) está apagada. Pon enable-rcon=true en server.properties y reinicia."
    ultima = t.splitlines()[-1] if t else ""
    return ("La consola del servidor no pudo hacerlo: " + ultima[-250:]) if ultima else "La consola del servidor no contestó. Prueba otra vez."


def _rcon(cmd):
    if SESION.modo == "windows":
        try:
            return (_winsrv()._rcon(cmd) or "").strip()
        except Exception as e:
            raise RuntimeError(_error_rcon(f"{type(e).__name__}: {e}")) from e
    codigo, out, err = SESION.ejecutar(f"{REMOTO} --rcon {shlex.quote(cmd)}")
    if codigo:
        raise RuntimeError(_error_rcon(err or out))
    return out.strip()


def _lista_blanca_activa(activa):
    """Prende/apaga la lista blanca. Con el servidor prendido va por la consola; ademas se escribe en
    server.properties, asi vale aunque este apagado o dormido (lo lee al prender)."""
    valor = "true" if activa else "false"
    try:
        _rcon("whitelist on" if activa else "whitelist off")
        fallo = None
    except Exception as e:
        fallo = str(e) or RCON_APAGADO
    if SESION.modo == "windows":
        ruta = os.path.join(_winsrv().DIR, "server.properties")
        # surrogateescape: un motd con acentos en latin-1 no rompe la lectura; los bytes vuelven tal cual
        with open(ruta, encoding="utf-8", errors="surrogateescape", newline="") as f:
            texto = f.read()
        nuevo, n = re.subn(r"(?m)^white-list=[^\r\n]*", f"white-list={valor}", texto)
        if not n:
            fin = "\r\n" if "\r\n" in texto else "\n"
            nuevo = texto + ("" if not texto or texto.endswith("\n") else fin) + f"white-list={valor}{fin}"
        temporal = ruta + ".blockhost-tmp"
        with open(temporal, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(nuevo)
            f.flush()
            os.fsync(f.fileno())              # si se va la luz justo despues, no queda vacio
        os.replace(temporal, ruta)
    else:
        codigo, out, err = SESION.ejecutar(
            f"cd {SESION.sh(SESION.en_servidor())} && if grep -q '^white-list=' server.properties; "
            f"then sed -i 's/^white-list=.*/white-list={valor}/' server.properties; "
            f"else printf '\\nwhite-list={valor}\\n' >> server.properties; fi")
        if codigo:
            raise RuntimeError("No se pudo guardar el cambio: " + ((err or out).strip()[-200:] or "no dijo por qué"))
    estado = "prendida" if activa else "apagada"
    if fallo is None:
        return f"Lista blanca {estado}."
    if fallo == RCON_APAGADO:
        return f"Lista blanca {estado}. Se aplica al prender el servidor."
    # prendido pero la consola fallo (contrasena, RCON apagado...): quedo guardado, pero Minecraft no lo sabe todavia
    return f"Lista blanca {estado}, pero falta reiniciar el servidor para que se note. ({fallo})"


ESPERA_CONSOLA_S, INTENTOS_CONSOLA = 1, 8        # Floodgate pregunta por la cuenta a internet y agrega el nombre un momento despues


def _agregar_de_consola(nombre):
    """Una cuenta de Xbox que nunca ha entrado: Minecraft no la conoce, Floodgate si."""
    if re.search(r"Unknown or incomplete|Unknown command", _rcon(f"fwhitelist add {nombre[1:]}"), re.I):
        return 1, "Este servidor no deja entrar desde consola ni celular. Actívalo en Jugadores, Invitar amigos."
    for _ in range(INTENTOS_CONSOLA):
        time.sleep(ESPERA_CONSOLA_S)
        if nombre.lower() in re.split(r"[\s,:]+", _rcon("whitelist list").lower()):
            return 0, f"Agregaste a {nombre} a la lista blanca."
    return 1, (f"No se encontró la cuenta de Xbox de {nombre[1:]}. Revisa cómo se escribe. "
               "Si su nombre lleva espacios, apaga la lista, que entre una vez y agrégalo.")


def _lista_agregar(nombre):
    """whitelist add; Minecraft contesta sin error aunque el jugador no exista, asi que se revisa la respuesta."""
    r = _rcon(f"whitelist add {nombre}")
    if re.search(r"does not exist|Unknown player|No player was found|Incorrect argument", r, re.I):
        if nombre.startswith("."):
            return _agregar_de_consola(nombre)
        return 1, (f"Minecraft no encontró la cuenta '{nombre}'. Revisa cómo se escribe. "
                   "Si juega en consola o celular, activa su interruptor al agregarlo.")
    return 0, r


def _lista_quitar(nombre):
    """Quita editando el archivo: 'whitelist remove' falla si Minecraft ya no encuentra al jugador."""
    _gm("lista-quitar", nombre)
    try:
        _rcon("whitelist reload")
    except Exception:
        pass            # servidor apagado o dormido: lo lee al prender


def _num(v, minimo, maximo):
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not minimo <= v <= maximo:
        raise ValueError("Esa coordenada está demasiado lejos. Prueba con otra.")
    return v


def _jugador(v):
    if not (isinstance(v, str) and NOMBRE_OK.match(v)):
        raise ValueError("Ese nombre de jugador no es válido. Revisa cómo se escribe.")
    return v


# cada cuanto se mira si ya prendio y cuanto se espera tras avisar a los jugadores (las pruebas los bajan)
PASO_ARRANQUE_WIN_S, PASO_ARRANQUE_S, AVISO_S = 4, 8, 10


# Minecraft abre el puerto ANTES de cargar el mundo y puede caerse ahi: hasta que escribe "Done (" no esta prendido.
# Si el puerto lleva este rato abierto sin esa linea (un registro cambiado a mano), se da por bueno.
PUERTO_SIN_DONE_S = 150


def _mirar_arranque_windows():
    """-> (se cayo, puerto abierto, ya escribio Done)"""
    w = _winsrv()
    if not w.proceso():
        return True, False, False
    progreso.paso("prender", w.cuanto_carga())
    return False, w.puerto_abierto(), w.termino_de_prender()


def _mirar_arranque_linux():
    srv = SESION.sh(SESION.en_servidor())
    _, out, _ = SESION.ejecutar(f"systemctl show {SESION.servicio} -p ActiveState -p SubState --value; "
                                f"p=$(sed -n 's/^server-port=//p' {srv}/server.properties 2>/dev/null | tr -dc 0-9); "
                                f"ss -ltn \"sport = :${{p:-{perfil.PUERTO}}}\" | grep -c LISTEN; "
                                f"grep -c 'Done (' {srv}/logs/latest.log 2>/dev/null || echo 0; "
                                f"grep -o 'Preparing spawn area: [0-9]*%' {srv}/logs/latest.log 2>/dev/null | tail -n 1")
    carga = re.search(r"spawn area: (\d+)%", out)          # lo dice Minecraft al preparar el mundo
    progreso.paso("prender", carga and int(carga.group(1)))
    r = [*out.split(), "", "", "", ""]
    return r[0] in ("failed", "inactive") or r[1] == "auto-restart", r[2] not in ("", "0"), r[3] not in ("", "0")


def de_servicio():
    """Lo que se agrega a una orden de root para que sea de este servidor. Nada si es el primero."""
    return [] if SESION.servicio == perfil.SERVICIO else [SESION.servicio]


def puerto_servidor():
    """El puerto para entrar al servidor elegido. Si no se puede leer, el de siempre."""
    if SESION.modo == "windows":
        return _winsrv()._puerto_juego()
    if SESION._pw is None or SESION.modo == "agente":
        return perfil.PUERTO
    try:
        _, out, _ = SESION.ejecutar(f"sed -n 's/^server-port=//p' {SESION.sh(SESION.en_servidor('server.properties'))} 2>/dev/null", timeout=10)
    except Exception as e:
        anotar(f"puerto del servidor: {type(e).__name__}")
        return perfil.PUERTO
    return perfil.puerto({"server-port": out.strip()})


def servidor_arranca(espera=420):
    """Espera a que Minecraft termine de prender (la PC del servidor tarda 1-3 min). False en cuanto se cae."""
    windows = SESION.modo == "windows"
    limite, abierto_desde = time.time() + espera, None
    while time.time() < limite:
        time.sleep(PASO_ARRANQUE_WIN_S if windows else PASO_ARRANQUE_S)
        caido, puerto, done = _mirar_arranque_windows() if windows else _mirar_arranque_linux()
        if caido:
            return False
        abierto_desde = (abierto_desde or time.time()) if puerto else None
        if puerto and (done or time.time() - abierto_desde > PUERTO_SIN_DONE_S):
            return True
    return False


def _gm(*args, timeout=120):
    return _json_de("mundos_mods.py", *args, timeout=timeout)


def _json_de(programa, *args, timeout=120, entrada=None):
    """Corre un programa de minipc/ que contesta {"ok": ...} en su ultima linea."""
    codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/{programa} " + " ".join(shlex.quote(str(a)) for a in args), timeout=timeout,
                                       **({} if entrada is None else {"entrada": entrada}))
    try:
        r = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError((err or out or f"No se pudo hacer (código {codigo}).").strip()[-300:])
    if not r.get("ok"):
        raise RuntimeError(r.get("error") or "No se pudo hacer. Prueba otra vez.")
    return r


def _avisar(texto):
    """Avisa a los jugadores conectados antes de reiniciar (si el servidor no responde, sigue igual)."""
    try:
        _rcon("tellraw @a " + json.dumps({"text": f"[{CONFIG.get('nombre_mensajes') or 'Servidor'}] {texto}", "color": "gold"}))
        time.sleep(AVISO_S)
    except Exception:
        pass


def _mc_windows(accion):
    w = _winsrv()
    if accion in ("stop", "restart"):
        if not w.detener():
            raise RuntimeError("No se pudo apagar el servidor. Prueba otra vez.")
    if accion in ("start", "restart"):
        w.quitar_freno()
        w.prender()


TIMEOUT_SERVICIO_S = 240            # systemd le da 90 s a Minecraft para guardar el mundo antes de cerrarlo


def _mc(accion_systemd):
    if SESION.modo == "windows":
        return _mc_windows(accion_systemd)
    servicio = SESION.servicio
    previo = f"systemctl reset-failed {servicio} 2>/dev/null; " if accion_systemd in ("start", "restart") else ""
    codigo, out, err = SESION.root(f"sh -c '{previo}systemctl {accion_systemd} {servicio}'", timeout=TIMEOUT_SERVICIO_S)
    if codigo:
        verbo = {"start": "prender", "stop": "apagar"}.get(accion_systemd, "reiniciar")
        raise RuntimeError(f"No se pudo {verbo} el servidor: " + (out + err).strip()[-200:])


def _errores_log():
    """Lineas que explican por que el servidor no prendio (del log de Minecraft y del registro del sistema)."""
    try:
        lineas = _gm("errores")["lineas"]
    except Exception:
        lineas = []
    try:
        _, out, _ = SESION.root(f"journalctl -u {SESION.servicio} -n 150 --no-pager -o cat")
        claves = re.compile(r"(Incompatible|requires|missing|wrong version|potential solution|Install |Replace |Remove |"
                            r"Mod resolution failed|Caused by|FATAL)", re.I)
        for l in out.splitlines():
            l = l.strip()[:300]
            if claves.search(l) and not l.startswith("at ") and l not in lineas:
                lineas.append(l)
    except Exception:
        pass
    return lineas[-25:]


def _texto_errores(lineas):
    return ("\n\nLo que dijo el servidor:\n" + "\n".join(lineas[-12:])) if lineas else ""
