"""Pedir algo a internet: reintenta si falla un momento y, si no se puede, lo dice en palabras simples."""
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "BlockDeck/2.0 (https://github.com/blockhost)"
INTENTOS = 3
ESPERAS = (1, 3)                          # segundos antes del segundo y del tercer intento
PASAJEROS = (429, 500, 502, 503, 504)     # la pagina esta ocupada o caida un momento
PAGINAS = (("modrinth.com", "Modrinth"), ("mojang.com", "Mojang"), ("papermc.io", "Paper"), ("purpurmc.org", "Purpur"), ("fabricmc.net", "Fabric"),
           ("quiltmc.org", "Quilt"), ("neoforged.net", "NeoForge"), ("minecraftforge.net", "Forge"), ("adoptium.net", "Adoptium"), ("geysermc.org", "GeyserMC"), ("github", "GitHub"))
SILENCIO = 30                             # segundos sin recibir casi nada: la conexion se trabo
MINIMO = 8 << 10                          # menos que esto en ese rato no es una descarga lenta, es una trabada
TROZO = 1 << 16
SIN_RED = re.compile(r"getaddrinfo|name resolution|Name or service not known|nodename nor servname|unreachable|1100[1-4]|1005[01]", re.I)


class SinInternet(OSError):
    """str() es lo que lee la persona; el detalle tecnico queda en __cause__."""


def _explicar(url, e):
    if SIN_RED.search(str(e)):
        return SinInternet("No hay internet. Revísalo y prueba otra vez.")
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    nombre = next((n for trozo, n in PAGINAS if trozo in host), "Esa página")
    return SinInternet(f"{nombre} no contesta. Prueba otra vez en unos minutos.")


def abrir(req, timeout, *manejadores):
    """urlopen para todo lo que sale a internet. `manejadores`: los de urllib que hagan falta (por ejemplo, no seguir desvios)."""
    def pedir(**tls):
        if not manejadores:
            return urllib.request.urlopen(req, timeout=timeout, **tls)
        return urllib.request.build_opener(*manejadores, *(urllib.request.HTTPSHandler(context=c) for c in tls.values())).open(req, timeout=timeout)
    try:
        return pedir()
    except urllib.error.URLError as e:
        # a algunos Windows les falta la raiz nueva de Let's Encrypt (pasa con Quilt), y otros guardan una intermedia vencida que Python prefiere
        # a la buena (pasa con api.github.com): se prueba con la lista de certifi. La verificacion nunca se apaga.
        if "CERTIFICATE_VERIFY_FAILED" not in str(e):
            raise
        try:
            import ssl
            import certifi
        except ImportError:
            raise e
        return pedir(context=ssl.create_default_context(cafile=certifi.where()))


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


def leer(url, timeout=20, datos=None, cabeceras=None, intentos=INTENTOS, maximo=None):
    req = urllib.request.Request(url, data=datos, headers={"User-Agent": UA, **(cabeceras or {})})

    def todo():
        try:
            with abrir(req, timeout) as r:
                return r.read(maximo) if maximo else r.read()
        except http.client.HTTPException as e:           # no es OSError
            raise EOFError(str(e)) from e
    return _reintentar(url, todo, intentos)


def _trozos(r):
    """Lo que va llegando. Una conexion que gotea no salta por tiempo: aqui cuenta como cortada."""
    leer_ya = getattr(r, "read1", r.read)          # read() esperaria a llenar el trozo entero
    desde, juntos = time.monotonic(), 0
    while trozo := leer_ya(TROZO):
        juntos += len(trozo)
        yield trozo
        if time.monotonic() - desde >= SILENCIO:
            if juntos < MINIMO:
                raise TimeoutError("trabada")
            desde, juntos = time.monotonic(), 0


def _numero(texto):
    return int(texto) if str(texto or "").isdigit() else None


def _desde_donde(r, lleva):
    """(byte en el que empieza esta respuesta, tamano de todo o None, con que pedir el resto)"""
    cab = getattr(r, "headers", None) or {}
    etiqueta = cab.get("ETag") or ""
    sello = etiqueta if etiqueta.startswith('"') else cab.get("Last-Modified")          # W/"..." no sirve para pedir un pedazo
    resto = re.fullmatch(r"bytes (\d+)-\d+/(\d+)", cab.get("Content-Range") or "")
    if lleva and resto and int(resto.group(1)) == lleva:
        return lleva, int(resto.group(2)), sello
    return 0, _numero(cab.get("Content-Length")), sello


def por_partes(url, timeout=SILENCIO, cabeceras=None, intentos=INTENTOS, maximo=None, al_avanzar=None):
    """Un archivo grande, a trozos. Si se corta o se traba, sigue desde donde iba; se rinde tras `intentos` seguidos sin avanzar.
    Quien lo usa comprueba la huella de lo que junto. al_avanzar(bytes que lleva, total o None)."""
    lleva, fallos, sello = 0, 0, None
    while True:
        antes = lleva
        cab = {"User-Agent": UA, **(cabeceras or {}), **({"Range": f"bytes={lleva}-", "If-Range": sello} if lleva and sello else {})}
        try:
            with abrir(urllib.request.Request(url, headers=cab), timeout) as r:
                inicio, total, sello = _desde_donde(r, lleva)
                repetido = lleva - inicio          # la pagina no da pedazos: lo que ya se tiene se salta
                for trozo in _trozos(r):
                    repetido, trozo = max(0, repetido - len(trozo)), trozo[repetido:]
                    if maximo is not None:
                        trozo = trozo[:maximo - lleva]
                    if trozo:
                        lleva += len(trozo)
                        if al_avanzar:
                            al_avanzar(lleva, total)
                        yield trozo
                    if maximo is not None and lleva >= maximo:
                        return
            if total is None or lleva >= total:
                return
            raise EOFError("cortada")
        except (OSError, EOFError, http.client.HTTPException) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code not in PASAJEROS:
                raise
            fallos = 1 if lleva - antes >= MINIMO else fallos + 1
            if fallos >= intentos or (not lleva and SIN_RED.search(str(e))):
                raise _explicar(url, e) from e
            time.sleep(ESPERAS[min(fallos, len(ESPERAS)) - 1])


def bajar(url, **k):
    """Un archivo grande entero, en memoria (por_partes)."""
    return b"".join(por_partes(url, **k))


def leer_json(url, **k):
    return json.loads(leer(url, **k))


def motivo(e, otro="Contestó algo raro. Prueba otra vez."):
    """La frase para la persona: la de SinInternet, o `otro` si fallo por otra cosa."""
    return str(e) if isinstance(e, SinInternet) else otro
