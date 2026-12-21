"""Ordenes al servidor de Minecraft: consola, lista blanca, avisos y esperar a que prenda."""
import json
import os
import re
import shlex
import time

from nucleo import CONFIG, GM, NOMBRE_OK, REMOTO
from sesiones import SESION, _winsrv


def _ints(lista, minimo=2):
    if not isinstance(lista, list) or not 0 < len(lista) <= 50:
        raise ValueError("Lista de procesos no valida")
    res = []
    for x in lista:
        if not isinstance(x, int) or x < minimo:
            raise ValueError("PID no valido")
        res.append(x)
    return res


def _texto(v, maximo):
    if not isinstance(v, str) or not v.strip() or len(v) > maximo or "\n" in v or "\r" in v:
        raise ValueError("Texto no valido")
    return v.strip()


RCON_APAGADO = "El servidor esta apagado o dormido: prendelo y vuelve a intentar."


def _error_rcon(texto):
    """Traduce el error de la consola (RCON) a algo que se entienda; nunca devuelve vacio."""
    t = (texto or "").strip()
    if re.search(r"Connection refused|ConnectionRefused|timed out|TimeoutError|No route|cerro la conexion|conexion cerrada", t, re.I):
        return RCON_APAGADO
    if "contrasena RCON incorrecta" in t:
        return "La contrasena de la consola (RCON) no coincide. Reinicia el servidor e intenta otra vez."
    if "RCON no esta activado" in t:
        return "La consola (RCON) esta apagada en server.properties (enable-rcon=true la prende)."
    ultima = t.splitlines()[-1] if t else ""
    return ("La consola del servidor dio un error: " + ultima[-250:]) if ultima else "La consola del servidor no contesto."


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
        os.replace(temporal, ruta)
    else:
        codigo, out, err = SESION.ejecutar(
            "cd ~/minecraft-server && if grep -q '^white-list=' server.properties; "
            f"then sed -i 's/^white-list=.*/white-list={valor}/' server.properties; "
            f"else printf '\\nwhite-list={valor}\\n' >> server.properties; fi")
        if codigo:
            raise RuntimeError("No se pudo guardar el cambio en server.properties: " + ((err or out).strip()[-200:] or "sin detalle"))
    estado = "prendida" if activa else "apagada"
    if fallo is None:
        return f"Lista blanca {estado}."
    if fallo == RCON_APAGADO:
        return f"Lista blanca {estado}. El servidor esta apagado o dormido: se aplica al prender."
    # prendido pero la consola fallo (contrasena, RCON apagado...): quedo guardado, pero Minecraft no lo sabe todavia
    return f"Lista blanca {estado} en la configuracion, pero la consola no respondio ({fallo}) Se aplica al reiniciar el servidor."


def _lista_agregar(nombre):
    """whitelist add; Minecraft contesta sin error aunque el jugador no exista, asi que se revisa la respuesta."""
    r = _rcon(f"whitelist add {nombre}")
    if re.search(r"does not exist|Unknown player|No player was found|Incorrect argument", r, re.I):
        return 1, (f"Minecraft no encontro la cuenta '{nombre}'. Revisa el nombre exacto; si es de Bedrock, "
                   "ponle un punto antes (ej. .Steve123) y que entre una vez con la lista apagada.")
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
        raise ValueError("Numero fuera de rango")
    return v


def _jugador(v):
    if not (isinstance(v, str) and NOMBRE_OK.match(v)):
        raise ValueError("Jugador no valido")
    return v


# cada cuanto se mira si ya prendio y cuanto se espera tras avisar a los jugadores (las pruebas los bajan)
PASO_ARRANQUE_WIN_S, PASO_ARRANQUE_S, AVISO_S = 4, 8, 10


def servidor_arranca(espera=420):
    """Espera a que Minecraft abra su puerto despues de reiniciar (la PC del servidor tarda 1-3 min).
    Devuelve False en cuanto systemd ve que el servidor se cayo."""
    limite = time.time() + espera
    if SESION.modo == "windows":
        w = _winsrv()
        while time.time() < limite:
            time.sleep(PASO_ARRANQUE_WIN_S)
            if not w.proceso():
                return False
            if w.puerto_abierto():
                return True
        return False
    while time.time() < limite:
        time.sleep(PASO_ARRANQUE_S)
        _, out, _ = SESION.ejecutar("systemctl show minecraft -p ActiveState -p SubState --value; "
                                    "p=$(sed -n 's/^server-port=//p' ~/minecraft-server/server.properties 2>/dev/null | tr -dc 0-9); "
                                    "ss -ltn \"sport = :${p:-25565}\" | grep -c LISTEN")
        lineas = out.split()
        if len(lineas) >= 2 and (lineas[0] in ("failed", "inactive") or lineas[1] == "auto-restart"):
            return False
        if len(lineas) >= 3 and lineas[-1].isdigit() and int(lineas[-1]) > 0:
            return True
    return False


def _gm(*args, timeout=120):
    codigo, out, err = SESION.ejecutar(GM + " " + " ".join(shlex.quote(str(a)) for a in args), timeout=timeout)
    try:
        r = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError((err or out or f"codigo {codigo}").strip()[-300:])
    if not r.get("ok"):
        raise RuntimeError(r.get("error") or "Error")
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
            raise RuntimeError("El servidor no se pudo apagar.")
    if accion in ("start", "restart"):
        w.quitar_freno()
        w.prender()


def _mc(accion_systemd):
    if SESION.modo == "windows":
        return _mc_windows(accion_systemd)
    previo = "systemctl reset-failed minecraft 2>/dev/null; " if accion_systemd in ("start", "restart") else ""
    codigo, out, err = SESION.root(f"sh -c '{previo}systemctl {accion_systemd} minecraft'")
    if codigo:
        raise RuntimeError(f"No se pudo hacer '{accion_systemd}' del servidor: " + (out + err).strip()[-200:])


def _errores_log():
    """Lineas que explican por que el servidor no prendio (del log de Minecraft y del registro del sistema)."""
    try:
        lineas = _gm("errores")["lineas"]
    except Exception:
        lineas = []
    try:
        _, out, _ = SESION.root("journalctl -u minecraft -n 150 --no-pager -o cat")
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
