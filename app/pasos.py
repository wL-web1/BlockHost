"""Cada cambio del servidor: como se hace y como se deshace.

aplicar_paso(tipo, datos, apuntar) llama a apuntar([orden, dato...]) ANTES de tocar nada: eso queda en el disco (diario.py).
deshacer_paso([orden, dato...]) se puede repetir y no falla si ese cambio no se llego a hacer.
"""
import base64
import json
import os
import shlex
import shutil
import time

from consolas import abrir_puerto, cambiar_piezas
from nucleo import OPCION_RARA
from ordenes import _gm, de_servicio
from sesiones import SESION, _winsrv


# ---------------------------------------------------------------- hacer
def _poner_props(cambios, apuntar=None):
    if apuntar:
        # el valor de antes vuelve tal cual, sin validarlo: pudo ponerlo Minecraft (motd=\u00a1Hola\!) o alguien a mano
        apuntar(["props", _gm("props-ver", *cambios)["antes"]])
    _gm("props", *[f"{k}={v}" for k, v in cambios.items()])


def _poner_libres(cambios, apuntar):
    apuntar(["props", _gm("props-ver", *cambios)["antes"]])
    _gm("props-libres", json.dumps(cambios))


def _guardar_lista_actual(info, apuntar):
    """La lista blanca del mundo que sale se queda en su carpeta. Sin mundo todavia, no hay donde guardarla."""
    actual = info["mundo_activo"]
    if any(m["nombre"] == actual and m["valido"] for m in info["mundos"]):
        _gm("lista-guardar", actual)
        apuntar(["lista", actual])


def _mundo_crear(d, apuntar):
    info = _gm("info")
    if any(m["nombre"].lower() == d["nombre"].lower() for m in info["mundos"]):
        raise ValueError(f"Ya existe un mundo llamado '{d['nombre']}'. Elige otro nombre.")
    if d["nombre"].lower() in (c.lower() for c in info["carpetas"]):       # "mods", "logs"...: no es sitio para un mundo
        raise ValueError(f"Ya existe algo llamado '{d['nombre']}'. Elige otro nombre.")
    if info["disco_libre_mb"] < 1500:
        raise ValueError("Queda menos de 1.5 GB en el disco. Borra algo y prueba otra vez.")
    # el mundo aun no existe: lo crea Minecraft al prender, y entonces se guarda su lista (ver guardar_listas_nuevas)
    apuntar(["mundo_nuevo", d["nombre"]])
    _guardar_lista_actual(info, apuntar)
    _poner_props({"level-name": d["nombre"], "level-seed": d["semilla"], "level-type": d["tipo_mundo"]}, apuntar)
    if d["lista"] == "vacia" and SESION.modo == "windows":     # en Windows no hay shell para printf
        SESION.escribir_bytes(SESION.en_servidor("whitelist.json"), b"[]")
    elif d["lista"] == "vacia":
        SESION.ejecutar(f"cd {SESION.sh(SESION.en_servidor())} && printf '[]' > whitelist.json")


def guardar_listas_nuevas(pasos):
    """Despues de que el servidor crea un mundo nuevo, guarda su lista blanca dentro de el."""
    for orden, *dato in pasos:
        if orden == "mundo_nuevo":
            _gm("lista-guardar", *dato)


def _mundo_cambiar(d, apuntar):
    info = _gm("info")
    if not any(m["nombre"] == d["nombre"] for m in info["mundos"]):
        raise ValueError(f"El mundo '{d['nombre']}' no existe.")
    if info["mundo_activo"] == d["nombre"]:
        return
    _guardar_lista_actual(info, apuntar)
    _poner_props({"level-name": d["nombre"]}, apuntar)
    _gm("lista-cargar", d["nombre"], "copiar")


def _mundo_renombrar(d, apuntar):
    a, b = d["nombre"], d["nuevo"]
    era_activo = _gm("info")["mundo_activo"] == a
    apuntar(["nombre", a, b])
    _gm("renombrar", a, b)
    if era_activo:
        _poner_props({"level-name": b}, apuntar)


def _mod_estado(d, apuntar):
    apuntar(["mod", d["archivo"], "desactivar" if d["accion"] == "activar" else "activar"])
    _gm("mod", d["archivo"], d["accion"])


def _nombre_libre(prefijo, carpetas):
    """prefijo-AAAAMMDD-HHMMSS que todavia no existe: se elige aqui para poder anotarlo antes de usarlo."""
    cuando = time.time()
    while (nombre := prefijo + time.strftime("-%Y%m%d-%H%M%S", time.localtime(cuando))) in carpetas:
        cuando += 1
    return nombre


def _mod_instalar(d, apuntar):
    copia = _nombre_libre("mods-respaldo", _gm("info")["carpetas"])
    apuntar(["mods", copia])
    codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/instalar_mod.py {d['slug']} --copia {copia}", timeout=400)
    if codigo:
        raise RuntimeError("No se pudo instalar: " + (out + err).strip()[-300:])


def _mods_actualizar(d, apuntar):
    copia = _nombre_libre("mods-respaldo", _gm("info")["carpetas"])
    apuntar(["mods", copia])
    codigo, out, err = SESION.ejecutar(f"python3 ~/BlockHost/instalar_mod.py --actualizar {' '.join(d['archivos'])} --copia {copia}", timeout=900)
    if codigo:
        raise RuntimeError("No se pudo actualizar: " + (err or out).strip()[-300:])


def _mods_restaurar(d, apuntar):
    fallido = _nombre_libre("mods-fallido", _gm("info")["carpetas"])
    apuntar(["mods_fallido", fallido])
    _gm("restaurar-mods", d["carpeta"], fallido)


def _loader_actualizar(d, apuntar):
    _gm("loader-preparar")          # que al deshacer no vuelva a la copia de una actualizacion anterior
    apuntar(["loader"])
    _gm("loader-actualizar", d["version"], timeout=900)


def _memoria_servidor(d, apuntar):
    antes = _memoria("ver")
    apuntar(["ram", antes.get("xms_mb"), antes.get("xmx_mb")])
    r = _memoria("poner", str(d["xms"]), str(d["xmx"]))
    if not r.get("ok"):
        raise RuntimeError(r.get("error", "No se pudo cambiar la RAM. Prueba otra vez."))


def _icono_windows():
    ruta = os.path.join(_winsrv().DIR, "server-icon.png")
    return ruta, ruta + ".anterior"


def _icono_servidor(d, apuntar):
    if SESION.modo == "windows":
        ruta, anterior = _icono_windows()
        habia = os.path.isfile(ruta)
        if habia:
            shutil.copyfile(ruta, anterior)
        apuntar(["icono", habia])
        SESION.escribir_bytes(ruta, base64.b64decode(d["png"]))
        return
    _, out, _ = SESION.ejecutar(f"cd {SESION.sh(SESION.en_servidor())} && rm -f server-icon.png.anterior && if [ -f server-icon.png ]; "
                                "then cp -p server-icon.png server-icon.png.anterior && echo HABIA; else echo NADA; fi")
    if "HABIA" not in out and "NADA" not in out:
        raise RuntimeError("No se pudo guardar la imagen en la PC del servidor. Prueba otra vez.")
    apuntar(["icono", "HABIA" in out])
    _, out, _ = SESION.ejecutar(f"cd {SESION.sh(SESION.en_servidor())} && base64 -d > server-icon.png.nuevo && mv server-icon.png.nuevo server-icon.png "
                                "&& echo LISTO", entrada=d["png"])
    if "LISTO" not in out:
        raise RuntimeError("No se pudo guardar la imagen en la PC del servidor. Prueba otra vez.")


def _bedrock(d, apuntar):
    copia = _nombre_libre("mods-respaldo", _gm("info")["carpetas"])
    apuntar(["mods", copia])
    r = cambiar_piezas(d["activo"], copia)
    if r["chat"]:
        _poner_props({"enforce-secure-profile": r["chat"]}, apuntar)
    if SESION.modo != "windows" and r["abierto"] != d["activo"]:
        apuntar(["puerto_bedrock", r["puerto"], r["abierto"]])
        abrir_puerto(r["puerto"], d["activo"])


HACER = {"bedrock": _bedrock, "mundo_crear": _mundo_crear, "mundo_cambiar": _mundo_cambiar, "mundo_renombrar_activo": _mundo_renombrar,
         "ajustes_servidor": lambda d, apuntar: _poner_props(d["cambios"], apuntar), "mod_estado": _mod_estado,
         "ajustes_todos": lambda d, apuntar: _poner_libres(d["cambios"], apuntar),
         "mod_instalar": _mod_instalar, "mods_actualizar": _mods_actualizar, "mods_restaurar": _mods_restaurar, "loader_actualizar": _loader_actualizar,
         "memoria_servidor": _memoria_servidor, "icono_servidor": _icono_servidor}


def aplicar_paso(tipo, d, apuntar):
    """Aplica UN cambio con el servidor apagado, apuntando antes como se deshace."""
    if tipo not in HACER:
        raise ValueError(OPCION_RARA)
    HACER[tipo](d, apuntar)


# ---------------------------------------------------------------- deshacer (en el orden contrario al que se hizo)
def _volver_nombre(antes, despues):
    carpetas = _gm("info")["carpetas"]
    if despues in carpetas and antes not in carpetas:
        _gm("renombrar", despues, antes)


def _volver_mod(archivo, accion):
    info = _gm("info")
    ya_esta = info["mods" if accion == "activar" else "desactivados"]
    if not any(m["archivo"] == archivo for m in ya_esta):
        _gm("mod", archivo, accion)


def _volver_mods(copia):
    if copia in _gm("info")["carpetas"]:          # la copia solo aparece entera: sin ella no se toco ningun mod
        _gm("restaurar-mods", copia)


def _volver_ram(xms, xmx):
    ahora = _memoria("ver")
    if (ahora.get("xms_mb"), ahora.get("xmx_mb")) == (xms, xmx):
        return
    r = _memoria("deshacer")
    if not r.get("ok"):
        raise RuntimeError(r.get("error", "No se pudo cambiar la RAM. Prueba otra vez."))


def _volver_icono(habia):
    if SESION.modo == "windows":
        ruta, anterior = _icono_windows()
        if habia and os.path.isfile(anterior):
            os.replace(anterior, ruta)
        elif not habia and os.path.isfile(ruta):
            os.remove(ruta)
    elif habia:
        SESION.ejecutar(f"cd {SESION.sh(SESION.en_servidor())} && if [ -f server-icon.png.anterior ]; then mv server-icon.png.anterior server-icon.png; fi")
    else:
        SESION.ejecutar("rm -f " + SESION.sh(SESION.en_servidor("server-icon.png")))


DESHACER = {"props": lambda antes: _gm("props-volver", json.dumps(antes)), "lista": lambda mundo: _gm("lista-cargar", mundo, "copiar"),
            "mundo_nuevo": lambda nombre: _gm("quitar-mundo-nuevo", nombre), "nombre": _volver_nombre, "mod": _volver_mod,
            "mods": _volver_mods, "mods_fallido": lambda fallido: _gm("mods-volver", fallido), "loader": lambda: _gm("loader-deshacer"),
            "puerto_bedrock": abrir_puerto, "ram": _volver_ram, "icono": _volver_icono}


def deshacer_paso(paso):
    orden, *datos = paso
    DESHACER[orden](*datos)


# ---------------------------------------------------------------- RAM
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
    w._guardar_json(w.ARRANQUE, {**a, "xms": xms, "xmx": xmx})
    return {"ok": True}


def _memoria(*args):
    """memoria.py en la PC del servidor ('ver' como usuario; 'poner'/'deshacer' como root)."""
    if SESION.modo == "windows":
        return _memoria_windows(*args)
    ruta = f"/home/{SESION.usuario}/BlockHost/memoria.py"
    cmd = "python3 " + shlex.quote(ruta) + " " + " ".join(shlex.quote(a) for a in (*args, *de_servicio()))
    _, out, err = SESION.ejecutar(cmd) if args[0] == "ver" else SESION.root(cmd)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError((err or out or "La PC del servidor no contestó. Prueba otra vez.").strip()[-300:])
