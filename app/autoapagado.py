"""El servidor se apaga solo cuando no hay nadie y despierta cuando alguien entra (minipc/despertador.py)."""
import json
import shlex

import perfil
from nucleo import OPCION_RARA, USER_OK, anotar
from sesiones import SESION, _winsrv


IDIOMAS = ("es", "en", "pt")          # los de despertador.EN_MINECRAFT
DESPERTADOR_NO = {"instalado": False, "activo": False, "minutos": 10, "estado": "apagado"}


def _en_windows():
    w = _winsrv()
    import dormir_windows
    return dormir_windows, w


def _json_final(texto):
    """El JSON que imprime un script: todo el texto o, si no, la ultima linea."""
    texto = texto.strip()
    try:
        return json.loads(texto)
    except ValueError:
        return json.loads(texto.splitlines()[-1]) if texto else None


def _cual():
    """Que servidor es, para despertador.py. Del primero no hace falta decir nada."""
    return "" if SESION.id_servidor == perfil.PRINCIPAL else " " + SESION.id_servidor


def despertador_estado():
    if SESION.modo == "windows":
        d, w = _en_windows()
        return {**d.estado(w), "ok": True}
    codigo, out, _ = SESION.ejecutar("test -f ~/BlockHost/despertador.py && python3 ~/BlockHost/despertador.py --estado" + _cual(), timeout=30)
    try:
        r = _json_final(out) if codigo == 0 else None
    except (ValueError, IndexError):
        r = None
    return {**(r if isinstance(r, dict) else DESPERTADOR_NO), "ok": True}


def seguir_despierto():
    """Una hora mas sin dormirse, aunque no haya nadie."""
    if SESION.modo == "windows":
        d, w = _en_windows()
        d.seguir(w)
    else:
        codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/despertador.py --seguir" + _cual(), timeout=30)
        if codigo != 0:
            raise RuntimeError((err or out or "No se pudo. Prueba otra vez.").strip()[-300:])
    anotar("auto-apagado: una hora mas despierto")
    return 0, "Listo: sigue despierto una hora más."


def _listo(activo, minutos):
    return (f"Listo: el servidor se apaga tras {minutos} minutos sin nadie y se prende solo cuando alguien quiere entrar." if activo
            else "Listo: el servidor ya no se apaga solo.")


def despertador_poner(d):
    activo, minutos = d.get("activo"), d.get("minutos")
    if not isinstance(activo, bool):
        raise ValueError(OPCION_RARA)
    if (activo or minutos is not None) and not (isinstance(minutos, int) and not isinstance(minutos, bool) and 5 <= minutos <= 240):
        raise ValueError("Escribe un número de minutos entre 5 y 240.")
    idioma = d.get("idioma") if d.get("idioma") in IDIOMAS else None          # como lo ven los jugadores
    if SESION.modo == "windows":
        d, w = _en_windows()
        d.poner(w, activo, minutos, idioma)
        w.lanzar_guardian()
        anotar(f"auto-apagado {'activado (' + str(minutos) + ' min)' if activo else 'desactivado'}")
        return 0, _listo(activo, minutos)
    u = SESION.usuario
    if not (isinstance(u, str) and USER_OK.match(u)):
        raise ValueError("BlockHost no puede usar ese nombre de usuario de Linux. Usa uno con minúsculas y números.")
    if activo and idioma and SESION.ejecutar(f"python3 ~/BlockHost/despertador.py --idioma {idioma}" + _cual(), timeout=30)[0] != 0:
        anotar("auto-apagado: no se pudo guardar el idioma")          # saldra en español: no es motivo para no dormir
    script = shlex.quote(f"/home/{u}/BlockHost/despertador.py")
    cmd = f"python3 {script} --instalar {shlex.quote(u)} {minutos}" if activo else f"python3 {script} --desinstalar"
    codigo, out, err = SESION.root(cmd + _cual())
    try:
        r = _json_final(out)
    except (ValueError, IndexError):
        r = None
    if not isinstance(r, dict):
        anotar(f"auto-apagado {'activar' if activo else 'desactivar'} -> error")
        raise RuntimeError((err or out or f"No se pudo hacer (código {codigo}).").strip()[-300:])
    anotar(f"auto-apagado {'activado (' + str(minutos) + ' min)' if activo else 'desactivado'} -> {'ok' if r.get('ok') else 'error'}")
    if not r.get("ok"):
        raise ValueError(str(r.get("error") or "No se pudo guardar. Prueba otra vez.")[:300])
    return 0, _listo(activo, minutos)
