"""Crear un servidor nuevo (asistente)."""
import json
import os
import re
import shlex
import subprocess
import time

import modpacks
import perfil
import reemplazo
import traidos
from nucleo import anotar, cargar
from ordenes import _texto
from raiz_cliente import NO_REMOTO
from sesiones import SESION, _winsrv, script_cmd
from versiones import LOADER_MC_OK, MODS_FABRIC, TIPOS_SERVIDOR, VERSION_MC_OK


ESPERA_INSTALADOR_S = 30
INSTALADOR = [None]       # en Windows: el proceso del instalador


def estado_instalacion():
    if SESION.modo == "windows":
        w = _winsrv()
        nova = w.NOVA
        progreso = cargar(os.path.join(nova, "instalacion.json"), {})
        cfg = cargar(os.path.join(nova, "config.json"), {}) or {}
        carpeta = os.path.isdir(w.DIR) and bool(os.listdir(w.DIR))
        servicio = w.leer_arranque() is not None
        instalando = (INSTALADOR[0] is not None and INSTALADOR[0].poll() is None) or bool(progreso and not progreso.get("fin") and _instalando_windows())
        return {"instalado": carpeta and servicio, "carpeta": carpeta, "servicio": servicio, "instalando": instalando,
                "puede": True, "windows": True, "progreso": progreso or None,
                "servidor": cfg.get("servidor") if isinstance(cfg.get("servidor"), dict) else None}
    datos = SESION.sh(SESION.en_casa(perfil.DATOS))
    _, out, _ = SESION.ejecutar(f"test -n \"$(ls -A {SESION.sh(SESION.en_servidor())} 2>/dev/null)\" && echo CARPETA; "
                                f"systemctl cat {SESION.servicio} >/dev/null 2>&1 && echo SERVICIO; "
                                "pgrep -f '[i]nstalar_servidor[.]py' >/dev/null && echo INSTALANDO; "     # [i]: que no se encuentre a si mismo
                                f"command -v systemctl >/dev/null && echo PUEDE; echo @@CFG; cat {datos}/config.json 2>/dev/null; "
                                f"echo; echo @@EST; cat {datos}/instalacion.json 2>/dev/null")
    marcas, _, resto = out.partition("@@CFG")
    cfg_txt, _, js = resto.partition("@@EST")
    try:
        progreso = json.loads(js) if js.strip() else None
    except ValueError:
        progreso = None
    try:
        servidor = (json.loads(cfg_txt) or {}).get("servidor") if cfg_txt.strip() else None
    except (ValueError, AttributeError):
        servidor = None
    return {"instalado": "CARPETA" in marcas and "SERVICIO" in marcas, "carpeta": "CARPETA" in marcas,
            "servicio": "SERVICIO" in marcas, "instalando": "INSTALANDO" in marcas, "puede": "PUEDE" in marcas,
            "progreso": progreso, "servidor": servidor if isinstance(servidor, dict) else None}


_MIRADA = [None]           # la sesion y el servidor en los que ya se miro si quedo un reemplazo a medias


def recuperar_reemplazo():
    """Si se fue la luz mientras se cambiaba el servidor por otro, el de antes vuelve a quedar como estaba."""
    donde = (SESION._actual, SESION.id_servidor)
    if SESION._pw is None or SESION.modo == "agente" or _MIRADA[0] == donde:
        return
    if SESION.modo == "windows":
        if not os.path.isfile(os.path.join(_winsrv().NOVA, "reemplazo.json")) or _instalando_windows():
            _MIRADA[0] = donde
            return
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/instalar_servidor.py --windows volver", timeout=300)
    else:
        _, out, _ = SESION.ejecutar(f"test -f {SESION.sh(SESION.en_casa(perfil.DATOS))}/reemplazo.json && ! pgrep -f '[i]nstalar_servidor[.]py' >/dev/null && echo A_MEDIAS")
        if "A_MEDIAS" not in out:
            _MIRADA[0] = donde
            return
        u = SESION.usuario
        codigo, out, err = SESION.root(f"env {perfil.VARIABLE}={SESION.id_servidor} python3 /home/{u}/BlockHost/instalar_servidor.py {u} volver", timeout=300)
    anotar(f"servidor nuevo a medias -> {'volvio el de antes' if codigo == 0 else 'error: ' + (err or out).strip()[-200:]}")
    if codigo == 0:                       # solo se da por mirado si salio bien: si no, se intenta en la vuelta siguiente
        _MIRADA[0] = donde


_SIN_PAUSA = [None]        # la sesion y el servidor en los que ya se vio que Minecraft guarda solo


def mirar_pausa():
    """Un respaldo (o una copia de un mundo) no termino bien: hay que ver si dejo a Minecraft sin guardar."""
    _SIN_PAUSA[0] = None


def recuperar_guardado():
    donde = (SESION._actual, SESION.id_servidor)
    if SESION._pw is None or SESION.modo == "agente" or _SIN_PAUSA[0] == donde:
        return
    if SESION.modo == "windows" and not os.path.exists(os.path.join(_winsrv().NOVA, "guardado-en-pausa")):
        _SIN_PAUSA[0] = donde
        return
    codigo, out, _ = SESION.ejecutar("python3 ~/BlockHost/respaldo.py --reanudar")
    if codigo == 0 and "EN_USO" not in out:
        _SIN_PAUSA[0] = donde


def _instalando_windows():
    """El instalador va aparte: sigue aunque se haya cerrado el BlockHost que lo empezo."""
    import psutil
    for p in psutil.process_iter(["cmdline"]):
        orden = p.info["cmdline"] or []
        if any(os.path.basename(x) == "instalar_servidor.py" for x in orden) and "volver" not in orden:
            return True
    return False


def instalar_servidor(d):
    tipo, ver, loader = d.get("servidor") or "fabric", d.get("version"), d.get("loader") or ""     # d["tipo"] es la accion
    if tipo not in TIPOS_SERVIDOR:
        raise ValueError("Elige qué tipo de servidor quieres.")
    if not (isinstance(ver, str) and VERSION_MC_OK.match(ver)):
        raise ValueError("Esa versión no es válida. Elige otra de la lista.")
    if not (isinstance(loader, str) and (not loader or LOADER_MC_OK.match(loader))):
        raise ValueError("Esa versión no es válida. Elige otra de la lista.")
    if d.get("eula") is not True:
        raise ValueError("Acepta la licencia de Minecraft (EULA) para seguir.")
    jugador = d.get("jugador") or ""
    if not isinstance(jugador, str) or jugador and not re.fullmatch(r"[A-Za-z0-9_]{3,16}", jugador):
        raise ValueError("Tu nombre en Minecraft debe tener de 3 a 16 letras, números o _.")
    try:
        maximo = int(d.get("max_jugadores") or 10)
        ram = int(d.get("ram_mb") or 0)
    except (TypeError, ValueError):
        raise ValueError("La RAM y el máximo de jugadores tienen que ser números.")
    if ram and not 512 <= ram <= 262144:
        raise ValueError("Elige entre 512 MB y 256 GB de RAM.")
    op = {"tipo": tipo, "version": ver, "loader": loader, "eula": True, "jugador": jugador,
          "motd": _texto(d.get("motd") or "Mi servidor de Minecraft", 59),
          "dificultad": d.get("dificultad") if d.get("dificultad") in ("peaceful", "easy", "normal", "hard") else "easy",
          "modo": d.get("modo") if d.get("modo") in ("survival", "creative", "adventure") else "survival",
          "max_jugadores": max(1, min(maximo, 100)), "ram_mb": ram,
          "mods": list(MODS_FABRIC) if tipo == "fabric" else [], "reemplazar": d.get("reemplazar") is True,
          **({"modpack": m} if (m := modpacks.validar(d)) else {})}
    t = traidos.validar(d)
    if t and traidos.ELEGIDO[0]["info"]["clase"] == "servidor":
        op["mods"] = []          # trae los suyos
    est = estado_instalacion()
    if (est["carpeta"] or est["servicio"]) and not op["reemplazar"]:
        raise ValueError("Ya hay un servidor en esta PC. Marca la casilla para guardarlo aparte y crear uno nuevo.")
    if est["instalando"]:
        raise ValueError("Ya se está instalando. Espera a que termine.")
    if not est["puede"]:
        raise ValueError("Este Linux no usa systemd, así que BlockHost no puede crear un servidor aquí.")
    if op.get("modpack", {}).get("archivo"):
        with open(modpacks.SUBIDO, "rb") as f:
            SESION.escribir_bytes(SESION.en_casa(perfil.DATOS, "modpack.mrpack"), f.read())
    if t:
        ruta = traidos.mandar()
        op["traer"] = {**t, "ruta": ruta, "borrar": ruta in ("", traidos.SUBIDO)}
    from cambios import turno             # cambios importa crear: aqui, cuando ya cargaron los dos
    with turno():                         # ni un cambio ni el guardian a la vez, y antes se arregla uno que haya quedado cortado
        return _empezar(op, est["carpeta"] and op["reemplazar"])


def _empezar(op, respaldar):
    if respaldar:
        # un mundo no se puede bajar de version: antes de cambiar de version o de tipo, siempre una copia
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/respaldo.py", timeout=1800)
        anotar(f"respaldo antes de crear otro servidor -> {'ok' if codigo == 0 else 'error'}")
        if codigo:
            raise RuntimeError("No se pudo respaldar el servidor que tienes, así que no se cambió nada. "
                               + ((out + err).strip()[-200:] or ""))
    if SESION.modo == "windows":
        return _instalar_windows(op)
    _, casa, _ = SESION.ejecutar('printf %s "$HOME"')
    casa = casa.strip()
    if not re.fullmatch(r"/[A-Za-z0-9._/\-]{1,200}", casa):
        raise RuntimeError("No encontré tu carpeta personal en la PC del servidor. Prueba otra vez.")
    u, datos = SESION.usuario, SESION.sh(SESION.en_casa(perfil.DATOS))
    codigo, _, err = SESION.ejecutar(f"mkdir -p {datos} && rm -f {datos}/instalacion.json {datos}/instalacion.log && "
                                     f"umask 077 && cat > {datos}/opciones-instalacion.json", entrada=json.dumps(op))
    if codigo:
        raise RuntimeError(err.strip()[-200:] or "No se pudo preparar la instalación. Prueba otra vez.")
    q = shlex.quote
    suyo = f"{casa}/{SESION.en_casa(perfil.DATOS)}/"
    interno = (f"python3 {q(f'{casa}/{perfil.DATOS}/instalar_servidor.py')} {q(u)} "
               f"{q(suyo + 'opciones-instalacion.json')} </dev/null >>{q(suyo + 'instalacion.log')} 2>&1 &")
    codigo, out, err = SESION.root(f"env {perfil.VARIABLE}={SESION.id_servidor} setsid sh -c " + q(interno))
    if codigo:
        raise RuntimeError((err or out).strip()[-200:] or "No se pudo empezar. Revisa que tu usuario pueda usar sudo en esa PC.")
    anotar(f"creacion de servidor iniciada: {op['tipo']} {op['version']} {op['loader']}".strip() + (" (el anterior se guarda aparte)" if op["reemplazar"] else ""))
    return 0, "Empezó la instalación."


def _esperar_su_turno(nova, instalador):
    """Aqui se suelta el turno de los cambios: antes, que el instalador ya tenga el suyo, para que nada se cuele en medio."""
    limite = time.time() + ESPERA_INSTALADOR_S
    while instalador.poll() is None and not reemplazo.ocupado(nova) and time.time() < limite:
        time.sleep(0.05)


def reparar_java():
    """El servidor queda con un Java entero y de la version que pide su Minecraft. No se apaga ni se prende nada."""
    from cambios import turno
    with turno():
        if SESION.modo == "windows":
            codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/instalar_servidor.py --windows java", timeout=1800)
        else:
            u = SESION.usuario
            codigo, out, err = SESION.root(f"env {perfil.VARIABLE}={SESION.id_servidor} python3 /home/{u}/BlockHost/instalar_servidor.py {u} java", timeout=1800)
    try:
        r = json.loads(out.strip().splitlines()[-1])
        n = int(r["java"]) if r["ok"] else 0
    except (ValueError, IndexError, KeyError, TypeError):
        anotar(f"reparar Java -> {codigo}: {(err or out).strip()[-300:]}")
        raise RuntimeError(err.strip() if err.strip() == NO_REMOTO else "No se pudo reparar Java. Prueba otra vez.") from None
    if not n:
        raise ValueError(r["error"])
    anotar(f"reparar Java {n} -> {'cambiado' if r['cambio'] else 'estaba bien'}")
    return 0, f"Java {n} quedó reparado. Prende el servidor." if r["cambio"] else f"Java {n} está bien. No hacía falta repararlo."


def _instalar_windows(op):
    w = _winsrv()
    os.makedirs(w.NOVA, exist_ok=True)
    for f in ("instalacion.json", "instalacion.log"):
        try:
            os.remove(os.path.join(w.NOVA, f))
        except OSError:
            pass
    opciones = os.path.join(w.NOVA, "opciones-instalacion.json")
    with open(opciones, "w", encoding="utf-8") as f:
        json.dump(op, f)
    with open(os.path.join(w.NOVA, "instalacion.log"), "ab") as log:          # se cierra aunque el instalador no arranque
        INSTALADOR[0] = subprocess.Popen(script_cmd("instalar_servidor.py", "--windows", opciones), cwd=w.NOVA, env=w.entorno(),
                                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=0x08000000)
    _esperar_su_turno(w.NOVA, INSTALADOR[0])
    anotar(f"creacion de servidor iniciada en Windows: {op['tipo']} {op['version']} {op['loader']}".strip())
    return 0, "Empezó la instalación."
