#!/usr/bin/env python3
"""
Cada vez que prende Minecraft es un arranque aparte: cuando empezo, cuando termino, con que codigo y por que. Asi un error de
ayer no sale como si acabara de pasar.

En Windows lo anota winsrv.py en ~/BlockHost/arranques.json (los ultimos 20). En Linux ya lo sabe systemd y no se guarda nada.

  {"pid", "inicio", "fin", "codigo", "motivo", "tipo", "version", "desde"}
  motivo   None (sigue), "apagado" (BlockDeck lo apago), "forzado" (no se apagaba y se cerro a la fuerza),
           "cerro" (termino bien por su cuenta: alguien escribio stop) o "cayo"
  desde    de que hora en adelante cuentan los registros: su inicio o, si acaba de volver a prender tras una caida, el de la que se cayo
"""
import json
import os
import subprocess
import time

import perfil

WINDOWS = os.name == "nt"
GUARDADOS = 20
REBOTE_S = 600          # si volvio a prender hace menos que esto, la causa de la caida todavia importa
_BIEN = (0, 143)        # 143: Java cerrado con aviso, que es como lo apaga systemd


def _ruta(p):
    return os.path.join(p.datos, "arranques.json")


def leer(p):
    try:
        with open(_ruta(p), encoding="utf-8") as f:
            lista = json.load(f)
    except (OSError, ValueError):
        return []
    bien = isinstance(lista, list) and all(isinstance(a, dict) and isinstance(a.get("pid"), int) and isinstance(a.get("inicio"), (int, float)) for a in lista)
    return lista if bien else []


def _guardar(p, lista):
    perfil.escribir_json(_ruta(p), lista[-GUARDADOS:])


def _json(p, nombre):
    try:
        with open(os.path.join(p.datos, nombre), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _que_es(p):
    s = _json(p, "config.json").get("servidor")
    return {k: s.get(k) if isinstance(s, dict) else None for k in ("tipo", "version")}


def empezo(p, pid, inicio):
    _guardar(p, leer(p) + [{"pid": pid, "inicio": inicio, "fin": None, "codigo": None, "motivo": None, **_que_es(p)}])


def _cambiar_ultimo(p, **cambios):
    lista = leer(p)
    if lista and any(lista[-1].get(k) != v for k, v in cambios.items()):
        _guardar(p, lista[:-1] + [{**lista[-1], **cambios}])


def anotar_motivo(p, motivo):
    """Lo apaga BlockDeck: que no parezca una caida."""
    lista = leer(p)
    if lista and not lista[-1].get("fin"):
        _cambiar_ultimo(p, motivo=motivo)


def termino(p, pid, fin, codigo):
    """La app y el vigilante lo pueden contar los dos, y a veces solo uno sabe el codigo: el que se sabe no se pierde."""
    lista = leer(p)
    if not lista or lista[-1]["pid"] != pid:
        return
    u = lista[-1]
    codigo = u.get("codigo") if codigo is None else codigo
    motivo = u["motivo"] if u.get("motivo") in ("apagado", "forzado") else "cerro" if codigo == 0 else "cayo"
    _cambiar_ultimo(p, fin=u.get("fin") or fin, codigo=codigo, motivo=motivo)


def _actual_windows(p):
    lista = leer(p)
    if not lista:          # prendio con un BlockDeck de antes, que no lo anotaba
        d = _json(p, "servidor.pid")
        if not isinstance(d.get("pid"), int) or not isinstance(d.get("inicio"), (int, float)):
            return None
        lista = [{"pid": d["pid"], "inicio": d["inicio"], "fin": None, "codigo": None, "motivo": None, **_que_es(p)}]
    a, antes = lista[-1], lista[-2] if len(lista) > 1 else {}
    rebote = antes.get("motivo") == "cayo" and a["inicio"] - (antes.get("fin") or 0) < REBOTE_S and time.time() - a["inicio"] < REBOTE_S
    return {**a, "desde": antes["inicio"] if rebote else a["inicio"]}


def _reloj():
    return time.clock_gettime(time.CLOCK_MONOTONIC)


def _actual_linux(p):
    campos = ("ExecMainStartTimestampMonotonic", "ExecMainExitTimestampMonotonic", "ExecMainCode", "ExecMainStatus", "ExecMainPID", "NRestarts")
    try:
        r = subprocess.run(["systemctl", "show", p.servicio, "--no-pager", "-p", ",".join(campos)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    dicho = dict(x.split("=", 1) for x in r.stdout.decode("utf-8", "replace").splitlines() if "=" in x)
    empezo_us, termino_us, como, estado, pid, reinicios = (int(dicho.get(c) or 0) if (dicho.get(c) or "").isdigit() else 0 for c in campos)
    if not empezo_us:
        return None
    base = time.time() - _reloj()          # systemd cuenta desde que prendio la PC
    inicio, fin = base + empezo_us / 1e6, base + termino_us / 1e6 if termino_us >= empezo_us else None
    # como: 1 salio solo con ese codigo; 2 o 3, lo cerro una senal (15: se le pidio)
    motivo = None if fin is None else "apagado" if (como == 1 and estado in _BIEN) or (como == 2 and estado == 15) else "cayo"
    rebote = reinicios > 0 and time.time() - inicio < REBOTE_S
    return {"pid": pid or None, "inicio": inicio, "fin": fin, "codigo": None if fin is None else estado, "motivo": motivo, **_que_es(p),
            "desde": inicio - REBOTE_S if rebote else inicio}


def actual(p):
    """El ultimo arranque de ese servidor, siga prendido o no. None si no se sabe."""
    return _actual_windows(p) if WINDOWS else _actual_linux(p)
