#!/usr/bin/env python3
"""
BlockHost - instala un mod de Fabric desde Modrinth (con sus dependencias obligatorias)
para la version del servidor. Verifica la firma SHA-512 de cada archivo.
Uso: python3 instalar_mod.py ledger [--revisar] [--copia mods-respaldo-AAAAMMDD-HHMMSS]
Antes de instalar guarda una copia de la carpeta mods (con el nombre de --copia, para que BlockHost sepa cual es
aunque se corte a mitad).
No reinicia el servidor: eso lo hace la app (o: sudo systemctl restart minecraft).
"""
import hashlib, json, os, re, shutil, sys, urllib.parse, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import internet  # noqa: E402
from datetime import datetime, timedelta

HOME = os.path.expanduser("~")
MODS = os.path.join(HOME, "minecraft-server", "mods")
API = "https://api.modrinth.com/v2"


def detectar_version(srv):
    """Version de Minecraft del servidor: la que guardo el instalador o la que dice server.jar."""
    try:
        with open(os.path.join(srv, ".novamc-version")) as f:
            v = f.read().strip()
            if re.fullmatch(r"\d{1,3}\.\d+(\.\d+)?", v):
                return v
    except OSError:
        pass
    for jar in ("server.jar", "minecraft_server.jar"):
        try:
            with zipfile.ZipFile(os.path.join(srv, jar)) as z:
                v = json.loads(z.read("version.json")).get("id", "")
                if re.fullmatch(r"\d{1,3}\.\d+(\.\d+)?", v):
                    return v
        except Exception:
            pass
    return "1.21.11"


VERSION_MC = detectar_version(os.path.join(HOME, "minecraft-server"))


def get(url):
    try:
        return internet.leer(url, timeout=30)
    except Exception as e:
        raise SystemExit(internet.motivo(e, "Ese mod ya no está en Modrinth. Elige otro."))


def mods_instalados():
    """id de mod (fabric.mod.json) -> archivo"""
    res = {}
    os.makedirs(MODS, exist_ok=True)
    for f in os.listdir(MODS):
        if f.endswith(".jar"):
            try:
                with zipfile.ZipFile(os.path.join(MODS, f)) as z:
                    res[json.loads(z.read("fabric.mod.json")).get("id")] = f
            except Exception:
                pass
    return res


def version_para(proyecto):
    q = urllib.parse.urlencode({"loaders": '["fabric"]', "game_versions": f'["{VERSION_MC}"]'})
    versiones = json.loads(get(f"{API}/project/{proyecto}/version?{q}"))
    estables = [v for v in versiones if v.get("version_type") == "release"] or versiones
    if not estables:
        raise SystemExit(f"{proyecto} no tiene versión para Minecraft {VERSION_MC} con Fabric. Elige otro.")
    return estables[0]


def revisar_requisitos(proyecto, datos):
    """No instala un mod que pide un Fabric Loader o un Java mas nuevo que el del servidor."""
    import io
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from mundos_mods import version_loader, cumple
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            dep = json.loads(z.read("fabric.mod.json").decode("utf-8", "replace"), strict=False).get("depends") or {}
    except Exception:
        return
    actual = version_loader()
    regla = dep.get("fabricloader")
    if actual and regla and not cumple(actual, regla):
        raise SystemExit(f"FALTA_LOADER|{proyecto} necesita Fabric Loader {regla} y tu servidor tiene {actual}. "
                         "No se instaló nada. Actualiza Fabric Loader en Contenido y prueba otra vez.")
    java = dep.get("java")
    if java:
        try:
            import subprocess
            v = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
            m = re.search(r'version "(\d+)', v)
            if m and not cumple(m.group(1), java):
                raise SystemExit(f"{proyecto} necesita Java {java} y el servidor tiene Java {m.group(1)}. No se instaló nada.")
        except OSError:
            pass


def instalar(proyecto, hechos):
    if proyecto in hechos:
        return
    hechos.add(proyecto)
    v = version_para(proyecto)
    for dep in v.get("dependencies", []):
        if dep.get("dependency_type") == "required" and dep.get("project_id"):
            slug = json.loads(get(f"{API}/project/{dep['project_id']}")).get("slug")
            instalar(slug, hechos)
    archivo = next((f for f in v["files"] if f.get("primary")), v["files"][0])
    if not re.fullmatch(r"[\w.+\-]+\.jar", archivo["filename"]):
        raise SystemExit("Ese mod tiene un archivo con nombre raro y no se instaló: " + archivo["filename"])
    instalados = mods_instalados()
    if REVISAR:
        if proyecto not in instalados:
            revisar_requisitos(proyecto, get(archivo["url"]))
            print(f"OK {proyecto} {v['version_number']}")
        return
    if proyecto in instalados:
        print(f"= {proyecto} ya está instalado ({instalados[proyecto]})")
        return
    datos = get(archivo["url"])
    if hashlib.sha512(datos).hexdigest() != archivo["hashes"]["sha512"]:
        raise SystemExit(f"La firma de {archivo['filename']} no coincide. No se instaló. Prueba otra vez.")
    revisar_requisitos(proyecto, datos)
    destino = os.path.join(MODS, archivo["filename"])
    with open(destino + ".part", "wb") as f:
        f.write(datos)
    os.replace(destino + ".part", destino)
    print(f"+ instalado {proyecto} {v['version_number']} ({archivo['filename']}, {len(datos) // 1024} KB)")


REVISAR = "--revisar" in sys.argv


def copiar_mods(nombre=None):
    """La copia solo existe con su nombre cuando esta entera: media copia seria perder mods al deshacer."""
    srv = os.path.dirname(MODS)
    if nombre is None:
        cuando = datetime.now()
        while os.path.exists(os.path.join(srv, f"mods-respaldo-{cuando:%Y%m%d-%H%M%S}")):
            cuando += timedelta(seconds=1)
        nombre = f"mods-respaldo-{cuando:%Y%m%d-%H%M%S}"
    os.makedirs(MODS, exist_ok=True)
    copia = os.path.join(srv, nombre)
    shutil.rmtree(copia + ".copiando", ignore_errors=True)
    shutil.copytree(MODS, copia + ".copiando")
    os.rename(copia + ".copiando", copia)
    return copia


def main():
    nombre = None
    if "--copia" in sys.argv[:-1]:
        i = sys.argv.index("--copia")
        nombre = sys.argv[i + 1]
        del sys.argv[i:i + 2]
        if not re.fullmatch(r"mods-respaldo-\d{8}-\d{6}", nombre):
            raise SystemExit("Uso: instalar_mod.py <proyecto-modrinth> [--revisar] [--copia mods-respaldo-AAAAMMDD-HHMMSS]")
    if "--revisar" in sys.argv:
        sys.argv.remove("--revisar")
    if len(sys.argv) < 2 or not re.fullmatch(r"[a-z0-9\-]{2,40}", sys.argv[1]):
        raise SystemExit("Uso: instalar_mod.py <proyecto-modrinth> [--revisar] [--copia mods-respaldo-AAAAMMDD-HHMMSS]")
    if REVISAR:     # solo comprobar que se puede instalar (no cambia nada)
        instalar(sys.argv[1], set())
        print("Se puede instalar.")
        return
    print(f"Copia de la carpeta mods en {copiar_mods(nombre)}")
    instalar(sys.argv[1], set())
    print("Listo. Reinicia el servidor para activarlo.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    main()
