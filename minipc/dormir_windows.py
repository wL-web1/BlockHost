#!/usr/bin/env python3
"""BlockHost en Windows - el servidor se apaga si nadie juega y se prende cuando alguien quiere entrar.

Es el mismo despertador de Linux (despertador.py), pero aqui lo mueve el vigilante (winsrv.py guardian) y no systemd.
Sus archivos estan en los datos del servidor: despertador-estado.json, dormido.json y soltar-puerto.
"""
import os
import time

import despertador

REVISAR_S = 2          # apagado, cada cuanto mira si ya lo activaron


def _rutas(w):
    return os.path.join(w.NOVA, "dormido.json"), os.path.join(w.NOVA, "soltar-puerto")


class Dormilon(despertador.Demonio):
    """`w` es winsrv, con el servidor del que se trata."""

    def __init__(self, w, **kw):
        self.w = w
        run, bandera = _rutas(w)
        kw.setdefault("log", w._anotar)
        super().__init__(os.environ.get("USERNAME", ""), w.PERFIL.casa, ejecutar_systemctl=self._servicio, ruta_bandera=bandera, ruta_run=run, **kw)

    def _servicio(self, orden, *_, **__):
        """Lo que en Linux se le pide a systemctl."""
        w = self.w
        if orden == "is-active":
            return (0, "active") if w.proceso() else (3, "inactive")
        if orden == "reset-failed":
            w.quitar_freno()
            return 0, ""
        if w.cambiando():          # de prenderlo y apagarlo se encarga quien lo esta cambiando
            return 1, "cambiando"
        try:
            if orden == "stop":
                return (0, "") if w.detener() else (1, "abierto")
            w.prender()
            return 0, ""
        except (OSError, RuntimeError) as e:
            return 1, str(e)

    def recargar(self):
        super().recargar()
        self.cfg = {**self.cfg, "carpeta": self.w.DIR}
        self.props = despertador.leer_propiedades(self.w.DIR)

    def turno(self, segundos):
        """Lo que el vigilante espera entre vuelta y vuelta, atendiendo a quien quiera entrar."""
        fin = time.monotonic() + segundos
        while time.monotonic() < fin:
            if self.estado == "desconocido":
                self.recargar()
                if not self.cfg["activo"] and not (despertador.leer_json_dict(self.ruta_run) or {}).get("durmiendo"):
                    time.sleep(min(REVISAR_S, max(0, fin - time.monotonic())))
                    continue
                self.iniciar()
            self.tick()
            if not self.cfg["activo"] and self.estado in ("despierto", "apagado"):
                self.estado = "desconocido"          # lo desactivaron: ya no hay nada que atender


def soltar(w):
    """Pide al vigilante que deje de contestar por el servidor dormido."""
    run, bandera = _rutas(w)
    if (despertador.leer_json_dict(run) or {}).get("durmiendo") is True:
        with open(bandera, "w", encoding="utf-8") as f:
            f.write("1")


def soltar_puerto(w, espera=10.0):
    """Antes de prender por fuera: el vigilante deja el puerto si estaba contestando por el servidor dormido."""
    run, _ = _rutas(w)
    info = despertador.leer_json_dict(run) or {}
    puerto = w._puerto_juego()
    if info.get("durmiendo") is not True or info.get("pid") == os.getpid() or despertador.puerto_libre(puerto):
        return
    soltar(w)
    fin = time.monotonic() + espera
    while time.monotonic() < fin and not despertador.puerto_libre(puerto):
        time.sleep(0.2)


def estado(w):
    """Lo mismo que `despertador.py --estado` en Linux."""
    cfg = despertador.normalizar_config(despertador.leer_json_dict(os.path.join(w.NOVA, "config.json")) or {}, w.PERFIL.casa)
    r = {"instalado": True, "activo": cfg["activo"], "minutos": cfg["minutos"], "desde": None, "vacio_desde": None, "jugadores": None, "faltan_s": None, "seguir": False,
         "estado": "despierto" if w.proceso() else "apagado"}
    e = despertador.leer_json_dict(os.path.join(w.NOVA, "despertador-estado.json"), 65536) or {}
    if not cfg["activo"] or not w.guardian_vivo() or e.get("estado") not in ("despierto", "durmiendo", "despertando"):
        return r
    if (e["estado"] == "durmiendo") == (r["estado"] == "despierto"):          # el vigilante todavia no se entera
        return r
    return {**r, "estado": e["estado"], "faltan_s": despertador.faltan_para_dormir(e, w.NOVA, time.time()), "seguir": "dormir_a" in e, **{k: int(e[k]) for k in ("desde", "vacio_desde", "jugadores") if type(e.get(k)) in (int, float)}}


def seguir(w):
    return despertador.seguir_despierto(w.NOVA)


def poner(w, activo, minutos=None, idioma=None):
    ruta = os.path.join(w.NOVA, "config.json")
    config = w._leer_json(ruta, {})
    config = config if isinstance(config, dict) else {}
    antes = config.get("despertador") if isinstance(config.get("despertador"), dict) else {}
    w._guardar_json(ruta, {**config, "despertador": {**antes, "activo": activo, **({"minutos": minutos} if minutos else {}), **({"idioma": idioma} if idioma else {})}})
