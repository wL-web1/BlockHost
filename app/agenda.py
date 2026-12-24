"""Los horarios del servidor: reinicio diario, prender, apagar y mensajes.

Los guarda y los cumple minipc/horarios.py en la PC del servidor, aunque BlockDeck este cerrado. Aqui solo se cambian y se deja
corriendo quien mira el reloj: el vigilante en Windows o un reloj de systemd en Linux (horarios_systemd.py).
"""
import json

from nucleo import CONFIG, OPCION_RARA, anotar
from ordenes import de_servicio
from sesiones import SESION, _winsrv

TAREAS = ("reinicio", "prender", "apagar")
NO_CORREN = "Se guardaron, pero no se pudieron programar en la PC del servidor. Toca Reintentar."


def _hay(h):
    return bool(h["mensajes"]) or any(h[t]["activo"] for t in TAREAS)


def ver_horarios():
    codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/horarios.py --ver")
    try:
        d = json.loads(out)
        d["hay"] = _hay(d["horarios"])
    except (ValueError, KeyError, TypeError):
        anotar(f"no se pudieron leer los horarios: {(err or out).strip()[-200:]}")
        raise RuntimeError("No se pudieron leer los horarios. Prueba otra vez.") from None
    if SESION.modo == "windows":
        d["programado"] = bool(_winsrv().guardian_vivo())
    d["windows"] = SESION.modo == "windows"
    return d


def poner_horarios(d):
    h = d.get("horarios")
    if not isinstance(h, dict):
        raise ValueError(OPCION_RARA)
    codigo, texto = _guardar({k: v for k, v in h.items() if k != "emisor"})
    if codigo:
        return codigo, texto
    anotar("horarios del servidor cambiados")
    return _programar()


def _guardar(horarios):
    nombre = "".join(c for c in CONFIG.get("nombre_mensajes") or "Servidor" if c.isprintable())
    codigo, out, err = SESION.ejecutar("python3 ~/BlockHost/horarios.py --poner", entrada=json.dumps({**horarios, "emisor": nombre}))
    return codigo, (out or err).strip()[-300:]


def _programar():
    if SESION.modo == "windows":
        w = _winsrv()
        w.poner_inicio(w.inicio_activado())          # con horarios, el vigilante arranca con Windows aunque el servidor no
        w.lanzar_guardian()
        return 0, "Guardado."
    d = ver_horarios()
    if d["hay"] == d["programado"]:                  # ya esta como debe: no hace falta pedir permiso
        return 0, "Guardado."
    u = SESION.usuario
    orden = ["poner", u] if d["hay"] else ["quitar"]
    codigo, out, err = SESION.root(" ".join([f"python3 /home/{u}/BlockHost/horarios_systemd.py", *orden, *de_servicio()]))
    if not codigo:
        return 0, "Guardado."
    anotar(f"horarios sin programar: {(out or err).strip()[-200:]}")
    return codigo, NO_CORREN


def cambio_el_nombre():
    """Los horarios hablan en el chat con el mismo nombre que la app. Si ahora no se puede, se queda el de antes."""
    if SESION._pw is None or SESION.modo == "agente":
        return
    try:
        d = ver_horarios()
        if d["hay"]:
            _guardar({k: v for k, v in d["horarios"].items() if k != "emisor"})
    except Exception as e:
        anotar(f"el nombre de los horarios no se cambio: {type(e).__name__}")
