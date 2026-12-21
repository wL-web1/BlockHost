#!/usr/bin/env python3
"""BlockHost - datapacks de cada mundo: verlos, agregarlos, activarlos, desactivarlos y quitarlos.

  formato                       que numero de datapack pide este servidor (JSON)
  ver MUNDO                     los de ese mundo, y los que trae el servidor
  agregar MUNDO ARCHIVO RUTA    pone el .zip de RUTA con ese nombre. "-" es BlockHost/datapack.zip, y luego se borra
  estado MUNDO ARCHIVO si|no    lo activa o lo desactiva
  quitar MUNDO ARCHIVO          lo borra

Viven en MUNDO/datapacks. Cuales estan activos lo dice level.dat: con el mundo prendido lo cambia Minecraft (por su consola);
apagado, se cambia ahi mismo y vale en cuanto prenda. Minecraft activa solo los que ve por primera vez.
"""
import gzip
import json
import os
import re
import shutil
import struct
import sys
import time
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perfil  # noqa: E402
from traer import Zip, _padres  # noqa: E402

MAX_ZIP, MAX_ABIERTO, MAX_ARCHIVOS, MAX_META = 50 << 20, 300 << 20, 50000, 1 << 20
TROZO = 1 << 20
NOMBRE_OK = re.compile(r"[A-Za-z0-9_][\w.+\-]{0,95}\.zip", re.A)
ESPERA_S = float(os.environ.get("BLOCKHOST_PRUEBA_ESPERA_DATAPACK") or 20)          # lo que puede tardar Minecraft en volver a cargarlos
DE_FABRICA = "Ese datapack lo trae el servidor y no se puede quitar."
PRENDIENDO = "El servidor todavía no contesta. Espera un momento y prueba otra vez."
# numero de datapack de cada version, si el .jar no lo dice (minecraft.wiki/w/Pack_format)
FORMATOS = (((1, 13), 4), ((1, 15), 5), ((1, 16, 2), 6), ((1, 17), 7), ((1, 18), 8), ((1, 18, 2), 9), ((1, 19), 10), ((1, 19, 4), 12), ((1, 20), 15), ((1, 20, 2), 18),
            ((1, 20, 3), 26), ((1, 20, 5), 41), ((1, 21), 48), ((1, 21, 2), 57), ((1, 21, 4), 61), ((1, 21, 5), 71), ((1, 21, 6), 80), ((1, 21, 7), 81), ((1, 21, 9), 88), ((1, 21, 11), 94))
ULTIMA_CONOCIDA = (1, 21, 11)


# ---------------------------------------------------------------- leer un datapack
def _numero(v):
    """48, [94, 1] o {"min_inclusive": 48...}: lo que va antes del punto. None si no es un numero."""
    v = v[0] if isinstance(v, list) and v else v
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _rango(pack):
    """(menor, mayor) numero de datapack con que dice funcionar, o None."""
    varios = pack.get("supported_formats")
    if isinstance(varios, dict):
        varios = [varios.get("min_inclusive"), varios.get("max_inclusive")]
    propio = _numero(pack.get("pack_format"))
    extremos = [_numero(pack.get("min_format")), _numero(pack.get("max_format")), propio, *map(_numero, varios if isinstance(varios, list) else [varios])]
    extremos = [n for n in extremos if n is not None]
    return (min(extremos), max(extremos)) if extremos else None


def _texto(d):
    """La descripcion puede ser texto, o partes con color."""
    if isinstance(d, list):
        return "".join(map(_texto, d))
    if isinstance(d, dict):
        return str(d.get("text") or d.get("fallback") or "") + _texto(d.get("extra") or "")
    return d if isinstance(d, str) else ""


def _meta(crudo):
    try:
        pack = json.loads(crudo.decode("utf-8-sig"), strict=False)["pack"]
        rango = _rango(pack)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise ValueError("Su archivo pack.mcmeta está mal escrito y Minecraft no lo entendería. Descárgalo otra vez o busca otro.") from None
    return {"descripcion": " ".join(re.sub("§.", "", _texto(pack.get("description"))).split())[:200], "rango": rango}


def _comprobar_todo(f):
    """Se abre entero, contando: lo que dice medir puede ser mentira, y uno dañado se nota aqui."""
    if len(f.archivos) > MAX_ARCHIVOS or sum(f.archivos.values()) > MAX_ABIERTO:
        raise ValueError("Ese archivo es demasiado grande por dentro para ser un datapack. Elige otro.")
    lleva = 0
    for ruta in f.archivos:
        with f.abrir(ruta) as a:
            while trozo := a.read(TROZO):
                lleva += len(trozo)
                if lleva > MAX_ABIERTO:
                    raise ValueError("Ese archivo es demasiado grande por dentro para ser un datapack. Elige otro.")


def leer(ruta):
    """Que datapack es: {descripcion, rango, base}. `base`: la carpeta de dentro donde empieza. ValueError dice por que no sirve."""
    if os.path.getsize(ruta) > MAX_ZIP:
        raise ValueError(f"Ese archivo pasa de {MAX_ZIP >> 20} MB. Un datapack pesa mucho menos: elige otro.")
    with Zip(ruta) as f:
        bases, hondo = _padres(f, "pack.mcmeta")
        if not bases or hondo > 1 or len(bases) > 1:
            raise ValueError("Ese .zip tiene un mod, no un datapack. Agrégalo en Contenido." if any(n in f.archivos for n in ("fabric.mod.json", "plugin.yml", "META-INF/mods.toml"))
                             else "A ese .zip le falta el archivo pack.mcmeta, así que no es un datapack. Elige otro.")
        base = bases[0]
        pre = base + "/" if base else ""
        if not any(r.startswith(pre + "data/") for r in f.archivos):
            raise ValueError("Ese .zip es de texturas, no un datapack. Agrégalo en Contenido, Texturas." if any(r.startswith(pre + "assets/") for r in f.archivos)
                             else "Ese datapack está vacío: no trae la carpeta data. Elige otro.")
        if f.archivos[pre + "pack.mcmeta"] > MAX_META:
            raise ValueError("Su archivo pack.mcmeta está mal escrito y Minecraft no lo entendería. Descárgalo otra vez o busca otro.")
        try:
            _comprobar_todo(f)
            with f.abrir(pre + "pack.mcmeta") as a:
                crudo = a.read(MAX_META)
        except (zipfile.BadZipFile, EOFError, OSError, NotImplementedError, RuntimeError, zlib.error):
            raise ValueError("Ese archivo no es un .zip o está dañado. Descárgalo otra vez.") from None
        return {**_meta(crudo), "base": base}


def nombre_limpio(nombre):
    """El nombre con que se guarda: sin espacios, acentos ni nada que confunda a la consola."""
    base = re.sub(r"\.zip$", "", os.path.basename(str(nombre).replace("\\", "/")), flags=re.I)
    base = re.sub(r"[^A-Za-z0-9.+\-]+", "_", base).strip("_.-+")[:90] or "datapack"
    return ("_" + base if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", base, re.I) else base) + ".zip"


def para_otra(rango, formato):
    """True si parece hecho para otra version de Minecraft."""
    return bool(rango and formato) and not rango[0] <= formato <= rango[1]


# ---------------------------------------------------------------- lo que pide este servidor
def _version(texto):
    return tuple(int(n) for n in re.findall(r"\d+", texto)[:3])


def formato_servidor(srv, version):
    """El numero de datapack que usa, o None si no se sabe."""
    try:
        with zipfile.ZipFile(os.path.join(srv, "server.jar")) as z:
            v = json.loads(z.read("version.json"))
        if v.get("id") == version:
            p = v["pack_version"]
            n = _numero(p.get("data", p.get("data_major"))) if isinstance(p, dict) else _numero(p)
            if n:
                return n
    except (OSError, ValueError, KeyError, AttributeError, zipfile.BadZipFile):
        pass
    v = _version(version)
    return None if v > ULTIMA_CONOCIDA else next((n for desde, n in reversed(FORMATOS) if v >= desde), None)


def hay_datapacks(version):
    return _version(version) >= (1, 13)


# ---------------------------------------------------------------- level.dat: solo se cambia la lista, lo demas queda byte por byte
FIJOS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 4, 6: 8}
ANCHOS = {7: 1, 11: 4, 12: 8}
MAX_NIVEL, MAX_HONDO = 64 << 20, 200          # un mundo ajeno puede traer uno hecho para colgar esto


def _saltar(d, pos, tipo, hondo=0):
    """Donde termina un valor NBT que empieza en `pos`. Siempre avanza y nunca pasa del final."""
    if tipo in FIJOS:
        fin = pos + FIJOS[tipo]
    elif tipo in ANCHOS:
        fin = pos + 4 + max(0, struct.unpack_from(">i", d, pos)[0]) * ANCHOS[tipo]
    elif tipo == 8:
        fin = pos + 2 + struct.unpack_from(">H", d, pos)[0]
    elif tipo == 9 and hondo < MAX_HONDO:
        t, n = struct.unpack_from(">bi", d, pos)
        fin = pos + 5
        if t in FIJOS:
            fin += max(0, n) * FIJOS[t]
        else:
            for _ in range(n):
                fin = _saltar(d, fin, t, hondo + 1)
    elif tipo == 10 and hondo < MAX_HONDO:
        fin = _campos(d, pos, hondo + 1)[1]
    else:
        raise ValueError(tipo)
    if fin > len(d):
        raise ValueError(fin)
    return fin


def _campos(d, pos, hondo=0):
    """({nombre: (tipo, donde empieza el campo, donde empieza su valor, donde termina)}, donde termina el grupo)"""
    res = {}
    while d[pos]:
        ini, tipo = pos, d[pos]
        largo = struct.unpack_from(">H", d, pos + 1)[0]
        valor = pos + 3 + largo
        nombre = d[pos + 3:valor].decode("utf-8", "surrogateescape")
        pos = _saltar(d, valor, tipo, hondo)
        res[nombre] = (tipo, ini, valor, pos)
    return res, pos + 1


def _textos(d, campo):
    if not campo or campo[0] != 9:
        return []
    t, n = struct.unpack_from(">bi", d, campo[2])
    pos, res = campo[2] + 5, []
    for _ in range(n if t == 8 else 0):
        fin = _saltar(d, pos, 8)
        res.append(d[pos + 2:fin].decode("utf-8", "surrogateescape"))
        pos = fin
    return res


def _nbt_texto(t):
    b = t.encode("utf-8", "surrogateescape")
    return struct.pack(">H", len(b)) + b


def _nbt_lista(nombre, textos):
    return b"\x09" + _nbt_texto(nombre) + struct.pack(">bi", 8 if textos else 0, len(textos)) + b"".join(map(_nbt_texto, textos))


def _abrir_nivel(mundo):
    """(bytes, campo Data, campo DataPacks o None, activos, apagados)"""
    try:
        with gzip.open(os.path.join(mundo, "level.dat")) as f:
            d = f.read(MAX_NIVEL + 1)
        if len(d) > MAX_NIVEL:
            raise ValueError(len(d))
        datos = _campos(d, 3 + struct.unpack_from(">H", d, 1)[0])[0]["Data"]
        dentro = _campos(d, datos[2])[0]
        packs = dentro.get("DataPacks")
        listas = _campos(d, packs[2])[0] if packs else {}
        return d, datos, packs, _textos(d, listas.get("Enabled")), _textos(d, listas.get("Disabled"))
    except (OSError, EOFError, KeyError, IndexError, ValueError, struct.error, zlib.error):
        raise ValueError("No se pudo leer ese mundo. Restáuralo de un respaldo y prueba otra vez.") from None


def _guardar_nivel(mundo, activos, apagados):
    d, datos, packs, _, _ = _abrir_nivel(mundo)
    nuevo = b"\x0a" + _nbt_texto("DataPacks") + _nbt_lista("Enabled", activos) + _nbt_lista("Disabled", apagados) + b"\0"
    ini, fin = (packs[1], packs[3]) if packs else (datos[3] - 1, datos[3] - 1)
    ruta = os.path.join(mundo, "level.dat")
    with open(ruta + ".nuevo", "wb") as f:
        f.write(gzip.compress(d[:ini] + nuevo + d[fin:]))
        f.flush()
        os.fsync(f.fileno())
    os.chmod(ruta + ".nuevo", os.stat(ruta).st_mode & 0o777)
    os.replace(ruta + ".nuevo", ruta)


# ---------------------------------------------------------------- Minecraft prendido
def _abierto(mundo):
    """True si Minecraft tiene abierto ese mundo: mientras, session.lock es suyo."""
    try:
        with open(os.path.join(mundo, "session.lock"), "r+b") as f:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def _consola(srv, mundo):
    """La consola de Minecraft si ahora se juega ese mundo; None si esta apagado."""
    if (perfil.leer_props(srv).get("level-name") or "world") != os.path.basename(mundo):
        return None
    import novamc
    novamc.CONFIG["server_dir"] = srv
    try:
        return novamc.conectar_rcon()
    except (OSError, RuntimeError, struct.error):
        if _abierto(mundo):
            raise ValueError(PRENDIENDO) from None
        return None


def _cita(archivo):
    return '"file/' + archivo.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _activo_en(texto, archivo):
    """`datapack list enabled`: "...enabled: [vanilla (built-in)], [file/x.zip (world)]"""
    return f"[file/{archivo} (" in texto or f"[file/{archivo}]" in texto


def _cambiar_vivo(rc, archivo, activar):
    """Lo pide a Minecraft y espera a que lo haga: vuelve a cargar todo en segundo plano. True si quedo como se pidio."""
    rc.cmd("datapack list")                  # asi vuelve a mirar la carpeta
    rc.cmd(f"datapack {'enable' if activar else 'disable'} {_cita(archivo)}")
    limite = time.time() + ESPERA_S
    while _activo_en(rc.cmd("datapack list enabled"), archivo) != activar:
        if time.time() > limite:
            return False
        time.sleep(0.5)
    return True


# ---------------------------------------------------------------- lo que pide la pantalla
class Mundo:
    def __init__(self, srv, nombre):
        self.srv, self.nombre = srv, nombre
        self.ruta = os.path.join(srv, nombre)
        if not re.fullmatch(r"[\w\-]{1,40}", nombre, re.A) or not os.path.isfile(os.path.join(self.ruta, "level.dat")):
            raise ValueError("Ese mundo no es válido. Elige otro de la lista.")
        self.carpeta = os.path.join(self.ruta, "datapacks")

    def archivos(self):
        hay = sorted(os.listdir(self.carpeta), key=str.lower) if os.path.isdir(self.carpeta) else []
        return [n for n in hay if n.lower().endswith(".zip") or os.path.isfile(os.path.join(self.carpeta, n, "pack.mcmeta"))]

    def suyo(self, archivo):
        if archivo not in self.archivos():
            raise ValueError(DE_FABRICA if not archivo.endswith(".zip") else "Ese datapack ya no está. Actualiza la lista.")
        return os.path.join(self.carpeta, archivo)

    def activos(self):
        """(archivos activos, los del servidor)"""
        rc = _consola(self.srv, self.ruta)
        if rc:
            try:
                texto = rc.cmd("datapack list enabled")
            finally:
                rc.cerrar()
            return [n for n in self.archivos() if _activo_en(texto, n)], [n for n in re.findall(r"\[([^\[\]]+?)(?: \([^()]*\))?\]", texto) if not n.startswith("file/")]
        _, _, _, activos, apagados = _abrir_nivel(self.ruta)
        return [n for n in self.archivos() if f"file/{n}" not in apagados], [n for n in activos if not n.startswith("file/")]


def _ficha(ruta, formato):
    """Lo que dice de si mismo uno que ya esta puesto (tambien los que alguien copio a mano)."""
    try:
        if os.path.isdir(ruta):
            with open(os.path.join(ruta, "pack.mcmeta"), "rb") as f:
                d = _meta(f.read(MAX_META))
        else:
            with zipfile.ZipFile(ruta) as z, z.open("pack.mcmeta") as f:
                d = _meta(f.read(MAX_META))
    except (OSError, ValueError, KeyError, RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error):
        return {"descripcion": "", "roto": True, "otra_version": False}
    return {"descripcion": d["descripcion"], "roto": False, "otra_version": para_otra(d["rango"], formato)}


def ver(srv, version, nombre):
    m = Mundo(srv, nombre)
    if not hay_datapacks(version):
        return {"hay": False, "version": version, "datapacks": [], "de_fabrica": []}
    try:
        activos, fabrica = m.activos()
    except ValueError as e:
        if str(e) != PRENDIENDO:
            raise
        return {"hay": True, "version": version, "datapacks": [], "de_fabrica": [], "prendiendo": True}
    formato = formato_servidor(srv, version)
    return {"hay": True, "version": version, "de_fabrica": fabrica,
            "datapacks": [{"archivo": n, "nombre": re.sub(r"\.zip$", "", n, flags=re.I), "activo": n in activos, "kb": _kb(os.path.join(m.carpeta, n)), **_ficha(os.path.join(m.carpeta, n), formato)}
                          for n in m.archivos()]}


def _kb(ruta):
    if os.path.isfile(ruta):
        return max(1, os.path.getsize(ruta) // 1024)
    return max(1, sum(os.lstat(os.path.join(r, a)).st_size for r, _, archivos in os.walk(ruta) for a in archivos) // 1024)


def _poner(origen, base, destino):
    """Lo deja con su nombre solo cuando esta entero. Si el .zip trae todo dentro de una carpeta, se saca de ahi: Minecraft no lo encontraria."""
    parcial = destino + ".parcial"
    try:
        if not base:
            shutil.copyfile(origen, parcial)
        else:
            with Zip(origen) as f, zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
                for r in f.archivos:
                    if r.startswith(base + "/"):
                        with f.abrir(r) as de, z.open(r[len(base) + 1:], "w") as a:
                            shutil.copyfileobj(de, a, TROZO)
        os.replace(parcial, destino)
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)


def agregar(srv, version, nombre, archivo, origen):
    m = Mundo(srv, nombre)
    if not hay_datapacks(version):
        raise ValueError("Los datapacks empezaron en Minecraft 1.13. Este servidor es más viejo.")
    if not NOMBRE_OK.fullmatch(archivo):
        raise ValueError("Ese nombre de archivo no sirve. Cámbiaselo y prueba otra vez.")
    if archivo.lower() in (n.lower() for n in m.archivos()):
        raise ValueError("Ese mundo ya tiene un datapack con ese nombre. Quítalo primero.")
    d = leer(origen)
    if shutil.disk_usage(srv).free < 2 * MAX_ZIP:
        raise ValueError("No hay espacio en la PC del servidor. Borra algo y prueba otra vez.")
    rc = _consola(srv, m.ruta)                # antes de copiar: si se esta prendiendo, no se toca nada
    try:
        os.makedirs(m.carpeta, exist_ok=True)
        _poner(origen, d["base"], os.path.join(m.carpeta, archivo))
        if rc:
            return "Datapack agregado y activo." if _cambiar_vivo(rc, archivo, True) else \
                "Se agregó, pero Minecraft no lo quiso activar. Puede que no sirva para esta versión."
    finally:
        if rc:
            rc.cerrar()
    _apuntar(m, archivo, True)
    return "Datapack agregado. Se activa cuando se juegue ese mundo."


def _apuntar(m, archivo, activo):
    """Con el mundo apagado: sale de una lista de level.dat y entra en la otra."""
    _, _, _, activos, apagados = _abrir_nivel(m.ruta)
    ident = f"file/{archivo}"
    if activo != (ident in apagados):         # ya esta como se pide: uno nuevo lo activa Minecraft al verlo
        return
    _guardar_nivel(m.ruta, [n for n in activos if n != ident] + ([ident] if activo else []), [n for n in apagados if n != ident] + ([] if activo else [ident]))


def estado(srv, nombre, archivo, activo):
    m = Mundo(srv, nombre)
    m.suyo(archivo)
    rc = _consola(srv, m.ruta)
    if not rc:
        _apuntar(m, archivo, activo)
        return "Listo. Se nota cuando se juegue ese mundo."
    try:
        if not _cambiar_vivo(rc, archivo, activo):
            raise ValueError("Minecraft no quiso activarlo. Puede que no sirva para esta versión." if activo else "Minecraft no quiso desactivarlo. Prueba otra vez.")
    finally:
        rc.cerrar()
    return "Datapack activado." if activo else "Datapack desactivado."


def _borrar(ruta):
    """En Windows el archivo sigue tomado un momento, mientras Minecraft termina de soltarlo."""
    for _ in range(int(ESPERA_S * 2)):
        try:
            if os.path.isdir(ruta) and not os.path.islink(ruta):
                shutil.rmtree(ruta)
            else:
                os.remove(ruta)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(0.5)
    return False


def quitar(srv, nombre, archivo):
    m = Mundo(srv, nombre)
    ruta = m.suyo(archivo)
    rc = _consola(srv, m.ruta)
    try:
        if rc:
            _cambiar_vivo(rc, archivo, False)
        if not _borrar(ruta):
            raise ValueError("Quedó desactivado, pero Minecraft todavía usa el archivo. Apaga el servidor y quítalo otra vez.")
        if rc:
            rc.cmd("reload")                  # asi Minecraft se olvida de el
    finally:
        if rc:
            rc.cerrar()
    if not rc:
        _, _, _, activos, apagados = _abrir_nivel(m.ruta)
        ident = f"file/{archivo}"
        if ident in activos or ident in apagados:
            _guardar_nivel(m.ruta, [n for n in activos if n != ident], [n for n in apagados if n != ident])
    return "Datapack quitado."


def main(a):
    p = perfil.actual()
    srv = p.carpeta
    import mundos_mods
    version = mundos_mods.detectar_version(srv)
    if a == ["formato"]:
        return {"version": version, "formato": formato_servidor(srv, version), "hay": hay_datapacks(version)}
    if len(a) == 2 and a[0] == "ver":
        return ver(srv, version, a[1])
    if len(a) == 4 and a[0] == "agregar":
        origen = os.path.join(p.datos, "datapack.zip") if a[3] == "-" else a[3]
        try:
            return {"mensaje": agregar(srv, version, a[1], a[2], origen)}
        finally:
            if a[3] == "-" and os.path.exists(origen):
                os.remove(origen)
    if len(a) == 4 and a[0] == "estado" and a[3] in ("si", "no"):
        return {"mensaje": estado(srv, a[1], a[2], a[3] == "si")}
    if len(a) == 3 and a[0] == "quitar":
        return {"mensaje": quitar(srv, a[1], a[2])}
    raise ValueError("BlockHost no conoce esa opción. Actualízalo en todas tus PCs.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(json.dumps({"ok": True, **main(sys.argv[1:])}, ensure_ascii=False))
    except (ValueError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e) if isinstance(e, ValueError) else "No se pudo tocar la carpeta del mundo. Prueba otra vez."}, ensure_ascii=False))
        sys.exit(1)
