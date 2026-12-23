"""Explica en palabras simples por que el servidor no prende o se cayo. Aqui se junta lo que dijo; analizador.py lo entiende."""
import re

import analizador
from privacidad import limpiar
from sesiones import SESION, _winsrv


def explicar_errores(texto, resultado=""):
    return analizador.analizar({"log": texto}, resultado=resultado)


def _de_este_arranque(journal):
    """El journal junta todos los arranques: desde la linea en que systemd dice que lo prendio (el texto la trae con la descripcion del servicio)."""
    prendio = [m.start() for m in re.finditer(r"^Started .*Minecraft", journal, re.M)]
    return journal[prendio[-1]:] if prendio else journal


def diagnostico():
    dicho = SESION.json_remoto("--registros")
    log, crash = dicho["log"], dicho["crash"].strip()
    arranque, java = dicho.get("arranque"), dicho.get("java") or ""          # un agente de otra version no los manda
    rebote = bool(arranque and arranque["desde"] < arranque["inicio"])       # acaba de volver a prender tras una caida: cuenta tambien la vez anterior
    if SESION.modo == "windows":
        w = _winsrv()
        e = w.estado()
        consola = "\n".join(w._dicho_al_prender(2 if rebote else 1).decode("utf-8", "replace").splitlines()[-120:])       # errores de Java antes de que Minecraft abra su registro
        d = _armar_diagnostico("active" if e["activo"] else "failed" if (e["frenado"] or e["caido"]) else "inactive", "running" if e["activo"] else "dead",
                               "start-limit-hit" if e["frenado"] else "success", str(e["caidas"]), log, crash, consola, java, arranque, dicho.get("tipo"))
        # Energia solo existe cuando el servidor esta en Linux: en Windows ese boton no llevaria a nada
        return {**d, "problemas": [{**p, "arreglo": None} if (p.get("arreglo") or {}).get("ir") == "ajustes/energia" else p for p in d["problemas"]]}
    _, out, _ = SESION.ejecutar(f"systemctl show {SESION.servicio} -p ActiveState -p SubState -p Result -p NRestarts 2>/dev/null", timeout=40)
    est = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    activo, sub, resultado, reinicios = (est.get(k, "") for k in ("ActiveState", "SubState", "Result", "NRestarts"))
    try:
        _, journal, _ = SESION.root(f"journalctl -u {SESION.servicio} -n 120 --no-pager -o cat")
    except Exception:
        journal = ""
    if arranque and not rebote:
        journal = _de_este_arranque(journal)
    return _armar_diagnostico(activo, sub, resultado, reinicios, log, crash, journal, java, arranque, dicho.get("tipo"))


def _armar_diagnostico(activo, sub, resultado, reinicios, log, crash, salida, java="", arranque=None, tipo=None):
    log, crash = map(analizador.recortar, (log, crash))
    crash_nombre = crash.splitlines()[0] if crash else ""
    problemas = analizador.analizar({"crash": crash, "log": log, "salida": salida, "java": java}, tipo, resultado)
    if (crash_nombre or activo == "failed") and not any(p["nivel"] == "mal" and p["id"] != "freno" for p in problemas):
        problemas.insert(1 if problemas and problemas[0]["id"] == "freno" else 0, analizador.sin_causa(crash))
    # lo que se copia para pedir ayuda: lo importante del crash + el final del registro, sin datos privados
    registro = limpiar(((crash[:6000] + "\n...\n") if crash else "") + "\n".join(log.splitlines()[-120:]))
    return {"servicio": {"activo": activo, "sub": sub, "resultado": resultado, "reinicios": int(reinicios) if reinicios.isdigit() else 0},
            "problemas": problemas, "crash": crash_nombre, "registro": registro[-15000:], "arranque": arranque}
