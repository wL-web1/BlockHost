#!/usr/bin/env python3
"""BlockHost - una copia del respaldo sin contrasenas ni llaves, para lo que sale de casa (la carpeta de una nube).

Se lee el respaldo ya comprobado y se escribe otro igual, pero en los archivos de configuracion el valor de cada contrasena,
llave o codigo queda vacio, y los archivos que son una llave no van. El servidor prende igual: BlockHost pone una contrasena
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
LINEA = re.compile(rf"""^(\s*(?:-\s+)?["']?{CLAVE}["']?[ \t]*[:=][ \t]*)(?![ \t]*(?:[|>{{\[]|$))((?:"(?:[^"\\\r\n]|\\.)*"|'(?:[^'\r\n]|'')*')(?=[ \t]*(?:[#,]|\r?$))|[^\r\n]*[^\r\n\s])""", re.I | re.M)
EN_JSON = re.compile(rf"""("{CLAVE}"\s*:\s*)(?:"(?:[^"\\]|\\.)*"|(-?\d[\d.eE+\-]*))""", re.I)
EN_XML = re.compile(rf"(<({CLAVE})(?:\s[^<>]*)?>)[^<]*(</\2\s*>)", re.I)
EN_ATRIBUTO = re.compile(rf"""(\s{CLAVE}\s*=\s*)(?:"[^"]*"|'[^']*')""", re.I)
EN_DIRECCION = re.compile(r"(\b[a-z][a-z0-9+.\-]{1,20}://)[^\s/@\"']{1,300}@", re.I)          # mongodb://usuario:clave@servidor
ENLACE = re.compile(r"https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/[^\s\"']+", re.I)


def es_llave(ruta):
    return bool(LLAVES.search(ruta))


def limpiar(datos, ruta=""):
    """El contenido de un archivo de configuracion con los valores secretos en blanco. Lo demas queda byte por byte igual."""
    try:
        texto = datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos
    texto = EN_XML.sub(r"\1\3", EN_JSON.sub(lambda m: m.group(1) + ("null" if m.group(2) else '""'), texto))
    if re.search(r"\.xml$", ruta, re.I):
        texto = EN_ATRIBUTO.sub(r'\1""', texto)
    if not re.search(r"\.json5?$", ruta, re.I):
        texto = LINEA.sub(lambda m: m.group(1) + (m.group(2)[0] * 2 if m.group(2)[0] in "\"'" else ""), texto)
    return EN_DIRECCION.sub(r"\1", ENLACE.sub("", texto)).encode("utf-8")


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
                m.size = len(datos)
                f = io.BytesIO(datos)
            a.addfile(m, f)
