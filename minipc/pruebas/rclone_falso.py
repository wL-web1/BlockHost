"""Un rclone de mentira para las pruebas: la "nube" es la carpeta BLOCKHOST_FALSA_NUBE. Apunta como lo llamaron en llamadas.jsonl.

Si existe `falla.txt` en esa carpeta, sale con ese error. Con candado, lo que guarda no se puede leer sin la misma contrasena.
"""
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone

NUBE = os.environ["BLOCKHOST_FALSA_NUBE"]
CLAVE = os.environ.get("RCLONE_CONFIG_CANDADO_PASSWORD", "") and hashlib.sha256(os.environ["RCLONE_CONFIG_CANDADO_PASSWORD"].encode()).digest()


def ruta(r):
    if r.startswith("candado:"):
        r = os.environ["RCLONE_CONFIG_CANDADO_REMOTE"] + "/" + r[8:]
    elif not r.startswith("bh:"):
        return r, False
    r = r[3:]
    return r if os.path.isabs(r) else os.path.join(NUBE, r), bool(CLAVE)


def cifrar(datos):
    return bytes(b ^ CLAVE[i % len(CLAVE)] for i, b in enumerate(datos))


def leer(r):
    r, con = ruta(r)
    with open(r, "rb") as f:
        datos = f.read()
    if not con:
        return datos
    if not cifrar(datos).startswith(b"OK"):
        sys.exit("failed to authenticate decrypted block - bad password?")
    return cifrar(datos)[2:]


def escribir(r, datos):
    r, con = ruta(r)
    os.makedirs(os.path.dirname(r), exist_ok=True)
    with open(r, "wb") as f:
        f.write(cifrar(b"OK" + datos) if con else datos)


def main():
    a = sys.argv[1:]
    orden = next(i for i, x in enumerate(a) if x in ("obscure", "lsjson", "about", "copyto", "deletefile", "rcat", "cat"))
    que, resto = a[orden], [x for x in a[orden + 1:] if x == "-" or not x.startswith("--")]
    with open(os.path.join(NUBE, "llamadas.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(a) + "\n")
    falla = os.path.join(NUBE, "falla.txt")
    if que != "obscure" and os.path.exists(falla):
        with open(falla, encoding="utf-8") as f:
            sys.exit(f.read())
    if que == "obscure":
        return print("tapada-" + sys.stdin.read()[::-1])
    if que == "about":
        return print('{"free": 5000000000}')
    if que == "lsjson":
        r, con = ruta(resto[0])
        if not os.path.isdir(r):
            sys.exit("directory not found")
        res = []
        for n in sorted(os.listdir(r)):
            if os.path.isfile(os.path.join(r, n)):
                st = os.stat(os.path.join(r, n))
                res.append({"Name": n, "Size": st.st_size - (2 if con else 0), "ModTime": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()})
        return print(json.dumps(res))
    if que == "copyto":
        escribir(resto[1], leer(resto[0]))
        return shutil.copystat(ruta(resto[0])[0], ruta(resto[1])[0])
    if que == "rcat":
        return escribir(resto[0], sys.stdin.buffer.read())
    if que == "cat":
        return sys.stdout.buffer.write(leer(resto[-1]))
    if que == "deletefile":
        os.remove(ruta(resto[0])[0])


if __name__ == "__main__":
    main()
