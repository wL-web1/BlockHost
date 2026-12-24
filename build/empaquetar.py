"""Compila BlockDeck y arma la descarga para el sistema donde corre (Windows o Linux).

    python build/empaquetar.py
    python build/empaquetar.py --instalador     despues, en Windows: BlockDeck-instalar.exe (necesita Inno Setup 6)

Resultado en build/salida/:
  BlockDeck/                     la carpeta lista para usar (app/BlockDeck[.exe], app/web, minipc/...)
  BlockDeck-windows.zip          en Windows; en Linux BlockDeck-linux-<x86_64|arm64>.tar.gz
  BlockHost-...                  lo mismo con el nombre de antes, para que se actualicen las copias que ya estaban instaladas
  <paquete>.sha256               su huella (la app la revisa antes de actualizarse)
Necesita: pip install --require-hashes -r build/piezas.txt
"""
import hashlib, importlib.util, os, platform, re, shutil, subprocess, sys, tarfile, zipfile

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
B = os.path.join(RAIZ, "build")
SALIDA = os.path.join(B, "salida")
CARPETA = os.path.join(SALIDA, "BlockDeck")
DE_ANTES = "BlockHost"          # las copias instaladas hasta la 1.6 se llaman asi y buscan esos nombres para actualizarse


def version():
    with open(os.path.join(RAIZ, "app", "nucleo.py"), encoding="utf-8") as f:
        texto = f.read()
    return re.search(r'^VERSION = "([\d.]+)"', texto, re.M).group(1)


INSTALADOR = "BlockDeck-instalar.exe"
SCRIPTS_LINUX = ("instalar.sh", "desinstalar.sh")
NECESITA = ("PyInstaller", "paramiko", "psutil", "webview", "spake2", "cryptography")


def revisar_etiqueta(etiqueta):
    """None si la etiqueta (vX.Y.Z) es la VERSION de nucleo.py; si no, el error. Una etiqueta mas nueva que
    VERSION haria que todos los agentes se actualicen una y otra vez."""
    etiqueta = (etiqueta or "").rsplit("/", 1)[-1]
    v = version()
    if not etiqueta.startswith("v") or etiqueta[1:] != v:
        return f"La etiqueta {etiqueta or '(vacia)'} no coincide con VERSION = \"{v}\" de app/nucleo.py"
    return None


def nombre_paquete(sistema, maquina):
    """Nombre del archivo de descarga para un sistema y tipo de PC."""
    sistema, maquina = sistema.lower(), maquina.lower()
    if sistema == "windows":
        return "BlockDeck-windows.zip"
    if sistema == "linux" and maquina in ("x86_64", "amd64"):
        return "BlockDeck-linux-x86_64.tar.gz"
    if sistema == "linux" and maquina in ("aarch64", "arm64"):
        return "BlockDeck-linux-arm64.tar.gz"
    raise ValueError("Esta PC no es compatible todavía.")


def armar_tar(carpeta, destino, raiz="BlockDeck"):
    """tar.gz con `raiz` como carpeta de adentro (BlockDeck/...), carpetas y programas con modo 755."""
    def filtro(info):
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        ejecutable = info.isdir() or info.mode & 0o100 or info.name.endswith(("/app/BlockDeck", "instalar.sh"))
        info.mode = 0o755 if ejecutable else 0o644
        return info
    with tarfile.open(destino, "w:gz", compresslevel=9) as tar:
        tar.add(carpeta, arcname=raiz, filter=filtro)


def escribir_sha256(ruta):
    """Escribe <ruta>.sha256 con '<hex>  <nombre>' y devuelve la huella."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    huella = h.hexdigest()
    with open(ruta + ".sha256", "w", encoding="ascii", newline="\n") as f:   # LF tambien en Windows: sha256sum -c
        f.write(f"{huella}  {os.path.basename(ruta)}\n")
    return huella


def armar_zip(carpeta, destino):
    base = os.path.dirname(os.path.normpath(carpeta))
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dir_, _, archivos in os.walk(carpeta):
            for a in archivos:
                ruta = os.path.join(dir_, a)
                z.write(ruta, os.path.relpath(ruta, base))


def poner_nombre_de_antes(app):
    """app/BlockHost[.exe] al lado del nuevo: lo abren los accesos directos, los servicios y el actualizador de quien ya lo tenia."""
    if os.path.isfile(os.path.join(app, "BlockDeck.exe")):
        shutil.copy2(os.path.join(app, "BlockDeck.exe"), os.path.join(app, DE_ANTES + ".exe"))
    else:
        os.symlink("BlockDeck", os.path.join(app, DE_ANTES))


def armar_paquetes(carpeta, paquete):
    """El paquete con su nombre y con el de antes, cada uno con su huella. -> la ruta del nuevo."""
    destino, antes = (os.path.join(SALIDA, n) for n in (paquete, paquete.replace("BlockDeck", DE_ANTES)))
    if paquete.endswith(".zip"):
        armar_zip(carpeta, destino)
        shutil.copy2(destino, antes)
    else:
        armar_tar(carpeta, destino)
        armar_tar(carpeta, antes, DE_ANTES)          # las ordenes de antes entran a ./BlockHost/
    escribir_sha256(antes)
    return destino


def buscar_iscc():
    """El compilador de Inno Setup, o None."""
    fijos = [os.path.join(os.environ.get(v) or "", "Inno Setup 6", "ISCC.exe") for v in ("ProgramFiles(x86)", "ProgramFiles")]
    return shutil.which("ISCC") or next((r for r in fijos if os.path.isfile(r)), None)


def armar_instalador():
    """El instalador de Windows, con la misma carpeta que va en el zip."""
    iscc = buscar_iscc()
    if not iscc or not os.path.isdir(CARPETA):
        sys.exit("Primero arma el paquete (python build/empaquetar.py)." if iscc else "Falta Inno Setup 6: https://jrsoftware.org/isdl.php")
    subprocess.run([iscc, "/Qp", f"/DVersion={version()}", os.path.join(B, "instalador.iss")], check=True)
    destino = os.path.join(SALIDA, INSTALADOR)
    print(f"Listo: {destino} ({os.path.getsize(destino) / 1e6:.1f} MB)\nsha256 {escribir_sha256(destino)}")


def copiar_scripts_linux(destino):
    for nombre in SCRIPTS_LINUX:
        shutil.copy2(os.path.join(B, nombre), destino)
        os.chmod(os.path.join(destino, nombre), 0o755)


def faltan():
    """Librerias que no estan instaladas (sin ellas el exe sale roto sin avisar)."""
    return [m for m in NECESITA if importlib.util.find_spec(m) is None]


def copiar_web(app):
    """La interfaz entera, con las licencias de las fuentes y de los iconos (fuentes/LICENCIA-*.txt, LICENCIA-iconos.txt)."""
    shutil.copytree(os.path.join(RAIZ, "app", "web"), os.path.join(app, "web"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--revisar-etiqueta":
        error = revisar_etiqueta(sys.argv[2] if len(sys.argv) > 2 else "")
        if error:
            sys.exit(error)
        print(f"Etiqueta correcta: {version()}")
        return
    if sys.argv[1:] == ["--instalador"]:
        return armar_instalador()
    falta = faltan()
    if falta:
        sys.exit("Falta instalar: " + " ".join(falta) + "\n(pip install --require-hashes -r build/piezas.txt)")
    try:
        paquete = nombre_paquete(platform.system(), platform.machine())
    except ValueError as e:
        sys.exit(str(e))
    v = version()
    print(f"BlockDeck {v}")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--distpath", os.path.join(B, "dist"), "--workpath", os.path.join(B, "work"),
                    os.path.join(B, "BlockDeck.spec")], check=True)
    shutil.rmtree(SALIDA, ignore_errors=True)
    app = os.path.join(CARPETA, "app")
    shutil.copytree(os.path.join(B, "dist", "BlockDeck"), app)
    poner_nombre_de_antes(app)
    copiar_web(app)
    for f in ("icono.ico", "icono.png"):
        if os.path.exists(os.path.join(RAIZ, "app", f)):
            shutil.copy2(os.path.join(RAIZ, "app", f), app)
    shutil.copytree(os.path.join(RAIZ, "minipc"), os.path.join(CARPETA, "minipc"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "pruebas"))
    for f in ("LEEME.txt", "LICENSE"):
        shutil.copy2(os.path.join(RAIZ, f), CARPETA)
    if paquete.endswith(".tar.gz"):
        copiar_scripts_linux(CARPETA)
    destino = armar_paquetes(CARPETA, paquete)
    huella = escribir_sha256(destino)
    print(f"Listo: {destino} ({os.path.getsize(destino) / 1e6:.1f} MB)\nsha256 {huella}")


if __name__ == "__main__":
    main()
