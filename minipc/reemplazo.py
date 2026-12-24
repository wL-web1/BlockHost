"""BlockDeck - crear un servidor donde ya habia otro, sin quedarse sin ninguno (lo usa instalar_servidor.py).

apartar()   guarda aparte el de antes: la carpeta queda con -anterior-FECHA en el nombre
volver()    la instalacion fallo o se fue la luz: el de antes queda como estaba, y prendido si lo estaba
terminar()  el nuevo ya prendio

~/BlockHost/reemplazo.json existe solo entre apartar() y terminar(); si sigue ahi al abrir BlockDeck, quedo a medias.
Mientras alguien trabaja en esto tiene el turno (reemplazo.lock). El sistema lo suelta solo si ese programa muere.
"""
import contextlib
import json
import os
import shutil
import time

import perfil

VERSION = 1


_MIOS = {}          # turnos que ya tiene este programa: dentro de uno puede pedirlo otra vez


class Ocupado(RuntimeError):
    pass


@contextlib.contextmanager
def turno(nova):
    """Uno solo a la vez entre todos los programas: el segundo que quisiera "volver" borraria el servidor que el primero acaba de devolver."""
    if nova in _MIOS:
        yield
        return
    with open(os.path.join(nova, "reemplazo.lock"), "a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Ocupado("Ya se está instalando. Espera a que termine.") from None
        _MIOS[nova] = True
        try:
            yield
        finally:
            del _MIOS[nova]


def ocupado(nova):
    """True si se esta instalando un servidor ahi (o devolviendo el de antes)."""
    if nova in _MIOS:
        return True
    if not os.path.exists(os.path.join(nova, "reemplazo.lock")):
        return False
    try:
        with turno(nova):
            return False
    except Ocupado:
        return True


class Reemplazo:
    def __init__(self, carpeta, nova, systemd, windows, correr, log, unidad="minecraft"):
        self.dir, self.nova, self.systemd, self.windows, self.correr, self.log = carpeta, nova, systemd, windows, correr, log
        self.marca = os.path.join(nova, "reemplazo.json")
        self.servicio = os.path.join(systemd, unidad + ".service")
        self.unidad = unidad
        self.config = os.path.join(nova, "config.json")

    # ------------------------------------------------ archivos
    @staticmethod
    def _leer(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _guardar(self, ruta, datos):
        with open(ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(ruta) and hasattr(os, "chown"):          # corre como root: el archivo sigue siendo del usuario
            st = os.stat(ruta)
            os.lchown(ruta + ".tmp", st.st_uid, st.st_gid)
        os.replace(ruta + ".tmp", ruta)

    def _winsrv(self):
        import winsrv
        return winsrv

    def _systemctl(self, *args):
        return self.correr(["systemctl", *args], timeout=180)

    def a_medias(self):
        return os.path.isfile(self.marca)

    # ------------------------------------------------ apartar
    def apartar(self):
        """-> la carpeta donde quedo el servidor de antes ("" si solo habia servicio)."""
        hay_carpeta = os.path.isdir(self.dir) and bool(os.listdir(self.dir))
        anterior = f"{self.dir}-anterior-{time.strftime('%Y-%m-%d_%H%M%S')}" if hay_carpeta else ""
        if os.path.isfile(self.servicio):          # antes que la marca: volver() no debe encontrar una copia de otra vez
            perfil.copiar_entero(self.servicio, self.servicio + ".anterior")
        self._guardar(self.marca, {"version": VERSION, "carpeta": anterior, "servicio": os.path.isfile(self.servicio),
                                   "servidor": self._leer(self.config).get("servidor"), **self._como_estaba()})
        self._apagar()
        if anterior:
            os.rename(self.dir, anterior)
            self.log(f"servidor anterior movido a {anterior}")
        return anterior

    def _como_estaba(self):
        if self.windows:
            w = self._winsrv()
            tenia = os.path.isfile(w.ARRANQUE)
            if tenia:
                perfil.copiar_entero(w.ARRANQUE, w.ARRANQUE + ".reemplazado")
            return {"prendido": bool(w.proceso()), "arranque": tenia}
        return {"prendido": self._systemctl("is-active", self.unidad)[1].strip() in ("active", "activating"),
                "habilitado": self._systemctl("is-enabled", self.unidad)[1].strip() == "enabled"}

    def _apagar(self):
        if self.windows:
            if not self._winsrv().detener():
                raise RuntimeError("No se pudo apagar el servidor. Prueba otra vez.")
        else:
            self._systemctl("disable", "--now", self.unidad)

    # ------------------------------------------------ volver
    def volver(self):
        """Deja el servidor de antes como estaba. False si no habia nada a medias. Se puede repetir."""
        if not self.a_medias():
            return False
        with turno(self.nova):
            return self.a_medias() and self._volver()          # quien tenia el turno pudo terminar justo ahora

    def _volver(self):
        d = self._leer(self.marca)
        self._apagar()
        anterior = d.get("carpeta") or ""
        if anterior and os.path.isdir(anterior):          # si no esta, no se llego a mover (o ya volvio)
            if os.path.isdir(self.dir):
                shutil.rmtree(self.dir)                   # el nuevo, a medio instalar
            os.rename(anterior, self.dir)
        if self.windows:
            self._volver_windows(d)
        else:
            self._volver_linux(d)
        config = self._leer(self.config)
        if config.get("servidor") != d.get("servidor"):
            self._guardar(self.config, {**config, "servidor": d.get("servidor")})
        os.remove(self.marca)
        self.log("el servidor de antes quedo como estaba")
        return True

    def _volver_windows(self, d):
        w = self._winsrv()
        if d.get("arranque") and os.path.isfile(w.ARRANQUE + ".reemplazado"):
            os.replace(w.ARRANQUE + ".reemplazado", w.ARRANQUE)
        elif not d.get("arranque") and os.path.isfile(w.ARRANQUE):
            os.remove(w.ARRANQUE)
        w.quitar_freno()
        if d.get("prendido"):
            w.prender()

    def _volver_linux(self, d):
        if d.get("servicio") and os.path.isfile(self.servicio + ".anterior"):
            perfil.copiar_entero(self.servicio + ".anterior", self.servicio)
        elif not d.get("servicio") and os.path.isfile(self.servicio):
            os.remove(self.servicio)
        self._systemctl("daemon-reload")
        if d.get("habilitado"):
            self._systemctl("enable", self.unidad)
        if d.get("prendido"):
            self._systemctl("reset-failed", self.unidad)
            self._systemctl("start", self.unidad)

    def terminar(self):
        if self.a_medias():
            os.remove(self.marca)
