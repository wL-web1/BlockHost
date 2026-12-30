"""Encontrar, emparejar, prender y entrar a la PC del servidor (ver agente.py y pareo.py)."""
import base64
import http.client
import json
import os
import re
import secrets
import socket
import sys
import threading
import time

import activar_remoto
import descubrir
import pareo
import privada
from actualizar import huellas_publicadas
from nucleo import CONFIG, DATOS, HOST_OK, MAC_OK, RAIZ, REPO, SISTEMA, VERSION, anotar, cargar, poner_config
from red import _wol
from sesiones import (
    AGENTE_LOCAL_F, CABECERA_AGENTE, CONOCIDOS, SESION, _agente_local, _huella_normal, _misma_huella, _tls_agente, _winsrv,
    HuellaCambiada, sesion_agente_local, SesionAgente,
)


REINICIAR_AGENTE = "Cierra BlockDeck por completo (también el icono junto al reloj) y vuelve a abrirlo."


def _post_codigo(d, metodo="POST", ruta="/api/agente/codigo", datos=None):
    """Una llamada al agente por 127.0.0.1. -> (status, cuerpo dict). Huella distinta: RuntimeError."""
    con, huella = _tls_agente("127.0.0.1", d["puerto"])
    try:
        if not _misma_huella(huella, _huella_normal(d["huella"])):
            raise RuntimeError("Contestó otro programa en vez de BlockDeck. " + REINICIAR_AGENTE)
        con.request(metodo, ruta, body=json.dumps(datos or {}).encode("utf-8") if metodo == "POST" else None,
                    headers={CABECERA_AGENTE: d["credencial"], "Content-Type": "application/json"})
        r = con.getresponse()
        try:
            cuerpo = json.loads(r.read().decode("utf-8") or "{}")
        except ValueError:
            cuerpo = {}
        return r.status, cuerpo if isinstance(cuerpo, dict) else {}
    finally:
        con.close()


def _hablar_local(d, releer=None, **como):
    """Si el agente de esta PC no acepta la credencial (401) se vuelve a leer agente-local.json una vez: pudo reescribirlo."""
    st, cuerpo = _post_codigo(d, **como)
    if st == 401:
        nuevo = (releer or _agente_local)()
        if nuevo and nuevo.get("credencial") != d.get("credencial"):
            return _post_codigo(nuevo, **como)
    return st, cuerpo


def _saludar_local(d):
    """El agente de esta PC contesta y es el suyo. No abre ningun codigo: eso lo hace la invitacion. -> ""."""
    st, _ = _hablar_local(d, metodo="GET", ruta="/api/ping")
    if st != 200:
        raise RuntimeError("Quedó abierto un BlockDeck viejo en esta PC. " + REINICIAR_AGENTE)
    return ""


def _pedir_codigo_local(d, releer=None):
    """Pide un codigo al agente de esta PC, comprobando que el certificado es el suyo (huella). Para una PC sin pantalla: lo pide su dueno
    en la terminal, entra sin Aceptar y solo desde la red de casa."""
    st, cuerpo = _hablar_local(d, releer, datos={"permiso": "dueno"})
    if st == 200 and cuerpo.get("codigo"):
        return str(cuerpo["codigo"])
    if st == 409 and cuerpo.get("otra_red"):
        raise RuntimeError(cuerpo["error"])
    if st == 401:
        raise RuntimeError("Quedó abierto un BlockDeck viejo en esta PC. " + REINICIAR_AGENTE)
    if st == 200:
        raise RuntimeError("BlockDeck contestó sin código. Puede ser una versión vieja. " + REINICIAR_AGENTE)
    raise RuntimeError(f"No se pudo crear el código en esta PC ({st}). " + REINICIAR_AGENTE)


def activar_agente_windows(w=None, pedir=None, espera_s=15):
    """Deja el agente listo en esta PC (arranca con Windows, firewall, en marcha) y devuelve un codigo para emparejar otra PC."""
    try:
        w = w or _winsrv()
        if not w.firewall_agente_ok():          # si ya esta todo bien no se pide permiso; si algo falta o lo bloquea, se arregla
            try:
                w.abrir_firewall()
            except RuntimeError as e:
                return {"ok": False, "error": str(e)}
            if not w.firewall_agente_ok():
                return {"ok": False, "error": "Windows no dejó abrir la conexión. Acepta el permiso y prueba otra vez."}
        w.poner_inicio_agente(True)             # solo con el firewall listo (si no, cada inicio traeria el aviso y los bloqueos)
        d = _agente_local()
        if not d:
            try:
                os.remove(AGENTE_LOCAL_F)          # datos viejos de un agente que ya no esta
            except OSError:
                pass
            w.lanzar_agente()
            fin = time.time() + espera_s
            while not d and time.time() < fin:
                time.sleep(0.3)
                d = _agente_local()
        if not d:
            return {"ok": False, "error": "Esta PC no pudo prepararse. Prueba otra vez en un momento."}
        codigo = (pedir or _pedir_codigo_local)(d)
        return {"ok": True, "codigo": codigo, "nombre": socket.gethostname(), "expira_s": 300}
    except OSError as e:                         # el agente no contesto bien por la red local (cerrado a medias, colgado)
        anotar(f"activar agente: sin respuesta del agente local ({type(e).__name__}: {e})")
        return {"ok": False, "error": "BlockDeck no contesta en esta PC. " + REINICIAR_AGENTE}
    except Exception as e:
        anotar(f"activar agente: {e}")
        return {"ok": False, "error": str(e) if isinstance(e, RuntimeError) else "No se pudo activar el acceso desde otras PCs. Prueba otra vez."}


def elegir_sesion_inicial():
    """Un solo cerebro: si el agente de esta PC vive, la ventana lo usa a el (nunca abre una sesion propia).
    -> SesionAgente conectada, o None si no hay agente local."""
    try:
        s = sesion_agente_local()
        if s is None:
            return None
        s.conectar()
        return s
    except Exception as e:                # huella no valida o cambiada, sin acceso, sin red: nunca tumbar main()
        try:
            anotar(f"agente de esta PC: no se pudo usar ({type(e).__name__})")
        except OSError:
            pass
        return None


def buscar_agentes():
    """PCs con BlockDeck en la red (descubrimiento UDP) y en la red privada, sin el agente de esta misma PC."""
    propio = cargar(os.path.join(DATOS, "agente.json"), {})
    propio = propio.get("id") if isinstance(propio, dict) else None
    return [a for a in descubrir.buscar(ademas=privada.leer()["equipos"]) if a.get("id") != propio]


def _id_pc():
    """Id fijo de esta PC para que el agente la reconozca (no es secreto)."""
    if not (isinstance(CONFIG.get("id_pc"), str) and re.fullmatch(r"[0-9a-f]{32}", CONFIG["id_pc"])):
        poner_config(id_pc=secrets.token_hex(16))
    return CONFIG["id_pc"]


def _emparejar_con(ip, puerto, codigo, id_esperado=None):
    """SPAKE2 con el agente en ip:puerto, ligado a la huella de ESTA conexion TLS. -> dict de respuesta."""
    sin_red = {"error": "No se pudo conectar con esa PC. Revisa que las dos estén prendidas y en la misma red."}
    huella_vista = [None]

    def llamar(ruta, datos):
        con, vista = _tls_agente(ip, puerto)
        try:
            if huella_vista[0] is None:
                huella_vista[0] = vista
            elif not _misma_huella(vista, huella_vista[0]):      # otro equipo a mitad del emparejamiento
                raise HuellaCambiada(vista)
            con.request("POST", ruta, body=json.dumps(datos).encode("utf-8"), headers={"Content-Type": "application/json"})
            r = con.getresponse()
            try:
                return r.status, json.loads(r.read(20000) or b"{}")
            except ValueError:
                return r.status, {}
        finally:
            con.close()

    pc = pareo.PareoControlador(codigo)
    try:
        st, r = llamar("/pareo/inicio", {"id_pc": _id_pc(), "nombre_pc": socket.gethostname()[:64] or "PC",
                                         "msg": base64.b64encode(pc.paso1()).decode("ascii")})
        if st == 409:
            return {"error": "Esa PC no tiene un código abierto o ya venció. Pide uno nuevo."}
        if st == 429:
            return {"error": "Fallaste el código varias veces. Espera 10 minutos y pide uno nuevo."}
        if st != 200:
            return {"error": "Esa PC no aceptó la conexión. Pide un código nuevo y prueba otra vez."}
        prueba_c = pc.paso2(base64.b64decode(r["msg"]), huella_vista[0])
        st, r = llamar("/pareo/confirmar", {"sesion": r["sesion"], "prueba": base64.b64encode(prueba_c).decode("ascii")})
    except HuellaCambiada:
        anotar(f"ALERTA: el certificado de {ip} cambio a mitad del emparejamiento; cancelado")
        return {"error": "Peligro: contestó otra PC a mitad de la conexión, así que la corté. Pide un código nuevo.", "huella": True}
    except (OSError, http.client.HTTPException):
        return sin_red
    except (KeyError, TypeError, ValueError):
        return {"error": "Esa PC contestó algo raro y no me conecté. Actualiza BlockDeck en las dos."}
    if st == 403:
        return {"error": "El código no es correcto. Revisa los números."}
    if st == 409:
        return {"error": "Esa PC no tiene un código abierto o ya venció. Pide uno nuevo."}
    try:
        if st != 200 or not pc.verificar(base64.b64decode(r["prueba"])):
            raise ValueError
        datos = json.loads(pc.descifrar(base64.b64decode(r["datos"])))
        id_ag, cred = datos["id"], datos["credencial"]
        if not (isinstance(id_ag, str) and re.fullmatch(r"[A-Za-z0-9_\-]{1,64}", id_ag) and isinstance(cred, str) and cred):
            raise ValueError
    except Exception:
        anotar(f"ALERTA: no se pudo comprobar la PC {ip} al emparejar; cancelado")
        return {"error": "No pude comprobar que sea la PC correcta y no me conecté. Pide un código nuevo."}
    if id_esperado and id_ag != id_esperado:
        return {"error": "Contestó otra PC, no la que elegiste, y no me conecté. Pide un código nuevo."}
    nombre = "".join(c for c in str(datos.get("nombre") or "") if c.isprintable()).strip()[:64] or ip
    macs = [m for m in datos.get("macs") or [] if isinstance(m, dict) and MAC_OK.match(str(m.get("mac", "")))]
    CONOCIDOS.guardar({"id": id_ag, "nombre": nombre, "huella": huella_vista[0], "ip": ip, "puerto": puerto,
                       "credencial": cred, "macs": macs})
    anotar(f"emparejada con la PC {nombre} ({ip})")
    return {"ok": True, "id": id_ag, "nombre": nombre, **({"espera": True} if datos.get("espera") is True else {})}


def emparejar_agente(d):
    """POST /api/agente/emparejar {"codigo", "id"?, "ip"?, "puerto"?} -> (codigo_http, respuesta)."""
    codigo = pareo.normalizar_codigo(d.get("codigo")) if isinstance(d.get("codigo"), str) else None
    if codigo is None:
        return 400, {"error": "El código tiene 6 números."}
    id_ag, ip = d.get("id"), d.get("ip")
    if id_ag is not None and not isinstance(id_ag, str):
        return 400, {"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}
    if ip:
        puerto = d.get("puerto", descubrir.PUERTO_TLS)
        if not (isinstance(ip, str) and HOST_OK.match(ip) and isinstance(puerto, int) and 0 < puerto < 65536):
            return 400, {"error": "Esa IP no es válida. Revisa cómo se escribe."}
        return 200, _emparejar_con(ip, puerto, codigo, id_ag)
    abiertos = [a for a in buscar_agentes() if a.get("codigo_abierto") and (not id_ag or a["id"] == id_ag)]
    if not abiertos:
        return 200, {"error": "No encontré ninguna PC con un código abierto. Revisa que las dos estén en la misma red."}
    if len(abiertos) > 1 and not id_ag:
        return 200, {"elegir": [{"id": a["id"], "nombre": a.get("nombre") or a["ip"]} for a in abiertos]}
    a = abiertos[0]
    return 200, _emparejar_con(a["ip"], int(a.get("puerto") or descubrir.PUERTO_TLS), codigo, a["id"])


def _olvidar_ultimo(id_ag=None):
    """La proxima vez no se entra sola a esa PC (salio a proposito, la olvido o le quitaron el acceso)."""
    if CONFIG.get("ultimo_agente") and (id_ag is None or CONFIG["ultimo_agente"] == id_ag):
        poner_config(quitar=("ultimo_agente",))


def _sin_acceso(id_ag, motivo):
    if motivo not in ("pausa", "espera"):         # esas dos se arreglan solas: la PC se queda
        _olvidar_ultimo(id_ag)
    if motivo == "rechazada":
        CONOCIDOS.quitar(id_ag)
    return 401, {"error": "sin_acceso", **({"motivo": motivo} if motivo else {})}


CANCELADA = {"error": "Conexión cancelada.", "cancelado": True}
_ENTRADA = threading.Lock()
_intento = 0


def nuevo_intento():
    """Alguien empieza a entrar a una PC, o toca Volver: lo que conteste un intento anterior ya no cuenta."""
    global _intento
    with _ENTRADA:
        _intento += 1
        return _intento


def usar_si_sigue(intento, sesion):
    """Pone esa sesion solo si nadie empezo otra mientras contestaba; si no, la cierra.
    Sin esto, la PC lenta cambiaba de servidor a quien ya estaba en otro."""
    with _ENTRADA:
        if intento == _intento:
            SESION.usar(sesion)
            return True
    sesion.cerrar()
    return False


def entrar_agente(id_ag, intento=None):
    """POST /api/login {"modo":"agente","id"} -> (codigo_http, respuesta). Si la IP guardada no contesta, se busca por id."""
    intento = intento or nuevo_intento()
    s = sesion_agente_local() if id_ag == "local" else None
    if s is None:
        info = CONOCIDOS.obtener(id_ag) if isinstance(id_ag, str) else None
        if not info:
            return 400, {"error": "No conozco esa PC. Conéctala otra vez con un código."}
        s = SesionAgente(info)
    peligro = (200, {"error": "Peligro: la PC del servidor no es la misma de antes. Podría ser otra "
                              "haciéndose pasar por ella, y no me conecté.", "huella": True})
    dormida = (200, {"error": "La PC del servidor está apagada o en otra red.", "dormida": True, "puede_prender": bool(s.macs)})
    try:
        s.conectar()
    except HuellaCambiada:
        anotar(f"ALERTA: el certificado de la PC {s.nombre} ({s.ip}) cambio; conexion rechazada")
        return peligro
    except PermissionError as e:
        return _sin_acceso(s.id, str(e))
    except ConnectionError:
        if s.id == "local":
            return dormida
        # en la red puede contestar mas de una PC con ese id (una podria ser falsa): se prueban todas
        vistos = [(a["ip"], int(a.get("puerto") or descubrir.PUERTO_TLS)) for a in buscar_agentes() if a.get("id") == s.id]
        vistos = [v for v in dict.fromkeys(vistos) if v != (s.ip, s.puerto)]
        falsa = False
        for ip, puerto in vistos:
            s.ip, s.host, s.puerto = ip, ip, puerto
            try:
                s.conectar()
                break
            except HuellaCambiada:
                anotar(f"ALERTA: {ip} contesto como la PC {s.nombre} pero su certificado no es el suyo; se ignoro")
                falsa = True
            except PermissionError as e:
                return _sin_acceso(s.id, str(e))
            except ConnectionError:
                pass
        else:
            return peligro if falsa else dormida
    if not usar_si_sigue(intento, s):
        anotar(f"la PC {s.nombre} contesto tarde: ya se habia salido de ahi")
        return 200, dict(CANCELADA)
    if s.id != "local":
        guardado = CONOCIDOS.obtener(s.id) or {}
        if (guardado.get("ip"), guardado.get("puerto")) != (s.ip, s.puerto):
            CONOCIDOS.actualizar_ip(s.id, s.ip, s.puerto)
            anotar(f"la PC {s.nombre} cambio de IP: ahora {s.ip}")
        if CONFIG.get("ultimo_agente") != s.id:          # la proxima vez entra sola a esta PC
            poner_config(ultimo_agente=s.id)
    anotar(f"sesion iniciada en la PC {s.nombre} ({s.ip}) por codigo")
    return 200, None


def _aviso_ayudante_viejo():
    """{"ayudante_viejo": True} en Linux si el ayudante de root instalado es de una version anterior."""
    if SISTEMA != "linux":
        return {}
    try:
        import linux_agente
        return {"ayudante_viejo": True} if linux_agente.ayudante_viejo_cache() else {}
    except Exception:
        return {}


ACCESOS_MENU = 2          # cuantos accesos hay en el menu (True: de cuando solo estaba el de abrir)


def _preparar_linux():
    """Linux empaquetado, primera vez: copia fija del paquete y acceso en el menu de aplicaciones."""
    if SISTEMA != "linux" or not getattr(sys, "frozen", False) or CONFIG.get("acceso_menu") == ACCESOS_MENU:
        return
    try:
        import linux_agente
        ya = CONFIG.get("acceso_menu") and os.path.exists(linux_agente.exe_fijo())          # solo le falta el de desinstalar
        linux_agente.crear_acceso_menu(linux_agente.exe_fijo() if ya else linux_agente.copiar_a_fijo(RAIZ))
        poner_config(acceso_menu=ACCESOS_MENU)
    except Exception as e:
        anotar(f"acceso en el menu: {type(e).__name__}")


def activar_agente(d):
    """POST /api/agente/activar: esta PC sera el servidor y se controla desde otra."""
    if SISTEMA == "windows":
        r = activar_agente_windows(pedir=_saludar_local)
        if r.get("ok"):
            s = elegir_sesion_inicial()          # la ventana pasa a usar el agente (para ver cuando se conecta la otra PC)
            if s:
                SESION.usar(s)
        return r
    if SISTEMA == "linux":
        pw = d.pop("pw", None)
        if not pw:
            return {"pide_pw": True}
        import linux_agente
        if d.get("solo_ayudante"):          # reinstala el ayudante viejo: sin tocar la sesion ni crear codigo
            return linux_agente.actualizar_ayudante(pw, sys.modules[__name__])
        r = linux_agente.activar(pw, sys.modules[__name__], pedir=_saludar_local)
        if r.get("ok"):
            s = elegir_sesion_inicial()
            if s:
                SESION.usar(s)
        return r
    return {"ok": False, "error": "Esto todavía no está disponible en este sistema."}


def activar_remoto_ssh():
    """POST /api/agente/activar_remoto: deja listo el Linux al que estamos conectados por SSH y da su codigo."""
    if SESION.modo != "remoto" or not SESION.conectado:
        return {"ok": False, "error": "Para esto, entra primero a la PC del servidor con su usuario y contraseña de Linux."}
    r = activar_remoto.activar(SESION, VERSION, REPO, emparejar=_emparejar_con, anotar=anotar, huellas=huellas_publicadas)
    anotar("conectar con codigo: " + ("activado en " + str(SESION.host) if r.get("ok") else "no se pudo (" + r.get("error", "") + ")"))
    return r


def prender_agente(id_ag):
    info = CONOCIDOS.obtener(id_ag) if isinstance(id_ag, str) else None
    macs = [m for m in (info or {}).get("macs") or [] if MAC_OK.match(str(m.get("mac", "")))]
    if not macs:
        return {"ok": False, "mensaje": "No conozco esa PC y no la puedo prender desde aquí. Préndela a mano."}
    enviados = _wol(macs, info.get("ip"))
    anotar(f"senal de encendido (Wake-on-LAN) enviada a {info.get('nombre')}")
    solo_wifi = all(m.get("wifi") for m in macs)
    return {"ok": enviados > 0, "mensaje": "Le avisé a la PC que se prenda. Si en 2 minutos no prende, revisa que esté enchufada."
            + (" Ojo: esa PC está conectada por WiFi, y casi ninguna prende por WiFi." if solo_wifi else "")}
