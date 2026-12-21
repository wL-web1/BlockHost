"""Pedir algo a internet: reintenta si falla un momento y, si no se puede, lo dice en palabras simples."""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "BlockHost/2.0 (https://github.com/blockhost)"
INTENTOS = 3
ESPERAS = (1, 3)                          # segundos antes del segundo y del tercer intento
PASAJEROS = (429, 500, 502, 503, 504)     # la pagina esta ocupada o caida un momento
PAGINAS = (("modrinth.com", "Modrinth"), ("mojang.com", "Mojang"), ("papermc.io", "Paper"), ("purpurmc.org", "Purpur"), ("fabricmc.net", "Fabric"),
           ("quiltmc.org", "Quilt"), ("neoforged.net", "NeoForge"), ("minecraftforge.net", "Forge"), ("adoptium.net", "Adoptium"), ("geysermc.org", "GeyserMC"), ("github", "GitHub"))
SIN_RED = re.compile(r"getaddrinfo|name resolution|Name or service not known|nodename nor servname|unreachable|1100[1-4]|1005[01]", re.I)


class SinInternet(OSError):
    """str() es lo que lee la persona; el detalle tecnico queda en __cause__."""


def _explicar(url, e):
    if SIN_RED.search(str(e)):
        return SinInternet("No hay internet. Revísalo y prueba otra vez.")
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    nombre = next((n for trozo, n in PAGINAS if trozo in host), "Esa página")
    return SinInternet(f"{nombre} no contesta. Prueba otra vez en unos minutos.")


def _abrir_una(req, timeout):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as e:
        # a algunos Windows les falta la raiz nueva de Let's Encrypt (pasa con Quilt): se prueba con la lista de certifi.
        # La verificacion nunca se apaga.
        if "CERTIFICATE_VERIFY_FAILED" not in str(e):
            raise
        try:
            import ssl
            import certifi
        except ImportError:
            raise e
        return urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context(cafile=certifi.where()))


def _reintentar(url, hacer, intentos):
    """Un 404 o un 403 no se reintentan: salen como HTTPError, que quiere decir "eso no existe", no "no hay internet"."""
    for n in range(intentos):
        try:
            return hacer()
        except (OSError, EOFError) as e:                # EOFError/IncompleteRead: se corto a la mitad
            if isinstance(e, urllib.error.HTTPError) and e.code not in PASAJEROS:
                raise
            if n == intentos - 1 or SIN_RED.search(str(e)):      # sin red, esperar no ayuda
                raise _explicar(url, e) from e
            time.sleep(ESPERAS[min(n, len(ESPERAS) - 1)])


def abrir(url, timeout=20, datos=None, cabeceras=None, intentos=INTENTOS):
    req = urllib.request.Request(url, data=datos, headers={"User-Agent": UA, **(cabeceras or {})})
    return _reintentar(url, lambda: _abrir_una(req, timeout), intentos)


def leer(url, timeout=20, datos=None, cabeceras=None, intentos=INTENTOS, maximo=None):
    req = urllib.request.Request(url, data=datos, headers={"User-Agent": UA, **(cabeceras or {})})

    def todo():
        import http.client
        try:
            with _abrir_una(req, timeout) as r:
                return r.read(maximo) if maximo else r.read()
        except http.client.HTTPException as e:           # no es OSError
            raise EOFError(str(e)) from e
    return _reintentar(url, todo, intentos)


def leer_json(url, **k):
    return json.loads(leer(url, **k))


def motivo(e, otro="Contestó algo raro. Prueba otra vez."):
    """La frase para la persona: la de SinInternet, o `otro` si fallo por otra cosa."""
    return str(e) if isinstance(e, SinInternet) else otro
