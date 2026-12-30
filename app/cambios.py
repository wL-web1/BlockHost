"""Cambios que necesitan reiniciar el servidor: se aplican juntos con un solo reinicio y, si no prende, se deshacen.

Como se hace y se deshace cada uno esta en pasos.py; el diario para no dejar nada a medias, en diario.py.
"""
import base64
import contextlib
import os
import re
import secrets
import struct
import threading
import time

import diario
import espera_lista
import perfil
import progreso
from consolas import se_puede
from crear import mirar_pausa, recuperar_guardado, recuperar_reemplazo
from lugar import EN_USO
from nucleo import (
    AJUSTES_OK, DATOS, JAR_OK, MODOS_JUEGO, MUNDO_OK, NOMBRE_OK, OPCION_RARA, OPERACION, SEMILLA_OK, SLUG_OK, TIPOS_MUNDO, anotar, cargar,
    guardar,
    para_la_persona,
)
from ordenes import _avisar, _errores_log, _gm, _lista_agregar, _lista_quitar, _mc, _rcon, _texto_errores, servidor_arranca
from pasos import _poner_props, aplicar_paso, deshacer_paso, guardar_listas_nuevas
from sesiones import SESION, _winsrv


# Se pueden aplicar ahora, cuando no haya nadie conectado, o dejarlos pendientes hasta que se pulse un boton.
# Varios cambios pendientes se aplican juntos con UN solo reinicio. Si el servidor no prende, se deshace todo.
PENDIENTES_F = os.path.join(DATOS, "pendientes.json")
PEND_LOCK = threading.Lock()
BORRADO_OK = re.compile(r"\d{10}-[A-Za-z0-9_\-]{1,40}")          # un mundo en la papelera (minipc/perfil.py)
CON_REINICIO = ("mundo_crear", "mundo_cambiar", "mundo_renombrar_activo", "ajustes_servidor", "ajustes_todos",
                "mod_estado", "mods_apagar", "mod_instalar", "mods_actualizar", "mods_restaurar", "loader_actualizar", "icono_servidor", "memoria_servidor", "bedrock")
# cambios que pueden impedir que el servidor prenda: si falla el arranque, se prueba sin ellos
RIESGOSOS = ("ajustes_todos", "mod_estado", "mods_apagar", "mod_instalar", "mods_actualizar", "mods_restaurar", "loader_actualizar", "memoria_servidor", "bedrock")
MAX_POR_SEPARADO = 4             # cuantos se prueban a quitar de uno en uno: cada intento es prender el servidor
LIMITE_PROBANDO_S = 900
MAX_RECUPERAR = 3                # veces que se intenta deshacer un cambio cortado antes de darlo por perdido
COLOR, MOTD_MAX = re.compile("§[0-9a-fk-or]", re.I), 400       # igual que en minipc/mundos_mods.py
CLAVE_LIBRE = re.compile(r"[a-z0-9][a-z0-9.-]{0,60}")
REVISAR_YA = threading.Event()   # alguien acaba de entrar: vigilar_pendientes no espera a su siguiente vuelta
ESTADO_CAMBIOS = {"aplicando": None, "ultimo": None}


def _nombre_mundo(v):
    if not (isinstance(v, str) and MUNDO_OK.match(v)):
        raise ValueError("Ese nombre no sirve. Usa letras, números, - o _, sin espacios ni acentos.")
    return v


def _motd_ok(v):
    letras = COLOR.sub("", v)          # los colores (§6) no cuentan como letras
    return len(letras) < 60 and "§" not in letras


def validar_cambio(tipo, d):
    """Revisa los datos y devuelve (datos limpios, descripcion para la lista de pendientes)."""
    if tipo == "mundo_crear":
        nombre = _nombre_mundo(d.get("nombre"))
        tipo_m, semilla = d.get("tipo_mundo") or "normal", (d.get("semilla") or "").strip()
        lista = d.get("lista") or "copiar"
        if tipo_m not in TIPOS_MUNDO or not (isinstance(semilla, str) and SEMILLA_OK.match(semilla)) or lista not in ("copiar", "vacia"):
            raise ValueError("La semilla solo puede tener letras, números, espacios o _.")
        return {"nombre": nombre, "tipo_mundo": tipo_m, "semilla": semilla, "lista": lista}, f"Crear el mundo '{nombre}' y jugarlo"
    if tipo == "mundo_cambiar":
        nombre = _nombre_mundo(d.get("nombre"))
        return {"nombre": nombre}, f"Cambiar al mundo '{nombre}'"
    if tipo == "mundo_renombrar_activo":
        a, b = _nombre_mundo(d.get("nombre")), _nombre_mundo(d.get("nuevo"))
        return {"nombre": a, "nuevo": b}, f"Cambiar el nombre del mundo '{a}' a '{b}'"
    if tipo == "ajustes_servidor":
        cambios = d.get("cambios")
        if not isinstance(cambios, dict) or not 0 < len(cambios) <= 20:
            raise ValueError("No hay nada que cambiar.")
        for k, v in cambios.items():
            limite = {"resource-pack": 500, "motd": MOTD_MAX}.get(k, 60)
            if k not in AJUSTES_OK or not isinstance(v, str) or len(v) > limite or "\n" in v or "\r" in v or k == "motd" and not _motd_ok(v):
                raise ValueError(f"El ajuste {k} no se puede guardar así. Revisa lo que escribiste.")
        if "resource-pack" in cambios:
            titulo = d.get("titulo") if isinstance(d.get("titulo"), str) and len(d.get("titulo")) <= 80 else ""
            desc = f"Poner el paquete de texturas {titulo}".strip() if cambios["resource-pack"] else "Quitar el paquete de texturas"
            return {"cambios": cambios}, desc
        return {"cambios": cambios}, "Ajustes: " + ", ".join(f"{k}={COLOR.sub('', v)}" for k, v in cambios.items())
    if tipo == "ajustes_todos":          # modo experto; cual se puede y con que valor lo decide mundos_mods.py, que ve el archivo
        cambios = d.get("cambios")
        if not isinstance(cambios, dict) or not 0 < len(cambios) <= 100:
            raise ValueError("No hay nada que cambiar.")
        for k, v in cambios.items():
            if not CLAVE_LIBRE.fullmatch(k) or not isinstance(v, str) or len(v) > 500 or not v.isprintable():
                raise ValueError(f"El ajuste {k} no se puede guardar así. Revisa lo que escribiste.")
        return {"cambios": cambios}, "Ajustes: " + ", ".join(f"{k}={COLOR.sub('', v)}" for k, v in cambios.items())
    if tipo == "mod_estado":
        archivo, acc = d.get("archivo"), d.get("accion")
        if not (isinstance(archivo, str) and JAR_OK.match(archivo)) or acc not in ("activar", "desactivar"):
            raise ValueError("Ese archivo no es válido. Elige otro de la lista.")
        return {"archivo": archivo, "accion": acc}, f"{acc.capitalize()} el {_clase(d)} {archivo}"
    if tipo == "mods_apagar":          # los que no dejan prender, todos en un solo cambio
        archivos = d.get("archivos")
        if not isinstance(archivos, list) or not 0 < len(archivos) <= 200 or not all(isinstance(a, str) and JAR_OK.match(a) for a in archivos):
            raise ValueError("Ese archivo no es válido. Elige otro de la lista.")
        return {"archivos": archivos}, f"Desactivar el mod {archivos[0]}" if len(archivos) == 1 else f"Desactivar {len(archivos)} mods"
    if tipo == "mod_instalar":
        slug = d.get("slug")
        if not (isinstance(slug, str) and SLUG_OK.match(slug)):
            raise ValueError("Eso no se puede instalar desde aquí. Búscalo otra vez en Contenido.")
        titulo = d.get("titulo") if isinstance(d.get("titulo"), str) and len(d.get("titulo")) <= 80 else slug
        return {"slug": slug}, f"Instalar el {_clase(d)} {titulo}"
    if tipo == "mods_actualizar":
        archivos = d.get("archivos")
        if not isinstance(archivos, list) or not 0 < len(archivos) <= 200 or not all(isinstance(a, str) and JAR_OK.match(a) for a in archivos):
            raise ValueError("No hay nada que actualizar.")
        clase = _clase(d)
        return {"archivos": archivos}, f"Actualizar el {clase} {archivos[0]}" if len(archivos) == 1 else f"Actualizar {len(archivos)} {clase}s"
    if tipo == "mods_restaurar":
        carpeta = d.get("carpeta")
        if not (isinstance(carpeta, str) and re.fullmatch(r"mods-respaldo-\d{8}-\d{4}(\d{2})?", carpeta)):
            raise ValueError("Esa copia no es válida. Elige otra de la lista.")
        return {"carpeta": carpeta}, f"Volver los {_clase(d)}s a la copia {carpeta}"
    if tipo == "loader_actualizar":
        v = d.get("version")
        if not (isinstance(v, str) and re.fullmatch(r"\d+\.\d+\.\d+", v)):
            raise ValueError("Esa versión no es válida. Elige otra de la lista.")
        return {"version": v}, f"Actualizar Fabric Loader a {v}"
    if tipo == "memoria_servidor":
        xmx = d.get("xmx")
        if not (isinstance(xmx, int) and not isinstance(xmx, bool) and 512 <= xmx <= 65536):
            raise ValueError("Elige entre 512 MB y 64 GB de RAM.")
        xms = min(xmx, max(512, xmx // 2 // 64 * 64))
        return {"xms": xms, "xmx": xmx}, f"Darle {xmx / 1024:.2f} GB de RAM a Minecraft".replace(".00", "")
    if tipo == "bedrock":
        activo = d.get("activo")
        if not isinstance(activo, bool):
            raise ValueError(OPCION_RARA)
        # con "slug", si Minecraft nombra a Geyser en su error se prueba primero sin el (_sospechosos)
        return {"activo": activo, "slug": "geyser"}, "Entrar desde consola y celular" if activo else "Quitar la entrada desde consola y celular"
    if tipo == "icono_servidor":
        b64 = d.get("png")
        if not isinstance(b64, str) or len(b64) > 140000:
            raise ValueError("Esa imagen es demasiado grande. Prueba con otra.")
        try:
            datos = base64.b64decode(b64, validate=True)
        except ValueError:
            raise ValueError("No se pudo leer esa imagen. Prueba con otra.")
        if datos[:8] != b"\x89PNG\r\n\x1a\n" or datos[12:16] != b"IHDR" or struct.unpack(">II", datos[16:24]) != (64, 64):
            raise ValueError("La imagen tiene que ser PNG de 64 x 64.")
        return {"png": b64}, "Cambiar la imagen del servidor"
    raise ValueError(OPCION_RARA)


def _clase(d):
    """Como le dice la persona a lo que instala: solo cambia el texto."""
    return "plugin" if d.get("clase") == "plugin" else "mod"


def _resumen(hechos, fallidos):
    partes = []
    if hechos:
        partes.append("Se aplicó:\n- " + "\n- ".join(it["desc"] for it in hechos))
    if fallidos:
        partes.append("No se aplicó:\n- " + "\n- ".join(f"{it['desc']}: {motivo}" for it, motivo in fallidos))
    return "\n\n".join(partes) or "No había nada que aplicar."


class NoSePudo(RuntimeError):
    """No fue culpa de los cambios (no se pudo apagar, falta Java...): no se aplico nada y siguen pendientes."""


def _servidor_prendido():
    if SESION.modo == "windows":
        e = _winsrv().estado()
        return e["activo"] or e["caido"]
    _, out, _ = SESION.ejecutar(f"systemctl show {SESION.servicio} -p ActiveState --value")
    return out.split()[:1] != ["inactive"]


def _aplicar_lista(items, diario_):
    """Aplica uno por uno; el que no se pueda se deshace solo y se salta. -> (hechos, fallidos)"""
    hechos, fallidos = [], []
    diario_.fase("aplicando")
    for i, it in enumerate(items):
        progreso.paso("aplicar", i * 100 // len(items) if len(items) > 1 else None)
        antes = len(diario_.pasos)
        try:
            aplicar_paso(it["tipo"], it["datos"], diario_.apuntar)
            hechos.append(it)
        except Exception as e:
            fallidos.append((it, para_la_persona(e)))
            if not _deshacer(diario_, desde=antes):          # recuperar_cambio() lo intenta otra vez, con todo lo demas
                raise RuntimeError("No se pudo deshacer un cambio que quedó a medias. Prueba otra vez en unos minutos.") from e
    return hechos, fallidos


def _deshacer(diario_, desde=0):
    """Deshace lo apuntado, de lo ultimo a lo primero. Lo que no se pueda sigue apuntado. -> True si se deshizo todo."""
    pasos, quedan = diario_.pasos[desde:], []
    diario_.fase("aplicando")
    for paso in reversed(pasos):
        try:
            deshacer_paso(paso)
        except Exception as e:
            anotar(f"no se pudo deshacer {paso[0]}: {str(e)[:200]}")
            quedan.insert(0, paso)
    diario_.quedan(diario_.pasos[:desde] + quedan)
    return not quedan


def _prende(diario_):
    """Prende con lo que haya puesto y espera a que Minecraft conteste."""
    diario_.fase("prendiendo")
    progreso.paso("prender")
    _mc("start")
    return servidor_arranca(600)


def _terminar(diario_):
    try:
        guardar_listas_nuevas(diario_.pasos)
    except Exception as e:           # el servidor ya prendio: la lista se guarda otra vez al cambiar de mundo
        anotar(f"no se pudo guardar la lista blanca del mundo nuevo: {str(e)[:200]}")
    diario_.cerrar()


def _sospechosos(riesgosos, errores):
    """Los que el servidor nombra en sus errores."""
    texto = "\n".join(errores).lower()
    nombres = [re.split(r"[-_+.]?\d", (it["datos"].get("archivo") or it["datos"].get("slug") or "").lower())[0] for it in riesgosos]
    return [it for it, n in zip(riesgosos, nombres) if len(n) >= 3 and n in texto]


def _que_quitar(hechos, errores):
    """Que cambios quitar en cada nuevo intento, para que uno malo no se lleve a los buenos: los que nombra el error,
    cada uno por separado (un mod puede necesitar a otro del mismo grupo) y al final todos los que suelen fallar."""
    riesgosos = [it for it in hechos if it["tipo"] in RIESGOSOS]
    culpables = _sospechosos(riesgosos, errores)
    solos = [[it] for it in culpables + [it for it in riesgosos if it not in culpables]]
    res = []
    for grupo in (culpables, *solos[:MAX_POR_SEPARADO], riesgosos):
        if grupo and len(grupo) < len(hechos) and not any(_mismos(grupo, g) for g in res):
            res.append(grupo)
    return res


def _mismos(a, b):
    return len(a) == len(b) and all(it in b for it in a)


def _probar_sin_algunos(hechos, errores, diario_):
    """El servidor no prendio: deshace todo y prueba otra vez con menos cambios. -> (quitados, hechos, fallidos) o None."""
    limite = time.time() + LIMITE_PROBANDO_S
    for grupo in _que_quitar(hechos, errores):
        if time.time() > limite and not _mismos(grupo, [it for it in hechos if it["tipo"] in RIESGOSOS]):
            continue
        hechos2, fallidos2 = _aplicar_lista([it for it in hechos if it not in grupo], diario_)
        if _prende(diario_):
            return grupo, hechos2, fallidos2
        _mc("stop")
        if not _deshacer(diario_):
            return None
    return None


def ejecutar_cambios(items, pendientes=()):
    with progreso.trabajo("apagar", "aplicar", "prender"):
        return _ejecutar_cambios(items, pendientes)


def _ejecutar_cambios(items, pendientes):
    """Apaga el servidor, aplica los cambios, prende y comprueba. Se llama con el turno tomado (operacion()).
    - Si un cambio no se puede aplicar, se salta y se aplican los demas.
    - Si el servidor no prende, se deshace todo y se prueba otra vez sin el que parece culpable.
    - Si aun asi no prende, se deja todo como estaba.
    - Si no se pudo apagar o falta Java, NoSePudo: no se aplico nada.
    Lo hecho queda en el diario: si BlockDeck se cierra a mitad, recuperar_cambio() deja el servidor como estaba."""
    ESTADO_CAMBIOS["aplicando"] = [it["desc"] for it in items]
    try:
        d = diario.abrir(_servidor_prendido(), ESTADO_CAMBIOS["aplicando"], pendientes)
        _avisar("El servidor se reinicia en 10 segundos para aplicar cambios.")
        _apagar_para_cambiar(d)
        hechos, fallidos = _aplicar_lista(items, d)
        try:
            prendio = _prende(d)
        except RuntimeError as e:
            raise _no_prende_ni_sin_cambios(d, e) from e
        if prendio:
            _terminar(d)
            return (0 if not fallidos else 1), ("Listo, el servidor ya prendió.\n\n" + _resumen(hechos, fallidos))
        errores = _errores_log()
        _mc("stop")
        r = _probar_sin_algunos(hechos, errores, d) if _deshacer(d) else None
        if r:
            _terminar(d)
            quitados, hechos2, fallidos2 = r
            fallidos += fallidos2 + [(it, "el servidor no prendió con este cambio, así que se quitó") for it in quitados]
            return 1, "El servidor prendió, pero sin algunos cambios.\n\n" + _resumen(hechos2, fallidos) + _texto_errores(errores)
        return 1, "El servidor no prendió con los cambios. " + _dejar_como_estaba(d) + "\n\n" + \
            _resumen([], fallidos + [(it, "se deshizo") for it in hechos]) + _texto_errores(errores)
    finally:
        ESTADO_CAMBIOS["aplicando"] = None


def _apagar_para_cambiar(d):
    try:
        _mc("stop")
    except Exception as e:
        if d.datos["prendido"]:
            _mc("start")             # pudo quedar a medio apagar
        d.cerrar()
        raise NoSePudo(f"{e} No se cambió nada.") from e


def _no_prende_ni_sin_cambios(d, e):
    """`start` ni siquiera se pudo pedir: no es por los cambios. Se deshacen y, si estaba prendido, se intenta dejar prendido."""
    if _deshacer(d):
        d.cerrar()
        try:
            if d.datos["prendido"]:
                _mc("start")
        except RuntimeError as otro:
            anotar(f"el servidor sigue sin prender: {str(otro)[:200]}")
    return NoSePudo(f"{e} Los cambios se deshicieron.")


def _dejar_como_estaba(d):
    """Ya sin los cambios, prende otra vez (si estaba prendido) y dice como quedo."""
    if not d.pasos:
        d.cerrar()
    else:
        return "No se pudo deshacer todo. BlockDeck lo intenta otra vez solo."
    if not d.datos["prendido"]:
        return "Todo quedó como estaba."
    _mc("start")
    return "Todo quedó como estaba y el servidor volvió a prender." if servidor_arranca() else \
        "Todo quedó como estaba, pero el servidor sigue sin prender. Mira por qué en Inicio."


# ---------------------------------------------------------------- un cambio que se quedo a medias
def _recuperar():
    """Con el turno tomado: si quedo un cambio cortado, termina de comprobarlo o lo deshace."""
    d = diario.leer()
    if d is None:
        return
    ESTADO_CAMBIOS["aplicando"] = d.datos["cambios"]
    anotar(f"habia un cambio a medias ({d.datos['fase']}): {'; '.join(map(str, d.datos['cambios']))}")
    try:
        if d.datos["fase"] == "prendiendo" and _se_puede_y_prende(d):
            _terminar(d)
            _quitar_pendientes(d.datos["pendientes"])
            return _avisar_recuperado(True, "BlockDeck se cerró a mitad de un cambio. El servidor ya prendió con los cambios.", d)
        _recuperar_deshaciendo(d)
    finally:
        ESTADO_CAMBIOS["aplicando"] = None


def _se_puede_y_prende(d):
    try:
        return _prende(d)
    except RuntimeError as e:          # ni se pudo pedir (falta Java...): se deshace, que lo demas no dependa de esto
        anotar(f"no se pudo prender para terminar el cambio: {str(e)[:200]}")
        return False


def _prender_otra_vez():
    """True si se pudo pedir. Que no prenda no puede dejar el cambio a medias para siempre: bloquearia hasta restaurar un respaldo."""
    try:
        _mc("start")
        return True
    except RuntimeError as e:
        anotar(f"el servidor sigue sin prender: {str(e)[:200]}")
        return False


def _recuperar_deshaciendo(d):
    if d.pasos:
        _avisar("El servidor se reinicia en 10 segundos para aplicar cambios.")
        _mc("stop")
    intento = d.otro_intento()          # se cuenta solo si la PC del servidor contesto
    entero = _deshacer(d)
    if not entero and intento < MAX_RECUPERAR:
        raise RuntimeError("No se pudo deshacer un cambio que quedó a medias. Prueba otra vez en unos minutos.")
    pedido = d.datos["prendido"] and _prender_otra_vez()
    d.cerrar() if entero else d.apartar()
    if not entero:
        texto = ("BlockDeck se cerró a mitad de un cambio y no se pudo deshacer todo. "
                 "Revisa tus mundos y mods. Si algo falta, restaura un respaldo.")
    elif not d.datos["prendido"]:
        texto = "BlockDeck se cerró a mitad de un cambio. Todo quedó como estaba."
    elif pedido and servidor_arranca():
        texto = "BlockDeck se cerró a mitad de un cambio. Todo quedó como estaba y el servidor volvió a prender."
    else:
        texto = "BlockDeck se cerró a mitad de un cambio. Todo quedó como estaba, pero el servidor sigue sin prender. Mira por qué en Inicio."
    _avisar_recuperado(False, texto, d)


def _avisar_recuperado(bien, texto, d):
    ESTADO_CAMBIOS["ultimo"] = {"ok": bien, "mensaje": texto + "\n\n" + "\n".join(f"- {c}" for c in d.datos["cambios"]),
                                "hora": int(time.time())}
    anotar("cambio a medias: " + ("terminado" if bien else "deshecho"))


def recuperar_cambio():
    """Al abrir, al entrar y cada tanto: si quedo un cambio cortado de este servidor y nadie lo esta haciendo, lo arregla."""
    if SESION._pw is None or SESION.modo == "agente" or not diario.hay():
        return
    try:
        with diario.operacion():
            _recuperar()
    except ValueError as e:
        if str(e) not in diario.OCUPADO:          # que otro BlockDeck de esta PC lo este haciendo es lo unico esperado
            anotar(f"recuperar un cambio a medias: {str(e)[:200]}")


@contextlib.contextmanager
def turno():
    """El turno para cambiar el servidor. Antes de empezar otra cosa se arregla lo que haya quedado a medias."""
    with diario.operacion():
        _recuperar()
        yield


def pendientes_de(ident=None):
    """Cada servidor de cada PC tiene su lista. La del primero de esta PC es la de siempre."""
    ruta = f"{PENDIENTES_F[:-5]}{diario.marca(ident)}.json"
    if (ident or SESION.id_servidor) == perfil.PRINCIPAL and SESION.modo == "remoto":
        _repartir_los_de_antes(ruta)
    return ruta


def _hay_servidor_aqui():
    return os.path.isdir(perfil.actual(ident=perfil.PRINCIPAL).carpeta)


def _repartir_los_de_antes(ruta):
    """Hasta la 1.5.0 el servidor principal de cualquier PC usaba la misma lista. Si en esta PC no hay servidor eran de una de afuera, no se sabe
    cual: pasan a la primera a la que se entre, y esperan a que la persona diga."""
    if ruta != PENDIENTES_F and not os.path.exists(ruta) and os.path.exists(PENDIENTES_F) and not _hay_servidor_aqui():
        guardar(ruta, [{**p, "cuando": "manual"} for p in cargar(PENDIENTES_F, []) if isinstance(p, dict)])
        os.remove(PENDIENTES_F)


def _pendientes(ident=None):
    return [p for p in cargar(pendientes_de(ident), []) if isinstance(p, dict) and all(p.get(k) for k in ("id", "tipo", "datos", "desc"))]


def tipos_pendientes(ident):
    """Que clase de cambio es ese pendiente, o todos."""
    return [p["tipo"] for p in _pendientes() if ident in ("todos", p["id"])]


def _quitar_pendientes(ids):
    with PEND_LOCK:
        guardar(pendientes_de(), [p for p in _pendientes() if p["id"] not in ids])


def _dejar_a_mano(ids):
    """No se pudo ni empezar: siguen guardados, pero los de "cuando no haya nadie" no se reintentan solos cada 30 segundos."""
    with PEND_LOCK:
        guardar(pendientes_de(), [{**p, "cuando": "manual"} if p["id"] in ids else p for p in _pendientes()])


def aplicar_pendientes(filtro=None):
    """Aplica los pendientes (todos o los que cumplan el filtro). Quita de la lista los que se intentaron."""
    with turno():
        with PEND_LOCK:
            elegidos = [p for p in _pendientes() if filtro is None or filtro(p)]
        if not elegidos:
            return 0, "No hay cambios pendientes."
        ids = [p["id"] for p in elegidos]
        try:
            codigo, msg = ejecutar_cambios(elegidos, ids)
        except NoSePudo as e:
            _dejar_a_mano(ids)
            raise NoSePudo(f"{e} Siguen pendientes.") from e
        _quitar_pendientes(ids)
        anotar(f"cambios aplicados ({len(elegidos)}): {'; '.join(p['desc'] for p in elegidos)} -> {'ok' if codigo == 0 else 'error (deshecho)'}")
        ESTADO_CAMBIOS["ultimo"] = {"ok": codigo == 0, "mensaje": msg, "hora": int(time.time())}
        return codigo, msg


def aplicar_si_vacio():
    """Una vuelta de vigilar_pendientes: aplica los cambios de 'cuando no haya nadie' si no hay nadie."""
    if SESION._pw is None or SESION.modo == "agente" or OPERACION.locked() or not any(p.get("cuando") == "vacio" for p in _pendientes()):
        return
    try:
        lista = _rcon("list")
    except RuntimeError:                  # la consola no responde (apagado o dormido por el auto-apagado): todavia no
        return
    m = re.search(r"There are (\d+)", lista)
    if m and int(m.group(1)) == 0:
        try:
            aplicar_pendientes(lambda p: p.get("cuando") == "vacio")
        except ValueError as e:
            if str(e) not in diario.OCUPADO:       # otro cambio le gano el turno: a la vuelta siguiente
                raise


def vigilar_pendientes():
    """Arregla un cambio que se haya quedado a medias y, si hay cambios para 'cuando no haya nadie', los aplica en
    cuanto el servidor se queda vacio."""
    while True:
        for paso in (recuperar_cambio, recuperar_reemplazo, recuperar_guardado, aplicar_si_vacio, espera_lista.aplicar):
            try:
                with EN_USO.usando():
                    paso()
            except Exception as e:
                anotar(f"{paso.__name__}: {str(e)[:200]}")
        REVISAR_YA.wait(30)
        REVISAR_YA.clear()


# ajustes que Minecraft deja cambiar con un comando, sin reiniciar
EN_VIVO = {
    "difficulty": (lambda v: v in ("peaceful", "easy", "normal", "hard"), "difficulty {}"),
    "gamemode": (lambda v: v in MODOS_JUEGO, "defaultgamemode {}"),
    "player-idle-timeout": (lambda v: v.isascii() and v.isdecimal() and int(v) <= 1440, "setidletimeout {}"),
}


def ajustes_en_vivo(cambios):
    if not isinstance(cambios, dict) or not cambios or any(k not in EN_VIVO or not isinstance(v, str) or not EN_VIVO[k][0](v) for k, v in cambios.items()):
        raise ValueError("Ese valor no sirve. Elige otro de la lista.")
    _poner_props(cambios)          # queda guardado para cuando el servidor se reinicie
    salida = []
    for k, v in cambios.items():
        try:
            salida.append(_rcon(EN_VIVO[k][1].format(v)) or "ok")
        except Exception:
            salida.append("(se aplicará al prender el servidor)")
    anotar("ajustes sin reiniciar: " + ", ".join(f"{k}={v}" for k, v in cambios.items()))
    return 0, "Listo, sin reiniciar.\n" + "\n".join(salida)


def cambio_con_reinicio(tipo, d):
    datos, desc = validar_cambio(tipo, d)
    if tipo == "mod_instalar":      # revisar ya si se puede instalar (version de Fabric Loader, Java...)
        codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/instalar_mod.py {datos['slug']} --revisar", timeout=300)
        if codigo:
            texto = (err or out).strip().splitlines()[-1] if (err or out).strip() else "No se pudo revisar si se puede instalar. Prueba otra vez."
            return 1, texto.replace("FALTA_LOADER|", "")
    if tipo == "bedrock" and datos["activo"] and (motivo := se_puede()):
        return 1, motivo
    cuando = d.get("cuando") or "ahora"
    if cuando not in ("ahora", "vacio", "manual"):
        raise ValueError(OPCION_RARA)
    if cuando == "ahora":
        with turno():
            codigo, msg = ejecutar_cambios([{"tipo": tipo, "datos": datos, "desc": desc}])
        anotar(f"{desc} -> {'ok' if codigo == 0 else 'error (deshecho)'}")
        return codigo, msg
    with PEND_LOCK:
        lista = _pendientes()
        if len(lista) >= 30:
            raise ValueError("Tienes demasiados cambios pendientes. Aplícalos o quita algunos.")
        lista.append({"id": secrets.token_hex(4), "tipo": tipo, "datos": datos, "desc": desc, "cuando": cuando,
                      "creado": int(time.time())})
        guardar(pendientes_de(), lista)
    anotar(f"pendiente ({cuando}): {desc}")
    return 0, (f"Guardado. Se aplica cuando nadie esté jugando (deja BlockDeck abierto): {desc}" if cuando == "vacio"
               else f"Guardado como pendiente. Aplícalo cuando quieras con el botón 'Aplicar ahora': {desc}")


def accion_mundos_mods(tipo, d):
    if tipo == "mundo_renombrar":
        a, b = _nombre_mundo(d.get("nombre")), _nombre_mundo(d.get("nuevo"))
        if _gm("info")["mundo_activo"] == a:
            return cambio_con_reinicio("mundo_renombrar_activo", d)
        r = _gm("renombrar", a, b)
        anotar(f"mundo renombrado '{a}' -> '{b}'")
        return 0, r["mensaje"]
    if tipo == "ajustes_vivo":
        return ajustes_en_vivo(d.get("cambios"))
    if tipo in CON_REINICIO:
        return cambio_con_reinicio(tipo, d)
    if tipo == "pendientes_aplicar":
        return aplicar_pendientes()
    if tipo == "pendientes_quitar":
        pid = d.get("id")
        with PEND_LOCK:
            lista = _pendientes()
            nueva = [p for p in lista if p["id"] != pid] if pid != "todos" else []
            guardar(pendientes_de(), nueva)
        anotar("pendientes descartados" if pid == "todos" else f"pendiente descartado {pid}")
        return 0, "Cambio descartado." if pid != "todos" else "Se descartaron todos los cambios pendientes."
    if tipo == "lista_mundo":
        nombre = _nombre_mundo(d.get("nombre"))
        jugadores = d.get("jugadores")
        if not isinstance(jugadores, list) or len(jugadores) > 200 or not all(isinstance(j, str) and NOMBRE_OK.match(j) for j in jugadores):
            raise ValueError("Hay un nombre mal escrito en la lista. Revísala.")
        info = _gm("info")
        if info["mundo_activo"] == nombre:      # mundo activo: en vivo por la consola
            actual = set(_gm("lista-ver", nombre)["jugadores"])
            nuevos = set(jugadores)
            quitar = {j.lower() for j in actual} - {j.lower() for j in nuevos}
            agregar = {j.lower(): j for j in nuevos if j.lower() not in {a.lower() for a in actual}}
            for j in sorted(a for a in actual if a.lower() in quitar):
                _lista_quitar(j)
            sin_cuenta = [j for j in sorted(agregar.values()) if _lista_agregar(j)[0]]
            anotar(f"lista blanca de '{nombre}': +{sorted(agregar.values())} -{sorted(quitar)}")
            if sin_cuenta:
                return 1, f"Lista blanca actualizada, menos {', '.join(sin_cuenta)}: Minecraft no encontró esa cuenta."
            return 0, "Lista blanca actualizada."
        r = _gm("lista-poner", nombre, ",".join(jugadores))
        anotar(f"lista blanca de '{nombre}' -> {r['jugadores']}")
        extra = f" Faltó {', '.join(r['sin_datos'])}: nunca ha entrado al servidor. Agrégalo cuando juegues ese mundo." if r["sin_datos"] else ""
        return 0, "Lista guardada." + extra
    return accion_mundos_mods_simple(tipo, d)


def accion_mundos_mods_simple(tipo, d):
    if tipo == "mundo_borrar":
        nombre = d.get("nombre")
        if not (isinstance(nombre, str) and MUNDO_OK.match(nombre)):
            raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
        r = _gm("borrar-mundo", nombre, timeout=300)
        anotar(f"MUNDO BORRADO '{nombre}'")
        return 0, r["mensaje"]
    if tipo == "mundo_recuperar":
        ident = d.get("id")
        if not (isinstance(ident, str) and BORRADO_OK.fullmatch(ident)):
            raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
        r = _gm("recuperar-mundo", ident, timeout=300)
        anotar(f"mundo recuperado '{r['nombre']}'")
        return 0, r["mensaje"]
    if tipo == "mundo_duplicar":
        origen, destino = d.get("origen"), d.get("destino")
        if not all(isinstance(x, str) and MUNDO_OK.match(x) for x in (origen, destino)):
            raise ValueError("Ese nombre no sirve. Usa letras, números, - o _, sin espacios ni acentos.")
        try:
            with progreso.trabajo("mundo"):
                r = _gm("duplicar", origen, destino, "--avance", timeout=1200)          # el mismo pausa el guardado y lo reanuda
        except TimeoutError:
            mirar_pausa()
            raise
        anotar(f"mundo duplicado '{origen}' -> '{destino}'")
        return 0, r["mensaje"]
    if tipo == "mod_borrar":
        archivo = d.get("archivo")
        if not (isinstance(archivo, str) and JAR_OK.match(archivo)):
            raise ValueError("Ese archivo no es válido. Elige otro de la lista.")
        r = _gm("borrar-mod", archivo)
        anotar(f"mod borrado {archivo}")
        return 0, r["mensaje"]
    return None
