#!/usr/bin/env python3
"""BlockDeck - una copia del respaldo sin contrasenas ni llaves, para lo que sale de casa (la carpeta de una nube).

Se lee el respaldo ya comprobado y se escribe otro igual, pero en los archivos de configuracion el valor de cada contrasena,
llave o codigo queda vacio, y los archivos que son una llave no van. El servidor prende igual: BlockDeck pone una contrasena
nueva de la consola al traerlo, y los plugins piden de nuevo las suyas.
Las bases de datos de los plugins van completas: no se pueden tocar por dentro sin danarlas.
"""
import io
import re
import tarfile

MAX_TEXTO = 2 << 20          # un archivo de configuracion mas grande que esto no existe: si aparece, no va (no se copia sin limpiar)
TEXTO = re.compile(r"\.(ya?ml|toml|properties|json5?|conf|cfg|ini|env|txt|xml|sk|secret)(\.(bak|old|backup|disabled))?$|(^|/)\.env[^/]*$", re.I)
# estos archivos enteros son una llave
LLAVES = re.compile(r"\.(pem|key|p12|pfx|jks|keystore|ppk)$|(^|/)(id_rsa|id_ed25519|[^/]*forwarding\.secret|credentials?\.json|service[-_]?account[^/]*\.json|playit\.toml)$", re.I)
# el nombre de un ajuste cuyo valor no debe salir. "password-reset-message" no lo es: por eso termina ahi o sigue con -key, _id...
CLAVE = r"[\w.\-]*(?:passw(?:or)?d|passphrase|secret|token|api[-_.]?key|private[-_.]?key|access[-_.]?key|secret[-_.]?key|license(?:[-_.]?key)?|webhook(?:[-_.]?url)?|ip[-_.]?address|last[-_.]?ip)"
# el valor sin comillas va hasta el final de la linea: en un .properties "ab,cd#ef" es toda la contrasena
LINEA = re.compile(rf"""^([\ufeff\s]*(?:-\s+)?["']?{CLAVE}["']?[ \t]*[:=][ \t]*)(?![ \t]*(?:[|>{{\[]|$))((?:"(?:[^"\\\r\n]|\\.)*"|'(?:[^'\r\n]|'')*')(?=[ \t]*(?:[#,]|\r?$))|[^\r\n]*[^\r\n\s])""", re.I | re.M)
EN_JSON = re.compile(rf"""("{CLAVE}"\s*:\s*)(?:"(?:[^"\\]|\\.)*"|(-?\d[\d.eE+\-]*))""", re.I)
EN_XML = re.compile(rf"(<({CLAVE})(?:\s[^<>]*)?>)[^<]*(</\2\s*>)", re.I)
EN_ATRIBUTO = re.compile(rf"""(\s{CLAVE}\s*=\s*)(?:"[^"]*"|'[^']*')""", re.I)
EN_DIRECCION = re.compile(r"(\b[a-z][a-z0-9+.\-]{1,20}://)[^\s/@\"']{1,300}@", re.I)          # mongodb://usuario:clave@servidor
ENLACE = re.compile(r"https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/[^\s\"']+", re.I)


def es_llave(ruta):
    return bool(LLAVES.search(ruta))


def _codigo(datos):
    """Como estan escritas las letras del archivo, o None. Con latin-1 cada byte vuelve a ser el mismo: sirve para cualquier texto viejo de Windows."""
    if datos[:2] in (b"\xff\xfe", b"\xfe\xff"):
        posibles = ("utf-16-le", "utf-16-be")[datos[:1] == b"\xfe":][:1]
    elif b"\0" in datos:
        # UTF-16 sin su marca: casi todas las letras llevan un byte en cero, siempre del mismo lado
        posibles = [c for c, lado in (("utf-16-le", datos[1::2]), ("utf-16-be", datos[::2])) if lado.count(0) > len(lado) * 3 / 4]
    else:
        posibles = ("utf-8", "latin-1")
    for codigo in posibles:
        try:
            texto = datos.decode(codigo)
        except UnicodeDecodeError:
            continue
        return codigo if "\0" not in texto else None
    return None


def limpiar(datos, ruta=""):
    """El contenido de un archivo de configuracion con los valores secretos en blanco. Lo demas queda byte por byte igual.
    None si no se sabe leer: algo que no se pudo revisar no sale de casa."""
    codigo = _codigo(datos)
    if codigo is None:
        return None
    texto = datos.decode(codigo)
    texto = EN_XML.sub(r"\1\3", EN_JSON.sub(lambda m: m.group(1) + ("null" if m.group(2) else '""'), texto))
    if re.search(r"\.xml$", ruta, re.I):
        texto = EN_ATRIBUTO.sub(r'\1""', texto)
    if not re.search(r"\.json5?$", ruta, re.I):
        texto = LINEA.sub(lambda m: m.group(1) + (m.group(2)[0] * 2 if m.group(2)[0] in "\"'" else ""), texto)
    return EN_DIRECCION.sub(r"\1", ENLACE.sub("", texto)).encode(codigo)


def copiar(origen, destino):
    """`origen` y `destino` son .tar.gz."""
    with tarfile.open(origen, "r:gz") as de, tarfile.open(destino, "w:gz", compresslevel=6) as a:
        for m in de:
            if not m.isfile():
                a.addfile(m)
                continue
            if es_llave(m.name):
                continue
            f = de.extractfile(m)
            if TEXTO.search(m.name):
                if m.size > MAX_TEXTO:
                    continue
                datos = limpiar(f.read(), m.name)
                if datos is None:
                    continue
                m.size = len(datos)
                f = io.BytesIO(datos)
            a.addfile(m, f)
