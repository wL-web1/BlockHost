#!/usr/bin/env python3
"""BlockDeck - los servidores de esta PC (ver perfil.py): verlos, agregar otro, cambiarle el nombre o quitarlo.

  servidores.py ver                 {"servidores": [{"id", "nombre", "instalado", "prendido", "puerto", "casa"}]}
  servidores.py crear NOMBRE        le aparta un sitio en la lista; el servidor lo pone despues instalar_servidor.py
  servidores.py nombrar ID NOMBRE
  servidores.py quitar ID           lo respalda y lo borra. Sus respaldos se quedan donde estan
  servidores.py servicio ID         (root, Linux) quita su servicio y sus relojes del sistema
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perfil  # noqa: E402

WINDOWS = os.name == "nt"
SYSTEMD = "/etc/systemd/system"
MAX_NOMBRE, MAX_SERVIDORES, MAX_ID = 40, 12, 24
RESPALDO_S = 3600
# en el primero, sus datos comparten carpeta con los programas de BlockDeck: solo se borra lo que es de un servidor
DEL_SERVIDOR = re.compile(r"arranque\.json\.borrando|(?:arranques?|caidas|cambiando|config|instalacion|opciones-instalacion|opciones-windows|reemplazo|router|bedrock|encierro|despertador-estado|dormido|horarios|horarios-estado)\.json|router\.json\.turno"
                          r"|instalacion.*\.log|guardian\.log.*|(?:guardian|servidor)\.pid|parado|soltar-puerto|horario-en-marcha|cambio-en-curso|guardado-en-pausa|modpack\.mrpack"
                          r"|(?:prendiendo|guardian|reemplazo)\.lock|respaldo-diario\.log")


class NoSePuede(ValueError):
    """str() es para la persona."""


# ---------------------------------------------------------------- la lista
def _fichas():
    """Las fichas de la lista. Si el archivo se dano, se rehace con las carpetas que hay: agregar uno no debe perder a los demas."""
    ruta = perfil.registro()
    fichas = perfil.leer_registro()
    try:
        with open(ruta, encoding="utf-8") as f:
            json.load(f)
    except FileNotFoundError:
        return fichas
    except (OSError, ValueError):
        carpeta = os.path.join(perfil.comun(), "servidores")
        otros = sorted(n for n in os.listdir(carpeta) if perfil.ID_OK.fullmatch(n)) if os.path.isdir(carpeta) else []
        return [{"id": perfil.PRINCIPAL}, *({"id": n, "nombre": n} for n in otros if n != perfil.PRINCIPAL)]
    return fichas


def _guardar(fichas):
    perfil.escribir_json(perfil.registro(), {"version": perfil.VERSION, "servidores": fichas}, ensure_ascii=False, indent=1)


def _nombre_ok(nombre):
    nombre = " ".join(str(nombre).split())
    if not 1 <= len(nombre) <= MAX_NOMBRE or not nombre.isprintable():
        raise NoSePuede("Escribe un nombre de hasta 40 letras.")
    return nombre


def _id_para(nombre, usados):
    """"Los Amigos" -> los-amigos. Nunca uno que ya exista ni la carpeta de uno que se borro (ahi siguen sus respaldos)."""
    limpio = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", limpio).strip("-")[:MAX_ID - 3].strip("-") or "servidor"
    n, ident = 1, base
    while ident == perfil.PRINCIPAL or ident in usados or os.path.exists(perfil.casa_normal(ident)):
        n += 1
        ident = f"{base}-{n}"
    return ident


def _hay_algo(carpeta):
    return os.path.isdir(carpeta) and bool(os.listdir(carpeta))


def crear(nombre):
    nombre, fichas = _nombre_ok(nombre), _fichas()
    if len(fichas) >= MAX_SERVIDORES:
        raise NoSePuede("Ya tienes muchos servidores en esta PC. Borra uno para crear otro.")
    ids = {f["id"] for f in fichas}
    if perfil.PRINCIPAL not in ids and not _hay_algo(perfil.actual(ident=perfil.PRINCIPAL).carpeta):
        ident = perfil.PRINCIPAL           # se borro el primero: su sitio vuelve a servir
    else:
        ident = _id_para(nombre, ids)
        os.makedirs(os.path.join(perfil.casa_normal(ident), perfil.DATOS))
    _guardar([*fichas, {"id": ident, "nombre": nombre}])
    return {"id": ident, "nombre": nombre}


def nombrar(ident, nombre):
    nombre, p = _nombre_ok(nombre), perfil.actual(ident=ident)
    _guardar([{**f, "nombre": nombre} if f["id"] == p.id else f for f in _fichas()])
    return {"id": p.id, "nombre": nombre}


# ---------------------------------------------------------------- como estan
def _prendidos(perfiles):
    """Los ids de los que estan corriendo."""
    if WINDOWS:
        import winsrv
        antes, vivos = winsrv.PERFIL, set()
        for p in perfiles:
            winsrv.usar(p)
            if winsrv.proceso() is not None:
                vivos.add(p.id)
        winsrv.usar(antes)
        return vivos
    try:
        r = subprocess.run(["systemctl", "is-active", *(p.servicio for p in perfiles)], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {p.id for p, e in zip(perfiles, r.stdout.split()) if e in ("active", "activating", "reloading", "deactivating")}


def ver():
    perfiles = perfil.todos()
    vivos = _prendidos(perfiles)
    return [{"id": p.id, "nombre": p.nombre, "instalado": _hay_algo(p.carpeta), "prendido": p.id in vivos,
             "puerto": perfil.puerto(perfil.leer_props(p.carpeta)),
             "casa": None if p.casa == perfil.casa_normal(p.id) else p.casa.replace(os.sep, "/")} for p in perfiles]


def ram_de_otros(ident, hogar=None):
    """MB que ya tienen apartados los demas servidores de la PC: para no darle a uno nuevo la RAM de otro."""
    total = 0
    for p in perfil.todos(hogar):
        if p.id == ident:
            continue
        try:
            if WINDOWS:
                with open(os.path.join(p.datos, "arranque.json"), encoding="utf-8") as f:
                    total += int(json.load(f).get("xmx") or 0)
            else:
                with open(os.path.join(SYSTEMD, p.servicio + ".service"), encoding="utf-8") as f:
                    m = re.search(r"-Xmx(\d+)([MG])", f.read())
                    total += int(m.group(1)) * (1024 if m.group(2) == "G" else 1) if m else 0
        except (OSError, ValueError, AttributeError):
            continue
    return total


# ---------------------------------------------------------------- quitarlo
def _respaldar(p):
    aqui = os.path.join(os.path.dirname(os.path.abspath(__file__)), "respaldo.py")
    orden = [sys.executable, "--script", "respaldo.py"] if getattr(sys, "frozen", False) else [sys.executable, aqui]
    r = subprocess.run(orden, env={**os.environ, perfil.VARIABLE: p.id, "PYTHONIOENCODING": "utf-8"}, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=RESPALDO_S, creationflags=0x08000000 if WINDOWS else 0)
    if r.returncode:
        print((r.stdout + r.stderr).decode("utf-8", "replace")[-600:], file=sys.stderr)
        raise NoSePuede("No se pudo hacer el último respaldo, así que no se borró nada.")


def _soltar_windows(p):
    """Su vigilante y su arranque con Windows."""
    import winsrv
    winsrv.usar(p)
    winsrv.parar_guardian()
    winsrv.quitar_inicio()
    import encierro
    encierro.quitar(winsrv)
    if winsrv.tarea_activada():
        try:
            winsrv.poner_tarea(False)
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:          # sin permiso se queda: al no haber servidor no hace nada
            print(f"{type(e).__name__}: {e}", file=sys.stderr)


def _borrar_carpeta(ruta):
    """Primero la aparta: si Windows no deja (algo la tiene abierta), sigue entera y no se borro nada."""
    if os.path.islink(ruta):
        os.unlink(ruta)
        return
    if not os.path.isdir(ruta):
        return
    aparte = ruta + ".borrando"
    shutil.rmtree(aparte, ignore_errors=True)
    try:
        os.rename(ruta, aparte)
    except OSError as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        raise NoSePuede("Otro programa está usando la carpeta del servidor. Ciérralo y prueba otra vez.") from None
    shutil.rmtree(aparte, ignore_errors=True)


def _misma(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def quitar(ident):
    p = perfil.actual(ident=ident)
    if p.id != perfil.PRINCIPAL and any(_misma(p.carpeta, o.carpeta) or _misma(p.datos, o.datos) for o in perfil.todos() + [perfil.actual(ident=perfil.PRINCIPAL)] if o.id != p.id):
        raise NoSePuede("Ese servidor usa la carpeta de otro, así que no se borró nada.")
    if p.id in _prendidos([p]):
        raise NoSePuede("Apaga el servidor antes de borrarlo.")
    hay = _hay_algo(p.carpeta)
    if hay:
        _respaldar(p)
    arranque = os.path.join(p.datos, "arranque.json")
    if os.path.isfile(arranque):          # sin esto nadie puede volver a lanzar su vigilante mientras se borra
        os.replace(arranque, arranque + ".borrando")
    if WINDOWS:
        _soltar_windows(p)
    try:
        _borrar_carpeta(p.carpeta)
    except NoSePuede:
        if os.path.isfile(arranque + ".borrando"):
            os.replace(arranque + ".borrando", arranque)
        raise
    import router
    cerrada = router.olvidar_de(p)             # ahora si: el servidor ya no esta, y router.json todavia dice que puerto era
    if p.id == perfil.PRINCIPAL:
        for n in os.listdir(p.datos) if os.path.isdir(p.datos) else []:
            if DEL_SERVIDOR.fullmatch(n):
                try:
                    os.remove(os.path.join(p.datos, n))
                except OSError:
                    pass                       # un candado que todavia tiene alguien: no guarda nada del servidor
    else:
        shutil.rmtree(p.datos, ignore_errors=True)      # el servidor ya no esta: si algo suelto no se deja borrar, no importa
    quedan = [f for f in _fichas() if f["id"] != p.id]
    if quedan:
        _guardar(quedan)
    elif os.path.exists(perfil.registro()):
        os.remove(perfil.registro())           # sin ninguno: como en una PC nueva
    try:
        os.rmdir(p.casa) if p.id != perfil.PRINCIPAL else None
    except OSError:
        pass                                   # ahi siguen sus respaldos
    if WINDOWS:
        import java_propio
        java_propio.limpiar()
    return {"respaldos": p.respaldos if _hay_algo(p.respaldos) else None, "router": cerrada}


def quitar_servicio(ident):
    """Como root: solo nombres que forma BlockDeck, nunca los que mande otro."""
    if not perfil.ID_OK.fullmatch(ident):
        raise NoSePuede("Ese servidor no es válido.")
    import despertador
    import entrada_systemd
    import horarios_systemd
    import respaldo_diario
    servicio = perfil.servicio_de(ident)
    nombres = [f"{servicio}.service", *respaldo_diario.unidades(servicio), *horarios_systemd.unidades(servicio), *entrada_systemd.unidades(servicio),
               despertador.unidad_de(ident) + ".service"]
    puestos = [n for n in nombres if os.path.exists(os.path.join(SYSTEMD, n))]
    for n in puestos:
        subprocess.run(["systemctl", "disable", "--now", n], capture_output=True, timeout=300)
    for n in puestos:
        os.remove(os.path.join(SYSTEMD, n))
    shutil.rmtree(os.path.join(SYSTEMD, f"{servicio}.service.d"), ignore_errors=True)
    subprocess.run(["systemctl", "daemon-reload"], capture_output=True, timeout=60)
    return {"quitados": puestos}


def main(args):
    os.environ.pop(perfil.VARIABLE, None)          # aqui se trata de todos, y el que se manejaba puede ser justo el que se borro
    orden, resto = (args[0], args[1:]) if args else ("", [])
    hacer = {"ver": (0, lambda: {"servidores": ver()}), "crear": (1, crear), "nombrar": (2, nombrar), "quitar": (1, quitar), "servicio": (1, quitar_servicio)}.get(orden)
    if not hacer or len(resto) != hacer[0]:
        print("Uso: servidores.py ver | crear NOMBRE | nombrar ID NOMBRE | quitar ID | servicio ID", file=sys.stderr)
        return 2
    try:
        r = {"ok": True, **hacer[1](*resto)}
    except ValueError as e:
        r = {"ok": False, "error": str(e)}
    except (OSError, subprocess.SubprocessError) as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        r = {"ok": False, "error": "No se pudo hacer. Prueba otra vez."}
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
