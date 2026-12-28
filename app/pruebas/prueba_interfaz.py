# revisar: 600 s por prueba
# revisar: 1 por proceso
"""Abre TODAS las pantallas en un navegador de verdad contra un backend de mentira (falso/panel.py), en los dos temas
y los dos idiomas: sin errores, sin textos rotos y sin nada que se salga a lo ancho. Deja una captura de cada una en
capturas/<tema>-<idioma>/<pantalla>.png (y -2, -3... si hay que bajar para verla entera).

Para agregar una pantalla: una linea mas en PANTALLAS.
"""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extraer_textos  # noqa: E402
from programa import S  # noqa: E402
from falso.navegador import CAPTURAS, Navegador, SinNavegador, comparar  # noqa: E402
from falso.panel import Panel  # noqa: E402
from prueba_textos import palabras_tecnicas  # noqa: E402

ANGOSTA = (700, 800)
CON_DOS_TEMAS = ("es", "en")
MAS_IDIOMAS = [i for i in extraer_textos.lista() if i not in CON_DOS_TEMAS]


# ---------------------------------------------------------------- las pantallas
class Pantalla:
    """`panel`: con que se arma el backend falso. `pasos`: selector que se toca, (selector, texto) que se escribe, o funcion(pagina).
    `avanzado`: se llega abriendo "Más opciones" o es de los que pocos usan; en las demas no puede salir ninguna palabra tecnica.
    `ver`: algo que tiene que estar a la vista al final (si no, la prueba no llego a donde creia)."""

    def __init__(self, zona, nombre, ver, *pasos, angosta=False, esperados=(), avanzado=False, **panel):
        self.zona, self.nombre, self.ver, self.pasos = zona, nombre, ver, pasos
        self.angosta, self.esperados, self.panel, self.avanzado = angosta, esperados, panel, avanzado

    def llegar(self, g):
        g.esperados.update(self.esperados)
        andar(g, self.pasos)
        g.p.locator(self.ver).first.wait_for(state="visible")


def andar(g, pasos):
    for paso in pasos:
        if callable(paso):
            paso(g)
        elif isinstance(paso, tuple):
            g.escribir(*paso)
        else:
            g.tocar(paso)


def menu(pagina):
    return f"#menu button[data-pag={pagina}]"


# en que seccion y en que grupo esta cada pieza (js/mapa.js)
GRUPOS = {"ajustes": {"apariencia": ("letra", "colores", "formas", "fondo", "tarjetas", "botones", "barras", "sonidos", "temas"), "version": ("version", "identidad", "chat"), "juego": ("reglas",),
                      "memoria": ("ram", "horarios", "dormido"), "pc": ("pc", "cerrar", "energia", "password", "sesion"), "avisos": ("avisos", "seguridad"),
                      "avanzado": ("loader", "distancias", "todos", "archivos", "rendimiento"), "acerca": ("acerca",)}}


# lo que no va en grupos: con que se llega
SUELTAS = {"mundo": (menu("ajustes"), "#pag-ajustes .categoria[data-cat=juego]"), "bedrock": (menu("jugadores"), "#tab-invitar", "#tab-celular"), "otras": (menu("ayudantes"),),
           "recorrido": (menu("ayuda"), ".buscar-ayuda .btn")}


# lo tecnico: solo en Ajustes > Avanzado
AVANZADAS = {"loader", "distancias", "rendimiento", "todos", "archivos"}


# Personalizar y Avanzado van en pestañas (js/mapa.js)
PESTANAS = {**dict.fromkeys(("letra", "colores"), "gusto-colores"), **dict.fromkeys(("formas", "fondo"), "gusto-formas"), "sonidos": "gusto-sonidos", "tarjetas": "gusto-inicio", "botones": "gusto-inicio", "barras": "gusto-barras", "temas": "gusto-temas",
            **dict.fromkeys(("loader", "distancias", "todos"), "avz-servidor"), "archivos": "avz-archivos", "rendimiento": "avz-pc"}


def ajuste(pieza):
    if pieza in SUELTAS:
        return SUELTAS[pieza]
    seccion, grupo = next((s, g) for s, grupos in GRUPOS.items() for g, piezas in grupos.items() if pieza in piezas)
    pestana = (f"#tab-{PESTANAS[pieza]}",) if pieza in PESTANAS else ()
    return (menu(seccion), f"#pag-{seccion} .categoria[data-cat={grupo}]", *pestana)


# Ajustes > Personalizar: lo de esta PC puesto antes de llegar, y un archivo elegido en una parte
def con_reloj(**como):
    """Lo que eligio la persona para la X (app/segundo_plano.py)."""
    return lambda g: g.panel.reloj.update(como)


def tocar_la_x(g):
    """BlockDeck le pide a la pagina que pregunte (Residente._decir_a_la_pagina)."""
    g.p.evaluate("preguntarAlCerrar()")


def gustos(d):
    return lambda g: (g.p.evaluate("d => Gustos.poner(d)", d), g.quieta())


def piezas(**zonas):
    return lambda g: (g.p.evaluate("d => { for (const [z, l] of Object.entries(d)) Piezas.poner(z, l); TarjetasNuevas.leidas = {}; TarjetasNuevas.cargar(); }", zonas), g.quieta())


def subir(parte, nombre, tipo, datos):
    return lambda g: (g.p.locator(f"[data-cat={parte}] input[type=file]").first.set_input_files({"name": nombre, "mimeType": tipo, "buffer": datos}), g.quieta())


# un tema que hizo otra persona, con un boton de cuidado y una pieza que esta version no conoce
TEMA_DE_OTRO = json.dumps({"blockdeck": "tema", "version": 2, "nombre": "Fortaleza", "autor": "Sofi_99", "gustos": {"menuLugar": "abajo", "menuOcultas": ["ayudantes"], "botonForma": "relieve",
    "iconos": "bloques", "colores": {"oscuro": {"fondo": "#150a0b", "acento": "#ff9d4d"}, "claro": {"acento": "#a34a00"}}}, "piezas": {"inicio": [["jugando", 2], ["entrar", 2], ["cpu", 1], ["ram", 1], ["ir-consola", 1], ["pieza-nueva", 1]]},
    "botones": [{"nombre": "Hacer de noche", "comando": "time set night"}, {"nombre": "Regalo", "comando": "op Sofi_99"}]}).encode()


def pc_de_uno_solo(g):
    """La PC del servidor tiene un BlockDeck de antes, que no sabe tener varios servidores."""
    g.panel.fallar("/api/servidores", 404, "No existe")
    g.esperados.add("/api/servidores")


# Inicio y la franja como venian hasta la 1.7.0: quien los tenga asi los sigue viendo bien
DE_ANTES = {"inicio": [["cpu", 1], ["ram", 1], ["temp", 1], ["disco", 1], ["entrar", 2], ["jugando", 2], ["respaldo", 4], ["botones", 4], ["pasos", 4]],
            "abajo": ["gente", "ritmo", "cpu", "ram", "disco", "hace"]}


def como_antes(g):
    g.p.evaluate("d => { for (const [z, l] of Object.entries(d)) Piezas.poner(z, l); }", DE_ANTES)
    g.quieta()


def no_contesta(g):
    """La prueba de la direccion dice que desde internet no se llega."""
    g.panel.tunel_contesta = False
    g.p.evaluate("Entran.hora = 0; Entran.resultado = null; Entran.revisar(PAGINAS.inicio)")
    g.quieta()


def poner_tema(g):
    g.p.evaluate("d => Temas.usar({ nombre: d.nombre, autor: d.autor, datos: Temas.datosDe(d) }, { botones: d.botones })", json.loads(TEMA_DE_OTRO))
    g.quieta()


def codigo(numeros):
    def escribir(g):
        g.p.locator("#cajaConectar .casilla").first.focus()
        g.p.keyboard.type(numeros)
        g.quieta()
    return escribir


def archivo(datos):
    def elegir(g):
        g.p.locator("#pag-datapacks input[type=file]").set_input_files({"name": "mas-cofres.zip", "mimeType": "application/zip", "buffer": datos})
    return elegir


def OTRO_MUNDO(g):
    g.p.locator("#pag-datapacks select").select_option(index=1)


def RESPALDANDO(g):
    g.p.evaluate("() => { Avances.empezar(PAGINAS.copias.estado, 'Creando el respaldo...', 'El servidor sigue prendido.'); }")
    g.p.locator(".avance-pasos").wait_for()


BEDROCK = {"puesto": True, "floodgate": True, "abierto": True}
OTRA_PC = ("#bvOtraPC",)
CON_CODIGO = (*OTRA_PC, "#bvSi")
CON_PLUGINS = (".inst-tarjeta:nth-child(2)",)
CON_MODS = (".inst-tarjeta:nth-child(3)",)
TRAER = ".inst-jugar + .inst-herr .btn"
CON_MODPACK = ".inst-tarjeta[data-jugar=modpack]"
VENTANA = "#cubiertaModal .modal"
LUGARES_RESPALDO = (menu("deshacer"), "#tab-lugares")
PENDIENTES = ({"id": "p1", "tipo": "mod_instalar", "datos": {"slug": "ferrite-core"}, "desc": "Instalar el mod FerriteCore", "cuando": "vacio"},
              {"id": "p2", "tipo": "mod_estado", "datos": {"archivo": "lithium-0.14.3.jar", "accion": "desactivar"}, "desc": "Desactivar el mod lithium-0.14.3.jar", "cuando": "manual"})

NUEVAS = ({"archivo": "LuckPerms-5.4.150.jar", "nombre": "LuckPerms", "de": "5.4.150", "a": "5.5.95"}, {"archivo": "Vault-1.7.3.jar", "nombre": "Vault", "de": "1.7.3", "a": "1.7.4"})
INVITAR = "#btnInvitar"
USAR_TUNEL = "[aria-controls=guiaTunel]"          # ensena los pasos del tunel
REPORTAR = ("[data-tema=reporte]", "#temaAyuda .btn")
CELULAR = (INVITAR, "#tab-celular")
BOTONES = ({"nombre": "Hacer de día", "comando": "time set day", "ayudante": True}, {"nombre": "Quitar la lluvia", "comando": "weather clear"},
           {"nombre": "A dormir", "comando": "say A dormir, ya es tarde", "confirmar": True})
FIJO_MALO = {"servicio": "duckdns", "nombre": "primos.duckdns.org", "problema": "El nombre o el código no son correctos. Cópialos otra vez.", "listo": False}
# lo que dice el servidor cuando no prende, para la tarjeta de problemas
FALTA = "[18:20:11] [main/ERROR]: Incompatible mods found!\nMod '{}' ({}) 1.4.23 requires any version of 'Cardinal Components' (cardinal-components), which is missing!\n"
DOS_FALTAN = FALTA.format("Chunky", "chunky") + "Mod 'Lithium' (lithium) 0.14.3 requires any version of 'Otra Pieza' (otra-pieza), which is missing!\n"
JAVA_VIEJA = ("java.lang.UnsupportedClassVersionError: net/minecraft/bundler/Main has been compiled by a more recent version of the Java Runtime (class file version 65.0), "
              "this version of the Java Runtime only recognizes class file versions up to 61.0")
NADIE_SABE = {**S.sin_causa("Description: Exception in server tick loop")}


def una_en_grande(g):
    """Personalizar > Inicio > Direcciones: solo la que se comparte, con las demas plegadas."""
    g.p.evaluate("Gustos.poner({ comoEntrar: 'grande' })")


PANTALLAS = (
    # ---- la entrada
    Pantalla("entrada", "entrada-pregunta", "#bvPregunta", modo="entrada", angosta=True),
    Pantalla("entrada", "entrada-otra-pc", "#bvOtra", *OTRA_PC, modo="entrada"),
    Pantalla("entrada", "entrada-instalar", "#bvInstalar", *OTRA_PC, "#bvNo", modo="entrada", angosta=True),
    Pantalla("entrada", "entrada-codigo", "#cajaConectar .casilla", *CON_CODIGO, modo="entrada", angosta=True),
    Pantalla("entrada", "entrada-codigo-malo", "#cajaConectar .enlace-btn", *CON_CODIGO, codigo("000000"), "#cajaConectar .btn.grande", modo="entrada"),
    Pantalla("entrada", "entrada-codigo-elegir", "#cajaConectar .bv-entrar", *CON_CODIGO, codigo("111111"), "#cajaConectar .btn.grande", modo="entrada"),
    Pantalla("entrada", "entrada-invitacion", "#cajaConectar .casilla", "#bvInvitacion", modo="entrada"),
    Pantalla("entrada", "entrada-espera", "#cajaConectar .conectar-espera", *CON_CODIGO, codigo("222222"), "#cajaConectar .btn.grande", modo="entrada", angosta=True, esperados=("/api/login",)),
    Pantalla("entrada", "entrada-ip", "#lHost", *OTRA_PC, "#bvIP", modo="entrada", angosta=True),
    Pantalla("entrada", "entrada-ip-buscar", ".chip-pc", *OTRA_PC, "#bvIP", "#btnBuscar", modo="entrada"),
    Pantalla("entrada", "entrada-ip-mala", "#lError:not(:empty)", *OTRA_PC, "#bvIP", ("#lHost", "192.168.1.60"), ("#lUser", "walter"), ("#lPw", "mala"), "#lBtn",
             modo="entrada", esperados=("/api/login",)),
    Pantalla("entrada", "entrada-linux", "#notaLocal", "#bvEstaPC", modo="entrada", linux=True),
    Pantalla("entrada", "entrada-guardados", "#bvLista .bv-entrar", modo="entrada", guardados=("a1b2", "dormida", "huella", "ip"), angosta=True),
    Pantalla("entrada", "entrada-olvidar", VENTANA, ".bv-olvidar", modo="entrada", guardados=("a1b2",)),
    Pantalla("entrada", "entrada-pc-dormida", "#cajaConectar .orbe.morado", ".bv-entrar", modo="entrada", guardados=("dormida",)),
    Pantalla("entrada", "entrada-peligro", "#cajaConectar .alerta.CRITICO", ".bv-entrar", modo="entrada", guardados=("huella",)),
    # ---- Inicio y lo que se abre desde cualquier parte
    Pantalla("inicio", "inicio", ".tarjeta-entrar .lista-dirs", angosta=True),
    Pantalla("inicio", "inicio-mas-direcciones", ".lista-dirs", una_en_grande, ".tarjeta-entrar summary", angosta=True),
    Pantalla("inicio", "inicio-opciones", "#modal .ctl-boton", ".hero-acciones .btn:first-child", angosta=True),
    Pantalla("inicio", "inicio-no-pueden-entrar", ".entran .pill.critico", no_contesta, angosta=True),
    Pantalla("inicio", "inicio-de-antes", ".tira-respaldo", piezas(**DE_ANTES), angosta=True),
    Pantalla("inicio", "inicio-apagado", ".diag.grave", servidor="apagado"),
    Pantalla("inicio", "inicio-vacio", ".pasos", vacio=True, angosta=True),
    Pantalla("inicio", "inicio-linux", ".tarjeta-entrar .lista-dirs", modo="remoto"),
    Pantalla("inicio", "inicio-tarjetas-nuevas", ".inicio-tarjetas .dato-grande", piezas(inicio=[["respaldo", 2], ["mundo", 2], ["ayudantes", 2], ["ir-consola", 1], ["cpu", 2], ["ir-mundo", 2]]), modo="agente"),
    Pantalla("inicio", "inicio-sin-tarjetas", ".inicio-solo .btn", piezas(inicio=[]), angosta=True),
    Pantalla("inicio", "inicio-por-dormirse", "#franja .btn", modo="local", dormir_en=350),
    Pantalla("inicio", "buscador", ".buscador-res", "#buscarTodo", ("#modal .buscador input", "mod"), angosta=True),
    Pantalla("inicio", "buscador-nada", ".buscador-lista .btn", "#buscarTodo", ("#modal .buscador input", "zzqq")),
    Pantalla("inicio", "inicio-quieren", "#bannerQuieren", quieren=("Leo_22", ".Mateo2011x", "NombreMuyLargo17", "Bot_1", "Bot_2"), angosta=True),
    Pantalla("inicio", "inicio-dormido", ".nota-dormido", modo="local", servidor="durmiendo"),
    Pantalla("inicio", "inicio-con-codigo", ".tarjeta-entrar .lista-dirs", modo="agente"),
    Pantalla("inicio", "inicio-pendientes", ".pend-caja", pendientes=PENDIENTES, actualizacion="lista", angosta=True),
    Pantalla("inicio", "inicio-fabric", "#pag-inicio [data-version] .alerta", fabric_viejo=True, angosta=True),
    Pantalla("inicio", "inicio-version-nueva", "#verApp.hay-nueva", actualizacion="manual"),
    Pantalla("inicio", "inicio-direcciones", ".editor-dirs", ".tarjeta-entrar .pie-cat .btn"),
    Pantalla("inicio", "inicio-botones", ".botones-propios", botones=BOTONES, angosta=True),
    Pantalla("inicio", "inicio-registro", ".registro-diag", ".hero-acciones .btn.gris", "#modal .ctl-boton:nth-last-child(2)"),
    Pantalla("inicio", "inicio-cayo", "#pag-inicio .diag.grave", servidor="caido", angosta=True),
    Pantalla("inicio", "inicio-problema-java", ".diag.grave .problema-pie .btn", servidor="apagado", registro=JAVA_VIEJA, angosta=True),
    Pantalla("inicio", "inicio-problema-varios", ".diag details .alerta", "#pag-inicio .diag details summary", servidor="apagado", registro=DOS_FALTAN, angosta=True),
    Pantalla("inicio", "inicio-problema-desconocido", ".diag.dudoso .problema-pie", servidor="apagado", problemas=[NADIE_SABE], angosta=True),
    Pantalla("inicio", "inicio-problema-confirmar", VENTANA, "#pag-inicio .diag .mas-opciones summary", "#pag-inicio .diag .mas-opciones .btn", servidor="apagado", registro=DOS_FALTAN),
    Pantalla("inicio", "inicio-sin-servidor", ".sin-servidor svg", menu("inicio"), servidor="sin crear", vacio=True, angosta=True),
    Pantalla("inicio", "recorrido", "#recorrido", *ajuste("recorrido"), angosta=True),
    Pantalla("inicio", "confirmar", VENTANA, ".hero [data-foco=prender-apagar]", angosta=True),
    Pantalla("inicio", "servidores", VENTANA, "#infoConexion", modo="agente", guardados=("a1b2", "dormida")),
    Pantalla("inicio", "servidores-varios", VENTANA, "#infoConexion", modo="windows", varios=True, guardados=("a1b2",)),
    Pantalla("inicio", "consola", ".consola", menu("consola"), angosta=True, avanzado=True),
    Pantalla("inicio", "ayuda-reporte", VENTANA, menu("ayuda"), *REPORTAR),
    Pantalla("inicio", "ayuda", "#temasAyuda", menu("ayuda"), angosta=True),
    Pantalla("inicio", "ayuda-tema", "#temaAyuda", menu("ayuda"), "[data-tema=amigo]", angosta=True),
    Pantalla("inicio", "ayuda-nada", "#pag-ayuda .vacio", menu("ayuda"), ("#pag-ayuda input", "zzz")),
    # ---- Jugadores, Contenido y Respaldos
    Pantalla("contenido", "jugadores-conectados", ".c-jug", menu("jugadores"), angosta=True),
    Pantalla("contenido", "jugadores-ayudar", VENTANA + " .opcion", menu("ayudantes"), "#pag-ayudantes .barra-pag > .btn", angosta=True),
    Pantalla("contenido", "jugadores-ayudar-juego", VENTANA + " input", menu("ayudantes"), "#pag-ayudantes .barra-pag > .btn", "[data-camino=juego]"),
    Pantalla("contenido", "jugadores-lista", "#jp-lista .chip-jug", menu("jugadores"), "#tab-lista"),
    Pantalla("contenido", "jugadores-en-espera", "#enEspera", menu("jugadores"), "#tab-lista", servidor="apagado", en_espera=[{"nombre": "Leo_22"}, {"nombre": ".Xbox1"},
        {"nombre": "NoExiste9", "fallo": "Minecraft no encontró la cuenta 'NoExiste9'. Revisa cómo se escribe. Si juega en consola o celular, activa su interruptor al agregarlo."}], angosta=True),
    Pantalla("contenido", "jugadores-agregar-consola", VENTANA, menu("jugadores"), "#tab-lista", "#jp-lista .acciones .btn:last-child", ("#modal input[type=text]", "Steve 123"), "#modal .interruptor"),
    Pantalla("contenido", "jugadores-roles", ".c-rol", menu("jugadores"), "#tab-roles", angosta=True),
    Pantalla("contenido", "jugadores-estadisticas", "#jp-estadisticas td", menu("jugadores"), "#tab-estadisticas", angosta=True),
    Pantalla("contenido", "jugadores-vacio", "#jp-conectados .vacio", menu("jugadores"), vacio=True),
    Pantalla("contenido", "contenido-mods", ".c-mod", menu("contenido"), "#pag-mods summary", angosta=True),
    Pantalla("contenido", "contenido-mods-buscar", ".c-tienda", menu("contenido"), "#pag-mods .buscador .btn"),
    Pantalla("contenido", "contenido-mods-pendientes", ".carta-mod.pendiente", menu("contenido"), pendientes=PENDIENTES),
    Pantalla("contenido", "contenido-plugins", "#pag-mods .tarjeta .fila-item", menu("contenido"), tipo="paper", novedades=NUEVAS, angosta=True),
    Pantalla("contenido", "contenido-plugins-buscar", ".c-tienda", menu("contenido"), "#pag-mods .buscador .btn", tipo="paper"),
    Pantalla("contenido", "contenido-vanilla", "#pag-mods .vacio", menu("contenido"), tipo="vanilla"),
    Pantalla("contenido", "contenido-mods-vacio", "#pag-mods .vacio", menu("contenido"), vacio=True),
    Pantalla("contenido", "contenido-instalar-mod", VENTANA, menu("contenido"), "#pag-mods .buscador .btn", ".c-tienda .carta-acciones .btn"),
    Pantalla("contenido", "contenido-texturas", "#pag-texturas .carta", menu("contenido"), "#tab-texturas", "#pag-texturas summary"),
    Pantalla("contenido", "contenido-texturas-buscar", "#pag-texturas .c-tienda", menu("contenido"), "#tab-texturas", "#pag-texturas .buscador .btn"),
    Pantalla("contenido", "contenido-mundos", ".c-mundo", menu("mundo"), angosta=True),
    Pantalla("contenido", "contenido-mundo-opciones", "#modal .ctl-boton", menu("mundo"), ".c-mundo .carta:nth-child(2) .carta-acciones .btn.gris", angosta=True),
    Pantalla("contenido", "respaldo-opciones", "#modal .ctl-boton", menu("deshacer"), "#pag-deshacer .fila-item .grupo-btn .btn:nth-child(2)", angosta=True),
    Pantalla("contenido", "contenido-mundo-datos", ".detalle-mundo", menu("mundo"), ".c-mundo .carta-acciones .btn.gris", "#modal .ctl-boton"),
    Pantalla("contenido", "contenido-mundo-malo", ".error-campo", menu("mundo"), "#pag-mundos .barra-pag .btn:last-child", ("#modal input", "mal nombre"), "#modal .botones .btn:last-child", angosta=True),
    Pantalla("contenido", "contenido-mundo-nuevo", VENTANA, menu("mundo"), "#pag-mundos .barra-pag .btn:last-child"),
    Pantalla("contenido", "contenido-preparar-elegir", "#tamanosPreparar", menu("mundo"), "#prepararMundo .grupo-btn .btn", angosta=True),
    Pantalla("contenido", "contenido-preparar-avanza", "#prepararMundo .barra-instalar", menu("mundo"), preparar={"pct": 34.6}, angosta=True),
    Pantalla("contenido", "contenido-preparar-error", "#prepararMundo .alerta.AVISO", menu("mundo"), preparar={"estado": "error", "falta_s": None, "motivo": "Queda poco espacio en la PC del servidor. Borra algo y toca Seguir."}),
    Pantalla("contenido", "contenido-preparar-listo", "#prepararMundo .alerta.OK", menu("mundo"), preparar={"estado": "listo", "pct": 100}),
    Pantalla("contenido", "contenido-preparar-instalar", "#prepararMundo .btn", menu("mundo"), tipo="paper"),
    Pantalla("contenido", "contenido-preparar-vanilla", "#prepararMundo .columna > p", menu("mundo"), tipo="vanilla"),
    Pantalla("contenido", "contenido-datapacks", "#pag-datapacks .carta", menu("mundo"), "#tab-datapacks", angosta=True),
    Pantalla("contenido", "contenido-datapacks-vacio", "#pag-datapacks .vacio", menu("mundo"), "#tab-datapacks", OTRO_MUNDO),
    Pantalla("contenido", "contenido-datapack-nuevo", VENTANA + " .alerta", menu("mundo"), "#tab-datapacks", archivo(b"x" * 200)),
    Pantalla("contenido", "contenido-datapack-malo", "#pag-datapacks .alerta", menu("mundo"), "#tab-datapacks", archivo(b"no es un zip"), esperados=("/api/datapacks/archivo",)),
    Pantalla("contenido", "respaldos", ".fila-item", menu("deshacer"), angosta=True),
    Pantalla("contenido", "respaldos-avance", ".avance [role=progressbar]", menu("deshacer"), RESPALDANDO, angosta=True,
             trabajo={"pasos": ["Guardar el mundo", "Copiar el servidor", "Comprobar el respaldo", "Copiar a los otros lugares"], "paso": 2, "pct": 43}),
    Pantalla("contenido", "respaldos-lugares", "#pag-lugares .fila-item", *LUGARES_RESPALDO, angosta=True),
    Pantalla("contenido", "respaldos-lugares-vacio", "#pag-lugares .vacio", *LUGARES_RESPALDO, vacio=True),
    Pantalla("contenido", "respaldos-agregar-lugar", VENTANA, *LUGARES_RESPALDO, "#pag-lugares .barra-pag .btn.solo-dueno"),
    Pantalla("contenido", "respaldos-otro-servidor", VENTANA, *LUGARES_RESPALDO, "#pag-lugares .barra-pag .btn.solo-dueno", "#modal .ctl-boton[data-que=remoto]", avanzado=True),
    Pantalla("contenido", "respaldos-contrasena", VENTANA, *LUGARES_RESPALDO, "[data-lugar] .btn[data-que=candado]", avanzado=True),
    Pantalla("contenido", "respaldos-cuantos", VENTANA, *LUGARES_RESPALDO, "#pag-lugares .fila-item .btn"),
    Pantalla("contenido", "respaldos-horario", "#pag-diario .ctl", menu("deshacer"), "#tab-diario"),
    Pantalla("contenido", "respaldos-de-otro-lugar", VENTANA, menu("deshacer"), "#pag-copias .fila-item:last-child .btn"),
    Pantalla("contenido", "respaldos-vacio", "#pag-deshacer .vacio", menu("deshacer"), vacio=True),
    Pantalla("contenido", "respaldos-restaurar", VENTANA, menu("deshacer"), "#pag-deshacer .fila-item .btn"),
    # ---- Ajustes (Windows y Linux no muestran las mismas categorias)
    Pantalla("ajustes", "ajustes", "#pag-ajustes .categorias", menu("ajustes"), angosta=True),
    Pantalla("ajustes", "servidor-version", "[data-cat=version] .ctl-boton", *ajuste("version")),
    Pantalla("ajustes", "servidor-memoria-avanzado", "[data-cat=distancias] input", *ajuste("distancias"), avanzado=True),
    Pantalla("ajustes", "servidor-archivos", "[data-cat=archivos] .fila-item", *ajuste("archivos"), avanzado=True, angosta=True),
    Pantalla("ajustes", "servidor-archivo-abierto", ".editor-archivo", *ajuste("archivos"), "[data-cat=archivos] .fila-item .btn", avanzado=True, angosta=True),
    Pantalla("ajustes", "servidor-identidad", ".juego-mensaje", *ajuste("identidad"), angosta=True),
    Pantalla("ajustes", "servidor-linux-pc", "[data-cat=password] input", *ajuste("energia"), modo="remoto", angosta=True),
    Pantalla("contenido", "contenido-modpacks", "#pag-modpacks .btn", menu("contenido"), "#tab-modpacks"),
    Pantalla("ajustes", "ayudantes", "#pag-ayudantes .btn", menu("ayudantes"), angosta=True),
    Pantalla("ajustes", "ajustes-linux", "#pag-ajustes .categorias", menu("ajustes"), modo="remoto"),
    Pantalla("ajustes", "ajustes-apariencia", "[data-cat=letra] .segmentos", *ajuste("letra")),
    Pantalla("ajustes", "ajustes-color-propio", ".nota-color:not(:empty)", gustos({"color": "#777777"}), *ajuste("letra")),
    Pantalla("ajustes", "ajustes-colores", "[data-cat=colores] .color-fila", *ajuste("colores"), angosta=True),
    Pantalla("ajustes", "ajustes-colores-ajustados", "[data-cat=colores] .color-nota:not(:empty)", gustos({"colores": {"oscuro": {"fondo": "#8a5a2b", "texto": "#333333"}, "claro": {"fondo": "#333333", "texto": "#dddddd"}}}), *ajuste("colores")),
    Pantalla("ajustes", "ajustes-formas", "[data-cat=formas] .segmentos", *ajuste("formas"), angosta=True),
    Pantalla("ajustes", "ajustes-formas-relieve", "[data-cat=formas] .segmentos", gustos({"botonForma": "relieve", "botonEsquinas": "pildora", "tarjeta": "elevada", "iconos": "bloques", "tipo": "consola", "fondo": "cuadricula"}), *ajuste("formas")),
    Pantalla("ajustes", "ajustes-formas-contorno", "[data-cat=formas] .segmentos", gustos({"botonForma": "contorno", "botonEsquinas": "rectas", "tarjeta": "cristal", "iconos": "clasico", "tipo": "pc", "fondo": "puntos"}), *ajuste("formas")),
    Pantalla("ajustes", "ajustes-formas-medidas", "[data-cat=formas] .deslizador", gustos({"redondeo": 28, "borde": 4, "sombra": 100, "transparencia": 60, "aire": 40, "iconos": "minerales", "tipo": "redonda", "cursor": "bloques"}), *ajuste("formas"), angosta=True),
    Pantalla("ajustes", "ajustes-formas-terminal", "[data-cat=formas] .deslizador", gustos({"redondeo": 0, "borde": 0, "sombra": 0, "aire": 4, "iconos": "terminal", "tipo": "bloques"}), *ajuste("formas")),
    Pantalla("ajustes", "ajustes-letra-clara", "[data-cat=letra] .segmentos", gustos({"tipo": "clara"}), *ajuste("letra")),
    Pantalla("ajustes", "ajustes-letra-moderna", "[data-cat=letra] .segmentos", gustos({"tipo": "moderna"}), *ajuste("letra")),
    Pantalla("ajustes", "ajustes-partes-de-inicio", "[data-parte=mineral]", *ajuste("tarjetas"), "[data-cat=tarjetas] .mas-detalles summary", angosta=True),
    Pantalla("ajustes", "ajustes-sonidos", "[data-cat=sonidos] [data-evento]", *ajuste("sonidos"), angosta=True),
    Pantalla("ajustes", "ajustes-sonido-malo", "[data-cat=sonidos] .error-campo", *ajuste("sonidos"), subir("sonidos", "notas.txt", "text/plain", b"hola")),
    Pantalla("ajustes", "ajustes-fondo", "[data-cat=fondo] .segmentos", *ajuste("fondo"), angosta=True),
    Pantalla("ajustes", "ajustes-fondo-imagen-mala", "[data-cat=fondo] .error-campo", *ajuste("fondo"), subir("fondo", "notas.txt", "text/plain", b"hola")),
    Pantalla("ajustes", "ajustes-fondo-liso-rectas", "[data-cat=fondo] .segmentos", gustos({"fondo": "liso", "esquinas": "rectas", "ancho": "amplio"}), *ajuste("fondo")),
    Pantalla("ajustes", "ajustes-barras", "[data-cat=barras] .piezas", *ajuste("barras"), angosta=True),
    Pantalla("ajustes", "ajustes-menu-con-nombres", "[data-cat=barras] .piezas", gustos({"menuNombres": "siempre", "menuOcultas": ["consola", "ayuda"], "menuOrden": ["ayudantes"]}), *ajuste("barras")),
    Pantalla("ajustes", "ajustes-menu-abajo", "[data-cat=barras] .elegida", gustos({"menuLugar": "abajo"}), piezas(abajo=["cpu"]), *ajuste("barras"), "[data-zona=abajo] [data-id=cpu] .nombre", angosta=True),
    Pantalla("ajustes", "ajustes-menu-arriba", "[data-cat=barras] .piezas", gustos({"menuLugar": "arriba", "menuNombres": "siempre"}), *ajuste("barras"), angosta=True),
    Pantalla("ajustes", "ajustes-tarjetas", "[data-cat=tarjetas] .piezas", *ajuste("tarjetas"), angosta=True),
    Pantalla("ajustes", "ajustes-pieza-abierta", "[data-cat=tarjetas] .elegida", *ajuste("tarjetas"), "[data-zona=inicio] [data-id=ram] .nombre", angosta=True),
    Pantalla("ajustes", "ajustes-agregar-pieza", "#modal .catalogo", *ajuste("tarjetas"), "[data-agregar=inicio]", angosta=True),
    Pantalla("ajustes", "ajustes-agregar-arriba", "#modal .catalogo", *ajuste("barras"), "[data-agregar=arriba]"),
    Pantalla("ajustes", "ajustes-botones", "[data-cat=botones] .fila-item", *ajuste("botones"), botones=BOTONES, angosta=True),
    Pantalla("ajustes", "ajustes-crear-boton", VENTANA, *ajuste("botones"), "[data-cat=botones] .pie-cat .btn"),
    Pantalla("ajustes", "ajustes-franja-un-dato", "#franja .franja-datos", piezas(abajo=["hace"]), *ajuste("barras")),
    Pantalla("ajustes", "ajustes-barra-vacia", "#tituloPag", piezas(arriba=[], abajo=[]), *ajuste("barras"), angosta=True),
    Pantalla("ajustes", "ajustes-temas", ".temas-lista .tema-op", *ajuste("temas"), angosta=True),
    Pantalla("ajustes", "ajustes-tema-puesto", ".tema-op:nth-child(2)", poner_tema, *ajuste("temas"), angosta=True),
    Pantalla("ajustes", "ajustes-tema-malo", "[data-cat=temas] .error-campo", *ajuste("temas"), subir("temas", "x.blocktheme", "application/json", b'{"blockhost": "tema", "version": 2, "nombre": "Uno", "gustos": {"fondo": "rayas"}}')),
    Pantalla("ajustes", "ajustes-usar-tema", "#modal .trae-tema", *ajuste("temas"), subir("temas", "x.blocktheme", "application/json", TEMA_DE_OTRO), angosta=True),
    Pantalla("ajustes", "ajustes-guardar-tema", "#modal .campo", *ajuste("temas"), "[data-cat=temas] .pie-cat .btn:last-child", "#modal .interruptor", botones=BOTONES, angosta=True),
    Pantalla("ajustes", "ajustes-botones-por-revisar", ".por-revisar", poner_tema, *ajuste("botones"), botones=BOTONES, angosta=True),
    Pantalla("ajustes", "acerca-al-dia", "[data-act=aldia]", "#verApp", angosta=True),
    Pantalla("ajustes", "acerca-nueva", "[data-act=nueva]", "#verApp", actualizacion="preguntar", angosta=True),
    Pantalla("ajustes", "acerca-bajando", "[data-act=bajando]", "#verApp", actualizacion="descargando"),
    Pantalla("ajustes", "acerca-lista", "[data-act=lista]", "#verApp", actualizacion="lista"),
    Pantalla("ajustes", "acerca-fallo", "[data-act=fallo]", "#verApp", actualizacion="error"),
    Pantalla("ajustes", "acerca-manual", "[data-act=manual]", "#verApp", actualizacion="manual"),
    Pantalla("ajustes", "ajustes-chat", "[data-cat=chat] input", *ajuste("chat")),
    Pantalla("ajustes", "ajustes-avisos", ".avisos-tabla", *ajuste("avisos"), discord=True, angosta=True),
    Pantalla("ajustes", "ajustes-avisos-sin-discord", ".avisos-tabla", *ajuste("avisos"), modo="agente", angosta=True),
    Pantalla("ajustes", "ajustes-cerrar", "[data-cat=cerrar] .segmentos", *ajuste("cerrar"), angosta=True),
    Pantalla("ajustes", "ajustes-cerrar-windows-lo-apago", "[data-cat=cerrar] .alerta.AVISO", con_reloj(x="reloj", inicio=True, apagado_en_windows=True), *ajuste("cerrar"), modo="agente"),
    Pantalla("ajustes", "pregunta-al-cerrar", VENTANA + " .chk", tocar_la_x, angosta=True),
    Pantalla("ajustes", "ajustes-sesion", "[data-cat=sesion] .pie-cat", *ajuste("sesion")),
    Pantalla("ajustes", "ajustes-sesion-linux", "[data-cat=sesion] .pie-cat", *ajuste("sesion"), modo="remoto"),
    Pantalla("ajustes", "ajustes-energia", "[data-cat=energia] .ctl-boton", *ajuste("energia"), modo="remoto"),
    Pantalla("ajustes", "ajustes-dormido", ".fila-dormido", *ajuste("dormido"), modo="remoto"),
    Pantalla("ajustes", "ajustes-horarios", "[data-cat=horarios] .fila-item", *ajuste("horarios"), angosta=True),
    Pantalla("ajustes", "ajustes-horarios-linux", "[data-cat=horarios] .alerta.AVISO", *ajuste("horarios"), modo="remoto"),
    Pantalla("ajustes", "ajustes-horarios-vacio", "[data-cat=horarios] .lista-filas", *ajuste("horarios"), vacio=True),
    Pantalla("ajustes", "ajustes-horarios-mensaje", VENTANA, *ajuste("horarios"), "[data-cat=horarios] .pie-cat .btn"),
    Pantalla("ajustes", "ajustes-horarios-parados", "[data-cat=horarios] .alerta.AVISO .btn", *ajuste("horarios"), modo="local"),
    Pantalla("ajustes", "ajustes-bedrock", "[data-cat=bedrock] .opcion-pc", *CELULAR),
    Pantalla("ajustes", "ajustes-bedrock-puesto", "[data-cat=bedrock] .opcion-pc", *CELULAR, "[data-cat=bedrock] summary", angosta=True, bedrock=BEDROCK),
    Pantalla("ajustes", "ajustes-bedrock-avisos", "[data-cat=bedrock] .alerta.INFO", *CELULAR, modo="remoto", bedrock={**BEDROCK, "abierto": False, "novedad": True}),
    Pantalla("ajustes", "ajustes-bedrock-no", "[data-cat=bedrock] .alerta.AVISO", *CELULAR, tipo="vanilla"),
    Pantalla("ajustes", "ajustes-ram", ".ram-consejo", *ajuste("ram"), angosta=True),
    Pantalla("ajustes", "ajustes-mundo", "#pag-reglas .ajustes-rejilla select", menu("ajustes"), "#pag-ajustes .categoria[data-cat=juego]", angosta=True),
    Pantalla("ajustes", "ajustes-mundo-malo", ".error-campo", menu("ajustes"), "#pag-ajustes .categoria[data-cat=juego]", ("[data-ajuste=max-players]", "0"), "#pag-reglas .pie-cat .btn:last-child", angosta=True),
    Pantalla("ajustes", "ajustes-mundo-imagen", VENTANA, *ajuste("identidad"), "[data-cat=identidad] .fila-icono .btn:has(.icono)"),
    Pantalla("ajustes", "ajustes-experto", "[data-cat=todos]", *ajuste("todos"), avanzado=True, angosta=True),
    Pantalla("ajustes", "ajustes-todos", ".todos-ajustes .fila-item", *ajuste("todos"), avanzado=True, angosta=True),
    Pantalla("ajustes", "ajustes-loader", "[data-cat=loader] .ajustes-rejilla", *ajuste("loader"), modo="remoto", avanzado=True, fabric_viejo=True),
    Pantalla("ajustes", "ajustes-rendimiento", "#pag-rendimiento .detalle .cmdbox", *ajuste("rendimiento"), "#pag-rendimiento tbody tr", modo="remoto", angosta=True, avanzado=True),
    Pantalla("ajustes", "ajustes-seguridad", "#pag-seguridad .alerta", *ajuste("seguridad"), "#pag-seguridad summary", modo="remoto"),
    Pantalla("ajustes", "ajustes-seguridad-windows", "#pag-seguridad .alerta.AVISO .btn", *ajuste("seguridad"), angosta=True),
    Pantalla("ajustes", "ajustes-pin", VENTANA, *ajuste("seguridad"), "#cajaPin .btn"),
    Pantalla("entrada", "pin", "#formPin", pin="4821", angosta=True),
    Pantalla("ajustes", "ajustes-pc", ".opcion-pc", *ajuste("pc")),
    Pantalla("ajustes", "ajustes-dormido-windows", ".fila-dormido", *ajuste("dormido")),
    Pantalla("ajustes", "ajustes-loader-windows", "[data-cat=loader] .ajustes-rejilla", *ajuste("loader"), avanzado=True),
    Pantalla("ajustes", "ajustes-rendimiento-windows", "#pag-rendimiento .detalle .cmdbox", *ajuste("rendimiento"), "#pag-rendimiento tbody tr", avanzado=True),
    Pantalla("ajustes", "ajustes-otras", "[data-cat=otras] .fila-item", menu("ayudantes"), modo="agente"),
    Pantalla("ajustes", "ajustes-otras-quien", "#bitacora .fila-item", menu("ayudantes"), modo="agente", angosta=True),
    Pantalla("ajustes", "ayudantes-pausa", "[data-cat=otras] .pill.aviso", menu("ayudantes"), "[data-pc=b2] .btn.gris", modo="agente", angosta=True),
    Pantalla("ajustes", "ayudantes-dejar", "#miAcceso .btn", *ajuste("sesion"), modo="agente", permiso="ayudante", angosta=True),
    Pantalla("ajustes", "ajustes-ayudante", "#pag-ajustes .categorias", menu("ajustes"), modo="agente", permiso="ayudante"),
    Pantalla("inicio", "inicio-lento", "#pag-inicio .alerta.AVISO .btn", fluidez="lento", angosta=True),
    Pantalla("ajustes", "ajustes-rendimiento-justo", "#pag-rendimiento .alerta.AVISO .btn", *ajuste("rendimiento"), modo="remoto", fluidez="justo", avanzado=True),
    Pantalla("invitar", "invitar-cerrada", "#otraCasa .pie-cat .btn", INVITAR, vacio=True, angosta=True),
    Pantalla("invitar", "invitar-abierta", "#otraCasa .camino.entera", INVITAR, paso="abierto"),
    Pantalla("invitar", "invitar-por-que", "#pag-invitar .alerta.AVISO .btn", INVITAR, ("#porQue input", "Beto_99"), "#porQue .btn", paso="abierto", angosta=True),
    Pantalla("invitar", "invitar-modpack", "#paraJugar .fila-dir", INVITAR, con_modpack=True, angosta=True),
    Pantalla("invitar", "invitar-afuera", "#desdeAfuera .alerta.AVISO", INVITAR, "#desdeAfuera .btn", "#modal .botones .btn:last-child", paso="abierto", afuera="no", angosta=True),
    Pantalla("invitar", "invitar-afuera-permiso", VENTANA, INVITAR, "#desdeAfuera .btn", paso="abierto"),
    Pantalla("inicio", "inicio-direccion-nueva", "#bannerCambio", paso="abierto", casa_antes="203.0.113.5", angosta=True),
    Pantalla("invitar", "invitar-nombre-fijo", "#pasosFijo .fila-tunel", INVITAR, "#otraCasa .mas-detalles summary", paso="abierto", angosta=True),
    Pantalla("invitar", "invitar-nombre-fijo-dynu", "#pasosFijo .paso-tunel:nth-child(4)", INVITAR, "#otraCasa .mas-detalles summary", "#tab-dynu", paso="abierto"),
    Pantalla("invitar", "invitar-nombre-fijo-malo", "#otraCasa .alerta.AVISO", INVITAR, paso="abierto", fijo=FIJO_MALO, angosta=True),
    Pantalla("invitar", "invitar-revisar-mods", "#modal .mod-jugador", INVITAR, "#paraJugar .fila-corregir .btn", paso="abierto", angosta=True),
    Pantalla("invitar", "invitar-paquete", "#paqueteAmigos .ayuda-pasos", INVITAR, "#paqueteAmigos .btn", paso="abierto", angosta=True),
    *(Pantalla("invitar", "invitar-red-" + estado.replace("_", "-"), "#otraCasa .parada.no", INVITAR, paso=estado, vacio=True, angosta=True)
      for estado in ("cerrado", "proveedor", "dos_routers", "sin_internet", "ocupado", "sin_router")),
    Pantalla("invitar", "invitar-red-otra", "#otraCasa .parada.no", INVITAR, paso="ocupado", libre="25566", vacio=True, angosta=True),
    Pantalla("invitar", "invitar-tunel-instalar", ".pasos-tunel .btn.solo-dueno", INVITAR, USAR_TUNEL, paso="proveedor", instalable=True, vacio=True, angosta=True),
    Pantalla("invitar", "invitar-tunel-malo", ".error-campo", INVITAR, USAR_TUNEL, (".fila-tunel input", "hola"), ".fila-tunel .btn", paso="sin_router", vacio=True, angosta=True),
    Pantalla("invitar", "invitar-tunel", ".pasos-tunel", INVITAR, USAR_TUNEL, paso="sin_router", vacio=True, angosta=True),
    Pantalla("invitar", "invitar-celular", "#panelInvitar .qr", *CELULAR, bedrock=BEDROCK, angosta=True),
    Pantalla("invitar", "invitar-celular-apagado", "[data-cat=bedrock] .opcion-pc input", *CELULAR),
    Pantalla("invitar", "invitar-celular-no", "#panelInvitar .alerta.AVISO", *CELULAR, tipo="vanilla"),
    Pantalla("invitar", "invitar-celular-tunel", ".pasos-tunel", *CELULAR, USAR_TUNEL, paso="sin_router", vacio=True, bedrock=BEDROCK, angosta=True),
    Pantalla("inicio", "inicio-solo-mirar", "#miPermiso", modo="agente", permiso="mirar"),
    Pantalla("ajustes", "ajustes-otras-red", "[data-cat=otras] .alerta.AVISO", menu("ayudantes"), modo="agente", otra_red=True),
    Pantalla("ajustes", "ajustes-otras-permiso", VENTANA + " .medida .interruptor", menu("ayudantes"), "[data-cat=otras] .pie-cat .btn:last-child", "#modal [data-permiso=medida]", modo="agente", angosta=True),
    Pantalla("ajustes", "ajustes-otras-codigo", VENTANA + " .codigo", menu("ayudantes"), "[data-cat=otras] .pie-cat .btn:last-child", "#modal .botones .btn:last-child", modo="agente"),
    Pantalla("ajustes", "ayudantes-pide", VENTANA + " .fila-item", menu("ayudantes"), "[data-cat=otras] .pie-cat .btn:last-child", "#modal .botones .btn:last-child", modo="agente", pide=True, angosta=True),
    Pantalla("ajustes", "ayudantes-pide-esquina", "#bannerPide .btn", modo="agente", pide=True, angosta=True),
    Pantalla("ajustes", "ayudantes-otra-casa", "#desdeOtraCasa .alerta.AVISO", menu("ayudantes"), modo="agente", privada=True, angosta=True),
    Pantalla("ajustes", "ayudantes-otra-casa-pasos", VENTANA + " .paso-tunel.hecho", menu("ayudantes"), "#desdeOtraCasa .btn", modo="agente", privada=True, angosta=True),
    Pantalla("ajustes", "ayudantes-vencida", "[data-cat=otras] .pill.aviso", menu("ayudantes"), modo="agente", vencida=True),
    Pantalla("ajustes", "ayudantes-medida", "#miPermiso", menu("ajustes"), modo="agente", permiso="medida", medida=("horarios", "consola")),
    # ---- el asistente Crear servidor
    Pantalla("crear", "crear-tipo", ".inst-jugar", servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "crear-modpack", ".c-tienda", CON_MODPACK, servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "cambiar-version", ".version-grupo", *ajuste("version"), "[data-cat=version] .ctl-boton", angosta=True, fabric_viejo=True),
    Pantalla("crear", "crear-traer", ".inst-herr", TRAER, servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "crear-traer-listo", "#traerConfio", TRAER, ".inst-herr .btn.gris", servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "crear-modpack-listo", ".inst-pack", CON_MODPACK, ".c-tienda .btn", "#pag-instalar summary", servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "crear-listo", ".inst-resumen .pill", *CON_PLUGINS, "#instEula", servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "crear-version", ".inst-ver.elegido", *CON_PLUGINS, "#pag-instalar summary", servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "crear-sin-internet", ".alerta.AVISO .btn", *CON_PLUGINS, servidor="sin crear", vacio=True, sin_internet=True),
    Pantalla("crear", "crear-version-fabric", ".inst-dos select", *CON_MODS, "#pag-instalar summary", servidor="sin crear", vacio=True),
    Pantalla("crear", "crear-opciones", ".ram-numero", *CON_PLUGINS, "#pag-instalar details:last-of-type summary", servidor="sin crear", vacio=True, angosta=True),
    Pantalla("crear", "crear-otro", ".inst-eula", *ajuste("version"), pc_de_uno_solo, "[data-cat=version] .ctl-boton:nth-child(2)", *CON_PLUGINS),
    Pantalla("crear", "crear-progreso", ".barra-instalar", servidor="creando", vacio=True),
)


# ---------------------------------------------------------------- las pruebas
class ConNavegador(unittest.TestCase):
    navegador = None

    def setUp(self):
        if ConNavegador.navegador is None:
            try:
                ConNavegador.navegador = Navegador()
                unittest.addModuleCleanup(ConNavegador.navegador.cerrar)
            except SinNavegador as e:
                if os.environ.get("CI"):
                    self.fail(str(e))
                self.skipTest(str(e))

    def revisar(self, pantallas, carpeta, tema, idioma, **abrir):
        """Una prueba por pantalla: si una falla, las demas se revisan igual."""
        self.assertTrue(pantallas)
        for x in pantallas:
            with self.subTest(pantalla=x.nombre, tema=tema, idioma=idioma), Panel(**x.panel) as panel, \
                    self.navegador.abrir(panel, tema, idioma, **abrir) as g:
                try:
                    x.llegar(g)
                finally:
                    g.capturar(os.path.join(CAPTURAS, carpeta, x.nombre))      # tambien si fallo: ayuda a ver por que
                self.assertEqual(g.problemas(), [])
                if idioma == "es" and not x.avanzado:
                    self.assertEqual(palabras_tecnicas(g.texto()), [], "en modo simple no se habla asi: docs/TEXTOS.md")


# las zonas largas van en tandas: en una PC lenta (las de GitHub) una sola prueba con todas pasa del limite de tiempo
TANDAS = {"inicio": 3, "contenido": 3, "ajustes": 5, "invitar": 2, "angosta": 6}


def tanda(zona, n):
    """La parte `n` (desde 1) de las pantallas de una zona; "angosta" son las que tambien se ven en la ventana chica."""
    return [x for x in PANTALLAS if (x.angosta if zona == "angosta" else x.zona == zona)][n - 1::TANDAS.get(zona, 1)]


def pruebas_de(zona):
    return [f"{zona}_{n}" for n in range(1, TANDAS[zona] + 1)] if zona in TANDAS else [zona]


class PruebaPantallas(ConNavegador):
    """Una prueba por tema, idioma y zona: `revisar.py` corre cada una en su proceso."""

    def zona(self, tema, idioma, zona, n=1):
        self.revisar(tanda(zona, n), f"{tema}-{idioma}", tema, idioma)

    def test_oscuro_es_entrada(self): self.zona("oscuro", "es", "entrada")
    def test_oscuro_es_inicio_1(self): self.zona("oscuro", "es", "inicio", 1)
    def test_oscuro_es_inicio_2(self): self.zona("oscuro", "es", "inicio", 2)
    def test_oscuro_es_inicio_3(self): self.zona("oscuro", "es", "inicio", 3)
    def test_oscuro_es_contenido_1(self): self.zona("oscuro", "es", "contenido", 1)
    def test_oscuro_es_contenido_2(self): self.zona("oscuro", "es", "contenido", 2)
    def test_oscuro_es_contenido_3(self): self.zona("oscuro", "es", "contenido", 3)
    def test_oscuro_es_ajustes_1(self): self.zona("oscuro", "es", "ajustes", 1)
    def test_oscuro_es_ajustes_2(self): self.zona("oscuro", "es", "ajustes", 2)
    def test_oscuro_es_ajustes_3(self): self.zona("oscuro", "es", "ajustes", 3)
    def test_oscuro_es_ajustes_4(self): self.zona("oscuro", "es", "ajustes", 4)
    def test_oscuro_es_ajustes_5(self): self.zona("oscuro", "es", "ajustes", 5)
    def test_oscuro_es_crear(self): self.zona("oscuro", "es", "crear")
    def test_claro_es_entrada(self): self.zona("claro", "es", "entrada")
    def test_claro_es_inicio_1(self): self.zona("claro", "es", "inicio", 1)
    def test_claro_es_inicio_2(self): self.zona("claro", "es", "inicio", 2)
    def test_claro_es_inicio_3(self): self.zona("claro", "es", "inicio", 3)
    def test_claro_es_contenido_1(self): self.zona("claro", "es", "contenido", 1)
    def test_claro_es_contenido_2(self): self.zona("claro", "es", "contenido", 2)
    def test_claro_es_contenido_3(self): self.zona("claro", "es", "contenido", 3)
    def test_claro_es_ajustes_1(self): self.zona("claro", "es", "ajustes", 1)
    def test_claro_es_ajustes_2(self): self.zona("claro", "es", "ajustes", 2)
    def test_claro_es_ajustes_3(self): self.zona("claro", "es", "ajustes", 3)
    def test_claro_es_ajustes_4(self): self.zona("claro", "es", "ajustes", 4)
    def test_claro_es_ajustes_5(self): self.zona("claro", "es", "ajustes", 5)
    def test_claro_es_crear(self): self.zona("claro", "es", "crear")
    def test_oscuro_en_entrada(self): self.zona("oscuro", "en", "entrada")
    def test_oscuro_en_inicio_1(self): self.zona("oscuro", "en", "inicio", 1)
    def test_oscuro_en_inicio_2(self): self.zona("oscuro", "en", "inicio", 2)
    def test_oscuro_en_inicio_3(self): self.zona("oscuro", "en", "inicio", 3)
    def test_oscuro_en_contenido_1(self): self.zona("oscuro", "en", "contenido", 1)
    def test_oscuro_en_contenido_2(self): self.zona("oscuro", "en", "contenido", 2)
    def test_oscuro_en_contenido_3(self): self.zona("oscuro", "en", "contenido", 3)
    def test_oscuro_en_ajustes_1(self): self.zona("oscuro", "en", "ajustes", 1)
    def test_oscuro_en_ajustes_2(self): self.zona("oscuro", "en", "ajustes", 2)
    def test_oscuro_en_ajustes_3(self): self.zona("oscuro", "en", "ajustes", 3)
    def test_oscuro_en_ajustes_4(self): self.zona("oscuro", "en", "ajustes", 4)
    def test_oscuro_en_ajustes_5(self): self.zona("oscuro", "en", "ajustes", 5)
    def test_oscuro_en_crear(self): self.zona("oscuro", "en", "crear")
    def test_claro_en_entrada(self): self.zona("claro", "en", "entrada")
    def test_claro_en_inicio_1(self): self.zona("claro", "en", "inicio", 1)
    def test_claro_en_inicio_2(self): self.zona("claro", "en", "inicio", 2)
    def test_claro_en_inicio_3(self): self.zona("claro", "en", "inicio", 3)
    def test_claro_en_contenido_1(self): self.zona("claro", "en", "contenido", 1)
    def test_claro_en_contenido_2(self): self.zona("claro", "en", "contenido", 2)
    def test_claro_en_contenido_3(self): self.zona("claro", "en", "contenido", 3)
    def test_claro_en_ajustes_1(self): self.zona("claro", "en", "ajustes", 1)
    def test_claro_en_ajustes_2(self): self.zona("claro", "en", "ajustes", 2)
    def test_claro_en_ajustes_3(self): self.zona("claro", "en", "ajustes", 3)
    def test_claro_en_ajustes_4(self): self.zona("claro", "en", "ajustes", 4)
    def test_claro_en_ajustes_5(self): self.zona("claro", "en", "ajustes", 5)
    def test_claro_en_crear(self): self.zona("claro", "en", "crear")

    def test_oscuro_es_invitar_1(self): self.zona("oscuro", "es", "invitar", 1)
    def test_oscuro_es_invitar_2(self): self.zona("oscuro", "es", "invitar", 2)
    def test_claro_es_invitar_1(self): self.zona("claro", "es", "invitar", 1)
    def test_claro_es_invitar_2(self): self.zona("claro", "es", "invitar", 2)
    def test_oscuro_en_invitar_1(self): self.zona("oscuro", "en", "invitar", 1)
    def test_oscuro_en_invitar_2(self): self.zona("oscuro", "en", "invitar", 2)
    def test_claro_en_invitar_1(self): self.zona("claro", "en", "invitar", 1)
    def test_claro_en_invitar_2(self): self.zona("claro", "en", "invitar", 2)

    def test_ventana_angosta_es_1(self): self.angosta("es", 1)
    def test_ventana_angosta_es_2(self): self.angosta("es", 2)
    def test_ventana_angosta_es_3(self): self.angosta("es", 3)
    def test_ventana_angosta_es_4(self): self.angosta("es", 4)
    def test_ventana_angosta_es_5(self): self.angosta("es", 5)
    def test_ventana_angosta_es_6(self): self.angosta("es", 6)
    def test_ventana_angosta_en_1(self): self.angosta("en", 1)
    def test_ventana_angosta_en_2(self): self.angosta("en", 2)
    def test_ventana_angosta_en_3(self): self.angosta("en", 3)
    def test_ventana_angosta_en_4(self): self.angosta("en", 4)
    def test_ventana_angosta_en_5(self): self.angosta("en", 5)
    def test_ventana_angosta_en_6(self): self.angosta("en", 6)

    def angosta(self, idioma, n):
        self.revisar(tanda("angosta", n), f"angosta-{idioma}", "oscuro", idioma, tamano=ANGOSTA)


class PruebaMasIdiomas(ConNavegador):
    """Los demas idiomas de la LISTA de idiomas.js, en un solo tema: aqui importa que nada se desborde."""

    def zona(self, zona, n=1):
        for idioma in MAS_IDIOMAS:
            self.revisar(tanda(zona, n), f"oscuro-{idioma}", "oscuro", idioma)

    def test_entrada(self): self.zona("entrada")
    def test_inicio_1(self): self.zona("inicio", 1)
    def test_inicio_2(self): self.zona("inicio", 2)
    def test_inicio_3(self): self.zona("inicio", 3)
    def test_contenido_1(self): self.zona("contenido", 1)
    def test_contenido_2(self): self.zona("contenido", 2)
    def test_contenido_3(self): self.zona("contenido", 3)
    def test_ajustes_1(self): self.zona("ajustes", 1)
    def test_ajustes_2(self): self.zona("ajustes", 2)
    def test_ajustes_3(self): self.zona("ajustes", 3)
    def test_ajustes_4(self): self.zona("ajustes", 4)
    def test_ajustes_5(self): self.zona("ajustes", 5)
    def test_crear(self): self.zona("crear")
    def test_invitar_1(self): self.zona("invitar", 1)
    def test_invitar_2(self): self.zona("invitar", 2)

    def test_ventana_angosta_1(self): self.angosta(1)
    def test_ventana_angosta_2(self): self.angosta(2)
    def test_ventana_angosta_3(self): self.angosta(3)
    def test_ventana_angosta_4(self): self.angosta(4)
    def test_ventana_angosta_5(self): self.angosta(5)
    def test_ventana_angosta_6(self): self.angosta(6)

    def angosta(self, n):
        for idioma in MAS_IDIOMAS:
            self.revisar(tanda("angosta", n), f"angosta-{idioma}", "oscuro", idioma, tamano=ANGOSTA)


class PruebaTabla(unittest.TestCase):
    def test_ninguna_pantalla_se_queda_sin_abrir(self):
        for zona in {x.zona for x in PANTALLAS} | {"angosta"}:
            partes = [x for n in range(1, TANDAS.get(zona, 1) + 1) for x in tanda(zona, n)]
            self.assertCountEqual(partes, [x for x in PANTALLAS if zona in (x.zona, "angosta" if x.angosta else "")])
            for nombre in pruebas_de(zona):
                hay = [(PruebaMasIdiomas, nombre), *((PruebaPantallas, f"{t}_{i}_{nombre}") for t in ("oscuro", "claro") for i in CON_DOS_TEMAS)]
                if zona == "angosta":
                    hay = [(PruebaMasIdiomas, f"ventana_{nombre}"), *((PruebaPantallas, f"ventana_angosta_{i}_{nombre.split('_')[1]}") for i in CON_DOS_TEMAS)]
                for clase, prueba in hay:
                    self.assertTrue(hasattr(clase, f"test_{prueba}"), f"falta test_{prueba}")
        nombres = [x.nombre for x in PANTALLAS]
        self.assertEqual(len(nombres), len(set(nombres)), "dos pantallas con el mismo nombre se pisan la captura")


class PruebaDetector(ConNavegador):
    """Las revisiones notan los fallos de verdad, y el backend falso anota lo que manda la interfaz."""

    def test_nota_lo_que_esta_mal(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(g.problemas(), [])
            g.p.evaluate("""() => {
              setTimeout(() => { throw new Error("roto a proposito"); });
              console.error("aviso a proposito");
              fetch("/no-existe");
              const d = document.createElement("div"); d.textContent = "Vida: undefined"; d.style.width = "3000px";
              const t = document.createElement("div"); t.innerHTML = "<h2>Como se entra</h2><p>Se entra</p><h2>Como entrar</h2>";
              const u = document.createElement("div"); u.innerHTML = "<section class='tarjeta'>Una</section><section class='tarjeta'>Otra</section>";
              document.querySelector("#pag-inicio").append(d, t, u); }""")
            g.quieta()
            malos = "\n".join(g.problemas())
        for parte in ("roto a proposito", "aviso a proposito", "respuesta 403 en /no-existe", "Vida: undefined", "se sale a lo ancho", "dos titulos dicen lo mismo", "el subtitulo repite su titulo",
                      "dos tarjetas pegadas, sin espacio: Una"):
            self.assertIn(parte, malos)

    def test_lo_que_manda_la_interfaz_llega_al_backend(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(".hero [data-foco=prender-apagar]")
            self.assertEqual(panel.enviadas("/api/accion"), [])           # todavia pregunta
            g.tocar("#modal .botones .btn:last-child")
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "servicio", "nombre": "minecraft", "accion": "stop"}])
            self.assertEqual(panel.servidor, "apagado")

    def test_un_error_del_servidor_se_le_dice_a_la_persona(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            panel.fallar("/api/respaldos", 500, "No se pudo leer el disco")
            g.esperados.add("/api/respaldos")
            g.tocar(menu("deshacer"))
            g.p.locator(".aviso.mal", has_text="No se pudo leer el disco").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_dos_capturas_de_lo_mismo_son_iguales(self):
        with tempfile.TemporaryDirectory() as tmp:
            # la primera vez que Chrome dibuja el icono del servidor redondea distinto unos puntitos (5 de 255): esa no cuenta
            for vez in ("primera", "a", "b"):
                with Panel() as panel, self.navegador.abrir(panel) as g:
                    g.capturar(os.path.join(tmp, vez, "inicio"))
            self.assertEqual(comparar(os.path.join(tmp, "a"), os.path.join(tmp, "b")), [])
            with Panel(servidor="apagado") as panel, self.navegador.abrir(panel) as g:
                g.capturar(os.path.join(tmp, "b", "inicio"))
            self.assertIn(("inicio.png", "cambio"), comparar(os.path.join(tmp, "a"), os.path.join(tmp, "b")))


if __name__ == "__main__":
    unittest.main()
