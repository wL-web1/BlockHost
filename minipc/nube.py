#!/usr/bin/env python3
"""BlockDeck - lugares de respaldo que no son una carpeta: Nextcloud y parecidos (WebDAV), un servidor propio (SFTP) o uno tipo S3,
y el candado: lo que se copia va cifrado con una contrasena de la persona.

De mover los archivos se encarga rclone, un programa libre. Se baja una sola vez, de su pagina y con su huella escrita aqui.
Las contrasenas viven en ~/BlockHost/nube.json, que solo lee el dueno: nunca van en la orden, en el registro ni en los respaldos.
"""
import contextlib
import hashlib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import zipfile
from urllib.parse import urlsplit

import avance
import internet
import perfil

WINDOWS = os.name == "nt"
VERSION = "v1.76.1"
# de SHA256SUMS de esa version, con la firma del autor revisada (FBF737ECE9F8AB18604BD2AC93935E02FF3B54FA)
HUELLAS = {"windows-amd64": "dd427474e0cdb8bf1461c742340c893f153ec7bede92e5c1c80659248ec1dfa8",
           "linux-amd64": "76e009a1d5d9325eeec3f9e0f6140c48f7b06a8cc66cec4d8ce8f1024ffa6c31",
           "linux-arm64": "3eef4b7ed3f71f9d8c37ab63939caafb35f61441819bb91c53b4ce5c1181c698"}
CARPETA = "novamc-respaldos"
MAX_ZIP = 200 << 20          # el .zip de rclone pesa unos 25 MB
NOMBRE_OK = re.compile(r"^novamc-(\d{4})-(\d{2})-(\d{2})_\d{4}\.tar\.gz\Z")
CON_CANDADO = "con-candado"
MIN_CANDADO = 8
SERVIDOR_OK = re.compile(r"(?!-)[A-Za-z0-9.\-]{1,253}")
CUBO_OK = re.compile(r"[a-z0-9][a-z0-9.\-]{1,61}[a-z0-9]")
FALLOS = (
    (re.compile(r"key mismatch|knownhosts|host key", re.I), "Ese servidor ya no es el mismo de antes, así que no se mandó nada. Si lo cambiaste tú, quita el lugar y agrégalo otra vez."),
    (re.compile(r"\b40[13]\b|unauthorized|forbidden|access ?denied|SignatureDoesNotMatch|InvalidAccessKeyId|unable to authenticate|authentication failed", re.I), "El usuario o la contraseña no son correctos."),
    (re.compile(r"\b507\b|quota|insufficient ?storage|no space left", re.I), "No queda espacio ahí."),
    (re.compile(r"NoSuchBucket|directory not found|object not found|\b404\b", re.I), "No encontré esa carpeta ahí. Revisa la dirección."),
    (re.compile(r"no such host|connection refused|timeout|timed out|no route|unreachable|connection reset|EOF", re.I), "No contesta. Revisa la dirección y el internet."),
    (re.compile(r"certificate|x509|tls:", re.I), "La conexión con ese lugar no es segura, así que no se mandó nada."),
    (re.compile(r"bad password|failed to decrypt|not an encrypted file|failed to authenticate decrypted", re.I), "Esa no es la contraseña de los respaldos que hay ahí."))


class Fallo(OSError):
    """str() ya es para la persona."""


# ---------------------------------------------------------------- el programa
def _sistema():
    maquina = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), "")
    return ("windows-" if WINDOWS else "linux-") + maquina


def _donde():
    return os.path.join(perfil.comun(), f"rclone-{VERSION}" + (".exe" if WINDOWS else ""))


def programa():
    """La orden para llamar a rclone. Lo baja si hace falta."""
    ruta = _donde()
    if not os.path.isfile(ruta):
        _instalar(ruta)
    return [ruta]


def _instalar(ruta):
    sistema = _sistema()
    if sistema not in HUELLAS:
        raise Fallo("Esta PC no puede usar ese tipo de lugar. Usa una carpeta o un disco.")
    nombre = f"rclone-{VERSION}-{sistema}"
    try:
        datos = internet.bajar(f"https://downloads.rclone.org/{VERSION}/{nombre}.zip", maximo=MAX_ZIP)
    except Exception as e:
        print(f"rclone: {type(e).__name__}: {e}", file=sys.stderr)
        raise Fallo("No se pudo bajar el programa de copia. Revisa el internet y prueba otra vez.") from None
    if hashlib.sha256(datos).hexdigest() != HUELLAS[sistema]:
        raise Fallo("El programa de copia llegó dañado y no se usó. Prueba otra vez.")
    exe = "rclone" + (".exe" if WINDOWS else "")
    parcial = f"{ruta}.{os.getpid()}.parcial"          # dos procesos pueden bajarlo a la vez
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z, z.open(f"{nombre}/{exe}") as de, open(parcial, "wb") as a:
            shutil.copyfileobj(de, a)
            a.flush()
            os.fsync(a.fileno())          # si se va la luz, no queda un programa a medias con su nombre (la huella es del .zip, no de el)
        os.chmod(parcial, 0o755)
        os.replace(parcial, ruta)
    finally:
        with contextlib.suppress(OSError):
            os.remove(parcial)


# ---------------------------------------------------------------- las contrasenas
class Secretos:
    def __init__(self, datos):
        self.datos, self.ruta = datos, os.path.join(datos, "nube.json")

    def todos(self):
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _cuidar(self):
        """Antes de escribir: si esta danado o no se deja leer, no se le escribe encima. Trae la contrasena de las copias cifradas."""
        try:
            with open(self.ruta, encoding="utf-8") as f:
                json.load(f)
        except FileNotFoundError:
            return
        except ValueError:
            os.replace(self.ruta, self.ruta + ".danado")

    def de(self, ident):
        d = self.todos().get(ident)
        return d if isinstance(d, dict) else {}

    def poner(self, ident, valores):
        self._guardar({**self.todos(), ident: valores})

    def quitar(self, ident):
        if ident in self.todos():
            self._guardar({k: v for k, v in self.todos().items() if k != ident})
        with contextlib.suppress(OSError):
            os.remove(self.conocidos(ident))

    def conocidos(self, ident):
        return os.path.join(self.datos, f"nube-conocido-{ident}.txt")

    def _guardar(self, d):
        os.makedirs(self.datos, exist_ok=True)
        self._cuidar()          # si no se pudo leer (OSError), falla aqui y no se pierde nada
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.ruta + ".tmp")
        with open(os.open(self.ruta + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(self.ruta + ".tmp", self.ruta)


# ---------------------------------------------------------------- lo que escribe la persona
def _texto(d, campo, maximo=300):
    v = d.get(campo)
    v = v.strip() if isinstance(v, str) else ""
    if len(v) > maximo or re.search(r"[\x00-\x1f]", v):
        raise Fallo("Hay un dato que no sirve. Revísalo y prueba otra vez.")
    return v


def _direccion(texto):
    """Una direccion https. Sin la s solo se acepta la de un aparato de casa: por internet la contrasena se podria leer."""
    u = urlsplit(texto if "://" in texto else "https://" + texto)
    try:
        bien = u.port != 0 and u.scheme in ("https", "http") and u.hostname and "@" not in u.netloc and SERVIDOR_OK.fullmatch(u.hostname)
    except ValueError:
        bien = False
    if not bien:
        raise Fallo("Esa dirección no sirve. Cópiala completa, por ejemplo https://nube.ejemplo.com.")
    if u.scheme == "http" and not _de_casa(u.hostname):
        raise Fallo("Esa dirección no es segura. Tiene que empezar con https://.")
    return u.geturl().rstrip("/"), u.hostname


def _de_casa(servidor):
    try:
        return ipaddress.ip_address(servidor).is_private
    except ValueError:
        return servidor == "localhost" or servidor.endswith((".local", ".lan", ".home.arpa"))


def revisar(d):
    """Lo que hay que guardar de un lugar nuevo. -> (lo que se ve: {"clase", "ruta", "nombre"}, lo secreto)"""
    clase, usuario, clave = d.get("clase"), _texto(d, "usuario"), _texto(d, "clave")
    if not usuario or not clave:
        raise Fallo("Escribe el usuario y la contraseña.")
    if clase == "webdav":
        url, servidor = _direccion(_texto(d, "direccion"))
        return {"clase": clase, "ruta": url, "nombre": servidor}, {"direccion": url, "usuario": usuario, "clave": clave}
    if clase == "s3":
        url, servidor = _direccion(_texto(d, "direccion"))
        cubo = _texto(d, "carpeta", 63)
        if not CUBO_OK.fullmatch(cubo):
            raise Fallo("Escribe el nombre del bucket, tal como sale en su página.")
        return {"clase": clase, "ruta": f"{url}/{cubo}", "nombre": f"{cubo} ({servidor})"}, {"direccion": url, "usuario": usuario, "clave": clave, "carpeta": cubo, "region": _texto(d, "region", 40)}
    if clase == "sftp":
        servidor, _, puerto = _texto(d, "direccion").removeprefix("sftp://").partition(":")
        carpeta = _texto(d, "carpeta").rstrip("/")
        if not SERVIDOR_OK.fullmatch(servidor) or not (puerto or "22").isdecimal() or not 0 < int(puerto or 22) < 65536:
            raise Fallo("Esa dirección no sirve. Escribe la del servidor, por ejemplo 192.168.1.20 o casa.ejemplo.com:2222.")
        if ".." in carpeta.split("/"):
            raise Fallo("Hay un dato que no sirve. Revísalo y prueba otra vez.")
        return ({"clase": clase, "ruta": f"sftp://{servidor}:{puerto or 22}/{carpeta.lstrip('/')}", "nombre": servidor},
                {"direccion": servidor, "puerto": int(puerto or 22), "usuario": usuario, "clave": clave, "carpeta": carpeta})
    raise Fallo("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")


def anotar_servidor(secreto, ruta):
    """La primera vez se apunta la llave del servidor. Si un dia es otra, no se le manda nada."""
    try:
        r = subprocess.run(["ssh-keyscan", "-T", "10", "-p", str(secreto["puerto"]), secreto["direccion"]], capture_output=True, text=True, timeout=40, creationflags=0x08000000 if WINDOWS else 0)
    except FileNotFoundError:
        raise Fallo("Falta el programa ssh en la PC del servidor. Instálalo y prueba otra vez.") from None
    except subprocess.TimeoutExpired:
        raise Fallo("No contesta. Revisa la dirección y el internet.") from None
    llaves = "".join(linea + "\n" for linea in r.stdout.splitlines() if linea and not linea.startswith("#"))
    if not llaves:
        raise Fallo("No contesta. Revisa la dirección y el internet.")
    perfil.escribir_texto(ruta, llaves)


# ---------------------------------------------------------------- mover archivos
def _que_paso(texto):
    print(texto.strip()[-600:], file=sys.stderr, flush=True)
    return Fallo(next((m for patron, m in FALLOS if patron.search(texto)), "Prueba otra vez."))


class EnNube:
    """Un lugar al que se llega con rclone. `carpeta`: si es una carpeta de esta PC con candado, cual; si no, None."""

    def __init__(self, lugar, secretos, servidor="principal", carpeta=None):
        self.lugar, self.secreto, self.conocidos = lugar, secretos.de(lugar["id"]), secretos.conocidos(lugar["id"])
        if not self.secreto:
            raise Fallo("Falta la contraseña de ese lugar. Quítalo y agrégalo otra vez.")
        partes = [p for p in (self.secreto.get("carpeta") if carpeta is None else carpeta, None if carpeta else CARPETA, None if carpeta or servidor == "principal" else servidor,
                              CON_CANDADO if self.secreto.get("candado") else None) if p]
        self.base = "bh:" + "/".join(partes)
        self.local = carpeta is not None
        self.raiz = "candado:" if self.secreto.get("candado") else self.base + "/"
        self._env = None

    def probar_y_ver(self):
        """Para agregarlo: se prueba de verdad y se ve lo que ya habia."""
        self.probar()
        return {"copias": self.copias(), "libre_gb": self.libre_gb()}

    def _entorno(self):
        if self._env is None:
            s, tapar = self.secreto, lambda t: self._correr(["obscure", "-"], entrada=t, env=self._limpio()).strip()
            clase = "local" if self.local else self.lugar["clase"]
            bh = {"local": lambda: {"TYPE": "local"},
                  "webdav": lambda: {"TYPE": "webdav", "URL": s["direccion"], "VENDOR": "nextcloud" if "/remote.php/" in s["direccion"] else "other", "USER": s["usuario"], "PASS": tapar(s["clave"])},
                  "sftp": lambda: {"TYPE": "sftp", "HOST": s["direccion"], "PORT": str(s["puerto"]), "USER": s["usuario"], "PASS": tapar(s["clave"]), "KNOWN_HOSTS_FILE": self.conocidos,
                                   "SHELL_TYPE": "none", "DISABLE_HASHCHECK": "true"},
                  "s3": lambda: {"TYPE": "s3", "PROVIDER": "Other", "ENDPOINT": s["direccion"], "ACCESS_KEY_ID": s["usuario"], "SECRET_ACCESS_KEY": s["clave"], "REGION": s.get("region") or "us-east-1",
                                 "NO_CHECK_BUCKET": "true"}}[clase]()
            env = {**self._limpio(), **{f"RCLONE_CONFIG_BH_{k}": v for k, v in bh.items()}}
            if s.get("candado"):
                env |= {"RCLONE_CONFIG_CANDADO_TYPE": "crypt", "RCLONE_CONFIG_CANDADO_REMOTE": self.base, "RCLONE_CONFIG_CANDADO_PASSWORD": tapar(s["candado"]),
                        "RCLONE_CONFIG_CANDADO_FILENAME_ENCRYPTION": "off", "RCLONE_CONFIG_CANDADO_DIRECTORY_NAME_ENCRYPTION": "false"}
            self._env = env
        return self._env

    @staticmethod
    def _limpio():
        return {k: v for k, v in os.environ.items() if not k.upper().startswith("RCLONE_")}

    def _correr(self, args, entrada=None, env=None, medidor=None, espera=120, binario=False):
        """Corre rclone. Las contrasenas van en el entorno, no en la orden: ahi las veria cualquier programa de la PC."""
        orden = [*programa(), "--config", "", "--contimeout", "15s", "--timeout", "2m", "--retries", "3", "--low-level-retries", "3", *args]
        opciones = {"env": env or self._entorno(), "creationflags": 0x08000000 if WINDOWS else 0, "encoding": "latin-1" if binario else "utf-8", "errors": "replace"}
        if medidor is None:
            try:
                r = subprocess.run(orden, input=entrada, capture_output=True, timeout=espera, **opciones)
            except subprocess.TimeoutExpired:
                raise _que_paso("timeout") from None
            if r.returncode:
                raise _que_paso(r.stderr)
            return r.stdout
        p = subprocess.Popen([*orden, "--use-json-log", "--stats", "1s", "--stats-log-level", "NOTICE"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **opciones)
        cola = []
        with p:
            for linea in p.stderr:
                try:
                    d = json.loads(linea)
                except ValueError:
                    d = {"msg": linea}
                if isinstance(d.get("stats"), dict):
                    medidor.hasta(min(int(d["stats"].get("bytes") or 0), medidor.total))
                else:
                    cola = [*cola[-20:], str(d.get("msg") or "") + " " + str(d.get("error") or "")]
        if p.returncode:
            raise _que_paso("\n".join(cola))
        medidor.hasta(medidor.total)
        return ""

    def _lista(self):
        try:
            d = json.loads(self._correr(["lsjson", "--files-only", "--no-mimetype", self.raiz], espera=60))
        except Fallo as e:
            if "No encontré" in str(e):          # todavia no hay nada: la carpeta se crea con la primera copia
                return []
            raise
        return [x for x in d if isinstance(x, dict) and NOMBRE_OK.match(str(x.get("Name")))]          # lo demas que haya ahi es de la persona: ni se ve ni se borra

    def copias(self):
        from datetime import datetime
        return [{"archivo": x["Name"], "mb": round(x["Size"] / 1e6, 1), "fecha": int(datetime.fromisoformat(re.sub(r"\.\d+", "", x["ModTime"]).replace("Z", "+00:00")).timestamp())} for x in self._lista()]

    def nombres(self):
        return sorted(x["Name"] for x in self._lista())

    def libre_gb(self):
        """None si ese servicio no lo dice."""
        try:
            libre = json.loads(self._correr(["about", "--json", self.base], espera=30)).get("free")
            return round(libre / 1e9, 1) if isinstance(libre, int) else None
        except (Fallo, ValueError, AttributeError):
            return None

    def subir(self, origen, archivo):
        pesa = os.path.getsize(origen)
        self._correr(["copyto", "--no-traverse", origen, self.raiz + archivo], medidor=avance.Medidor("segunda", pesa))
        if not any(x["Name"] == archivo and x["Size"] == pesa for x in self._lista()):
            raise Fallo("La copia no quedó igual que el original.")

    def bajar(self, archivo, carpeta, paso="traer"):
        """Deja el respaldo en `carpeta`. Quien lo pide lo comprueba entero despues."""
        pesa = next((x["Size"] for x in self._lista() if x["Name"] == archivo), None)
        if pesa is None:
            raise Fallo("Ese respaldo ya no está ahí. Elige otro de la lista.")
        if shutil.disk_usage(carpeta).free < pesa + (1 << 20):
            raise Fallo("No hay espacio en la PC del servidor para traerlo.")
        parcial = os.path.join(carpeta, archivo + ".parcial")
        try:
            self._correr(["copyto", "--no-traverse", self.raiz + archivo, parcial], medidor=avance.Medidor(paso, pesa))
            os.replace(parcial, os.path.join(carpeta, archivo))
        finally:
            with contextlib.suppress(OSError):
                os.remove(parcial)

    def borrar(self, archivo):
        self._correr(["deletefile", self.raiz + archivo])

    def comprobar_clave(self, archivo):
        """Lee el principio de una copia que ya estaba: si se cifro con otra contrasena, no se deja."""
        self._correr(["cat", "--count", "2", self.raiz + archivo], espera=60, binario=True)

    def probar(self):
        """Escribe un archivo pequeno, lo lee y lo borra."""
        nombre, texto = f".prueba-{os.urandom(4).hex()}", os.urandom(16).hex()
        self._correr(["rcat", self.raiz + nombre], entrada=texto)
        try:
            if self._correr(["cat", self.raiz + nombre]) != texto:
                raise Fallo("La copia no quedó igual que el original.")
        finally:
            self.borrar(nombre)
