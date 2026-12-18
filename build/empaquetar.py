"""Compila BlockHost.exe y arma la descarga para Windows.

    python build/empaquetar.py

Resultado en build/salida/:
  BlockHost/                     la carpeta lista para usar (app/BlockHost.exe, app/web, minipc/...)
  BlockHost-windows.zip          lo que se sube a GitHub Releases
  BlockHost-windows.zip.sha256   su huella (la app la revisa antes de actualizarse)
Necesita: pip install pyinstaller paramiko psutil pywebview spake2
"""
import hashlib, importlib.util, os, re, shutil, subprocess, sys, zipfile

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
B = os.path.join(RAIZ, "build")
SALIDA = os.path.join(B, "salida")
CARPETA = os.path.join(SALIDA, "BlockHost")


def version():
    texto = open(os.path.join(RAIZ, "app", "servidor.py"), encoding="utf-8").read()
    return re.search(r'^VERSION = "([\d.]+)"', texto, re.M).group(1)


NECESITA = ("PyInstaller", "paramiko", "psutil", "webview", "spake2")


def faltan():
    """Librerias que no estan instaladas (sin ellas el exe sale roto sin avisar)."""
    return [m for m in NECESITA if importlib.util.find_spec(m) is None]


def main():
    falta = faltan()
    if falta:
        sys.exit("Falta instalar: " + " ".join(falta) + "\n(pip install pyinstaller paramiko psutil pywebview spake2)")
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
    for f in ("icono.ico", "proyecto.json"):
        shutil.copy2(os.path.join(RAIZ, "app", f), app)
    shutil.copytree(os.path.join(RAIZ, "minipc"), os.path.join(CARPETA, "minipc"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "pruebas"))
    for f in ("LEEME.txt", "LICENSE"):
        shutil.copy2(os.path.join(RAIZ, f), CARPETA)
    zipf = os.path.join(SALIDA, "BlockHost-windows.zip")
    with zipfile.ZipFile(zipf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for base, _, archivos in os.walk(CARPETA):
            for a in archivos:
                ruta = os.path.join(base, a)
                z.write(ruta, os.path.relpath(ruta, SALIDA))
    huella = hashlib.sha256(open(zipf, "rb").read()).hexdigest()
    with open(zipf + ".sha256", "w") as f:
        f.write(f"{huella}  BlockHost-windows.zip\n")
    print(f"Listo: {zipf} ({os.path.getsize(zipf) / 1e6:.1f} MB)\nsha256 {huella}")


if __name__ == "__main__":
    main()
