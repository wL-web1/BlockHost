"""Una casa de mentira: carpeta personal temporal con un servidor falso, para probar el motor sin tocar nada real.

    casa = Casa()                    una por proceso (copia python como java y carga servidor.py dentro de la casa)
    casa.entrar(prueba)              en setUp: pone el entorno de la casa y deja un servidor nuevo y apagado
    Casa(otra=True)                  con un segundo servidor, "amigos", que vive en otra carpeta: ese es el que se usa
    casa.S, casa.W, casa.N           servidor.py, winsrv.py y novamc.py cargados con las carpetas de la casa

Al terminar cada prueba se cierra todo Java que haya salido de la casa, falle o no.
"""
import atexit
import glob
import importlib
import json
import os
import random
import shutil
import socket
import sys
import tempfile
import time
import zipfile
from unittest import mock

import psutil

from pruebas.programa import PARTES, Programa

AQUI = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(os.path.dirname(AQUI))
MINIPC = os.path.join(os.path.dirname(APP), "minipc")
MINECRAFT = os.path.join(AQUI, "minecraft.py")
WINDOWS = os.name == "nt"
CLAVE = "clave-de-mentira-123"
# modulos que calculan sus carpetas al importarse: hay que cargarlos dentro de la casa
PROPIOS = (*PARTES, "winsrv", "novamc")


def copiar_java(carpeta):
    """BlockHost exige que el proceso se llame java. Python sirve: -Xms512M es una opcion -X valida para el."""
    if not WINDOWS:
        ruta = os.path.join(carpeta, "java")
        os.symlink(os.path.realpath(sys.executable), ruta)
        return ruta
    base = sys.base_prefix
    exe = os.path.join(base, "python.exe")
    ruta = os.path.join(carpeta, "java.exe")
    shutil.copyfile(exe if os.path.isfile(exe) else sys._base_executable, ruta)
    corta = f"python{sys.version_info[0]}{sys.version_info[1]}"
    for patron in (corta + ".dll", "python3.dll", "vcruntime*.dll"):
        for dll in glob.glob(os.path.join(base, patron)):
            shutil.copy(dll, carpeta)
    with open(os.path.join(carpeta, corta + "._pth"), "w", encoding="utf-8") as f:
        f.write("\n".join((os.path.join(base, "Lib"), os.path.join(base, "DLLs"))) + "\n")
    return ruta


def puertos_libres(n):
    """Fuera del rango que el sistema reparte solo: asi nadie los toma entre un apagado y el siguiente encendido."""
    libres = []
    while len(libres) < n:
        p = random.randint(20000, 32000)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
            except OSError:
                continue
        if p not in libres:
            libres.append(p)
    return libres


def _poner_modulos(nuevos):
    """Cambia la app, winsrv y novamc en sys.modules y devuelve los que habia (otras pruebas usan los suyos)."""
    antes = {m: sys.modules.pop(m) for m in PROPIOS if m in sys.modules}
    sys.modules.update(nuevos)
    return antes


class Casa:
    def __init__(self, otra=False):
        self.raiz = os.path.realpath(tempfile.mkdtemp(prefix="blockhost-casa-"))
        atexit.register(self.borrar)
        self.hogar = os.path.join(self.raiz, "otro disco", "juegos") if otra else self.raiz          # la casa del servidor (ver perfil.py)
        self.srv = os.path.join(self.hogar, "minecraft-server")
        self.nova = os.path.join(self.hogar, "BlockHost")
        datos = os.path.join(self.raiz, "datos")
        carpeta_java = os.path.join(self.raiz, "java")
        for c in (datos, carpeta_java):
            os.makedirs(c)
        self.java = copiar_java(carpeta_java)
        quitar = ("NOVAMC_DIR", "BLOCKHOST_SERVIDOR", "PYTHONIOENCODING", "PYTHONUTF8")
        self.entorno = {**{k: v for k, v in os.environ.items() if k not in quitar},
                        "HOME": self.raiz, "USERPROFILE": self.raiz, "LOCALAPPDATA": datos, "XDG_CONFIG_HOME": datos,
                        "BLOCKHOST_PRUEBA_SIN_ENCIERRO": "1"}
        if otra:
            self.entorno["BLOCKHOST_SERVIDOR"] = "amigos"
            os.makedirs(os.path.join(self.raiz, "BlockHost"))
            with open(os.path.join(self.raiz, "BlockHost", "servidores.json"), "w", encoding="utf-8") as f:
                json.dump({"version": 1, "servidores": [{"id": "principal"}, {"id": "amigos", "nombre": "Amigos", "casa": self.hogar}]}, f)
        self._cargar()

    def _cargar(self):
        """servidor.py importa winsrv y novamc cuando los necesita: se dejan listos los de la casa."""
        antes = _poner_modulos({})
        try:
            with mock.patch.dict(os.environ, self.entorno, clear=True), mock.patch.object(sys, "path", [APP, MINIPC, *sys.path]):
                self.modulos = {m: importlib.import_module(m) for m in PROPIOS}
                self.S = Programa({m: self.modulos[m] for m in PARTES})
                self.W, self.N = self.modulos["winsrv"], self.modulos["novamc"]
                self.S.SESION.usar(self.S.SesionWindows() if WINDOWS else self.S.Sesion())
        finally:
            _poner_modulos(antes)
        self.comprobar()

    def comprobar(self):
        """Antes de tocar nada: ninguna carpeta puede ser la de la persona."""
        S, W, N = self.S, self.W, self.N
        rutas = (S.DATOS, S.CONFIG_F, S.PENDIENTES_F, S.LOG_F, S.KNOWN_HOSTS, S.COPIAS_PC, W.HOME, W.DIR, W.NOVA, W.ARRANQUE, W.PID_F,
                 W.PARADO_F, W.CONSOLA, N.HOME, N.CONFIG["server_dir"], *N.CONFIG["respaldos"], getattr(S.SESION, "casa", self.raiz))
        for r in rutas:
            assert os.path.commonpath((self.raiz, os.path.realpath(r))) == self.raiz, f"{r} esta fuera de la casa de mentira"

    # ------------------------------------------------ una prueba
    def entrar(self, prueba):
        entorno = mock.patch.dict(os.environ, self.entorno, clear=True)
        entorno.start()
        prueba.addCleanup(entorno.stop)
        prueba.addCleanup(_poner_modulos, _poner_modulos(self.modulos))
        minipc = os.path.dirname(self.W.__file__)
        if minipc not in sys.path:          # winsrv carga sus vecinos cuando los necesita
            sys.path.append(minipc)
        assert os.path.realpath(os.path.expanduser("~")) == self.raiz
        prueba.addCleanup(self.matar)
        self.nuevo_servidor()

    def mudar(self, hogar=None):
        """Desde aqui los archivos de la casa son los del servidor que vive en `hogar` (sin nada, el primero)."""
        self.hogar = hogar or self.raiz
        self.srv, self.nova = os.path.join(self.hogar, "minecraft-server"), os.path.join(self.hogar, "BlockHost")

    def nuevo_servidor(self, matar=True):
        if matar:
            self.matar()
        for c in (self.srv, self.nova, os.path.join(self.hogar, "respaldos")):
            self._borrar(c)
        for c in (self.srv, self.nova, os.path.join(self.srv, "mods"), os.path.join(self.srv, "mods-desactivados")):
            os.makedirs(c)
        self.S.guardar(self.S.PENDIENTES_F, [])
        self.puerto, rcon = puertos_libres(2)
        self.escribir("eula.txt", "eula=true\n")
        self.escribir(".novamc-version", "1.21.1\n")
        self.escribir("server.properties", "# Creado por BlockHost\n" + "".join(f"{k}={v}\n" for k, v in {
            "motd": "Casa de mentira", "difficulty": "easy", "gamemode": "survival", "max-players": 10, "white-list": "true",
            "view-distance": 8, "enable-rcon": "true", "rcon.port": rcon, "rcon.password": CLAVE, "server-port": self.puerto,
            "level-name": "world"}.items()))
        with open(os.path.join(self.nova, "arranque.json"), "w", encoding="utf-8") as f:
            json.dump({"java": self.java, "xms": 512, "xmx": 1024, "args": [MINECRAFT, "nogui"]}, f)

    @staticmethod
    def _borrar(carpeta, segundos=10):
        """Windows (o el antivirus) puede retener un momento los archivos de un programa que se acaba de cerrar."""
        fin = time.monotonic() + segundos
        while os.path.isdir(carpeta):
            try:
                shutil.rmtree(carpeta)
            except OSError:
                if time.monotonic() > fin:
                    raise
                time.sleep(0.1)

    # ------------------------------------------------ archivos del servidor
    def ruta(self, *partes):
        return os.path.join(self.srv, *partes)

    def escribir(self, nombre, texto):
        with open(self.ruta(nombre), "w", encoding="utf-8") as f:
            f.write(texto)

    def leer(self, *partes):
        with open(self.ruta(*partes), encoding="utf-8") as f:
            return f.read()

    def prop(self, clave):
        return self.N._props_servidor().get(clave)

    def falso(self, **opciones):
        """Como se porta el Minecraft de mentira (ver minecraft.py)."""
        self.escribir("falso.json", json.dumps(opciones))

    def poner_mod(self, ident, pide=(), carpeta="mods-desactivados", nombre=None):
        """Mete un .jar de Fabric a mano y devuelve su nombre de archivo."""
        archivo = f"{ident}-1.0.jar"
        with zipfile.ZipFile(self.ruta(carpeta, archivo), "w") as z:
            z.writestr("fabric.mod.json", json.dumps({
                "schemaVersion": 1, "id": ident, "version": "1.0", "name": nombre or ident.capitalize(),
                "depends": {"minecraft": "*", **{p: "*" for p in pide}}}))
        return archivo

    def mods(self, carpeta="mods"):
        return sorted(os.listdir(self.ruta(carpeta)))

    # ------------------------------------------------ procesos
    def vivos(self):
        """Los procesos que salieron del java de esta casa (los de la persona nunca coinciden)."""
        res = []
        for p in psutil.process_iter(["name"]):
            try:
                if "java" not in (p.info["name"] or "").lower():
                    continue
                orden = p.cmdline()
                if orden and os.path.normcase(orden[0]) == os.path.normcase(self.java) and p.status() != psutil.STATUS_ZOMBIE:
                    res.append(p)
            except psutil.Error:
                continue
        return res

    def matar(self):
        vivos = self.vivos()
        for p in vivos:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        psutil.wait_procs(vivos, timeout=10)
        assert not self.vivos(), "quedo un Minecraft de mentira corriendo"

    def esperar(self, condicion, segundos=10):
        limite = time.time() + segundos
        while time.time() < limite:
            r = condicion()
            if r:
                return r
            time.sleep(0.05)
        raise AssertionError(f"no paso en {segundos} s")

    def borrar(self):
        self.matar()
        shutil.rmtree(self.raiz, ignore_errors=True)
