#!/usr/bin/env python3
"""BlockDeck - lo que solo root puede quitar al desinstalarlo de un Linux (lo llama app/desinstalar.py).

  quitar_linux.py USUARIO            apaga los servidores de BlockDeck y quita todo lo que se prende solo
  quitar_linux.py USUARIO --borrar   ademas quita sus servicios: la persona va a borrar sus mundos

Los servicios de los servidores se quedan sin prender, para que sigan ahi si se vuelve a instalar BlockDeck.
No borra mundos ni respaldos: de eso se encarga la persona, sin root.
"""
import glob
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True          # lo que root deje en la carpeta de BlockDeck, la persona no lo puede borrar
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import alerta_discord  # noqa: E402
import despertador  # noqa: E402
import bedrock_puertos  # noqa: E402
import entrada_systemd  # noqa: E402
import horarios_systemd  # noqa: E402
import instalar_agente  # noqa: E402
import perfil  # noqa: E402
import rcon_local  # noqa: E402
import respaldo_diario  # noqa: E402

SYSTEMD = "/etc/systemd/system"
JAVA = "/opt/novamc-java-*"
APAGAR_S = 200          # systemd espera 90 s a que Minecraft guarde el mundo


def _correr(*orden):
    try:
        r = subprocess.run(orden, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=APAGAR_S,
                           env={**os.environ, "LC_ALL": "C", "LANGUAGE": ""})
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def _quitar(*rutas):
    for ruta in rutas:
        try:
            os.remove(ruta)
        except FileNotFoundError:
            pass


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _apagar(servicio, borrar, raiz, correr):
    """-> True si quedo apagado y sin prenderse solo. Un servicio que la persona hizo a mano solo se toca si va a borrar el mundo."""
    unidad = os.path.join(raiz + SYSTEMD, servicio + ".service")
    nuestro = any(n in _leer(unidad) for n in ("BlockDeck", "BlockHost"))          # el segundo, de cuando se llamaba asi
    if not os.path.exists(unidad) or not (nuestro or borrar):
        return True
    correr("systemctl", "disable", "--now", servicio)
    if correr("systemctl", "is-active", servicio)[1] in ("active", "activating", "deactivating", "reloading"):
        return False
    if borrar and nuestro:
        _quitar(unidad, unidad + ".anterior")
    return True


def _quitar_reloj(servicio, raiz, correr):
    """El del respaldo diario, el de los horarios y el de la entrada del router."""
    for nombres in (respaldo_diario.unidades(servicio), horarios_systemd.unidades(servicio), entrada_systemd.unidades(servicio)):
        unidades = [os.path.join(raiz + SYSTEMD, u) for u in nombres]
        if any(os.path.exists(u) for u in unidades):
            correr("systemctl", "disable", "--now", nombres[1])
            _quitar(*unidades)


def _quitar_vigilantes(perfiles, borrar, raiz, correr):
    """El que duerme el servidor, los avisos de caidas y el acceso desde otras PCs."""
    _quitar(*(raiz + r for r in (despertador.RUTA_LIB, alerta_discord.RUTA_PLANTILLA, alerta_discord.RUTA_LIB)))
    for p in perfiles:
        despertador.usar(p.id)
        if os.path.exists(raiz + despertador.RUTA_UNIDAD):
            correr("systemctl", "disable", "--now", despertador.NOMBRE_UNIDAD + ".service")
        _quitar(*(raiz + r for r in (despertador.RUTA_UNIDAD, despertador.RUN_INFO, despertador.BANDERA)))
        extras = os.path.join(raiz + SYSTEMD, p.servicio + ".service.d")
        _quitar(os.path.join(extras, despertador.NOMBRE_DROPIN), os.path.join(extras, alerta_discord.NOMBRE_DROPIN))
        if borrar:
            regla = "INPUT ! -i lo -p tcp --dport %d -j DROP" % rcon_local.puerto_rcon(p.carpeta)
            correr("/bin/sh", "-c", "for t in iptables ip6tables; do $t -D %s; done" % regla)
            _quitar(*glob.glob(os.path.join(glob.escape(extras), "blockhost-*.conf")))
        if os.path.isdir(extras) and not os.listdir(extras):
            os.rmdir(extras)
    if os.path.exists(raiz + instalar_agente.RUTA_UNIDAD) or os.path.exists(raiz + instalar_agente.RUTA_SUDOERS):
        instalar_agente.cmd_quitar(raiz, correr)


def quitar(hogar, borrar, raiz="", correr=_correr):
    """-> True si todo quedo apagado. Si un servidor no se apaga, no se quita nada mas."""
    perfiles = perfil.todos(hogar)
    for p in perfiles:          # si no, lo prenderian al entrar alguien o a su hora
        for unidad in (despertador.unidad_de(p.id) + ".service", horarios_systemd.unidades(p.servicio)[1]):
            if os.path.exists(os.path.join(raiz + SYSTEMD, unidad)):
                correr("systemctl", "stop", unidad)
    if not all([_apagar(p.servicio, borrar, raiz, correr) for p in perfiles]):
        return False
    for p in perfiles:
        _quitar_reloj(p.servicio, raiz, correr)
    _quitar_vigilantes(perfiles, borrar, raiz, correr)
    if borrar:
        for puerto in range(perfil.PUERTO, perfil.PUERTO + bedrock_puertos.CUANTOS_JAVA):          # los que abrio BlockDeck llevan su nombre; los demas no se tocan
            bedrock_puertos.cambiar("cerrar", str(puerto), lambda *o: (lambda c, t: (c, t.lower()))(*correr(*o)))
        for carpeta in glob.glob(raiz + JAVA):
            shutil.rmtree(carpeta, ignore_errors=True)
    correr("systemctl", "daemon-reload")
    return True


def main(args):
    if len(args) not in (1, 2) or args[1:] not in ([], ["--borrar"]) or not instalar_agente.RE_USUARIO.match(args[0]) or args[0] == "root":
        print(__doc__)
        return 2
    import pwd
    try:
        hogar = pwd.getpwnam(args[0]).pw_dir
    except KeyError:
        print("BlockDeck no puede usar ese nombre de usuario de Linux.")
        return 1
    if not quitar(hogar, args[1:] == ["--borrar"]):
        return 1
    shutil.rmtree(os.path.join(AQUI, "__pycache__"), ignore_errors=True)          # el que dejo root con una version anterior
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
