"""Instala BlockDeck, lo abre y lo desinstala de verdad. Lo corre publicar.yml en una PC limpia de GitHub.

    python build/probar_instalador.py --en-esta-pc

Pone un mundo y un respaldo de mentira en la carpeta personal y comprueba que solo se borran si se pide. Cambia de
verdad la PC donde corre: por eso hay que decirlo con --en-esta-pc, y no empieza si ya hay algo de BlockDeck.
"""
import glob
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(AQUI, "salida")
CASA = os.path.expanduser("~")
WINDOWS = os.name == "nt"
MUNDO = os.path.join(CASA, "minecraft-server", "world", "level.dat")
RESPALDO = os.path.join(CASA, "respaldos", "novamc-2026-01-01_0400.tar.gz")
UNIDAD = "/etc/systemd/system/minecraft.service"
if WINDOWS:
    DATOS = os.path.join(os.environ["LOCALAPPDATA"], "BlockDeck")
    PROGRAMA = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "BlockDeck")
    EXE = os.path.join(PROGRAMA, "app", "BlockDeck.exe")
    ACCESOS = [os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "BlockDeck.lnk")]
else:
    DATOS = os.path.join(CASA, ".config", "BlockDeck")
    PROGRAMA = os.path.join(CASA, ".local", "share", "BlockDeck")
    EXE = os.path.join(PROGRAMA, "app", "BlockDeck")
    ACCESOS = [os.path.join(CASA, ".local", "share", "applications", n) for n in ("blockhost.desktop", "blockhost-desinstalar.desktop")]
DE_BLOCKHOST = (DATOS, PROGRAMA, os.path.join(CASA, "BlockHost"), os.path.join(CASA, "minecraft-server"), os.path.join(CASA, "respaldos"))


def comprobar(bien, que):
    print(("bien   " if bien else "FALLA  ") + que, flush=True)
    if not bien:
        sys.exit(1)


def esperar(listo, segundos=120):
    fin = time.time() + segundos
    while not listo() and time.time() < fin:
        time.sleep(1)
    return listo()


def por_que_no():
    """El programa escribe el motivo en su registro. El desinstalador de Windows no lo dice, asi que ahi se le pregunta al programa."""
    for ruta in glob.glob(os.path.join(DATOS, "*.log")):
        with open(ruta, encoding="utf-8", errors="replace") as f:
            print(f"--- {ruta}\n{f.read()[-3000:]}", flush=True)
    if not WINDOWS:
        return
    r = subprocess.run([EXE, "--desinstalar", "--silencio"], capture_output=True, timeout=600)
    print(f"--- {EXE} --desinstalar: {r.returncode}\n" + (r.stdout + r.stderr).decode("utf-8", "replace"), flush=True)


def correr(*orden):
    print("  $ " + " ".join(orden), flush=True)
    codigo = subprocess.run(orden, timeout=600).returncode
    if codigo and os.path.basename(orden[0]) in ("unins000.exe", "desinstalar.sh") and os.path.isfile(EXE):
        por_que_no()
    comprobar(codigo == 0, f"termino con {codigo}")


def poner(ruta):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w") as f:
        f.write("de mentira")


def contesta():
    try:
        with open(os.path.join(DATOS, "app.lock"), encoding="utf-8") as f:
            info = json.load(f)
        pedido = urllib.request.Request(f"http://127.0.0.1:{info['puerto']}/api/ping", headers={"X-Token": info["token"]})
        return urllib.request.urlopen(pedido, timeout=3).status == 200
    except (OSError, ValueError, KeyError):
        return False


def instalar(paquete):
    if WINDOWS:
        correr(os.path.join(SALIDA, "BlockDeck-instalar.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/TASKS=escritorio")
    else:
        correr(os.path.join(paquete, "BlockDeck", "instalar.sh"))
    comprobar(os.path.isfile(EXE), "el programa esta en su sitio")
    correr(EXE.replace("BlockDeck.exe", "BlockHost.exe") if WINDOWS else os.path.join(PROGRAMA, "app", "BlockHost"), "--version")          # el nombre de antes tambien abre
    comprobar(all(map(os.path.isfile, ACCESOS)), "los accesos estan en el menu")


def abrir_y_cerrar():
    if WINDOWS:
        p = subprocess.Popen([EXE])
        try:
            comprobar(esperar(contesta), "BlockDeck abre y contesta")
        finally:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        comprobar(esperar(lambda: not contesta(), 30), "BlockDeck se cierra")
    else:
        correr(EXE, "--version")


def desinstalar(*mundos):
    if WINDOWS:
        correr(os.path.join(PROGRAMA, "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", *(["/MUNDOS=borrar"] if mundos else []))
    else:
        correr(os.path.join(PROGRAMA, "desinstalar.sh"), "--silencio", *mundos)
    # en Windows el desinstalador sigue desde una copia suya, y puede terminar un momento despues
    comprobar(esperar(lambda: not os.path.exists(PROGRAMA)), "no queda nada del programa")
    comprobar(not os.path.exists(DATOS), "no quedan sus datos")
    comprobar(not any(map(os.path.exists, ACCESOS)), "no quedan accesos en el menu")


def servicio_de_mentira():
    """En Linux el servidor es un servicio: uno con la marca de BlockDeck, que solo duerme."""
    texto = "[Unit]\nDescription=Servidor de Minecraft (BlockDeck)\n[Service]\nExecStart=/bin/sleep infinity\n[Install]\nWantedBy=multi-user.target\n"
    subprocess.run(["sudo", "tee", UNIDAD], input=texto, text=True, check=True, stdout=subprocess.DEVNULL)
    correr("sudo", "systemctl", "daemon-reload")
    correr("sudo", "systemctl", "enable", "--now", "minecraft")


def servicio(pregunta):
    return subprocess.run(["systemctl", pregunta, "minecraft"], capture_output=True, text=True).stdout.strip()


def main():
    if sys.argv[1:] != ["--en-esta-pc"]:
        sys.exit(__doc__)
    hay = [r for r in (*DE_BLOCKHOST, *([] if WINDOWS else [UNIDAD])) if os.path.exists(r)]
    if hay:
        sys.exit("Esta PC ya tiene BlockDeck, y la prueba lo borraria:\n" + "\n".join(hay))
    with tempfile.TemporaryDirectory() as paquete:
        if not WINDOWS:
            with tarfile.open(glob.glob(os.path.join(SALIDA, "BlockDeck-linux-*.tar.gz"))[0]) as tar:
                tar.extractall(paquete, filter="data")
            servicio_de_mentira()
        for ruta in (MUNDO, RESPALDO):
            poner(ruta)

        print("\nInstalar, abrir y desinstalar conservando los mundos")
        instalar(paquete)
        abrir_y_cerrar()
        desinstalar()
        comprobar(os.path.isfile(MUNDO) and os.path.isfile(RESPALDO), "los mundos y respaldos siguen ahi")
        if not WINDOWS:
            comprobar(servicio("is-active") == "inactive" and servicio("is-enabled") == "disabled", "el servidor esta apagado y no se prende solo")

        print("\nInstalar otra vez encima de esos mundos, y desinstalar sin conservarlos")
        instalar(paquete)
        instalar(paquete)          # y encima de si mismo, como quien baja el instalador nuevo
        desinstalar("--mundos", "borrar")
        comprobar(not os.path.exists(MUNDO) and not os.path.exists(RESPALDO), "los mundos y respaldos se borraron")
        comprobar(WINDOWS or not os.path.exists(UNIDAD), "no queda el servicio")
    print("\nTodo bien.")


if __name__ == "__main__":
    main()
