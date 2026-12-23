#!/usr/bin/env python3
"""
BlockHost - instala un mod o un plugin de Modrinth (con lo que necesite), o pone al dia los que ya hay,
para el tipo y la version del servidor. Verifica la firma SHA-512 de cada archivo.
Uso: python3 instalar_mod.py ledger [--revisar] [--copia mods-respaldo-AAAAMMDD-HHMMSS]
     python3 instalar_mod.py --actualizar [ARCHIVO.jar ...] [--copia mods-respaldo-AAAAMMDD-HHMMSS]
Primero baja todo a una carpeta aparte. Antes de tocar la de los mods guarda una copia (con el nombre de --copia,
para que BlockHost sepa cual es aunque se corte a mitad).
No reinicia el servidor: eso lo hace la app (o: sudo systemctl restart minecraft).
"""
import json, os, re, sys, tempfile, urllib.error, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import enlaces  # noqa: E402
import extras  # noqa: E402
import internet  # noqa: E402
import java_propio  # noqa: E402
import perfil  # noqa: E402
from datetime import datetime, timedelta

WINDOWS = os.name == "nt"
PERFIL = perfil.actual()
SRV = PERFIL.carpeta
TIPO = extras.tipo_servidor(SRV)
MODS = extras.carpetas(SRV, TIPO)[0]
USO = "Uso: instalar_mod.py <proyecto-modrinth> | --actualizar [archivo.jar ...] [--revisar] [--copia mods-respaldo-AAAAMMDD-HHMMSS]"
COPIA_OK = re.compile(r"mods-respaldo-\d{8}-\d{6}")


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


VERSION_MC = detectar_version(SRV)


def version_java():
    """El Java con el que corre el servidor; 0 si no se sabe. En Windows, el que dice su arranque.json."""
    java = "java"
    if WINDOWS:
        try:
            with open(os.path.join(PERFIL.datos, "arranque.json"), encoding="utf-8") as f:
                java = json.load(f)["java"]
        except (OSError, ValueError, KeyError, TypeError):
            return 0
    return java_propio.version_de(java)


def revisar_requisitos(proyecto, datos):
    """No instala un mod que pide un Fabric Loader o un Java mas nuevo que el del servidor."""
    import io
    if TIPO != "fabric":
        return
    try:
        from mundos_mods import version_loader, cumple
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            dep = json.loads(z.read("fabric.mod.json").decode("utf-8", "replace"), strict=False).get("depends") or {}
    except Exception:
        return
    actual = version_loader()
    regla = dep.get("fabricloader")
    if actual and regla and not cumple(actual, regla):
        raise SystemExit(f"FALTA_LOADER|{proyecto} necesita Fabric Loader {regla} y tu servidor tiene {actual}. "
                         "No se instaló nada. Actualiza Fabric Loader en Servidor y prueba otra vez.")
    java = dep.get("java")
    if java:
        n = version_java()
        if n and not cumple(str(n), java):
            raise SystemExit(f"{proyecto} necesita Java {java} y el servidor tiene Java {n}. No se instaló nada.")


def _titulo(proyecto):
    """El nombre que ve la persona; si no se puede preguntar, el que ya se tiene."""
    try:
        return str(extras.pedir(f"/project/{proyecto}").get("title") or proyecto)[:80]
    except (OSError, ValueError, AttributeError):
        return proyecto


def que_instalar(proyecto):
    """[version de Modrinth] en orden: primero lo que se necesita. Vacio si ya esta puesto."""
    puestos = extras.ya_puestos(MODS)
    ids = {(d or {}).get("id") for d in (extras.leer_jar(os.path.join(MODS, n), TIPO) for n in extras.jars(MODS))}
    if proyecto in ids:
        return []
    try:
        lista = extras.cadena(proyecto, TIPO, VERSION_MC, puestos)
    except LookupError as e:
        cual = _titulo(e.args[0])
        raise SystemExit(f"{cual} no tiene versión para Minecraft {VERSION_MC} con {extras.NOMBRES[TIPO]}. "
                         + ("Elige otro." if e.args[0] == proyecto else f"{_titulo(proyecto)} lo necesita, así que no se instaló nada."))
    for v in lista:
        for d in v.get("dependencies") or []:
            if d.get("dependency_type") == "incompatible" and d.get("project_id") in puestos:
                raise SystemExit(f"{_titulo(v['project_id'])} no funciona junto con {puestos[d['project_id']]}, que ya tienes. No se instaló nada.")
    return lista


def bajar(lista, carpeta):
    """Baja todo a `carpeta` y comprueba que sirva en este servidor."""
    for v in lista:
        nombre, kb = extras.bajar(v, carpeta)
        with open(os.path.join(carpeta, nombre), "rb") as f:
            revisar_requisitos(nombre, f.read())
        print(f"+ {nombre} ({kb} KB)", flush=True)


def poner(carpeta, viejos=()):
    """Pasa lo bajado a la carpeta del servidor y quita las versiones viejas."""
    enlaces.comprobar(MODS, SRV)
    os.makedirs(MODS, exist_ok=True)
    nuevos = extras.jars(carpeta)
    for n in nuevos:
        extras.copiar_archivo(os.path.join(carpeta, n), os.path.join(MODS, n))
    for n in set(viejos) - set(nuevos):
        os.remove(os.path.join(MODS, n))


def copiar_mods(nombre=None):
    if nombre is None:
        cuando = datetime.now()
        while os.path.exists(os.path.join(SRV, f"mods-respaldo-{cuando:%Y%m%d-%H%M%S}")):
            cuando += timedelta(seconds=1)
        nombre = f"mods-respaldo-{cuando:%Y%m%d-%H%M%S}"
    extras.guardar_copia(MODS, os.path.join(SRV, nombre))
    return nombre


def instalar(proyecto, copia=None, revisar=False):
    lista = que_instalar(proyecto)
    if not lista:
        print("Ya está instalado.")
        return
    with tempfile.TemporaryDirectory(prefix="bajando-", dir=perfil.actual().datos) as tmp:
        bajar(lista, tmp)
        if revisar:     # solo comprobar que se puede instalar (no cambia nada)
            print("Se puede instalar.")
            return
        print(f"Copia de antes: {copiar_mods(copia)}")
        poner(tmp)
    print("Listo. Reinicia el servidor para activarlo.")


def actualizar(archivos, copia=None):
    nuevas = [n for n in extras.novedades(MODS, TIPO, VERSION_MC) if not archivos or n["archivo"] in archivos]
    if not nuevas:
        print("Todo está al día.")
        return
    puestos = extras.ya_puestos(MODS)
    lista, visto = [n["version"] for n in nuevas], {n["version"]["project_id"] for n in nuevas}
    for n in nuevas:                # la version nueva puede necesitar algo que la vieja no
        for v in extras.cadena(n["version"], TIPO, VERSION_MC, {p: a for p, a in puestos.items() if p != n["version"]["project_id"]}):
            if v["project_id"] not in visto:
                visto.add(v["project_id"])
                lista.append(v)
    with tempfile.TemporaryDirectory(prefix="bajando-", dir=perfil.actual().datos) as tmp:
        bajar(lista, tmp)
        print(f"Copia de antes: {copiar_mods(copia)}")
        poner(tmp, [n["archivo"] for n in nuevas])
    print("Listo. Reinicia el servidor para activarlo.")


def main():
    a, copia = sys.argv[1:], None
    if "--copia" in a[:-1]:
        i = a.index("--copia")
        copia = a[i + 1]
        a = a[:i] + a[i + 2:]
        if not COPIA_OK.fullmatch(copia):
            raise SystemExit(USO)
    if not extras.que_usa(TIPO):
        raise SystemExit("Tu servidor es Vanilla: no usa mods ni plugins.")
    try:
        if a[:1] == ["--actualizar"]:
            if not all(extras.ARCHIVO_OK.fullmatch(x) for x in a[1:]):
                raise SystemExit(USO)
            return actualizar(a[1:], copia)
        revisar, a = "--revisar" in a, [x for x in a if x != "--revisar"]
        if len(a) != 1 or not extras.SLUG_OK.fullmatch(a[0]):
            raise SystemExit(USO)
        instalar(a[0], copia, revisar)
    except urllib.error.HTTPError as e:
        raise SystemExit("Eso ya no está en Modrinth. Elige otro." if e.code == 404 else "Modrinth contestó algo raro. Prueba otra vez.")
    except internet.SinInternet as e:
        raise SystemExit(str(e))
    except ValueError as e:                 # las frases de extras.py (una respuesta rara de Modrinth no trae frase)
        raise SystemExit("Modrinth contestó algo raro. Prueba otra vez." if isinstance(e, json.JSONDecodeError) else str(e))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    main()
