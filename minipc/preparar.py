#!/usr/bin/env python3
"""BlockDeck - prepara el mundo por adelantado con Chunky, para que explorar no de tirones.

  ver                     que hace falta, los tamanos y como va (JSON)
  empezar TAMANO          pequeno, mediano o grande
  pausar | seguir | cancelar
  --seguir                el programa que lo cuida en Linux, hasta que termine

Quien genera el terreno es Chunky, dentro de Minecraft. Aqui se mira cada pocos segundos por su consola: si entra gente se pausa,
si se van sigue, y si el servidor se apaga espera a que prenda. Asi no importa que se cierre la ventana de BlockDeck.
En Windows lo hace el vigilante (winsrv.py guardian); en Linux, este mismo programa suelto. Lo que se pidio esta en BlockHost/preparar.json.
"""
import contextlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import despertador  # noqa: E402
import extras  # noqa: E402
import perfil  # noqa: E402

ARCHIVO = "preparar.json"
RADIOS = {"pequeno": 1000, "mediano": 2500, "grande": 5000}          # bloques desde el punto donde aparecen los jugadores
KB_POR_CHUNK, CHUNKS_POR_S = 9, 30           # lo de siempre en un mundo normal y una PC de casa
RESERVA_MB = 2048
VUELTA_S = 15
DESPIERTO_CADA_S = 600                       # cada cuanto se pide otra hora sin dormirse
TERMINADO = ("listo", "detenido", "error")
SIN_CHUNKY = "Chunky todavía no está funcionando. Reinicia el servidor y toca Seguir."
SIN_ESPACIO = "Queda poco espacio en la PC del servidor. Borra algo y toca Seguir."


# ---------------------------------------------------------------- lo que se pidio
def leer(p):
    d = despertador.leer_json_dict(os.path.join(p.datos, ARCHIVO)) or {}
    return d if d.get("tamano") in RADIOS and d.get("pedido") in ("correr", "pausa") and isinstance(d.get("mundo"), str) and isinstance(d.get("pct"), (int, float)) else None


def _guardar(p, d):
    despertador.escribir_atomico(os.path.join(p.datos, ARCHIVO), json.dumps(d))
    return d


def trabajando(d):
    return bool(d) and d["pedido"] == "correr" and d.get("estado") not in TERMINADO


def avanza(p):
    """Se esta generando terreno ahora: ni el servidor ni la PC se deben dormir."""
    d = leer(p)
    return trabajando(d) and d["estado"] == "avanza"


@contextlib.contextmanager
def _turno(p, nombre="preparar.lock", espera=20):
    """Un archivo bloqueado: el sistema lo suelta solo si el programa muere. Da False si otro lo tiene."""
    with open(os.path.join(p.datos, nombre), "a+b") as f:
        fin = time.monotonic() + espera
        while not (mio := _bloquear(f)) and time.monotonic() < fin:
            time.sleep(0.2)
        try:
            yield mio
        finally:
            if mio:
                _bloquear(f, soltar=True)


def _bloquear(f, soltar=False):
    f.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK if soltar else msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_UN if soltar else fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- Chunky, por la consola de Minecraft
def _consola(p):
    import novamc
    novamc.CONFIG["server_dir"] = p.carpeta
    try:
        return novamc.conectar_rcon()
    except (OSError, RuntimeError, struct.error):
        return None


def _gente(rc):
    import novamc
    return novamc.parse_list(rc.cmd("list"))[0]


def _avance(texto, mundo=""):
    """{pct, falta_s} de "...for MUNDO. Processed: 1200 chunks (12.34%), ETA: 0:12:34"; None si no hay nada en marcha. Solo se miran los numeros: Chunky habla varios idiomas."""
    texto = texto.partition(mundo)[2] or texto if mundo else texto          # puede haber otro mundo que alguien puso desde la consola
    m = re.search(r"\((\d+(?:[.,]\d+)?)\s*%\)", texto)
    if not m:
        return None
    falta = re.search(r"(\d+):(\d{1,2}):(\d{1,2})", texto[m.end():])
    h, mi, s = map(int, falta.groups()) if falta else (0, 0, 0)          # recien empezado dice 0:00:00: todavia no sabe
    return {"pct": min(100.0, float(m.group(1).replace(",", "."))), "falta_s": h * 3600 + mi * 60 + s or None}


def _mundo_chunky(p, mundo):
    """Con mods Chunky le dice por su nombre de adentro; con plugins, por su carpeta."""
    return mundo if extras.que_usa(extras.tipo_servidor(p.carpeta, p.datos)) == "plugins" else "minecraft:overworld"


def _tarea(p, mundo):
    """Lo que Chunky anoto de ese mundo: {pct, cancelada}. None si no anoto nada."""
    nombre = _mundo_chunky(p, mundo)
    for base in (os.path.join(p.carpeta, "plugins", "Chunky", "tasks"), os.path.join(p.carpeta, "config", "chunky", "tasks")):
        for raiz, _, archivos in os.walk(base):
            for a in archivos:
                try:
                    with open(os.path.join(raiz, a), encoding="utf-8", errors="replace") as f:
                        d = dict(l.strip().split("=", 1) for l in f if "=" in l)
                    if d.get("world") == nombre:
                        return {"pct": min(100.0, 100 * int(d["chunks"]) / _chunks(float(d["radius"]))), "cancelada": d.get("cancelled") == "true"}
                except (OSError, ValueError, KeyError, ZeroDivisionError):
                    continue
    return None


def _chunks(radio):
    return (2 * radio / 16) ** 2


def _comenzar(rc, p, d):
    # una vieja a medias se quita: si no, Chunky pregunta cual de las dos
    mundo = _mundo_chunky(p, d["mundo"])
    for orden in (f"cancel {mundo}", "confirm", f"world {mundo}", "spawn", f"radius {RADIOS[d['tamano']]}"):
        rc.cmd("chunky " + orden)
    rc.cmd("chunky shape square")
    if "/chunky confirm" in rc.cmd("chunky start"):          # solo pregunta si cree que no cabe en el disco
        return {"estado": "error", "motivo": SIN_ESPACIO}
    return {"estado": "avanza", "empezado": True}


def _continuar(rc, p, d):
    """Se habia pausado o el servidor se reinicio. Si Chunky dice que no hay nada, es que termino o que alguien lo quito desde la consola."""
    mundo = _mundo_chunky(p, d["mundo"])
    rc.cmd("chunky continue " + mundo)
    av, tarea = _avance(rc.cmd("chunky progress"), mundo), _tarea(p, d["mundo"])
    if av or (tarea and not tarea["cancelada"]):
        return {"estado": "avanza", **(av or {"pct": tarea["pct"]})}
    if (tarea["pct"] if tarea else d["pct"]) >= 95:
        return {"estado": "listo", "pct": 100, "falta_s": 0}
    return {"estado": "detenido"}


def _mirar(rc, p, d):
    """Lo que cambia en esta vuelta."""
    mundo = _mundo_chunky(p, d["mundo"])
    if _gente(rc):
        rc.cmd("chunky pause " + mundo)
        return {"estado": "jugadores"}
    texto = rc.cmd("chunky progress")
    av = _avance(texto, mundo)
    if not av and re.search(r"unknown|incorrect", texto, re.I):
        return {"estado": "error", "motivo": SIN_CHUNKY}
    if _libre_mb(p) < RESERVA_MB:
        rc.cmd("chunky pause " + mundo)
        return {"estado": "error", "motivo": SIN_ESPACIO}
    if not d["empezado"]:
        return _comenzar(rc, p, d)
    return {"estado": "avanza", **av} if av else _continuar(rc, p, d)


def _vuelta(p, d):
    if (perfil.leer_props(p.carpeta).get("level-name") or "world") != d["mundo"]:
        return {"estado": "otro_mundo"}
    rc = _consola(p)
    if not rc:
        return {"estado": "apagado"}
    try:
        return _mirar(rc, p, d)
    except (OSError, struct.error):          # se apago justo ahora
        return {"estado": "apagado"}
    finally:
        rc.cerrar()


def _no_dormir(p, d):
    """El que se apaga solo cuando no hay nadie no puede dormirlo a la mitad."""
    if d["estado"] != "avanza" or time.time() - d.get("despierto", 0) < DESPIERTO_CADA_S:
        return {}
    despertador.seguir_despierto(p.datos)
    return {"despierto": int(time.time())}


def paso(p, espera=0):
    """Una vuelta. True si todavia hay trabajo."""
    if not leer(p):          # casi siempre no hay nada: ni se abre el archivo del turno
        return False
    with _turno(p, espera=espera) as mio:
        d = leer(p)
        if not mio or not trabajando(d):
            return trabajando(d)
        antes = d["pct"]
        d = {**d, "motivo": "", **_vuelta(p, d)}
        d = {**d, "pct": max(antes, d["pct"])}          # al seguir, Chunky empieza a contar un momento despues
        _guardar(p, {**d, **_no_dormir(p, d)})
        return trabajando(d)


# ---------------------------------------------------------------- lo que pide la pantalla
def _puesto(p, tipo):
    carpeta = extras.carpetas(p.carpeta, tipo)[0]
    return any(str((extras.leer_jar(os.path.join(carpeta, n), tipo) or {}).get("id")).lower() == "chunky" for n in extras.jars(carpeta))


def _libre_mb(p):
    return shutil.disk_usage(p.carpeta).free >> 20


def _tamano(t):
    chunks = _chunks(RADIOS[t])
    return {"id": t, "bloques": RADIOS[t] * 2, "mb": round(chunks * KB_POR_CHUNK / 1024), "minutos": round(chunks / CHUNKS_POR_S / 60)}


def _pide_mb(t):
    return round(_tamano(t)["mb"] * 1.5) + RESERVA_MB


def ver(p):
    tipo = extras.tipo_servidor(p.carpeta, p.datos)
    usa = extras.que_usa(tipo)
    d = leer(p)
    if trabajando(d):
        lanzar(p)          # por si la PC se reinicio y nadie lo cuidaba
    libre, mundo = _libre_mb(p), perfil.leer_props(p.carpeta).get("level-name") or "world"
    return {"usa": usa, "puesto": bool(usa) and _puesto(p, tipo), "mundo": mundo, "hay_mundo": os.path.isfile(os.path.join(p.carpeta, mundo, "level.dat")), "libre_mb": libre,
            "tamanos": [{**_tamano(t), "cabe": libre >= _pide_mb(t)} for t in RADIOS],
            "trabajo": {k: d.get(k) for k in ("tamano", "mundo", "pedido", "estado", "pct", "falta_s", "motivo")} if d else None}


def empezar(p, tamano):
    if tamano not in RADIOS:
        raise ValueError("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")
    v = ver(p)
    if trabajando(leer(p)):
        raise ValueError("El mundo ya se está preparando.")
    if not v["usa"]:
        raise ValueError("Este servidor no acepta mods ni plugins, y para esto hace falta uno.")
    if not v["puesto"]:
        raise ValueError("Falta instalar Chunky. Instálalo y prueba otra vez.")
    if not v["hay_mundo"]:
        raise ValueError("Ese mundo todavía no existe. Prende el servidor una vez y prueba otra vez.")
    if v["libre_mb"] < _pide_mb(tamano):
        raise ValueError("No hay espacio para ese tamaño. Elige uno más pequeño o borra algo.")
    with _turno(p):
        _guardar(p, {"pedido": "correr", "tamano": tamano, "mundo": v["mundo"], "estado": "empieza", "empezado": False, "pct": 0, "falta_s": None, "motivo": ""})
    _echar_a_andar(p)
    return "Listo. Puedes cerrar BlockDeck: sigue solo en la PC del servidor."


def _echar_a_andar(p):
    paso(p, espera=20)
    lanzar(p)


def pausar(p):
    with _turno(p):
        d = leer(p)
        if not trabajando(d):
            raise ValueError("El mundo no se está preparando ahora.")
        _ordenar(p, d["mundo"], "pause {}")
        _guardar(p, {**d, "pedido": "pausa", "estado": "pausa"})
    return "En pausa. Sigue cuando tú quieras."


def seguir(p):
    with _turno(p):
        d = leer(p)
        if not d or trabajando(d) or d["estado"] == "listo":
            raise ValueError("No hay nada en pausa.")
        # si alguien lo quito desde la consola se empieza otra vez: lo que ya esta hecho se salta
        _guardar(p, {**d, "pedido": "correr", "empezado": d["empezado"] and d["estado"] != "detenido", "estado": "empieza", "motivo": ""})
    _echar_a_andar(p)
    return "Listo, sigue preparando el mundo."


def cancelar(p):
    with _turno(p):
        d = leer(p)
        if d and d["estado"] != "listo":
            _ordenar(p, d["mundo"], "cancel {}", "confirm")
        with contextlib.suppress(FileNotFoundError):
            os.remove(os.path.join(p.datos, ARCHIVO))
    return "Cancelado. Lo que ya estaba preparado se queda."


def _ordenar(p, mundo, *ordenes):
    """Apagado no hace falta: Chunky solo sigue si se le pide."""
    rc = _consola(p) if (perfil.leer_props(p.carpeta).get("level-name") or "world") == mundo else None
    if rc:
        try:
            for o in ordenes:
                rc.cmd("chunky " + o.format(_mundo_chunky(p, mundo)))
        finally:
            rc.cerrar()


# ---------------------------------------------------------------- quien lo cuida en Linux
def lanzar(p):
    """Suelto de quien lo abrio: sigue aunque se corte la conexion. En Windows no hace falta, lo hace el vigilante."""
    if os.name == "nt":
        return
    with _turno(p, "preparar-programa.lock", espera=0) as libre:
        if not libre:          # ya hay uno
            return
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "--seguir"], env={**os.environ, perfil.VARIABLE: p.id}, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def cuidar(p):
    with _turno(p, "preparar-programa.lock") as mio:
        while mio and paso(p, espera=20):
            time.sleep(VUELTA_S)


def main(a):
    p = perfil.actual()
    if a == ["ver"]:
        return ver(p)
    if a == ["--seguir"]:
        cuidar(p)
        return {}
    ordenes = {"pausar": pausar, "seguir": seguir, "cancelar": cancelar}
    if len(a) == 2 and a[0] == "empezar":
        return {"mensaje": empezar(p, a[1])}
    if len(a) == 1 and a[0] in ordenes:
        return {"mensaje": ordenes[a[0]](p)}
    raise ValueError("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(json.dumps({"ok": True, **main(sys.argv[1:])}))
    except (ValueError, OSError, struct.error) as e:
        print(json.dumps({"ok": False, "error": str(e) if type(e) is ValueError else "El servidor no contestó. Espera un momento y prueba otra vez."}))
        sys.exit(1)
