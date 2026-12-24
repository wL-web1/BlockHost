#!/usr/bin/env python3
"""BlockDeck - cambiar la version de Minecraft o el tipo del servidor, sin perder el mundo.

  revisar [TIPO VERSION]     que servidor es y que pasa con cada mod o plugin al cambiar (JSON)

Lo usa tambien instalar_servidor.py: aparta el servidor de antes, instala el nuevo, copia lo suyo (copiar) y pone los mods
que sirven (poner_mods). Si no prende, el de antes vuelve entero: por eso se copia y no se mueve.
"""
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras  # noqa: E402
import perfil  # noqa: E402
import traer  # noqa: E402

# lo del programa de antes: el nuevo trae lo suyo o lo hace otra vez
DEL_PROGRAMA = {"logs", "crash-reports", "debug", ".fabric", ".quilt", ".mixin.out", "libraries", "versions", "cache", "bundler", ".paper-remapped", ".trayendo"}
ARCHIVOS_PROGRAMA = re.compile(r".*\.jar|run\.(sh|bat)|user_jvm_args\.txt|version_history\.json|\.novamc-version|\.fabric-installer.*|fabric-server-launcher\.properties|session\.lock", re.I)
SIGUE, CAMBIA, APAGA = "sigue", "cambia", "apaga"


# ---------------------------------------------------------------- que hay
def actual(srv):
    """{"tipo", "version", "mundo"}: la version es la mas nueva entre la del servidor y la de sus mundos."""
    with traer.fuente(srv) as f:
        d = traer._que_es(f, srv)
    return {"tipo": extras.tipo_servidor(srv), "version": d["version"], "mundo": d["version_mundo"]}


def comprobar(hay, tipo, version):
    if traer.tupla(version) < traer.tupla(hay["version"]):
        raise ValueError(f"Tu servidor ya usa Minecraft {hay['version']} y un mundo no se puede bajar a {version}. Para volver atrás, restaura un respaldo de antes.")
    if version == hay["version"] and tipo == hay["tipo"]:
        raise ValueError("Tu servidor ya es así. Elige otra versión u otro tipo.")


# ---------------------------------------------------------------- los mods
def _pide(v):
    return {d["project_id"] for d in v.get("dependencies") or [] if d.get("dependency_type") == "required" and d.get("project_id")}


def plan(srv, tipo_antes, tipo, version):
    """Que pasa con cada .jar: [{archivo, estado, version (de Modrinth)}], y lo que hay que sumar: [version de Modrinth]."""
    if not extras.que_usa(tipo_antes) or extras.que_usa(tipo_antes) != extras.que_usa(tipo):
        return [], []          # el tipo nuevo ni los mira: se quedan en su carpeta
    hay = extras.huellas(extras.carpetas(srv, tipo)[0])
    if not hay:
        return [], []
    sirve = {"hashes": list(hay), "algorithm": "sha512", "loaders": list(extras.LOADERS[tipo]), "game_versions": [version]}
    ahora, nuevas = extras.pedir("/version_files", {"hashes": list(hay), "algorithm": "sha512"}), extras.pedir("/version_files/update", sirve)
    quedan = {}          # huella -> la version que se queda
    for h in hay:
        v = ahora.get(h)
        if v and version in (v.get("game_versions") or []) and set(v.get("loaders") or []) & set(extras.LOADERS[tipo]):
            quedan[h] = v
        elif h in nuevas:
            quedan[h] = nuevas[h]
    # uno que necesita a otro que no existe para esa version tampoco puede quedarse: el servidor no prenderia
    sumar = []
    while True:
        tiene = {v["project_id"] for v in [*quedan.values(), *sumar]}
        falta = {h: _pide(v) - tiene for h, v in quedan.items() if _pide(v) - tiene}
        if not falta:
            break
        h, piden = next(iter(falta.items()))
        try:
            for p in sorted(piden):
                sumar += extras.cadena(p, tipo, version, tiene | {v["project_id"] for v in sumar})
        except LookupError:
            del quedan[h]
    usan = set().union(*(_pide(v) for v in quedan.values()), *(_pide(v) for v in sumar)) if quedan else set()
    lista = [{"archivo": n, "estado": APAGA if h not in quedan else SIGUE if quedan[h] is ahora.get(h) else CAMBIA, "version": quedan.get(h)} for h, n in hay.items()]
    return sorted(lista, key=lambda x: x["archivo"].lower()), [v for v in sumar if v["project_id"] in usan]


def poner_mods(carpeta, tipo, lista, sumar, avisar=lambda n, de: None):
    """Baja los que cambian y apaga los que no sirven. -> los apagados"""
    activos, apagados = extras.carpetas(carpeta, tipo)
    bajar = [x for x in lista if x["estado"] == CAMBIA]
    for i, x in enumerate([*bajar, *({"version": v} for v in sumar)], 1):
        nombre, _ = extras.bajar(x["version"], activos)
        if x.get("archivo") and x["archivo"] != nombre:
            os.remove(os.path.join(activos, x["archivo"]))
        avisar(i, len(bajar) + len(sumar))
    fuera = [x["archivo"] for x in lista if x["estado"] == APAGA]
    if fuera:
        os.makedirs(apagados, exist_ok=True)
    for n in fuera:
        os.replace(os.path.join(activos, n), os.path.join(apagados, n))
    return fuera


# ---------------------------------------------------------------- copiar lo de antes
def _suyo(srv):
    """[(ruta relativa, bytes)] de lo que no es del programa. Los enlaces no se siguen."""
    res = []
    for raiz, dirs, archivos in os.walk(srv):
        arriba = raiz == srv
        if arriba:
            dirs[:] = [d for d in dirs if d not in DEL_PROGRAMA]
        for n in archivos:
            ruta = os.path.join(raiz, n)
            if n == "session.lock" or arriba and ARCHIVOS_PROGRAMA.fullmatch(n) or os.path.islink(ruta) or not os.path.isfile(ruta):
                continue
            res.append((os.path.relpath(ruta, srv), os.path.getsize(ruta)))
    return res


def hay_espacio(srv):
    ocupa = sum(b for _, b in _suyo(srv))
    if shutil.disk_usage(srv).free < ocupa + traer.RESERVA:
        raise ValueError(f"No hay espacio para copiarlo. Se necesitan {(ocupa + traer.RESERVA) / (1 << 30):.1f} GB libres.")


def copiar(antes, carpeta, tipo, avisar=lambda pct: None):
    """Mundos, mods, ajustes, listas y permisos, tal como estaban."""
    van = _suyo(antes)
    total, hecho, ultimo = sum(b for _, b in van) or 1, 0, -1
    for r, b in van:
        destino = os.path.join(carpeta, r)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        shutil.copy2(os.path.join(antes, r), destino)
        hecho += b
        if hecho * 100 // total != ultimo:
            ultimo = hecho * 100 // total
            avisar(ultimo)
    traer._juntar_dimensiones(carpeta, tipo)


def preparar(srv, tipo, version):
    """Antes de tocar nada: se puede?, cabe? y que pasa con cada mod. -> (lista, sumar)"""
    hay = actual(srv)
    comprobar(hay, tipo, version)
    hay_espacio(srv)
    return plan(srv, hay["tipo"], tipo, version)


def main(args):
    srv = perfil.actual().carpeta
    if len(args) not in (1, 3) or args[0] != "revisar":
        raise ValueError("Faltan datos o están mal escritos. Revísalos y prueba otra vez.")
    hay = actual(srv)
    if len(args) == 1:
        return {"ok": True, "tipo": hay["tipo"], "version": hay["version"]}
    comprobar(hay, args[1], args[2])
    lista, sumar = plan(srv, hay["tipo"], args[1], args[2])
    usa = extras.que_usa(hay["tipo"])
    pierde = usa if usa and usa != extras.que_usa(args[1]) and extras.huellas(extras.carpetas(srv, hay["tipo"])[0]) else ""
    return {"ok": True, "tipo": hay["tipo"], "version": hay["version"], "usa": usa, "pierde": pierde, "sumar": len(sumar),
            "mods": [{"archivo": x["archivo"], "estado": x["estado"], "a": (x["version"] or {}).get("version_number", "") if x["estado"] == CAMBIA else ""} for x in lista]}


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except (ValueError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e) if type(e) is ValueError or type(e).__name__ == "SinInternet" else "No se pudo revisar tu servidor. Prueba otra vez."}, ensure_ascii=False))
        sys.exit(1)
