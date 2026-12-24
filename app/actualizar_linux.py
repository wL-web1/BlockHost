"""Auto-actualizacion de BlockDeck en Linux: nombre del paquete y script sh que cambia la carpeta."""
import os, platform, shlex, subprocess

from hijos import entorno_hijo
from nucleo import la_que_hay

CASA_APP = la_que_hay(os.path.join(os.path.expanduser("~"), ".local", "share"))
RAIZ_AGENTE = "/usr/local/lib/blockhost/raiz_agente.py"
NO_COMPATIBLE = "BlockDeck todavía no funciona en este tipo de PC."


def nombre_paquete(maquina=None):
    """BlockDeck-linux-<arquitectura>.tar.gz para esta PC (platform.machine() si no se da)."""
    m = (platform.machine() if maquina is None else maquina).lower()
    if m in ("x86_64", "amd64"):
        return "BlockDeck-linux-x86_64.tar.gz"
    if m in ("aarch64", "arm64"):
        return "BlockDeck-linux-arm64.tar.gz"
    raise ValueError(NO_COMPATIBLE)


def script(tar, sha_esperado, destino, relanzar, agente, log, args=()):
    """Texto del sh que cambia `destino` por el paquete `tar`. Si algo falla deja la version vieja y vuelve a arrancar."""
    q = shlex.quote
    reiniciar = (f"sudo -n /usr/bin/python3 -I {RAIZ_AGENTE} servicio restart blockhost-agente "
                 f">/dev/null 2>&1 || nota 'no se pudo reiniciar el agente'\n") if agente else ""
    extra = "".join(" " + q(a) for a in args)          # p. ej. --seccion ajustes (volver a la misma seccion)
    abrir = (f'( setsid nohup "$exe"{extra} >/dev/null 2>&1 < /dev/null & )\n') if relanzar else ""
    return f"""#!/bin/sh
tar={q(tar)}
esperado={q(str(sha_esperado).lower())}
destino={q(destino)}
log={q(log)}
exe="$destino/app/BlockDeck"
nota() {{ printf '%s  %s\\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >> "$log"; }}
volver() {{
  nota "$1"
  rm -rf "$destino.nuevo"
  [ -d "$destino.viejo" ] && [ ! -e "$destino" ] && mv "$destino.viejo" "$destino"
  {abrir}  {reiniciar}  exit 1
}}
real=$(sha256sum "$tar" 2>/dev/null | cut -d' ' -f1)
if [ "$real" != "$esperado" ]; then
  volver "la actualizacion no se aplico: la huella del paquete no coincide"
fi
sleep 2
rm -rf "$destino.nuevo" "$destino.viejo"
mkdir -p "$destino.nuevo" && tar -xzf - -C "$destino.nuevo" --strip-components=1 < "$tar" \\
  || volver "la actualizacion no se aplico: no se pudo descomprimir"
[ -f "$destino.nuevo/app/BlockDeck" ] \\
  || volver "la actualizacion no se aplico: el paquete no trae BlockDeck"
chmod +x "$destino.nuevo/app/BlockDeck"
# cualquier BlockDeck de esta carpeta (agente, vigilante, ventana) se cierra antes de cambiar los archivos
real=$(readlink -f "$exe" 2>/dev/null || printf '%s' "$exe")
buscar() {{ for p in /proc/[0-9]*; do
  [ "$(readlink "$p/exe" 2>/dev/null)" = "$real" ] && echo "${{p#/proc/}}"
done; }}
for n in $(buscar); do kill "$n" 2>/dev/null; done
sleep 2
for n in $(buscar); do kill -9 "$n" 2>/dev/null; done
sleep 1
mv "$destino" "$destino.viejo" || volver "la actualizacion no se aplico: no se pudo apartar la version vieja"
if ! mv "$destino.nuevo" "$destino"; then
  rm -rf "$destino" 2>/dev/null
  mv "$destino.viejo" "$destino"
  volver "la actualizacion fallo: se dejo la version anterior"
fi
if ! timeout 60 "$exe" --version >/dev/null 2>&1 < /dev/null; then
  rm -rf "$destino.malo"; mv "$destino" "$destino.malo" && mv "$destino.viejo" "$destino" && rm -rf "$destino.malo"
  volver "la actualizacion fallo: la version nueva no arranca y se dejo la version anterior"
fi
rm -rf "$destino.viejo"
{abrir}{reiniciar}exit 0
"""


def lanzar(ruta_script):
    """Corre el script suelto del proceso actual (sobrevive al agente). True si arranco."""
    try:
        subprocess.Popen(["sh", ruta_script], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True, env=entorno_hijo())
        return True
    except OSError:
        return False
