"""Avisos de lo que pasa en el servidor, a Discord o a esta PC.

Quien vigila es el programa que tiene la sesion: con agente, la PC del servidor (aunque nadie tenga la ventana abierta).
  Vigia       compara dos vistazos al estado y dice que paso; cada cosa, una sola vez
  vigilar()   hilo: mira, manda a Discord y deja los eventos para las ventanas (/api/avisos/eventos)
  avisar_aqui() hilo de la ventana: ensena los nuevos en esta PC

El enlace de Discord es un secreto (quien lo tenga puede escribir en el canal): se guarda solo para este usuario y no se
devuelve ni se anota nunca.
"""
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from collections import deque

import burbuja
import idiomas
import pareo
from agente import _tomar_lock
from nucleo import DATOS, NOMBRE_OK, REPO, VERSION, anotar
from proyecto import clave_servidor, proyecto
from sesiones import SESION
from ventanas import ES_VENTANA

AVISOS_F = os.path.join(DATOS, "avisos.json")               # los de Discord: van con la PC que vigila
AVISOS_PC_F = os.path.join(DATOS, "avisos-pc.json")         # los de esta PC
DISCORD_OK = re.compile(r"https://discord\.com/api/webhooks/\d{15,25}/[A-Za-z0-9_-]{50,100}")
CADA_S = 15
OYENTE_S = 90                    # una ventana que pregunto hace menos de esto sigue ahi
YA_DICHO_S = 600                 # quien se cae y vuelve a entrar no se anuncia otra vez
QUIERE_S = 12 * 3600             # quien quiere entrar y no esta en la lista: una vez por persona en este rato
MAX_QUIERE = 3                   # y de estos, los que se avisan en una hora: un programa puede probar cien nombres
RECIEN_DIAS = 0.1                # un respaldo de hoy, no uno viejo que quedo de primero al borrar otro
EVENTOS = ("prendio", "apago", "cayo", "entro", "quiere", "respaldo")
TEXTOS = idiomas.de("avisos")        # ahi no traduce la pantalla
DE_FABRICA = ("prendio", "cayo", "entro", "quiere")

VEZ = secrets.token_hex(4)       # cambia si el programa se reinicia: los numeros de evento empiezan de nuevo
ULTIMOS = deque(maxlen=40)
ESTADO = {"n": 0, "pregunto": 0.0, "error": "", "lock": None}


# ------------------------------------------------------------ que paso
class Vigia:
    """Un vistazo tras otro (el informe de /api/estado). El primero solo sirve para comparar: no avisa de nada."""

    def __init__(self):
        self.antes = self.pid = None
        self.prendido = self.caido = self.dudando = False
        self.vistos = {}          # nombre -> ultima vez que se le vio dentro
        self.pidieron, self.avisados = {}, []          # nombre -> ultima vez que se le vio pidiendo entrar; cuando se aviso de alguno

    def mirar(self, e, ahora):
        srv, mc = e["servicios"]["minecraft"], (e.get("minecraft") or {}).get("estado") or {}
        dentro = bool(mc.get("en_linea"))          # si contesta, esta prendido aunque no se haya podido leer su proceso
        a = {"activo": bool(srv.get("activo")) or dentro, "dentro": dentro, "caidas": int(srv.get("reinicios") or 0),
             "roto": "failed" in str(srv.get("estado")) and not dentro, "respaldo": self._respaldo(e)}
        # otro encendido se conoce por el proceso, no por cuanto lleva: la PC puede corregir su reloj
        a["otro"] = bool(srv.get("pid") and self.pid and srv["pid"] != self.pid)
        self.pid = srv.get("pid") or self.pid
        b, self.antes = self.antes, a
        if b is None:
            self.prendido, self.caido = a["dentro"], a["roto"]
            self._quienes(a, mc, ahora, True)
            self._quieren(e, ahora)
            return []
        return [*self._servidor(a, b), *self._quienes(a, mc, ahora, False), *self._quieren(e, ahora), *self._nuevo_respaldo(a, b)]

    def _servidor(self, a, b):
        salida = []
        if (a["caidas"] > b["caidas"] or a["roto"] and not b["roto"]) and not self.caido:
            salida.append(("cayo", ""))
            self.caido = True
            self.dudando = False
        elif self.dudando and not a["activo"]:          # dos vistazos seguidos: no era un reinicio ni una caida
            salida.append(("apago", ""))
            self.dudando = False
        else:
            self.dudando = b["activo"] and not a["activo"] and not a["roto"] and not self.caido
        if not a["activo"] or a["otro"]:
            self.prendido = False
        if a["dentro"]:
            if not self.prendido:
                salida.append(("prendio", ""))
            self.prendido, self.caido = True, False
        return salida

    def _quienes(self, a, mc, ahora, primera):
        nombres = [n for n in mc.get("nombres") or [] if isinstance(n, str) and NOMBRE_OK.match(n)]
        if not a["dentro"] or len(nombres) != mc.get("jugadores"):      # con mucha gente Minecraft solo dice algunos
            return []
        nuevos = [] if primera else [n for n in nombres if ahora - self.vistos.get(n, -YA_DICHO_S) >= YA_DICHO_S]
        self.vistos.update(dict.fromkeys(nombres, ahora))
        return [("entro", n) for n in nuevos]

    def _quieren(self, e, ahora):
        lista = ((e.get("minecraft") or {}).get("quieren") or {}).get("lista") or []
        nombres = [x["nombre"] for x in lista if isinstance(x, dict) and isinstance(x.get("nombre"), str) and NOMBRE_OK.match(x["nombre"])]
        nuevos = [n for n in nombres if n.lower() not in self.pidieron]
        self.pidieron = {n: t for n, t in {**self.pidieron, **{n.lower(): ahora for n in nombres}}.items() if ahora - t < QUIERE_S}
        self.avisados = [t for t in self.avisados if ahora - t < 3600]
        avisar = nuevos[:MAX_QUIERE - len(self.avisados)] if len(self.avisados) < MAX_QUIERE else []
        self.avisados += [ahora] * len(avisar)
        return [("quiere", n) for n in avisar]

    @staticmethod
    def _respaldo(e):
        r = e.get("respaldos") or {}
        dias = r.get("dias_desde_ultimo")
        return (os.path.basename(str(r.get("ultimo") or "")), dias is not None and dias <= RECIEN_DIAS)

    @staticmethod
    def _nuevo_respaldo(a, b):
        nombre, reciente = a["respaldo"]
        return [("respaldo", "")] if reciente and nombre > b["respaldo"][0] else []


# ------------------------------------------------------------ como se dice
def _frase(tipo, dato, idioma):
    return TEXTOS[idioma][tipo].format(dato)


def _servidor():
    """El nombre que le puso la persona, si le puso uno."""
    nombre = proyecto()["nombre"]
    return "" if nombre == "Mi servidor" else nombre


def _idioma(d):
    return d.get("idioma") if d.get("idioma") in TEXTOS else "es"


# ------------------------------------------------------------ Discord
LOGO_URL = f"https://raw.githubusercontent.com/{REPO}/v1.3.0/app/icono.png"          # Discord solo acepta una imagen publica


class _SinDesvios(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None               # el enlace es un secreto: no se le repite a otra direccion


def _discord(url, texto):
    """'' si llego; si no, que decirle a la persona. No se insiste: podria llegar dos veces."""
    cuerpo = json.dumps({"username": "BlockDeck", "avatar_url": LOGO_URL, "content": re.sub(r"([\\*_`~|>\[\]])", r"\\\1", texto)[:1900], "allowed_mentions": {"parse": []}})
    p = urllib.request.Request(url, cuerpo.encode("utf-8"), {"Content-Type": "application/json", "User-Agent": f"BlockDeck/{VERSION}"})
    try:
        with urllib.request.build_opener(_SinDesvios).open(p, timeout=10):
            return ""
    except urllib.error.HTTPError as e:
        anotar(f"avisos: Discord contesto {e.code}")
        if e.code in (401, 403, 404):
            return "Discord ya no acepta ese enlace. Crea otro y conéctalo."
        return "Discord está ocupado. Prueba en un minuto." if e.code == 429 else "Discord no aceptó el aviso. Prueba otra vez."
    except OSError as e:          # el error no se anota entero: puede traer la direccion
        anotar(f"avisos: no se pudo hablar con Discord ({type(e).__name__})")
        return "No se pudo hablar con Discord. Revisa el internet de la PC del servidor."


def _config():
    d = pareo._leer_json(AVISOS_F, {})
    d = d if isinstance(d, dict) else {}
    url = d.get("discord") if isinstance(d.get("discord"), str) and DISCORD_OK.fullmatch(d["discord"]) else ""
    return {"discord": url, "cuando": _validos(d.get("cuando", DE_FABRICA)), "idioma": _idioma(d)}


def _validos(cuando):
    return [t for t in EVENTOS if t in cuando] if isinstance(cuando, (list, tuple)) else []


def ver_avisos():
    c = _config()
    return {"discord": bool(c["discord"]), "cuando": c["cuando"], "error": ESTADO["error"]}


def guardar_avisos(d):
    c = _config()
    if "discord" in d:
        url = d["discord"].strip() if isinstance(d["discord"], str) else None
        if url != "" and not DISCORD_OK.fullmatch(url or ""):
            raise ValueError("Ese enlace no es de Discord. Empieza con https://discord.com/api/webhooks/")
        c["discord"], ESTADO["error"] = url, ""
    if "cuando" in d:
        c["cuando"] = _validos(d["cuando"])
    c["idioma"] = _idioma(d)
    _guardar_secreto(c)
    anotar("avisos de Discord: " + (", ".join(c["cuando"]) or "ninguno") if c["discord"] else "avisos de Discord: sin conectar")
    return 0, "Guardado."


def _guardar_secreto(c):
    if not c["discord"]:
        pareo._guardar_json(AVISOS_F, c)
    elif not pareo._guardar_json_privado(AVISOS_F, c):          # lo de antes sigue entero
        raise RuntimeError("No se pudo guardar el enlace solo para tu usuario, así que no se guardó.")


def probar_discord(_d=None):
    c = _config()
    if not c["discord"]:
        raise ValueError("Primero conecta Discord.")
    ESTADO["error"] = _discord(c["discord"], _frase("prueba", "", c["idioma"]))
    return (1, ESTADO["error"]) if ESTADO["error"] else (0, "Aviso de prueba mandado a Discord.")


# ------------------------------------------------------------ esta PC
def ver_avisos_pc():
    c = pareo._leer_json(AVISOS_PC_F, {})
    c = c if isinstance(c, dict) else {}
    return {"puede": burbuja.puede_avisar(), "cuando": _validos(c.get("cuando", ())), "idioma": _idioma(c)}


def usar_avisos_pc(d):
    if d.get("probar") is True:
        burbuja.mostrar("BlockDeck", _frase("prueba", "", _idioma(d)))
        return {"ok": True}
    if "cuando" in d:
        pareo._guardar_json(AVISOS_PC_F, {"cuando": _validos(d["cuando"]), "idioma": _idioma(d)})
    return ver_avisos_pc()


# ------------------------------------------------------------ vigilar
def ver_eventos():
    """Lo ultimo que paso, para las ventanas. Preguntar ya cuenta como querer enterarse."""
    ESTADO["pregunto"] = time.monotonic()
    return {"vez": VEZ, "n": ESTADO["n"], "eventos": list(ULTIMOS)}


def _alguien_quiere(c):
    return bool(c["discord"] and c["cuando"]) or time.monotonic() - ESTADO["pregunto"] < OYENTE_S


def _soy_el_que_vigila():
    """Si hay dos BlockDeck en esta PC, avisa uno solo: el que tenga el candado."""
    ESTADO["lock"] = ESTADO["lock"] or _tomar_lock(DATOS, "avisos.lock")
    return ESTADO["lock"] is not None


def _dejar_de_vigilar():
    """Suelta el candado: quiza ahora le toca al agente de esta misma PC."""
    if ESTADO["lock"]:
        ESTADO["lock"].close()
        ESTADO["lock"] = None


def _repartir(tipo, dato, c):
    ESTADO["n"] += 1
    ULTIMOS.append({"n": ESTADO["n"], "tipo": tipo, "dato": dato})
    if not c["discord"] or tipo not in c["cuando"]:
        return
    if tipo == "cayo" and SESION.modo != "windows" and SESION.ejecutar("test -f ~/BlockHost/alertas.json")[0] == 0:
        return                    # esa PC ya manda ella misma el aviso de caida (alerta_discord.py)
    nombre = _servidor()
    ESTADO["error"] = _discord(c["discord"], (nombre + ": " if nombre else "") + _frase(tipo, dato, c["idioma"]))


def una_vuelta(vigias):
    """`vigias`: {servidor: Vigia}, solo del que esta abierto. Devuelve los de la siguiente vuelta."""
    c = _config()
    if SESION._pw is None or SESION.modo == "agente" or not _alguien_quiere(c):
        _dejar_de_vigilar()
        return {}
    if not _soy_el_que_vigila():
        return {}
    clave = clave_servidor()
    vigia = vigias.get(clave) or Vigia()
    for tipo, dato in vigia.mirar(SESION.json_remoto("--json"), time.monotonic()):
        _repartir(tipo, dato, c)
    return {clave: vigia}


def vigilar():
    vigias, fallo = {}, ""
    while True:
        time.sleep(CADA_S)
        try:
            vigias, fallo = una_vuelta(vigias), ""
        except Exception as e:          # la PC del servidor no contesta: se compara con el ultimo vistazo cuando vuelva
            if type(e).__name__ != fallo:
                fallo = type(e).__name__
                anotar(f"avisos: no se pudo mirar el servidor ({fallo})")


def _pedir_eventos():
    if SESION._pw is None:
        return None
    if SESION.modo != "agente":
        return ver_eventos()
    codigo, _, cuerpo = SESION.pedir("GET", "/api/avisos/eventos", timeout=15)
    return json.loads(cuerpo) if codigo == 200 else None          # 404: esa PC tiene un BlockDeck anterior


def mostrar_nuevos(visto):
    """Ensena los que no se habian visto. `visto` y lo que devuelve: (vez, n) del ultimo, o None."""
    c = ver_avisos_pc()
    d = _pedir_eventos() if c["puede"] and c["cuando"] else None
    if not d:
        return None
    if visto and visto[0] == d["vez"]:
        for x in d["eventos"]:
            if x["n"] > visto[1] and x["tipo"] in c["cuando"]:
                burbuja.mostrar(_servidor() or "BlockDeck", _frase(x["tipo"], x["dato"], c["idioma"]))
    return d["vez"], d["n"]


def avisar_aqui():
    visto = None
    while ES_VENTANA[0]:
        time.sleep(CADA_S)
        try:
            visto = mostrar_nuevos(visto)
        except Exception as e:
            anotar(f"avisos: no se pudo avisar en esta PC ({type(e).__name__})")
