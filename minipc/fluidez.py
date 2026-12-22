#!/usr/bin/env python3
"""¿Va bien el servidor, va justo o va lento? Mide unos segundos y lo dice en palabras simples, con la causa y como arreglarla.

  fluidez.py            mide y escribe el veredicto en JSON

`veredicto(medidas)` no mide nada: con las mismas medidas siempre dice lo mismo (asi se prueba).
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras  # noqa: E402
import novamc  # noqa: E402

VENTANA_S = 300                 # cuanto se mira hacia atras en el registro
TICKS_VENTANA = VENTANA_S * 20  # el juego va a 20 pasos por segundo
MS_LENTO, MS_JUSTO = 50, 40     # cada paso tiene 50 ms; pasados de ahi, el juego va en camara lenta
VISION_ALTA, VISION_BIEN = 10, 8
SIMULACION_ALTA, SIMULACION_BIEN = 8, 6
MODS_MUCHOS = 30
VERIFICAR = {"ir": "ajustes/rendimiento", "texto": "Ver programas"}
RE_ATRASO = re.compile(r"^\[(\d\d):(\d\d):(\d\d)[^\]]*\].*Can't keep up!.*?(\d+) ticks? behind")
RE_LINEA = re.compile(r"^\[(\d\d):(\d\d):(\d\d)")


# ---------------------------------------------------------------- el veredicto
def _nivel(m):
    mspt, atraso = m.get("mspt") or 0, m.get("atraso_ticks") or 0
    if m.get("sin_memoria") or mspt > MS_LENTO or atraso > TICKS_VENTANA * .05:
        return "lento"
    if mspt > MS_JUSTO or atraso > TICKS_VENTANA * .007 or _pc_sin_memoria(m):
        return "justo"
    return "bien"


def _pc_sin_memoria(m):
    libre, total = m.get("disponible_mb"), m.get("total_mb") or 0
    return libre is not None and libre < max(300, total * .04)


def _causas(m):
    """La primera que se cumple es la que se dice: van de la mas segura a la mas supuesta."""
    xmx, mods = m.get("xmx_mb") or 0, m.get("mods") or 0
    vision, simulacion = m.get("vision") or 0, m.get("simulacion") or 0
    programa = m.get("otro_programa")
    yield m.get("sin_memoria"), "memoria_servidor", "Minecraft se quedó sin memoria", "Dale más RAM al servidor.", {"ir": "ajustes/ram", "texto": "Cambiar la RAM"}
    yield (_pc_sin_memoria(m), "memoria_pc", "A la PC del servidor casi no le queda memoria",
           "Cierra otros programas o dale menos RAM a Minecraft.", {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})
    yield (m.get("temp_c") or 0) >= 90, "calor", "La PC del servidor está muy caliente", "Se frena sola para no dañarse. Limpia el polvo y deja que le entre aire.", VERIFICAR
    yield ((m.get("otros_cpu_pct") or 0) >= 40 and (m.get("cpu_pct") or 0) >= 85, "otros_programas", "Otros programas usan el procesador",
           f"El que más usa es {programa}. Ciérralo si no lo necesitas." if programa else "Cierra los que no necesites en la PC del servidor.", VERIFICAR)
    yield (m.get("espera_disco_pct") or 0) >= 25, "disco", "El disco de la PC no da abasto", "Algo está leyendo o copiando mucho. Espera a que termine o ciérralo.", VERIFICAR
    yield (0 < xmx < (3072 if mods > MODS_MUCHOS else 1536), "memoria_servidor", "El servidor tiene poca RAM",
           "Con más RAM va a ir mejor.", {"ir": "ajustes/ram", "texto": "Cambiar la RAM"})
    cambios = {k: str(v) for k, v, alta in (("view-distance", VISION_BIEN, vision > VISION_ALTA), ("simulation-distance", SIMULACION_BIEN, simulacion > SIMULACION_ALTA)) if alta}
    yield (bool(cambios), "distancia", "El mundo se carga muy lejos de cada jugador", "Bajar la distancia de visión casi no se nota y ayuda mucho.",
           {"cambio": {"tipo": "ajustes_servidor", "cambios": cambios}, "texto": "Bajar la distancia"})
    yield (mods > MODS_MUCHOS, "mods", "Hay muchos mods", "Desactiva los que no uses y mira si mejora.", {"ir": "contenido/mods", "texto": "Ver mods"})
    yield True, "mundo", "El mundo le está dando mucho trabajo", "Suele ser por granjas grandes o muchos animales juntos. Reiniciar ayuda un rato.", {"accion": {
        "tipo": "servicio", "nombre": "minecraft", "accion": "restart"}, "texto": "Reiniciar servidor"}       # "minecraft": la app reinicia el servidor abierto (su servicio)


def veredicto(m):
    """{estado: apagado|bien|justo|lento, titulo, texto, causa, arreglo}"""
    if not m.get("encendido"):
        return {"estado": "apagado", "titulo": "", "texto": "", "causa": None, "arreglo": None}
    nivel = _nivel(m)
    if nivel == "bien":
        return {"estado": "bien", "titulo": "Va bien", "texto": "", "causa": None, "arreglo": None}
    _, causa, titulo, texto, arreglo = next(c for c in _causas(m) if c[0])
    return {"estado": nivel, "titulo": titulo, "texto": texto, "causa": causa, "arreglo": arreglo}


# ---------------------------------------------------------------- las medidas
def atrasos(registro, ahora=None):
    """(pasos perdidos, se quedo sin memoria) en los ultimos VENTANA_S segundos de latest.log."""
    ahora = ahora or time.localtime()
    seg_ahora = ahora.tm_hour * 3600 + ahora.tm_min * 60 + ahora.tm_sec
    ticks, sin_memoria, reciente = 0, False, False
    for linea in registro.splitlines():
        h = RE_LINEA.match(linea)
        if h:                                          # las lineas sin hora son de la anterior (un error largo)
            hora, minuto, segundo = map(int, h.groups())
            reciente = (seg_ahora - (hora * 3600 + minuto * 60 + segundo)) % 86400 <= VENTANA_S
        if not reciente:
            continue
        a = RE_ATRASO.match(linea)
        ticks += int(a.group(4)) if a else 0
        sin_memoria = sin_memoria or "java.lang.OutOfMemoryError" in linea
    return ticks, sin_memoria


def _cola(ruta, cuanto=400_000):
    try:
        with open(ruta, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - cuanto))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def _mb(texto):
    m = re.search(r"-Xmx(\d+)([gGmMkK]?)", texto or "")
    if not m:
        return None
    n, u = int(m.group(1)), m.group(2).lower()
    return n * 1024 if u == "g" else n // 1024 if u == "k" else n if u == "m" else n // 1048576


def _pasos():
    """Lo que tarda cada paso del juego. Solo lo dice Minecraft 1.20.3 o mas nuevo; si no, {}."""
    try:
        rcon = novamc.conectar_rcon()
    except Exception:
        return {}
    try:
        return novamc.parse_tick(rcon.cmd("tick query"))
    except Exception:
        return {}
    finally:
        rcon.cerrar()


def _pid_servicio():
    """El proceso principal del servicio de este servidor (0 si esta apagado). Con varios servidores hay varios Java."""
    v = (novamc.cmd("systemctl", "show", novamc.PERFIL.servicio, "-p", "MainPID", "--value") or "").strip()
    return int(v) if v.isdigit() else 0


def _pc_linux():
    d = novamc.lista_procesos(1.0)
    pid = _pid_servicio()
    java = next((p for p in d["procesos"] if pid and p["nombre"] == "java" and pid in (p["pid"], p.get("ppid"))), None)
    otros = [p for p in d["procesos"] if not java or p["pid"] != java["pid"]]
    espera = novamc.uso_cpu(0.5)["iowait_pct"]
    return _resumen(d["cpu_total_pct"], java, otros, d["memoria"], espera, novamc.temperaturas()["max_c"])


def _pc_windows():
    import psutil
    import winsrv
    srv = winsrv.proceso()
    pid = getattr(srv, "pid", None)
    procesos = [p for p in psutil.process_iter(["pid", "name", "cmdline"]) if p.pid]
    psutil.cpu_percent()
    for p in procesos:
        _cpu(p)
    time.sleep(1)
    nucleos, lista = psutil.cpu_count() or 1, []
    for p in procesos:
        lista.append({"pid": p.pid, "nombre": p.info["name"] or "?", "cmd": " ".join(p.info["cmdline"] or []), "cpu_pct": _cpu(p) / nucleos})
    vm = psutil.virtual_memory()
    memoria = {"disponible_mb": vm.available / 1048576, "total_mb": vm.total / 1048576}
    return _resumen(psutil.cpu_percent(), next((p for p in lista if p["pid"] == pid), None), [p for p in lista if p["pid"] != pid], memoria, None, None)


def _cpu(p):
    import psutil
    try:
        return p.cpu_percent()
    except psutil.Error:           # se cerro mientras se media, o es de Windows y no deja
        return 0.0


def _resumen(cpu, java, otros, memoria, espera, temp):
    peor = max(otros, key=lambda p: p["cpu_pct"], default=None)
    return {"encendido": java is not None, "cpu_pct": cpu, "otros_cpu_pct": round(sum(p["cpu_pct"] for p in otros), 1),
            "otro_programa": peor["nombre"] if peor and peor["cpu_pct"] >= 10 else None, "xmx_mb": _mb(java["cmd"]) if java else None,
            "disponible_mb": round(memoria["disponible_mb"]), "total_mb": round(memoria["total_mb"]), "espera_disco_pct": espera, "temp_c": temp}


def _entero(v):
    return int(v) if str(v or "").isdigit() else 0


def medir():
    carpeta = novamc.CONFIG["server_dir"]
    m = _pc_windows() if sys.platform.startswith("win") else _pc_linux()
    if not m["encendido"]:
        return m
    props = novamc._props_servidor()
    m["atraso_ticks"], m["sin_memoria"] = atrasos(_cola(os.path.join(carpeta, "logs", "latest.log")))
    try:
        m["mods"] = sum(n.endswith(".jar") for n in os.listdir(extras.carpetas(carpeta, extras.tipo_servidor(carpeta))[0]))
    except OSError:
        m["mods"] = 0
    pasos = _pasos()
    return {**m, "vision": _entero(props.get("view-distance")), "simulacion": _entero(props.get("simulation-distance")),
            "mspt": pasos.get("mspt"), "tps": pasos.get("tps")}


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    _m = medir()
    print(json.dumps({**veredicto(_m), "medidas": _m}, ensure_ascii=False))
