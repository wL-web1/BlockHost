"""
BlockDeck - servidor local de la app (Windows, Linux o Mac).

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
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ventana_aparte

if __name__ == "__main__" and sys.argv[1:2] == ["--ventana"]:          # antes que todo lo demas: solo es la ventana
    ventana_aparte.correr_hijo()
    sys.exit()

import diario
import nucleo   # noqa: F401   va antes que paramiko: avisa si falta una libreria
import paramiko

from amigo import por_que_no_entra
from acciones import abrir_eula, accion, prender
import segundo_plano
from actualizar import JUNTO_AL_RELOJ, SECCION_OK, aplicar_al_abrir, info_actualizacion
from agenda import ver_horarios
from autoapagado import despertador_estado
from cambiar import revisar_cambio
from cambios import ESTADO_CAMBIOS, REVISAR_YA, _nombre_mundo, _pendientes, tipos_pendientes, vigilar_pendientes          # noqa: F401  (tipos_pendientes lo pide el agente)
from conexion import (
    _aviso_ayudante_viejo, _olvidar_ultimo, _preparar_linux, _sin_acceso, activar_agente, activar_remoto_ssh, buscar_agentes,
    CANCELADA, elegir_sesion_inicial, emparejar_agente, entrar_agente, nuevo_intento, prender_agente, usar_si_sigue,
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
from imagenes import cabeza_jugador, icono_servidor, iconos_mods, imagen_modrinth
import afuera
import paquete
from para_jugar import para_jugar
from lugar import EN_USO
from nucleo import (
    CATEGORIAS_MODS, CONFIG, HOST_OK, LOCK_F, LOG_F, MINIPC, MUNDO_OK, OPCION_RARA, OPERACION, PROTOCOLO, PUEDE_LOCAL, PUEDE_WINDOWS,
    SISTEMA, TOKEN, USER_OK, USUARIO_LOCAL, WEB, anotar, guardar, para_la_persona, poner_config,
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
import espera_lista
import gustos
from respaldos import ver_respaldos
from seguridad import _encierro, seguridad_completa
from sesiones import (
    CABECERA_SERVIDOR, CONOCIDOS, SESION, _agente_local, _winsrv, HuellaCambiada, HuellaNueva, Sesion, SesionAgente, SesionLocal, SesionWindows,
    vigilar_windows,
)
from varios import ACCIONES_VARIOS, accion_varios, retomar, ver_servidores
from ventanas import AL_SALIR, APARTE, DESCARGAS_URL, ES_VENTANA, GUIA_URL, abrir_url, abrir_ventana, despedirse, instancia_existente, recordar_color, ventana_propia
from versiones import detalle_version, versiones_minecraft

# agente.py y linux_agente.py no importan servidor: reciben este modulo como `app` y tambien usan esto
from actualizar import actualiza_sola, buscar_actualizacion, fallo_antes, instalar_actualizacion   # noqa: F401
from conexion import _pedir_codigo_local                              # noqa: F401
from nucleo import DATOS, MUNDO_EMPACADO_OK, RAIZ, RESPALDO_OK, VERSION   # noqa: F401
from botones import puede_tocar                                       # noqa: F401
from ventanas import ventana_abierta                                  # noqa: F401


ESTATICOS = {"/": ("index.html", "text/html; charset=utf-8"),
             "/app.css": ("app.css", "text/css; charset=utf-8"),
             "/app.js": ("app.js", "application/javascript; charset=utf-8"),
             "/idiomas.js": ("idiomas.js", "application/javascript; charset=utf-8"),
             "/icono.png": ("icono.png", "image/png"),
             "/favicon.ico": ("icono.png", "image/png"),          # el navegador la pide por su cuenta
             **{f"/{c}/{n}": (f"{c}/{n}", "application/javascript; charset=utf-8") for c in ("js", "idiomas")
                for n in os.listdir(os.path.join(WEB, c)) if n.endswith(".js")},
             **{f"/cursores/{n}": (f"cursores/{n}", "image/svg+xml") for n in os.listdir(os.path.join(WEB, "cursores"))}}
FUENTE_RE = re.compile(r"^/fuentes/([a-z0-9-]+\.woff2)\Z")
ULTIMO_PING = [time.time()]
PUERTO = [0]
PUERTOS_VENTANA = (25610, 25611, 25612)      # fuera de los del agente y de los que el sistema reparte al azar
# con una SesionAgente, todo lo demas se reenvia a la PC del servidor
RUTAS_LOCALES = {"/api/ping", "/api/actualizacion", "/api/sesion", "/api/proyecto", "/api/proyecto/guardar",
                 "/api/login", "/api/logout", "/api/imagen", "/api/cabeza", "/api/agente/buscar",
                 "/api/agente/emparejar", "/api/agente/prender", "/api/agente/olvidar", "/api/agente/activar",
                 "/api/agente/estado_local", "/api/agente/activar_remoto", "/api/abrir_descargas", "/api/abrir_guia", "/api/abrir_privada", "/api/reporte", "/api/paquete/guardar", "/api/pin", "/api/avisos/pc", "/api/segundo_plano", "/api/gustos/guardar", "/api/gustos/revisar", "/api/color_ventana"}
REPORTE = [""]                      # el ultimo reporte que vio la persona
ACCIONES_LOCALES = ("copiar_respaldo", "mundo_a_esta_pc", "actualizar_blockhost", "reiniciar_actualizacion", "descargar_actualizacion", "actualizar_solo",
                    "abrir_pagina_blockhost", "abrir_tunel", "abrir_nombre_fijo", "abrir_guia_consolas")


RECIBEN = {"/api/modpack/archivo": modpacks.recibir, "/api/traer/archivo": traidos.recibir, "/api/datapacks/archivo": recibir_datapack}          # rutas que reciben un archivo tal cual
DEL_SERVIDOR = {"/api/datapacks": ver_datapacks, "/api/preparar": ver_preparar, "/api/archivos": ver_archivos, "/api/archivos/leer": leer_archivo}          # las contesta un programa de minipc/ en la PC del servidor
POR_LA_RED = {"/api/datapacks/archivo": datapack.MAX_ZIP}          # y las que tambien van a una PC con codigo: son pequenos


def abrir_guia(d):
    """Ayuda > Abrir la guia: direccion fija; de la interfaz solo se toma si esta en ingles."""
    if not GUIA_URL:
        return {"ok": False, "error": "BlockDeck no encontró eso. Actualízalo en todas tus PCs."}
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
    server_version = "BlockDeck"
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

    def _login_local(self, d, intento):
        """La app corre en la PC del servidor: sin SSH, la contrasena de Linux se prueba con sudo."""
        pw = d.get("pw") or d.get("password") or ""
        if not isinstance(pw, str) or not pw or len(pw) > 200 or "\n" in pw or "\r" in pw:
            return self._json({"error": "Escribe la contraseña."}, 400)
        if not PUEDE_LOCAL:
            return self._json({"error": "Esto solo funciona en la PC del servidor, con Linux."}, 400)
        if not USER_OK.match(USUARIO_LOCAL):
            return self._json({"error": "BlockDeck no puede usar ese nombre de usuario de Linux. Usa uno con minúsculas y números."}, 400)
        nueva = SesionLocal()
        try:
            nueva.conectar(pw)
        except PermissionError as e:
            anotar(f"intento de entrada local fallido ({USUARIO_LOCAL})")
            return self._json({"error": str(e)}, 401)
        except (OSError, subprocess.SubprocessError) as e:
            anotar(f"entrada local: {type(e).__name__}: {str(e)[:200]}")
            return self._json({"error": "No se pudo comprobar la contraseña. Prueba otra vez."}, 502)
        if not usar_si_sigue(intento, nueva):
            return self._json(CANCELADA)
        poner_config(modo="local")
        anotar(f"sesion local iniciada como {USUARIO_LOCAL}")
        return self._json(self._despues_de_entrar())

    def do_GET(self):
        if not self._permitido():
            return self._json({"error": "prohibido"}, 403)
        ruta = self.path.split("?")[0]
        if ruta in ESTATICOS:
            nombre, tipo = ESTATICOS[ruta]
            try:
                with open(os.path.join(WEB, nombre), "rb") as f:
                    datos = f.read()
            except OSError:
                return self._json({"error": "BlockDeck no encontró eso. Actualízalo en todas tus PCs."}, 404)
            self._cabeceras(200, tipo, len(datos))
            return self.wfile.write(datos)
        fuente = FUENTE_RE.match(ruta)
        if fuente:
            try:
                with open(os.path.join(WEB, "fuentes", fuente.group(1)), "rb") as f:
                    datos = f.read()
            except OSError:
                return self._json({"error": "BlockDeck no encontró eso. Actualízalo en todas tus PCs."}, 404)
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
            if ruta in LIBRES_GET and (ruta != "/api/avisos/pc" or self._ventana()):
                return self._json(LIBRES_GET[ruta](self))
            if SESION._pw is None:
                return self._json({"error": "sin_sesion"}, 401)
            if ruta == "/api/fluidez":
                return self._fluidez()
            if ruta == "/api/windows" and SESION.modo != "windows":
                return self._json({"error": "Esto solo se puede cuando el servidor está en esta PC."}, 400)
            if ruta in CON_SESION_GET:
                return self._json(CON_SESION_GET[ruta]())
            return self._json({"error": "BlockDeck no encontró eso. Actualízalo en todas tus PCs."}, 404)
        except Exception as e:
            return self._json({"error": para_la_persona(e)}, 500)

    def _sesion(self):
        conectado = SESION._pw is not None
        return {"conectado": conectado, "modo": SESION.modo if conectado else None,
                "puede_local": PUEDE_LOCAL, "puede_windows": PUEDE_WINDOWS, "guia": bool(GUIA_URL), "host": CONFIG["host"], "usuario": CONFIG["usuario"],
                "usuario_local": USUARIO_LOCAL, "nombre_mensajes": CONFIG["nombre_mensajes"],
                "macs": CONFIG.get("macs") or [], "sistema": SISTEMA, "protocolo": PROTOCOLO, "version": VERSION, "junto_al_reloj": segundo_plano.RESIDENTE[0] is not None,
                "ultimo_modo": CONFIG.get("modo") if CONFIG.get("modo") in ("remoto", "local", "windows") else "remoto",
                **self._info_sesion(conectado), **_aviso_ayudante_viejo()}

    def _fluidez(self):
        """"¿Por que va lento?": mide unos segundos en la PC del servidor."""
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/fluidez.py", timeout=40)
        try:
            return self._json(json.loads(out))
        except ValueError:
            anotar(f"fluidez: no se pudo medir ({codigo}) {(err or out).strip()[-200:]}")
            return self._json({"error": "No se pudo medir cómo va el servidor. Prueba otra vez."}, 500)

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
                return self._json({"error": "Para usar un archivo, abre BlockDeck en la PC del servidor."}, 400)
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
        if largo > {"/api/accion": permisos.MAX_ACCION, "/api/gustos/guardar": gustos.MAX_CUERPO, "/api/gustos/revisar": gustos.MAX_CUERPO}.get(self.path, 20000):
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
            if ruta in SOLO_VENTANA and not self._ventana():
                return self._json({"error": "BlockDeck no encontró eso. Actualízalo en todas tus PCs."}, 404)
            if ruta in PASOS_POST:                # contestan ellas: con su propio codigo
                return getattr(self, PASOS_POST[ruta])(d)
            if ruta in LIBRES_POST:
                return self._json(LIBRES_POST[ruta](d))
            if ruta not in CON_SESION_POST:
                return self._json({"error": "BlockDeck no encontró eso. Actualízalo en todas tus PCs."}, 404)
            if SESION._pw is None:
                return self._json({"error": "sin_sesion"}, 401)
            return self._con_internet(ruta, d) if ruta in DE_INTERNET else self._json(CON_SESION_POST[ruta](d))
        except ValueError as e:
            return self._json({"error": para_la_persona(e) if str(e) else "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        except Exception as e:
            return self._json({"error": para_la_persona(e)}, 500)

    def _con_internet(self, ruta, d):
        try:
            return self._json(CON_SESION_POST[ruta](d))
        except (OSError, KeyError, IndexError, TypeError) as e:
            anotar(f"versiones: {type(e).__name__}: {str(e)[:200]}")
            return self._json({"error": internet.motivo(e, "La página de versiones contestó algo raro. Prueba otra vez.")}, 502)

    def _emparejar(self, d):
        codigo, r = emparejar_agente(d)
        return self._json(r, codigo)

    def _olvidar(self, d):
        id_ag = d.get("id")
        ok = isinstance(id_ag, str) and CONOCIDOS.quitar(id_ag)
        if ok:
            if SESION.modo == "agente" and SESION.id == id_ag:
                SESION.cerrar()
            _olvidar_ultimo(id_ag)
            anotar(f"PC olvidada: {id_ag}")
        return self._json({"ok": bool(ok)})

    def _tema(self, d):
        """Ajustes > Personalizar > Temas: guardar uno en Descargas de esta PC, o revisar uno traido."""
        try:
            return self._json({"ok": True, **(gustos.guardar(d.get("datos")) if self.path.split("?")[0].endswith("guardar") else gustos.revisar(d.get("datos")) or {})})
        except ValueError as e:
            return self._json({"error": str(e)}, 400)

    def _reportar(self, d):
        """"Reportar un problema": primero se ve, y luego se guarda ese mismo texto."""
        if d.get("guardar") is not True:
            REPORTE[0] = armar()
            return self._json({"ok": True, "texto": REPORTE[0]})
        if not REPORTE[0]:
            return self._json({"ok": False, "error": "Primero crea el reporte."})
        return self._json({"ok": True, "ruta": guardar_reporte(REPORTE[0])})

    def _abrir_privada(self, d):
        """Las paginas de la red privada: solo estas dos direcciones."""
        if d.get("pagina") not in ("bajar", "compartir"):
            return self._json({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        abrir_url(PAGINAS_PRIVADA[d["pagina"]])
        return self._json({"ok": True})

    def _entrar(self, d):
        modo, intento = d.get("modo") or "remoto", nuevo_intento()          # el turno se toma al empezar: lo lento viene despues
        if modo == "agente":
            if not self._ventana():
                return self._json({"error": OPCION_RARA}, 400)
            codigo, r = entrar_agente(d.get("id"), intento)
            return self._json(r or self._despues_de_entrar(), codigo)
        if modo in ("local", "windows") and self._ventana():
            s = elegir_sesion_inicial()          # un solo cerebro: si el agente de esta PC vive, se usa el
            if s:
                if not usar_si_sigue(intento, s):
                    return self._json(CANCELADA)
                poner_config(modo=modo)
                anotar("sesion en esta PC (a traves del agente)")
                return self._json(self._despues_de_entrar())
        if modo == "local":
            return self._login_local(d, intento)
        if modo == "windows":
            if not PUEDE_WINDOWS:
                return self._json({"error": "Esto solo funciona en Windows."}, 400)
            if not usar_si_sigue(intento, SesionWindows()):
                return self._json(CANCELADA)
            poner_config(modo="windows")
            anotar("sesion en esta PC (Windows)")
            return self._json(self._despues_de_entrar())
        if modo != "remoto":
            return self._json({"error": OPCION_RARA}, 400)
        return self._login_remoto(d, intento)

    def _login_remoto(self, d, intento):
        host, usuario, pw = d.get("host", ""), d.get("usuario", ""), d.get("password") or d.get("pw") or ""
        if not isinstance(host, str) or not isinstance(usuario, str) or not HOST_OK.match(host) \
                or not USER_OK.match(usuario) or not isinstance(pw, str) or not pw:
            return self._json({"error": "Revisa la IP, el usuario y la contraseña."}, 400)
        nueva = Sesion()          # la suya: conectar la que ya esta puesta metia a la persona aunque hubiera cancelado
        try:
            nueva.conectar(host, usuario, pw, d.get("huella"))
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
        if not usar_si_sigue(intento, nueva):
            return self._json(CANCELADA)
        poner_config(host=host, usuario=usuario, modo="remoto")
        anotar(f"sesion iniciada en {usuario}@{host}")
        return self._json(self._despues_de_entrar())

    def _cerrar_sesion(self, d):
        nuevo_intento()
        if d.get("cancelar"):          # toco Volver mientras conectaba. Si acababa de contestar, se cierra; la PC de siempre no se olvida
            SESION.cerrar()
            return self._json({"ok": True})
        if (SESION.modo == "windows" or getattr(SESION, "id", None) == "local") and not d.get("inactividad"):
            poner_config(modo="remoto")          # salio a proposito: la proxima vez no entra solo a esta PC
        if SESION.modo == "agente" and not d.get("inactividad"):
            _olvidar_ultimo()
        SESION.cerrar()
        anotar("sesion cerrada" + (" (por inactividad)" if d.get("inactividad") else ""))
        return self._json({"ok": True})


def _agentes_cerca():
    return {"agentes": [{"id": a["id"], "nombre": a.get("nombre"), "ip": a.get("ip"), "puerto": a.get("puerto"),
                         "version": a.get("version"), "codigo_abierto": bool(a.get("codigo_abierto")),
                         "emparejado": CONOCIDOS.obtener(a["id"]) is not None} for a in buscar_agentes()]}


def _abrir_descargas():
    """Inicio, "Instala BlockDeck en esa PC": direccion fija, sin datos del usuario."""
    abrir_url(DESCARGAS_URL)
    return {"ok": True}


def _prender():
    ok, msg = prender()
    return {"ok": ok, "mensaje": msg}


def _detalle_mundo(d):
    nombre = d.get("nombre")
    if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
        raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
    return _gm("detalle", nombre)


def _busqueda(d, categorias=("",)):
    q, c = d.get("q") or "", d.get("categoria") or ""
    if not isinstance(q, str) or len(q) > 60 or "\n" in q or c not in categorias:
        raise ValueError("Busca con menos palabras (hasta 60 letras).")
    return q, c


def _elegir_textura(d):
    slug = d.get("slug")
    if not (isinstance(slug, str) and re.fullmatch(r"[a-z0-9\-_]{2,64}", slug)):
        raise ValueError("Ese paquete no es válido. Elige otro de la lista.")
    return _gm("textura", slug, timeout=60)


def _hacer_accion(d):
    codigo, msg = accion(d)
    return {"ok": codigo == 0, "mensaje": msg or ("Hecho." if codigo == 0 else "No se pudo hacer. Prueba otra vez.")}


def _ultimas_lineas():
    if not os.path.exists(LOG_F):
        return {"lineas": []}
    with open(LOG_F, encoding="utf-8") as f:
        return {"lineas": f.read().splitlines()[-80:][::-1]}


def _de_windows():
    w = _winsrv()
    return {"opciones": w.opciones(), "firewall": w.estado_firewall(), "vigilante": bool(w.guardian_vivo()), "encierro": _encierro(w),
            "inicio_apagado": w.apagado_en_windows(w.RUN_SERVIDOR)}


# Las rutas de GET: las primeras no necesitan haber entrado a un servidor
LIBRES_GET = {
    "/api/ping": lambda m: {"ok": True},
    "/api/avance": lambda m: progreso.ver(),             # por donde va el trabajo largo de ahora
    "/api/avisos/pc": lambda m: ver_avisos_pc(),
    "/api/avisos/eventos": lambda m: ver_eventos(),
    "/api/avisos": lambda m: ver_avisos(),
    "/api/afuera": lambda m: afuera.ver_afuera(),
    "/api/botones": lambda m: ver_botones(),
    "/api/actualizacion": lambda m: info_actualizacion("forzar=1" in m.path),
    "/api/sesion": lambda m: m._sesion(),
    "/api/proyecto": lambda m: proyecto(),
    "/api/registro": lambda m: _ultimas_lineas(),
}
CON_SESION_GET = {
    "/api/paquete": lambda: paquete.armar(),
    "/api/servidores": lambda: ver_servidores(),
    "/api/estado": lambda: espera_lista.sin_los_que_esperan(SESION.json_remoto("--json")),
    "/api/procesos": lambda: SESION.json_remoto("--procesos"),
    "/api/jugadores": lambda: {**SESION.json_remoto("--jugadores --json"), "en_espera": espera_lista.ver()},
    "/api/respaldos": lambda: ver_respaldos(),
    "/api/mundos": lambda: _gm("info", timeout=180),
    "/api/ajustes_todos": lambda: _gm("props-todos"),
    "/api/seguridad": lambda: {"revisiones": seguridad_completa()},
    "/api/paso": lambda: ver_paso(),
    "/api/tunel": lambda: ver_tunel(),
    "/api/diagnostico": lambda: diagnostico(),
    "/api/horarios": lambda: ver_horarios(),
    "/api/bedrock": lambda: ver_bedrock(),
    "/api/despertador": lambda: despertador_estado(),
    "/api/windows": lambda: _de_windows(),
}


# Las rutas de POST. Las lambdas buscan el nombre al usarlo: asi las pruebas pueden cambiarlo por otro.
SOLO_VENTANA = {r for r in RUTAS_LOCALES if r.startswith("/api/agente/")} | {
    "/api/pin", "/api/avisos/pc", "/api/segundo_plano", "/api/paquete/guardar", "/api/gustos/guardar", "/api/gustos/revisar", "/api/color_ventana", "/api/reporte"}
PASOS_POST = {"/api/agente/emparejar": "_emparejar", "/api/agente/olvidar": "_olvidar", "/api/gustos/guardar": "_tema", "/api/gustos/revisar": "_tema",
              "/api/reporte": "_reportar", "/api/abrir_privada": "_abrir_privada", "/api/login": "_entrar", "/api/logout": "_cerrar_sesion"}
LIBRES_POST = {               # sin haber entrado a un servidor
    "/api/agente/buscar": lambda d: _agentes_cerca(),
    "/api/agente/prender": lambda d: prender_agente(d.get("id")),
    "/api/agente/activar": lambda d: activar_agente(d),
    "/api/agente/activar_remoto": lambda d: activar_remoto_ssh(),
    "/api/agente/estado_local": lambda d: {"activo": _agente_local() is not None},
    "/api/pin": lambda d: usar_pin(d),
    "/api/avisos/pc": lambda d: usar_avisos_pc(d),
    "/api/segundo_plano": lambda d: segundo_plano.usar(d),
    "/api/color_ventana": lambda d: recordar_color(d),
    "/api/abrir_descargas": lambda d: _abrir_descargas(),
    "/api/abrir_guia": lambda d: abrir_guia(d),
    "/api/buscar": lambda d: {"encontrados": buscar_pcs()},
    "/api/prender": lambda d: _prender(),
    "/api/proyecto/guardar": lambda d: guardar_proyecto(d),
    "/api/pendientes": lambda d: {"lista": _pendientes(), "aplicando": ESTADO_CAMBIOS["aplicando"], "ultimo": ESTADO_CAMBIOS["ultimo"]},
    "/api/cabeza": lambda d: {"img": cabeza_jugador(d.get("nombre"))},          # la skin del jugador (Java)
    "/api/imagen": lambda d: {"img": imagen_modrinth(d.get("url"))},            # la pagina no puede cargar imagenes de afuera
}
DE_INTERNET = {"/api/instalar/versiones", "/api/instalar/detalle", "/api/modpack/buscar", "/api/modpack/versiones", "/api/traer/carpeta"}
CON_SESION_POST = {
    **DEL_SERVIDOR,
    "/api/accion": _hacer_accion,
    "/api/paquete/guardar": lambda d: {"ok": True, **paquete.guardar()},          # los mods para los amigos, en Descargas de esta PC
    "/api/mundos/lista": lambda d: _gm("lista-ver", _nombre_mundo(d.get("nombre"))),
    "/api/mundos/detalle": _detalle_mundo,
    "/api/roles": lambda d: _gm("roles"),
    "/api/reglas": lambda d: _gm("reglas"),
    "/api/instalado": lambda d: estado_instalacion(),
    "/api/instalar/eula": lambda d: abrir_eula(),
    "/api/instalar/versiones": lambda d: versiones_minecraft(d.get("tipo") or "vanilla", d.get("snapshots") is True),
    "/api/instalar/detalle": lambda d: detalle_version(d.get("tipo"), d.get("version")),
    "/api/modpack/buscar": lambda d: modpacks.buscar_modpacks(d.get("texto", "")),
    "/api/modpack/versiones": lambda d: modpacks.versiones_modpack(d.get("slug")),
    "/api/traer/carpeta": lambda d: traidos.carpeta(),
    "/api/version/revisar": lambda d: revisar_cambio(d),
    "/api/memoria": lambda d: _memoria("ver"),
    "/api/loader": lambda d: _gm("loader", timeout=60),
    "/api/icono": lambda d: icono_servidor(),
    "/api/afuera": lambda d: afuera.comprobar(d),
    "/api/tunel/probar": lambda d: probar_tunel(d),
    "/api/amigo": lambda d: por_que_no_entra(d),
    "/api/texturas/buscar": lambda d: _gm("buscar-texturas", _busqueda({"q": d.get("q")})[0], timeout=60),
    "/api/texturas/elegir": _elegir_textura,
    "/api/iconos_mods": lambda d: iconos_mods(),
    "/api/para_jugar": lambda d: para_jugar(),
    "/api/mods/buscar": lambda d: _gm("buscar", *_busqueda(d, ("",) + CATEGORIAS_MODS), timeout=60),
    "/api/mods/novedades": lambda d: _gm("novedades", timeout=120),
}


def vigilante():
    """Cierra el servidor cuando la ventana lleva un rato cerrada."""
    while True:
        time.sleep(10)
        if time.time() - ULTIMO_PING[0] > 60 and not OPERACION.locked():
            _terminar()


def _terminar():
    despedirse()
    SESION.cerrar()
    try:
        os.remove(LOCK_F)
    except OSError:
        pass
    os._exit(0)


def _entrar_solo():
    """Junto al reloj no hay pagina que lo haga: entra a esta PC o a la ultima con codigo, igual que app.js. Quien salio a proposito, se queda afuera."""
    modo = CONFIG.get("modo")
    inicial = elegir_sesion_inicial() if modo in ("windows", "local") else None
    if inicial:
        SESION.usar(inicial)
    elif modo == "windows" and PUEDE_WINDOWS:
        SESION.usar(SesionWindows())
    elif not CONFIG.get("ultimo_agente") or entrar_agente(CONFIG["ultimo_agente"])[1] is not None:
        return
    anotar("sesion abierta junto al reloj")
    Manejador._despues_de_entrar()


def _en_el_navegador(url):
    """Sin ventana propia: el navegador, y BlockDeck se cierra cuando la pagina lleva un rato cerrada."""
    ULTIMO_PING[0] = time.time()
    threading.Thread(target=vigilante, daemon=True).start()
    abrir_ventana(url)


def _residir(seccion, escondida, r):
    """Windows: este programa se queda, con la ventana en otro y el icono junto al reloj cuando no hay ventana."""
    segundo_plano.RESIDENTE[0], APARTE[0] = r, r.ventana
    AL_SALIR.append(r.soltar)
    threading.Thread(target=r.vigilar, daemon=True).start()
    if not escondida:
        return r.mostrar(seccion=seccion) or r.sin_ventana()
    if not r.empezar_escondida():
        anotar("no se pudo poner el icono junto al reloj; BlockDeck se cierra")
        _terminar()
    if SESION._pw is None and not r.a_la_vista:
        try:
            _entrar_solo()
        except Exception as e:          # se vuelve a intentar cada rato (Residente.vuelta)
            anotar(f"no se pudo entrar solo: {type(e).__name__}: {str(e)[:150]}")
    return r.despierta.set()


def _seccion_pedida(argv):
    """`--seccion x` (al volver de "Reiniciar para actualizar"): la seccion donde estaba, si es valida."""
    if "--seccion" in argv[:-1]:
        s = argv[argv.index("--seccion") + 1]
        if SECCION_OK.fullmatch(s):
            return s
    return None


def main():
    escondida = SISTEMA == "windows" and JUNTO_AL_RELOJ in sys.argv[1:]
    if instancia_existente(mostrar=not escondida):
        return
    ES_VENTANA[0] = True
    traidos.limpiar()
    if aplicar_al_abrir(escondida):       # hay una version nueva ya bajada: se aplica y se vuelve a abrir sola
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
    base = f"http://127.0.0.1:{PUERTO[0]}/#t={TOKEN}"
    url = base + (f"&p={seccion}" if seccion else "")
    residente = segundo_plano.Residente(base, _entrar_solo, _terminar, lambda: _en_el_navegador(base)) if SISTEMA == "windows" else None
    if residente and not escondida:
        residente.preparar_ventana()          # tarda lo suyo en arrancar: que sea mientras se busca la sesion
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
    if residente:
        _residir(seccion, escondida, residente)
    elif ventana_propia(url, esperar=diario.esperar):           # al cerrar la ventana se cierra todo
        diario.esperar()
        _terminar()
    else:
        _en_el_navegador(url)
    while True:
        time.sleep(3600)


def correr_script():
    """BlockDeck.exe --script nombre.py args: corre un script de minipc/ con el Python que va dentro del .exe."""
    import runpy
    ventana_aparte.conectar_salidas()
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
