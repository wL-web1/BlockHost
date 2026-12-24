#!/usr/bin/env python3
"""El tunel de playit.gg: que pasos ya estan hechos en esta PC, y si una direccion de verdad deja entrar.

  tunel.py ver                                    {"puesto", "prendido", "unido", "instalable"}: si / no / null (no se sabe)
  tunel.py instalar                               {"ok": true|false, "motivo": ""|"sin_tienda"|"no_quedo"}   (solo Windows, con winget)
  tunel.py probar java|bedrock DIRECCION [PUERTO]  {"contesta": true|false, "motivo": ""|"no_existe"|"de_casa"|"callada"}

De playit.gg nunca se imprime su clave: solo si ya la tiene.
"""
import ipaddress
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import novamc  # noqa: E402
import perfil  # noqa: E402

DIRECCION = re.compile(r"(?=.{4,100}\Z)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+\Z")
JAVA, BEDROCK = perfil.PUERTO, perfil.PUERTO_BEDROCK
CLAVE = re.compile(r"(?m)^\s*secret_key\s*=\s*[\"']?\w{8}")
SIN_VENTANA = 0x08000000 if os.name == "nt" else 0
PROGRAMA = "DevelopedMethods.playit"          # como se llama en winget; lo publica playit.gg, firmado
INSTALAR_S = 600
DNS_DE_RESPALDO = ("1.1.1.1", "8.8.8.8")
SRV, PREGUNTA = 33, 0x2B1C
MAGIA = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")          # la marca de los mensajes de Minecraft Bedrock
ESPERA_S = 4


# ---------------------------------------------------------------- que pasos ya estan
def _carpetas():
    """Donde deja playit su programa y su clave, segun el sistema."""
    if os.name == "nt":
        e = os.environ
        programas = [os.path.join(e[v], "playit_gg", "bin", "playit.exe") for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if e.get(v)]
        return programas, [os.path.join(e[v], "playit_gg", "playit.toml") for v in ("LOCALAPPDATA", "ProgramData", "APPDATA") if e.get(v)]
    casa = os.path.expanduser("~")
    return ["/opt/playit/playit", "/usr/local/bin/playit"], [os.path.join(casa, ".config", "playit_gg", "playit.toml"), "/etc/playit/playit.toml"]


def _corriendo():
    try:
        if os.name == "nt":
            salida = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", timeout=20, creationflags=SIN_VENTANA).stdout
            return any(linea.lower().startswith('"playit') for linea in salida.splitlines())
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                with open(f"/proc/{pid}/comm", encoding="utf-8", errors="replace") as f:
                    if f.read().startswith("playit"):
                        return True
            except OSError:              # termino mientras se miraba
                continue
        return False
    except (OSError, subprocess.SubprocessError):
        return None


def _con_clave(rutas):
    no_se_sabe = False
    for ruta in rutas:
        try:
            with open(ruta, encoding="utf-8", errors="replace") as f:
                if CLAVE.search(f.read(20_000)):
                    return True
        except FileNotFoundError:
            continue
        except OSError:                  # es de otro usuario: existe, pero no se puede leer
            no_se_sabe = True
    return None if no_se_sabe else False


def ver():
    programas, claves = _carpetas()
    prendido, unido = _corriendo(), _con_clave(claves)
    puesto = bool(prendido or unido or shutil.which("playit") or any(os.path.isfile(p) for p in programas))
    return {"puesto": puesto, "prendido": prendido, "unido": unido if puesto else False, "instalable": not puesto and _tienda() is not None}


# ---------------------------------------------------------------- instalarlo
def _tienda():
    """El instalador de programas que trae Windows (winget), o None. Es un alias: isfile puede decir que no aunque funcione."""
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        return None
    ruta = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps", "winget.exe")
    return ruta if os.path.lexists(ruta) else None


def instalar():
    """Windows lo baja de su catalogo, comprueba su huella y pide permiso en su propia ventana."""
    if ver()["puesto"]:
        return {"ok": True, "motivo": ""}
    tienda = _tienda()
    if not tienda:
        return {"ok": False, "motivo": "sin_tienda"}
    try:
        r = subprocess.run([tienda, "install", "--id", PROGRAMA, "--exact", "--source", "winget", "--silent", "--accept-source-agreements",
                            "--accept-package-agreements", "--disable-interactivity"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=INSTALAR_S, creationflags=SIN_VENTANA)
        if r.returncode:
            print(f"winget {r.returncode}: {r.stdout.decode('utf-8', 'replace').strip()[-200:]}", file=sys.stderr)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"winget: {type(e).__name__}", file=sys.stderr)
    return {"ok": True, "motivo": ""} if ver()["puesto"] else {"ok": False, "motivo": "no_quedo"}          # cuenta lo que quedo, no lo que dijo


# ---------------------------------------------------------------- probar una direccion
def _pregunta_srv(nombre):
    partes = b"".join(bytes([len(p)]) + p.encode("ascii") for p in nombre.split("."))
    return struct.pack(">6H", PREGUNTA, 0x0100, 1, 0, 0, 0) + partes + b"\0" + struct.pack(">2H", SRV, 1)


def _nombre_dns(m, i):
    """Un nombre dentro de una respuesta DNS. -> (nombre, donde sigue)"""
    partes, fin = [], None
    for _ in range(64):
        n = m[i]
        if n >= 0xC0:                    # "lo demas esta en tal lugar"
            fin = fin or i + 2
            i = (n & 0x3F) << 8 | m[i + 1]
        elif n:
            partes.append(m[i + 1:i + 1 + n].decode("ascii"))
            i += n + 1
        else:
            return ".".join(partes).lower(), fin or i + 1
    raise ValueError


def leer_srv(m):
    """A donde manda una direccion sin puerto. -> (host, puerto) o None"""
    marca, _, preguntas, respuestas = struct.unpack(">4H", m[:8])
    if marca != PREGUNTA:
        return None
    i = 12
    for _ in range(preguntas):
        i = _nombre_dns(m, i)[1] + 4
    for _ in range(respuestas):
        i = _nombre_dns(m, i)[1]
        tipo, _, _, largo = struct.unpack(">2HIH", m[i:i + 10])
        i += 10
        if tipo == SRV:
            puerto = struct.unpack(">3H", m[i:i + 6])[2]
            host = _nombre_dns(m, i + 6)[0]
            return (host, puerto) if DIRECCION.match(host) and puerto else None
        i += largo
    return None


def _servidores_dns():
    try:
        with open("/etc/resolv.conf", encoding="utf-8", errors="replace") as f:
            propios = re.findall(r"(?m)^nameserver\s+([\d.]+)\s*$", f.read())
    except OSError:
        propios = []
    return [*propios[:2], *DNS_DE_RESPALDO]


def buscar_srv(direccion):
    """Como hace Minecraft con una direccion sin puerto: pregunta a que puerto va."""
    for dns in _servidores_dns():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(2)
                s.connect((dns, 53))
                s.send(_pregunta_srv("_minecraft._tcp." + direccion))
                return leer_srv(s.recv(2048))
        except (OSError, ValueError, IndexError, struct.error):
            continue
    return None


def _de_internet(host):
    """Las IP de esa direccion, si son de internet: BlockDeck no toca la puerta de otros aparatos de la casa."""
    ips = {x[4][0] for x in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    return sorted(ips) if all(ipaddress.ip_address(ip).is_global for ip in ips) else []


def ping_bedrock(ip, puerto, espera=ESPERA_S):
    familia = socket.AF_INET6 if ":" in ip else socket.AF_INET
    with socket.socket(familia, socket.SOCK_DGRAM) as s:
        s.settimeout(espera)
        s.connect((ip, puerto))
        s.send(b"\x01" + struct.pack(">q", 1) + MAGIA + struct.pack(">q", 2))
        return s.recv(2048)[:1] == b"\x1c"


def _contesta(tipo, ips, host, puerto):
    for ip in ips:
        try:
            if ping_bedrock(ip, puerto) if tipo == "bedrock" else novamc.ping_minecraft(ip, puerto, timeout=ESPERA_S, intentos=1, nombre=host)["en_linea"]:
                return True
        except OSError:
            continue
    return False


def probar(tipo, direccion, puerto=None):
    host = direccion
    if tipo == "java" and not puerto:
        host, puerto = buscar_srv(direccion) or (direccion, JAVA)
    try:
        ips = _de_internet(host)
    except (OSError, UnicodeError):
        return {"contesta": False, "motivo": "no_existe"}
    if not ips:
        return {"contesta": False, "motivo": "de_casa"}
    bien = _contesta(tipo, ips, host, puerto or BEDROCK)
    return {"contesta": bien, "motivo": "" if bien else "callada"}


def main(args):
    if args == ["ver"]:
        return ver()
    if args == ["instalar"]:
        return instalar()
    if len(args) in (3, 4) and args[0] == "probar" and args[1] in ("java", "bedrock") and DIRECCION.match(args[2]):
        puerto = args[3] if len(args) == 4 else ""
        if not puerto or (puerto.isdigit() and 1 <= int(puerto) <= 65535):
            return probar(args[1], args[2], int(puerto) if puerto else None)
    print("Uso: tunel.py ver | instalar | probar java|bedrock DIRECCION [PUERTO]", file=sys.stderr)
    return None


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    _r = main(sys.argv[1:])
    if _r is None:
        sys.exit(2)
    print(json.dumps(_r))
