#!/usr/bin/env python3
"""BlockHost - los horarios del servidor: reinicio diario, prender, apagar y mensajes, aunque la ventana este cerrada.

  horarios.py --ver      lo que hay puesto y como salio lo ultimo, en JSON
  horarios.py --poner    cambia los horarios (JSON por la entrada)
  horarios.py --paso     (Linux) mira el reloj una vez; con su codigo de salida pide 40 prender, 41 apagar o 42 reiniciar

Mira el reloj cada tanto: en Windows el vigilante (winsrv.py) y en Linux un reloj de systemd (horarios_systemd.py).
horarios.json: que y a que hora.  horarios-estado.json: que dia se hizo cada tarea, asi corre una sola vez.
Se compara la hora del reloj de pared, no segundos: con el cambio de horario ni se repite ni se pierde.
"""
import glob
import json
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import datetime, timedelta
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perfil  # noqa: E402

CONFIG, ESTADO, MARCHA, CAMBIO = "horarios.json", "horarios-estado.json", "horario-en-marcha", "cambio-en-curso"
CODIGOS = {"start": 40, "stop": 41, "restart": 42}
NORMAL = {"reinicio": "05:00", "prender": "16:00", "apagar": "23:00"}
ACCION = {"reinicio": "restart", "prender": "start", "apagar": "stop"}
CON_AVISO = ("reinicio", "apagar")
RE_HORA = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
RE_ID = re.compile(r"[0-9a-f]{8}")
MAX_MENSAJES, MAX_TEXTO, MAX_EMISOR = 12, 200, 24
RARA = "BlockHost no conoce esa opción. Actualízalo en todas tus PCs."
HORA_MALA = "Esa hora no es válida. Escríbela así: 04:00."
# cuanto puede llegar tarde cada cosa (PC dormida, un cambio en marcha); prender y apagar, ademas, hasta que toque lo contrario
TARDE = {"reinicio": timedelta(minutes=30), "prender": timedelta(hours=1), "apagar": timedelta(hours=1), "mensaje": timedelta(minutes=5)}
AVISOS_MIN = (5, 1)
ESPERA_AVISO_S, ESPERA_FINAL_S = 50, 10
MARCHA_S = 180                   # lo que tarda en apagarse y volver: mientras, nadie empieza un cambio ni un respaldo
CAMBIO_S = 2 * 3600              # si BlockHost se cerro a mitad de un cambio, su marca deja de valer
COPIANDO_S = 60


def reloj():
    return datetime.now()


class Tarea(NamedTuple):
    id: str
    que: str
    hora: str
    tarde: timedelta
    texto: str = ""


# ---------------------------------------------------------------- archivos
def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _escribir(ruta, datos):
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(ruta + ".tmp", ruta)


def _hora_ok(h):
    return isinstance(h, str) and bool(RE_HORA.fullmatch(h))


def _mensaje_ok(m):
    return (isinstance(m, dict) and _hora_ok(m.get("hora")) and isinstance(m.get("texto"), str) and 0 < len(m["texto"].strip()) <= MAX_TEXTO
            and m["texto"].isprintable() and isinstance(m.get("id"), str) and bool(RE_ID.fullmatch(m["id"])))


def leer(datos):
    """Los horarios puestos. Lo que falte o este dañado, apagado."""
    d = _leer(os.path.join(datos, CONFIG))
    c = {}
    for que, hora in NORMAL.items():
        t = d.get(que) if isinstance(d.get(que), dict) else {}
        c[que] = {"activo": t.get("activo") is True and _hora_ok(t.get("hora")), "hora": t["hora"] if _hora_ok(t.get("hora")) else hora}
    mensajes, emisor = d.get("mensajes"), d.get("emisor")
    return {**c, "mensajes": [m for m in mensajes if _mensaje_ok(m)] if isinstance(mensajes, list) else [],
            "emisor": emisor if isinstance(emisor, str) and emisor else "Servidor"}


def _validar(texto):
    try:
        d = json.loads(texto)
    except ValueError:
        raise ValueError(RARA) from None
    if not isinstance(d, dict) or set(d) - {*NORMAL, "mensajes", "emisor"}:
        raise ValueError(RARA)
    c = {}
    for que, hora in NORMAL.items():
        t = d.get(que, {"activo": False, "hora": hora})
        if not isinstance(t, dict) or type(t.get("activo")) is not bool:
            raise ValueError(RARA)
        if not _hora_ok(t.get("hora")):
            raise ValueError(HORA_MALA)
        c[que] = {"activo": t["activo"], "hora": t["hora"]}
    if c["prender"]["activo"] and c["apagar"]["activo"] and c["prender"]["hora"] == c["apagar"]["hora"]:
        raise ValueError("Prender y apagar no pueden ser a la misma hora.")
    emisor = d.get("emisor", "Servidor")
    if not isinstance(emisor, str) or not 0 < len(emisor) <= MAX_EMISOR or not emisor.isprintable():
        raise ValueError(RARA)
    return {**c, "mensajes": _validar_mensajes(d.get("mensajes", [])), "emisor": emisor}


def _validar_mensajes(lista):
    if not isinstance(lista, list) or not all(isinstance(m, dict) for m in lista):
        raise ValueError(RARA)
    if len(lista) > MAX_MENSAJES:
        raise ValueError(f"Puedes tener hasta {MAX_MENSAJES} mensajes.")
    r = []
    for m in lista:
        m = {"id": m.get("id") or secrets.token_hex(4), "hora": m.get("hora"), "texto": m.get("texto")}
        if not _hora_ok(m["hora"]):
            raise ValueError(HORA_MALA)
        if not _mensaje_ok(m):
            raise ValueError(f"Escribe un mensaje de una línea, de hasta {MAX_TEXTO} letras.")
        r.append({**m, "texto": m["texto"].strip()})
    return r


def guardar(datos, texto, ahora=None):
    """Cambia los horarios. Una tarea nueva o con otra hora empieza la proxima vez que toque, no por lo que ya paso hoy."""
    nueva, antes = _validar(texto), {t.id: t for t in tareas(leer(datos))}
    estado = _leer(os.path.join(datos, ESTADO))
    hechas = estado.get("hechas") if isinstance(estado.get("hechas"), dict) else {}
    hechas = {t.id: hechas.get(t.id) if t.id in antes and antes[t.id].hora == t.hora else _dia(ultima(ahora or reloj(), t.hora)) for t in tareas(nueva)}
    os.makedirs(datos, exist_ok=True)
    _escribir(os.path.join(datos, ESTADO), {**estado, "hechas": {k: v for k, v in hechas.items() if v}, "aviso": None})
    _escribir(os.path.join(datos, CONFIG), nueva)
    return nueva


def hay(datos):
    return bool(tareas(leer(datos)))


def ver(datos, ahora=None):
    return {"horarios": leer(datos), "ultimo": _leer(os.path.join(datos, ESTADO)).get("ultimo"), "ahora": f"{ahora or reloj():%H:%M}"}


# ---------------------------------------------------------------- que toca
def _minutos(hora):
    return int(hora[:2]) * 60 + int(hora[3:])


def tareas(c):
    """Las que estan prendidas. Primero las de prender y apagar: si coinciden con el reinicio, mandan ellas."""
    r = []
    for que, contraria in (("apagar", "prender"), ("prender", "apagar"), ("reinicio", None)):
        if c[que]["activo"]:
            tarde = TARDE[que]
            if contraria and c[contraria]["activo"]:
                tarde = timedelta(minutes=(_minutos(c[contraria]["hora"]) - _minutos(c[que]["hora"])) % 1440 - 1)
            r.append(Tarea(que, que, c[que]["hora"], tarde))
    return r + [Tarea(m["id"], "mensaje", m["hora"], TARDE["mensaje"], m["texto"]) for m in c["mensajes"]]


def ultima(ahora, hora):
    """La ultima vez que toco: hoy, o ayer si hoy todavia no es la hora."""
    hoy = ahora.replace(hour=int(hora[:2]), minute=int(hora[3:]), second=0, microsecond=0)
    return hoy if hoy <= ahora else hoy - timedelta(days=1)


def _dia(vez):
    return f"{vez:%Y-%m-%d}"


def paso(datos, mundo, ahora=None):
    """Una mirada al reloj. Manda los avisos y mensajes que toquen y dice que hacerle al servidor: start, stop, restart o None.
    La tarea se da por hecha ANTES de hacerla: si algo se corta, no se repite."""
    turno = _Turno(datos, mundo, ahora or reloj(), leer(datos))
    for t in tareas(turno.config):
        accion = turno.revisar(t)
        if accion:
            return accion
    return None


class _Turno:
    def __init__(self, datos, mundo, ahora, config):
        self.datos, self.mundo, self.ahora, self.config = datos, mundo, ahora, config
        self.estado = _leer(os.path.join(datos, ESTADO))

    def _guardar(self, **cambios):
        self.estado = {**self.estado, **cambios}
        _escribir(os.path.join(self.datos, ESTADO), self.estado)

    def _hechas(self):
        h = self.estado.get("hechas")
        return h if isinstance(h, dict) else {}

    def _hecha(self, t, vez):
        ya = self._hechas().get(t.id)
        # una fecha del futuro es de cuando el reloj de la PC estaba mal: no cuenta
        return isinstance(ya, str) and _dia(vez) <= ya <= _dia(self.ahora + timedelta(days=1))

    def _anotar(self, t, vez, nota):
        cambios = {"hechas": {**self._hechas(), t.id: _dia(vez)}}
        if t.que != "mensaje":
            cambios["ultimo"] = {"que": t.que, "hora": int(self.ahora.timestamp()), "como": nota}
        self._guardar(**cambios)

    def revisar(self, t):
        vez = ultima(self.ahora, t.hora)
        if self._hecha(t, vez):
            return self._avisar_antes(t, vez + timedelta(days=1))
        if self.ahora - vez > t.tarde:
            return self._anotar(t, vez, "tarde")
        return self._mensaje(t, vez) if t.que == "mensaje" else self._servidor(t, vez)

    def _mensaje(self, t, vez):
        if self.mundo.estado() == "prendido" and not self._decir(t.texto):
            return                                  # se intenta otra vez en un momento
        self._anotar(t, vez, "")

    def _servidor(self, t, vez):
        como = self.mundo.estado()
        if t.que == "reinicio" and como != "prendido":
            return self._anotar(t, vez, "apagado")
        if (t.que, como) in (("prender", "prendido"), ("apagar", "apagado")):
            return self._anotar(t, vez, "hecho")
        if como == "prendido" and not self._ya_avisado(t, vez):
            return None
        # la marca va antes de mirar: quien empieza un cambio hace lo mismo al reves, y asi uno de los dos ve al otro
        marcar(self.datos)
        if self.mundo.ocupado():
            return desmarcar(self.datos)
        self._anotar(t, vez, "hecho")
        if como == "prendido" and self._decir(f"El servidor se {'apaga' if t.que == 'apagar' else 'reinicia'} en {ESPERA_FINAL_S} segundos."):
            self.mundo.esperar(ESPERA_FINAL_S)
        return ACCION[t.que]

    # ------------------------------------------------ avisos a los jugadores
    def _avisar_antes(self, t, proxima):
        falta = proxima - self.ahora
        if t.que not in CON_AVISO or falta > timedelta(minutes=AVISOS_MIN[0]) or self.mundo.estado() != "prendido":
            return
        minutos = max(1, -(-int(falta.total_seconds()) // 60))
        toca = min(n for n in AVISOS_MIN if n >= minutos)
        if (self._aviso(t, proxima) or {}).get("toca", AVISOS_MIN[0] + 1) > toca:
            self._avisar(t, proxima, minutos, toca)

    def _aviso(self, t, vez):
        a = self.estado.get("aviso")
        return a if isinstance(a, dict) and a.get("tarea") == t.id and a.get("dia") == _dia(vez) else None

    def _avisar(self, t, vez, minutos, toca):
        if not self._decir(f"El servidor se {'apaga' if t.que == 'apagar' else 'reinicia'} en {minutos} minuto{'s' if minutos > 1 else ''}."):
            return False
        self._guardar(aviso={"tarea": t.id, "dia": _dia(vez), "toca": toca, "cuando": self.ahora.isoformat()})
        return True

    def _ya_avisado(self, t, vez):
        """Con gente jugando hace falta un aviso de un minuto antes. Si nadie juega o la consola no contesta, no se espera."""
        if not self.mundo.jugadores():
            return True
        a = self._aviso(t, vez)
        if a and a.get("toca") == 1:
            paso_s = (self.ahora - datetime.fromisoformat(a["cuando"])).total_seconds()
            return paso_s < 0 or paso_s >= ESPERA_AVISO_S
        return not self._avisar(t, vez, 1, 1)

    def _decir(self, texto):
        partes = [{"text": f"[{self.config['emisor']}] ", "color": "gold", "bold": True}, {"text": texto, "color": "white"}]
        try:
            self.mundo.mandar("tellraw @a " + json.dumps(partes))
            return True
        except Exception:
            return False


# ---------------------------------------------------------------- que no choque con un cambio o un respaldo
def marcar(datos):
    with open(os.path.join(datos, MARCHA), "w", encoding="utf-8") as f:
        f.write(str(int(time.time())))


def desmarcar(datos):
    try:
        os.remove(os.path.join(datos, MARCHA))
    except OSError:
        pass


def _reciente(ruta, segundos):
    try:
        return time.time() - os.path.getmtime(ruta) < segundos
    except OSError:
        return False


def en_marcha(datos):
    """Un horario esta apagando o reiniciando el servidor ahora mismo."""
    return _reciente(os.path.join(datos, MARCHA), MARCHA_S)


def esperar_turno(datos):
    """El respaldo espera a que el servidor termine de reiniciarse."""
    while en_marcha(datos):
        time.sleep(2)


# ---------------------------------------------------------------- el servidor de verdad
class MundoLinux:
    esperar = staticmethod(time.sleep)

    def __init__(self, p):
        self.p = p

    def _systemd(self):
        try:
            return subprocess.run(["systemctl", "is-active", self.p.servicio + ".service"], capture_output=True, text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def estado(self):
        if self._systemd() in ("active", "reloading", "activating", "deactivating"):
            return "prendido"
        return "dormido" if _leer(os.path.join(self.p.datos, "despertador-estado.json")).get("estado") == "durmiendo" else "apagado"

    def ocupado(self):
        """La app deja su marca mientras cambia algo; el respaldo, su archivo a medio escribir."""
        return (self._systemd() == "deactivating" or _reciente(os.path.join(self.p.datos, CAMBIO), CAMBIO_S)
                or any(_reciente(r, COPIANDO_S) for r in glob.glob(os.path.join(self.p.respaldos, "novamc-*.parcial"))))

    def jugadores(self):
        import novamc
        try:
            m = re.search(r"(\d+)\s*(?:of|de|/)\s*(?:a max of\s*)?\d+", novamc.ejecutar_rcon("list") or "")
        except Exception:
            return None
        return int(m.group(1)) if m else None

    def mandar(self, orden):
        import novamc
        novamc.ejecutar_rcon(orden)


class MundoWindows:
    esperar = staticmethod(time.sleep)

    def __init__(self, w):
        self.w = w

    def estado(self):
        import dormir_windows
        if self.w.estado()["activo"]:
            return "prendido"
        return "dormido" if dormir_windows.estado(self.w)["estado"] == "durmiendo" else "apagado"

    def ocupado(self):
        return self.w.cambiando()

    def jugadores(self):
        return self.w.jugadores_conectados()

    def mandar(self, orden):
        self.w._rcon(orden)

    def _apuntar(self, **cambios):
        ruta = os.path.join(self.w.NOVA, ESTADO)
        _escribir(ruta, {**_leer(ruta), **cambios})

    def hacer(self, accion):
        """El vigilante apaga y prende el mismo. Si lo cierran a mitad de un reinicio, la proxima vuelta lo prende."""
        try:
            if accion != "start":
                self._apuntar(a_medias=accion == "restart")
                import dormir_windows
                dormir_windows.soltar(self.w)          # dormido contesta en lugar de Minecraft: ahora queda apagado de verdad
                if not self.w.detener():
                    ultimo = _leer(os.path.join(self.w.NOVA, ESTADO)).get("ultimo") or {}
                    return self._apuntar(a_medias=False, ultimo={**ultimo, "como": "sigue"})
            if accion != "stop":
                self.w.quitar_freno()
                self.w.prender()
                self._apuntar(a_medias=False)
        finally:
            desmarcar(self.w.NOVA)


def en_windows(w):
    """Una vuelta del vigilante de Windows."""
    mundo = MundoWindows(w)
    if _leer(os.path.join(w.NOVA, ESTADO)).get("a_medias"):
        return mundo.hacer("start")
    accion = paso(w.NOVA, mundo)
    if accion:
        w._anotar(f"horario: {accion}")
        mundo.hacer(accion)


def main(args):
    p = perfil.actual()
    if args == ["--ver"]:
        r = ver(p.datos)
        if os.name != "nt":
            import horarios_systemd
            r["programado"] = horarios_systemd.programado(servicio=p.servicio)
        print(json.dumps(r))
        return 0
    if args == ["--poner"]:
        try:
            guardar(p.datos, sys.stdin.buffer.read().decode("utf-8", "replace"))
        except ValueError as e:
            print(e)
            return 1
        print("Guardado.")
        return 0
    if args == ["--paso"]:
        return CODIGOS.get(paso(p.datos, MundoLinux(p)), 0)
    print(__doc__)
    return 2


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
