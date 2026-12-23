#!/usr/bin/env python3
"""
BlockHost - despertador del servidor de Minecraft (auto-apagado y encendido al entrar).

Si nadie juega durante X minutos se apaga el servicio de Minecraft. Mientras esta "dormido",
este programa escucha en el puerto del juego: a quien mira la lista de servidores le contesta
"Servidor dormido" y cuando alguien intenta ENTRAR lo saca con un mensaje y prende Minecraft.

Uso:
  despertador.py --estado [ID]                    (usuario) estado en JSON
  despertador.py --seguir [ID]                    (usuario) no lo duerme durante una hora mas
  despertador.py --idioma es|en|pt [ID]           (usuario) en que idioma lo ven los jugadores
  despertador.py --instalar USUARIO MINUTOS [ID]  (root) instala y prende el servicio blockhost-despertador
  despertador.py --desinstalar [ID]               (root) lo quita (si Minecraft estaba dormido lo prende)
  despertador.py --soltar [ID]                    (root, systemd ExecStartPre) pide liberar el puerto
  despertador.py --demonio USUARIO [ID]           (root, systemd) bucle principal

ID: cual servidor de la PC (ver perfil.py); sin eso, el primero. Cada uno tiene su propio servicio.

Solo libreria estandar, Python 3.8+.
"""
import errno
import json
import os
import re
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import time

try:
    import pwd
except ImportError:  # Windows (solo para pruebas)
    pwd = None

# ------------------------------------------------------------------ constantes
PRINCIPAL = "principal"
RE_ID = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?")
DIR_LIB = "/usr/local/lib/blockhost"
RUTA_LIB = DIR_LIB + "/despertador.py"
PYTHON = "/usr/bin/python3"
NOMBRE_DROPIN = "blockhost-despertador.conf"

MIN_MINUTOS, MAX_MINUTOS, MINUTOS_DEFECTO = 5, 240, 10
SEGUIR_S, MAX_SEGUIR_S = 3600, 24 * 3600      # "Seguir despierto": cuanto mas, y lo mas que se le hace caso al archivo
CARPETA_DEFECTO, PUERTO_DEFECTO = "minecraft-server", 25565
# el config lo puede cambiar cualquier programa del usuario y esto corre como root: solo servicios de Minecraft
RE_SERVICIO = re.compile(r"^(?:minecraft|mc)(?:-[a-z0-9_-]{1,32})?$")
RE_USUARIO = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
ESTADOS = ("despierto", "durmiendo", "despertando", "apagado", "desconocido")

MAX_HANDSHAKE = 2048          # bytes de un handshake (incluye direccion)
MAX_LOGIN_START = 2048
MAX_PAQUETE_STATUS = 256
TIMEOUT_CONEXION = 3.0
ESPERA_ENTRE_DESPERTARES = 60  # rate limit: un despertar por minuto
MAX_DESPERTANDO = 300          # 5 min esperando que el ping responda
CAMBIO_S = 2 * 3600               # como en horarios.py
# en Windows SO_REUSEADDR deja que dos programas usen el mismo puerto
OPCION_PUERTO = getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR)
INTERVALOS = {"despierto": 30, "durmiendo": 5, "despertando": 5, "apagado": 10}

# lo que ven los jugadores en su Minecraft: (en la lista de servidores, al entrar). Ahi no traduce la pantalla
EN_MINECRAFT = {
    "es": ("Servidor dormido - entra para despertarlo", "El servidor se está prendiendo. Vuelve a entrar en 1 minuto."),
    "en": ("Server asleep - join to wake it up", "The server is turning on. Join again in 1 minute."),
    "pt": ("Servidor dormindo - entre para acordá-lo", "O servidor está ligando. Entre de novo em 1 minuto."),
}


_AVISADO = {}


def unidad_de(ident):
    return "blockhost-despertador" + ("" if ident == PRINCIPAL else "-" + ident)


def usar(ident):
    """Desde aqui todo lo de este archivo es del servidor `ident`."""
    global IDENT, NOMBRE_UNIDAD, RUTA_UNIDAD, BANDERA, RUN_INFO, SERVICIO_DEFECTO
    if not RE_ID.fullmatch(ident):
        raise ValueError("Ese servidor no es válido.")
    IDENT, NOMBRE_UNIDAD = ident, unidad_de(ident)
    RUTA_UNIDAD = "/etc/systemd/system/%s.service" % NOMBRE_UNIDAD
    BANDERA, RUN_INFO = "/run/%s.soltar" % NOMBRE_UNIDAD, "/run/%s.json" % NOMBRE_UNIDAD       # RUN_INFO: de root; pid, puerto, si lo dormimos nosotros
    SERVICIO_DEFECTO = "minecraft" + ("" if ident == PRINCIPAL else "-" + ident)


usar(PRINCIPAL)


def _casa(hogar):
    """Donde vive este servidor, dentro de la carpeta personal."""
    return hogar if IDENT == PRINCIPAL else os.path.join(hogar, "BlockHost", "servidores", IDENT)


def _yo_con(*orden):
    return " ".join([PYTHON, RUTA_LIB, *orden] + ([] if IDENT == PRINCIPAL else [IDENT]))


def log(msg):
    print(msg, flush=True)


# ------------------------------------------------------------------ protocolo
class ErrorProtocolo(ValueError):
    pass


def codificar_varint(n):
    n &= 0xFFFFFFFF
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _con_signo(n):
    return n - (1 << 32) if n & 0x80000000 else n


def decodificar_varint(datos, pos=0):
    """Devuelve (valor con signo de 32 bits, nueva_pos). ErrorProtocolo si esta mal o incompleto."""
    n = 0
    for i in range(5):
        if pos >= len(datos):
            raise ErrorProtocolo("varint incompleto")
        b = datos[pos]
        pos += 1
        n |= (b & 0x7F) << (7 * i)
        if not b & 0x80:
            return _con_signo(n & 0xFFFFFFFF), pos
    raise ErrorProtocolo("varint demasiado largo")


def codificar_string(texto):
    b = texto.encode("utf-8")
    return codificar_varint(len(b)) + b


def decodificar_string(datos, pos=0, max_chars=32767):
    largo, pos = decodificar_varint(datos, pos)
    if largo < 0 or largo > max_chars * 3:
        raise ErrorProtocolo("string demasiado largo")
    if pos + largo > len(datos):
        raise ErrorProtocolo("string incompleto")
    try:
        texto = datos[pos:pos + largo].decode("utf-8")
    except UnicodeDecodeError:
        raise ErrorProtocolo("string no es utf-8")
    if len(texto) > max_chars:
        raise ErrorProtocolo("string demasiado largo")
    return texto, pos + largo


def armar_paquete(id_paquete, cuerpo=b""):
    datos = codificar_varint(id_paquete) + cuerpo
    return codificar_varint(len(datos)) + datos


class LectorSocket:
    """Lee de un socket con un plazo total (no por recv): evita conexiones lentas a proposito."""

    def __init__(self, sock, segundos):
        self.sock = sock
        self.plazo = time.monotonic() + segundos
        self.pendiente = b""

    def _recv(self, n):
        restante = self.plazo - time.monotonic()
        if restante <= 0:
            raise socket.timeout("plazo vencido")
        self.sock.settimeout(restante)
        d = self.sock.recv(n)
        if not d:
            raise ConnectionError("conexión cerrada")
        return d

    def byte(self):
        if self.pendiente:
            b, self.pendiente = self.pendiente[0], self.pendiente[1:]
            return b
        return self._recv(1)[0]

    def devolver(self, b):
        self.pendiente = bytes([b]) + self.pendiente

    def exacto(self, n):
        datos = bytearray()
        if self.pendiente:
            datos += self.pendiente[:n]
            self.pendiente = self.pendiente[n:]
        while len(datos) < n:
            datos += self._recv(min(n - len(datos), 4096))
        return bytes(datos)

    def varint(self):
        n = 0
        for i in range(5):
            b = self.byte()
            n |= (b & 0x7F) << (7 * i)
            if not b & 0x80:
                return _con_signo(n & 0xFFFFFFFF)
        raise ErrorProtocolo("varint demasiado largo")

    def paquete(self, maximo):
        """Devuelve (id, cuerpo) de un paquete sin compresion, rechazando tamanos absurdos."""
        largo = self.varint()
        if largo <= 0 or largo > maximo:
            raise ErrorProtocolo("paquete de tamano invalido (%d)" % largo)
        datos = self.exacto(largo)
        pid, pos = decodificar_varint(datos)
        return pid, datos[pos:]


def parsear_handshake(cuerpo):
    """cuerpo = datos despues del id 0x00. Devuelve dict o ErrorProtocolo."""
    protocolo, pos = decodificar_varint(cuerpo)
    direccion, pos = decodificar_string(cuerpo, pos, 1024)
    if pos + 2 > len(cuerpo):
        raise ErrorProtocolo("handshake incompleto")
    puerto = struct.unpack(">H", cuerpo[pos:pos + 2])[0]
    siguiente, pos = decodificar_varint(cuerpo, pos + 2)
    if siguiente not in (1, 2, 3):
        raise ErrorProtocolo("estado siguiente invalido")
    return {"protocolo": protocolo, "direccion": direccion, "puerto": puerto, "siguiente": siguiente}


def json_status(protocolo, max_jugadores, idioma="es"):
    return json.dumps({
        "version": {"name": "Durmiendo", "protocol": protocolo},
        "players": {"max": max_jugadores, "online": 0},
        "description": {"text": EN_MINECRAFT[idioma][0]},
    }, separators=(",", ":"))


def _cerrar_suave(sock):
    """Cierra sin RST (si quedan datos sin leer el cliente veria 'connection reset' y no el mensaje)."""
    try:
        sock.shutdown(socket.SHUT_WR)
        sock.settimeout(0.5)
        fin = time.monotonic() + 0.5
        while time.monotonic() < fin and sock.recv(1024):
            pass
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def atender_conexion(sock, max_jugadores, timeout=TIMEOUT_CONEXION, idioma="es"):
    """Habla el protocolo minimo con UNA conexion entrante.
    Devuelve {"tipo": "status"|"login"|"legacy"|"basura", "despertar": bool, ...}.
    Solo un login con un Login Start valido pide despertar (los escaneres de status no)."""
    lector = LectorSocket(sock, timeout)
    res = {"tipo": "basura", "despertar": False}
    try:
        primero = lector.byte()
        if primero == 0xFE:                       # ping legacy (<= 1.6): no lo soportamos
            res["tipo"] = "legacy"
            return res
        lector.devolver(primero)
        pid, cuerpo = lector.paquete(MAX_HANDSHAKE)
        if pid != 0x00:
            raise ErrorProtocolo("no es handshake")
        hs = parsear_handshake(cuerpo)
        res["protocolo"] = hs["protocolo"]
        if hs["siguiente"] == 1:
            res["tipo"] = "status"
            for _ in range(2):
                pid, cuerpo = lector.paquete(MAX_PAQUETE_STATUS)
                if pid == 0x00 and not cuerpo:
                    sock.sendall(armar_paquete(0x00, codificar_string(
                        json_status(hs["protocolo"], max_jugadores, idioma))))
                elif pid == 0x01 and len(cuerpo) == 8:
                    sock.sendall(armar_paquete(0x01, cuerpo))
                    break
                else:
                    break
            return res
        # login (2) o transfer (3)
        res["tipo"] = "login"
        try:
            pid, cuerpo = lector.paquete(MAX_LOGIN_START)
            if pid == 0x00:
                nombre, _ = decodificar_string(cuerpo, 0, 32)
                if nombre.strip():
                    res["nombre"] = nombre
                    res["despertar"] = True
        except (OSError, ValueError):
            pass
        sock.sendall(armar_paquete(0x00, codificar_string(
            json.dumps({"text": EN_MINECRAFT[idioma][1]}))))
        return res
    except (OSError, ValueError) as e:
        res["error"] = str(e)[:100]
        return res
    finally:
        _cerrar_suave(sock)


def ping_jugadores(host, puerto, timeout=5.0):
    """Server List Ping. Devuelve players.online (int) o None si no responde."""
    try:
        with socket.create_connection((host, puerto), timeout=timeout) as s:
            h = host.encode()
            hs = codificar_varint(-1) + codificar_varint(len(h)) + h + struct.pack(">H", puerto) + codificar_varint(1)
            s.sendall(armar_paquete(0x00, hs) + armar_paquete(0x00))
            lector = LectorSocket(s, timeout)
            pid, cuerpo = lector.paquete(1 << 20)
            if pid != 0x00:
                return None
            texto, _ = decodificar_string(cuerpo)
            datos = json.loads(texto)
            n = datos.get("players", {}).get("online")
            if isinstance(n, bool) or not isinstance(n, int) or n < 0:
                return None
            return n
    except (OSError, ValueError, AttributeError):
        return None


class Escucha:
    """Socket TCP que escucha mientras el servidor duerme."""

    def __init__(self, puerto, host="0.0.0.0"):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.sock.setsockopt(socket.SOL_SOCKET, OPCION_PUERTO, 1)
            self.sock.bind((host, puerto))
            self.sock.listen(16)
            self.sock.setblocking(False)
        except OSError:
            self.sock.close()
            raise
        self.puerto = self.sock.getsockname()[1]

    def esperar(self, timeout):
        """Devuelve un socket aceptado o None."""
        try:
            listos, _, _ = select.select([self.sock], [], [], timeout)
            if listos:
                conn, _ = self.sock.accept()
                return conn
        except (OSError, ValueError):
            pass
        return None

    def cerrar(self):
        try:
            self.sock.close()
        except OSError:
            pass


def puerto_libre(puerto, host="0.0.0.0"):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, OPCION_PUERTO, 1)
        s.bind((host, puerto))
        return True
    except OSError:
        return False
    finally:
        s.close()


# ------------------------------------------------------------------ archivos
def leer_texto_seguro(ruta, maximo=262144):
    """Lee un archivo regular sin seguir enlaces ni colgarse con FIFOs. None si no se puede."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(ruta, flags)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        datos = os.read(fd, maximo + 1)
        if len(datos) > maximo:
            return None
        return datos.decode("utf-8", "replace")
    except OSError:
        return None
    finally:
        os.close(fd)


def escribir_atomico(ruta, texto, uid=None, gid=None, modo=0o644, dir_fd=None):
    """Escribe en un temporal nuevo (O_EXCL, sin seguir enlaces) y lo renombra encima.
    Con dir_fd, `ruta` es solo el nombre dentro de esa carpeta ya abierta (ver carpeta_fd)."""
    nombre = os.path.basename(ruta)
    tmp = ".%s.%d.%s.tmp" % (nombre, os.getpid(), os.urandom(4).hex())
    if dir_fd is None:
        tmp = os.path.join(os.path.dirname(ruta) or ".", tmp)
    else:
        ruta = nombre
    en = {} if dir_fd is None else {"dir_fd": dir_fd}
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp, flags, modo, **en)
    try:
        try:
            os.write(fd, texto.encode("utf-8"))
            if hasattr(os, "fchmod"):
                os.fchmod(fd, modo)
            if uid is not None and hasattr(os, "fchown"):
                os.fchown(fd, uid, gid if gid is not None else -1)
            if hasattr(os, "fsync"):
                os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, ruta, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except BaseException:
        try:
            os.unlink(tmp, **en)
        except OSError:
            pass
        raise


SIN_ENLACES = os.name != "nt" and os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW")


def carpeta_fd(carpeta, uid=None, gid=None):
    """Abre `carpeta` (la crea si falta, de uid) sin seguir por el camino enlaces que no sean de root.
    root escribe en la casa de la persona: un enlace que ella puso (~/BlockHost -> /etc) no lo lleva a escribir en otro sitio.
    -> fd de la carpeta (hay que cerrarlo). OSError si en el camino hay un enlace ajeno."""
    seguir = os.O_RDONLY | os.O_DIRECTORY
    fd = os.open("/", seguir)
    try:
        for parte in [p for p in os.path.abspath(carpeta).split("/") if p]:
            try:
                nuevo = os.open(parte, seguir | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                os.mkdir(parte, 0o755, dir_fd=fd)
                nuevo = os.open(parte, seguir | os.O_NOFOLLOW, dir_fd=fd)
                if uid is not None:
                    os.fchown(nuevo, uid, gid if gid is not None else -1)
            except OSError:
                st = os.lstat(parte, dir_fd=fd)
                if not (stat.S_ISLNK(st.st_mode) and st.st_uid == 0):
                    raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), carpeta) from None          # un enlace que no es de root
                nuevo = os.open(parte, seguir, dir_fd=fd)          # los del sistema (/home -> /data/home) si valen
            os.close(fd)
            fd = nuevo
        return fd
    except BaseException:
        os.close(fd)
        raise


def escribir_en_casa(ruta, texto, uid=None, gid=None, modo=0o644):
    """Como escribir_atomico, para lo que root escribe en la casa de la persona: la carpeta se abre sin enlaces ajenos."""
    if not SIN_ENLACES:                 # Windows: ahi no escribe root
        os.makedirs(os.path.dirname(ruta), 0o755, exist_ok=True)
        return escribir_atomico(ruta, texto, uid, gid, modo)
    dfd = carpeta_fd(os.path.dirname(ruta), uid, gid)
    try:
        escribir_atomico(ruta, texto, uid, gid, modo, dir_fd=dfd)
    finally:
        os.close(dfd)


def borrar_en_casa(ruta):
    if not SIN_ENLACES:
        return os.unlink(ruta)
    dfd = carpeta_fd(os.path.dirname(ruta))
    try:
        os.unlink(os.path.basename(ruta), dir_fd=dfd)
    finally:
        os.close(dfd)


def leer_json_dict(ruta, maximo=262144):
    """dict, {} si no existe; None si existe pero esta roto."""
    texto = leer_texto_seguro(ruta, maximo)
    if texto is None:
        return {} if not os.path.lexists(ruta) else None
    try:
        obj = json.loads(texto)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _entero(v, minimo, maximo, defecto, recortar=True):
    if isinstance(v, bool) or not isinstance(v, int):
        return defecto
    if v < minimo or v > maximo:
        return max(minimo, min(maximo, v)) if recortar else defecto
    return v


def normalizar_config(obj, home):
    """Config validada a partir de lo que sea que haya en config.json (puede escribirla el usuario)."""
    if not isinstance(obj, dict):
        obj = {}
    d = obj.get("despertador")
    if not isinstance(d, dict):
        d = {}
    servicio = obj.get("servicio")
    if isinstance(servicio, str) and servicio.endswith(".service"):
        servicio = servicio[:-8]
    if not isinstance(servicio, str) or not RE_SERVICIO.fullmatch(servicio):
        if servicio is not None and servicio != _AVISADO.get("servicio"):     # solo avisa cuando el valor malo cambia
            _AVISADO["servicio"] = servicio
            log("el servicio del config no es valido: se usa %s" % SERVICIO_DEFECTO)
        servicio = SERVICIO_DEFECTO
    carpeta = obj.get("carpeta")
    if (not isinstance(carpeta, str) or not carpeta.startswith("/") or "\x00" in carpeta
            or len(carpeta) > 1024 or "/../" in carpeta + "/"):
        carpeta = os.path.join(home, CARPETA_DEFECTO)
    return {
        "activo": d.get("activo") is True,
        "minutos": _entero(d.get("minutos"), MIN_MINUTOS, MAX_MINUTOS, MINUTOS_DEFECTO),
        "servicio": servicio,
        "carpeta": carpeta,
        "idioma": d["idioma"] if isinstance(d.get("idioma"), str) and d["idioma"] in EN_MINECRAFT else "es",
    }


def leer_propiedades(carpeta):
    """Puerto, max-players y server-ip de server.properties (con defaults)."""
    texto = leer_texto_seguro(os.path.join(carpeta, "server.properties"), 1 << 20) or ""
    props = {}
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea[0] in "#!" or "=" not in linea:
            continue
        k, v = linea.split("=", 1)
        props[k.strip()] = v.strip()

    def num(k, mi, ma, de):
        try:
            return _entero(int(props.get(k, "")), mi, ma, de, recortar=False)
        except ValueError:
            return de

    ip = props.get("server-ip", "")
    if not re.fullmatch(r"(\d{1,3}\.){3}\d{1,3}", ip) or any(int(p) > 255 for p in ip.split(".")) \
            or ip == "0.0.0.0":
        ip = ""
    return {"puerto": num("server-port", 1, 65535, PUERTO_DEFECTO),
            "max_jugadores": num("max-players", 0, 1000000, 20),
            "ip": ip}


def proceso_vivo(pid):
    return isinstance(pid, int) and not isinstance(pid, bool) and pid > 1 and os.path.isdir("/proc/%d" % pid)


def systemctl_real(*args, timeout=300):
    """Ejecuta systemctl. Devuelve (codigo, salida)."""
    try:
        r = subprocess.run(["systemctl"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "systemctl tardo demasiado"
    except OSError as e:
        return 127, str(e)


def es_root():
    return hasattr(os, "geteuid") and os.geteuid() == 0


# ------------------------------------------------------------------ logica de vacio
def decidir_vacio(ahora, jugadores, vacio_desde, visto_desde, minutos):
    """Devuelve (nuevo_vacio_desde, apagar). Un ping fallido (None) NO cuenta como vacio."""
    if jugadores is None or jugadores > 0:
        return None, False
    if vacio_desde is None:
        vacio_desde = ahora
    inicio = max(vacio_desde, visto_desde if visto_desde is not None else vacio_desde)
    return vacio_desde, (ahora - inicio) >= minutos * 60


def ruta_seguir(dir_bh):
    return os.path.join(dir_bh, "despierto-hasta.json")


def despierto_hasta(dir_bh, ahora):
    """Hasta cuando pidieron que no se duerma ("Seguir despierto"); 0 si no lo pidieron o ya paso."""
    v = (leer_json_dict(ruta_seguir(dir_bh), 4096) or {}).get("hasta")
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and ahora < v <= ahora + MAX_SEGUIR_S
    return int(v) if ok else 0


def seguir_despierto(dir_bh, ahora=None):
    hasta = int(time.time() if ahora is None else ahora) + SEGUIR_S
    escribir_atomico(ruta_seguir(dir_bh), json.dumps({"hasta": hasta}))
    return hasta


def faltan_para_dormir(e, dir_bh, ahora):
    """Segundos que faltan, de lo ultimo que anoto el despertador. None si hay gente o no se va a dormir."""
    a = e.get("dormir_a")
    if e.get("estado") != "despierto" or not isinstance(a, (int, float)) or isinstance(a, bool):
        return None
    return max(0, int(max(a, despierto_hasta(dir_bh, ahora)) - ahora))


# ------------------------------------------------------------------ demonio
class Demonio:
    def __init__(self, usuario, home, uid=None, gid=None, ejecutar_systemctl=systemctl_real,
                 reloj=time.time, ping=ping_jugadores, ruta_bandera=None, ruta_run=None,
                 host_escucha=None, timeout_conexion=TIMEOUT_CONEXION, dormir=time.sleep, log=log):
        self.usuario = usuario
        self.home = home
        self.uid, self.gid = uid, gid
        self.systemctl = ejecutar_systemctl
        self.reloj = reloj
        self.ping = ping
        self.ruta_bandera = ruta_bandera or BANDERA
        self.ruta_run = ruta_run or RUN_INFO
        self.host_escucha = host_escucha
        self.timeout_conexion = timeout_conexion
        self.dormir = dormir
        self.log = log
        self.dir_bh = os.path.join(home, "BlockHost")
        self.ruta_config = os.path.join(self.dir_bh, "config.json")
        self.ruta_estado = os.path.join(self.dir_bh, "despertador-estado.json")
        self.cfg = normalizar_config({}, home)
        self.props = leer_propiedades(self.cfg["carpeta"])
        self.estado = "desconocido"
        self.desde = None
        self.vacio_desde = None
        self.visto_desde = None
        self.jugadores = None
        self.escucha = None
        self.ultimo_despertar = None
        self.lo_despertamos = False
        self.proxima_eval = 0
        self.parar = False
        self._ultimo_guardado = None

    # --- config / systemd
    def recargar(self):
        obj = leer_json_dict(self.ruta_config)
        if obj is not None:            # si esta roto (p.ej. a medio escribir) se queda la ultima buena
            self.cfg = normalizar_config(obj, self.home)
        self.props = leer_propiedades(self.cfg["carpeta"])

    def estado_servicio(self):
        """'activo', 'inactivo' o 'transicion'."""
        _, salida = self.systemctl("is-active", self.cfg["servicio"] + ".service", timeout=20)
        s = salida.strip().splitlines()[0] if salida.strip() else ""
        if s in ("active", "reloading", "activating"):
            return "activo"
        if s == "deactivating":
            return "transicion"
        return "inactivo"

    def host_ping(self):
        return self.props["ip"] or "127.0.0.1"

    # --- estado
    def cambiar(self, nuevo, motivo=""):
        if nuevo != self.estado:
            self.log("estado: %s -> %s%s" % (self.estado, nuevo, (" (" + motivo + ")") if motivo else ""))
            self.estado = nuevo
            self.desde = int(self.reloj())
        self.guardar()

    def dormir_a(self):
        """La hora en que se va a dormir si nadie entra; None si no va a dormirse."""
        if not self.cfg["activo"] or self.estado != "despierto" or self.vacio_desde is None:
            return None
        inicio = max(self.vacio_desde, self.visto_desde if self.visto_desde is not None else self.vacio_desde)
        return int(max(inicio + self.cfg["minutos"] * 60, despierto_hasta(self.dir_bh, self.reloj())))

    def datos_estado(self):
        return {"estado": self.estado, "desde": self.desde,
                "vacio_desde": int(self.vacio_desde) if self.vacio_desde is not None else None,
                "jugadores": self.jugadores, "minutos": self.cfg["minutos"], "activo": self.cfg["activo"],
                "dormir_a": self.dormir_a()}

    def guardar(self):
        datos = self.datos_estado()
        if datos == self._ultimo_guardado:
            return
        try:
            escribir_en_casa(self.ruta_estado, json.dumps(datos), self.uid, self.gid, 0o644)
            self._ultimo_guardado = datos
        except OSError as e:
            self.log("no se pudo guardar el estado: %s" % e)
        try:
            escribir_atomico(self.ruta_run, json.dumps({
                "pid": os.getpid(), "puerto": self.props["puerto"], "usuario": self.usuario,
                "durmiendo": self.estado == "durmiendo"}), None, None, 0o644)
        except OSError:
            pass

    # --- escucha
    def abrir_escucha(self):
        self.cerrar_escucha()
        host = self.host_escucha if self.host_escucha is not None else (self.props["ip"] or "0.0.0.0")
        try:
            self.escucha = Escucha(self.props["puerto"], host)
            self.log("escuchando en %s:%d" % (host, self.escucha.puerto))
        except OSError as e:
            self.escucha = None
            self.log("no se pudo escuchar en el puerto %d: %s" % (self.props["puerto"], e))

    def cerrar_escucha(self):
        if self.escucha:
            self.escucha.cerrar()
            self.escucha = None

    def entrar_durmiendo(self, motivo=""):
        self.jugadores = 0
        self.vacio_desde = None
        self.lo_despertamos = False
        self.abrir_escucha()
        self.cambiar("durmiendo", motivo)

    # --- acciones
    def cambiando(self):
        """BlockHost esta cambiando el servidor (marca de diario.py) o instalando otro encima (reemplazo.py): de prenderlo se encarga el."""
        for marca in ("cambio-en-curso", "reemplazo.json"):
            try:
                hace = self.reloj() - os.lstat(os.path.join(self.dir_bh, marca)).st_mtime
            except OSError:
                continue
            if abs(hace) < CAMBIO_S:          # si se cerro a la mitad, la marca deja de valer
                return True
        return False

    def dormir_servidor(self):
        if self.cambiando():
            return
        servicio = self.cfg["servicio"]
        self.log("nadie jugando hace %d min: apagando %s" % (self.cfg["minutos"], servicio))
        rc, salida = self.systemctl("stop", servicio + ".service")
        if rc != 0:
            self.log("no se pudo apagar: %s" % salida[:200])
            self.vacio_desde = None
            self.guardar()
            return
        if self.estado_servicio() == "activo":   # alguien lo volvio a prender justo ahora
            self.cambiar("despierto", "prendido de nuevo")
            return
        self.entrar_durmiendo("sin jugadores")

    def despertar(self, motivo, forzar=False):
        ahora = self.reloj()
        if self.cambiando():
            self.log("despertar ignorado (BlockHost esta cambiando el servidor)")
            return False
        if (not forzar and self.ultimo_despertar is not None
                and ahora - self.ultimo_despertar < ESPERA_ENTRE_DESPERTARES):
            self.log("despertar ignorado (hace menos de 1 minuto del anterior)")
            return False
        self.ultimo_despertar = ahora
        self.log("despertando: %s" % motivo)
        self.cerrar_escucha()
        self.lo_despertamos = True
        self.cambiar("despertando", motivo)
        self.systemctl("reset-failed", self.cfg["servicio"] + ".service", timeout=20)   # quita el freno de caidas si estaba puesto
        rc, salida = self.systemctl("start", self.cfg["servicio"] + ".service")
        if rc != 0:
            self.log("no se pudo prender: %s" % salida[:200])
            if self.cfg["activo"]:
                self.entrar_durmiendo("fallo al prender")
            else:
                self.cambiar("apagado", "fallo al prender")
            return False
        self.jugadores = None
        self.proxima_eval = self.reloj() + INTERVALOS["despertando"]
        return True

    def revisar_bandera(self):
        """--soltar (ExecStartPre de Minecraft) pide el puerto: alguien prende Minecraft por fuera."""
        if not os.path.lexists(self.ruta_bandera):
            return
        try:
            os.unlink(self.ruta_bandera)
        except OSError:
            pass
        if self.estado in ("durmiendo", "apagado"):
            self.cerrar_escucha()
            self.lo_despertamos = False
            self.jugadores = None
            self.vacio_desde = None
            self.cambiar("despertando", "Minecraft se prende por fuera")
            self.proxima_eval = self.reloj() + INTERVALOS["despertando"]

    def atender(self, conn):
        r = atender_conexion(conn, self.props["max_jugadores"], self.timeout_conexion, self.cfg["idioma"])
        if r.get("despertar") and self.estado == "durmiendo":
            self.despertar("%s quiere entrar" % r.get("nombre", "alguien")[:32])
        return r

    # --- evaluacion periodica
    def evaluar(self):
        self.recargar()
        ahora = self.reloj()
        act = self.estado_servicio()
        cfg = self.cfg

        if self.estado == "durmiendo":
            if not cfg["activo"]:
                self.despertar("despertador desactivado", forzar=True)
            elif act == "activo":
                self.cerrar_escucha()
                self.visto_desde, self.vacio_desde = ahora, None
                self.cambiar("despierto", "Minecraft prendido por fuera")
            elif self.escucha is None or self.escucha.puerto != self.props["puerto"]:
                self.abrir_escucha()
                self.guardar()
            else:
                self.guardar()
            return

        if self.estado == "despertando":
            n = self.ping(self.host_ping(), self.props["puerto"])
            if n is not None:
                self.jugadores = n
                self.visto_desde, self.vacio_desde = ahora, None
                self.cambiar("despierto", "responde")
            elif (act == "inactivo" and ahora - (self.desde or ahora) >= 60) or ahora - (self.desde or ahora) >= MAX_DESPERTANDO:
                if act == "activo":
                    self.visto_desde, self.vacio_desde = ahora, None
                    self.cambiar("despierto", "sigue sin responder al ping")
                elif self.lo_despertamos and cfg["activo"]:
                    self.entrar_durmiendo("no arranco")
                else:
                    self.cambiar("apagado", "no arranco")
            else:
                self.guardar()
            return

        if act == "inactivo":
            self.jugadores, self.vacio_desde = None, None
            self.cambiar("apagado", "servicio parado" if self.estado == "despierto" else "")
            return
        if act == "transicion":
            return
        if self.estado != "despierto":
            self.visto_desde, self.vacio_desde, self.jugadores = ahora, None, None
            self.cambiar("despierto", "servicio activo")
        n = self.ping(self.host_ping(), self.props["puerto"])
        self.jugadores = n
        self.vacio_desde, apagar = decidir_vacio(ahora, n, self.vacio_desde, self.visto_desde, cfg["minutos"])
        if apagar and cfg["activo"] and not despierto_hasta(self.dir_bh, ahora):
            self.dormir_servidor()
        else:
            self.guardar()

    # --- arranque y bucle
    def iniciar(self):
        try:
            if os.path.lexists(self.ruta_bandera):
                os.unlink(self.ruta_bandera)
        except OSError:
            pass
        self.recargar()
        info = leer_json_dict(self.ruta_run) or {}
        act = self.estado_servicio()
        ahora = self.reloj()
        if act == "activo":
            self.visto_desde = ahora
            self.cambiar("despierto", "inicio")
        elif info.get("durmiendo") is True and self.cfg["activo"]:
            self.entrar_durmiendo("inicio, seguia dormido")
        elif info.get("durmiendo") is True:
            self.despertar("despertador desactivado", forzar=True)
        else:
            self.cambiar("apagado", "inicio")
        self.proxima_eval = self.reloj() + INTERVALOS.get(self.estado, 10)

    def tick(self):
        if self.escucha is not None:
            conn = self.escucha.esperar(0.5)
            if conn is not None:
                self.atender(conn)
        else:
            self.dormir(0.5)
        self.revisar_bandera()
        if self.reloj() >= self.proxima_eval:
            self.evaluar()
            self.proxima_eval = self.reloj() + INTERVALOS.get(self.estado, 10)

    def detener(self, *_):
        self.parar = True

    def correr(self):
        signal.signal(signal.SIGTERM, self.detener)
        signal.signal(signal.SIGINT, self.detener)
        self.log("despertador iniciado para %s" % self.usuario)
        self.iniciar()
        while not self.parar:
            try:
                self.tick()
            except Exception as e:  # nunca morir por un error raro; systemd igual lo reiniciaria
                self.log("error: %s" % e)
                self.dormir(2)
        self.cerrar_escucha()
        self.log("despertador detenido")


# ------------------------------------------------------------------ comandos
def _home_de_usuario(usuario):
    if pwd is None:
        raise KeyError(usuario)
    return pwd.getpwnam(usuario)


def cmd_demonio(usuario):
    if not RE_USUARIO.match(usuario):
        log("usuario invalido")
        return 2
    try:
        pw = _home_de_usuario(usuario)
    except KeyError:
        log("no existe el usuario")
        return 2
    Demonio(usuario, _casa(pw.pw_dir), pw.pw_uid, pw.pw_gid).correr()
    return 0


def cmd_soltar(ruta_run=None, ruta_bandera=None, espera=10.0, vivo=proceso_vivo, libre=puerto_libre):
    """Siempre devuelve 0: nunca debe impedir que Minecraft arranque."""
    ruta_run, ruta_bandera = ruta_run or RUN_INFO, ruta_bandera or BANDERA
    try:
        info = leer_json_dict(ruta_run) or {}
        pid = info.get("pid")
        if not vivo(pid):
            return 0
        puerto = _entero(info.get("puerto"), 1, 65535, PUERTO_DEFECTO, recortar=False)
        try:
            fd = os.open(ruta_bandera, os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
            os.close(fd)
        except OSError:
            return 0
        fin = time.monotonic() + espera
        while time.monotonic() < fin:
            if libre(puerto):
                break
            time.sleep(0.1)
    except Exception:
        pass
    return 0


def _base_usuario():
    aqui = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(aqui) == "BlockHost" and not aqui.startswith(DIR_LIB):
        return os.path.dirname(aqui)
    return os.path.expanduser("~")


def cmd_estado(ejecutar=systemctl_real, ruta_unidad=None, home=None):
    home, ruta_unidad = home or _casa(_base_usuario()), ruta_unidad or RUTA_UNIDAD
    cfg = normalizar_config(leer_json_dict(os.path.join(home, "BlockHost", "config.json")) or {}, home)
    instalado = os.path.exists(ruta_unidad)
    res = {"instalado": instalado, "activo": False, "minutos": cfg["minutos"], "estado": "apagado",
           "desde": None, "vacio_desde": None, "jugadores": None, "faltan_s": None, "seguir": False}
    if not instalado:
        return res
    rc, salida = ejecutar("is-active", NOMBRE_UNIDAD + ".service", timeout=20)
    corriendo = salida.strip() == "active"
    res["activo"] = corriendo and cfg["activo"]
    res["estado"] = "desconocido"
    if not corriendo:
        return res
    e = leer_json_dict(os.path.join(home, "BlockHost", "despertador-estado.json"), 65536) or {}
    if e.get("estado") in ESTADOS:
        res["estado"] = e["estado"]
    for k in ("desde", "vacio_desde", "jugadores"):
        v = e.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
            res[k] = int(v)
    if res["activo"]:
        res["faltan_s"] = faltan_para_dormir(e, os.path.join(home, "BlockHost"), time.time())
        res["seguir"] = "dormir_a" in e            # un despertador de antes no sabe esperar mas
    return res


def _unidad(usuario, servicio):
    return ("[Unit]\n"
            "Description=BlockHost despertador de Minecraft (auto-apagado y encendido al entrar)\n"
            "Wants=network-online.target\n"
            "After=network-online.target %s.service\n\n"
            "[Service]\n"
            "Type=simple\n"
            "ExecStart=%s\n"
            "Restart=on-failure\n"
            "RestartSec=5\n\n"
            "[Install]\n"
            "WantedBy=multi-user.target\n") % (servicio, _yo_con("--demonio", usuario))


def _dropin():
    # "-" = si falla no importa; "+" = corre como root aunque el servicio tenga User=
    # SuccessExitStatus=143: al dormirlo, Java sale por SIGTERM; no es una falla (si no, systemd lo marca "failed")
    return "[Service]\nExecStartPre=-+%s\nSuccessExitStatus=143\n" % _yo_con("--soltar")


def _ruta_dropin(servicio):
    return "/etc/systemd/system/%s.service.d/%s" % (servicio, NOMBRE_DROPIN)


def poner_idioma(carpeta, idioma):
    """En el config.json de esa carpeta de BlockHost. Lo corre el propio usuario: no hace falta root."""
    if idioma not in EN_MINECRAFT:
        raise ValueError("idioma")
    import perfil          # la copia de root no lo tiene al lado: esto solo lo corre la del usuario
    ruta = os.path.join(carpeta, "config.json")
    obj = leer_json_dict(ruta) or {}
    d = obj.get("despertador")
    perfil.escribir_json(ruta, {**obj, "despertador": {**(d if isinstance(d, dict) else {}), "idioma": idioma}})


def _guardar_config_usuario(pw, cambios):
    """Mezcla 'despertador' en config.json del usuario conservando las demas claves."""
    ruta = os.path.join(_casa(pw.pw_dir), "BlockHost", "config.json")
    obj = leer_json_dict(ruta)
    if obj is None:
        obj = {}
    d = obj.get("despertador")
    d = dict(d) if isinstance(d, dict) else {}
    d.update(cambios)
    obj["despertador"] = d
    escribir_en_casa(ruta, json.dumps(obj, indent=2, ensure_ascii=False) + "\n", pw.pw_uid, pw.pw_gid, 0o644)
    return obj


def cmd_instalar(usuario, minutos_txt, ejecutar=systemctl_real):
    if not RE_USUARIO.match(usuario or ""):
        return {"ok": False, "error": "BlockHost no puede usar ese nombre de usuario de Linux."}
    if not re.fullmatch(r"\d{1,4}", minutos_txt or "") or not MIN_MINUTOS <= int(minutos_txt) <= MAX_MINUTOS:
        return {"ok": False, "error": "Escribe un número de minutos entre %d y %d." % (MIN_MINUTOS, MAX_MINUTOS)}
    minutos = int(minutos_txt)
    if not es_root():
        return {"ok": False, "error": "Falta permiso de administrador en la PC del servidor."}
    try:
        pw = _home_de_usuario(usuario)
    except KeyError:
        return {"ok": False, "error": "No existe el usuario %s en esa PC." % usuario}
    casa = _casa(pw.pw_dir)
    cfg = normalizar_config(leer_json_dict(os.path.join(casa, "BlockHost", "config.json")) or {}, casa)
    servicio = cfg["servicio"]
    _, carga = ejecutar("show", "-p", "LoadState", "--value", servicio + ".service", timeout=30)
    if carga.strip() != "loaded":
        return {"ok": False, "error": "No encontré el servidor (%s) en esa PC." % servicio}

    # 1) copia del script en un lugar que solo root puede cambiar
    os.makedirs(DIR_LIB, 0o755, exist_ok=True)
    os.chown(DIR_LIB, 0, 0)
    os.chmod(DIR_LIB, 0o755)
    origen = os.path.realpath(os.path.abspath(__file__))
    if origen != os.path.realpath(RUTA_LIB):
        with open(origen, "rb") as f:
            codigo = f.read()
        escribir_atomico(RUTA_LIB, codigo.decode("utf-8"), 0, 0, 0o755)
    # 2) unidad y drop-in
    escribir_atomico(RUTA_UNIDAD, _unidad(usuario, servicio), 0, 0, 0o644)
    ruta_dropin = _ruta_dropin(servicio)
    os.makedirs(os.path.dirname(ruta_dropin), 0o755, exist_ok=True)
    escribir_atomico(ruta_dropin, _dropin(), 0, 0, 0o644)
    # 3) config del usuario
    _guardar_config_usuario(pw, {"activo": True, "minutos": minutos})
    # 4) systemd
    rc, salida = ejecutar("daemon-reload", timeout=60)
    if rc != 0:
        return {"ok": False, "error": "No se pudo activar el servidor dormido: " + salida[:200]}
    _, act = ejecutar("is-active", NOMBRE_UNIDAD + ".service", timeout=20)
    rc, salida = ejecutar("enable", NOMBRE_UNIDAD + ".service", timeout=60)
    if rc != 0:
        return {"ok": False, "error": "No se pudo activar el servidor dormido: " + salida[:200]}
    rc, salida = ejecutar("restart" if act.strip() == "active" else "start", NOMBRE_UNIDAD + ".service", timeout=60)
    if rc != 0:
        return {"ok": False, "error": "No se pudo activar el servidor dormido: " + salida[:200]}
    return {"ok": True, "mensaje": "Listo: el servidor se apaga tras %d minutos sin nadie." % minutos}


def _usuario_instalado(ruta_unidad=None):
    texto = leer_texto_seguro(ruta_unidad or RUTA_UNIDAD, 65536) or ""
    m = re.search(r"--demonio\s+(\S+)", texto)
    if m and RE_USUARIO.match(m.group(1)):
        return m.group(1)
    u = os.environ.get("SUDO_USER", "")
    return u if RE_USUARIO.match(u) else None


def _otro_despertador():
    """Otro servidor de esta PC tambien se duerme: el programa que comparten no se borra."""
    try:
        nombres = os.listdir(os.path.dirname(RUTA_UNIDAD))
    except OSError:
        return False
    return any(re.fullmatch(r"blockhost-despertador(-[a-z0-9-]+)?\.service", n) for n in nombres if n != NOMBRE_UNIDAD + ".service")


def cmd_desinstalar(ejecutar=systemctl_real):
    if not es_root():
        return {"ok": False, "error": "Falta permiso de administrador en la PC del servidor."}
    usuario = _usuario_instalado()
    pw = None
    if usuario:
        try:
            pw = _home_de_usuario(usuario)
        except KeyError:
            pw = None
    if pw:
        casa = _casa(pw.pw_dir)
        cfg = normalizar_config(leer_json_dict(os.path.join(casa, "BlockHost", "config.json")) or {}, casa)
    else:
        cfg = normalizar_config({}, "/root")
    servicio = cfg["servicio"]
    # primero parar el demonio: con SIGTERM suelta el puerto sin tocar Minecraft
    ejecutar("disable", "--now", NOMBRE_UNIDAD + ".service", timeout=60)
    info = leer_json_dict(RUN_INFO) or {}
    estado_usuario = (leer_json_dict(os.path.join(casa, "BlockHost", "despertador-estado.json")) or {}) if pw else {}
    dormido = info.get("durmiendo") is True or estado_usuario.get("estado") == "durmiendo"
    for ruta in (RUTA_UNIDAD, _ruta_dropin(servicio), RUN_INFO, BANDERA, *([] if _otro_despertador() else [RUTA_LIB])):
        try:
            os.unlink(ruta)
        except OSError:
            pass
    for carpeta in (os.path.dirname(_ruta_dropin(servicio)), DIR_LIB):
        try:
            os.rmdir(carpeta)       # solo si quedo vacia
        except OSError:
            pass
    ejecutar("daemon-reload", timeout=60)
    error = None
    if dormido:
        _, act = ejecutar("is-active", servicio + ".service", timeout=20)
        if act.strip() not in ("active", "activating", "reloading"):
            rc, salida = ejecutar("start", servicio + ".service")
            if rc != 0:
                error = "El servidor dormido se desactivó, pero Minecraft no prendió: " + salida[:200]
    if pw:
        try:
            _guardar_config_usuario(pw, {"activo": False})
            borrar_en_casa(os.path.join(casa, "BlockHost", "despertador-estado.json"))
        except OSError:
            pass
    if error:
        return {"ok": False, "error": error}
    return {"ok": True, "mensaje": "Listo: el servidor ya no se apaga solo." + (" Minecraft se está prendiendo." if dormido else "")}


LARGO = {"--estado": 1, "--seguir": 1, "--idioma": 2, "--instalar": 3, "--desinstalar": 1, "--soltar": 1, "--demonio": 2}


def main(argv):
    try:
        if argv and len(argv) == LARGO.get(argv[0], 0) + 1:          # el ultimo dice cual servidor
            usar(argv[-1])
            argv = argv[:-1]
        if argv == ["--estado"]:
            print(json.dumps(cmd_estado()))
            return 0
        if argv == ["--seguir"]:
            print(json.dumps({"ok": True, "hasta": seguir_despierto(os.path.join(_casa(_base_usuario()), "BlockHost"))}))
            return 0
        if len(argv) == 2 and argv[0] == "--idioma":
            poner_idioma(os.path.join(_casa(_base_usuario()), "BlockHost"), argv[1])
            print(json.dumps({"ok": True}))
            return 0
        if len(argv) == 3 and argv[0] == "--instalar":
            r = cmd_instalar(argv[1], argv[2])
        elif argv == ["--desinstalar"]:
            r = cmd_desinstalar()
        elif argv == ["--soltar"]:
            return cmd_soltar()
        elif len(argv) == 2 and argv[0] == "--demonio":
            return cmd_demonio(argv[1])
        else:
            r = {"ok": False, "error": "Uso: --estado | --seguir | --idioma IDIOMA | --instalar USUARIO MINUTOS | --desinstalar | --soltar | --demonio USUARIO, y al final el ID si no es el primero"}
        print(json.dumps(r))
        return 0 if r.get("ok") else 1
    except Exception as e:
        if argv[:1] == ["--soltar"]:
            return 0
        if argv[:1] == ["--estado"]:
            print(json.dumps({"instalado": False, "activo": False, "minutos": MINUTOS_DEFECTO,
                              "estado": "desconocido", "desde": None, "vacio_desde": None, "jugadores": None}))
            return 0
        print("%s: %s" % (type(e).__name__, str(e)[:200]), file=sys.stderr)
        print(json.dumps({"ok": False, "error": "Algo salió mal. Prueba otra vez."}))
        return 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
