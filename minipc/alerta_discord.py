#!/usr/bin/env python3
"""
BlockHost - aviso por Discord cuando el servidor de Minecraft se cae.

Cuando el servicio de systemd de Minecraft falla (crash, o el freno de reinicios lo deja
apagado) systemd prende blockhost-alerta@UNIDAD.service y este programa manda un mensaje
corto a un webhook de Discord.

Config: /home/USUARIO/BlockHost/alertas.json
  Modo bot (manda el mensaje tu bot de Discord, gana si estan canal_id y bot_env):
    {"canal_id": "123...", "bot_env": "/home/USUARIO/discord-smp-bot/.env", "nombre": "NovaMC"}
  Modo webhook:
    {"discord_webhook": "https://discord.com/api/webhooks/...", "nombre": "NovaMC"}

Uso:
  alerta_discord.py --caida USUARIO UNIDAD     (root, lo llama systemd por OnFailure)
  alerta_discord.py --probar USUARIO           manda un mensaje de prueba (sale 0 o 1)
  alerta_discord.py --instalar USUARIO UNIDAD  (root) instala la alerta para esa unidad
  alerta_discord.py --desinstalar UNIDAD       (root) la quita
  alerta_discord.py --configurar-bot USUARIO CANAL_ID [BOT_ENV]
                                               (como el usuario) escribe alertas.json en modo bot

Solo libreria estandar, Python 3.8+. Nunca imprime la URL del webhook ni el token del bot.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

# ------------------------------------------------------------------ constantes
DIR_LIB = "/usr/local/lib/blockhost"
RUTA_LIB = DIR_LIB + "/alerta_discord.py"
RUTA_PLANTILLA = "/etc/systemd/system/blockhost-alerta@.service"
NOMBRE_DROPIN = "blockhost-alerta.conf"
RUTA_ESTADO = "/run/blockhost-alerta.ultimo"
PYTHON = "/usr/bin/python3"
ESPERA_ENTRE_ALERTAS = 120  # segundos
MAX_LINEAS_ERROR = 8

RE_USUARIO = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
RE_WEBHOOK = re.compile(
    r"^https://(discord\.com|discordapp\.com|ptb\.discord\.com|canary\.discord\.com)"
    r"/api/webhooks/\d+/[\w-]+$")
RE_CANAL = re.compile(r"^\d{15,22}$")
API_DISCORD = "https://discord.com/api/v10"
UA_BOT = "BlockHost (https://github.com/wL-web1/BlockHost, 1.0)"
NOMBRES_TOKEN = ("DISCORD_TOKEN", "TOKEN", "BOT_TOKEN", "DISCORD_BOT_TOKEN")
RE_UNIDAD = re.compile(r"^[A-Za-z0-9_.@-]{1,60}$")
RE_ERROR = re.compile(r"ERROR|Exception|Caused by|FATAL|OutOfMemory")
RE_IPV4 = re.compile(r"\b(\d{1,3})\.(\d{1,3})\.\d{1,3}\.\d{1,3}\b")

MSG_PRUEBA = "Este canal recibirá un aviso si el servidor se cae."
MSG_CAIDA = "Minecraft se cerró solo."
MSG_FRENO = "Se cayó varias veces seguidas y se quedó apagado."
COLOR_CAIDA = 0xE5484D
COLOR_PRUEBA = 0x30A46C
LIMITE_DESCRIPCION = 4096
MAX_LINEAS_EMBED = 3
ANCHO_LINEA = 120


class ErrorAlerta(Exception):
    pass


# ------------------------------------------------------------------ entorno (inyectable)
def _correr(cmd):
    """Corre un comando y devuelve su salida (texto). Nunca lanza excepcion."""
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=20, universal_newlines=True)
        return r.stdout or ""
    except Exception:
        return ""


def _http_post(url, cuerpo, timeout=15, headers=None):
    """POST JSON. Devuelve el codigo HTTP (0 si no hubo conexion)."""
    datos = json.dumps(cuerpo).encode("utf-8")
    cab = {"Content-Type": "application/json", "User-Agent": "BlockHost"}
    cab.update(headers or {})
    req = urllib.request.Request(url, data=datos, method="POST", headers=cab)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


class Entorno:
    """Todo lo que toca el mundo exterior, para poder probarlo en Windows.
    raiz: prefijo para las rutas del sistema ("/" en el servidor, una carpeta temporal en pruebas)."""

    def __init__(self, raiz="/", correr=None, http_post=None, reloj=None, es_root=None,
                 chown=None):
        self.raiz = raiz
        self.correr = correr or _correr
        self.http_post = http_post or _http_post
        self.reloj = reloj or time.time
        self.es_root = es_root if es_root is not None else (
            hasattr(os, "geteuid") and os.geteuid() == 0)
        self.chown = chown if chown is not None else getattr(os, "chown", None)

    def ruta(self, p):
        if self.raiz in ("", "/"):
            return p
        return os.path.join(self.raiz, p.lstrip("/"))


# ------------------------------------------------------------------ validacion
def validar_usuario(usuario):
    if not isinstance(usuario, str) or not RE_USUARIO.match(usuario):
        raise ErrorAlerta("BlockHost no puede usar ese nombre de usuario de Linux.")
    return usuario


def validar_webhook(url):
    if not isinstance(url, str) or not RE_WEBHOOK.match(url):
        raise ErrorAlerta("El webhook de Discord no es válido. Empieza por https://discord.com/api/webhooks/")
    return url


def validar_canal(canal):
    if not isinstance(canal, str) or not RE_CANAL.match(canal):
        raise ErrorAlerta("El canal_id no es válido: son de 15 a 22 números.")
    return canal


def validar_bot_env(usuario, ruta):
    validar_usuario(usuario)
    casa = "/root/" if usuario == "root" else "/home/" + usuario + "/"
    if (not isinstance(ruta, str) or not ruta.startswith(casa) or ".." in ruta.split("/")
            or "\0" in ruta or "\n" in ruta or len(ruta) > 300 or ruta.endswith("/")):
        raise ErrorAlerta("bot_env tiene que ser una ruta completa dentro de " + casa + ", sin '..'.")
    return ruta


def extraer_token(texto):
    """Busca el token del bot en el texto de un .env. Devuelve None si no hay."""
    valores = {}
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        if linea.startswith("export "):
            linea = linea[len("export "):].strip()
        clave, valor = linea.split("=", 1)
        clave = clave.strip()
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1].strip()
        elif " #" in valor:
            valor = valor.split(" #", 1)[0].strip()
        if clave and valor and clave not in valores:
            valores[clave] = valor
    for nombre in NOMBRES_TOKEN:
        if nombre in valores:
            return valores[nombre]
    for clave, valor in valores.items():
        if "TOKEN" in clave.upper():
            return valor
    return None


def leer_token(ruta_env, ent):
    try:
        with open(ent.ruta(ruta_env), encoding="utf-8") as f:
            token = extraer_token(f.read())
    except OSError:
        raise ErrorAlerta("No se pudo leer el archivo .env del bot. Revisa la ruta de bot_env.")
    if not token or any(c in token for c in "\r\n "):
        raise ErrorAlerta("El archivo .env del bot no tiene su contraseña (DISCORD_TOKEN).")
    return token


def normalizar_unidad(unidad):
    """Acepta 'minecraft' o 'minecraft.service' y devuelve 'minecraft'."""
    if not isinstance(unidad, str) or not RE_UNIDAD.match(unidad):
        raise ErrorAlerta("Ese nombre de programa no es válido.")
    if unidad.endswith(".service"):
        unidad = unidad[:-len(".service")]
    if not unidad or not RE_UNIDAD.match(unidad) or unidad in (".", ".."):
        raise ErrorAlerta("Ese nombre de programa no es válido.")
    return unidad


def ruta_config(usuario):
    validar_usuario(usuario)
    casa = "/root" if usuario == "root" else "/home/" + usuario
    return casa + "/BlockHost/alertas.json"


def leer_config(usuario, ent):
    ruta = ent.ruta(ruta_config(usuario))
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
    except FileNotFoundError:
        raise ErrorAlerta("No existe ~/BlockHost/alertas.json de " + usuario + ".")
    except (OSError, ValueError):
        raise ErrorAlerta("No se pudo leer ~/BlockHost/alertas.json. Revisa que no le falten comas ni comillas.")
    if not isinstance(datos, dict):
        raise ErrorAlerta("A alertas.json le faltan las llaves { } del principio y del final.")
    canal = datos.get("canal_id")
    bot_env = datos.get("bot_env")
    if canal and bot_env:
        cfg = {"modo": "bot", "canal_id": validar_canal(str(canal).strip()),
               "bot_env": validar_bot_env(usuario, str(bot_env).strip())}
    elif datos.get("discord_webhook"):
        cfg = {"modo": "webhook",
               "discord_webhook": validar_webhook(str(datos["discord_webhook"]).strip())}
    else:
        raise ErrorAlerta("A alertas.json le falta canal_id y bot_env, o discord_webhook.")
    nombre = datos.get("nombre") or "Minecraft"
    if not isinstance(nombre, str):
        nombre = "Minecraft"
    nombre = re.sub(r"[\r\n`@]", "", nombre).strip()[:40] or "Minecraft"
    cfg["nombre"] = nombre
    return cfg


# ------------------------------------------------------------------ mensaje
def enmascarar_ips(texto):
    return RE_IPV4.sub(lambda m: m.group(1) + "." + m.group(2) + ".x.x", texto)


def lineas_error(salida_journal, maximo=MAX_LINEAS_ERROR):
    lineas = [l.rstrip() for l in salida_journal.splitlines() if RE_ERROR.search(l)]
    return [enmascarar_ips(l).replace("```", "'''") for l in lineas[-maximo:]]


def leer_estado_unidad(salida_show):
    """Interpreta 'systemctl show -p Result -p NRestarts'."""
    estado = {}
    for linea in salida_show.splitlines():
        if "=" in linea:
            k, v = linea.split("=", 1)
            estado[k.strip()] = v.strip()
    return estado


MOTIVOS = {
    "exit-code": "Se cerró por un problema",
    "signal": "Otro programa lo cerró",
    "core-dump": "Se cerró de golpe",
    "timeout": "No contestó a tiempo",
    "start-limit-hit": "Se cayó demasiadas veces seguidas",
    "oom-kill": "Se quedó sin RAM",
}


def traducir_motivo(resultado):
    if not resultado or resultado == "success":
        return "Desconocido"
    return MOTIVOS.get(resultado, resultado[:100])


def marca_tiempo(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def bloque_errores(errores, maximo=MAX_LINEAS_EMBED, ancho=ANCHO_LINEA):
    """Bloque de codigo con las ultimas `maximo` lineas, cada una cortada a `ancho`."""
    lineas = [l if len(l) <= ancho else l[:ancho - 3] + "..." for l in errores[-maximo:]]
    return "```\n" + "\n".join(lineas) + "\n```"


def embed_caida(errores, estado, ahora):
    resultado = estado.get("Result", "")
    freno = resultado == "start-limit-hit"
    linea = "Motivo: " + traducir_motivo(resultado) + " \u00b7 " + (
        "Se quedó apagado" if freno else "Prendiendo otra vez")
    desc = (MSG_FRENO + "\n" + linea) if freno else linea
    if errores:
        desc += "\n" + bloque_errores(errores)
    return {
        "title": "Servidor caído",
        "color": COLOR_CAIDA,
        "description": desc[:LIMITE_DESCRIPCION],
        "timestamp": marca_tiempo(ahora),
    }


def embed_prueba(ahora):
    return {
        "title": "Alertas activadas",
        "color": COLOR_PRUEBA,
        "description": MSG_PRUEBA,
        "timestamp": marca_tiempo(ahora),
    }


# ------------------------------------------------------------------ envio
def puede_enviar(ent):
    try:
        with open(ent.ruta(RUTA_ESTADO), encoding="utf-8") as f:
            ultimo = float(f.read().strip() or 0)
    except (OSError, ValueError):
        return True
    ahora = ent.reloj()
    return not (0 <= ahora - ultimo < ESPERA_ENTRE_ALERTAS)


def marcar_envio(ent):
    try:
        ruta = ent.ruta(RUTA_ESTADO)
        d = os.path.dirname(ruta)
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(str(ent.reloj()))
    except OSError:
        pass


ERRORES_BOT = {
    401: "la contraseña del bot no sirve",
    403: "el bot no puede escribir en ese canal",
    404: "ese canal no existe",
}


def cuerpo_mensaje(embed):
    return {"embeds": [embed], "allowed_mentions": {"parse": []}}


def enviar_webhook(url, embed, ent):
    codigo = ent.http_post(url, cuerpo_mensaje(embed), 15)
    if 200 <= codigo < 300:
        return True
    print("Discord no aceptó el mensaje (código %d)." % codigo if codigo else "No se pudo conectar con Discord. Revisa el internet.")
    return False


def enviar_bot(canal_id, token, embed, ent):
    url = API_DISCORD + "/channels/" + validar_canal(canal_id) + "/messages"
    cab = {"Authorization": "Bot " + token, "Content-Type": "application/json",
           "User-Agent": UA_BOT}
    codigo = ent.http_post(url, cuerpo_mensaje(embed), 15, cab)
    if codigo == 200:
        return True
    if codigo in ERRORES_BOT:
        print("Discord: " + ERRORES_BOT[codigo] + ".")
    else:
        print("Discord no aceptó el mensaje (código %d)." % codigo if codigo else "No se pudo conectar con Discord. Revisa el internet.")
    return False


def enviar(cfg, embed, ent):
    if cfg.get("modo") == "bot":
        return enviar_bot(cfg["canal_id"], leer_token(cfg["bot_env"], ent), embed, ent)
    return enviar_webhook(cfg["discord_webhook"], embed, ent)


def cmd_caida(usuario, unidad, ent):
    unidad = normalizar_unidad(unidad)
    cfg = leer_config(usuario, ent)
    if not puede_enviar(ent):
        print("No se mandó otra alerta: ya salió una hace menos de %d segundos." % ESPERA_ENTRE_ALERTAS)
        return 0
    journal = ent.correr(["journalctl", "-u", unidad + ".service", "-n", "40",
                          "--no-pager", "-o", "cat"])
    estado = leer_estado_unidad(ent.correr(["systemctl", "show", unidad + ".service",
                                            "-p", "Result", "-p", "NRestarts"]))
    embed = embed_caida(lineas_error(journal), estado, ent.reloj())
    if enviar(cfg, embed, ent):
        marcar_envio(ent)
        print("Alerta enviada a Discord.")
        return 0
    print("No se pudo enviar la alerta a Discord.")
    return 1


def cmd_probar(usuario, ent):
    cfg = leer_config(usuario, ent)
    if enviar(cfg, embed_prueba(ent.reloj()), ent):
        print("Mensaje de prueba enviado. Mira tu canal de Discord.")
        return 0
    print("No se pudo enviar el mensaje de prueba. Revisa alertas.json y el internet.")
    return 1


def cmd_configurar_bot(usuario, canal_id, bot_env, ent):
    validar_usuario(usuario)
    canal_id = validar_canal(canal_id)
    if not bot_env:
        casa = "/root" if usuario == "root" else "/home/" + usuario
        bot_env = casa + "/discord-smp-bot/.env"
    bot_env = validar_bot_env(usuario, bot_env)
    ruta = ent.ruta(ruta_config(usuario))
    datos = {}
    try:
        with open(ruta, encoding="utf-8") as f:
            viejo = json.load(f)
        if isinstance(viejo, dict):
            datos = viejo
    except (OSError, ValueError):
        pass
    datos.pop("discord_webhook", None)
    datos["canal_id"] = canal_id
    datos["bot_env"] = bot_env
    if not isinstance(datos.get("nombre"), str) or not datos.get("nombre"):
        datos["nombre"] = "Minecraft"
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())          # si se va la luz queda el de antes o el nuevo, nunca uno vacio
    os.chmod(tmp, 0o600)
    os.replace(tmp, ruta)
    print("Listo: alertas.json en modo bot (canal " + canal_id + ").")
    print("Prueba con: sudo python3 " + RUTA_LIB + " --probar " + usuario)
    return 0


# ------------------------------------------------------------------ instalacion
def texto_plantilla(usuario):
    validar_usuario(usuario)
    return ("[Unit]\n"
            "Description=BlockHost: aviso por Discord de caida de %i\n"
            "\n"
            "[Service]\n"
            "Type=oneshot\n"
            "ExecStart=" + PYTHON + " " + RUTA_LIB + " --caida " + usuario + " %i\n")


def texto_dropin():
    # %n dentro del drop-in se expande al nombre de la unidad (ej. minecraft.service).
    return "[Unit]\nOnFailure=blockhost-alerta@%n.service\n"


def ruta_dropin(unidad):
    return "/etc/systemd/system/" + unidad + ".service.d/" + NOMBRE_DROPIN


def _escribir(ruta, texto, modo=0o644):
    d = os.path.dirname(ruta)
    os.makedirs(d, exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, modo)
    os.replace(tmp, ruta)


def cmd_instalar(usuario, unidad, ent, origen=None):
    validar_usuario(usuario)
    unidad = normalizar_unidad(unidad)
    if not ent.es_root:
        raise ErrorAlerta("Falta permiso de administrador. Escribe el comando con sudo.")
    origen = origen or os.path.abspath(__file__)
    # 1) copia de este programa, de root y 755
    destino = ent.ruta(RUTA_LIB)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    if os.path.abspath(origen) != os.path.abspath(destino):
        shutil.copyfile(origen, destino + ".tmp")
        os.replace(destino + ".tmp", destino)
    os.chmod(destino, 0o755)
    if ent.chown:
        try:
            ent.chown(destino, 0, 0)
        except OSError:
            pass
    # 2) plantilla y drop-in
    _escribir(ent.ruta(RUTA_PLANTILLA), texto_plantilla(usuario))
    _escribir(ent.ruta(ruta_dropin(unidad)), texto_dropin())
    ent.correr(["systemctl", "daemon-reload"])
    print("Alerta instalada para " + unidad + ".service.")
    try:
        leer_config(usuario, ent)
    except ErrorAlerta as e:
        print("Aviso: " + str(e) + " Crea ~/BlockHost/alertas.json para recibir alertas.")
    return 0


def cmd_desinstalar(unidad, ent):
    unidad = normalizar_unidad(unidad)
    if not ent.es_root:
        raise ErrorAlerta("Falta permiso de administrador. Escribe el comando con sudo.")
    dropin = ent.ruta(ruta_dropin(unidad))
    for ruta in (dropin, ent.ruta(RUTA_PLANTILLA), ent.ruta(RUTA_LIB)):
        try:
            os.remove(ruta)
        except FileNotFoundError:
            pass
    try:
        os.rmdir(os.path.dirname(dropin))  # solo si quedo vacia
    except OSError:
        pass
    ent.correr(["systemctl", "daemon-reload"])
    print("Alerta quitada de " + unidad + ".service.")
    return 0


# ------------------------------------------------------------------ main
USO = __doc__.split("Uso:", 1)[1].split("Solo libreria", 1)[0].rstrip()


def main(argv=None, ent=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ent = ent or Entorno()
    try:
        if len(argv) == 3 and argv[0] == "--caida":
            return cmd_caida(argv[1], argv[2], ent)
        if len(argv) == 2 and argv[0] == "--probar":
            return cmd_probar(argv[1], ent)
        if len(argv) == 3 and argv[0] == "--instalar":
            return cmd_instalar(argv[1], argv[2], ent)
        if argv and argv[0] == "--configurar-bot" and len(argv) in (3, 4):
            return cmd_configurar_bot(argv[1], argv[2], argv[3] if len(argv) == 4 else None, ent)
        if len(argv) == 2 and argv[0] == "--desinstalar":
            return cmd_desinstalar(argv[1], ent)
    except ErrorAlerta as e:
        print(str(e))
        return 1
    print("Uso:" + USO)
    return 2


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
