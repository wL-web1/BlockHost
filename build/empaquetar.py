"""Compila BlockHost y arma la descarga para el sistema donde corre (Windows o Linux).

    python build/empaquetar.py

Resultado en build/salida/:
  BlockHost/                     la carpeta lista para usar (app/BlockHost[.exe], app/web, minipc/...)
  BlockHost-windows.zip          en Windows; en Linux BlockHost-linux-<x86_64|arm64>.tar.gz
  <paquete>.sha256               su huella (la app la revisa antes de actualizarse)
Necesita: pip install pyinstaller paramiko psutil pywebview spake2 cryptography
"""
import hashlib, importlib.util, os, platform, re, shutil, subprocess, sys, tarfile, zipfile

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
B = os.path.join(RAIZ, "build")
SALIDA = os.path.join(B, "salida")
CARPETA = os.path.join(SALIDA, "BlockHost")


def version():
    with open(os.path.join(RAIZ, "app", "servidor.py"), encoding="utf-8") as f:
        texto = f.read()
    return re.search(r'^VERSION = "([\d.]+)"', texto, re.M).group(1)


NECESITA = ("PyInstaller", "paramiko", "psutil", "webview", "spake2", "cryptography")


def revisar_etiqueta(etiqueta):
    """None si la etiqueta (vX.Y.Z) es la VERSION de servidor.py; si no, el error. Una etiqueta mas nueva que
    VERSION haria que todos los agentes se actualicen una y otra vez."""
    etiqueta = (etiqueta or "").rsplit("/", 1)[-1]
    v = version()
    if not etiqueta.startswith("v") or etiqueta[1:] != v:
        return f"La etiqueta {etiqueta or '(vacia)'} no coincide con VERSION = \"{v}\" de app/servidor.py"
    return None


def nombre_paquete(sistema, maquina):
    """Nombre del archivo de descarga para un sistema y tipo de PC."""
    sistema, maquina = sistema.lower(), maquina.lower()
    if sistema == "windows":
        return "BlockHost-windows.zip"
    if sistema == "linux" and maquina in ("x86_64", "amd64"):
        return "BlockHost-linux-x86_64.tar.gz"
    if sistema == "linux" and maquina in ("aarch64", "arm64"):
        return "BlockHost-linux-arm64.tar.gz"
    raise ValueError("Esta PC no es compatible todavía.")


def armar_tar(carpeta, destino):
    """tar.gz con la carpeta como raiz (BlockHost/...), carpetas y programas con modo 755."""
    def filtro(info):
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        ejecutable = info.isdir() or info.mode & 0o100 or info.name.endswith("/app/BlockHost")
        info.mode = 0o755 if ejecutable else 0o644
        return info
    with tarfile.open(destino, "w:gz", compresslevel=9) as tar:
        tar.add(carpeta, arcname=os.path.basename(os.path.normpath(carpeta)), filter=filtro)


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


def faltan():
    """Librerias que no estan instaladas (sin ellas el exe sale roto sin avisar)."""
    return [m for m in NECESITA if importlib.util.find_spec(m) is None]


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--revisar-etiqueta":
        error = revisar_etiqueta(sys.argv[2] if len(sys.argv) > 2 else "")
        if error:
            sys.exit(error)
        print(f"Etiqueta correcta: {version()}")
        return
    falta = faltan()
    if falta:
        sys.exit("Falta instalar: " + " ".join(falta) + "\n(pip install pyinstaller paramiko psutil pywebview spake2 cryptography)")
    try:
        paquete = nombre_paquete(platform.system(), platform.machine())
    except ValueError as e:
        sys.exit(str(e))
    v = version()
    print(f"BlockHost {v}")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--distpath", os.path.join(B, "dist"), "--workpath", os.path.join(B, "work"),
                    os.path.join(B, "BlockHost.spec")], check=True)
    shutil.rmtree(SALIDA, ignore_errors=True)
    app = os.path.join(CARPETA, "app")
    shutil.copytree(os.path.join(B, "dist", "BlockHost"), app)
    no_py = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(os.path.join(RAIZ, "app", "web"), os.path.join(app, "web"), ignore=no_py)
    for f in ("icono.ico", "icono.png", "proyecto.json"):
        if os.path.exists(os.path.join(RAIZ, "app", f)):
            shutil.copy2(os.path.join(RAIZ, "app", f), app)
    shutil.copytree(os.path.join(RAIZ, "minipc"), os.path.join(CARPETA, "minipc"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "pruebas"))
    for f in ("LEEME.txt", "LICENSE"):
        shutil.copy2(os.path.join(RAIZ, f), CARPETA)
    destino = os.path.join(SALIDA, paquete)
    (armar_zip if paquete.endswith(".zip") else armar_tar)(CARPETA, destino)
    huella = escribir_sha256(destino)
    print(f"Listo: {destino} ({os.path.getsize(destino) / 1e6:.1f} MB)\nsha256 {huella}")


if __name__ == "__main__":
    main()
