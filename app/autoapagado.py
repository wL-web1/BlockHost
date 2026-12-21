"""El servidor se apaga solo cuando no hay nadie y despierta cuando alguien entra (minipc/despertador.py)."""
import json
import shlex

from nucleo import USER_OK, anotar
from sesiones import SESION


DESPERTADOR_NO = {"instalado": False, "activo": False, "minutos": 10, "estado": "apagado"}


def _json_final(texto):
    """El JSON que imprime un script: todo el texto o, si no, la ultima linea."""
    texto = texto.strip()
    try:
        return json.loads(texto)
    except ValueError:
        return json.loads(texto.splitlines()[-1]) if texto else None


def despertador_estado():
    if SESION.modo == "windows":
        return {**DESPERTADOR_NO, "ok": True, "no_disponible": True}
    codigo, out, _ = SESION.ejecutar("test -f ~/BlockHost/despertador.py && python3 ~/BlockHost/despertador.py --estado", timeout=30)
    try:
        r = _json_final(out) if codigo == 0 else None
    except (ValueError, IndexError):
        r = None
    return {**(r if isinstance(r, dict) else DESPERTADOR_NO), "ok": True}


def despertador_poner(d):
    activo, minutos = d.get("activo"), d.get("minutos")
    if not isinstance(activo, bool):
        raise ValueError("Opcion no valida")
    if (activo or minutos is not None) and not (isinstance(minutos, int) and not isinstance(minutos, bool) and 5 <= minutos <= 240):
        raise ValueError("Los minutos deben ser un numero entero entre 5 y 240.")
    u = SESION.usuario
    if not (isinstance(u, str) and USER_OK.match(u)):
        raise ValueError("Usuario no valido")
    script = shlex.quote(f"/home/{u}/BlockHost/despertador.py")
    cmd = f"python3 {script} --instalar {shlex.quote(u)} {minutos}" if activo else f"python3 {script} --desinstalar"
    codigo, out, err = SESION.root(cmd)
    try:
        r = _json_final(out)
    except (ValueError, IndexError):
        r = None
    if not isinstance(r, dict):
        anotar(f"auto-apagado {'activar' if activo else 'desactivar'} -> error")
        raise RuntimeError((err or out or f"codigo {codigo}").strip()[-300:])
    anotar(f"auto-apagado {'activado (' + str(minutos) + ' min)' if activo else 'desactivado'} -> {'ok' if r.get('ok') else 'error'}")
    if not r.get("ok"):
        raise ValueError(str(r.get("error") or "No se pudo cambiar el auto-apagado")[:300])
    return 0, (f"Auto-apagado activado: el servidor se apaga si no hay nadie {minutos} minutos y se prende solo "
               "cuando alguien quiere entrar." if activo else "Auto-apagado desactivado.")
