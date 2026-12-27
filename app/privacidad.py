"""Quita los datos privados de un texto antes de mostrarlo o guardarlo para pedir ayuda.

Se quitan: IP (v4 y v6), direccion MAC, dominios propios, correos, UUID, claves y codigos, webhooks, huellas, nombres de jugadores,
nombre de usuario y de la PC, rutas personales, coordenadas y lo que la gente escribe en el chat o en la consola.
"""
import re

OCULTO = "[oculto]"
MAX_LINEA = 2000
_JUG = r"(\.?[A-Za-z0-9_]{3,16})"
# formas en que Minecraft dice el nombre de alguien
_NOMBRES = [re.compile(p, re.M) for p in (
    r"UUID of player " + _JUG + r" is",
    r"\]: " + _JUG + r"(?: \(formerly known as [^)]*\))? (?:joined|left) the game",
    r"\]: " + _JUG + r"\[/",
    r"\]: (?:Disconnecting )?" + _JUG + r" (?:\(/[^)]*\) )?lost connection",
    r"\]: " + _JUG + r" (?:has made the advancement|has completed the challenge|has reached the goal|issued server command|moved too quickly|moved wrongly)",
    r"\]: (?:\[Not Secure\] )?<" + _JUG + r">",
    r"\[" + _JUG + r": ",
    r"name=" + _JUG + r"\b",
    r"formerly known as " + _JUG,
    r"(?:Added|Removed) " + _JUG + r" (?:to|from) the whitelist",
    r"Made " + _JUG + r" (?:a|no longer a) server operator",
    r"^\d{4}-\d\d-\d\d [\d:]+  (?:rol de|modo de|mensaje a|expulsado|lista blanca (?:add|remove|sin cuenta)) " + _JUG,
)]
_NO_ES_NOMBRE = {"server", "todos", "minecraft", "java", "main", "info", "warn", "error", "rcon", "entity", "null", "the"}
_ANTES = [(re.compile(p, f), r) for p, f, r in (
    # lo que alguien escribio
    (r"^(.*?\]: (?:\[Not Secure\] )?<[^>\n]{1,40}>) .*$", re.M, r"\1 (mensaje)"),
    (r"^(.*?\]: (?:\[Not Secure\] )?\[(?:Server|Rcon|Servidor)\]) .*$", re.M, r"\1 (mensaje)"),
    (r"(issued server command: /\S+).*$", re.M, r"\1 (...)"),
    (r"^(\S+ \S+  consola: \S+).*$", re.M, r"\1 (...)"),
    (r"^(\S+ \S+  teletransporte: ).*$", re.M, r"\1(...)"),
    (r"^(\S+ \S+  lista blanca de ).*$", re.M, r"\1(...)"),
    (r"^(\S+ \S+  emparejada con la PC ).*$", re.M, r"\1(...)"),
    # donde estaba
    (r"\(-?\d+(?:\.\d+)?, ?-?\d+(?:\.\d+)?, ?-?\d+(?:\.\d+)?\)", 0, "([lugar])"),
    (r"(\[(?:world|minecraft:)?[\w:/-]*\])?-?\d+\.\d{3,}, ?-?\d+\.\d+, ?-?\d+\.\d{3,}", 0, "[lugar]"),
    # direcciones de internet con secretos y correos
    (r"https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\S+", re.I, "[webhook]"),
    (r"(https?://)[^\s/@]+:[^\s/@]+@", re.I, r"\1" + OCULTO + "@"),
    (r"([?&](?:token|key|code|sig|signature|auth)=)[^\s&]+", re.I, r"\1" + OCULTO),
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b", re.I, "[correo]"),
    # claves: "algo.password=x", "token: x", "contrasena: x", "Bearer x"
    (r"(?i)([\w.-]*(?:password|passwd|contrase[nñ]a|token|secret|credencial|credential|api[-_]?key|access[-_]?key|private[-_]?key|rcon\.password|forwarding-secret)[\w.-]*[\"']?\s*[=:]\s*)"
     r"(?:\"[^\"\n]*\"|'[^'\n]*'|\S*[^\s,;])", 0, r"\1" + OCULTO),
    (r"(?i)(\bbearer\s+)\S+", 0, r"\1" + OCULTO),
    (r"(?i)(--(?:accessToken|password|token|uuid|username)[ =])\S+", 0, r"\1" + OCULTO),
    (r"(?i)(\bc[oó]digo\D{0,20})\d{3} ?\d{3}\b", 0, r"\1" + OCULTO),
    (r"SHA256:[A-Za-z0-9+/=]{20,}", 0, "[huella]"),
    (r"\b(?:[0-9a-f]{2}:){15,}[0-9a-f]{2}\b", re.I, "[huella]"),
    # numeros que identifican
    (r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I, "[MAC]"),
    (r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.I, "[UUID]"),
    (r"\b[0-9a-f]{32,}\b", re.I, "[huella]"),
    (r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b", 0, "[IP]"),
    # carpetas personales
    (r"(?i)([A-Z]:[\\/]+(?:Users|Usuarios)[\\/]+)[^\\/\n\"':;]+", 0, r"\1[usuario]"),
    (r"((?:^|[^\w])/(?:home|Users)/)[^/\s\"':;]+", re.M, r"\1[usuario]"),
    (r"\b[a-z_][a-z0-9_-]{0,31}@(?=\[IP\]|[A-Za-z][\w.-]*\b)", 0, "[usuario]@"),
)]
# IPv6: al menos dos grupos y un "::", o los ocho; sin confundirse con una hora (12:30:45)
_IPV6 = re.compile(r"(?<![\w:.])(?=[0-9a-f:]*[a-f:]{2}|(?:[0-9a-f]{1,4}:){7})(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?:%\w+)?(?![\w:])", re.I)


def _quitar_ipv6(m):
    t = m.group(0)
    return t if t in ("::", "::1") or ("::" not in t and t.count(":") != 7) else "[IP]"


def _jugadores(texto):
    vistos = {}
    for rx in _NOMBRES:
        for m in rx.finditer(texto):
            n = m.group(1)
            if n.lower() not in _NO_ES_NOMBRE and not n.isdigit():
                vistos.setdefault(n.lower(), n)
    return list(vistos.values())


def limpiar(texto, conocidos=None, jugadores=True):
    """`texto` sin datos privados. conocidos: {dato exacto: con que se cambia} (nombre de la PC, dominio propio...)."""
    # una linea gigante (datos pegados, un mod que se repite) haria lentisimas las busquedas y no ayuda a nadie
    texto = "\n".join(x if len(x) <= MAX_LINEA else x[:MAX_LINEA].rsplit(" ", 1)[0] + " (...)" for x in str(texto).split("\n"))
    nombres = {}
    if jugadores:
        for n in _jugadores(texto):
            nombres[n] = f"jugador{len(nombres) + 1}"
    for rx, por in _ANTES:
        texto = rx.sub(por, texto)
    texto = _IPV6.sub(_quitar_ipv6, texto)
    cambios = {**nombres, **{k: v for k, v in (conocidos or {}).items() if k and len(k) >= 3}}
    # los mas largos primero: "Ana_Maria" antes que "Ana"
    for dato in sorted(cambios, key=len, reverse=True):
        texto = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(dato) + r"(?![A-Za-z0-9_])", lambda _, c=cambios[dato]: c, texto, flags=re.I)
    return texto
