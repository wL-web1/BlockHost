"""Backend de mentira: la interfaz de verdad (archivos y CSP de servidor.py) con respuestas inventadas en /api/*.

    python app/pruebas/falso/panel.py [--modo windows|local|remoto|agente|entrada] [--servidor prendido] [--vacio] [puerto]

En las pruebas:

    with Panel(modo="windows", servidor="apagado") as p:
        p.fallar("/api/respaldos", 500, "No hay disco")     # esa ruta responde ese error
        ...abrir p.url...
        p.enviadas("/api/accion")                            # lo que mando la interfaz

Todo es fijo (nombres, IPs y horas) para que dos capturas de lo mismo salgan iguales.
"""
import argparse, atexit, base64, hashlib, json, os, shutil, struct, sys, tempfile, threading, zlib
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qsl

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "minipc")))
import gustos
import permisos
from fluidez import veredicto


def _importar_programa():
    """La app calcula su carpeta de datos al importarse: se le da una temporal, nunca la de la persona."""
    tmp = tempfile.mkdtemp(prefix="blockhost-falso-")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    antes = {k: os.environ.get(k) for k in ("LOCALAPPDATA", "XDG_CONFIG_HOME")}
    os.environ.update({k: tmp for k in antes})
    try:
        from pruebas.programa import S as programa
    finally:
        for k, v in antes.items():
            if v is None:
                os.environ.pop(k)
            else:
                os.environ[k] = v
    return programa


S = _importar_programa()

AHORA = 1768523400          # jueves 15 de enero de 2026, 18:30 en Mexico: el "hoy" de todas las pruebas
MIN, HORA, DIA = 60, 3600, 86400
MODOS = ("windows", "local", "remoto", "agente", "entrada")      # entrada = todavia no se abrio ningun servidor
SERVIDOR = ("prendido", "apagado", "caido", "durmiendo", "sin crear", "creando")
MC = "1.21.4"
# no todos los programas tienen todas las versiones: la primera es la recomendada
_TODAS = [MC, "1.21.3", "1.21.1", "1.20.6", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.12.2", "1.8.9"]
MC_VIEJA = "1.20.4"          # la que dice tener al cambiar de version
VERSIONES = {"vanilla": _TODAS, "paper": _TODAS, "purpur": _TODAS[:9], "fabric": _TODAS[:10], "quilt": _TODAS[:8], "forge": _TODAS[5:], "neoforge": _TODAS[:5]}
AGENTES = {"a1b2": "PC-SALA", "dormida": "PC-CUARTO", "huella": "PC-RARA"}
# rutas que contestan aunque no haya un servidor abierto
SIN_SESION = ("/api/ping", "/api/sesion", "/api/actualizacion", "/api/proyecto", "/api/registro", "/api/login", "/api/logout", "/api/buscar",
              "/api/prender", "/api/pendientes", "/api/cabeza", "/api/imagen", "/api/abrir_descargas", "/api/abrir_guia", "/api/abrir_privada", "/api/reporte", "/api/color_ventana")
ACCIONES = {*S.ACCIONES_VARIOS, "servicio", "whitelist", "rol", "modo_jugador", "rcon", "mensaje", "expulsar", "teleport", "respaldo_ahora", "borrar_respaldo",
            "copiar_respaldo", "restaurar", "opciones_respaldos", "lugares_respaldos", "opciones_windows", "firewall_windows", "despertador", "seguir_despierto", "horarios", "puerto_bedrock", "abrir_guia_consolas", "aceptar_eula", "energia", "matar", "prioridad",
            "regla", "arreglar", "password", "nombre_mensajes", "ajustes_vivo", "lista_mundo", "mundo_renombrar", "mundo_borrar", "mundo_duplicar", "mundo_a_esta_pc", "mundo_recuperar", "mundo_traer", "datapack_agregar", "datapack_estado", "datapack_quitar", "preparar_mundo", "archivo_guardar", "archivo_deshacer",
            "mod_borrar", "mods_actualizar", "reparar_java", "tunel_instalar", "pendientes_aplicar", "pendientes_quitar", "instalar_servidor", "cambiar_version", "abrir_pagina_blockhost", "reiniciar_actualizacion", "actualizar_solo", "descargar_actualizacion", "paso", "abrir_tunel",
            "afuera_permiso", "nombre_fijo", "abrir_nombre_fijo", "boton", "botones_guardar", "mods_jugador", "avisos_guardar", "avisos_probar",
            *S.CON_REINICIO}


def _png(fondo, frente):
    """Dibujo de 8x8 (dos colores) para las caras y los iconos, sin pedir nada a internet."""
    dibujo = ("11111111", "11111111", "10000001", "00000000", "01100110", "00000000", "00011000", "00000000")
    filas = b"".join(b"\0" + b"".join(bytes(frente if c == "1" else fondo) for c in fila) for fila in dibujo)

    def trozo(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))
    crudo = b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">2I5B", 8, 8, 8, 2, 0, 0, 0)) + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b"")
    return base64.b64encode(crudo).decode()


CARA = "data:image/png;base64," + _png((214, 164, 124), (74, 48, 30))
ICONO_MOD = "data:image/png;base64," + _png((62, 132, 92), (222, 240, 226))
ICONO_SERVIDOR = _png((72, 140, 200), (230, 240, 250))


# ---------------------------------------------------------------- datos fijos
def _jugadores():
    def fila(nombre, horas, muertes, mobs, pvp, bloques, km, ultima):
        return {"nombre": nombre, "uuid": "0", "horas_jugadas": horas, "muertes": muertes, "mobs_matados": mobs, "jugadores_matados": pvp,
                "bloques_minados": bloques, "km_caminados": km, "ultima_vez": ultima}
    return {
        "conectados": [
            {"nombre": "Alex_MX", "bedrock": False, "pos": [128, 71, -342], "dimension": "Mundo normal", "vida": 18.0, "comida": 14.0, "nivel": 27.0, "modo": "survival"},
            {"nombre": "SofiaCraft", "bedrock": False, "pos": [-1204, 34, 889], "dimension": "Nether", "vida": 7.5, "comida": 20.0, "nivel": 4.0, "modo": "survival"},
            {"nombre": ".Mateo2011", "bedrock": True, "pos": [12, 64, 30], "dimension": "Mundo normal", "vida": 20.0, "comida": 9.0, "nivel": 0.0, "modo": "creativo"}],
        "estadisticas": [fila("Alex_MX", 212.4, 31, 4820, 2, 98412, 641.7, "2026-01-15T18:29"), fila("SofiaCraft", 148.0, 54, 3011, 5, 60233, 402.1, "2026-01-15T18:29"),
                         fila(".Mateo2011", 36.5, 77, 640, 0, 12890, 98.3, "2026-01-15T18:20"), fila("Diego_Builds", 9.2, 3, 71, 0, 4102, 21.0, "2026-01-02T21:05"),
                         fila("NombreMuyLargo16", 0.4, 1, 0, 0, 12, 0.6, None)],
        "lista_blanca": ["Alex_MX", "SofiaCraft", ".Mateo2011", "Diego_Builds", "NombreMuyLargo16"],
        "operadores": ["Alex_MX"], "baneados": [{"nombre": "Griefer99", "razon": "Rompió la casa de Sofía"}],
        "actividad_hoy": [{"hora": "16:02:11", "nombre": "Alex_MX", "evento": "entro"}, {"hora": "16:40:53", "nombre": "Diego_Builds", "evento": "entro"},
                          {"hora": "17:15:08", "nombre": "Diego_Builds", "evento": "salio"}, {"hora": "17:31:40", "nombre": "SofiaCraft", "evento": "entro"}]}


def _mods():
    """(activos, desactivados)"""
    def mod(id_, nombre, version, kb, descripcion, **extra):
        return {"archivo": f"{id_}-{version}.jar", "kb": kb, "id": id_, "nombre": nombre, "version": version, "descripcion": descripcion, "autores": "",
                "entorno": "*", "provee": [], "depende": [], "lo_usan": [], "falta": [], **extra}
    return ([mod("fabric-api", "Fabric API", "0.114.0", 2310, "Core API module providing key hooks and intercompatibility features.", lo_usan=["Lithium", "Chunky"]),
             mod("lithium", "Lithium", "0.14.3", 702, "No-compromises game logic optimization mod.", depende=["fabric-api"]),
             mod("chunky", "Chunky", "1.4.23", 318, "Pre-generates chunks, quickly and efficiently.", depende=["fabric-api"]),
             mod("travelersbackpack", "Traveler's Backpack", "10.1.6", 1890, "Unique upgradeable backpacks.", depende=["cardinal-components"], falta=["cardinal-components"]),
             mod("minimapa", "Minimapa de prueba", "2.0", 96, "Un minimapa que solo sirve en el juego.", entorno="client")],
            [mod("spark", "spark", "1.10.121", 2650, "A performance profiler for Minecraft clients, servers and proxies.")])


def _plugins():
    def plugin(id_, version, kb, descripcion, **extra):
        return {"archivo": f"{id_}-{version}.jar", "kb": kb, "id": id_, "nombre": id_, "version": version, "descripcion": descripcion, "autores": "",
                "entorno": "*", "provee": [], "depende": [], "lo_usan": [], "falta": [], **extra}
    return ([plugin("LuckPerms", "5.4.150", 1474, "A permissions plugin"), plugin("Vault", "1.7.3", 281, "Economy and permissions API", lo_usan=["Tienda"]),
             plugin("Tienda", "2.1", 96, "Tiendas con cofres", depende=["Vault"])], [plugin("Chunky", "1.4.10", 318, "Pre-generates chunks")])


ARCHIVOS = {"server.properties": "#Minecraft server properties\nmotd=Los primos\nrcon.password=•••1•••\nserver-port=25565\nview-distance=10\n", "whitelist.json": "[]\n",
            "config/lithium.properties": "# Lithium\nmixin.ai=true\n", "config/voicechat/voicechat-server.properties": "port=24454\nmax_voice_distance=48.0\n"}


def _datapacks():
    return [{"archivo": n + ".zip", "nombre": n, "activo": activo, "kb": kb, "descripcion": texto, "roto": False, "otra_version": otra} for n, activo, kb, texto, otra in (
        ("graves-3.0", True, 84, "Tus cosas quedan en una tumba al morir", False), ("nuevas_recetas", False, 12, "Más recetas para bloques decorativos", False), ("dungeons-antiguo", True, 2300, "", True))]


def _mundos():
    def mundo(nombre, mb, jugado, **extra):
        return {"nombre": nombre, "activo": False, "mb": mb, "version": MC, "tipo": "normal", "modo": "survival", "dificultad": "normal",
                "jugado": jugado, "creado": AHORA - 90 * DIA, "copia": False, "valido": True, **extra}
    return [mundo("world", 1843.2, AHORA - 5 * MIN, activo=True), mundo("creativo-plano", 96.4, AHORA - 12 * DIA, tipo="plano", modo="creativo"),
            mundo("world-antes-de-restaurar-20251220", 1702.8, AHORA - 26 * DIA, copia=True)]


AJUSTES = {"motd": "Servidor de los primos", "difficulty": "normal", "gamemode": "survival", "force-gamemode": "false", "pvp": "true", "hardcore": "false",
           "allow-flight": "false", "allow-nether": "true", "spawn-monsters": "true", "spawn-animals": "true", "spawn-npcs": "true",
           "enable-command-block": "false", "max-players": "10", "spawn-protection": "16", "view-distance": "10", "simulation-distance": "8",
           "player-idle-timeout": "0", "resource-pack": "https://cdn.modrinth.com/data/abc123/versions/x/Faithful-32x.zip",
           "resource-pack-sha1": "0123456789abcdef0123456789abcdef01234567", "require-resource-pack": "false"}


def _respaldos():
    return [{"archivo": f"novamc-2026-01-{d:02d}_0400.tar.gz", "mb": mb, "fecha": AHORA - (15 - d) * DIA - 14 * HORA - 30 * MIN}
            for d, mb in ((15, 912.4), (14, 908.1), (13, 899.7), (12, 871.0), (10, 850.3))]


def _lugares(respaldos):
    guardar = {"ultimos": 7, "semanas": 4, "meses": 3}
    solo_ahi = {"archivo": "novamc-2025-12-28_0400.tar.gz", "mb": 801.2, "fecha": AHORA - 18 * DIA}
    return [{"id": "aaaaaaa1", "ruta": "C:\\Users\\walter\\Google Drive", "tipo": "nube", "nombre": "Google Drive", "guardar": guardar, "fuera": True, "conectado": True, "libre_gb": 11.4,
             "copias": [*respaldos[:3], solo_ahi], "estado": {"hora": AHORA, "bien": True, "error": "", "copiado": AHORA}},
            {"id": "aaaaaaa2", "ruta": "E:\\", "tipo": "usb", "nombre": "E:", "guardar": {"ultimos": 3, "semanas": 0, "meses": 0}, "fuera": True, "conectado": False, "copias": [],
             "estado": {"hora": AHORA, "bien": False, "error": "No encontré la USB E:. Conéctalo o quítalo de la lista.", "copiado": AHORA - DIA}}]


def _procesos():
    def p(pid, nombre, usuario, cpu, ram, cmd, **extra):
        return {"pid": pid, "ppid": 1, "nombre": nombre, "usuario": usuario, "estado": "S", "estado_txt": "durmiendo", "cpu_pct": cpu, "cpu_tiempo_s": 3120.5,
                "ram_mb": ram, "ram_pct": round(ram / 78.2, 2), "pss_mb": max(0, ram - 1.5), "swap_mb": 0, "virtual_mb": ram * 3, "hilos": 4, "nice": 0,
                "lectura_kbs": 0.0, "escritura_kbs": 12.5, "archivos_abiertos": 42, "activo_s": 3 * DIA, "kernel": False, "cmd": cmd, "hijos": 0, **extra}
    sin_permiso = {"pss_mb": None, "lectura_kbs": None, "escritura_kbs": None, "archivos_abiertos": None}
    return [p(1201, "java", "walter", 22.4, 2610.0, "/usr/bin/java -Xms1024M -Xmx3072M -jar fabric-server-launch.jar nogui", estado="R", estado_txt="ejecutando", hilos=61),
            p(988, "playitd", "walter", 0.6, 24.3, "/opt/playit/playitd --secret-path /etc/playit/playit.toml"),
            p(1, "systemd", "root", 0.1, 12.8, "/sbin/init splash", **sin_permiso),
            p(740, "sshd", "root", 0.0, 8.1, "sshd: /usr/sbin/sshd -D [listener] 0 of 10-100 startups", **sin_permiso),
            {**p(17, "kworker/0:1", "root", 0.0, 0, "[kworker/0:1]", **sin_permiso), "kernel": True}]


REGISTRO_MAL = """[18:20:11] [main/ERROR]: Incompatible mods found!
Mod 'Chunky' (chunky) 1.4.23 requires any version of 'Cardinal Components' (cardinal-components), which is missing!"""
REGISTRO_BIEN = "[18:20:12] [Server thread/INFO]: Disconnecting Griefer99 (/192.168.1.80:51234): You are not white-listed on this server!"

SEGURIDAD = [
    {"id": "firewall", "ok": True, "titulo": "Puertos cerrados a desconocidos", "detalle": "El cortafuegos de Linux bloquea todo lo que no hace falta."},
    {"id": "ssh_lan", "ok": False, "titulo": "Entrada a distancia solo desde tu casa", "detalle": "Alguien de fuera podría intentar entrar a la PC del servidor.", "arreglo": "ssh_lan"},
    {"id": "claves", "ok": True, "titulo": "Tus contraseñas, lejos de los mods", "detalle": "Los mods no pueden leer las contraseñas de tu nube ni de tus avisos."},
    {"id": "whitelist", "ok": True, "titulo": "Lista blanca", "detalle": "Solo entran los jugadores de la lista.", "arreglo": "whitelist"},
    {"id": "respaldo_usb", "ok": False, "titulo": "Respaldos en otro disco",
     "detalle": "Los respaldos están solo en este disco. Si se daña, se pierden. Agrega otro lugar en Respaldos.", "arreglo": "respaldo_usb"},
    {"id": "ssh_pw", "ok": None, "titulo": "Contraseña de la PC del servidor", "detalle": "Usa una larga que no uses en otro sitio. Puedes cambiarla abajo."}]

SEGURIDAD_WINDOWS = [
    {"id": "whitelist", "ok": True, "titulo": "Lista blanca", "detalle": "Solo entran los jugadores de la lista.", "arreglo": "whitelist"},
    {"id": "online_mode", "ok": True, "titulo": "Cuentas oficiales", "detalle": "Solo entran cuentas compradas de Minecraft.", "arreglo": "online_mode"},
    {"id": "firewall", "ok": False, "titulo": "Firewall de Windows", "detalle": "Está apagado y no bloquea a nadie.", "bien": "Bloquea a los desconocidos.", "arreglo": "firewall_prender"},
    {"id": "encierro", "ok": True, "titulo": "Tus archivos, lejos de los mods", "detalle": "Minecraft y sus mods no pueden leer tus archivos ni las llaves de BlockDeck."},
    {"id": "respaldos", "ok": False, "titulo": "Respaldos recientes", "detalle": "El último es de hace 6 días.", "arreglo": "respaldos"},
    {"id": "otras_pcs", "ok": None, "titulo": "Otras PCs con todos los permisos", "detalle": "Pueden hacer todo: PC-DE-JUAN.", "arreglo": "otras_pcs"}]

REGLAS = {"keep_inventory": ("keepInventory", "false", "bool"), "mob_griefing": ("mobGriefing", "true", "bool"),
          "advance_time": ("doDaylightCycle", "true", "bool"), "advance_weather": ("doWeatherCycle", "true", "bool"),
          "spawn_mobs": ("doMobSpawning", "true", "bool"), "fire_damage": ("fireDamage", "true", "bool"), "fall_damage": ("fallDamage", "true", "bool"),
          "players_sleeping_percentage": ("playersSleepingPercentage", "50", "int")}

PASOS_INSTALAR = ["Revisar la PC", "Descargar Java", "Descargar el servidor", "Configurar el servidor", "Instalar mods", "Dejarlo listo para prender",
                  "Prenderlo y crear el mundo", "Listo"]
MEMORIA = {"ok": True, "total_mb": 7821, "swap_mb": 2048, "otros_mb": 300, "xmx_mb": 3072, "xms_mb": 1024, "recomendado_mb": 4096, "maximo_mb": 6200, "hay_copia": False}


def _de_tienda(slug, titulo, autor, descargas, descripcion, **extra):
    return {"slug": slug, "id": slug[:6], "titulo": titulo, "autor": autor, "descargas": descargas, "descripcion": descripcion,
            "icono": f"https://cdn.modrinth.com/data/{slug}/icon.png", "cliente": "optional", "servidor": "required", "instalado": False, **extra}


# ---------------------------------------------------------------- el panel
class _Servidor(ThreadingHTTPServer):
    request_queue_size = 64      # con la cola normal (5) y la PC muy ocupada, Windows rechaza conexiones del navegador


class Panel:
    """Un BlockDeck de mentira con su estado en memoria. Se usa con `with` o con cerrar()."""
    ahora = AHORA

    def __init__(self, modo="windows", servidor="prendido", registro=None, problemas=None, libre="", instalable=False, vacio=False, guardados=(), linux=None, actualizacion=None, pendientes=(), puerto=0, otra_red=False, permiso="dueno", pide=False, vencida=False, privada=False, fluidez="bien", sin_internet=False, paso="cerrado", pin=None, quieren=(), afuera="si", fijo=None, casa_antes="", tipo="fabric", novedades=(), con_modpack=False, varios=False, trabajo=None, bedrock=None, botones=(), discord=False, guia=False, preparar=None, fabric_viejo=False, dormir_en=None, medida=(), en_espera=()):
        self.fabric_viejo = fabric_viejo
        self.preparar = {"tamano": "mediano", "mundo": "world", "pedido": "correr", "estado": "avanza", "pct": 34.6, "falta_s": 2160, "motivo": "", **preparar} if preparar else None
        if modo not in MODOS or servidor not in SERVIDOR:
            raise ValueError(f"modo {MODOS} y servidor {SERVIDOR}")
        self.modo = None if modo == "entrada" else modo
        self.linux = modo == "local" if linux is None else linux      # sistema de ESTA PC (no el de la PC del servidor)
        self.fluidez, self.sin_internet, self.paso, self.libre, self.entrada = fluidez, sin_internet, paso, libre, "25565"
        self.otra_red, self.permiso, self.medida = otra_red, permiso, list(medida)
        self.con_modpack = con_modpack
        # los servidores de esa PC; con varios=True hay dos y el abierto es el primero
        self.servidores = [{"id": "principal", "nombre": "" if vacio else "Los primos", "instalado": servidor not in ("sin crear", "creando"), "prendido": servidor == "prendido", "puerto": 25565, "pendientes": 0}]
        if varios:
            self.servidores.append({"id": "creativo", "nombre": "Creativo", "instalado": True, "prendido": True, "puerto": 25566, "pendientes": 1})
        self.abierto = "principal"
        self.botones = [{"id": f"0000000{i}", "confirmar": False, "ayudante": False, **b} for i, b in enumerate(botones)]
        self.discord, self.avisa, self.avisa_pc = discord, ["prendio", "cayo", "entro"], []
        self.trabajo = trabajo                 # lo que contesta /api/avance: {"pasos": [...], "paso": 2, "pct": 43}
        self.pausa = None                      # un threading.Event: las acciones no contestan hasta que se suelte
        self.tipo, self.novedades = tipo, [dict(n) for n in novedades]
        self.bitacora = [] if vacio else [
            {"hora": AHORA - 300, "id": "b2", "pc": "PC-DE-JUAN", "tipo": "whitelist", "bien": True, "dato": "Beto_99", "frase": "Cambió la lista blanca"},
            {"hora": AHORA - 7200, "id": "local", "pc": "PC-SALA", "tipo": "respaldo_ahora", "bien": True, "dato": "", "frase": "Hizo un respaldo"},
            {"hora": AHORA - 9000, "id": "b2", "pc": "PC-DE-JUAN", "tipo": "pc_nueva", "bien": True, "dato": "Ayudante", "frase": "Entró una PC nueva"}]
        self.reloj, self.sin_reloj, self.inicio_apagado, self.pedidos_x = {"x": None, "inicio": False, "apagado_en_windows": False}, False, False, []          # segundo_plano.py
        self.encierro = "si"          # como quedo Minecraft (S.ENCIERRO)
        self.arreglados, self.el_pin, self.bloqueada = set(), pin, pin is not None
        self.agente = "a1b2" if modo == "agente" else None
        self.servidor, self.vacio, self.actualizacion, self.guia = servidor, vacio, actualizacion, guia
        self.guardados = tuple(guardados) or (("a1b2",) if modo == "agente" else ())     # "a1b2", "dormida", "huella" o "ip"
        self.errores, self.llamadas, self._cerrojo = {}, [], threading.Lock()
        self.jugadores = {k: [] for k in _jugadores()} if vacio else _jugadores()
        self.lista_activa = not vacio
        self.router_mudo = self.por_cerrar = False          # el router no contesta al cerrar la entrada
        self.casa, self.fijo = "203.0.113.9", fijo          # la direccion de internet de la casa, y el nombre fijo
        self.afuera_si, self.afuera = False, afuera          # el permiso, y lo que diria el servicio: "si", "no" o "duda"
        self.corregidos = {}                  # que mods necesitan los amigos, segun el dueno
        self.en_espera = [dict(x) for x in en_espera]          # a quien se dejo entrar con el servidor apagado
        self.quieren = list(quieren)            # nombres que quisieron entrar sin estar en la lista blanca
        self.registro, self.problemas = registro, problemas          # para que el diagnostico diga otra cosa
        self.mods, self.apagados = ([], []) if vacio or tipo == "vanilla" else _plugins() if tipo == "paper" else _mods()
        self.mundos = [] if vacio else _mundos()
        self.borrados = [] if vacio else [{"id": f"{AHORA - DIA}-aventura", "nombre": "aventura", "borrado": AHORA - DIA, "hasta": AHORA + 6 * DIA, "mb": 412.7}]
        self.archivos, self.copias = dict(ARCHIVOS), {}
        self.datapacks = {} if vacio else {"world": _datapacks()}
        self.ajustes = {k: "" if k.startswith("resource") and vacio else v for k, v in AJUSTES.items()}
        self.respaldos = [] if vacio else _respaldos()
        self.pendientes = [dict(p) for p in pendientes]
        self.proyecto = {"nombre": "Mi servidor", "direcciones": []} if vacio else {"nombre": "Los primos", "direcciones": [
            {"para": "Java por internet", "direccion": "los-primos.gl.joinmc.link", "puerto": "", "nota": "La que se comparte"},
            {"para": "Java (en casa)", "direccion": "192.168.1.50", "puerto": "25565", "nota": "Solo conectado a la misma red"}]}
        if casa_antes:          # BlockDeck abrio la entrada y despues la compania de internet cambio la direccion
            self.proyecto["direcciones"].append({"para": "Java (por internet)", "direccion": casa_antes, "puerto": "25565", "nota": "Entrada abierta en tu router"})
        self.sugeridas = [{"para": "Java (en casa)", "direccion": "192.168.1.50", "puerto": "25565", "nota": "Solo conectado a la misma red"}]
        self.opciones = {"inicio": True, "sin_sesion": False, "encerrado": True, "no_dormir": True, "nunca_dormir": False, "respaldo_diario": not vacio, "hora_respaldo": "04:00"}
        self.ultimo_horario = None if vacio else {"que": "reinicio", "hora": AHORA - 48600, "como": "tarde" if modo == "remoto" else "hecho"}
        self.horarios = {"reinicio": {"activo": not vacio, "hora": "05:00"}, "prender": {"activo": False, "hora": "16:00"}, "apagar": {"activo": False, "hora": "23:00"},
                         "mensajes": [] if vacio else [{"id": "0000000a", "hora": "18:00", "texto": "Hoy a las 8 hay evento en la arena"}], "emisor": "Servidor"}
        self.bedrock = {"puesto": False, "floodgate": False, "puerto": 19132, "archivo": "config/Geyser-Fabric/config.yml", "version": "1.21.11", "mods": tipo not in ("paper", "vanilla"), "abierto": False, "puede": True,
                        "motivo": "", "sin_revisar": False, "novedad": False, "casa": "192.168.1.50", "windows": modo == "windows"}
        self.tunel, self.tunel_contesta = {"puesto": False, "prendido": False, "unido": False, "instalable": instalable}, True
        if tipo == "vanilla":
            self.bedrock.update(puede=False, motivo="Vanilla no deja instalar lo que hace falta. Crea otro servidor con plugins o con mods.")
        self.bedrock.update(bedrock or {})
        self.opciones_respaldos = {"guardar": {"ultimos": 7, "semanas": 4, "meses": 3}, "conservar": 7, "carpeta": "" if vacio else "E:\\", "lugares": [
            {"ruta": "C:\\Users\\walter\\OneDrive", "tipo": "nube", "nombre": "OneDrive"}, {"ruta": "E:\\", "tipo": "usb", "nombre": "E:"}, {"ruta": "F:\\", "tipo": "disco", "nombre": "F:"}]}
        self.lugares, self.fijados = [] if vacio else _lugares(self.respaldos), [] if vacio else ["novamc-2026-01-12_0400.tar.gz"]
        self.avisos_respaldos = [] if vacio else [{"nivel": "AVISO", "titulo": "No se pudo copiar en la USB E:", "texto": self.lugares[1]["estado"]["error"], "lugar": self.lugares[1]["id"]}]
        self.dormir = {"instalado": not vacio, "activo": servidor == "durmiendo" or dormir_en is not None, "minutos": 10, "faltan_s": dormir_en}
        self.pcs = [] if vacio else [{"id": "local", "nombre": "PC-SALA", "desde": AHORA - 40 * DIA, "visto": AHORA - 20, "permiso": "dueno"},
                                     {"id": "b2", "nombre": "PC-DE-JUAN", "desde": AHORA - 12 * DIA, "visto": AHORA - 5 * HORA, "permiso": "ayudante"}]
        if vencida:
            self.pcs[1].update(vence=AHORA - DIA, vencida=True)
        self.codigo, self.fin, self.oferta = None, "", {"permiso": "ayudante", "puede": [], "dura": 604800}
        self.volviendo = False          # se cayo y el sistema lo esta prendiendo otra vez
        self.privada = {"activa": privada, "instalado": privada, "conectado": False, "otras": 0}
        self.piden, self.espera = [{"id": "p1", "nombre": "PC-DE-ANA", "ya": False, "desde": "192.168.1.77", **self.oferta}] if pide else [], False
        self.http = _Servidor(("127.0.0.1", puerto), _Manejador)
        self.http.panel = self
        self.puerto = self.http.server_address[1]
        self.url = f"http://127.0.0.1:{self.puerto}/#t={S.TOKEN}"
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": .05}, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cerrar()

    def cerrar(self):
        self.http.shutdown()
        self.http.server_close()

    def fallar(self, ruta, codigo=500, texto="Algo salió mal"):
        """Desde ahora esa ruta responde este error."""
        self.errores[ruta] = (codigo, texto)

    def sanar(self, ruta):
        """Esa ruta vuelve a contestar bien."""
        self.errores.pop(ruta)

    def enviadas(self, ruta):
        """Los cuerpos que la interfaz mando a esa ruta, en orden."""
        with self._cerrojo:
            return [c for _, r, c in self.llamadas if r == ruta]

    def responder(self, metodo, ruta, d):
        with self._cerrojo:
            self.llamadas.append((metodo, ruta, d))
            if ruta in self.errores:
                codigo, texto = self.errores[ruta]
                return codigo, {"error": texto}
            if self.modo is None and not self.bloqueada and ruta not in {*SIN_SESION, *S.RUTAS_SIN_PIN} and not ruta.startswith("/api/agente/"):
                return 401, {"error": "sin_sesion"}
            if self.bloqueada and ruta not in S.RUTAS_SIN_PIN:
                return 423, {"error": "sin_pin"}
            if self.agente and not self._alcanza(ruta, d):
                return 403, {"ok": False, "error": "Tu PC no tiene permiso para esto.", "sin_permiso": True}
            hacer = RUTAS.get((metodo, ruta))
            if not hacer:
                return 404, {"error": "no encontrado"}
            r = hacer(self, d)
            return r if isinstance(r, tuple) else (200, r)

    def _alcanza(self, ruta, d):
        """Como la PC del servidor de verdad: lo que contesta esta PC pasa, y lo demas segun el permiso."""
        tipo = (d or {}).get("tipo") if ruta == "/api/accion" else None
        return ruta in S.RUTAS_LOCALES or tipo in S.ACCIONES_LOCALES or (permisos.puede(self.permiso, ruta, tipo, self.medida)
            and (self.permiso == permisos.DUENO or not permisos.es_del_dueno(tipo, d or {})))

    # ---- quien esta conectado
    @property
    def en_windows(self):
        """El servidor de Minecraft corre en Windows (aqui o en la PC con codigo)."""
        return self.modo in ("windows", "agente")

    def sesion(self, d):
        ip = "ip" in self.guardados or self.modo == "remoto"
        ag = {"id": self.agente, "nombre": AGENTES[self.agente], "modo_real": "windows", "permiso": self.permiso, "medida": self.medida, "protocolo_ok": True} if self.agente else None
        return {"conectado": self.modo is not None, "modo": self.modo, "puede_local": self.linux, "puede_windows": not self.linux, "guia": self.guia,
                "host": "192.168.1.60" if ip else "", "usuario": "walter" if ip else "", "usuario_local": "walter", "nombre_mensajes": "Servidor",
                "macs": [], "sistema": "linux" if self.linux else "windows", "protocolo": S.PROTOCOLO, "version": "1.3.0", "junto_al_reloj": not self.linux and not self.sin_reloj,
                "ultimo_modo": self.modo if self.modo in ("windows", "local") else "remoto", "agente": ag, "ultimo_agente": None,
                "agente_local": {"activo": False}, "agentes": [{"id": i, "nombre": AGENTES[i]} for i in self.guardados if i in AGENTES]}

    def login(self, d):
        modo = d.get("modo") or "remoto"
        if modo == "agente":
            if d.get("id") == "dormida":
                return {"error": "La PC del servidor está apagada o en otra red.", "dormida": True, "puede_prender": True}
            if d.get("id") == "huella":
                return {"error": "Peligro: la PC del servidor no es la misma de antes. Podría ser otra haciéndose pasar por ella, y no me conecté.", "huella": True}
            if self.espera:
                return 401, {"error": "sin_acceso", "motivo": "espera"}
            self.agente = d.get("id")
        elif modo != "windows" and d.get("pw") != "bien":       # la contrasena buena de las pruebas
            return 401, {"error": "Usuario o contraseña incorrectos."}
        self.modo = modo
        return {"ok": True, "sincronizados": []}

    def logout(self, d):
        self.modo = self.agente = None
        return {"ok": True}

    def emparejar(self, d):
        if d.get("codigo") == "000000":
            return {"error": "El código no es correcto. Revisa los números."}
        self.espera = d.get("codigo") == "222222"            # falta que el dueno acepte
        if d.get("codigo") == "111111" and not d.get("id"):
            return {"elegir": [{"id": "a1b2", "nombre": "PC-SALA"}, {"id": "dormida", "nombre": "PC-CUARTO"}]}
        id_ag = d.get("id") or "a1b2"
        return {"ok": True, "id": id_ag, "nombre": AGENTES[id_ag]}

    def poner_permiso(self, d):
        self.pcs = [{**p, "permiso": d["permiso"], "puede": d.get("puede", [])} if p["id"] == d["id"] else p for p in self.pcs]
        return {"ok": True}

    def pausar_pc(self, d):
        self.pcs = [{**p, "pausada": d["pausada"]} if p["id"] == d["id"] else p for p in self.pcs]
        return {"ok": True}

    def ver_bitacora(self, d):
        de = (d or {}).get("de")
        personas = {x["id"]: {"id": x["id"], "nombre": x["pc"]} for x in reversed(self.bitacora)}
        return {"lineas": [x for x in self.bitacora if de in (None, x["id"])], "personas": list(personas.values()), "yo": "local"}

    def confiar_red(self, d):
        self.otra_red = False
        return {"ok": True}

    def dar_codigo(self, d):
        if self.otra_red:
            return 409, {"error": "Esta PC está en una red que no es la tuya, así que nadie más puede controlarla.", "otra_red": True}
        self.codigo = "482915"
        return {"ok": True, "codigo": self.codigo, "expira_s": 300, "nombre": "PC-SALA"}

    def poner_privada(self, d):
        self.privada = {**self.privada, **d}
        return {"ok": True, **self.privada}

    def invitar(self, d):
        r = self.dar_codigo(d)
        self.oferta = {"permiso": d["permiso"], "puede": d.get("puede", []), "dura": permisos.DURACIONES[d.get("dura", "siempre")]}
        self.fin = ""
        return r

    def pedir_entrar(self, nombre="PC-DE-ANA"):
        """Lo que pasa cuando la otra PC escribe bien el codigo."""
        self.codigo, self.fin = None, "usado"
        self.piden = [{"id": "p1", "nombre": nombre, "ya": False, "desde": "192.168.1.77", **self.oferta}]

    def aceptar(self, d):
        p, self.piden = self.piden[0], []
        if d["si"]:
            self.pcs = [*self.pcs, {"id": "c3", "nombre": p["nombre"], "desde": AHORA, "visto": AHORA, "permiso": p["permiso"], "puede": p["puede"], "vence": p["dura"] and AHORA + p["dura"]}]
        return {"ok": True, "nombre": p["nombre"]}

    def quitar_pc(self, d):
        self.pcs = [p for p in self.pcs if p["id"] != d.get("id")]
        return {"ok": True}

    def olvidar(self, d):
        self.guardados = tuple(i for i in self.guardados if i != d.get("id"))
        return {"ok": True}

    def buscar_agentes(self, d):
        return {"agentes": [{"id": i, "nombre": n, "ip": "192.168.1.50", "puerto": 25590, "version": "1.3.0", "codigo_abierto": False,
                             "emparejado": i in self.guardados} for i, n in AGENTES.items()]}

    # ---- el servidor
    def estado(self, d):
        on = self.servidor == "prendido"
        nombres = [c["nombre"] for c in self.jugadores["conectados"]]
        mc = {"en_linea": True, "version": MC, "protocolo": 769, "motd": self.ajustes["motd"], "jugadores": len(nombres), "max_jugadores": 10,
              "nombres": nombres, "latencia_ms": 3.2} if on else {"en_linea": False, "error": "conexion rechazada"}

        def servicio(activo, **extra):
            return {"activo": activo, "estado": "active (running)" if activo else "inactive (dead)", "arranque_auto": True, "reinicios": 0,
                    "memoria_mb": 2610.0 if activo else 0, "activo_s": 26 * HORA + 12 * MIN if activo else None, "pid": 1201 if activo else None, **extra}
        caido = {"estado": "activating (auto-restart)" if self.volviendo else "failed (failed)", "reinicios": 4} if self.servidor == "caido" else {}
        r = {"fecha": "2026-01-15T18:30:00", "salud": "OK", "alertas": [],
             "sistema": {"hostname": "PC-SALA", "os": "Windows", "nucleos": 8, "carga": [0, 0, 0], "modo_arranque": ""}, "cpu": {"uso_pct": 23.0},
             "memoria": {"total_mb": 16021.0, "disponible_mb": 9310.0, "usada_mb": 6711.0, "usada_pct": 41.9, "cache_mb": 2100.0,
                         "swap_total_mb": 2048.0, "swap_usada_mb": 120.0, "swap_pct": 5.9},
             "temperatura": {"sensores": {}, "max_c": None}, "disco": {"total_gb": 511.0, "libre_gb": 187.3, "usado_pct": 63.3},
             "servicios": {"minecraft": servicio(on, **caido)}, "minecraft": {"carpeta": "C:/Users/walter/minecraft-server", "existe": True, "estado": mc, **self._quieren()},
             "respaldos": {"cantidad": len(self.respaldos), "ultimo": None, "dias_desde_ultimo": .6}}
        java = [{"pid": 1201, "es": "minecraft", "rss_mb": 2610.0, "xmx": "3072M", "xms": "1024M", "hilos": 61}] if on else []
        r["procesos"] = {"java": java, "sistema_rss_mb": 1420.0, "java_rss_mb": 2610.0, "top": [], "cantidad": 212}
        r["red"] = {"ips": ["192.168.1.70"], "puertos": {"Minecraft (25565)": on}}
        if self.en_windows:
            r["sistema"].update(cpu_modelo="Intel(R) Core(TM) i5-9400F", uptime_s=2 * DIA, uptime="2d 0h")
            return r
        r["sistema"] = {"hostname": "mini-pc", "os": "Linux Mint 22", "kernel": "6.8.0", "cpu_modelo": "Intel(R) N100", "nucleos": 4, "uptime_s": 9 * DIA,
                        "uptime": "9d 0h", "carga": [0.62, 0.48, 0.41], "modo_arranque": "multi-user.target"}
        r["temperatura"] = {"sensores": {"zona:0": 71.0}, "max_c": 71.0}
        r["servicios"].update(playit=servicio(True), viaproxy=servicio(False, arranque_auto=False))
        r["red"] = {"ips": ["192.168.1.60", "fe80::1"], "interfaces": {}, "puertos": {"25565/tcp (Java)": on, "19132/udp (Bedrock)": False, "22/tcp (SSH)": True}}
        r["minecraft"]["carpeta"] = "/home/walter/minecraft-server"
        return r

    def _quieren(self):
        """Sin nadie esperando contesta como un BlockDeck anterior: la pantalla de siempre no cambia."""
        faltan = [n for n in self.quieren if n not in self.jugadores["lista_blanca"] and n not in [x["nombre"] for x in self.en_espera]]
        return {"quieren": {"lista": [{"nombre": n, "hace_s": 40} for n in faltan[:20]], "total": len(faltan)}} if self.quieren else {}

    def ver_procesos(self, d):
        return {"fecha": "2026-01-15T18:30:00", "cpu_total_pct": 24.0, "nucleos": [31.0, 18.0, 27.0, 20.0], "carga": [0.62, 0.48, 0.41],
                "memoria": self.estado(d)["memoria"], "procesos": _procesos(), "total_hilos": 77}

    def ver_jugadores(self, d):
        j = {**self.jugadores, "fecha": "2026-01-15T18:30:00", "whitelist_activa": self.lista_activa, "en_espera": self.en_espera}
        if self.servidor != "prendido":
            return {**{k: v for k, v in j.items() if k != "conectados"}, "rcon_error": "El servidor está apagado."}
        return {**j, "en_linea": len(j["conectados"]), "maximo": 10, "rendimiento": {"tps": 19.8, "mspt": 21.4}, "hora_juego": "14:20", "dia_juego": 212,
                "dificultad": "normal", "semilla": "-4172144997902289642", "borde_mundo": 59999968.0}

    def roles(self, d):
        j = self.jugadores
        return {"ok": True, "admins": [{"nombre": n, "nivel": 4} for n in j["operadores"]], "lista_blanca": sorted(j["lista_blanca"]),
                "baneados": [{"nombre": b["nombre"], "motivo": b["razon"], "desde": "2026-01-03 20:11"} for b in j["baneados"]], "conocidos": []}

    def ver_mundos(self, d):
        return {"ok": True, "mundo_activo": next((m["nombre"] for m in self.mundos if m["activo"]), "world"), "mundos": self.mundos, "ajustes": self.ajustes,
                "semilla": "", "tipo": "minecraft:normal", "borrados": self.borrados, "mods": self.mods, "desactivados": self.apagados,
                "respaldos_mods": [] if self.vacio else ["mods-respaldo-20260110-2115", "mods-respaldo-20251228-1030"], "loader": "0.16.9" if self.tipo == "fabric" else None,
                "tipo_servidor": self.tipo, "usa": {"paper": "plugins", "vanilla": ""}.get(self.tipo, "mods"), "disco_libre_mb": 191795, "disco_total_mb": 523264, "version": MC}

    def ver_ajustes_todos(self, d):
        otros = {"accepts-transfers": "false", "broadcast-rcon-to-ops": "true", "level-name": "world", "max-tick-time": "60000", "online-mode": "true",
                 "rcon.password": "", "server-port": "25565", "text-filtering-config": ""}
        todos = {**self.ajustes, **otros}
        return {"ok": True, "ajustes": [{"clave": k, "valor": v, "fijo": k in ("level-name", "rcon.password", "server-port")} for k, v in sorted(todos.items())]}

    def ver_respaldos(self, d):
        return {"respaldos": self.respaldos, "ledger": False, "diario": {k: self.opciones[k] for k in ("respaldo_diario", "hora_respaldo")},
                "opciones": self.opciones_respaldos, "ultimo": {"hora": AHORA, "bien": True, "error": ""}, "lugares": self.lugares, "avisos": self.avisos_respaldos, "fijados": self.fijados}

    def diagnostico(self, d):
        if self.registro is not None or self.problemas:
            return {"servicio": {"activo": "failed", "sub": "failed", "resultado": "exit-code", "reinicios": 4}, "crash": "", "registro": self.registro or "",
                    "problemas": self.problemas or S.explicar_errores(self.registro)}
        registro = "" if self.vacio else {"prendido": REGISTRO_BIEN, "caido": REGISTRO_MAL, "apagado": REGISTRO_MAL}.get(self.servidor, "")
        on = self.servidor == "prendido"
        return {"servicio": {"activo": "active" if on else "inactive", "sub": "running" if on else "dead", "resultado": "success", "reinicios": 0},
                "problemas": S.explicar_errores(registro), "crash": "", "registro": registro}      # los textos son los de verdad

    def despertador(self, d):
        estado = {"prendido": "despierto", "durmiendo": "durmiendo"}.get(self.servidor, "apagado")
        return {**self.dormir, "ok": True, "estado": estado, "jugadores": len(self.jugadores["conectados"]) if estado == "despierto" else 0, "desde": AHORA - 95 * MIN, "faltan_s": self.dormir.get("faltan_s"), "seguir": True}

    def ver_windows(self, d):
        if not self.en_windows:
            return 400, {"error": "Solo en modo Windows"}
        return {"opciones": self.opciones, "firewall": {"abierto": not self.vacio, "puertos": [25565], "faltan": []}, "vigilante": True,
                "encierro": {"id": "encierro", "ok": S.ENCIERRO[self.encierro][0], "detalle": S.ENCIERRO[self.encierro][1]}, "inicio_apagado": self.inicio_apagado}

    def instalado(self, d):
        hay = self.servidor not in ("sin crear", "creando")
        creando = {"paso": 3, "total": 8, "pasos": PASOS_INSTALAR, "texto": "Descargando Paper 1.21.4 (48 MB)...", "tipo": "paper", "version": MC}
        return {"instalado": hay, "carpeta": hay, "servicio": hay, "instalando": self.servidor == "creando", "puede": True, "windows": self.en_windows,
                "progreso": creando if self.servidor == "creando" else None, "servidor": {"tipo": "fabric", "version": MC} if hay else None}

    def para_jugar(self, d):
        """con_modpack: el servidor se creo con uno. Si no, un mod que tambien pide el juego (los plugins no piden nada)."""
        pack = {"nombre": "Cobblemon Official", "version": "1.6.1", "slug": "cobblemon-fabric"} if self.con_modpack else None
        mods = [] if pack or self.tipo != "fabric" else [{"titulo": "Sophisticated Backpacks", "slug": "sophisticated-backpacks"}]
        lados = {"lithium": ("opcional", "modrinth"), "travelersbackpack": ("obligatorio", "modrinth"), "chunky": ("no", "modrinth")}
        lista = [] if pack or self.tipo != "fabric" else [{"id": m["id"], "nombre": m["nombre"], **dict(zip(("necesita", "segun"), lados.get(m["id"], ("no", "archivo"))))} for m in self.mods]
        if lista:
            lista[0].update(necesita="sin_comprobar", segun="")
        return {"tipo": self.tipo, "minecraft": MC, "modpack": pack, "mods": mods, "lista": [{**m, **({"necesita": self.corregidos[m["id"]], "segun": "dueno"} if self.corregidos.get(m["id"]) else {})} for m in lista]}

    def _a_mods_jugador(self, d):
        self.corregidos.update(d["cambios"])

    def gustos(self, d):
        """El tema se guarda en Descargas de esta PC: aqui solo se anota."""
        self.gustos_guardados = d.get("datos")
        return {"ok": True, "ruta": "C:\\Users\\walter\\Downloads\\Mi tema.blocktheme", "archivo": "Mi tema.blocktheme"}

    def revisar_tema(self, d):
        """La revision de verdad (gustos.py)."""
        try:
            gustos.revisar(d.get("datos"))
        except ValueError as e:
            return 400, {"error": str(e)}
        return {"ok": True}

    def paquete(self, d):
        """Uno de los mods no salio de Modrinth: se dice aparte."""
        return {"ok": True, "ruta": "C:\\Users\\walter\\Downloads\\Los primos.mrpack", "archivo": "Los primos.mrpack", "mods": 2, "aparte": ["Minimapa de prueba"]}

    def versiones(self, d):
        ids = VERSIONES[d["tipo"]]
        lista = [{"id": v, "snapshot": False, "recomendada": v == ids[0]} for v in ids]
        if d.get("snapshots"):
            lista.insert(0, {"id": "25w02a", "snapshot": True, "recomendada": False})
        return {"tipo": d.get("tipo"), "versiones": lista, "recomendada": ids[0], "snapshots": bool(d.get("snapshots")), "guardada": AHORA - 9 * DIA if self.sin_internet else None}

    def buscar_modpacks(self, d):
        return {"ok": True, "resultados": [] if d.get("texto") == "nada" else [
            _de_tienda("cobblemon-fabric", "Cobblemon Official", "Cobblemon", 7_200_000, "The official modpack of the Cobblemon mod."),
            _de_tienda("adrenaline", "Adrenaline", "skywardmc", 2_100_000, "Performance for servers and players.")]}

    def recibir_modpack(self, d):
        return {"ok": True, "nombre": "Aldea de Ana", "version": "2.0", "tipo": "neoforge", "minecraft": MC, "loader": "21.4.1", "mods": 34, "solo_jugador": 12}

    def leer_archivo(self, d):
        t = self.archivos[d["ruta"]]
        return {"ok": True, "ruta": d["ruta"], "texto": t, "huella": hashlib.sha256(t.encode()).hexdigest(), "tapados": t.count("•••1•••"), "copias": len(self.copias.get(d["ruta"], [])),
                "nota": "listas" if d["ruta"] == "whitelist.json" else "reinicio"}

    def _a_archivo_guardar(self, d):
        self.copias.setdefault(d["ruta"], []).append(self.archivos[d["ruta"]])
        self.archivos[d["ruta"]] = d["texto"]
        return "Guardado."

    def _a_archivo_deshacer(self, d):
        self.archivos[d["ruta"]] = self.copias[d["ruta"]].pop()
        return "Listo, volvió a como estaba antes."

    def ver_datapacks(self, d):
        return {"ok": True, "hay": True, "version": MC, "datapacks": self.datapacks.get(d["nombre"], []), "de_fabrica": ["vanilla", "fabric-convention-tags-v2"]}

    def ver_preparar(self, d):
        usa = "" if self.tipo == "vanilla" else "plugins" if self.tipo == "paper" else "mods"
        return {"ok": True, "usa": usa, "puesto": any(m["id"].lower() == "chunky" for m in self.mods), "mundo": "world", "hay_mundo": bool(self.mundos), "libre_mb": 191795,
                "tamanos": [{"id": t, "bloques": b, "mb": mb, "minutos": m, "cabe": t != "grande"} for t, b, mb, m in (("pequeno", 2000, 137, 9), ("mediano", 5000, 858, 54), ("grande", 10000, 3433, 217))],
                "trabajo": self.preparar}

    def _a_preparar_mundo(self, d):
        cambios = {"empezar": {"pedido": "correr", "estado": "avanza", "pct": 0, "falta_s": 540}, "pausar": {"pedido": "pausa", "estado": "pausa"}, "seguir": {"pedido": "correr", "estado": "avanza"}}
        self.preparar = None if d["que"] == "cancelar" else {"mundo": "world", "motivo": "", **(self.preparar or {}), **({"tamano": d["tamano"]} if "tamano" in d else {}), **cambios[d["que"]]}
        return "Listo."

    def recibir_datapack(self, d):
        """Uno de menos de 100 bytes no es un .zip: la prueba lo manda asi."""
        if d["bytes"] < 100:
            return 400, {"error": "Ese archivo no es un .zip o está dañado. Descárgalo otra vez."}
        return {"ok": True, "huella": "a" * 64, "descripcion": "Más cofres por el mundo", "version": MC, "otra_version": True}

    def _a_datapack_agregar(self, d):
        self.datapacks.setdefault(d["mundo"], []).append({**_datapacks()[0], "archivo": d["archivo"], "nombre": d["archivo"][:-4]})
        return "Datapack agregado y activo."

    def _a_datapack_estado(self, d):
        self.datapacks[d["mundo"]] = [{**x, "activo": d["activo"]} if x["archivo"] == d["archivo"] else x for x in self.datapacks[d["mundo"]]]

    def _a_datapack_quitar(self, d):
        self.datapacks[d["mundo"]] = [x for x in self.datapacks[d["mundo"]] if x["archivo"] != d["archivo"]]
        return "Datapack quitado."

    def traer(self, d):
        """Lo que diria de un servidor de Aternos; en Mundos da igual que sea un servidor: solo se trae su mundo."""
        return {"ok": True, "clase": "servidor", "nombre": "Aldea de Ana", "tipo": "paper", "version": "1.20.4", "loader": "", "version_mundo": "1.20.4", "mundos": ["world"], "mods": 14,
                "sin_revisar": ["MiPlugin-1.0.jar"], "mb": 412.5, "sin_cuenta": False, "abierto": True}

    def revisar_version(self, d):
        base = {"ok": True, "tipo": self.tipo, "version": MC_VIEJA}
        if not d.get("version"):
            return base
        return {**base, "usa": "mods", "pierde": "" if d["servidor"] in ("fabric", "quilt", "forge", "neoforge") else "mods", "sumar": 1, "mods": [
            {"archivo": "fabric-api-0.115.0.jar", "estado": "cambia", "a": "0.140.0"}, {"archivo": "lithium-0.14.3.jar", "estado": "sigue", "a": ""}, {"archivo": "mi-mod-1.0.jar", "estado": "apaga", "a": ""}]}

    def detalle_version(self, d):
        t = d.get("tipo")
        if d["version"] not in [*VERSIONES[t], "25w02a"]:
            return 500, {"error": "Esa versión no existe para ese tipo de servidor."}
        con_loader = t in ("fabric", "quilt", "forge", "neoforge")
        return {"tipo": t, "version": d.get("version"), "java": 21, "java_de_mojang": True, "aviso": "", "loader": "0.16.9" if con_loader else None,
                "loaders": [{"version": "0.17.0-beta.1", "estable": False}, {"version": "0.16.9", "estable": True}] if con_loader else [],
                "build": {"id": "232", "estable": True} if t in ("paper", "purpur") else None}

    def detalle_mundo(self, d):
        m = next(m for m in self.mundos if m["nombre"] == d.get("nombre"))
        return {"ok": True, "nombre": m["nombre"], "mb": m["mb"], "jugadores_guardados": 5, "dimensiones": {"nether": True, "end": False}, "version": MC,
                "version_datos": 4189, "version_snapshot": False, "nombre_interno": m["nombre"], "semilla": "-4172144997902289642", "tipo": m["tipo"],
                "modo": m["modo"], "dificultad": m["dificultad"], "dificultad_bloqueada": False, "hardcore": False, "trucos": False, "estructuras": True,
                "spawn": "16 71 -48", "dia": 212, "lluvia": True, "tormenta": False, "ultima_vez": m["jugado"], "borde_mundo": 59999968.0,
                "mods_detectados": ["fabric"], "reglas": {v[0]: v[1] for v in REGLAS.values()}}

    def lista_mundo(self, d):
        nombres = sorted(self.jugadores["lista_blanca"])
        return {"ok": True, "activo": d.get("nombre") == "world", "propia": d.get("nombre") == "world", "jugadores": nombres[:3], "conocidos": nombres}

    def buscar_mods(self, d):
        """Con la palabra "nada" no encuentra nada."""
        if self.tipo == "paper" and d.get("q") != "nada":
            return {"ok": True, "resultados": [_de_tienda("luckperms", "LuckPerms", "lucko", 4_900_000, "A permissions plugin for Minecraft servers.", instalado=True),
                                               _de_tienda("essentialsx", "EssentialsX", "mdcfe", 1_014_201, "The essential plugin suite for Paper and Spigot servers.", cliente="unsupported")]}
        return {"ok": True, "resultados": [] if d.get("q") == "nada" else [
            _de_tienda("lithium", "Lithium", "jellysquid3", 31_400_000, "No-compromises game logic optimization mod.", instalado=True),
            _de_tienda("ferrite-core", "FerriteCore", "malte0811", 64_200_000, "Memory usage optimizations."),
            _de_tienda("sophisticated-backpacks", "Sophisticated Backpacks", "P3pp3rF1y", 890_000, "Fancy and functional backpacks.", cliente="required")]}

    def buscar_texturas(self, d):
        if d.get("q") == "nada":
            return {"ok": True, "version_exacta": True, "resultados": []}
        return {"ok": True, "version_exacta": True, "resultados": [
            _de_tienda("abc123", "Faithful 32x", "FaithfulTeam", 9_100_000, "The must-have resource pack for vanilla lovers.", versiones=["1.21.3", MC]),
            _de_tienda("fresh-animations", "Fresh Animations", "FreshLX", 41_000_000, "Dynamic animated entity models.", versiones=["1.21.3", MC])]}

    def ver_actualizacion(self, d):
        """actualizacion: None (al dia), "descargando", "lista", "manual", "preguntar" (no se actualiza sola) o "error"."""
        a = self.actualizacion
        return {"actual": "1.3.0", "nueva": "1.4.0" if a else "1.3.0", "hay": bool(a), "notas": "- Textos mas claros\n- Arreglos" if a else "", "url": "",
                "puede_instalar": bool(a) and a != "manual", "descargando": a == "descargando", "pct": 45 if a == "descargando" else None, "lista": a == "lista", "sola": a != "preguntar",
                "error": "No se pudo descargar la actualización." if a == "error" else None}

    def ver_servidores(self, d):
        return {"abierto": self.abierto, "servidores": self.servidores}

    def _a_servidor_abrir(self, d):
        if self.servidor == "sin crear" and d["servidor"] != "nuevo":
            self.servidor = self.antes_de_crear
        self.abierto = d["servidor"]

    def _a_servidor_crear(self, d):
        self.servidores.append({"id": "nuevo", "nombre": d["nombre"], "instalado": False, "prendido": False, "puerto": 25567, "pendientes": 0})
        self.antes_de_crear = self.servidor
        self.abierto, self.servidor = "nuevo", "sin crear"

    def _a_servidor_borrar(self, d):
        self.servidores = [s for s in self.servidores if s["id"] != d["servidor"]]
        self.abierto = self.servidores[0]["id"]
        return "Servidor borrado. Sus respaldos siguen en C:\\Users\\walter\\respaldos"

    def ver_proyecto(self, d):
        return {**self.proyecto, "sugeridas": self.sugeridas, "nombres": {"windows": self.proyecto["nombre"]} if self.abierto == "principal" else {}}

    def guardar_proyecto(self, d):
        self.proyecto = {"nombre": d["nombre"], "direcciones": d["direcciones"]}
        return {"ok": True}

    # ---- cambios
    def accion(self, d):
        tipo = d.get("tipo")
        if tipo not in ACCIONES:
            return 400, {"error": f"Accion no valida: {tipo}"}
        if tipo in S.CON_REINICIO and d.get("cuando") in ("vacio", "manual"):
            datos = {k: v for k, v in d.items() if k not in ("tipo", "cuando", "titulo")}
            self.pendientes.append({"id": f"p{len(self.pendientes) + 1}", "tipo": tipo, "datos": datos, "desc": f"Cambio de prueba ({tipo})",
                                    "cuando": d["cuando"], "creado": AHORA})
            return {"ok": True, "mensaje": "Guardado como pendiente."}
        cambio = getattr(self, "_a_" + tipo, None)
        dice = cambio(d) if cambio else None
        return {"ok": False, "mensaje": dice[1]} if isinstance(dice, tuple) else {"ok": True, "mensaje": dice or "Hecho."}

    def _a_mods_apagar(self, d):
        self.apagados += [m for m in self.mods if m["archivo"] in d["archivos"]]
        self.mods = [m for m in self.mods if m["archivo"] not in d["archivos"]]

    def _a_mods_actualizar(self, d):
        self.novedades = [n for n in self.novedades if n["archivo"] not in d["archivos"]]

    def amigo(self, d):
        j, on = self.jugadores, self.servidor == "prendido"
        return {"version": "Minecraft " + MC, "causas": S.causas({"nombre": d.get("nombre"), "prendido": on, "conectados": [c["nombre"] for c in j["conectados"]], "maximo": 10,
                "lista_activa": self.lista_activa, "lista": j["lista_blanca"], "baneados": [b["nombre"] for b in j["baneados"]], "version": "Minecraft " + MC, "firewall": True})}

    def ver_seguridad(self, d):
        puntos = SEGURIDAD if self.modo == "remoto" else SEGURIDAD_WINDOWS
        return {"revisiones": [S._con_solucion({**p, "ok": True, "detalle": p.get("bien", p["detalle"])} if p["id"] in self.arreglados else p) for p in puntos]}

    def _a_arreglar(self, d):
        self.arreglados.add(d["id"].replace("firewall_prender", "firewall"))

    def pin(self, d):
        if d["op"] in ("abrir", "quitar", "poner") and self.el_pin and d.get("pin") != self.el_pin:
            return 500, {"error": "Ese PIN no es. Prueba otra vez."}
        self.el_pin = {"poner": d.get("nuevo"), "quitar": None}.get(d["op"], self.el_pin)
        self.bloqueada = {"bloquear": bool(self.el_pin), "abrir": False}.get(d["op"], self.bloqueada)
        return {"hay": self.el_pin is not None, "bloqueada": self.bloqueada}

    def ver_paso(self, d):
        abierto = self.paso == "abierto"
        return {"estado": self.paso, "texto": S.PASO_MENSAJES[self.paso] if self.paso in S.PASO_NO_DEJA else "",
                "casa": self.casa if self.paso in ("abierto", "cerrado") else "", "fijo": self.fijo, "ip": self.casa if abierto else "", "puerto": self.entrada if abierto else "", "libre": self.libre if self.paso == "ocupado" else "", "por_cerrar": self.por_cerrar}

    def _a_nombre_fijo(self, d):
        if d.get("quitar"):
            self.fijo = None
            return
        if d["codigo"] == "malo":
            return 1, S.NO_SIRVE
        self.fijo = {"servicio": d["servicio"], "nombre": d["nombre"], "problema": "", "listo": True}

    def ver_tunel(self, d):
        return self.tunel

    def probar_tunel(self, d):
        return {"contesta": self.tunel_contesta, "dudoso": bool(d["bedrock"]) and not self.tunel_contesta,
                "texto": S.PROBADO["" if self.tunel_contesta else "callada"]}

    def comprobar_afuera(self, d):
        if not self.afuera_si:
            return 500, {"error": "Primero di que sí a comprobarlo desde internet."}
        return S._contestar("apagado") if self.servidor != "prendido" else S._contestar(self.afuera, "servicio" if self.afuera == "duda" else "")

    def _a_afuera_permiso(self, d):
        self.afuera_si = d["si"]

    def _a_tunel_instalar(self, d):
        self.tunel = {**self.tunel, "puesto": True, "instalable": False}

    def _a_paso(self, d):
        if self.router_mudo and not d["abrir"]:
            self.por_cerrar = True
            return 1, S.PASO_SIN_CERRAR
        self.por_cerrar = False
        self.paso, self.entrada = "abierto" if d["abrir"] else "cerrado", self.libre if d.get("otra") else "25565"

    def ver_fluidez(self, d):
        m = {"encendido": self.servidor == "prendido", "mspt": 12, "vision": 10, "simulacion": 8, "total_mb": 16000, "disponible_mb": 9000, "xmx_mb": 3072}
        return veredicto({**m, **{"bien": {}, "justo": {"mspt": 45, "vision": 16}, "lento": {"mspt": 80, "xmx_mb": 1024}}[self.fluidez]})

    def reporte(self, d):
        if d.get("guardar"):
            return {"ok": True, "ruta": "C:\\Users\\walter\\Downloads\\BlockDeck-reporte-2026-01-15.txt"}
        return {"ok": True, "texto": "Reporte de BlockDeck\n\n== Servidor ==\nVersión: 1.21.4\nErrores en el registro: 2\n" + "[18:30:00] [Server thread/INFO]: Done\n" * 30}

    def _a_actualizar_solo(self, d):
        self.actualizacion = None if d["activo"] else "preguntar"

    def _a_descargar_actualizacion(self, d):
        self.actualizacion = "descargando"

    def _a_servicio(self, d):
        if d["nombre"] == "minecraft":
            self.servidor = "apagado" if d["accion"] == "stop" else "prendido"

    def _a_whitelist(self, d):
        lista = self.jugadores["lista_blanca"]
        if d["op"] in ("on", "off"):
            self.lista_activa = d["op"] == "on"
        elif d["op"] == "add" and self.servidor != "prendido":
            self.en_espera.append({"nombre": d["nombre"]})
        elif d["op"] == "add":
            lista.append(d["nombre"])
        elif d["nombre"] in lista:
            lista.remove(d["nombre"])
        else:
            self.en_espera = [x for x in self.en_espera if x["nombre"] != d["nombre"]]

    def _a_rcon(self, d):
        return "There are 3 of a max of 10 players online: Alex_MX, SofiaCraft, .Mateo2011" if d["comando"] == "list" else f"[{d['comando']}]"

    def _a_respaldo_ahora(self, d):
        self.respaldos.insert(0, {"archivo": "novamc-2026-01-15_1830.tar.gz", "mb": 913.0, "fecha": AHORA})

    def _a_borrar_respaldo(self, d):
        self.respaldos = [r for r in self.respaldos if r["archivo"] != d["archivo"]]

    def _a_opciones_respaldos(self, d):
        for k, v in d["cambios"].items():
            (self.opciones if k in self.opciones else self.opciones_respaldos)[k] = v

    def _a_lugares_respaldos(self, d):
        if d["op"] == "fijar":
            self.fijados = [n for n in self.fijados if n != d["archivo"]] + ([d["archivo"]] if d["si"] else [])
        elif d["op"] == "quitar":
            self.lugares = [x for x in self.lugares if x["id"] != d["id"]]
        elif d["op"] == "poner" and d["lugar"].get("id"):
            self.lugares = [{**x, **d["lugar"]} if x["id"] == d["lugar"]["id"] else x for x in self.lugares]
        elif d["op"] == "candado":
            self.lugares = [{**x, "candado": True} if x["id"] == d["id"] else x for x in self.lugares]
        elif d["op"] == "poner" and d["lugar"].get("clase"):
            if d["lugar"]["clave"] == "mala":
                raise ValueError("El usuario o la contraseña no son correctos.")
            self.lugares = [*self.lugares, {**self.lugares[0], "id": "bbbbbbb1", "ruta": d["lugar"]["direccion"], "tipo": "remoto", "nombre": "nube.ejemplo.com", "copias": []}]
        elif d["op"] == "poner":
            ruta = d["lugar"]["ruta"]
            hay = next((x for x in self.opciones_respaldos["lugares"] if x["ruta"] == ruta), {"tipo": "carpeta", "nombre": ruta})
            self.lugares = [*self.lugares, {**hay, "id": f"{len(self.lugares):08x}", "ruta": ruta, "guardar": {"ultimos": 7, "semanas": 4, "meses": 3}, "conectado": True, "copias": [], "estado": None}]

    def ver_horarios(self, d):
        h = self.horarios
        return {"horarios": h, "ultimo": self.ultimo_horario, "ahora": "18:30", "programado": self.modo != "local", "windows": self.modo == "windows",
                "hay": bool(h["mensajes"]) or any(h[t]["activo"] for t in ("reinicio", "prender", "apagar"))}

    def _a_horarios(self, d):
        self.horarios = {**d["horarios"], "mensajes": [{"id": f"{i:08x}", **m} for i, m in enumerate(d["horarios"]["mensajes"])]}

    def ver_bedrock(self, d):
        return self.bedrock

    def _a_bedrock(self, d):
        self.bedrock.update(puesto=d["activo"], floodgate=d["activo"], novedad=False)

    def _a_puerto_bedrock(self, d):
        self.bedrock["abierto"] = True

    _a_firewall_windows = _a_puerto_bedrock

    def _a_opciones_windows(self, d):
        self.opciones.update(d["cambios"])

    def _a_seguir_despierto(self, d):
        self.dormir["faltan_s"] = HORA

    def _a_despertador(self, d):
        self.dormir.update(instalado=True, activo=d["activo"], minutos=d["minutos"])

    def _a_pendientes_aplicar(self, d):
        self.pendientes = []

    def _a_pendientes_quitar(self, d):
        self.pendientes = [p for p in self.pendientes if d["id"] not in ("todos", p["id"])]

    def _a_boton(self, d):
        return self._a_rcon(next(b for b in self.botones if b["id"] == d["id"]))

    def _a_botones_guardar(self, d):
        self.botones = [{"id": f"0000001{i}", **b} for i, b in enumerate(d["botones"])]

    def _a_avisos_guardar(self, d):
        self.discord, self.avisa = bool(d.get("discord", self.discord)), d.get("cuando", self.avisa)

    def segundo_plano(self, d):
        self.pedidos_x.append(d)
        if d.get("op") in ("poner", "elegir"):
            self.reloj.update({k: d[k] for k in ("x", "inicio") if k in d})
        return {"puede": True, **self.reloj}

    def avisos_pc(self, d):
        self.avisa_pc = (d or {}).get("cuando", self.avisa_pc)
        return {"puede": True, "cuando": self.avisa_pc, "ok": True}

    def _a_instalar_servidor(self, d):
        self.servidor = "creando"


def _fijo(datos):
    return lambda p, d: datos


OK = _fijo({"ok": True})
RUTAS = {
    ("GET", "/api/ping"): OK,
    ("GET", "/api/sesion"): Panel.sesion,
    ("GET", "/api/actualizacion"): Panel.ver_actualizacion,
    ("GET", "/api/proyecto"): Panel.ver_proyecto,
    ("GET", "/api/registro"): _fijo({"lineas": ["2026-01-15 18:02:11  whitelist add Diego_Builds", "2026-01-15 17:58:40  sesion iniciada en walter@192.168.1.60"]}),
    ("GET", "/api/fluidez"): Panel.ver_fluidez,
    ("GET", "/api/paso"): Panel.ver_paso,
    ("GET", "/api/tunel"): Panel.ver_tunel,
    ("GET", "/api/afuera"): lambda p, d: {"permiso": p.afuera_si},
    ("POST", "/api/afuera"): Panel.comprobar_afuera,
    ("POST", "/api/tunel/probar"): Panel.probar_tunel,
    ("GET", "/api/estado"): Panel.estado,
    ("GET", "/api/servidores"): Panel.ver_servidores,
    ("GET", "/api/botones"): lambda p, d: {"botones": p.botones},
    ("GET", "/api/avisos"): lambda p, d: {"discord": p.discord, "cuando": p.avisa, "error": ""},
    ("POST", "/api/segundo_plano"): Panel.segundo_plano,
    ("GET", "/api/avisos/pc"): Panel.avisos_pc,
    ("POST", "/api/avisos/pc"): Panel.avisos_pc,
    ("GET", "/api/avance"): lambda p, d: {"trabajo": p.trabajo},
    ("GET", "/api/procesos"): Panel.ver_procesos,
    ("GET", "/api/jugadores"): Panel.ver_jugadores,
    ("GET", "/api/respaldos"): Panel.ver_respaldos,
    ("GET", "/api/mundos"): Panel.ver_mundos,
    ("GET", "/api/ajustes_todos"): Panel.ver_ajustes_todos,
    ("GET", "/api/seguridad"): Panel.ver_seguridad,
    ("GET", "/api/diagnostico"): Panel.diagnostico,
    ("GET", "/api/despertador"): Panel.despertador,
    ("GET", "/api/horarios"): Panel.ver_horarios,
    ("GET", "/api/bedrock"): Panel.ver_bedrock,
    ("GET", "/api/windows"): Panel.ver_windows,
    ("GET", "/api/agente/bitacora"): Panel.ver_bitacora,
    ("POST", "/api/agente/permiso"): Panel.poner_permiso,
    ("GET", "/api/agente/red"): lambda p, d: {"casa": not p.otra_red},
    ("POST", "/api/agente/red"): Panel.confiar_red,
    ("GET", "/api/agente/pcs"): lambda p, d: {"pcs": p.pcs, "yo": "local"},
    ("POST", "/api/login"): Panel.login,
    ("POST", "/api/logout"): Panel.logout,
    ("POST", "/api/prender"): _fijo({"ok": True, "mensaje": "Se mandó la señal para prender la PC."}),
    ("POST", "/api/buscar"): _fijo({"encontrados": [{"ip": "192.168.1.60", "nombre": "mini-pc", "propia": False}, {"ip": "192.168.1.50", "nombre": "PC-SALA", "propia": True}]}),
    ("POST", "/api/abrir_descargas"): OK,
    ("POST", "/api/color_ventana"): OK,
    ("POST", "/api/abrir_privada"): OK,
    ("GET", "/api/agente/privada"): lambda p, d: p.privada,
    ("POST", "/api/agente/privada"): Panel.poner_privada,
    ("POST", "/api/abrir_guia"): OK,
    ("POST", "/api/reporte"): Panel.reporte,
    ("POST", "/api/agente/buscar"): Panel.buscar_agentes,
    ("POST", "/api/agente/emparejar"): Panel.emparejar,
    ("POST", "/api/agente/prender"): OK,
    ("POST", "/api/agente/olvidar"): Panel.olvidar,
    ("POST", "/api/agente/activar"): Panel.dar_codigo,
    ("POST", "/api/agente/activar_remoto"): Panel.dar_codigo,
    ("POST", "/api/agente/codigo"): Panel.dar_codigo,
    ("POST", "/api/agente/invitar"): Panel.invitar,
    ("POST", "/api/agente/aceptar"): Panel.aceptar,
    ("GET", "/api/agente/invitacion"): lambda p, d: {"codigo": p.codigo, "expira_s": 600 if p.codigo else 0, "fin": p.fin, "piden": p.piden},
    ("POST", "/api/agente/quitar"): Panel.quitar_pc,
    ("POST", "/api/agente/pausar"): Panel.pausar_pc,
    ("POST", "/api/agente/salir"): OK,
    ("POST", "/api/proyecto/guardar"): Panel.guardar_proyecto,
    ("POST", "/api/pendientes"): lambda p, d: {"lista": p.pendientes, "aplicando": None, "ultimo": None},
    ("POST", "/api/instalado"): Panel.instalado,
    ("POST", "/api/instalar/versiones"): Panel.versiones,
    ("POST", "/api/instalar/detalle"): Panel.detalle_version,
    ("POST", "/api/instalar/eula"): OK,
    ("POST", "/api/modpack/buscar"): Panel.buscar_modpacks,
    ("POST", "/api/modpack/versiones"): _fijo({"ok": True, "versiones": [
        {"id": "VERS0002", "nombre": "1.6.1", "tipo": "fabric", "minecraft": MC, "terminada": True}, {"id": "VERS0001", "nombre": "1.5.0", "tipo": "fabric", "minecraft": "1.20.1", "terminada": True}]}),
    ("POST", "/api/modpack/archivo"): Panel.recibir_modpack,
    ("POST", "/api/datapacks"): Panel.ver_datapacks,
    ("POST", "/api/preparar"): Panel.ver_preparar,
    ("POST", "/api/archivos"): lambda p, d: {"ok": True, "hay_mas": False, "archivos": [{"ruta": r, "bytes": len(t)} for r, t in p.archivos.items()]},
    ("POST", "/api/archivos/leer"): Panel.leer_archivo,
    ("POST", "/api/datapacks/archivo"): Panel.recibir_datapack,
    ("POST", "/api/version/revisar"): Panel.revisar_version,
    ("POST", "/api/traer/archivo"): Panel.traer,
    ("POST", "/api/traer/carpeta"): Panel.traer,
    ("POST", "/api/para_jugar"): Panel.para_jugar,
    ("POST", "/api/paquete/guardar"): Panel.paquete,
    ("POST", "/api/gustos/guardar"): Panel.gustos,
    ("POST", "/api/gustos/revisar"): Panel.revisar_tema,
    ("POST", "/api/memoria"): _fijo(MEMORIA),
    ("POST", "/api/loader"): lambda p, d: {"ok": True, "actual": "0.16.9" if p.fabric_viejo else "0.16.14", "ultima": "0.16.14", "hay_copia": False, "desactualizado": p.fabric_viejo}
    if p.tipo == "fabric" else {"ok": True, "actual": None, "ultima": None, "hay_copia": False, "desactualizado": False},
    ("POST", "/api/icono"): lambda p, d: {"png": "" if p.vacio else ICONO_SERVIDOR},
    ("POST", "/api/cabeza"): lambda p, d: {"img": "" if d["nombre"].startswith(".") else CARA},
    ("POST", "/api/imagen"): _fijo({"img": ICONO_MOD}),
    ("POST", "/api/iconos_mods"): lambda p, d: {"iconos": {m["archivo"]: ICONO_MOD for m in p.mods[:3]}, "sin_verificar": [m["archivo"] for m in p.mods[3:4]]},
    ("POST", "/api/roles"): Panel.roles,
    ("POST", "/api/amigo"): Panel.amigo,
    ("POST", "/api/pin"): Panel.pin,
    ("POST", "/api/reglas"): _fijo({"ok": True, "reglas": {k: {"nombre": n, "valor": v, "tipo": t} for k, (n, v, t) in REGLAS.items()}}),
    ("POST", "/api/mundos/detalle"): Panel.detalle_mundo,
    ("POST", "/api/mundos/lista"): Panel.lista_mundo,
    ("POST", "/api/mods/buscar"): Panel.buscar_mods,
    ("POST", "/api/mods/novedades"): lambda p, d: {"ok": True, "novedades": p.novedades},
    ("POST", "/api/texturas/buscar"): Panel.buscar_texturas,
    ("POST", "/api/texturas/elegir"): _fijo({"ok": True, "titulo": "Fresh Animations", "url": "https://cdn.modrinth.com/data/fresh/a.zip", "sha1": "a" * 40,
                                             "mb": 3.1, "version": "1.9.2", "para": [MC], "exacta": True}),
    ("POST", "/api/accion"): Panel.accion,
}


class _Manejador(S.Manejador):
    """Los archivos, la CSP y el token son los de verdad; solo cambian las respuestas de /api/*."""

    def _permitido(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.panel.puerto}"

    def end_headers(self):
        if self.path.startswith("/api/") and self.server.panel.modo:
            self.send_header(S.CABECERA_SERVIDOR, self.server.panel.abierto)
        super().end_headers()

    def _responder(self, cuerpo):
        if not self._api_ok():
            return self._json({"error": "prohibido"}, 403)
        visto = self.headers.get(S.CABECERA_SERVIDOR)
        if visto and visto != self.server.panel.abierto and self.path not in ("/api/servidores", "/api/proyecto", "/api/sesion", "/api/ping", "/api/actualizacion"):
            return self._json({"error": "otro_servidor"}, 409)
        panel = self.server.panel
        if self.path == "/api/accion" and panel.pausa:
            panel.pausa.wait(20)
        ruta, _, consulta = self.path.partition("?")
        codigo, datos = panel.responder(self.command, ruta, cuerpo if cuerpo is not None else dict(parse_qsl(consulta)) or None)
        self._json(datos, codigo)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._responder(None)
        super().do_GET()

    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        es_archivo = self.headers.get("Content-Type") == "application/octet-stream"
        self._responder({"bytes": len(cuerpo)} if es_archivo else json.loads(cuerpo or b"{}"))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="Deja un BlockDeck de mentira corriendo para mirarlo en el navegador.")
    a.add_argument("puerto", nargs="?", type=int, default=8765)
    a.add_argument("--modo", choices=MODOS, default="windows")
    a.add_argument("--servidor", choices=SERVIDOR, default="prendido")
    a.add_argument("--vacio", action="store_true", help="sin jugadores, mods, mundos ni respaldos")
    op = a.parse_args()
    with Panel(op.modo, op.servidor, op.vacio, puerto=op.puerto) as panel:
        print(f"Abre {panel.url}\n(Ctrl+C para salir)", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
