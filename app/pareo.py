"""Emparejamiento por codigo de 6 numeros (SPAKE2 ligado a la huella TLS) y
credenciales por PC. No importa `servidor` (ver restricciones del plan)."""
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.x509.oid import NameOID
from spake2 import SPAKE2_A, SPAKE2_B

ID_CONTROLADOR = b"blockhost-controlador"
ID_AGENTE = b"blockhost-agente"
VIDA_CODIGO_S = 300
MAX_FALLOS = 3
BLOQUEO_S = 600           # una PC que falla MAX_FALLOS veces no puede probar mas codigos durante este rato
ESPERA_FALLO_S = 1.0


# ---------- permisos / JSON ----------
def _solo_usuario(ruta) -> bool:
    """Windows: icacls (en POSIX los archivos ya nacen 0o600). False si no se pudo."""
    try:
        if sys.platform.startswith("win"):
            r = subprocess.run(["icacls", ruta, "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME')}:F"],
                               capture_output=True, creationflags=0x08000000)
            return r.returncode == 0
        os.chmod(ruta, 0o600)
        return True
    except Exception:
        return False


def _escribir_secreto(ruta, datos: bytes) -> bool:
    """Escritura atomica; True si los permisos de solo-usuario quedaron aplicados."""
    tmp = ruta + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(datos)
        f.flush()
        os.fsync(f.fileno())
    ok = _solo_usuario(tmp)
    os.replace(tmp, ruta)
    return ok


def _guardar_json_privado(ruta, obj) -> bool:
    """Como _guardar_json, pero si no quedan los permisos de solo-usuario no cambia nada: el archivo de antes sigue entero."""
    tmp = ruta + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())
    if not _solo_usuario(tmp):
        os.remove(tmp)
        return False
    os.replace(tmp, ruta)
    return True


def _leer_json(ruta, defecto):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def _guardar_json(ruta, obj):
    return _escribir_secreto(ruta, json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8"))


# ---------- certificado ----------
def huella(cert_pem: bytes) -> str:
    cert = x509.load_pem_x509_certificate(cert_pem)
    return hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest().lower()


def generar_certificado(carpeta: str):
    """-> (ruta_cert, ruta_llave, huella). Crea EC P-256 autofirmado solo si falta."""
    os.makedirs(carpeta, exist_ok=True)
    rc = os.path.join(carpeta, "agente-cert.pem")
    rl = os.path.join(carpeta, "agente-llave.pem")
    if not (os.path.exists(rc) and os.path.exists(rl)):
        llave = ec.generate_private_key(ec.SECP256R1())
        nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "BlockHost")])
        ahora = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre)
                .public_key(llave.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(ahora - datetime.timedelta(days=1))
                .not_valid_after(ahora + datetime.timedelta(days=3650))
                .sign(llave, hashes.SHA256()))
        _escribir_secreto(rl, llave.private_bytes(serialization.Encoding.PEM,
                                                  serialization.PrivateFormat.PKCS8,
                                                  serialization.NoEncryption()))
        _escribir_secreto(rc, cert.public_bytes(serialization.Encoding.PEM))
    with open(rc, "rb") as f:
        return rc, rl, huella(f.read())


# ---------- codigo ----------
def normalizar_codigo(texto):
    t = re.sub(r"[\s-]", "", texto or "")
    return t if re.fullmatch(r"[0-9]{6}", t) else None


class Codigos:
    fin = ""                              # como acabo el ultimo: "vencido", "quemado" (3 fallos) o "usado"

    def __init__(self, ahora=time.time):
        self._ahora = ahora
        self._codigo = None
        self._vence = 0.0
        self._fallos = 0
        self._lock = threading.Lock()

    def nuevo(self, vida=None) -> str:
        with self._lock:
            self._codigo = f"{secrets.randbelow(1000000):06d}"
            self._vence = self._ahora() + (vida or VIDA_CODIGO_S)
            self._fallos, self.fin = 0, ""
            return self._codigo

    def _vigente(self):
        if self._codigo is not None and self._ahora() >= self._vence:
            self._codigo, self.fin = None, "vencido"
        return self._codigo

    def vigente(self):
        with self._lock:
            return self._vigente()

    def restante_s(self) -> int:
        with self._lock:
            if self._vigente() is None:
                return 0
            return max(0, int(self._vence - self._ahora()))

    def fallo(self, esperar=True) -> None:
        """Cuenta un intento fallido. esperar=False: quien llama hace la espera (fuera de su propio lock)."""
        with self._lock:
            if self._codigo is not None:
                self._fallos += 1
                if self._fallos >= MAX_FALLOS:
                    self._codigo, self.fin = None, "quemado"
        if esperar:
            time.sleep(ESPERA_FALLO_S)   # frena la fuerza bruta

    def usar(self) -> None:
        with self._lock:
            self._codigo, self.fin = None, "usado"


class IntentosPorPC:
    """Fallos por direccion: quien se equivoca MAX_FALLOS veces en BLOQUEO_S no puede seguir probando, aunque se abra
    un codigo nuevo."""
    MAX_DIRECCIONES = 1000

    def __init__(self, ahora=time.time):
        self._ahora = ahora
        self._fallos = {}                    # direccion -> horas de sus fallos
        self._lock = threading.Lock()

    def _limpiar(self):
        limite = self._ahora() - BLOQUEO_S
        self._fallos = {d: v for d, v in ((d, [h for h in horas if h > limite]) for d, horas in self._fallos.items()) if v}

    def bloqueada(self, direccion) -> bool:
        with self._lock:
            self._limpiar()
            return len(self._fallos.get(direccion, ())) >= MAX_FALLOS

    def fallo(self, direccion) -> None:
        with self._lock:
            self._limpiar()
            if direccion in self._fallos or len(self._fallos) < self.MAX_DIRECCIONES:
                self._fallos.setdefault(direccion, []).append(self._ahora())

    def bien(self, direccion) -> None:
        with self._lock:
            self._fallos.pop(direccion, None)


# ---------- SPAKE2 ----------
def _hkdf(k: bytes, info: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(k)


def _prueba(k_prueba: bytes, lado: bytes, h: str) -> bytes:
    return hmac.new(k_prueba, lado + h.encode("ascii"), hashlib.sha256).digest()


class _Cifrado:
    def __init__(self):
        self._k_cifra = None
        self._k_prueba = None

    def _claves(self, k):
        self._k_prueba = _hkdf(k, b"prueba")
        self._k_cifra = _hkdf(k, b"cifra")

    def cifrar(self, datos: bytes) -> bytes:
        nonce = os.urandom(12)
        return nonce + AESGCM(self._k_cifra).encrypt(nonce, datos, None)

    def descifrar(self, datos: bytes) -> bytes:
        return AESGCM(self._k_cifra).decrypt(datos[:12], datos[12:], None)


class PareoAgente(_Cifrado):
    def __init__(self, codigo: str, huella: str):
        super().__init__()
        self._huella = huella
        self._sp = SPAKE2_B(codigo.encode("ascii"), idA=ID_CONTROLADOR, idB=ID_AGENTE)
        self._msg = self._sp.start()

    def paso1(self, msg_c: bytes) -> bytes:
        self._claves(self._sp.finish(msg_c))
        return self._msg

    def confirmar(self, prueba_c: bytes):
        k, self._k_prueba = self._k_prueba, None   # un solo intento por pareo
        if k is None:
            return None
        if not hmac.compare_digest(prueba_c, _prueba(k, b"c", self._huella)):
            self._k_cifra = None
            return None
        return _prueba(k, b"s", self._huella)


class PareoControlador(_Cifrado):
    def __init__(self, codigo: str):
        super().__init__()
        self._sp = SPAKE2_A(codigo.encode("ascii"), idA=ID_CONTROLADOR, idB=ID_AGENTE)
        self._huella = None

    def paso1(self) -> bytes:
        return self._sp.start()

    def paso2(self, msg_s: bytes, huella_vista: str) -> bytes:
        self._claves(self._sp.finish(msg_s))
        self._huella = huella_vista
        return _prueba(self._k_prueba, b"c", huella_vista)

    def verificar(self, prueba_s: bytes) -> bool:
        if prueba_s is None or self._huella is None:
            return False
        return hmac.compare_digest(prueba_s, _prueba(self._k_prueba, b"s", self._huella))


# ---------- PCs con acceso (lado agente) ----------
def _sha(cred: str) -> str:
    return hashlib.sha256(cred.encode("utf-8")).hexdigest()


class PCsConAcceso:
    def __init__(self, ruta: str):
        self.ruta = ruta
        self._lock = threading.Lock()

    def _cargar(self):
        d = _leer_json(self.ruta, [])
        return d if isinstance(d, list) else []

    def agregar(self, id_pc: str, nombre: str, permiso: str = "dueno", puede=(), dura=0) -> str:
        cred = secrets.token_urlsafe(32)
        self.agregar_hash(id_pc, nombre, _sha(cred), permiso, puede, dura)
        return cred

    def agregar_hash(self, id_pc, nombre, huella_cred, permiso, puede=(), dura=0) -> None:
        """La credencial ya la tiene esa PC (se le mando cifrada al dar el codigo). `dura`: segundos de acceso, 0 = sin fin."""
        ahora = int(time.time())
        with self._lock:
            pcs = [p for p in self._cargar() if p.get("id") != id_pc]
            pcs.append({"id": id_pc, "nombre": nombre, "hash": huella_cred, "desde": ahora, "visto": ahora, "permiso": permiso, "puede": list(puede),
                        **({"vence": ahora + dura} if dura else {})})
            _guardar_json(self.ruta, pcs)

    def _de(self, credencial: str):
        if not credencial:
            return None
        h = _sha(credencial)
        with self._lock:
            encontrada = None
            for p in self._cargar():   # recorre todas: tiempo constante respecto a cual coincide
                if isinstance(p.get("hash"), str) and hmac.compare_digest(p["hash"], h):
                    encontrada = p
        return dict(encontrada) if encontrada else None

    def validar(self, credencial: str):
        """La PC de esa credencial, o None si no la hay o si ahora no puede entrar (ver por_que_no)."""
        pc = self._de(credencial)
        return None if pc is None or self._cerrada(pc) else pc

    def por_que_no(self, credencial: str) -> str:
        """Para quien trae una credencial buena que ahora no sirve: "pausa" o "vencida". Si no se conoce, ""."""
        pc = self._de(credencial)
        return self._cerrada(pc) if pc else ""

    @staticmethod
    def _cerrada(pc) -> str:
        if pc.get("vence") and not (isinstance(pc["vence"], (int, float)) and time.time() < pc["vence"]):
            return "vencida"
        return "pausa" if pc.get("pausada") else ""

    def cerradas(self):
        """Los ids que ahora no pueden entrar."""
        return {p.get("id") for p in self._cargar() if self._cerrada(p)}

    def lista(self):
        with self._lock:
            # sin "permiso": PCs de antes de que hubiera permisos, que ya podian hacer todo
            return [{**{k: p.get(k) for k in ("id", "nombre", "desde", "visto")}, "permiso": p.get("permiso", "dueno"), "pausada": bool(p.get("pausada")),
                 "vence": p.get("vence") or 0, "vencida": self._cerrada(p) == "vencida",
                 **({"puede": p.get("puede") or []} if p.get("permiso") == "medida" else {})} for p in self._cargar()]

    def _cambiar(self, id_pc: str, **datos) -> bool:
        with self._lock:
            pcs = self._cargar()
            if not any(p.get("id") == id_pc for p in pcs):
                return False
            _guardar_json(self.ruta, [{**p, **datos} if p.get("id") == id_pc else p for p in pcs])
            return True

    def poner_permiso(self, id_pc: str, permiso: str, puede=()) -> bool:
        return self._cambiar(id_pc, permiso=permiso, puede=list(puede), **({"vence": 0} if permiso == "dueno" else {}))      # un dueno no tiene fin

    def pausar(self, id_pc: str, si: bool) -> bool:
        return self._cambiar(id_pc, pausada=si)

    def quitar(self, id_pc: str) -> bool:
        with self._lock:
            pcs = self._cargar()
            nuevas = [p for p in pcs if p.get("id") != id_pc]
            if len(nuevas) == len(pcs):
                return False
            _guardar_json(self.ruta, nuevas)
            return True

    def tocar(self, id_pc: str) -> None:
        with self._lock:
            pcs = self._cargar()
            for p in pcs:
                if p.get("id") == id_pc:
                    p["visto"] = int(time.time())
                    _guardar_json(self.ruta, pcs)
                    return


# ---------- servidores conocidos (lado controlador) ----------
class ServidoresConocidos:
    def __init__(self, ruta: str):
        self.ruta = ruta
        self._lock = threading.Lock()

    def _cargar(self):
        d = _leer_json(self.ruta, [])
        return d if isinstance(d, list) else []

    def guardar(self, d: dict) -> None:
        with self._lock:
            todos = [s for s in self._cargar() if s.get("id") != d["id"]]
            todos.append({k: d.get(k) for k in ("id", "nombre", "huella", "ip", "puerto", "credencial", "macs")})
            _guardar_json(self.ruta, todos)

    def obtener(self, id_agente: str):
        with self._lock:
            return next((dict(s) for s in self._cargar() if s.get("id") == id_agente), None)

    def lista(self):
        with self._lock:
            return [{k: v for k, v in s.items() if k != "credencial"} for s in self._cargar()]

    def actualizar_ip(self, id_agente: str, ip: str, puerto: int) -> None:
        with self._lock:
            todos = self._cargar()
            for s in todos:
                if s.get("id") == id_agente:
                    s["ip"], s["puerto"] = ip, puerto
                    _guardar_json(self.ruta, todos)
                    return

    def quitar(self, id_agente: str) -> bool:
        with self._lock:
            todos = self._cargar()
            nuevos = [s for s in todos if s.get("id") != id_agente]
            if len(nuevos) == len(todos):
                return False
            _guardar_json(self.ruta, nuevos)
            return True
