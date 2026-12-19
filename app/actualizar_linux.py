"""Auto-actualizacion de BlockHost en Linux: nombre del paquete y script sh que cambia la carpeta."""
import os, platform, shlex, shutil, subprocess

CASA_APP = os.path.join(os.path.expanduser("~"), ".local", "share", "BlockHost")
RAIZ_AGENTE = "/usr/local/lib/blockhost/raiz_agente.py"
NO_COMPATIBLE = "Esta PC no es compatible todavia."


def nombre_paquete(maquina=None):
    """BlockHost-linux-<arquitectura>.tar.gz para esta PC (platform.machine() si no se da)."""
    m = (platform.machine() if maquina is None else maquina).lower()
    if m in ("x86_64", "amd64"):
        return "BlockHost-linux-x86_64.tar.gz"
    if m in ("aarch64", "arm64"):
        return "BlockHost-linux-arm64.tar.gz"
    raise ValueError(NO_COMPATIBLE)


def script(tar, sha_esperado, destino, relanzar, agente, log):
    """Texto del sh que cambia `destino` por el paquete `tar`. Si algo falla deja la version vieja y vuelve a arrancar."""
    q = shlex.quote
    reiniciar = (f"sudo -n /usr/bin/python3 -I {RAIZ_AGENTE} servicio restart blockhost-agente "
                 f">/dev/null 2>&1 || nota 'no se pudo reiniciar el agente'\n") if agente else ""
    abrir = ('( setsid nohup "$exe" >/dev/null 2>&1 < /dev/null & )\n') if relanzar else ""
    return f"""#!/bin/sh
tar={q(tar)}
esperado={q(str(sha_esperado).lower())}
destino={q(destino)}
log={q(log)}
exe="$destino/app/BlockHost"
nota() {{ printf '%s  %s\\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >> "$log"; }}
volver() {{
  nota "$1"
  rm -rf "$destino.nuevo"
  [ -d "$destino.viejo" ] && [ ! -e "$destino" ] && mv "$destino.viejo" "$destino"
  {abrir}  {reiniciar}  exit 1
}}
real=$(sha256sum "$tar" 2>/dev/null | cut -d' ' -f1)
if [ "$real" != "$esperado" ]; then
  nota "la actualizacion no se aplico: la huella del paquete no coincide"
  exit 1
fi
sleep 2
rm -rf "$destino.nuevo" "$destino.viejo"
mkdir -p "$destino.nuevo" && tar -xzf - -C "$destino.nuevo" --strip-components=1 < "$tar" \\
  || {{ rm -rf "$destino.nuevo"; nota "la actualizacion no se aplico: no se pudo descomprimir"; exit 1; }}
[ -f "$destino.nuevo/app/BlockHost" ] \\
  || {{ rm -rf "$destino.nuevo"; nota "la actualizacion no se aplico: el paquete no trae BlockHost"; exit 1; }}
chmod +x "$destino.nuevo/app/BlockHost"
# cualquier BlockHost de esta carpeta (agente, vigilante, ventana) se cierra antes de cambiar los archivos
for p in /proc/[0-9]*; do
  [ "$(readlink "$p/exe" 2>/dev/null)" = "$exe" ] && kill "${{p#/proc/}}" 2>/dev/null
done
sleep 1
mv "$destino" "$destino.viejo" || volver "la actualizacion no se aplico: no se pudo apartar la version vieja"
if ! mv "$destino.nuevo" "$destino"; then
  rm -rf "$destino" 2>/dev/null
  mv "$destino.viejo" "$destino"
  volver "la actualizacion fallo: se dejo la version anterior"
fi
rm -rf "$destino.viejo"
{abrir}{reiniciar}exit 0
"""


def lanzar(ruta_script, con_systemd=False):
    """Corre el script suelto del proceso actual. Con `con_systemd` usa una unidad aparte: asi no muere junto con el agente."""
    cmd = ["sh", ruta_script]
    if con_systemd and shutil.which("systemd-run"):
        cmd = ["systemd-run", "--user", "--quiet", "--collect"] + cmd
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, close_fds=True)
