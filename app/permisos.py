"""Que puede hacer cada PC con acceso, y quien hizo que.

Cada ruta y cada accion esta en UN grupo de las dos tablas de abajo. Lo que no esta en ninguna es solo del dueno: algo nuevo nace
cerrado, y prueba_permisos falla hasta que alguien decide en que grupo va. No importa `servidor`: lo usa el agente.
"""
import json
import os
import threading
import time

DUENO, AYUDANTE, MIRAR, MEDIDA = "dueno", "ayudante", "mirar", "medida"
PERMISOS = (DUENO, AYUDANTE, MIRAR, MEDIDA)
NOMBRES = {DUENO: "Dueño", AYUDANTE: "Ayudante", MIRAR: "Solo mirar", MEDIDA: "A medida"}
MAX_ACCION = 2_500_000          # lo que puede medir lo que se manda a /api/accion: un archivo de texto de 1 MB, escrito en JSON

# los interruptores de "A medida" (sus textos estan en web/js/permisos.js)
INTERRUPTORES = ("prender", "jugadores", "consola", "contenido", "mundos", "respaldos", "ajustes", "horarios")
# estos grupos no se eligen: "ver" lo tienen todos; "botones" son los que el dueno marco (botones.py); "revisar", mirar a fondo la PC
VER, BOTONES, REVISAR = "ver", "botones", "revisar"
AYUDANTE_PUEDE = ("prender", "jugadores", "contenido", "mundos", "respaldos", "ajustes")

DURACIONES = {"siempre": 0, "dia": 86400, "semana": 7 * 86400, "mes": 30 * 86400}      # hasta cuando vale una invitacion aceptada

RUTAS = {
    VER: {"/api/ping", "/api/sesion", "/api/servidores", "/api/estado", "/api/avance", "/api/avisos/eventos", "/api/jugadores", "/api/respaldos", "/api/mundos",
          "/api/diagnostico", "/api/fluidez", "/api/paso", "/api/tunel", "/api/amigo", "/api/despertador", "/api/horarios", "/api/bedrock", "/api/pendientes",
          "/api/mundos/lista", "/api/mundos/detalle", "/api/datapacks", "/api/preparar", "/api/roles", "/api/reglas", "/api/loader", "/api/icono", "/api/memoria", "/api/instalado", "/api/cabeza",
          "/api/iconos_mods", "/api/para_jugar", "/api/paquete", "/api/imagen", "/api/windows", "/api/agente/salir"},
    "contenido": {"/api/mods/buscar", "/api/mods/novedades"},
    "ajustes": {"/api/texturas/buscar", "/api/texturas/elegir"},
    BOTONES: {"/api/botones"},
    REVISAR: {"/api/procesos", "/api/registro", "/api/seguridad", "/api/tunel/probar"},
    DUENO: {"/api/ajustes_todos", "/api/avisos", "/api/instalar/detalle", "/api/instalar/eula", "/api/instalar/versiones", "/api/modpack/archivo", "/api/modpack/buscar",
            "/api/modpack/versiones", "/api/traer/archivo", "/api/traer/carpeta", "/api/version/revisar",
            "/api/afuera", "/api/datapacks/archivo", "/api/archivos", "/api/archivos/leer",
            "/api/agente/bajar",          # el respaldo entero lleva la clave de la consola y las de los plugins
            "/api/agente/aceptar", "/api/agente/bitacora", "/api/agente/codigo", "/api/agente/invitacion", "/api/agente/invitar", "/api/agente/pausar", "/api/agente/pcs", "/api/agente/permiso", "/api/agente/privada", "/api/agente/quitar", "/api/agente/red",
            # cada PC las contesta ella misma, sin pasar por el agente: desde otra no hacen falta
            "/api/abrir_descargas", "/api/abrir_guia", "/api/abrir_privada", "/api/actualizacion", "/api/agente/activar", "/api/agente/activar_remoto", "/api/agente/buscar", "/api/agente/emparejar",
            "/api/agente/estado_local", "/api/agente/olvidar", "/api/agente/prender", "/api/avisos/pc", "/api/segundo_plano", "/api/buscar", "/api/login", "/api/logout", "/api/pin", "/api/prender",
            "/api/paquete/guardar", "/api/proyecto", "/api/proyecto/guardar", "/api/reporte", "/api/gustos/guardar", "/api/gustos/revisar", "/api/color_ventana"},
}
ACCIONES = {
    "prender": {"servicio", "seguir_despierto", "servidor_abrir", "pendientes_aplicar", "pendientes_quitar"},
    "jugadores": {"mensaje", "expulsar", "teleport", "modo_jugador", "whitelist", "lista_mundo"},
    "consola": {"rcon", "rol"},                                  # un operador usa los mismos comandos
    "contenido": {"mod_instalar", "mods_actualizar", "mod_estado", "mods_apagar"},
    "mundos": {"mundo_crear", "mundo_traer", "mundo_cambiar", "mundo_duplicar", "mundo_renombrar", "mundo_renombrar_activo"},
    "respaldos": {"respaldo_ahora"},
    "ajustes": {"ajustes_vivo", "ajustes_servidor", "regla", "icono_servidor"},
    "horarios": {"horarios", "despertador"},
    BOTONES: {"boton"},
    DUENO: {"servidor_crear", "servidor_nombrar", "servidor_borrar", "instalar_servidor", "cambiar_version", "reparar_java", "aceptar_eula", "loader_actualizar", "memoria_servidor", "ajustes_todos",
            "mod_borrar", "mods_restaurar", "mundo_borrar", "mundo_recuperar", "mundo_empaquetar", "restaurar", "borrar_respaldo", "opciones_respaldos", "botones_guardar", "nombre_mensajes", "mods_jugador",
            "paso", "tunel_instalar", "bedrock", "puerto_bedrock", "firewall_windows", "opciones_windows", "energia", "password", "arreglar", "matar", "prioridad",
            "avisos_guardar", "avisos_probar", "actualizar_blockhost", "lugares_respaldos", "nombre_fijo", "afuera_permiso",
            "archivo_guardar", "archivo_deshacer", "datapack_agregar", "datapack_estado", "datapack_quitar", "preparar_mundo",
            # de cada PC, sin pasar por el agente
            "copiar_respaldo", "mundo_a_esta_pc", "reiniciar_actualizacion", "descargar_actualizacion", "actualizar_solo", "abrir_pagina_blockhost", "abrir_tunel", "abrir_guia_consolas", "abrir_nombre_fijo"},
}
_GRUPO_RUTA = {r: g for g, rutas in RUTAS.items() for r in rutas}
_GRUPO_ACCION = {a: g for g, acciones in ACCIONES.items() for a in acciones}
# lo que queda escrito en "Quien hizo que": tipo -> (frase, dato que la acompana)
FRASES = {
    "paso": ("Abrió o cerró la entrada para amigos", None), "tunel_instalar": ("Instaló playit.gg", None),
    "servidor_abrir": ("Abrió otro servidor", "servidor"), "servidor_crear": ("Creó otro servidor", "nombre"),
    "servidor_nombrar": ("Cambió el nombre del servidor", "nombre"), "servidor_borrar": ("Borró un servidor", "servidor"),
    "servicio": ("Cambió el servidor", "accion"), "mensaje": ("Mandó un mensaje", None), "expulsar": ("Expulsó a un jugador", "nombre"),
    "teleport": ("Teletransportó a un jugador", "jugador"), "modo_jugador": ("Cambió el modo de un jugador", "nombre"), "rol": ("Cambió los permisos de un jugador", "nombre"),
    "whitelist": ("Cambió la lista blanca", "nombre"), "lista_mundo": ("Cambió la lista blanca de un mundo", "nombre"), "regla": ("Cambió una regla del mundo", "nombre"),
    "boton": ("Usó un botón propio", None), "botones_guardar": ("Cambió los botones propios", None), "avisos_guardar": ("Cambió los avisos", None), "avisos_probar": ("Probó los avisos", None),
    "nombre_fijo": ("Cambió el nombre fijo para entrar", None), "afuera_permiso": ("Cambió el permiso para comprobar desde internet", None),
    "rcon": ("Usó la consola", "comando"), "respaldo_ahora": ("Hizo un respaldo", None), "restaurar": ("Restauró un respaldo", "archivo"),
    "borrar_respaldo": ("Borró un respaldo", "archivo"), "opciones_respaldos": ("Cambió las opciones de los respaldos", None), "lugares_respaldos": ("Cambió dónde se guardan los respaldos", None), "ajustes_vivo": ("Cambió los ajustes del servidor", None), "ajustes_servidor": ("Cambió los ajustes del servidor", None),
    "ajustes_todos": ("Cambió los ajustes del servidor", None),
    "mod_instalar": ("Instaló un mod o plugin", "slug"), "mods_actualizar": ("Actualizó mods o plugins", None), "mod_estado": ("Activó o desactivó un mod o plugin", "archivo"), "mods_apagar": ("Desactivó mods que fallaban", None), "mod_borrar": ("Borró un mod o plugin", "archivo"),
    "mods_restaurar": ("Restauró los mods o plugins de antes", None), "loader_actualizar": ("Actualizó Fabric Loader", "version"), "memoria_servidor": ("Cambió la memoria del servidor", None),
    "mundo_crear": ("Creó un mundo", "nombre"), "mundo_traer": ("Trajo un mundo", "nombre"), "mundo_cambiar": ("Cambió de mundo", "nombre"), "mundo_duplicar": ("Duplicó un mundo", "origen"),
    "mundo_renombrar": ("Cambió el nombre de un mundo", "nombre"), "mundo_renombrar_activo": ("Cambió el nombre de un mundo", "nombre"), "mundo_borrar": ("Borró un mundo", "nombre"), "mundo_recuperar": ("Recuperó un mundo borrado", None), "mundo_empaquetar": ("Se llevó una copia de un mundo", "nombre"),
    "datapack_agregar": ("Agregó un datapack", "archivo"), "datapack_estado": ("Activó o desactivó un datapack", "archivo"), "datapack_quitar": ("Quitó un datapack", "archivo"),
    "preparar_mundo": ("Empezó, pausó o canceló preparar el mundo", None),
    "archivo_guardar": ("Cambió un archivo del servidor", "ruta"), "archivo_deshacer": ("Deshizo un cambio en un archivo", "ruta"),
    "icono_servidor": ("Cambió la imagen del servidor", None), "pendientes_aplicar": ("Aplicó los cambios pendientes", None), "pendientes_quitar": ("Quitó un cambio pendiente", None),
    "energia": ("Apagó la PC del servidor", "modo"), "instalar_servidor": ("Creó un servidor", "version"), "reparar_java": ("Reparó Java", None), "cambiar_version": ("Cambió la versión del servidor", "version"), "aceptar_eula": ("Aceptó la licencia de Minecraft", None),
    "actualizar_blockhost": ("Actualizó BlockDeck en la PC del servidor", None), "despertador": ("Cambió el apagado automático", None), "seguir_despierto": ("Pidió que siga despierto", None), "horarios": ("Cambió los horarios del servidor", None),
    "bedrock": ("Cambió la entrada desde consola y celular", None), "puerto_bedrock": ("Abrió el puerto de consola y celular", None),
    "opciones_windows": ("Cambió las opciones de la PC del servidor", None), "firewall_windows": ("Abrió los puertos en Windows", None), "arreglar": ("Arregló un punto de seguridad", None),
    "matar": ("Cerró un programa de la PC del servidor", None), "prioridad": ("Cambió la prioridad de un programa", None), "password": ("Cambió la contraseña de la PC del servidor", None),
    "mods_jugador": ("Corrigió qué mods necesitan los amigos", None), "nombre_mensajes": ("Cambió el nombre con que habla el servidor", None),
    "pc_nueva": ("Entró una PC nueva", "permiso"), "acceso_quitado": ("Quitó el acceso a una PC", "nombre"), "acceso_pausado": ("Pausó el acceso de una PC", "nombre"),
    "acceso_reanudado": ("Le devolvió el acceso a una PC", "nombre"), "acceso_dejado": ("Dejó de ayudar", None), "permiso": ("Cambió el permiso de una PC", "nombre"), "codigo": ("Creó un código para otra PC", None),
    "invitacion": ("Hizo una invitación para otra PC", None), "acceso_dado": ("Aceptó a una PC", "nombre"), "acceso_rechazado": ("Rechazó a una PC", "nombre"),
    "privada_si": ("Dejó entrar desde otra casa", None), "privada_no": ("Dejó de permitir entrar desde otra casa", None),
}
# estas acciones dicen lo que se hizo segun su dato, que ya no hace falta mostrar
FRASES_SEGUN = {"start": "Prendió el servidor", "stop": "Apagó el servidor", "restart": "Reinició el servidor",
                "poweroff": "Apagó la PC del servidor", "reboot": "Reinició la PC del servidor"}
MAX_LINEAS = 2000
MAX_DATO = 80


def es_del_dueno(tipo, d):
    """Lo que un permiso no alcanza aunque tenga esa accion: prender y apagar es solo Minecraft, no los demas programas ni si arrancan solos."""
    return tipo == "servicio" and (d.get("nombre") != "minecraft" or d.get("accion") not in ("start", "stop", "restart"))


def invitacion_valida(d):
    """Lo que el dueno eligio en la invitacion -> {"permiso", "puede", "dura"}, o ValueError."""
    permiso, dura = d.get("permiso"), d.get("dura", "siempre")
    puede = medida_valida(permiso, d.get("puede"))
    if not isinstance(dura, str) or dura not in DURACIONES or permiso == DUENO and dura != "siempre":      # un dueno con fin se daria a si mismo otro sin fin
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    return {"permiso": permiso, "puede": puede, "dura": DURACIONES[dura]}


def _legible(dato):
    """Lo que otra persona escribio, en una linea y sin letras invisibles (las que voltean el texto o cortan el renglon)."""
    texto = "".join(c if c.isprintable() else " " for c in str(dato)[:MAX_DATO * 4]).strip()
    return texto if len(texto) <= MAX_DATO else texto[:MAX_DATO - 1] + "…"


def grupos(permiso, medida=()):
    """Los grupos que tiene un permiso. Uno que no se conoce (de un BlockDeck mas nuevo) es solo mirar."""
    if permiso == DUENO:
        return {*RUTAS, *ACCIONES}
    if permiso == AYUDANTE:
        return {VER, BOTONES, REVISAR, *AYUDANTE_PUEDE}
    suyos = set(INTERRUPTORES) & set(medida or ()) if permiso == MEDIDA else set()
    return {VER, *suyos, *((BOTONES,) if "consola" in suyos else ())}


def puede_descartar(permiso, tipos, medida=()):
    """Un cambio pendiente lo descarta quien podria hacerlo: si no, prender el servidor alcanzaba para borrar el trabajo de otro."""
    return all(puede(permiso, "/api/accion", t, medida) for t in tipos)


def puede(permiso, ruta, tipo=None, medida=()):
    """True si una PC con `permiso` (y, si es a medida, esos interruptores) puede llamar a `ruta` y, en /api/accion, hacer `tipo`."""
    grupo = _GRUPO_ACCION.get(tipo, DUENO) if ruta == "/api/accion" else _GRUPO_RUTA.get(ruta, DUENO)
    return grupo in grupos(permiso, medida)


def medida_valida(permiso, medida):
    """Los interruptores en su orden, o ValueError. Solo "A medida" los lleva."""
    if permiso not in PERMISOS or permiso == MEDIDA and not (isinstance(medida, list) and all(isinstance(m, str) and m in INTERRUPTORES for m in medida)):
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    return [i for i in INTERRUPTORES if i in medida] if permiso == MEDIDA else []


class Bitacora:
    """Quien hizo que, en un archivo con una linea por accion. Se conservan las ultimas MAX_LINEAS."""

    def __init__(self, ruta):
        self._ruta, self._lock = ruta, threading.Lock()
        self._lineas = None

    def _leer(self):
        try:
            with open(self._ruta, encoding="utf-8", errors="replace") as f:
                return [x for x in f.read().split("\n") if x]       # splitlines corta tambien en letras raras: un dato con una esconderia su linea
        except OSError:
            return []

    def _a_medias(self):
        try:
            with open(self._ruta, "rb") as f:
                f.seek(-1, os.SEEK_END)
                return f.read(1) != b"\n"
        except OSError:                       # no existe o esta vacio
            return False

    def anotar(self, id_pc, pc, tipo, datos=None, bien=True):
        if tipo not in FRASES:
            return
        campo = FRASES[tipo][1]
        dato = (datos or {}).get(campo) if campo else None
        dato = _legible(dato) if isinstance(dato, (str, int)) else ""
        linea = json.dumps({"hora": int(time.time()), "id": id_pc, "pc": pc, "tipo": tipo, "bien": bool(bien), "dato": dato}, ensure_ascii=False)
        with self._lock:
            if self._lineas is None:
                self._lineas = len(self._leer())
                if self._a_medias():          # se fue la luz al escribir: sin este salto se perderia tambien la que sigue
                    linea = "\n" + linea
            if self._lineas >= MAX_LINEAS * 2:
                tmp = self._ruta + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write("\n".join(self._leer()[-MAX_LINEAS:]) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self._ruta)
                self._lineas = MAX_LINEAS
            with open(self._ruta, "a", encoding="utf-8") as f:
                f.write(linea + "\n")
            self._lineas += 1

    def ultimas(self, cuantas=200, de=None):
        """Las mas nuevas primero, con su frase. `de`: solo las de la PC con ese id."""
        with self._lock:
            lineas = self._leer()
        salida = []
        for linea in reversed(lineas):
            if len(salida) >= cuantas:
                break
            try:
                e = json.loads(linea)
                if de is not None and e["id"] != de:
                    continue
                segun = FRASES_SEGUN.get(e.get("dato")) if e["tipo"] in ("servicio", "energia") else None
                salida.append({**e, "frase": segun or FRASES[e["tipo"]][0], "dato": "" if segun else e.get("dato", "")})
            except (ValueError, KeyError, TypeError):      # una linea a medias (se fue la luz) no tapa las demas
                continue
        return salida

    def personas(self):
        """[{"id", "nombre"}] de todas las PCs que salen en la lista, la ultima que hizo algo primero."""
        vistas = {}
        for e in self.ultimas(MAX_LINEAS * 2):
            if isinstance(e.get("id"), str):
                vistas.setdefault(e["id"], str(e.get("pc") or ""))
        return [{"id": i, "nombre": n} for i, n in vistas.items()]
