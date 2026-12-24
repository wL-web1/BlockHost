"""Un servidor de Minecraft de verdad, de principio a fin: crear, contestar, respaldar, restaurar y apagar.

    python build/probar_minecraft.py --tipo paper --acepto-la-eula

Lo corre .github/workflows/noche.yml cada noche, con los mismos scripts que usa BlockDeck.
En Windows todo vive en una carpeta temporal que hace de carpeta personal: no toca tu BlockDeck, ni el registro, ni el
Firewall, y el servidor solo se ve desde esta PC. En Linux se instala como servicio, con sudo: usa una PC de pruebas.

--acepto-la-eula es tu aceptacion de la licencia de Minecraft (https://aka.ms/MinecraftEULA). Sin eso no empieza.
"""
import argparse
import getpass
import json
import os
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MINIPC, APP = os.path.join(RAIZ, "minipc"), os.path.join(RAIZ, "app")
WINDOWS = os.name == "nt"
TIPOS = ("vanilla", "paper", "fabric")
CREAR_S, SCRIPT_S, RESPONDER_S = 30 * 60, 15 * 60, 10 * 60
JUGADORES = 7          # lo pide la prueba y lo tiene que contestar el servidor


class Fallo(Exception):
    pass


def comprobar(bien, que):
    if not bien:
        raise Fallo(que)
    print("  bien: " + que, flush=True)


def paso(texto):
    print(f"\n{time.strftime('%H:%M:%S')}  {texto}", flush=True)


# ---------------------------------------------------------------- hablar como un jugador
def _varint(n):
    r = b""
    while True:
        n, b = n >> 7, n & 0x7F
        r += bytes([b | (0x80 if n else 0)])
        if not n:
            return r


def _recibir(s, n):
    r = b""
    while len(r) < n:
        trozo = s.recv(n - len(r))
        if not trozo:
            raise OSError("el servidor corto la conexion")
        r += trozo
    return r


def _leer_varint(s):
    n = 0
    for i in range(5):
        b = _recibir(s, 1)[0]
        n |= (b & 0x7F) << (7 * i)
        if not b & 0x80:
            return n
    raise ValueError("numero demasiado largo")


def ping(puerto):
    """Lo que ve Minecraft en su lista de servidores: {"version", "players", "description"...}"""
    with socket.create_connection(("127.0.0.1", puerto), timeout=10) as s:
        anfitrion = b"127.0.0.1"
        saludo = b"\0" + _varint(0) + _varint(len(anfitrion)) + anfitrion + struct.pack(">H", puerto) + b"\1"
        s.sendall(_varint(len(saludo)) + saludo + b"\1\0")
        _leer_varint(s), _leer_varint(s)          # largo del paquete y su numero
        return json.loads(_recibir(s, _leer_varint(s)))


def puerto_cerrado(puerto):
    with socket.socket() as s:
        s.settimeout(2)
        return s.connect_ex(("127.0.0.1", puerto)) != 0


PUERTOS_DE_PRUEBA = (26000, 32000)


def dos_puertos_libres():
    """El primero de dos seguidos: juego y consola. Por debajo de los que Windows (49152) y Linux (32768) reparten a cualquier
    programa que se conecta: uno de esos puede ocuparse mientras se descarga el servidor."""
    for _ in range(50):
        with socket.socket() as a, socket.socket() as b:
            n = random.randrange(*PUERTOS_DE_PRUEBA)
            try:
                a.bind(("127.0.0.1", n))
                b.bind(("127.0.0.1", n + 1))
            except OSError:
                continue
            return n
    raise Fallo("no hay puertos libres")


# ---------------------------------------------------------------- donde corre
class Sitio:
    """La carpeta personal y los scripts de BlockDeck, como los usa la app en este sistema."""
    def __init__(self, casa):
        self.casa = casa
        sys.path[:0] = [MINIPC, APP]
        import perfil
        self.perfil = perfil.actual(casa)
        self.scripts = MINIPC

    @property
    def puerto(self):
        import perfil
        return perfil.puerto(perfil.leer_props(self.perfil.carpeta))

    def correr(self, *orden, limite=SCRIPT_S):
        print("  $ " + " ".join(orden), flush=True)
        r = subprocess.run(orden, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", timeout=limite,
                           cwd=self.perfil.datos)
        print("".join(f"    {linea}\n" for linea in r.stdout.splitlines()[-12:]), end="", flush=True)
        if r.returncode:
            raise Fallo(f"{os.path.basename(orden[1])} termino con {r.returncode}")
        return r.stdout

    def script(self, nombre, *args, **extra):
        return self.correr(sys.executable if WINDOWS else "python3", os.path.join(self.scripts, nombre), *args, **extra)

    def orden(self, comando):
        import novamc
        novamc.CONFIG["server_dir"] = self.perfil.carpeta
        return novamc.ejecutar_rcon(comando)


class EnWindows(Sitio):
    def __init__(self, casa):
        """Desde aqui, para esta prueba y lo que ella abra, la carpeta personal es `casa`."""
        local = os.path.join(casa, "AppData", "Local")
        puerto = dos_puertos_libres()
        os.makedirs(local, exist_ok=True)
        os.environ.update({"HOME": casa, "USERPROFILE": casa, "LOCALAPPDATA": local, "BLOCKHOST_PRUEBA_LOCAL": "1", "BLOCKHOST_PRUEBA_PUERTO": str(puerto)})
        for sobra in ("NOVAMC_DIR", "BLOCKHOST_SERVIDOR"):
            os.environ.pop(sobra, None)
        super().__init__(casa)
        os.makedirs(self.perfil.datos, exist_ok=True)
        import winsrv
        self.winsrv = winsrv
        if not winsrv.NOVA.startswith(casa):
            raise Fallo("la carpeta de pruebas no se esta usando")

    def crear(self, opciones):
        self.script("instalar_servidor.py", "--windows", opciones, limite=CREAR_S)
        comprobar(self.puerto == int(os.environ["BLOCKHOST_PRUEBA_PUERTO"]), "usa el puerto de la prueba")

    def restaurar(self, archivo):
        self.script("respaldo.py", "--restaurar", archivo)

    def prendido(self):
        return bool(self.winsrv.proceso())

    def apagar(self):
        return self.winsrv.detener(180)

    def prender(self):
        self.winsrv.prender()

    def registro(self):
        return self.winsrv.CONSOLA

    def encerrado(self):
        import encierro
        return encierro.estado(self.winsrv) == "si"          # "no" es apagado en Ajustes: tampoco lo protege

    def limpiar(self):
        self.winsrv.detener(30)


class EnLinux(Sitio):
    def __init__(self, casa):
        super().__init__(casa)
        self.servicio = self.perfil.servicio
        if os.path.exists(self.perfil.carpeta) or os.path.exists(f"/etc/systemd/system/{self.servicio}.service"):
            raise Fallo("Esta PC ya tiene un servidor. Usa una PC de pruebas.")
        from nucleo import ARCHIVOS_REMOTOS
        self.scripts = self.perfil.datos          # donde los deja BlockDeck al conectarse
        os.makedirs(self.scripts, exist_ok=True)
        for nombre in ARCHIVOS_REMOTOS:
            shutil.copy2(os.path.join(MINIPC, nombre), self.scripts)

    def crear(self, opciones):
        self.correr("sudo", "python3", os.path.join(self.scripts, "instalar_servidor.py"), getpass.getuser(), opciones, limite=CREAR_S)

    def restaurar(self, archivo):
        self.correr("sudo", "bash", os.path.join(self.scripts, "restaurar.sh"), os.path.join(self.perfil.respaldos, archivo))

    def prendido(self):
        return subprocess.run(["systemctl", "is-active", "--quiet", self.servicio]).returncode == 0

    def apagar(self):
        self.correr("sudo", "systemctl", "stop", self.servicio)
        return not self.prendido()

    def prender(self):
        self.correr("sudo", "systemctl", "start", self.servicio)

    def registro(self):
        return os.path.join(self.perfil.carpeta, "logs", "latest.log")

    def encerrado(self):
        """Se mira por dentro, como root: lo que Minecraft ve en la carpeta de BlockDeck. Y desde ahi no se llega por otro programa de la persona."""
        def ver(que):
            return subprocess.run(["systemctl", "show", self.servicio, "-p", que, "--value"], capture_output=True, text=True).stdout.strip()
        visto = subprocess.run(["sudo", "ls", "-A", f"/proc/{ver('MainPID')}/root{os.path.join(os.path.expanduser('~'), 'BlockHost')}"], capture_output=True, text=True)
        espacio = [subprocess.run(["sudo", "readlink", f"/proc/{p}/ns/user"], capture_output=True, text=True).stdout.strip() for p in (ver("MainPID"), "self")]
        return "ProtectHome" in subprocess.run(["systemctl", "cat", self.servicio], capture_output=True, text=True).stdout and "nube.json" not in visto.stdout \
            and "perfil.py" not in visto.stdout and all(espacio) and espacio[0] != espacio[1]

    def limpiar(self):
        subprocess.run(["sudo", "systemctl", "disable", "--now", self.servicio], capture_output=True)


# ---------------------------------------------------------------- la prueba
def esperar_que_conteste(sitio):
    """Contesta como servidor y por la consola interna. -> lo que dice el ping"""
    limite, ultimo = time.time() + RESPONDER_S, None
    while time.time() < limite:
        try:
            estado = ping(sitio.puerto)
            sitio.orden("list")
            return estado
        except Exception as e:          # aun esta prendiendo
            ultimo = e
        if not sitio.prendido():
            raise Fallo("el servidor se apago solo")
        time.sleep(3)
    raise Fallo(f"el servidor no contesta: {ultimo}")


def marcar(sitio, nombre):
    sitio.orden(f"scoreboard objectives add {nombre} dummy")
    comprobar(nombre in sitio.orden("scoreboard objectives list"), f"el mundo guarda la marca '{nombre}'")


def crear(sitio, tipo, version):
    import versiones
    version = version or versiones.versiones_minecraft(tipo)["recomendada"]
    paso(f"Crear {tipo} {version}")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, dir=sitio.perfil.datos, encoding="utf-8") as f:
        # llega aqui solo con --acepto-la-eula
        json.dump({"tipo": tipo, "version": version, "loader": "", "eula": True, "jugador": "", "ram_mb": 2048, "max_jugadores": JUGADORES, "motd": "Prueba de BlockDeck",
                   "mods": list(versiones.MODS_FABRIC) if tipo == "fabric" else [], "reemplazar": False}, f)
    sitio.crear(f.name)
    return version


def probar(sitio, tipo, version=""):
    version = crear(sitio, tipo, version)

    paso("Contestar")
    estado = esperar_que_conteste(sitio)
    comprobar(version in estado["version"]["name"], f"contesta con la version {estado['version']['name']}")
    comprobar(estado["players"]["max"] == JUGADORES, "contesta con los ajustes que se pidieron")
    comprobar(sitio.encerrado(), "Minecraft no puede leer los archivos de la persona")
    comprobar(re.search(rf"\b0\b.*\b{JUGADORES}\b", sitio.orden("list")), "la consola contesta")
    if tipo == "fabric":
        comprobar(any(f.endswith(".jar") for f in os.listdir(os.path.join(sitio.perfil.carpeta, "mods"))), "los mods estan puestos")

    paso("Respaldar, con el servidor prendido")
    marcar(sitio, "antes")
    sitio.script("respaldo.py")
    lista = json.loads(sitio.script("respaldo.py", "--lista").splitlines()[-1])["respaldos"]
    comprobar(len(lista) == 1 and lista[0]["bien"], "hay un respaldo, y sirve")
    archivo = lista[0]["archivo"]
    sitio.script("respaldo.py", "--revisar", archivo)

    paso("Restaurar")
    marcar(sitio, "despues")
    sitio.restaurar(archivo)
    esperar_que_conteste(sitio)
    marcas = sitio.orden("scoreboard objectives list")
    comprobar("antes" in marcas and "despues" not in marcas, "el mundo volvio a como estaba en el respaldo")
    comprobar(any("-antes-de-restaurar-" in d for d in os.listdir(sitio.perfil.carpeta)), "el mundo de antes se guardo aparte")

    paso("Apagar")
    marcar(sitio, "alfinal")          # sin save-all: solo queda si al apagar se guardo el mundo
    puerto = sitio.puerto
    comprobar(sitio.apagar(), "el servidor se apago")
    comprobar(puerto_cerrado(puerto), "ya no contesta")
    sitio.prender()
    esperar_que_conteste(sitio)
    comprobar("alfinal" in sitio.orden("scoreboard objectives list"), "al apagar se guardo el mundo")
    comprobar(sitio.apagar(), "el servidor se apago otra vez")


def fin_del_registro(sitio):
    try:
        with open(sitio.registro(), encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-60:])
    except OSError:
        return "(no hay registro)"


def en_su_carpeta(args, casa):
    sitio = (EnWindows if WINDOWS else EnLinux)(casa)
    try:
        probar(sitio, args.tipo, args.version)
        print("\nTodo bien.", flush=True)
        return 0
    except (Fallo, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        print(f"\nFALLA: {type(e).__name__}: {e}\n\n--- registro del servidor\n{fin_del_registro(sitio)}", flush=True)
        return 1
    finally:
        sitio.limpiar()


def main(argv=None):
    for salida in (sys.stdout, sys.stderr):
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tipo", choices=TIPOS, required=True)
    p.add_argument("--version", default="", help="de Minecraft; si falta, la recomendada")
    p.add_argument("--acepto-la-eula", action="store_true", help="acepto la licencia de Minecraft: https://aka.ms/MinecraftEULA")
    args = p.parse_args(argv)
    if not args.acepto_la_eula:
        p.error("lee la licencia de Minecraft (https://aka.ms/MinecraftEULA) y agrega --acepto-la-eula si la aceptas")
    if not WINDOWS:
        return en_su_carpeta(args, os.path.expanduser("~"))
    # como en una PC de verdad (C:\\Users\\nombre): la carpeta personal es privada, pero la de arriba la pueden ver todos los usuarios.
    # Dentro de la carpeta temporal de Windows, que es privada, Minecraft encerrado no podria resolver su propia ruta.
    arriba = os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, "BlockDeckPruebas")
    os.makedirs(arriba, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="blockhost-prueba-", dir=arriba, ignore_cleanup_errors=True) as t:
        return en_su_carpeta(args, os.path.realpath(t))


if __name__ == "__main__":
    sys.exit(main())
