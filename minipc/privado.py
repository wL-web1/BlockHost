#!/usr/bin/env python3
"""BlockDeck en Linux - los mods no pueden leer las contrasenas de BlockDeck (nube.json, alertas.json) ni las de sus otros servidores.

Minecraft corre con el usuario de la persona: los permisos de un archivo no lo detienen. Lo detiene systemd, que le tapa carpetas:
  - Se tapa la carpeta entera y no cada archivo: BlockDeck los guarda cambiandolos de golpe, y el archivo nuevo ya no estaria tapado.
  - PrivateUsers: sin eso llegaria a lo tapado por /proc/N/root de cualquier otro programa de la persona.
Un servidor que vive dentro de ~/BlockHost ve esa carpeta vacia, con solo la suya adentro.

  sudo python3 privado.py --proteger CASA CARPETA [SERVICIO]     CARPETA, la del servidor: entera, o desde CASA
  sudo python3 privado.py --quitar [SERVICIO]
Se aplica la proxima vez que prende el servidor. Un servidor nuevo ya nace asi (instalar_servidor.py).
"""
import os
import posixpath
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perfil  # noqa: E402

SYSTEMD = "/etc/systemd/system"
ARCHIVO = "blockhost-privado.conf"
RE_SERVICIO = re.compile(r"(?:minecraft|mc)(?:-[a-z0-9_-]{1,32})?")
RUTA_OK = re.compile(r"/[^\x00-\x1f\"'\\:]+")          # lo que systemd entenderia de otra forma
BOT = "discord-smp-bot"          # el bot de avisos: alertas.json dice que su contrasena esta ahi


def _dentro(ruta, de):
    return ruta == de or ruta.startswith(de.rstrip("/") + "/")


def _q(ruta):
    if not RUTA_OK.fullmatch(ruta):
        raise ValueError("Esa carpeta tiene un nombre que Linux no deja proteger.")
    ruta = ruta.replace("%", "%%")
    return f'"{ruta}"' if " " in ruta else ruta


def _tapar(ruta):
    ruta = _q(ruta)
    return '"-' + ruta[1:] if ruta.startswith('"') else "-" + ruta          # "-": si no existe, no pasa nada


def lineas(casa, carpeta):
    """Lo que va en [Service] del servidor que vive en `carpeta`; `casa` es la carpeta personal."""
    carpeta = posixpath.normpath(carpeta)
    comun, suya = posixpath.join(casa, perfil.DATOS), posixpath.dirname(carpeta)
    tapadas = [posixpath.join(casa, BOT), posixpath.join(casa, perfil.RESPALDOS), posixpath.join(suya, perfil.DATOS), posixpath.join(suya, perfil.RESPALDOS)]
    if _dentro(carpeta, comun):
        vacia = [f"TemporaryFileSystem={_q(comun)}:ro" if " " not in comun else f'TemporaryFileSystem="{_q(comun)[1:-1]}:ro"', f"BindPaths={_q(carpeta)}"]
        tapadas = [t for t in tapadas if not _dentro(t, comun)]
    else:
        vacia, tapadas = [], [comun, *tapadas]
    if any(_dentro(carpeta, t) for t in tapadas):
        raise ValueError("Esa carpeta tiene un nombre que Linux no deja proteger.")
    return "\n".join([*vacia, "InaccessiblePaths=" + " ".join(_tapar(t) for t in dict.fromkeys(tapadas)), "PrivateUsers=yes"]) + "\n"


def _correr(orden):
    r = subprocess.run(orden, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout


def _archivo(servicio, systemd):
    if not RE_SERVICIO.fullmatch(servicio):
        raise ValueError("Ese nombre de servidor no es válido.")
    return os.path.join(systemd, servicio + ".service.d", ARCHIVO)


def proteger(casa, carpeta, servicio=perfil.SERVICIO, systemd=SYSTEMD, correr=_correr):
    destino = _archivo(servicio, systemd)
    carpeta = posixpath.normpath(posixpath.join(casa, carpeta))
    comun = posixpath.join(casa, perfil.DATOS)
    usa = correr(["systemctl", "show", servicio, "-p", "ExecStart", "--value"])[1]
    if any(not _dentro(r, carpeta) for r in re.findall(re.escape(comun) + r"/[^\s;\"']*", usa)):
        raise ValueError("Tu servidor usa un programa que está en la carpeta de BlockDeck, y así no podría prender. No se cambió nada.")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    perfil.escribir_texto(destino, "# BlockDeck: los mods no pueden leer tus contraseñas\n[Service]\n" + lineas(casa, carpeta), 0o644)
    if correr(["systemctl", "daemon-reload"])[0]:
        raise ValueError("No se pudo. Prueba otra vez.")


def quitar(servicio=perfil.SERVICIO, systemd=SYSTEMD, correr=_correr):
    try:
        os.remove(_archivo(servicio, systemd))
    except FileNotFoundError:
        pass
    correr(["systemctl", "daemon-reload"])


def main(args):
    try:
        if args[:1] == ["--proteger"] and len(args) in (3, 4):
            proteger(*args[1:])
            print("Listo. Se aplica la próxima vez que prendas el servidor.")
            return 0
        if args[:1] == ["--quitar"] and len(args) in (1, 2):
            quitar(*args[1:])
            return 0
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
