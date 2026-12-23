"""BlockHost en segundo plano en la PC del servidor ("agente").

Sirve las mismas /api/* de siempre sobre TLS en la red local a las PCs emparejadas
(cabecera X-BlockHost-Credencial) y empareja PCs nuevas con un codigo de 6 numeros.
No importa `servidor`: `servidor.py --agente` llama a main_agente(sys.modules[__name__]).
"""
import base64
import binascii
import io
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import sys
import threading
import time
import unicodedata
import urllib.parse
import uuid

import pareo
import permisos
import privada as red_privada
import raiz_cliente
from descubrir import PUERTO_TLS, Anunciador
from puerta import CabeceraConTope, Entrada, ServidorAgente, contexto_tls, cortar
from red_conocida import RedDeCasa

CABECERA = "X-BlockHost-Credencial"
ID_LOCAL = "local"                               # la credencial de la propia PC (agente-local.json)
PUERTOS_RESERVA = range(25592, 25600)            # si 25590 esta ocupado
ID_PC_OK = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
MAC_OK = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
MAX_CUERPO_PAREO = 8192
MAX_SESIONES = 64                                # pareos a medio hacer
VIDA_SESION_S = 120
ESPERA_S = 60                                    # con acceso: cuanto puede quedarse callada una conexion
VIDA_INVITACION_S = 600                          # lo que dura el codigo de una invitacion, y despues lo que se espera a que el dueno acepte
VIDA_RECHAZO_S = 600                             # cuanto se recuerda, para decirselo a la otra PC
MAX_SESIONES_POR_PC = 8                          # pareos a medio hacer de una sola direccion
TOCAR_CADA_S = 300                               # "ultima vez vista" se guarda como mucho cada 5 min
ACTUALIZAR_CADA_S = 6 * 3600
PRIMERA_REVISION_S = 600
SOLO_DUENO = "Eso solo lo puede hacer el dueño del servidor."
OTRA_RED = "Esta PC está en una red que no es la tuya, así que nadie más puede controlarla."


# ---------- datos de esta PC ----------
def _identidad(datos):
    """DATOS/agente.json: id fijo (uuid4 hex) y nombre visible (nombre de la PC)."""
    ruta = os.path.join(datos, "agente.json")
    d = pareo._leer_json(ruta, {})
    d = d if isinstance(d, dict) else {}
    id_ok = isinstance(d.get("id"), str) and re.fullmatch(r"[0-9a-f]{32}", d["id"])
    nuevo = {"id": d["id"] if id_ok else uuid.uuid4().hex, "nombre": socket.gethostname()}
    if nuevo != d:
        pareo._guardar_json(ruta, nuevo)
    return nuevo


def macs_propias():
    """Direcciones MAC de esta PC (para prenderla con Wake-on-LAN), activas primero."""
    try:
        import psutil
        direcciones, estados = psutil.net_if_addrs(), psutil.net_if_stats()
    except Exception:
        return []
    macs, vistas = [], set()
    for nombre, lista in direcciones.items():
        for a in lista:
            if a.family != psutil.AF_LINK:
                continue
            mac = str(a.address).replace("-", ":").lower()
            if not MAC_OK.match(mac) or mac == "00:00:00:00:00:00" or mac in vistas:
                continue
            vistas.add(mac)
            st = estados.get(nombre)
            macs.append({"interfaz": nombre[:40], "mac": mac, "activa": bool(st and st.isup),
                         "wifi": bool(re.search(r"wi-?fi|wlan|wireless|inal", nombre, re.I))})
    macs.sort(key=lambda m: not m["activa"])
    return macs[:6]                       # la respuesta de descubrimiento tiene que caber en un paquete chico


def info_anuncio(app, estado):
    """Lo que el agente contesta a las busquedas de la red local."""
    return {"id": estado["id"], "nombre": estado["nombre"], "puerto": estado["puerto"], "version": app.VERSION,
            "codigo_abierto": estado["codigos"].vigente() is not None, "macs": macs_propias()}


def contestar_busqueda(app, estado, ip):
    """Lo que se le dice a quien pregunta desde esa direccion, o None: por la red privada, solo con su interruptor; en lo demas, solo en casa."""
    red = estado["privada"]
    if red and red.es_de_ella("", ip):
        if not red.activa:
            return None
        info = info_anuncio(app, estado)
        return {**{k: v for k, v in info.items() if k != "macs"}, "codigo_abierto": info["codigo_abierto"] and estado["oferta"]["aceptar"]}
    return info_anuncio(app, estado) if not estado["casa"] or estado["casa"].en_casa() else None


def nombre_limpio(nombre):
    """El nombre que dice tener otra PC, para enseñarlo: sin letras disfrazadas (NFKC), sin controles y sin montones de marcas (hay idiomas que usan dos)."""
    limpio, marcas = "", 2
    for c in unicodedata.normalize("NFKC", nombre[:256]):
        marcas = marcas + 1 if unicodedata.category(c).startswith("M") else 0
        if c.isprintable() and marcas <= 2:
            limpio += c
    return " ".join(limpio.split())[:64]


class Conexiones:
    """Las peticiones que estan corriendo, por PC: al pausar o quitar a alguien se cortan en ese momento."""
    def __init__(self):
        self._de, self._lock = {}, threading.Lock()          # id -> {conexion: su ruta}

    def entrar(self, id_pc, sock, ruta):
        with self._lock:
            self._de.setdefault(id_pc, {})[sock] = ruta

    def salir(self, id_pc, sock):
        with self._lock:
            suyas = self._de.get(id_pc, {})
            suyas.pop(sock, None)
            if not suyas:
                self._de.pop(id_pc, None)

    def ids(self):
        with self._lock:
            return set(self._de)

    def cortar(self, id_pc, salvo=None, sigue=lambda ruta: False):
        with self._lock:
            suyas = [s for s, ruta in self._de.get(id_pc, {}).items() if s is not salvo and not sigue(ruta)]
        for s in suyas:
            cortar(s)


def _b64(b):
    return base64.b64encode(b).decode("ascii")


def _de_b64(t):
    if not isinstance(t, str) or len(t) > 4096:
        raise ValueError
    return base64.b64decode(t, validate=True)


# La contrasena de Linux de UNA peticion: vive solo en este hilo mientras dura la peticion y se borra al terminar.
_PETICION = threading.local()
MAX_PW_ROOT = 256


def _caja():
    return getattr(_PETICION, "caja", None)


def _clase_manejador(app, estado):
    def en_casa():
        return estado["casa"] is None or estado["casa"].en_casa()

    def _como_va(cred):
        """Una PC que ya puso bien su codigo y todavia no entra: "espera" (falta que el dueno la acepte), "rechazada" o ""."""
        ahora, h, como = time.time(), hashlib.sha256(cred.encode("utf-8", "replace")).hexdigest(), ""
        with estado["lock"]:
            for k in [k for k, p in estado["piden"].items() if ahora > p["hasta"] + VIDA_RECHAZO_S]:
                del estado["piden"][k]
            for p in estado["piden"].values():
                if hmac.compare_digest(p["hash"], h):
                    como = "rechazada" if p["no"] or ahora > p["hasta"] else "espera"
        return como

    class ManejadorAgente(app.Manejador):
        """El Manejador de siempre, pero con la credencial de PC en lugar del token + Host/Origin."""
        timeout = None                    # el de la puerta mientras es un extrano, y ESPERA_S despues
        _quien = None                     # id de la PC que llama ("local" = esta PC), o None
        _permiso = None                   # lo que puede hacer (permisos.py)
        _medida = ()                      # y, si es a medida, sus interruptores
        _pc = ""                          # su nombre
        _bien = True                      # si la accion salio bien (para "Quien hizo que")
        _anotadas = ()                    # con que ids esta en estado["conexiones"]

        def setup(self):
            super().setup()
            self._lugar = self.connection.lugar
            self.rfile.close()
            self._entero = io.BufferedReader(Entrada(self._lugar))
            self.rfile = CabeceraConTope(self._entero)

        def _identificada(self):
            self.server.lugares.identificada(self._lugar)
            self.connection.settimeout(ESPERA_S)

        def finish(self):
            self.rfile = self._entero
            super().finish()

        def parse_request(self):
            bien = super().parse_request()
            self.rfile = self._entero         # las cabeceras ya cupieron; el cuerpo tiene su propio limite
            return bien

        def handle(self):
            try:
                super().handle()
            finally:
                for id_pc in self._anotadas:
                    estado["conexiones"].salir(id_pc, self.connection)

        def log_message(self, *a):
            pass

        def _permitido(self):
            return True

        def _api_ok(self):
            return self._quien is not None

        def _json(self, datos, codigo=200):
            """Respuestas del Manejador de siempre: si la peticion pidio la contrasena de Linux, se avisa.
            Siempre con 200 (aunque la accion haya lanzado una excepcion): asi el panel abre el cuadro de contrasena."""
            caja = _caja()
            if isinstance(datos, dict):
                self._bien = codigo == 200 and datos.get("ok") is not False
                if self.path.split("?")[0] == "/api/sesion":
                    datos = {**datos, **self._mi_permiso()}
                elif self.path.split("?")[0] == "/api/paso" and self._permiso in (permisos.MIRAR, permisos.MEDIDA):
                    datos = {**datos, "casa": ""}          # con la entrada cerrada, la direccion de la casa no es para todos
            if caja and caja["pide"] and isinstance(datos, dict):
                datos = {k: v for k, v in datos.items() if k != "error"}
                datos.update({"ok": False, "pide_pw_root": True})
                datos.setdefault("mensaje", raiz_cliente.PIDE_PW)
                if caja["mala"]:
                    datos["error"] = raiz_cliente.PW_MALA
                codigo = 200
            super()._json(datos, codigo)

        def _enviar(self, datos, codigo=200):
            b = json.dumps(datos, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(b)

        def _autenticar(self):
            cred = self.headers.get(CABECERA) or ""
            if not cred or len(cred) > 200:
                return None
            if hmac.compare_digest(cred.encode("utf-8"), estado["credencial_local"].encode("utf-8")):
                self._permiso, self._pc = permisos.DUENO, estado["nombre"]
                self._identificada()
                return ID_LOCAL
            if not self.server._se_atiende(self.connection.getsockname()[0], self.client_address[0]):          # apagaron "Desde otra casa" con esta conexion abierta
                return None
            pc = estado["pcs"].validar(cred)
            if pc and pc["id"] not in self._anotadas:      # primero se anota y luego se vuelve a mirar: si la pausan en medio, o se corta o no pasa
                self._anotadas = (*self._anotadas, pc["id"])
                estado["conexiones"].entrar(pc["id"], self.connection, self.path.split("?")[0])
                pc = estado["pcs"].validar(cred)
            if not pc:
                return None
            self._permiso, self._medida, self._pc = pc.get("permiso", permisos.DUENO), pc.get("puede") or (), str(pc.get("nombre") or "")
            self._identificada()
            ahora = time.time()
            if ahora - estado["visto"].get(pc["id"], 0) > TOCAR_CADA_S:
                estado["visto"][pc["id"]] = ahora
                estado["pcs"].tocar(pc["id"])
            return pc["id"]

        def _sin_acceso(self):
            self.server.lugares.desconocer(self.client_address[0])
            cred = (self.headers.get(CABECERA) or "")[:200]
            motivo = estado["pcs"].por_que_no(cred) or _como_va(cred)
            if motivo:                        # es alguien conocido: que alcance a leer por que no entra
                self._tirar_cuerpo()
            return self._enviar({"error": "sin_acceso", **({"motivo": motivo} if motivo else {})}, 401)

        def _mi_permiso(self):
            """Lo que esta PC puede, para su pantalla. Un BlockHost de antes no conoce "A medida": para el es solo mirar."""
            if self._permiso == permisos.MEDIDA:
                return {"permiso": permisos.MIRAR, "medida": list(self._medida)}
            return {"permiso": self._permiso if self._permiso in permisos.PERMISOS else permisos.MIRAR}

        def _no_puede(self, ruta, tipo=None):
            """True (y ya contesto) si el permiso de esta PC no alcanza."""
            if permisos.puede(self._permiso, ruta, tipo, self._medida):
                return False
            if tipo is None:                  # con una accion ya se leyo
                self._tirar_cuerpo()
            texto = "Tu PC no tiene permiso para esto. Pídeselo al dueño del servidor." if self._permiso == permisos.MEDIDA else \
                f"Tu PC tiene permiso de {permisos.NOMBRES.get(self._permiso, 'Solo mirar')}. Pídele esto al dueño del servidor."
            self._enviar({"ok": False, "error": texto, "mensaje": texto, "sin_permiso": True}, 403)
            return True

        def _anotar_quien(self, tipo, datos=None, bien=True):
            estado["bitacora"].anotar(self._quien, self._pc, tipo, datos, bien)

        def _tirar_cuerpo(self):
            """Contestar sin leer lo que mando corta la conexion en Windows, y la otra PC no alcanza a ver que tiene que esperar."""
            largo = self.headers.get("Content-Length") or ""
            if largo.isdecimal() and int(largo) <= MAX_CUERPO_PAREO:
                self.rfile.read(int(largo))

        def _cuerpo(self, maximo):
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                raise ValueError
            largo = int(self.headers.get("Content-Length") or 0)
            if largo < 0 or largo > maximo:
                raise ValueError
            d = json.loads(self.rfile.read(largo) or b"{}")
            if not isinstance(d, dict):
                raise ValueError
            return d

        # ----- GET -----
        def do_GET(self):
            ruta = self.path.split("?")[0]
            if not ruta.startswith("/api/"):
                return self._enviar({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
            self._quien = self._autenticar()
            if self._quien is None:
                return self._sin_acceso()
            if self._no_puede(ruta):
                return None
            if ruta == "/api/agente/bitacora":
                de = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("de") or [None])[0]
                return self._enviar({"lineas": estado["bitacora"].ultimas(de=de), "personas": estado["bitacora"].personas(), "yo": self._quien})
            if ruta == "/api/agente/pcs":
                return self._enviar({"pcs": estado["pcs"].lista(), "yo": self._quien})
            if ruta == "/api/agente/invitacion":
                return self._invitacion()
            if ruta == "/api/agente/red":
                return self._enviar({"casa": en_casa()})
            if ruta == "/api/agente/privada" and estado["privada"]:
                return self._enviar(red_privada.para_ver(estado["privada"]))
            if ruta == "/api/agente/bajar":
                return self._bajar()
            if ruta == "/api/botones":
                return self._enviar(app.ver_botones(self._para_botones()))
            return super().do_GET()

        def _para_botones(self):
            """Con la consola a medida se tocan los mismos botones que un Ayudante: los que marco el dueno."""
            return permisos.AYUDANTE if self._permiso == permisos.MEDIDA and permisos.BOTONES in permisos.grupos(self._permiso, self._medida) else self._permiso

        def _bajar(self):
            if self._de_otro_servidor("/api/agente/bajar"):
                return None
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            archivo = (q.get("archivo") or [""])[0]
            if not app.RESPALDO_OK.fullmatch(archivo):
                return self._enviar({"error": "Ese respaldo no es válido. Elige otro de la lista."}, 400)
            ruta_de = getattr(app.SESION, "_ruta", None)
            if ruta_de is None:
                return self._enviar({"error": "Desde aquí no se puede copiar el respaldo. Hazlo en la PC del servidor."}, 400)
            try:
                f = open(ruta_de(app.SESION.en_casa("respaldos", archivo)), "rb")
            except OSError:
                return self._enviar({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
            with f:
                if q.get("huella"):
                    return self._enviar({"huella": hashlib.file_digest(f, "sha256").hexdigest()})
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                shutil.copyfileobj(f, self.wfile, 1 << 20)

        # ----- POST -----
        def _largo_ok(self):
            """Un Content-Length negativo o que no es un numero no se lee: leer -1 bytes esperaria hasta que la otra punta cierre."""
            texto = (self.headers.get("Content-Length") or "0").strip()
            return texto.isascii() and texto.isdecimal()

        def _sacar_pw_root(self):
            """Saca "pw_root" del cuerpo (antes de que nadie mas lo lea) y lo deja solo en el hilo de esta peticion."""
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return
            largo = int(self.headers.get("Content-Length") or 0)
            if largo <= 0 or largo > permisos.MAX_ACCION:
                return
            crudo = self.rfile.read(largo)
            try:
                d = json.loads(crudo)
            except ValueError:
                d = None
            if isinstance(d, dict) and "pw_root" in d:
                pw = d.pop("pw_root")
                if isinstance(pw, str) and 0 < len(pw) <= MAX_PW_ROOT and "\n" not in pw and "\r" not in pw:
                    _PETICION.caja["pw"] = pw
                crudo = json.dumps(d).encode("utf-8")
                del self.headers["Content-Length"]
                self.headers["Content-Length"] = str(len(crudo))
            self.rfile = io.BytesIO(crudo)

        def do_POST(self):
            _PETICION.caja = {"pw": None, "pide": False, "mala": False}
            try:
                if self.path.startswith("/api/"):
                    if self._autenticar() is None:        # sin acceso no se lee ni un byte del cuerpo
                        return self._sin_acceso()
                    if not self._largo_ok():
                        self.close_connection = True
                        return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
                    self._sacar_pw_root()
                return self._post()
            finally:
                _PETICION.caja["pw"] = None
                _PETICION.caja = None

        def _post(self):
            ruta = self.path.split("?")[0]
            if ruta == "/pareo/inicio":
                return self._pareo_inicio()
            if ruta == "/pareo/confirmar":
                return self._pareo_confirmar()
            if not ruta.startswith("/api/"):
                return self._enviar({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
            self._quien = self._autenticar()
            if self._quien is None:
                return self._sin_acceso()
            if ruta != "/api/accion" and self._no_puede(ruta):
                return None
            if ruta in ("/api/login", "/api/logout"):
                return self._enviar({"error": "La PC del servidor lleva su propia sesión."}, 400)
            if ruta == "/api/agente/red":                 # "Esta tambien es mi red": solo desde esta misma PC
                if self._quien != ID_LOCAL:
                    return self._enviar({"error": "Hazlo en la PC del servidor."}, 400)
                if estado["casa"] and not estado["casa"].es_mia():
                    return self._enviar({"ok": False, "error": "No se pudo reconocer esta red. Revisa que la PC tenga internet."})
                return self._enviar({"ok": True})
            if ruta == "/api/agente/codigo" and self._quien != ID_LOCAL:      # ese codigo entra sin que nadie lo acepte
                self._tirar_cuerpo()
                return self._enviar({"error": "Hazlo en la PC del servidor."}, 400)
            if ruta in ("/api/agente/codigo", "/api/agente/invitar") and not en_casa():
                return self._enviar({"error": OTRA_RED, "otra_red": True}, 409)
            if ruta == "/api/agente/codigo":
                try:
                    oferta = permisos.invitacion_valida(self._cuerpo(2000))
                except ValueError:
                    return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
                codigo = self._codigo_con({**oferta, "aceptar": False})
                self._anotar_quien("codigo")
                app.anotar(f"agente: codigo para emparejar creado (pedido por {self._quien})")
                return self._enviar({"codigo": codigo, "expira_s": pareo.VIDA_CODIGO_S, "permiso": oferta["permiso"]})
            if ruta == "/api/agente/invitar":
                return self._invitar()
            if ruta == "/api/agente/privada" and estado["privada"]:
                return self._poner_privada()
            if ruta == "/api/agente/aceptar":
                return self._aceptar()
            if ruta == "/api/agente/permiso":
                return self._poner_permiso()
            if ruta == "/api/agente/quitar":
                return self._quitar()
            if ruta == "/api/agente/pausar":
                return self._pausar()
            if ruta == "/api/agente/salir":
                return self._salir()
            if ruta == "/api/accion":
                return self._accion()
            return super().do_POST()

        # ----- invitaciones: el codigo solo deja pedir entrar; entra cuando el dueno toca Aceptar -----
        def _codigo_con(self, oferta):
            with estado["lock"]:                      # lo que se ofrece va con ese codigo, no con el siguiente
                estado["oferta"] = oferta
                return estado["codigos"].nuevo(VIDA_INVITACION_S if oferta["aceptar"] else None)

        def _invitar(self):
            try:
                oferta = permisos.invitacion_valida(self._cuerpo(2000))
            except ValueError:
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            codigo = self._codigo_con({**oferta, "aceptar": True})
            self._anotar_quien("invitacion")
            app.anotar(f"agente: invitacion de {oferta['permiso']} creada (por {self._quien})")
            return self._enviar({"codigo": codigo, "expira_s": VIDA_INVITACION_S})

        def _invitacion(self):
            """Como va el codigo y quien esta esperando. `ya`: esa PC ya tenia acceso y se le cambiaria por este."""
            cod, ahora, tienen = estado["codigos"], time.time(), {p["id"] for p in estado["pcs"].lista()}
            with estado["lock"]:
                piden = [{**{k: p[k] for k in ("id", "nombre", "permiso", "puede", "dura", "desde")}, "ya": p["id_pc"] in tienen}
                         for p in estado["piden"].values() if not p["no"] and ahora < p["hasta"]]
            return self._enviar({"codigo": cod.vigente(), "expira_s": cod.restante_s(), "fin": cod.fin, "piden": piden})

        def _aceptar(self):
            try:
                d = self._cuerpo(2000)
            except ValueError:
                d = {}
            ident, si = d.get("id"), d.get("si")
            if not isinstance(ident, str) or not isinstance(si, bool):
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            with estado["lock"]:                      # dos toques o dos duenos a la vez: cuenta el primero
                p = estado["piden"].get(ident)
                if not p or p["no"] or time.time() >= p["hasta"]:
                    return self._enviar({"ok": False, "error": "Esa PC ya no está esperando. Haz otra invitación."})
                if si:
                    estado["pcs"].agregar_hash(p["id_pc"], p["nombre"], p["hash"], p["permiso"], p["puede"], p["dura"])
                    del estado["piden"][ident]
                else:
                    p["no"] = True
            if si:                                    # si ya tenia acceso, lo de antes se corta: vale lo de ahora
                estado["conexiones"].cortar(p["id_pc"], salvo=self.connection)
                estado["bitacora"].anotar(p["id_pc"], p["nombre"], "pc_nueva", {"permiso": permisos.NOMBRES[p["permiso"]]})
            self._anotar_quien("acceso_dado" if si else "acceso_rechazado", {"nombre": p["nombre"]})
            app.anotar(f"agente: la PC {p['id_pc']} {'entra' if si else 'fue rechazada'} (por {self._quien})")
            return self._enviar({"ok": True, "nombre": p["nombre"]})

        def _poner_privada(self):
            """El interruptor "Desde otra casa". Al apagarlo se corta lo que este abierto por ahi."""
            try:
                activa = self._cuerpo(2000).get("activa")
            except ValueError:
                activa = None
            if not isinstance(activa, bool):
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            red = estado["privada"]
            red.poner(activa)
            if not activa:
                self.server.lugares.cortar_de(lambda ip: red.es_de_ella("", ip), salvo=self._lugar)
            self._anotar_quien("privada_si" if activa else "privada_no")
            app.anotar(f"agente: desde otra casa {'prendido' if activa else 'apagado'} (por {self._quien})")
            return self._enviar({"ok": True, **red_privada.para_ver(red)})

        def _nombre_de(self, id_pc):
            return next((p["nombre"] for p in estado["pcs"].lista() if p["id"] == id_pc), "")

        def _quitar(self):
            try:
                id_pc = self._cuerpo(2000).get("id")
            except ValueError:
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            nombre = self._nombre_de(id_pc)
            ok = isinstance(id_pc, str) and estado["pcs"].quitar(id_pc)
            if ok:
                estado["conexiones"].cortar(id_pc, salvo=self.connection)
                self._anotar_quien("acceso_quitado", {"nombre": nombre})
                estado["visto"].pop(id_pc, None)
                app.anotar(f"agente: acceso quitado a la PC {id_pc} (por {self._quien})")
            return self._enviar({"ok": bool(ok)})

        def _pausar(self):
            try:
                d = self._cuerpo(2000)
            except ValueError:
                d = {}
            id_pc, si = d.get("id"), d.get("pausada")
            if not isinstance(id_pc, str) or not isinstance(si, bool):
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            if id_pc == self._quien:                      # despues no podria reanudarse
                return self._enviar({"ok": False, "error": "No puedes pausar la PC que estás usando."}, 400)
            ok = estado["pcs"].pausar(id_pc, si)
            if ok:
                if si:
                    estado["conexiones"].cortar(id_pc)
                self._anotar_quien("acceso_pausado" if si else "acceso_reanudado", {"nombre": self._nombre_de(id_pc)})
                app.anotar(f"agente: acceso de la PC {id_pc} {'en pausa' if si else 'de vuelta'} (por {self._quien})")
            return self._enviar({"ok": ok})

        def _salir(self):
            """Quien ayuda se va solo: su credencial deja de servir y no hace falta que el dueno haga nada."""
            if self._quien == ID_LOCAL:
                return self._enviar({"error": "Esta es la PC del servidor: siempre tiene acceso."}, 400)
            ok = estado["pcs"].quitar(self._quien)
            if ok:
                estado["conexiones"].cortar(self._quien, salvo=self.connection)
                self._anotar_quien("acceso_dejado")
                estado["visto"].pop(self._quien, None)
                app.anotar(f"agente: la PC {self._quien} dejo de tener acceso porque quiso")
            return self._enviar({"ok": ok})

        def _poner_permiso(self):
            try:
                d = self._cuerpo(2000)
            except ValueError:
                d = {}
            id_pc, permiso = d.get("id"), d.get("permiso")
            try:
                medida = permisos.medida_valida(permiso, d.get("puede"))
                if not isinstance(id_pc, str):
                    raise ValueError
            except (ValueError, TypeError):
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            ok = estado["pcs"].poner_permiso(id_pc, permiso, medida)
            if ok:
                estado["conexiones"].cortar(id_pc, salvo=self.connection, sigue=lambda ruta: ruta == "/api/accion" or permisos.puede(permiso, ruta, medida=medida))
                app.anotar(f"agente: la PC {id_pc} ahora es {permiso} (por {self._quien})")
                self._anotar_quien("permiso", {"nombre": f"{self._nombre_de(id_pc)}: {permisos.NOMBRES[permiso]}"})
            return self._enviar({"ok": ok})

        def _accion(self):
            """Las acciones que tocan BlockHost mismo se resuelven aqui; las demas siguen al Manejador de siempre."""
            try:
                largo = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                largo = -1
            if largo < 0 or largo > permisos.MAX_ACCION:
                return self._enviar({"error": "Eso es demasiado grande. Prueba con algo más pequeño."}, 413)
            cuerpo = self.rfile.read(largo)
            try:
                d = json.loads(cuerpo or b"{}")
                tipo = d.get("tipo")
            except (ValueError, AttributeError):
                d, tipo = {}, None
            if not isinstance(tipo, str):
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            if self._autenticar() is None:                # mandar el cuerpo pudo tardar: cuenta el permiso de ahora
                return self._sin_acceso()
            if self._no_puede("/api/accion", tipo):
                return None
            if self._permiso != permisos.DUENO and permisos.es_del_dueno(tipo, d):
                return self._enviar({"ok": False, "error": SOLO_DUENO, "mensaje": SOLO_DUENO, "sin_permiso": True}, 403)
            self._bien = False
            try:
                return self._hacer_accion(tipo, cuerpo)
            finally:
                self._anotar_quien(tipo, d, self._bien)

        def _hacer_accion(self, tipo, cuerpo):
            if tipo == "boton" and not app.puede_tocar(self._para_botones(), json.loads(cuerpo).get("id")):
                return self._enviar({"ok": False, "error": "Ese botón es solo del dueño del servidor.", "sin_permiso": True}, 403)
            if tipo == "abrir_pagina_blockhost":
                return self._enviar({"error": "Esto se abre en tu PC, no en la del servidor."}, 400)
            if tipo == "firewall_windows" and self._quien != ID_LOCAL:      # el permiso de Windows sale en la PC del servidor
                return self._enviar({"error": "Hazlo en la PC del servidor."}, 400)
            if tipo == "actualizar_blockhost":
                try:
                    codigo, msg = app.instalar_actualizacion(relanzar=["--agente"])
                except ValueError as e:
                    return self._enviar({"error": str(e) or "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
                except Exception as e:
                    return self._enviar({"error": app.para_la_persona(e)}, 500)
                self._bien = codigo == 0
                return self._enviar({"ok": codigo == 0, "mensaje": msg or ("Hecho." if codigo == 0 else "No se pudo hacer. Prueba otra vez.")})
            self.rfile = io.BytesIO(cuerpo)                   # el Manejador de siempre lo vuelve a leer
            return super().do_POST()

        def _sirve_aqui(self, oferta):
            """El codigo que entra sin Aceptar (el de la terminal) no sirve desde otra casa, por la red privada."""
            return oferta["aceptar"] or not (estado["privada"] and estado["privada"].es_de_ella(self.connection.getsockname()[0], self.client_address[0]))

        def _pareo_inicio(self):
            ip = self.client_address[0]
            if estado["intentos"].bloqueada(ip):
                self._tirar_cuerpo()
                return self._enviar({"error": "espera"}, 429)
            try:
                d = self._cuerpo(MAX_CUERPO_PAREO)
                id_pc, nombre, msg = d.get("id_pc"), d.get("nombre_pc"), _de_b64(d.get("msg"))
                if not (isinstance(id_pc, str) and ID_PC_OK.match(id_pc) and id_pc != ID_LOCAL):
                    raise ValueError
                if not isinstance(nombre, str):
                    raise ValueError
                nombre = nombre_limpio(nombre)
                if not nombre:
                    raise ValueError
            except (ValueError, binascii.Error):
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            with estado["lock"]:
                codigo, oferta = estado["codigos"].vigente(), estado["oferta"]
            if codigo is None or not self._sirve_aqui(oferta):
                return self._enviar({"error": "sin_codigo"}, 409)
            pa = pareo.PareoAgente(codigo, estado["huella"])
            try:
                msg_s = pa.paso1(msg)
            except Exception:
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            sesion = secrets.token_urlsafe(16)
            ahora = time.time()
            with estado["lock"]:
                ses = estado["sesiones"]
                for k in [k for k, v in ses.items() if ahora - v["creada"] > VIDA_SESION_S]:
                    del ses[k]
                if len(ses) >= MAX_SESIONES or sum(v["ip"] == ip for v in ses.values()) >= MAX_SESIONES_POR_PC:
                    return self._enviar({"error": "ocupado"}, 503)
                ses[sesion] = {"pareo": pa, "codigo": codigo, "oferta": oferta, "id_pc": id_pc, "nombre": nombre, "creada": ahora, "ip": ip}
            return self._enviar({"sesion": sesion, "msg": _b64(msg_s)})

        def _pareo_confirmar(self):
            try:
                d = self._cuerpo(MAX_CUERPO_PAREO)
                sid, prueba_c = d.get("sesion"), _de_b64(d.get("prueba"))
                if not isinstance(sid, str):
                    raise ValueError
            except (ValueError, binascii.Error):
                return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
            cod = estado["codigos"]
            vencido, prueba_s, cred, oferta = False, None, None, None
            with estado["lock"]:
                s = estado["sesiones"].pop(sid, None)        # cada pareo se confirma una sola vez
                if s is None or time.time() - s["creada"] > VIDA_SESION_S:
                    return self._enviar({"error": "sesion_no_valida"}, 400)
                if cod.vigente() != s["codigo"] or s["oferta"] is not estado["oferta"] or not self._sirve_aqui(s["oferta"]):      # vencio, se uso o se cambio por otro (aunque salga el mismo numero)
                    vencido = True
                else:
                    prueba_s = s["pareo"].confirmar(prueba_c)
                    if prueba_s is None:
                        cod.fallo(esperar=False)          # se cuenta aqui, contra el codigo de esta sesion
                        estado["intentos"].fallo(self.client_address[0])
                    else:
                        cod.usar()
                        estado["intentos"].bien(self.client_address[0])
                        oferta = s["oferta"]
                        quien = {"id_pc": s["id_pc"], "nombre": s["nombre"], **{k: oferta[k] for k in ("permiso", "puede", "dura")}}
                        if oferta["aceptar"]:                 # la credencial va, pero no sirve hasta que el dueno acepte
                            cred, ident = secrets.token_urlsafe(32), secrets.token_urlsafe(12)
                            estado["piden"][ident] = {**quien, "id": ident, "desde": self.client_address[0], "hash": hashlib.sha256(cred.encode()).hexdigest(), "hasta": time.time() + VIDA_INVITACION_S, "no": False}
                        else:
                            cred = estado["pcs"].agregar(**quien)
                            estado["bitacora"].anotar(s["id_pc"], s["nombre"], "pc_nueva", {"permiso": permisos.NOMBRES[oferta["permiso"]]})
            if vencido:
                return self._enviar({"error": "sin_codigo"}, 409)
            if prueba_s is None:
                time.sleep(pareo.ESPERA_FALLO_S)              # frena la fuerza bruta (fuera del lock)
                app.anotar(f"agente: codigo equivocado desde {self.client_address[0]}")
                return self._enviar({"error": "codigo_incorrecto"}, 403)
            app.anotar(f"agente: PC {'pide entrar' if oferta['aceptar'] else 'emparejada'}: {s['nombre']} ({s['id_pc']})")
            datos = json.dumps({"credencial": cred, "id": estado["id"], "nombre": estado["nombre"],
                                "macs": macs_propias(), **({"espera": True} if oferta["aceptar"] else {})}).encode("utf-8")
            return self._enviar({"prueba": _b64(prueba_s), "datos": _b64(s["pareo"].cifrar(datos))})

    return ManejadorAgente


def _credencial_local(datos):
    """La credencial de agente-local.json si es valida (la ventana de esta PC la sigue usando); si no, una nueva."""
    vieja = pareo._leer_json(os.path.join(datos, "agente-local.json"), None)
    cred = vieja.get("credencial") if isinstance(vieja, dict) else None
    if isinstance(cred, str) and re.fullmatch(r"[A-Za-z0-9_-]{43,128}", cred):
        return cred
    return secrets.token_urlsafe(32)


def _cortar_cerradas(estado):
    abiertas = estado["conexiones"].ids()
    for id_pc in abiertas & estado["pcs"].cerradas() if abiertas else ():
        estado["conexiones"].cortar(id_pc)


def crear_servidor(app, datos, puerto=PUERTO_TLS, host="0.0.0.0", casa=None, privada=None):
    """Arma el servidor TLS del agente (sin arrancarlo). -> (servidor, estado).
    host: la direccion de esta PC donde escucha. "0.0.0.0" = todas; con una sola (la de una red privada, por ejemplo) por las demas
    no contesta nadie, tampoco por 127.0.0.1, que es por donde entra la ventana de esta PC.
    casa: RedDeCasa (None = atiende en cualquier red).
    privada: RedPrivada, para entrar desde otra casa (None = no la hay, y por ahi se atiende como por cualquier otra red)."""
    os.makedirs(datos, exist_ok=True)
    cert, llave, huella = pareo.generar_certificado(datos)
    yo = _identidad(datos)
    estado = {"codigos": pareo.Codigos(), "intentos": pareo.IntentosPorPC(), "pcs": pareo.PCsConAcceso(os.path.join(datos, "agente-pcs.json")),
              "huella": huella, "id": yo["id"], "nombre": yo["nombre"], "credencial_local": _credencial_local(datos),
              "casa": casa, "privada": privada, "oferta": {"permiso": permisos.DUENO, "puede": [], "dura": 0, "aceptar": False}, "piden": {},
              "bitacora": permisos.Bitacora(os.path.join(datos, "quien-hizo.jsonl")), "sesiones": {}, "visto": {}, "conexiones": Conexiones(), "lock": threading.Lock()}
    ctx = contexto_tls(cert, llave)
    manejador = _clase_manejador(app, estado)
    candidatos = [puerto] if puerto == 0 else [puerto] + [p for p in PUERTOS_RESERVA if p != puerto]
    error = None
    for p in candidatos:
        try:
            srv = ServidorAgente((host, p), manejador, ctx, getattr(app, "anotar", None))
            break
        except OSError as e:
            error = e
    else:
        raise error
    srv.casa, srv.privada = casa, privada
    srv.vigilar = lambda: _cortar_cerradas(estado)
    estado["puerto"] = srv.server_address[1]
    pareo._guardar_json(os.path.join(datos, "agente-local.json"),
                        {"puerto": estado["puerto"], "huella": huella, "credencial": estado["credencial_local"]})
    return srv, estado


# ---------- arranque ----------
def _otro_agente_vivo(datos, huella):
    """True si en el puerto de agente.lock contesta un agente con nuestro mismo certificado."""
    info = pareo._leer_json(os.path.join(datos, "agente.lock"), None)
    try:
        puerto = int(info["puerto"])
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE          # se comprueba la huella a mano
        with socket.create_connection(("127.0.0.1", puerto), timeout=2) as s:
            with ctx.wrap_socket(s) as t:
                vista = hashlib.sha256(t.getpeercert(binary_form=True)).hexdigest()
        return hmac.compare_digest(vista, huella)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _tomar_lock(datos, nombre="agente-instancia.lock"):
    """Bloqueo del sistema (agente-instancia.lock; agente.lock se reescribe entero y no se puede bloquear): lo tiene un solo agente vivo. -> archivo abierto (no cerrarlo) o None."""
    f = open(os.path.join(datos, nombre), "a+b")
    try:
        if sys.platform.startswith("win"):
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def _abrir_sesion(app):
    if sys.platform.startswith("win"):
        s = app.SesionWindows()
        s.conectar()
        return s
    return SesionLocalAgente(app)


def SesionLocalAgente(app):
    """Sesion local de Linux para el agente: como SesionLocal, pero root() pasa por el ayudante de root con `sudo -n` (sin contrasena).
    Se arma aqui con app.SesionLocal para no importar servidor (ver restricciones de este modulo)."""
    class _Sesion(app.SesionLocal):
        def __init__(self):
            super().__init__()
            self._pw = "-"      # ya conectada: el servicio corre como el usuario, sin contrasena

        def root(self, comando, extra="", timeout=60):
            ordenes = raiz_cliente.traducir(comando)
            if not ordenes:
                return self._root_con_pw(comando, extra, timeout)
            codigo, salida, errores = 0, "", ""
            for orden in ordenes:
                c, o, e = self.ejecutar(raiz_cliente.comando_sudo(orden), timeout=timeout)
                salida, errores = salida + o, errores + e
                if c:
                    return c, salida, errores
            return codigo, salida, errores

        def _root_con_pw(self, comando, extra="", timeout=60):
            """Lo que no tiene verbo fijo: pide la contrasena de Linux, y solo la usa en esta peticion (por stdin)."""
            caja = _caja()
            if caja is None:
                return 1, "", raiz_cliente.NO_REMOTO
            caja["pide"] = True
            if not caja["pw"]:
                return 1, "", raiz_cliente.PIDE_PW
            codigo, salida, errores = self.ejecutar(f"env LC_ALL=C sudo -k -S -p '' {comando}", entrada=caja["pw"] + "\n" + extra, timeout=timeout)
            if codigo and raiz_cliente.PW_MALA_SUDO.search(errores):
                caja["mala"] = True
                return 1, "", raiz_cliente.PW_MALA
            caja["pide"] = False
            return codigo, salida, errores
    return _Sesion()


def _hay_jugadores(app):
    """Ante la duda (no se pudo preguntar y el servidor esta prendido) se dice que si."""
    try:
        j = app.SESION.json_remoto("--jugadores --json")
        if isinstance(j, dict) and isinstance(j.get("en_linea"), int):
            return j["en_linea"] > 0
    except Exception:
        pass
    try:
        e = app.SESION.json_remoto("--json")
        return bool(e["servicios"]["minecraft"]["activo"])
    except Exception:
        return True


def _actualizar_solo(app, primera_s=PRIMERA_REVISION_S, cada_s=ACTUALIZAR_CADA_S):
    time.sleep(primera_s)
    while True:
        try:
            info = app.buscar_actualizacion(forzar=True) if app.actualiza_sola() else {}
            # la que ya se intento y volvio a abrir la version de antes no se repite sola: cerraria BlockHost una y otra vez
            if info.get("hay") and info.get("puede_instalar") and not app.fallo_antes(info["nueva"]) and not _hay_jugadores(app):
                if getattr(app, "ventana_abierta", lambda: False)():
                    # la ventana tiene BlockHost.exe abierto: se actualiza cuando la cierren
                    app.anotar("agente: hay una ventana abierta; la actualizacion espera")
                    time.sleep(cada_s)
                    continue
                try:
                    app.instalar_actualizacion(relanzar=["--agente"])
                except TypeError:
                    # version sin `relanzar`: se volveria a abrir con ventana; mejor no actualizar sola
                    app.anotar("agente: esta version no puede actualizarse sola en segundo plano")
        except Exception as e:
            app.anotar(f"agente: no se pudo actualizar: {str(e)[:150]}")
        time.sleep(cada_s)


def main_agente(app):
    """`BlockHost --agente`: sin ventana, sesion local + servidor TLS en la red + descubrimiento."""
    datos = app.DATOS
    os.makedirs(datos, exist_ok=True)
    _, _, huella = pareo.generar_certificado(datos)
    if _otro_agente_vivo(datos, huella):
        return
    lock_so = _tomar_lock(datos)
    if lock_so is None:                   # otro agente esta arrancando o vivo
        return
    try:
        sesion = _abrir_sesion(app)
    except NotImplementedError as e:
        app.anotar(f"agente: {e}")
        raise
    app.SESION.usar(sesion)
    app.retomar()
    srv, estado = crear_servidor(app, datos, casa=RedDeCasa(datos, anotar=app.anotar), privada=red_privada.RedPrivada(datos))
    pareo._guardar_json(os.path.join(datos, "agente.lock"), {"puerto": estado["puerto"], "pid": os.getpid()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        Anunciador(lambda ip: contestar_busqueda(app, estado, ip)).iniciar()
    except OSError as e:
        app.anotar(f"agente: no se pudo responder busquedas en la red: {e}")
    threading.Thread(target=app.vigilar_pendientes, daemon=True).start()
    threading.Thread(target=app.mantener_paso, daemon=True).start()
    threading.Thread(target=app.vigilar, daemon=True).start()
    if sys.platform.startswith("win"):
        threading.Thread(target=app.vigilar_windows, daemon=True).start()
    threading.Thread(target=_actualizar_solo, args=(app,), daemon=True).start()
    app.anotar(f"agente iniciado en el puerto {estado['puerto']}")
    while True:                           # lock_so queda abierto mientras viva el proceso
        time.sleep(3600)
