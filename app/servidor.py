"""
BlockHost - servidor local de la app (Windows, Linux o Mac).

Abre una ventana tipo app (Edge/Chrome en modo --app) con la interfaz web de ./web
y habla con la PC del servidor por SSH (modo remoto) o directamente si la app corre
en la propia PC del servidor (modo local). Todo se queda en esta computadora:

  * Solo escucha en 127.0.0.1 (nadie de la red puede entrar).
  * Cada sesion tiene un token aleatorio; sin el token la API no responde.
  * Se revisa el encabezado Host/Origin (protege contra paginas web maliciosas).
  * La contrasena de la PC del servidor solo vive en memoria; nunca se guarda en disco.
  * La llave SSH de la PC del servidor se verifica (known_hosts); si cambia, no se conecta.
  * Todas las acciones validan sus datos y quedan anotadas en acciones.log.
"""
import base64
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import diario
import nucleo   # noqa: F401   va antes que paramiko: avisa si falta una libreria
import paramiko

from amigo import por_que_no_entra
from acciones import abrir_eula, accion, prender
from actualizar import SECCION_OK, aplicar_al_abrir, info_actualizacion
from agenda import ver_horarios
from autoapagado import despertador_estado
from cambiar import revisar_cambio
from cambios import ESTADO_CAMBIOS, REVISAR_YA, _nombre_mundo, _pendientes, vigilar_pendientes
from conexion import (
    _aviso_ayudante_viejo, _olvidar_ultimo, _preparar_linux, _sin_acceso, activar_agente, activar_remoto_ssh, buscar_agentes,
    elegir_sesion_inicial, emparejar_agente, entrar_agente, prender_agente,
)
from consolas import ver_bedrock
from crear import estado_instalacion
from datapacks import recibir_datapack, ver_datapacks
from editor import leer_archivo, ver_archivos
from diagnostico import diagnostico
import datapack
import internet
import modpacks
import permisos
import traidos
import progreso
from avisos import avisar_aqui, usar_avisos_pc, ver_avisos, ver_avisos_pc, ver_eventos, vigilar
from botones import ver_botones
from imagenes import cabeza_jugador, iconos_mods, imagen_modrinth
import afuera
import paquete
from para_jugar import para_jugar
from lugar import EN_USO
from nucleo import (
    CATEGORIAS_MODS, CONFIG, CONFIG_F, HOST_OK, LOCK_F, LOG_F, MINIPC, MUNDO_OK, OPCION_RARA, OPERACION, PROTOCOLO, PUEDE_LOCAL, PUEDE_WINDOWS,
    SISTEMA, TAREAS_F, TOKEN, USER_OK, USUARIO_LOCAL, WEB, anotar, cargar, guardar, para_la_persona,
)
from ordenes import _gm
from preparar_mundo import ver_preparar
from pin import RUTAS_SIN_PIN, bloqueada, usar_pin
from paso import mantener_paso, probar_tunel, ver_paso, ver_tunel
from pasos import _memoria
from privada import PAGINAS as PAGINAS_PRIVADA
from proyecto import guardar_proyecto, proyecto
from red import buscar_pcs
from reporte import armar, guardar_reporte
import gustos
from respaldos import ver_respaldos
from seguridad import seguridad_completa
from sesiones import (
    CABECERA_SERVIDOR, CONOCIDOS, REMOTA, SESION, _agente_local, _winsrv, HuellaCambiada, HuellaNueva, SesionAgente, SesionLocal, SesionWindows,
    vigilar_windows,
)
from varios import ACCIONES_VARIOS, accion_varios, retomar, ver_servidores
from ventanas import DESCARGAS_URL, ES_VENTANA, GUIA_URL, abrir_url, abrir_ventana, instancia_existente, ventana_propia
from versiones import detalle_version, versiones_minecraft

# agente.py y linux_agente.py no importan servidor: reciben este modulo como `app` y tambien usan esto
from actualizar import actualiza_sola, buscar_actualizacion, instalar_actualizacion   # noqa: F401
from conexion import _pedir_codigo_local                              # noqa: F401
from nucleo import DATOS, RAIZ, VERSION                               # noqa: F401
from botones import puede_tocar                                       # noqa: F401
from ventanas import ventana_abierta                                  # noqa: F401


ESTATICOS = {"/": ("index.html", "text/html; charset=utf-8"),
             "/app.css": ("app.css", "text/css; charset=utf-8"),
             "/app.js": ("app.js", "application/javascript; charset=utf-8"),
             "/idiomas.js": ("idiomas.js", "application/javascript; charset=utf-8"),
             "/icono.png": ("icono.png", "image/png"),
             "/favicon.ico": ("icono.png", "image/png"),          # el navegador la pide por su cuenta
             **{f"/{c}/{n}": (f"{c}/{n}", "application/javascript; charset=utf-8") for c in ("js", "idiomas")
                for n in os.listdir(os.path.join(WEB, c)) if n.endswith(".js")}}
FUENTE_RE = re.compile(r"^/fuentes/([a-z0-9-]+\.woff2)\Z")
ULTIMO_PING = [time.time()]
PUERTO = [0]
PUERTOS_VENTANA = (25610, 25611, 25612)      # fuera de los del agente y de los que el sistema reparte al azar
# con una SesionAgente, todo lo demas se reenvia a la PC del servidor
RUTAS_LOCALES = {"/api/ping", "/api/actualizacion", "/api/sesion", "/api/proyecto", "/api/proyecto/guardar",
                 "/api/login", "/api/logout", "/api/imagen", "/api/cabeza", "/api/agente/buscar",
                 "/api/agente/emparejar", "/api/agente/prender", "/api/agente/olvidar", "/api/agente/activar",
                 "/api/agente/estado_local", "/api/agente/activar_remoto", "/api/abrir_descargas", "/api/abrir_guia", "/api/abrir_privada", "/api/reporte", "/api/paquete/guardar", "/api/pin", "/api/avisos/pc", "/api/gustos/guardar"}
REPORTE = [""]                      # el ultimo reporte que vio la persona
ACCIONES_LOCALES = ("copiar_respaldo", "actualizar_blockhost", "reiniciar_actualizacion", "descargar_actualizacion", "actualizar_solo",
                    "abrir_pagina_blockhost", "abrir_tunel", "abrir_nombre_fijo", "abrir_guia_consolas")


RECIBEN = {"/api/modpack/archivo": modpacks.recibir, "/api/traer/archivo": traidos.recibir, "/api/datapacks/archivo": recibir_datapack}          # rutas que reciben un archivo tal cual
DEL_SERVIDOR = {"/api/datapacks": ver_datapacks, "/api/preparar": ver_preparar, "/api/archivos": ver_archivos, "/api/archivos/leer": leer_archivo}          # las contesta un programa de minipc/ en la PC del servidor
POR_LA_RED = {"/api/datapacks/archivo": datapack.MAX_ZIP}          # y las que tambien van a una PC con codigo: son pequenos


def abrir_guia(d):
    """Ayuda > Abrir la guia: direccion fija; de la interfaz solo se toma si esta en ingles."""
    if not GUIA_URL:
        return {"ok": False, "error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}
    abrir_url(GUIA_URL + ("en/" if d.get("idioma") == "en" else ""))
    return {"ok": True}


class ServidorLocal(ThreadingHTTPServer):
    request_queue_size = 64      # la interfaz pide varias cosas a la vez; con 5, una PC cargada rechaza alguna
    allow_reuse_address = SISTEMA != "windows"      # en Windows dejaria abrir un puerto que ya usa otro programa


def abrir_puerto():
    """Siempre el mismo puerto si se puede: el navegador guarda tema, idioma y apariencia por direccion, con todo y puerto."""
    for puerto in PUERTOS_VENTANA:
        try:
            return ServidorLocal(("127.0.0.1", puerto), Manejador)
        except OSError:              # lo usa otro programa
            continue
    return ServidorLocal(("127.0.0.1", 0), Manejador)


class Manejador(BaseHTTPRequestHandler):
    server_version = "BlockHost"
    sys_version = ""

    def log_message(self, *a):
        pass

    def _cabeceras(self, codigo, tipo, largo, cache="no-store"):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(largo))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if SESION._pw is not None:
            self.send_header(CABECERA_SERVIDOR, SESION.id_servidor)
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; "
                         "font-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()

    def _json(self, datos, codigo=200):
        b = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self._cabeceras(codigo, "application/json; charset=utf-8", len(b))
        self.wfile.write(b)

    def _permitido(self):
        host_ok = self.headers.get("Host") in (f"127.0.0.1:{PUERTO[0]}", f"localhost:{PUERTO[0]}")
        origen = self.headers.get("Origin")
        origen_ok = origen in (None, f"http://127.0.0.1:{PUERTO[0]}", f"http://localhost:{PUERTO[0]}")
        return host_ok and origen_ok

    def _api_ok(self):
        return self._permitido() and hmac.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def _con_pin(self, ruta):
        """True si falta el PIN de esta PC. Las otras PCs entran por el agente, con su propio permiso."""
        return self._ventana() and bloqueada() and ruta not in RUTAS_SIN_PIN

    def _ventana(self):
        """True si la llamada viene de la ventana de esta PC (no de otra PC a traves del agente)."""
        return type(self)._permitido is Manejador._permitido

    @staticmethod
    def _reenviable(ruta):
        aqui = ruta in RUTAS_LOCALES or (ruta == "/api/avance" and progreso.ver()["trabajo"])          # copiar un respaldo lo hace esta PC
        return SESION.modo == "agente" and SESION._pw is not None and not aqui

    def _reenviar(self, cuerpo=None, **mas):
        """Pasa la llamada tal cual a la PC del servidor y devuelve su respuesta tal cual."""
        largo = 1900 if self.path.startswith("/api/accion") else 300      # respaldos e instalaciones tardan
        try:
            visto = self.headers.get(CABECERA_SERVIDOR)
            codigo, tipo, datos = SESION.pedir(self.command, self.path, cuerpo, timeout=largo, **({"servidor": visto} if visto else {}), **mas)
        except HuellaCambiada:
            anotar("ALERTA: el certificado de la PC del servidor cambio durante la sesion; se cerro")
            SESION.cerrar()
            return self._json({"error": "Peligro: la PC del servidor no es la misma de antes y cerré la conexión. "
                                        "Podría ser otra haciéndose pasar por ella.", "huella": True}, 502)
        except Exception:                 # sin red, o la sesion cambio mientras tanto
            return self._json({"error": "La PC del servidor no contesta. Revisa que esté prendida y en la misma red."}, 502)
        if SesionAgente.sin_acceso(codigo, datos):
            motivo = SesionAgente.motivo(datos)
            anotar("la PC del servidor quito el acceso a esta PC" + (f" ({motivo})" if motivo else ""))
            respuesta = _sin_acceso(getattr(SESION, "id", None), motivo)[1]
            SESION.cerrar()
            return self._json(respuesta, 401)
        self._cabeceras(codigo, tipo, len(datos))
        self.wfile.write(datos)

    def _info_sesion(self, conectado):
        agente = None
        if conectado and SESION.modo == "agente":
            agente = {"id": SESION.id, "nombre": SESION.nombre, "modo_real": SESION.modo_real, "permiso": getattr(SESION, "permiso", "dueno"), "medida": getattr(SESION, "medida", []),
                      "protocolo_ok": getattr(SESION, "protocolo", None) == PROTOCOLO}
        ultimo = CONOCIDOS.obtener(CONFIG.get("ultimo_agente")) if self._ventana() and CONFIG.get("ultimo_agente") else None
        return {"agente": agente, "ultimo_agente": {"id": ultimo["id"], "nombre": ultimo.get("nombre")} if ultimo else None, "agente_local": {"activo": _agente_local() is not None},
                "agentes": [{"id": a.get("id"), "nombre": a.get("nombre")} for a in CONOCIDOS.lista()] if self._ventana() else []}

    @staticmethod
    def _despues_de_entrar():
        try:
            subidos = SESION.sincronizar()
        except Exception as e:
            anotar(f"no se pudo sincronizar: {type(e).__name__}: {str(e)[:200]}")
            subidos = []
        retomar()
        try:
            SESION.guardar_macs()
        except Exception:
            pass
        REVISAR_YA.set()          # si aqui quedo un cambio a medias, se arregla ahora
        return {"ok": True, "sincronizados": subidos}

    def _login_local(self, d):
        """La app corre en la PC del servidor: sin SSH, la contrasena de Linux se prueba con sudo."""
        pw = d.get("pw") or d.get("password") or ""
        if not isinstance(pw, str) or not pw or len(pw) > 200 or "\n" in pw or "\r" in pw:
            return self._json({"error": "Escribe la contraseña."}, 400)
        if not PUEDE_LOCAL:
            return self._json({"error": "Esto solo funciona en la PC del servidor, con Linux."}, 400)
        if not USER_OK.match(USUARIO_LOCAL):
            return self._json({"error": "BlockHost no puede usar ese nombre de usuario de Linux. Usa uno con minúsculas y números."}, 400)
        nueva = SesionLocal()
        try:
            nueva.conectar(pw)
        except PermissionError as e:
            anotar(f"intento de entrada local fallido ({USUARIO_LOCAL})")
            return self._json({"error": str(e)}, 401)
        except (OSError, subprocess.SubprocessError) as e:
            anotar(f"entrada local: {type(e).__name__}: {str(e)[:200]}")
            return self._json({"error": "No se pudo comprobar la contraseña. Prueba otra vez."}, 502)
        SESION.usar(nueva)
        CONFIG["modo"] = "local"
        guardar(CONFIG_F, CONFIG)
        anotar(f"sesion local iniciada como {USUARIO_LOCAL}")
        return self._json(self._despues_de_entrar())

    def do_GET(self):
        if not self._permitido():
            return self._json({"error": "prohibido"}, 403)
        ruta = self.path.split("?")[0]
        if ruta in ESTATICOS:
            nombre, tipo = ESTATICOS[ruta]
            try:
                datos = open(os.path.join(WEB, nombre), "rb").read()
            except OSError:
                return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
            self._cabeceras(200, tipo, len(datos))
            return self.wfile.write(datos)
        fuente = FUENTE_RE.match(ruta)
        if fuente:
            try:
                datos = open(os.path.join(WEB, "fuentes", fuente.group(1)), "rb").read()
            except OSError:
                return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
            self._cabeceras(200, "font/woff2", len(datos), "public, max-age=31536000, immutable")
            return self.wfile.write(datos)
        if not ruta.startswith("/api/") or not self._api_ok():
            return self._json({"error": "prohibido"}, 403)
        ULTIMO_PING[0] = time.time()
        if self._con_pin(ruta):
            return self._json({"error": "sin_pin"}, 423)
        if self._reenviable(ruta):
            return self._reenviar()
        with EN_USO.usando():
            return self._contestar_get(ruta)

    def _de_otro_servidor(self, ruta):
        """True (y ya contesto) si la pantalla muestra un servidor y desde otra PC ya se abrio otro: nada debe caer en el que no es."""
        visto = self.headers.get(CABECERA_SERVIDOR)
        if not visto or SESION._pw is None or visto == SESION.id_servidor or ruta in RUTAS_LOCALES or ruta == "/api/servidores":
            return False
        self._json({"error": "otro_servidor"}, 409)
        return True

    def _contestar_get(self, ruta):
        if self._de_otro_servidor(ruta):
            return None
        try:
            if ruta == "/api/ping":
                return self._json({"ok": True})
            if ruta == "/api/avance":             # por donde va el trabajo largo de ahora
                return self._json(progreso.ver())
            if ruta == "/api/avisos/pc" and self._ventana():
                return self._json(ver_avisos_pc())
            if ruta == "/api/avisos/eventos":
                return self._json(ver_eventos())
            if ruta == "/api/afuera":
                return self._json(afuera.ver_afuera())
            if ruta == "/api/paquete":
                return self._json(paquete.armar()) if SESION._pw is not None else self._json({"error": "sin_sesion"}, 401)
            if ruta == "/api/avisos":
                return self._json(ver_avisos())
            if ruta == "/api/botones":
                return self._json(ver_botones())
            if ruta == "/api/actualizacion":
                return self._json(info_actualizacion("forzar=1" in self.path))
            if ruta == "/api/sesion":
                conectado = SESION._pw is not None
                return self._json({"conectado": conectado, "modo": SESION.modo if conectado else None,
                                   "puede_local": PUEDE_LOCAL, "puede_windows": PUEDE_WINDOWS, "guia": bool(GUIA_URL), "host": CONFIG["host"], "usuario": CONFIG["usuario"],
                                   "usuario_local": USUARIO_LOCAL, "nombre_mensajes": CONFIG["nombre_mensajes"],
                                   "macs": CONFIG.get("macs") or [], "sistema": SISTEMA, "protocolo": PROTOCOLO,
                                   "ultimo_modo": CONFIG.get("modo") if CONFIG.get("modo") in ("remoto", "local", "windows") else "remoto",
                                   **self._info_sesion(conectado), **_aviso_ayudante_viejo()})
            if ruta == "/api/proyecto":
                return self._json(proyecto())
            if ruta == "/api/registro":
                lineas = (open(LOG_F, encoding="utf-8").read().splitlines() if os.path.exists(LOG_F) else [])[-80:]
                return self._json({"lineas": lineas[::-1]})
            if SESION._pw is None:
                return self._json({"error": "sin_sesion"}, 401)
            if ruta == "/api/servidores":
                return self._json(ver_servidores())
            if ruta == "/api/estado":
                return self._json(SESION.json_remoto("--json"))
            if ruta == "/api/procesos":
                return self._json(SESION.json_remoto("--procesos"))
            if ruta == "/api/jugadores":
                return self._json(SESION.json_remoto("--jugadores --json"))
            if ruta == "/api/respaldos":
                return self._json(ver_respaldos())
            if ruta == "/api/mundos":
                return self._json(_gm("info", timeout=180))
            if ruta == "/api/ajustes_todos":
                return self._json(_gm("props-todos"))
            if ruta == "/api/seguridad":
                return self._json({"revisiones": seguridad_completa()})
            if ruta == "/api/paso":
                return self._json(ver_paso())
            if ruta == "/api/tunel":
                return self._json(ver_tunel())
            if ruta == "/api/fluidez":            # "¿Por que va lento?": mide unos segundos en la PC del servidor
                codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/fluidez.py", timeout=40)
                try:
                    return self._json(json.loads(out))
                except ValueError:
                    anotar(f"fluidez: no se pudo medir ({codigo}) {(err or out).strip()[-200:]}")
                    return self._json({"error": "No se pudo medir cómo va el servidor. Prueba otra vez."}, 500)
            if ruta == "/api/diagnostico":
                return self._json(diagnostico())
            if ruta == "/api/horarios":
                return self._json(ver_horarios())
            if ruta == "/api/bedrock":
                return self._json(ver_bedrock())
            if ruta == "/api/despertador":
                return self._json(despertador_estado())
            if ruta == "/api/windows":
                if SESION.modo != "windows":
                    return self._json({"error": "Esto solo se puede cuando el servidor está en esta PC."}, 400)
                w = _winsrv()
                return self._json({"opciones": w.opciones(), "firewall": w.estado_firewall(), "vigilante": bool(w.guardian_vivo())})
            return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
        except Exception as e:
            return self._json({"error": para_la_persona(e)}, 500)

    def _largo(self):
        """Content-Length como numero, o None si es negativo o no es un numero: leer -1 bytes esperaria hasta que la otra punta cierre."""
        texto = (self.headers.get("Content-Length") or "0").strip()
        return int(texto) if texto.isascii() and texto.isdecimal() else None

    def _largo_malo(self):
        self.close_connection = True              # el cuerpo no se lee
        return self._json({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)

    def _recibir_archivo(self):
        """Un .mrpack o un .zip llega tal cual, sin JSON. A una PC con codigo solo van los pequenos (POR_LA_RED)."""
        if not self._api_ok() or self.headers.get("Content-Type") != "application/octet-stream":
            return self._json({"error": "prohibido"}, 403)
        if self._con_pin(self.path):
            return self._json({"error": "sin_pin"}, 423)
        if SESION._pw is None:
            return self._json({"error": "sin_sesion"}, 401)
        if SESION.modo == "agente":
            if self.path not in POR_LA_RED:
                return self._json({"error": "Para usar un archivo, abre BlockHost en la PC del servidor."}, 400)
            largo = self._largo()
            if largo is None:
                return self._largo_malo()
            if not 0 < largo <= POR_LA_RED[self.path]:
                self.close_connection = True
                return self._json({"error": "Eso es demasiado grande. Prueba con algo más pequeño."}, 413)
            return self._reenviar(self.rfile.read(largo), contenido="application/octet-stream")
        largo = self._largo()
        if largo is None:
            return self._largo_malo()
        try:
            return self._json(RECIBEN[self.path](self.rfile, largo))
        except ValueError as e:
            self.close_connection = True          # lo que falte por llegar no se lee
            return self._json({"error": str(e)}, 400)
        except OSError as e:
            anotar(f"{self.path}: {type(e).__name__}: {e}")
            self.close_connection = True
            return self._json({"error": internet.motivo(e, "No se pudo leer ese archivo. Revisa que haya espacio en el disco.")}, 500)
        except RuntimeError as e:                 # no contesto la PC del servidor
            return self._json({"error": para_la_persona(e)}, 500)

    def do_POST(self):
        if self.path in RECIBEN:
            return self._recibir_archivo()
        if not self._api_ok() or not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._json({"error": "prohibido"}, 403)
        largo = self._largo()
        if largo is None:
            return self._largo_malo()
        if largo > {"/api/accion": permisos.MAX_ACCION, "/api/gustos/guardar": gustos.MAX_CUERPO}.get(self.path, 20000):
            return self._json({"error": "Eso es demasiado grande. Prueba con algo más pequeño."}, 413)
        try:
            crudo = self.rfile.read(largo)
            d = json.loads(crudo or b"{}")
            if not isinstance(d, dict):
                raise ValueError
        except ValueError:
            return self._json({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        ULTIMO_PING[0] = time.time()
        ruta = self.path
        if self._con_pin(ruta):
            return self._json({"error": "sin_pin"}, 423)
        if ruta.startswith("/api/") and self._reenviable(ruta.split("?")[0]) and not (ruta == "/api/accion" and d.get("tipo") in ACCIONES_LOCALES):
            return self._reenviar(crudo or b"{}")
        if ruta == "/api/accion" and d.get("tipo") in ACCIONES_VARIOS:
            return self._varios(d)
        with EN_USO.usando():
            return self._contestar_post(ruta, d)

    def _varios(self, d):
        """Abrir, crear o borrar servidores espera a que terminen las demas peticiones: por eso no cuenta como una."""
        if SESION._pw is None:
            return self._json({"error": "sin_sesion"}, 401)
        try:
            codigo, msg = accion_varios(d)
            return self._json({"ok": codigo == 0, "mensaje": msg})
        except ValueError as e:
            return self._json({"error": para_la_persona(e)}, 400)
        except Exception as e:
            return self._json({"error": para_la_persona(e)}, 500)

    def _contestar_post(self, ruta, d):
        if self._de_otro_servidor(ruta):
            return None
        try:
            if ruta.startswith("/api/agente/") and ruta in RUTAS_LOCALES and not self._ventana():
                return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
            if ruta == "/api/agente/emparejar":
                codigo, r = emparejar_agente(d)
                return self._json(r, codigo)
            if ruta == "/api/agente/buscar":
                return self._json({"agentes": [{"id": a["id"], "nombre": a.get("nombre"), "ip": a.get("ip"), "puerto": a.get("puerto"),
                                                "version": a.get("version"), "codigo_abierto": bool(a.get("codigo_abierto")),
                                                "emparejado": CONOCIDOS.obtener(a["id"]) is not None} for a in buscar_agentes()]})
            if ruta == "/api/agente/prender":
                return self._json(prender_agente(d.get("id")))
            if ruta == "/api/agente/olvidar":
                id_ag = d.get("id")
                ok = isinstance(id_ag, str) and CONOCIDOS.quitar(id_ag)
                if ok:
                    if SESION.modo == "agente" and SESION.id == id_ag:
                        SESION.cerrar()
                    _olvidar_ultimo(id_ag)
                    anotar(f"PC olvidada: {id_ag}")
                return self._json({"ok": bool(ok)})
            if ruta == "/api/agente/activar":
                return self._json(activar_agente(d))
            if ruta == "/api/pin":
                if not self._ventana():
                    return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
                return self._json(usar_pin(d))
            if ruta == "/api/avisos/pc" and self._ventana():
                return self._json(usar_avisos_pc(d))
            if ruta == "/api/paquete/guardar" and self._ventana():          # los mods para los amigos, en Descargas de esta PC
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json({"ok": True, **paquete.guardar()})
            if ruta == "/api/gustos/guardar":      # Ajustes > Personalizar: tus gustos en un archivo de Descargas de esta PC
                if not self._ventana():
                    return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
                try:
                    return self._json({"ok": True, **gustos.guardar(d.get("datos"))})
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
            if ruta == "/api/reporte":             # "Reportar un problema": primero se ve, y luego se guarda ese mismo texto
                if not self._ventana():
                    return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
                if d.get("guardar") is not True:
                    REPORTE[0] = armar()
                    return self._json({"ok": True, "texto": REPORTE[0]})
                if not REPORTE[0]:
                    return self._json({"ok": False, "error": "Primero crea el reporte."})
                return self._json({"ok": True, "ruta": guardar_reporte(REPORTE[0])})
            if ruta == "/api/abrir_descargas":     # inicio: "Instala BlockHost en esa PC" (direccion fija, sin datos del usuario)
                abrir_url(DESCARGAS_URL)
                return self._json({"ok": True})
            if ruta == "/api/abrir_privada":       # las paginas de la red privada: solo estas dos direcciones
                if d.get("pagina") not in ("bajar", "compartir"):
                    return self._json({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
                abrir_url(PAGINAS_PRIVADA[d["pagina"]])
                return self._json({"ok": True})
            if ruta == "/api/abrir_guia":
                return self._json(abrir_guia(d))
            if ruta == "/api/agente/activar_remoto":
                return self._json(activar_remoto_ssh())
            if ruta == "/api/agente/estado_local":
                return self._json({"activo": _agente_local() is not None})
            if ruta == "/api/login":
                modo = d.get("modo") or "remoto"
                if modo == "agente":
                    if not self._ventana():
                        return self._json({"error": OPCION_RARA}, 400)
                    codigo, r = entrar_agente(d.get("id"))
                    return self._json(r or self._despues_de_entrar(), codigo)
                if modo in ("local", "windows") and self._ventana():
                    s = elegir_sesion_inicial()          # un solo cerebro: si el agente de esta PC vive, se usa el
                    if s:
                        SESION.usar(s)
                        CONFIG["modo"] = modo
                        guardar(CONFIG_F, CONFIG)
                        anotar("sesion en esta PC (a traves del agente)")
                        return self._json(self._despues_de_entrar())
                if modo == "local":
                    return self._login_local(d)
                if modo == "windows":
                    if not PUEDE_WINDOWS:
                        return self._json({"error": "Esto solo funciona en Windows."}, 400)
                    SESION.usar(SesionWindows())
                    CONFIG["modo"] = "windows"
                    guardar(CONFIG_F, CONFIG)
                    anotar("sesion en esta PC (Windows)")
                    return self._json(self._despues_de_entrar())
                if modo != "remoto":
                    return self._json({"error": OPCION_RARA}, 400)
                host, usuario, pw = d.get("host", ""), d.get("usuario", ""), d.get("password") or d.get("pw") or ""
                if not isinstance(host, str) or not isinstance(usuario, str) or not HOST_OK.match(host) \
                        or not USER_OK.match(usuario) or not isinstance(pw, str) or not pw:
                    return self._json({"error": "Revisa la IP, el usuario y la contraseña."}, 400)
                try:
                    REMOTA.conectar(host, usuario, pw, d.get("huella"))
                except HuellaNueva as h:
                    return self._json({"huella_nueva": h.huella})
                except paramiko.BadHostKeyException:
                    anotar(f"ALERTA: llave de {host} cambio; conexion rechazada")
                    return self._json({"error": "Peligro: la PC del servidor no es la misma de antes. Podría ser otra "
                                                "haciéndose pasar por ella, y no me conecté."}, 400)
                except paramiko.AuthenticationException:
                    anotar(f"intento de entrada fallido a {usuario}@{host}")
                    return self._json({"error": "El usuario o la contraseña no son correctos."}, 401)
                except (OSError, paramiko.SSHException) as e:
                    anotar(f"no se pudo conectar con {host}: {type(e).__name__}: {str(e)[:200]}")
                    return self._json({"error": f"No se pudo conectar con {host}. Revisa que esté prendida y en tu misma red."}, 502)
                SESION.usar(REMOTA)
                CONFIG.update(host=host, usuario=usuario, modo="remoto")
                guardar(CONFIG_F, CONFIG)
                anotar(f"sesion iniciada en {usuario}@{host}")
                return self._json(self._despues_de_entrar())
            if ruta == "/api/buscar":
                return self._json({"encontrados": buscar_pcs()})
            if ruta == "/api/prender":
                ok, msg = prender()
                return self._json({"ok": ok, "mensaje": msg})
            if ruta == "/api/logout":
                if (SESION.modo == "windows" or getattr(SESION, "id", None) == "local") and not d.get("inactividad"):
                    CONFIG["modo"] = "remoto"          # salio a proposito: la proxima vez no entra solo a esta PC
                    guardar(CONFIG_F, CONFIG)
                if SESION.modo == "agente" and not d.get("inactividad"):
                    _olvidar_ultimo()
                SESION.cerrar()
                anotar("sesion cerrada" + (" (por inactividad)" if d.get("inactividad") else ""))
                return self._json({"ok": True})
            if ruta == "/api/proyecto/guardar":
                return self._json(guardar_proyecto(d))
            if ruta == "/api/proyecto/tarea":
                tid, hecho = d.get("id"), d.get("hecho")
                if not isinstance(tid, str) or len(tid) > 40 or not isinstance(hecho, bool):
                    raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
                t = cargar(TAREAS_F, {})
                t[tid] = hecho
                guardar(TAREAS_F, t)
                return self._json({"ok": True})
            if ruta == "/api/pendientes":
                return self._json({"lista": _pendientes(), "aplicando": ESTADO_CAMBIOS["aplicando"],
                                   "ultimo": ESTADO_CAMBIOS["ultimo"]})
            if ruta in DEL_SERVIDOR:
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(DEL_SERVIDOR[ruta](d))
            if ruta == "/api/mundos/lista":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(_gm("lista-ver", _nombre_mundo(d.get("nombre"))))
            if ruta in ("/api/instalado", "/api/instalar/versiones", "/api/instalar/detalle", "/api/instalar/eula", "/api/modpack/buscar", "/api/modpack/versiones", "/api/traer/carpeta"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/instalado":
                    return self._json(estado_instalacion())
                if ruta == "/api/instalar/eula":
                    return self._json(abrir_eula())
                try:
                    if ruta == "/api/traer/carpeta":
                        return self._json(traidos.carpeta())
                    if ruta == "/api/modpack/buscar":
                        return self._json(modpacks.buscar_modpacks(d.get("texto", "")))
                    if ruta == "/api/modpack/versiones":
                        return self._json(modpacks.versiones_modpack(d.get("slug")))
                    if ruta == "/api/instalar/detalle":
                        return self._json(detalle_version(d.get("tipo"), d.get("version")))
                    return self._json(versiones_minecraft(d.get("tipo") or "vanilla", d.get("snapshots") is True))
                except (OSError, KeyError, IndexError, TypeError) as e:
                    anotar(f"versiones: {type(e).__name__}: {str(e)[:200]}")
                    return self._json({"error": internet.motivo(e, "La página de versiones contestó algo raro. Prueba otra vez.")}, 502)
            if ruta == "/api/version/revisar":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(revisar_cambio(d))
            if ruta == "/api/memoria":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(_memoria("ver"))
            if ruta in ("/api/loader", "/api/icono"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/loader":
                    return self._json(_gm("loader", timeout=60))
                if SESION.modo == "windows":
                    try:
                        with open(os.path.join(_winsrv().DIR, "server-icon.png"), "rb") as f:
                            return self._json({"png": base64.b64encode(f.read(100000)).decode()})
                    except OSError:
                        return self._json({"png": ""})
                _, out, _ = SESION.ejecutar(f"base64 -w0 {SESION.sh(SESION.en_servidor('server-icon.png'))} 2>/dev/null | head -c 140000")
                return self._json({"png": out.strip() if re.fullmatch(r"[A-Za-z0-9+/=]*", out.strip()) else ""})
            if ruta == "/api/afuera":
                return self._json(afuera.comprobar(d)) if SESION._pw is not None else self._json({"error": "sin_sesion"}, 401)
            if ruta == "/api/tunel/probar":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(probar_tunel(d))
            if ruta == "/api/amigo":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(por_que_no_entra(d))
            if ruta in ("/api/mundos/detalle", "/api/roles", "/api/reglas"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/roles":
                    return self._json(_gm("roles"))
                if ruta == "/api/reglas":
                    return self._json(_gm("reglas"))
                nombre = d.get("nombre")
                if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
                    raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
                return self._json(_gm("detalle", nombre))
            if ruta in ("/api/texturas/buscar", "/api/texturas/elegir"):
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                if ruta == "/api/texturas/buscar":
                    q = d.get("q") or ""
                    if not isinstance(q, str) or len(q) > 60 or "\n" in q:
                        raise ValueError("Busca con menos palabras (hasta 60 letras).")
                    return self._json(_gm("buscar-texturas", q, timeout=60))
                slug = d.get("slug")
                if not (isinstance(slug, str) and re.fullmatch(r"[a-z0-9\-_]{2,64}", slug)):
                    raise ValueError("Ese paquete no es válido. Elige otro de la lista.")
                return self._json(_gm("textura", slug, timeout=60))
            if ruta == "/api/cabeza":     # cabeza de la skin del jugador (Java)
                return self._json({"img": cabeza_jugador(d.get("nombre"))})
            if ruta == "/api/iconos_mods":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(iconos_mods())
            if ruta == "/api/para_jugar":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(para_jugar())
            if ruta == "/api/imagen":     # iconos de Modrinth (la pagina no puede cargar imagenes de afuera)
                return self._json({"img": imagen_modrinth(d.get("url"))})
            if ruta == "/api/mods/buscar":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                q, c = d.get("q") or "", d.get("categoria") or ""
                if not isinstance(q, str) or len(q) > 60 or "\n" in q or c not in ("",) + CATEGORIAS_MODS:
                    raise ValueError("Busca con menos palabras (hasta 60 letras).")
                return self._json(_gm("buscar", q, c, timeout=60))
            if ruta == "/api/mods/novedades":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                return self._json(_gm("novedades", timeout=120))
            if ruta == "/api/accion":
                if SESION._pw is None:
                    return self._json({"error": "sin_sesion"}, 401)
                codigo, msg = accion(d)
                return self._json({"ok": codigo == 0, "mensaje": msg or ("Hecho." if codigo == 0 else "No se pudo hacer. Prueba otra vez.")})
            return self._json({"error": "BlockHost no encontró eso. Actualízalo en todas tus PCs."}, 404)
        except ValueError as e:
            return self._json({"error": para_la_persona(e) if str(e) else "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        except Exception as e:
            return self._json({"error": para_la_persona(e)}, 500)


def vigilante():
    """Cierra el servidor cuando la ventana lleva un rato cerrada."""
    while True:
        time.sleep(10)
        if time.time() - ULTIMO_PING[0] > 60 and not OPERACION.locked():
            SESION.cerrar()
            try:
                os.remove(LOCK_F)
            except OSError:
                pass
            os._exit(0)


def _seccion_pedida(argv):
    """`--seccion x` (al volver de "Reiniciar para actualizar"): la seccion donde estaba, si es valida."""
    if "--seccion" in argv[:-1]:
        s = argv[argv.index("--seccion") + 1]
        if SECCION_OK.fullmatch(s):
            return s
    return None


def main():
    if instancia_existente():
        return
    ES_VENTANA[0] = True
    traidos.limpiar()
    if aplicar_al_abrir():                # hay una version nueva ya bajada: se aplica y se vuelve a abrir sola
        return
    _preparar_linux()
    srv = abrir_puerto()
    PUERTO[0] = srv.server_address[1]
    guardar(LOCK_F, {"puerto": PUERTO[0], "token": TOKEN}, privado=True)      # tiene el token: nace ya con 600
    try:   # en Windows, ademas, sin los permisos heredados de la carpeta
        if SISTEMA == "windows":
            subprocess.run(["icacls", LOCK_F, "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME')}:F"],
                           capture_output=True, creationflags=0x08000000)
        else:
            os.chmod(LOCK_F, 0o600)
    except Exception:
        pass
    seccion = _seccion_pedida(sys.argv[1:])
    url = f"http://127.0.0.1:{PUERTO[0]}/#t={TOKEN}" + (f"&p={seccion}" if seccion else "")
    inicial = elegir_sesion_inicial()       # un solo cerebro: si el agente de esta PC vive, la ventana lo usa
    if inicial:
        SESION.usar(inicial)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=vigilar_pendientes, daemon=True).start()
    threading.Thread(target=mantener_paso, daemon=True).start()
    threading.Thread(target=vigilar, daemon=True).start()
    threading.Thread(target=avisar_aqui, daemon=True).start()
    if PUEDE_WINDOWS:
        threading.Thread(target=vigilar_windows, daemon=True).start()
    if ventana_propia(url, esperar=diario.esperar):           # al cerrar la ventana se cierra todo
        diario.esperar()
        SESION.cerrar()
        try:
            os.remove(LOCK_F)
        except OSError:
            pass
        os._exit(0)
    threading.Thread(target=vigilante, daemon=True).start()
    abrir_ventana(url)
    while True:
        time.sleep(3600)


def correr_script():
    """BlockHost.exe --script nombre.py args: corre un script de minipc/ con el Python que va dentro del .exe."""
    import runpy
    if SISTEMA == "windows" and getattr(sys, "frozen", False):
        # el .exe es de ventana: sin consola, sys.stdout es None. Se conectan los manejadores que paso quien lo llamo.
        import ctypes, msvcrt
        for n, modo, attr in ((-10, os.O_RDONLY, "stdin"), (-11, os.O_WRONLY, "stdout"), (-12, os.O_WRONLY, "stderr")):
            try:
                h = ctypes.windll.kernel32.GetStdHandle(n)
                if h and h != -1:
                    setattr(sys, attr, open(msvcrt.open_osfhandle(h, modo), "r" if attr == "stdin" else "w", encoding="utf-8",
                                            errors="replace", **({} if attr == "stdin" else {"buffering": 1})))
            except OSError:
                pass
    nombre = sys.argv[2] if len(sys.argv) > 2 else ""
    ruta = os.path.join(MINIPC, nombre)
    if not re.fullmatch(r"[A-Za-z0-9_]+\.py", nombre) or not os.path.isfile(ruta):
        print("Ese programa no existe.", file=sys.stderr)
        sys.exit(2)
    sys.argv = [ruta] + sys.argv[3:]
    sys.path.insert(0, MINIPC)
    runpy.run_path(ruta, run_name="__main__")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--script":
        correr_script()
    elif len(sys.argv) > 1 and sys.argv[1] == "--agente":
        import agente
        agente.main_agente(sys.modules[__name__])
    elif len(sys.argv) > 1 and sys.argv[1] in ("--servidor", "--codigo", "--version"):
        import linux_agente
        sys.exit(linux_agente.cli(sys.argv[1:], sys.modules[__name__]))
    elif len(sys.argv) > 1 and sys.argv[1] in ("--instalar", "--desinstalar", "--soltar", "--estrenar"):
        import instalado
        sys.exit(instalado.cli(sys.argv[1:]))
    else:
        main()
