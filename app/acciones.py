"""POST /api/accion: valida y ejecuta cada accion de la interfaz."""
import decimal
import contextlib
import json
import os
import re
import shlex
import threading
import time

from afuera import poner_permiso
from agenda import cambio_el_nombre, poner_horarios
from actualizar import buscar_actualizacion, descargar_actualizacion, instalar_actualizacion, poner_actualiza_sola, reiniciar_actualizacion
from autoapagado import despertador_poner, seguir_despierto
from cambiar import cambiar_version
from avisos import guardar_avisos, probar_discord
from botones import guardar_botones, tocar_boton
from cambios import accion_mundos_mods, turno
from consolas import GUIA_URL, accion_puerto
from crear import instalar_servidor, mirar_pausa, reparar_java
from datapacks import accion_datapack
from preparar_mundo import accion_preparar
from editor import deshacer_archivo, guardar_archivo
import espera_lista
from llevar_mundo import empaquetar, guardar as guardar_mundo
from nucleo import (
    REPO,
    CONFIG, COPIAS_PC, DIMENSIONES, MODOS_JUEGO, NOMBRE_OK, OPCION_RARA, OPERACION, REGLAS_OK, RESPALDO_OK, SERVICIOS,
    anotar, poner_config,
)
import mods_jugador
import nombre_fijo
from ordenes import TIMEOUT_SERVICIO_S, _gm, _ints, _jugador, _lista_blanca_activa, _mc, _mc_windows, _num, _rcon, _texto, escribir_en_servidor
import progreso
from paso import cambiar_nombre, cambiar_paso, instalar_tunel, pagina_tunel
from red import _wol, red_casa
from respaldos import cambiar_lugares, poner_opciones, traer_de
from seguridad import ARREGLOS, arreglar_windows
from sesiones import SESION, _winsrv
from traidos import traer_mundo
from ventanas import abrir_url
from versiones import EULA_URL


def abrir_eula():
    abrir_url(EULA_URL)
    return {"ok": True}


def _restaurar(archivo):
    codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/respaldo.py --revisar {archivo} --avance", timeout=1800)
    if codigo:          # antes de apagar nada
        return codigo, out, err
    with turno():
        if SESION.modo == "windows":
            return SESION.ejecutar(f"python3 ~/BlockHost/respaldo.py --restaurar {archivo} --avance", timeout=1800)
        ruta = f"/home/{SESION.usuario}/" + SESION.en_casa("respaldos", archivo)
        return SESION.root(f"bash /home/{SESION.usuario}/BlockHost/restaurar.sh {shlex.quote(ruta)}", timeout=1800)


PROPIAS = {"boton": tocar_boton, "botones_guardar": guardar_botones, "avisos_guardar": guardar_avisos, "avisos_probar": probar_discord, "afuera_permiso": poner_permiso, "nombre_fijo": cambiar_nombre,
           "archivo_guardar": guardar_archivo, "archivo_deshacer": deshacer_archivo, "preparar_mundo": accion_preparar, "mods_jugador": mods_jugador.corregir}


def _coord(v):
    """Una coordenada como la escribe una persona: sin notacion cientifica (Minecraft no la entiende) y sin redondear."""
    texto = format(decimal.Decimal(repr(v)), "f")
    return texto.rstrip("0").rstrip(".") if "." in texto else texto


def _hacer_abrir_pagina_blockhost(d):
    abrir_url(f"https://github.com/{REPO}/releases" if d.get("todas") is True else buscar_actualizacion()["url"])
    return 0, "Abriendo la página de BlockDeck..."


def _hacer_abrir_nombre_fijo(d):
    abrir_url(nombre_fijo.pagina(d.get("pagina")))
    return 0, "Abriendo la página..."


def _hacer_abrir_tunel(d):
    abrir_url(pagina_tunel(d.get("pagina", "bajar")))
    return 0, "Abriendo la página de playit.gg..."


def _hacer_abrir_guia_consolas(d):
    abrir_url(GUIA_URL)
    return 0, "Abriendo la guía de Geyser..."


def _hacer_opciones_windows(d):
    if SESION.modo != "windows":
        raise ValueError("Esto solo se puede cuando el servidor está en esta PC.")
    cambios = d.get("cambios")
    if not isinstance(cambios, dict) or not cambios:
        raise ValueError("No hay nada que cambiar.")
    _winsrv().guardar_opciones(cambios)
    anotar(f"opciones de esta computadora: {cambios}")
    return 0, "Guardado."


def _hacer_firewall_windows(d):
    if SESION.modo != "windows":
        raise ValueError("Esto solo se puede cuando el servidor está en esta PC.")
    e = _winsrv().abrir_firewall()
    anotar(f"firewall: puertos {e['puertos']} abiertos")
    return 0, "Listo: el puerto " + ", ".join(map(str, e["puertos"])) + " está abierto para tus amigos."


def _hacer_aceptar_eula(d):
    if d.get("acepto") is not True:
        raise ValueError("Acepta la licencia de Minecraft (EULA) para seguir.")
    escribir_en_servidor("eula.txt", b"# Aceptada en BlockDeck (https://aka.ms/MinecraftEULA)\neula=true\n")
    anotar("EULA aceptada por el usuario")
    _mc("restart")
    return 0, "Licencia aceptada. Prendiendo el servidor..."


def _hacer_teleport(d):
    j = _jugador(d.get("jugador"))
    destino = d.get("destino") or {}
    if destino.get("tipo") == "jugador":
        otro = _jugador(destino.get("jugador"))
        cmd = f"tp {j} {otro}"
    elif destino.get("tipo") == "coords":
        dim = DIMENSIONES.get(destino.get("dim"))
        if not dim:
            raise ValueError(OPCION_RARA)
        x = _num(destino.get("x"), -30000000, 30000000)
        y = _num(destino.get("y"), -64, 320)
        z = _num(destino.get("z"), -30000000, 30000000)
        cmd = f"execute in {dim} run tp {j} {_coord(x)} {_coord(y)} {_coord(z)}"
    else:
        raise ValueError("Elige a dónde llevar al jugador.")
    anotar(f"teletransporte: {cmd}")
    return 0, _rcon(cmd)


def _hacer_respaldo_ahora(d):
    with turno(), progreso.trabajo("guardar", "copiar", "comprobar"):
        try:
            codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/respaldo.py --avance", timeout=1800)
        except Exception:
            mirar_pausa()
            raise
    anotar(f"respaldo manual -> {'ok' if codigo == 0 else 'error'}")
    return codigo, (out + err).strip()[-500:]


def _hacer_restaurar(d):
    archivo = d.get("archivo")
    if not (isinstance(archivo, str) and RESPALDO_OK.match(archivo)):
        raise ValueError("Ese respaldo no es válido. Elige otro de la lista.")
    lugar = d.get("lugar")
    with progreso.trabajo(*(["traer"] if lugar else []), "revisar", "sacar", "apagar", "cambiar", "prender"):
        codigo, out, err = traer_de(lugar, archivo) if lugar else (0, "", "")
        if not codigo:
            codigo, out, err = _restaurar(archivo)
    anotar(f"MUNDO RESTAURADO desde {archivo} -> {'ok' if codigo == 0 else 'error'}")
    return codigo, (out + err).strip()[-600:]


def _hacer_borrar_respaldo(d):
    archivo = d.get("archivo")
    if not (isinstance(archivo, str) and RESPALDO_OK.match(archivo)):
        raise ValueError("Ese respaldo no es válido. Elige otro de la lista.")
    codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/respaldo.py --borrar {archivo}", timeout=1800)
    anotar(f"respaldo borrado: {archivo} -> {'ok' if codigo == 0 else 'error'}")
    return codigo, "Respaldo borrado." if codigo == 0 else (out + err).strip()


def _hacer_copiar_respaldo(d):
    archivo = d.get("archivo")
    if not (isinstance(archivo, str) and RESPALDO_OK.match(archivo)):
        raise ValueError("Ese respaldo no es válido. Elige otro de la lista.")
    os.makedirs(COPIAS_PC, exist_ok=True)
    destino = os.path.join(COPIAS_PC, archivo)
    try:
        with progreso.trabajo("bajar"):
            SESION.bajar(SESION.en_casa("respaldos", archivo), destino + ".parcial")
        os.replace(destino + ".parcial", destino)
    finally:
        with contextlib.suppress(OSError):
            os.remove(destino + ".parcial")
    anotar(f"respaldo copiado a esta PC: {archivo}")
    return 0, f"Copiado a {destino}"


def _hacer_energia(d):
    modo = d.get("modo")
    if modo not in ("reboot", "poweroff"):
        raise ValueError(OPCION_RARA)
    try:
        aviso = "reinicia" if modo == "reboot" else "apaga"
        _rcon("tellraw @a " + json.dumps({"text": f"[{CONFIG.get('nombre_mensajes') or 'Servidor'}] El servidor se {aviso} en 10 segundos.", "color": "gold"}))
        time.sleep(10)
    except Exception:
        pass
    # systemd apaga Minecraft en orden (guarda el mundo) antes de apagar el equipo
    codigo, out, err = SESION.root(f"systemd-run --on-active=3 /bin/systemctl {modo}")
    anotar(f"MINI PC {'REINICIADA' if modo == 'reboot' else 'APAGADA'} -> {'ok' if codigo == 0 else 'error'}")
    if codigo == 0:
        threading.Timer(2, SESION.cerrar).start()
    return codigo, ("La PC del servidor se está reiniciando. Vuelve a entrar en 1 o 2 minutos." if modo == "reboot"
                    else "La PC del servidor se está apagando.") if codigo == 0 else (out + err).strip()


def _hacer_matar(d):
    pids = _ints(d.get("pids"))
    senal = d.get("senal")
    if senal not in (15, 9, 19, 18):
        raise ValueError(OPCION_RARA)
    if SESION.modo == "windows":
        w = _winsrv()
        import pc_windows
        pc_windows.terminar(pids, senal, w)
        anotar(f"procesos {pids} senal {senal}")
        return 0, ""
    cmd = f"kill -{senal} " + " ".join(map(str, pids))
    codigo, out, err = SESION.ejecutar(cmd)
    if codigo:
        codigo, out, err = SESION.root(cmd)
    anotar(f"procesos {pids} senal {senal} -> {'ok' if codigo == 0 else 'error'}")
    return codigo, (out + err).strip()


def _hacer_prioridad(d):
    pids = _ints(d.get("pids"))
    valor = d.get("valor")
    if not isinstance(valor, int) or not -10 <= valor <= 19:
        raise ValueError(OPCION_RARA)
    if SESION.modo == "windows":
        _winsrv()
        import pc_windows
        pc_windows.prioridad(pids, valor)
        anotar(f"prioridad {valor} a {pids}")
        return 0, ""
    cmd = f"renice -n {valor} -p " + " ".join(map(str, pids))
    codigo, out, err = SESION.ejecutar(cmd)
    if codigo:
        codigo, out, err = SESION.root(cmd)
    anotar(f"prioridad {valor} a {pids} -> {'ok' if codigo == 0 else 'error'}")
    return codigo, (out + err).strip()


def _hacer_servicio_windows(d):
    if d.get("nombre") != "minecraft" or d.get("accion") not in ("start", "stop", "restart"):
        raise ValueError(OPCION_RARA)
    _mc_windows(d["accion"])
    anotar(f"servidor {d['accion']} (Windows)")
    return 0, {"start": "Prendiendo el servidor...", "stop": "Servidor apagado.", "restart": "Reiniciando el servidor..."}[d["accion"]]


def _hacer_servicio(d):
    if SESION.modo == "windows":
        return _hacer_servicio_windows(d)
    nombre, acc = d.get("nombre"), d.get("accion")
    if nombre not in SERVICIOS or acc not in ("start", "stop", "restart", "enable", "disable"):
        raise ValueError(OPCION_RARA)
    unidad = SESION.servicio if nombre == "minecraft" else nombre          # "minecraft" es el servidor abierto: con varios, el suyo
    cmd = f"systemctl disable --now {unidad}" if acc == "disable" else \
          f"systemctl enable --now {unidad}" if acc == "enable" else f"systemctl {acc} {unidad}"
    if acc in ("start", "restart", "enable"):        # quitar el freno de caidas si estaba puesto
        cmd = f"sh -c 'systemctl reset-failed {unidad} 2>/dev/null; {cmd}'"
    codigo, out, err = SESION.root(cmd, **({"timeout": TIMEOUT_SERVICIO_S} if nombre == "minecraft" else {}))
    anotar(f"servicio {nombre} {acc} -> {'ok' if codigo == 0 else 'error'}")
    return codigo, (out + err).strip()


def _hacer_regla(d):
    nombre, valor = d.get("nombre"), d.get("valor")
    if nombre not in REGLAS_OK or not (isinstance(valor, str) and re.fullmatch(r"true|false|\d{1,3}", valor)):
        raise ValueError("Esa regla o ese valor no sirven. Elige otro de la lista.")
    r = _rcon(f"gamerule {nombre} {valor}")
    anotar(f"regla {nombre} = {valor}")
    return (1 if re.search(r"unknown|incorrect|invalid", r, re.I) else 0), r or "Regla cambiada."


def _hacer_rol(d):
    j, rol = _jugador(d.get("nombre")), d.get("rol")
    cmds = {"admin": [f"pardon {j}", f"op {j}"], "jugador": [f"pardon {j}", f"deop {j}"],
            "baneado": [f"deop {j}", f"ban {j} Bloqueado por el dueño del servidor"]}.get(rol)
    if not cmds:
        raise ValueError(OPCION_RARA)
    salida = [_rcon(c) for c in cmds]
    anotar(f"rol de {j} -> {rol}")
    return 0, " · ".join(x for x in salida if x) or "Rol cambiado."


def _hacer_modo_jugador(d):
    j, modo = _jugador(d.get("nombre")), d.get("modo")
    if modo not in MODOS_JUEGO:
        raise ValueError(OPCION_RARA)
    r = _rcon(f"gamemode {modo} {j}")
    anotar(f"modo de {j} -> {modo}")
    return 0, r or "Modo cambiado."


# lo que sigue suele ser la contrasena de un plugin de cuentas: no se guarda en el registro, que tambien leen los ayudantes
CON_CLAVE = re.compile(r"^((?:\w+:)?(?:login|l|register|reg|unregister|unreg|changepass\w*|cp|2fa|totp|authme|nlogin|openlogin)) .+$", re.I)


def _sin_clave(cmd):
    return CON_CLAVE.sub(r"\1 (...)", cmd)


def _hacer_rcon(d):
    cmd = _texto(d.get("comando"), 300).lstrip("/")
    anotar(f"consola: {_sin_clave(cmd)}")
    return 0, _rcon(cmd)


def _hacer_mensaje(d):
    destino = d.get("destino")
    if destino != "@a" and not (isinstance(destino, str) and NOMBRE_OK.match(destino)):
        raise ValueError("Ese nombre de jugador no es válido. Revisa cómo se escribe.")
    texto = _texto(d.get("texto"), 250)
    emisor = CONFIG.get("nombre_mensajes") or "Servidor"
    priv = destino != "@a"
    partes = [{"text": f"[{emisor}{' -> ti' if priv else ''}] ", "color": "light_purple" if priv else "gold",
               "bold": True}, {"text": texto, "color": "white", "bold": False}]
    anotar(f"mensaje a {destino}")
    return 0, _rcon(f"tellraw {destino} " + json.dumps(partes, ensure_ascii=False))


def _hacer_expulsar(d):
    n = d.get("nombre")
    if not (isinstance(n, str) and NOMBRE_OK.match(n)):
        raise ValueError("Ese nombre de jugador no es válido. Revisa cómo se escribe.")
    razon = d.get("razon") or ""
    if razon:
        razon = " " + _texto(razon, 100)
    anotar(f"expulsado {n}")
    return 0, _rcon(f"kick {n}{razon}")


def _hacer_whitelist(d):
    op = d.get("op")
    if op in ("on", "off"):
        anotar(f"lista blanca {op}")
        return 0, _lista_blanca_activa(op == "on")
    n = d.get("nombre")
    if op not in ("add", "remove") or not (isinstance(n, str) and NOMBRE_OK.match(n)):
        raise ValueError("Ese nombre de jugador no es válido. Revisa cómo se escribe.")
    anotar(f"lista blanca {op} {n}")
    if op == "remove":
        espera_lista.sacar(n)
        return 0, f"Quitaste a {n} de la lista blanca."
    return espera_lista.agregar(n)


def _hacer_arreglar(d):
    clave = d.get("id")
    if clave == "whitelist":
        anotar("lista blanca on (desde seguridad)")
        return 0, _lista_blanca_activa(True)
    if clave == "rcon":
        r = _gm("clave-consola")
        anotar("contrasena nueva de la consola interna")
        return 0, r["mensaje"]
    if SESION.modo == "windows" and clave in ("firewall_prender", "consola_windows", "encierro"):
        return arreglar_windows(clave)
    if clave not in ARREGLOS or SESION.modo == "windows":
        raise ValueError(OPCION_RARA)
    titulo, cmd, como_root = ARREGLOS[clave]
    if "{RED}" in cmd:
        red = red_casa()
        if not red:
            return 1, "Entra a la PC del servidor con su IP de casa (por ejemplo 192.168.1.50) y prueba otra vez."
        cmd = cmd.replace("{RED}", red)
    cmd = cmd.replace("{CASA}", f"/home/{SESION.usuario}").replace("{SRV}", shlex.quote(SESION.en_servidor())).replace("{SERVICIO}", SESION.servicio)
    codigo, out, err = SESION.root(cmd) if como_root else SESION.ejecutar(cmd)
    anotar(f"seguridad: {titulo} -> {'ok' if codigo == 0 else 'error'}")
    return codigo, (out + err).strip()


def _hacer_password(d):
    nueva = d.get("nueva")
    if not isinstance(nueva, str) or len(nueva) < 10 or ":" in nueva or "\n" in nueva:
        raise ValueError("La contraseña necesita 10 letras o más, y no puede llevar dos puntos (:).")
    codigo, out, err = SESION.root("chpasswd", extra=f"{SESION.usuario}:{nueva}\n")
    if codigo == 0:
        SESION.cambiar_pw(nueva)
    anotar(f"contrasena de {SESION.usuario} cambiada -> {'ok' if codigo == 0 else 'error'}")
    return codigo, "Contraseña cambiada." if codigo == 0 else (out + err).strip()


def _hacer_nombre_mensajes(d):
    poner_config(nombre_mensajes=_texto(d.get("valor"), 24))
    cambio_el_nombre()
    return 0, "Guardado."


# tipo -> quien lo hace. Las lambdas buscan el nombre al usarlo: asi las pruebas pueden cambiarlo por otro
ACCIONES = {
    **PROPIAS,
    "instalar_servidor": lambda d: instalar_servidor(d),
    "reparar_java": lambda d: reparar_java(),
    "cambiar_version": lambda d: cambiar_version(d),
    "actualizar_blockhost": lambda d: instalar_actualizacion(),
    "descargar_actualizacion": lambda d: descargar_actualizacion(),
    "actualizar_solo": lambda d: poner_actualiza_sola(d.get("activo")),
    "reiniciar_actualizacion": lambda d: reiniciar_actualizacion(d.get("seccion")),
    "abrir_pagina_blockhost": _hacer_abrir_pagina_blockhost,
    "abrir_nombre_fijo": _hacer_abrir_nombre_fijo,
    "tunel_instalar": lambda d: instalar_tunel(),
    "abrir_tunel": _hacer_abrir_tunel,
    "abrir_guia_consolas": _hacer_abrir_guia_consolas,
    "puerto_bedrock": lambda d: accion_puerto(),
    "paso": lambda d: cambiar_paso(d),
    "opciones_windows": _hacer_opciones_windows,
    "firewall_windows": _hacer_firewall_windows,
    "mundo_traer": lambda d: traer_mundo(d),
    "mundo_empaquetar": lambda d: empaquetar(d),
    "mundo_a_esta_pc": lambda d: guardar_mundo(d),
    "despertador": lambda d: despertador_poner(d),
    "seguir_despierto": lambda d: seguir_despierto(),
    "aceptar_eula": _hacer_aceptar_eula,
    "teleport": _hacer_teleport,
    "respaldo_ahora": _hacer_respaldo_ahora,
    "restaurar": _hacer_restaurar,
    "borrar_respaldo": _hacer_borrar_respaldo,
    "opciones_respaldos": lambda d: poner_opciones(d),
    "lugares_respaldos": lambda d: cambiar_lugares(d),
    "horarios": lambda d: poner_horarios(d),
    "copiar_respaldo": _hacer_copiar_respaldo,
    "energia": _hacer_energia,
    "matar": _hacer_matar,
    "prioridad": _hacer_prioridad,
    "servicio": _hacer_servicio,
    "regla": _hacer_regla,
    "rol": _hacer_rol,
    "modo_jugador": _hacer_modo_jugador,
    "rcon": _hacer_rcon,
    "mensaje": _hacer_mensaje,
    "expulsar": _hacer_expulsar,
    "whitelist": _hacer_whitelist,
    "arreglar": _hacer_arreglar,
    "password": _hacer_password,
    "nombre_mensajes": _hacer_nombre_mensajes,
}
DEL_MUNDO = ("mundo_", "mod_", "mods_", "ajustes_", "pendientes_", "lista_mundo", "loader_", "icono_", "memoria_", "bedrock")
CON_TURNO = ("mundo_borrar", "mundo_recuperar", "mundo_duplicar", "mod_borrar", "mundo_renombrar", "lista_mundo")


def _de_mundos_o_mods(tipo, d):
    if tipo in CON_TURNO and OPERACION.locked():      # el cambio en curso puede estar cambiando de mundo
        raise ValueError("Se están aplicando cambios al servidor. Espera a que terminen.")
    r = accion_mundos_mods(tipo, d)
    if r is None:
        raise ValueError(OPCION_RARA)
    return r


def accion(d):
    tipo = d.get("tipo")
    if not isinstance(tipo, str):
        raise ValueError(OPCION_RARA)
    if tipo in ACCIONES:
        return ACCIONES[tipo](d)
    if tipo.startswith("datapack_"):
        return accion_datapack(tipo, d)
    if tipo.startswith(DEL_MUNDO):
        return _de_mundos_o_mods(tipo, d)
    raise ValueError(OPCION_RARA)


def prender():
    """Wake-on-LAN: manda el 'paquete magico' a la red de casa."""
    macs = CONFIG.get("macs") or []
    if not macs:
        return False, "Todavía no conozco la PC del servidor. Entra una vez mientras está prendida y después podré prenderla."
    enviados = _wol(macs, CONFIG.get("host", ""))
    anotar("senal de encendido (Wake-on-LAN) enviada")
    solo_wifi = all(m.get("wifi") for m in macs)
    return enviados > 0, ("Le avisé a la PC que se prenda. Si en 2 minutos no prende, lee la nota de abajo."
                          + (" Ojo: la PC del servidor está conectada por WiFi, y casi ninguna prende por WiFi." if solo_wifi else ""))
