"""Firma una version ya publicada, para que BlockDeck la acepte. Se corre en la PC de quien publica, nunca en GitHub.

    python build/firmar.py --crear-llaves     una sola vez: crea las dos llaves en ~/.blockhost-llaves
    python build/firmar.py v1.4.0             baja los paquetes del Release, revisa sus huellas, los firma y sube la firma
    python build/firmar.py v1.4.0 --carpeta X firma los paquetes de una carpeta y deja ahi la firma, sin subir nada

Hasta que se firma, las copias instaladas no ofrecen la version nueva. Guarda una copia de ~/.blockhost-llaves en una
memoria USB: sin esas llaves no se puede publicar ninguna actualizacion mas.
"""
import argparse
import base64
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path[:0] = [os.path.join(RAIZ, "app"), os.path.join(RAIZ, "minipc")]
import firma  # noqa: E402
import internet  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

CARPETA_LLAVES = os.path.join(os.path.expanduser("~"), ".blockhost-llaves")
REPO = "wL-web1/BlockHost"
PAQUETES = ("BlockDeck-windows.zip", "BlockDeck-linux-x86_64.tar.gz", "BlockDeck-linux-arm64.tar.gz")
# las copias instaladas hasta la 1.6 se llaman BlockHost: buscan esos nombres, y su firma dice ese proyecto
FIRMAS = {firma.ARCHIVO: (firma.PROYECTO, PAQUETES),
          "BlockHost-firmas.json": ("BlockHost", tuple(n.replace("BlockDeck", "BlockHost") for n in PAQUETES))}


def publica(llave):
    return llave.public_key().public_bytes_raw().hex()


def crear_llaves(carpeta):
    """Dos llaves nuevas. Nunca pisa las que haya. Devuelve las publicas."""
    os.makedirs(carpeta, mode=0o700, exist_ok=True)
    if glob.glob(os.path.join(glob.escape(carpeta), "firma-*.llave")):
        sys.exit(f"Ya hay llaves en {carpeta}. No se tocaron.")
    if os.name == "nt":              # solo esta persona puede leer la carpeta
        subprocess.run(["icacls", carpeta, "/inheritance:r", "/grant:r", f"{os.environ['USERNAME']}:(OI)(CI)F"], check=True, capture_output=True)
    publicas = []
    for n in (1, 2):
        llave = Ed25519PrivateKey.generate()
        with open(os.open(os.path.join(carpeta, f"firma-{n}.llave"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(llave.private_bytes_raw().hex() + "\n")
        publicas.append(publica(llave))
    return publicas


def leer_llave(carpeta):
    for ruta in sorted(glob.glob(os.path.join(glob.escape(carpeta), "firma-*.llave"))):
        with open(ruta) as f:
            llave = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))
        if publica(llave) in firma.LLAVES:
            return llave
    sys.exit(f"No hay en {carpeta} una llave que la app reconozca (app/firma.py, LLAVES).")


def _huellas(carpeta, paquetes):
    huellas = {}
    for nombre in paquetes:
        ruta = os.path.join(carpeta, nombre)
        if not os.path.isfile(ruta):
            sys.exit(f"Falta {nombre}: la version tiene que traer los {len(paquetes)} paquetes.")
        with open(ruta, "rb") as f:
            huellas[nombre] = hashlib.sha256(f.read()).hexdigest()
        with open(ruta + ".sha256", encoding="ascii") as f:
            if f.read().split()[0].lower() != huellas[nombre]:
                sys.exit(f"{nombre} no coincide con su .sha256. No se firmo nada.")
    return huellas


def firmar_carpeta(carpeta, version, llave):
    """Escribe las dos firmas (FIRMAS) con las huellas de los paquetes de `carpeta`. Devuelve sus rutas."""
    huellas = {archivo: _huellas(carpeta, paquetes) for archivo, (_, paquetes) in FIRMAS.items()}          # todas antes de firmar nada
    rutas = []
    for archivo, (proyecto, _) in FIRMAS.items():
        texto = firma.mensaje(version, huellas[archivo], proyecto)
        datos = json.dumps({"mensaje": texto, "firma": base64.b64encode(llave.sign(texto.encode("utf-8"))).decode("ascii")}, indent=1)
        firma.comprobar(datos.encode("utf-8"), version, proyecto)
        rutas.append(os.path.join(carpeta, archivo))
        with open(rutas[-1], "w", encoding="utf-8") as f:
            f.write(datos)
    return rutas


def _token():
    """El permiso de GitHub que ya usa git en esta PC."""
    r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, timeout=60)
    clave = re.search(r"^password=(.+)$", r.stdout, re.M)
    if not clave:
        sys.exit("Git no tiene guardado el permiso de GitHub en esta PC. Haz un git push y prueba otra vez.")
    return clave.group(1)


class _SinPermisoAfuera(urllib.request.HTTPRedirectHandler):
    """Un archivo del Release redirige a otro dominio: el permiso de GitHub no viaja con la redireccion."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        nueva = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nueva is not None and urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname:
            for k in [k for k in nueva.headers if k.lower() == "authorization"]:
                del nueva.headers[k]
            nueva.unredirected_hdrs.pop("Authorization", None)
        return nueva


_ABRIR = urllib.request.build_opener(_SinPermisoAfuera)


def _pedir(url, token, datos=None, tipo="application/json"):
    cab = {"Authorization": f"Bearer {token}", "User-Agent": "BlockDeck", "Accept": "application/vnd.github+json"}
    if datos is not None:
        cab["Content-Type"] = tipo
    with _ABRIR.open(urllib.request.Request(url, data=datos, headers=cab), timeout=300) as r:
        cuerpo = r.read()
    return json.loads(cuerpo or b"{}")


def firmar_release(etiqueta, llave):
    token = _token()
    rel = _pedir(f"https://api.github.com/repos/{REPO}/releases/tags/{etiqueta}", token)
    ya = {a["name"] for a in rel["assets"]}
    if set(FIRMAS) <= ya:
        sys.exit(f"{etiqueta} ya esta firmada.")
    todos = [n for _, paquetes in FIRMAS.values() for n in paquetes]
    with tempfile.TemporaryDirectory() as tmp:
        for a in rel["assets"]:
            if a["name"].removesuffix(".sha256") in todos:
                print("Bajando", a["name"], flush=True)
                with open(os.path.join(tmp, a["name"]), "wb") as f:
                    f.writelines(internet.por_partes(a["browser_download_url"]))          # publico: va sin el permiso
        for ruta in firmar_carpeta(tmp, etiqueta.lstrip("v"), llave):
            if os.path.basename(ruta) not in ya:          # si se corto a la mitad, solo la que falta
                with open(ruta, "rb") as f:
                    _pedir(rel["upload_url"].split("{")[0] + "?name=" + os.path.basename(ruta), token, f.read())
    print(f"Listo: {etiqueta} esta firmada y las copias instaladas ya la pueden bajar.")


def main():
    p = argparse.ArgumentParser(description="Firma una version de BlockDeck.")
    p.add_argument("etiqueta", nargs="?")
    p.add_argument("--crear-llaves", action="store_true")
    p.add_argument("--carpeta")
    a = p.parse_args()
    if a.crear_llaves:
        print("Copia estas dos lineas en LLAVES de app/firma.py:\n" + "\n".join(f'    "{x}",' for x in crear_llaves(CARPETA_LLAVES)))
        return
    if not re.fullmatch(r"v\d+\.\d+\.\d+", a.etiqueta or ""):
        p.error("falta la version, por ejemplo v1.4.0")
    llave = leer_llave(CARPETA_LLAVES)
    if a.carpeta:
        print("\n".join(firmar_carpeta(a.carpeta, a.etiqueta.lstrip("v"), llave)))
    else:
        firmar_release(a.etiqueta, llave)


if __name__ == "__main__":
    main()
