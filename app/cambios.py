"""Cambios que necesitan reiniciar el servidor: se aplican juntos con un solo reinicio y, si no prende, se deshacen."""
import base64
import json
import os
import re
import secrets
import shlex
import shutil
import struct
import threading
import time

from nucleo import (
    AJUSTES_OK, DATOS, JAR_OK, MODOS_JUEGO, MUNDO_OK, NOMBRE_OK, OPCION_RARA, OPERACION, SEMILLA_OK, SLUG_OK, TIPOS_MUNDO, anotar, cargar,
    guardar,
    para_la_persona,
)
from ordenes import _avisar, _errores_log, _gm, _lista_agregar, _lista_quitar, _mc, _rcon, _texto_errores, servidor_arranca
from sesiones import SESION, _winsrv


# Se pueden aplicar ahora, cuando no haya nadie conectado, o dejarlos pendientes hasta que se pulse un boton.
# Varios cambios pendientes se aplican juntos con UN solo reinicio. Si el servidor no prende, se deshace todo.
PENDIENTES_F = os.path.join(DATOS, "pendientes.json")
PEND_LOCK = threading.Lock()
CON_REINICIO = ("mundo_crear", "mundo_cambiar", "mundo_renombrar_activo", "ajustes_servidor",
                "mod_estado", "mod_instalar", "mods_restaurar", "loader_actualizar", "icono_servidor", "memoria_servidor")
# cambios que pueden impedir que el servidor prenda: si falla el arranque, se prueba sin ellos
RIESGOSOS = ("mod_estado", "mod_instalar", "mods_restaurar", "loader_actualizar", "memoria_servidor")
ESTADO_CAMBIOS = {"aplicando": None, "ultimo": None}


def _nombre_mundo(v):
    if not (isinstance(v, str) and MUNDO_OK.match(v)):
        raise ValueError("Ese nombre no sirve. Usa letras, números, - o _, sin espacios ni acentos.")
    return v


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
            limite = 500 if k == "resource-pack" else 60
            if k not in AJUSTES_OK or not isinstance(v, str) or len(v) > limite or "\n" in v or "\r" in v:
                raise ValueError(f"El ajuste {k} no se puede guardar así. Revisa lo que escribiste.")
        if "resource-pack" in cambios:
            titulo = d.get("titulo") if isinstance(d.get("titulo"), str) and len(d.get("titulo")) <= 80 else ""
            desc = f"Poner el paquete de texturas {titulo}".strip() if cambios["resource-pack"] else "Quitar el paquete de texturas"
            return {"cambios": cambios}, desc
        return {"cambios": cambios}, "Ajustes: " + ", ".join(f"{k}={v}" for k, v in cambios.items())
    if tipo == "mod_estado":
        archivo, acc = d.get("archivo"), d.get("accion")
        if not (isinstance(archivo, str) and JAR_OK.match(archivo)) or acc not in ("activar", "desactivar"):
            raise ValueError("Ese mod no es válido. Elige otro de la lista.")
        return {"archivo": archivo, "accion": acc}, f"{acc.capitalize()} el mod {archivo}"
    if tipo == "mod_instalar":
        slug = d.get("slug")
        if not (isinstance(slug, str) and SLUG_OK.match(slug)):
            raise ValueError("Ese mod no se puede instalar desde aquí. Búscalo otra vez en Contenido.")
        titulo = d.get("titulo") if isinstance(d.get("titulo"), str) and len(d.get("titulo")) <= 80 else slug
        return {"slug": slug}, f"Instalar el mod {titulo}"
    if tipo == "mods_restaurar":
        carpeta = d.get("carpeta")
        if not (isinstance(carpeta, str) and re.fullmatch(r"mods-respaldo-\d{8}-\d{4}", carpeta)):
            raise ValueError("Esa copia de mods no es válida. Elige otra de la lista.")
        return {"carpeta": carpeta}, f"Volver los mods a la copia {carpeta}"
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


def _poner_props(cambios):
    antes = _gm("props", *[f"{k}={v}" for k, v in cambios.items()])["antes"]
    # el valor de antes vuelve tal cual, sin validarlo: pudo ponerlo Minecraft (motd=\u00a1Hola\!) o alguien a mano
    return lambda: _gm("props-volver", json.dumps(antes))


def _entrar_a_mundo(nombre, extra_props, lista):
    """Guarda la lista blanca del mundo que sale, cambia level-name y carga la lista del que entra."""
    actual = _gm("info")["mundo_activo"]
    try:
        _gm("lista-guardar", actual)
    except Exception:
        actual = None          # el mundo actual no existe (todavia): no hay lista que guardar
    deshacer_props = _poner_props({"level-name": nombre, **extra_props})
    try:
        _gm("lista-cargar", nombre, lista)
    except Exception:
        deshacer_props()
        raise

    def deshacer():
        deshacer_props()
        if actual:
            _gm("lista-cargar", actual, "copiar")
    return deshacer


def aplicar_paso(tipo, d):
    """Aplica UN cambio con el servidor apagado. Devuelve la funcion que lo deshace."""
    if tipo == "mundo_crear":
        info = _gm("info")
        if any(m["nombre"].lower() == d["nombre"].lower() for m in info["mundos"]):
            raise ValueError(f"Ya existe un mundo llamado '{d['nombre']}'. Elige otro nombre.")
        if d["nombre"].lower() in (c.lower() for c in info["carpetas"]):       # "mods", "logs"...: no es sitio para un mundo
            raise ValueError(f"Ya existe algo llamado '{d['nombre']}'. Elige otro nombre.")
        if info["disco_libre_mb"] < 1500:
            raise ValueError("Queda menos de 1.5 GB en el disco. Borra algo y prueba otra vez.")
        actual = info["mundo_activo"]
        try:
            _gm("lista-guardar", actual)
        except Exception:
            actual = None
        deshacer_props = _poner_props({"level-name": d["nombre"], "level-seed": d["semilla"], "level-type": d["tipo_mundo"]})
        # el mundo nuevo aun no existe: su lista se crea al arrancar (ver _lista_mundo_nuevo)
        PEND_MUNDO_NUEVO[d["nombre"]] = d["lista"]

        def deshacer():
            PEND_MUNDO_NUEVO.pop(d["nombre"], None)
            deshacer_props()
            if actual:
                _gm("lista-cargar", actual, "copiar")
            # el arranque fallido pudo dejarlo a medias; si se queda, no se puede volver a crear con ese nombre
            if d["nombre"] in _gm("info")["carpetas"]:
                _gm("borrar-mundo", d["nombre"])
        if d["lista"] == "vacia" and SESION.modo == "windows":     # en Windows no hay shell para printf
            SESION.escribir_bytes("minecraft-server/whitelist.json", b"[]")
        elif d["lista"] == "vacia":
            SESION.ejecutar("cd ~/minecraft-server && printf '[]' > whitelist.json")
        return deshacer
    if tipo == "mundo_cambiar":
        info = _gm("info")
        if not any(m["nombre"] == d["nombre"] for m in info["mundos"]):
            raise ValueError(f"El mundo '{d['nombre']}' no existe.")
        if info["mundo_activo"] == d["nombre"]:
            return lambda: None
        return _entrar_a_mundo(d["nombre"], {}, "copiar")
    if tipo == "mundo_renombrar_activo":
        a, b = d["nombre"], d["nuevo"]
        era_activo = _gm("info")["mundo_activo"] == a
        _gm("renombrar", a, b)
        if not era_activo:
            return lambda: _gm("renombrar", b, a)
        try:
            deshacer_props = _poner_props({"level-name": b})
        except Exception:
            _gm("renombrar", b, a)
            raise

        def deshacer():
            deshacer_props()
            _gm("renombrar", b, a)
        return deshacer
    if tipo == "ajustes_servidor":
        return _poner_props(d["cambios"])
    if tipo == "mod_estado":
        _gm("mod", d["archivo"], d["accion"])
        contrario = "desactivar" if d["accion"] == "activar" else "activar"
        return lambda: _gm("mod", d["archivo"], contrario)
    if tipo == "mod_instalar":
        codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/instalar_mod.py {d['slug']}", timeout=400)
        texto = (out + err).strip()
        m = re.search(r"Copia de la carpeta mods en \S*/(mods-respaldo-\d{8}-\d{4})", texto)
        copia = m.group(1) if m else None
        if codigo:
            if copia and "+ instalado" in texto:
                _gm("restaurar-mods", copia)
            raise RuntimeError("No se pudo instalar: " + texto[-300:])
        if "+ instalado" not in texto or not copia:
            return lambda: None
        return lambda: _gm("restaurar-mods", copia)
    if tipo == "loader_actualizar":
        _gm("loader-actualizar", d["version"], timeout=900)
        return lambda: _gm("loader-deshacer")
    if tipo == "memoria_servidor":
        r = _memoria("poner", str(d["xms"]), str(d["xmx"]))
        if not r.get("ok"):
            raise RuntimeError(r.get("error", "No se pudo cambiar la RAM. Prueba otra vez."))
        return lambda: _memoria("deshacer")
    if tipo == "icono_servidor":
        _, out, _ = SESION.ejecutar("cd ~/minecraft-server && if [ -f server-icon.png ]; then cp -p server-icon.png server-icon.png.anterior "
                                    "&& echo HABIA; fi; base64 -d > server-icon.png.nuevo && mv server-icon.png.nuevo server-icon.png "
                                    "&& echo LISTO", entrada=d["png"])
        if "LISTO" not in out:
            raise RuntimeError("No se pudo guardar la imagen en la PC del servidor. Prueba otra vez.")
        if "HABIA" in out:
            return lambda: SESION.ejecutar("cd ~/minecraft-server && mv server-icon.png.anterior server-icon.png")
        return lambda: SESION.ejecutar("rm -f ~/minecraft-server/server-icon.png")
    if tipo == "mods_restaurar":
        fallido = _gm("restaurar-mods", d["carpeta"])["fallido"]
        return lambda: _gm("mods-volver", fallido)
    raise ValueError(OPCION_RARA)


PEND_MUNDO_NUEVO = {}


def _lista_mundo_nuevo():
    """Despues de que el servidor crea un mundo nuevo, guarda su lista blanca dentro de el."""
    for nombre in list(PEND_MUNDO_NUEVO):
        try:
            _gm("lista-guardar", nombre)
        except Exception:
            pass
        PEND_MUNDO_NUEVO.pop(nombre, None)


def _aplicar_lista(items):
    deshacer, hechos, fallidos = [], [], []
    for it in items:
        try:
            deshacer.append(aplicar_paso(it["tipo"], it["datos"]))
            hechos.append(it)
        except Exception as e:
            fallidos.append((it, para_la_persona(e)))
    return deshacer, hechos, fallidos


def _deshacer_todo(deshacer):
    for f in reversed(deshacer):
        try:
            f()
        except Exception:
            pass
    PEND_MUNDO_NUEVO.clear()


def _resumen(hechos, fallidos):
    partes = []
    if hechos:
        partes.append("Se aplicó:\n- " + "\n- ".join(it["desc"] for it in hechos))
    if fallidos:
        partes.append("No se aplicó:\n- " + "\n- ".join(f"{it['desc']}: {motivo}" for it, motivo in fallidos))
    return "\n\n".join(partes) or "No había nada que aplicar."


def ejecutar_cambios(items):
    """Apaga el servidor, aplica los cambios, prende y comprueba.
    - Si un cambio no se puede aplicar, se salta y se aplican los demas.
    - Si el servidor no prende, se deshace todo y se vuelve a probar SIN los mods/loader (lo que suele fallar).
    - Si aun asi no prende, se deja todo como estaba."""
    ESTADO_CAMBIOS["aplicando"] = [it["desc"] for it in items]
    try:
        _avisar("El servidor se reinicia en 10 segundos para aplicar cambios.")
        _mc("stop")
        deshacer, hechos, fallidos = _aplicar_lista(items)
        _mc("start")
        if servidor_arranca(600):
            _lista_mundo_nuevo()
            return (0 if not fallidos else 1), ("Listo, el servidor ya prendió.\n\n" + _resumen(hechos, fallidos))
        errores = _errores_log()
        _mc("stop")
        _deshacer_todo(deshacer)
        seguros = [it for it in hechos if it["tipo"] not in RIESGOSOS]
        riesgosos = [it for it in hechos if it["tipo"] in RIESGOSOS]
        if seguros and riesgosos:
            deshacer2, hechos2, fallidos2 = _aplicar_lista(seguros)
            _mc("start")
            if servidor_arranca(600):
                _lista_mundo_nuevo()
                fallidos += fallidos2 + [(it, "el servidor no prendió con este cambio, así que se quitó") for it in riesgosos]
                return 1, "El servidor prendió, pero sin algunos cambios.\n\n" + _resumen(hechos2, fallidos) + _texto_errores(errores)
            _mc("stop")
            _deshacer_todo(deshacer2)
        _mc("start")
        extra = "Todo quedó como estaba y el servidor volvió a prender." if servidor_arranca() else \
                "Todo quedó como estaba, pero el servidor sigue sin prender. Mira por qué en Inicio."
        return 1, "El servidor no prendió con los cambios. " + extra + "\n\n" + \
            _resumen([], fallidos + [(it, "se deshizo") for it in hechos]) + _texto_errores(errores)
    finally:
        ESTADO_CAMBIOS["aplicando"] = None


def _pendientes():
    return cargar(PENDIENTES_F, [])


def aplicar_pendientes(filtro=None):
    """Aplica los pendientes (todos o los que cumplan el filtro). Quita de la lista los que se intentaron."""
    if not OPERACION.acquire(blocking=False):
        raise ValueError("Ya se están aplicando cambios. Espera a que terminen.")
    try:
        with PEND_LOCK:
            lista = _pendientes()
            elegidos = [p for p in lista if filtro is None or filtro(p)]
            if not elegidos:
                return 0, "No hay cambios pendientes."
            guardar(PENDIENTES_F, [p for p in lista if p not in elegidos])
        codigo, msg = ejecutar_cambios(elegidos)
        anotar(f"cambios aplicados ({len(elegidos)}): {'; '.join(p['desc'] for p in elegidos)} -> {'ok' if codigo == 0 else 'error (deshecho)'}")
        ESTADO_CAMBIOS["ultimo"] = {"ok": codigo == 0, "mensaje": msg, "hora": int(time.time())}
        return codigo, msg
    finally:
        OPERACION.release()


def aplicar_si_vacio():
    """Una vuelta de vigilar_pendientes: aplica los cambios de 'cuando no haya nadie' si no hay nadie."""
    if SESION._pw is None or SESION.modo == "agente" or OPERACION.locked() or not any(p.get("cuando") == "vacio" for p in _pendientes()):
        return
    # si la consola no responde (servidor apagado o dormido por el auto-apagado) no se aplica todavia
    m = re.search(r"There are (\d+)", _rcon("list"))
    if m and int(m.group(1)) == 0:
        aplicar_pendientes(lambda p: p.get("cuando") == "vacio")


def vigilar_pendientes():
    """Si hay cambios para 'cuando no haya nadie', los aplica en cuanto el servidor se queda vacio."""
    while True:
        time.sleep(30)
        try:
            aplicar_si_vacio()
        except Exception:
            pass


def _memoria_windows(orden, xms=None, xmx=None):
    """RAM del servidor en Windows: esta en ~/BlockHost/arranque.json (se aplica al reiniciar)."""
    import psutil
    w = _winsrv()
    a = w.leer_arranque()
    if not a:
        return {"ok": False, "error": "No hay un servidor creado en esta PC."}
    total = psutil.virtual_memory().total // 1048576
    anterior = w.ARRANQUE + ".anterior"
    if orden == "ver":
        rec = max(1024, min(4096, total // 2 // 256 * 256))
        return {"ok": True, "total_mb": total, "swap_mb": psutil.swap_memory().total // 1048576, "otros_mb": 0,
                "xmx_mb": int(a.get("xmx") or 0), "xms_mb": int(a.get("xms") or 0), "recomendado_mb": rec,
                "maximo_mb": max(1024, total - 2048), "archivo": w.ARRANQUE, "hay_copia": os.path.isfile(anterior)}
    if orden == "deshacer":
        if os.path.isfile(anterior):
            os.replace(anterior, w.ARRANQUE)
        return {"ok": True}
    xms, xmx = int(xms), int(xmx)
    if not 512 <= xmx <= max(1024, total - 1024) or not 256 <= xms <= xmx:
        return {"ok": False, "error": f"Esa RAM no sirve: esta PC tiene {total} MB y Windows necesita al menos 1 GB."}
    shutil.copyfile(w.ARRANQUE, anterior)
    a.update(xms=xms, xmx=xmx)
    with open(w.ARRANQUE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(a, f, indent=2)
    os.replace(w.ARRANQUE + ".tmp", w.ARRANQUE)
    return {"ok": True}


def _memoria(*args):
    """memoria.py en la PC del servidor ('ver' como usuario; 'poner'/'deshacer' como root)."""
    if SESION.modo == "windows":
        return _memoria_windows(*args)
    ruta = f"/home/{SESION.usuario}/BlockHost/memoria.py"
    cmd = "python3 " + shlex.quote(ruta) + " " + " ".join(shlex.quote(a) for a in args)
    _, out, err = SESION.ejecutar(cmd) if args[0] == "ver" else SESION.root(cmd)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError((err or out or "La PC del servidor no contestó. Prueba otra vez.").strip()[-300:])


# ajustes que Minecraft deja cambiar con un comando, sin reiniciar
EN_VIVO = {
    "difficulty": (lambda v: v in ("peaceful", "easy", "normal", "hard"), "difficulty {}"),
    "gamemode": (lambda v: v in MODOS_JUEGO, "defaultgamemode {}"),
    "player-idle-timeout": (lambda v: v.isdigit() and int(v) <= 1440, "setidletimeout {}"),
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
            texto = (err or out).strip().splitlines()[-1] if (err or out).strip() else "No se pudo revisar ese mod. Prueba otra vez."
            return 1, texto.replace("FALTA_LOADER|", "")
    cuando = d.get("cuando") or "ahora"
    if cuando not in ("ahora", "vacio", "manual"):
        raise ValueError(OPCION_RARA)
    if cuando == "ahora":
        if not OPERACION.acquire(blocking=False):
            raise ValueError("Ya se están aplicando cambios. Espera a que terminen.")
        try:
            codigo, msg = ejecutar_cambios([{"tipo": tipo, "datos": datos, "desc": desc}])
        finally:
            OPERACION.release()
        anotar(f"{desc} -> {'ok' if codigo == 0 else 'error (deshecho)'}")
        return codigo, msg
    with PEND_LOCK:
        lista = _pendientes()
        if len(lista) >= 30:
            raise ValueError("Tienes demasiados cambios pendientes. Aplícalos o quita algunos.")
        lista.append({"id": secrets.token_hex(4), "tipo": tipo, "datos": datos, "desc": desc, "cuando": cuando,
                      "creado": int(time.time())})
        guardar(PENDIENTES_F, lista)
    anotar(f"pendiente ({cuando}): {desc}")
    return 0, (f"Guardado. Se aplica cuando nadie esté jugando (deja BlockHost abierto): {desc}" if cuando == "vacio"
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
            guardar(PENDIENTES_F, nueva)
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
    if tipo == "mundo_duplicar":
        origen, destino = d.get("origen"), d.get("destino")
        if not all(isinstance(x, str) and MUNDO_OK.match(x) for x in (origen, destino)):
            raise ValueError("Ese nombre no sirve. Usa letras, números, - o _, sin espacios ni acentos.")
        activo = _gm("info")["mundo_activo"] == origen
        if activo:   # que el servidor no escriba el mundo mientras se copia
            try:
                _rcon("save-off"); _rcon("save-all flush")
            except Exception:
                activo = False
        try:
            r = _gm("duplicar", origen, destino, timeout=1200)
        finally:
            if activo:
                try:
                    _rcon("save-on")
                except Exception:
                    pass
        anotar(f"mundo duplicado '{origen}' -> '{destino}'")
        return 0, r["mensaje"]
    if tipo == "mod_borrar":
        archivo = d.get("archivo")
        if not (isinstance(archivo, str) and JAR_OK.match(archivo)):
            raise ValueError("Ese mod no es válido. Elige otro de la lista.")
        r = _gm("borrar-mod", archivo)
        anotar(f"mod borrado {archivo}")
        return 0, r["mensaje"]
    return None
