#!/usr/bin/env python3
"""BlockDeck - junta un mundo en un .zip para llevarlo a otra PC o compartirlo (lo baja app/llevar_mundo.py).

  empacar.py mundo NOMBRE      escribe ~/BlockHost/mundo-para-llevar.zip (con --avance cuenta por donde va, ver avance.py)
  empacar.py quitar            borra ese .zip

Adentro va una sola carpeta con el nombre del mundo, como la quiere Minecraft para jugar solo. En Paper el Nether y el End viven aparte:
aqui vuelven a su sitio dentro del mundo. No lleva la lista blanca (son nombres de amigos). Contesta {"ok": ...} en JSON.
"""
import contextlib
import json
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import avance  # noqa: E402
import enlaces  # noqa: E402
import mundos_mods as mm  # noqa: E402
import perfil  # noqa: E402
import traer  # noqa: E402

ARCHIVO = "mundo-para-llevar.zip"
NO_VAN = ("session.lock", mm.LISTA_MUNDO)
RESERVA = 64 << 20          # lo que tiene que quedar libre en el disco


def destino():
    return os.path.join(perfil.actual().datos, ARCHIVO)


def quitar():
    for ruta in (destino(), destino() + ".parcial"):
        with contextlib.suppress(FileNotFoundError):
            os.remove(ruta)
    return {"ok": True}


def _de_la_carpeta(carpeta, dentro):
    """[(ruta en el disco, ruta en el .zip, bytes)]. Un enlace no se sigue: podria llevar a algo que no es del mundo."""
    enlaces.comprobar(carpeta, mm.SRV)
    res = []
    for raiz, dirs, archivos in os.walk(carpeta):
        dirs[:] = sorted(d for d in dirs if not enlaces.es_enlace(os.path.join(raiz, d)))
        for a in sorted(archivos):
            ruta = os.path.join(raiz, a)
            if enlaces.es_enlace(ruta) or a in NO_VAN:
                continue
            with contextlib.suppress(FileNotFoundError):          # Minecraft borra y crea archivos mientras tanto
                rel = os.path.relpath(ruta, carpeta).replace(os.sep, "/")
                res.append((ruta, f"{dentro}/{rel}", os.path.getsize(ruta)))
    return res


def lo_que_va(nombre):
    mundo = mm.ruta_mundo(nombre)
    if not os.path.isfile(os.path.join(mundo, "level.dat")):
        raise ValueError("Ese mundo no existe.")
    res = _de_la_carpeta(mundo, nombre)
    for sufijo, dim in traer.DIMENSIONES.items():
        aparte = os.path.join(mm.SRV, nombre + sufijo, dim)
        if os.path.isdir(aparte) and not os.path.exists(os.path.join(mundo, dim)):
            res += _de_la_carpeta(aparte, f"{nombre}/{dim}")
    return res


def _escribir(van, ruta):
    medidor = avance.Medidor("mundo", sum(n for _, _, n in van))
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as z:
        for origen, dentro, _ in van:
            try:
                abierto = enlaces.abrir(origen, mm.SRV)
                with abierto as f, z.open(zipfile.ZipInfo.from_file(origen, dentro, strict_timestamps=False), "w", force_zip64=True) as g:
                    shutil.copyfileobj(avance.Leido(f, medidor, sumando=True), g, 1 << 20)
            except FileNotFoundError:
                continue


def empacar(nombre):
    import respaldo
    quitar()
    ruta, activo = destino(), nombre == mm.mundo_activo()
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    try:
        with respaldo.mundo_quieto() if activo else contextlib.nullcontext():
            van = lo_que_va(nombre)
            if shutil.disk_usage(os.path.dirname(ruta)).free < sum(n for _, _, n in van) + RESERVA:
                raise ValueError("No hay espacio para la copia. Borra respaldos o mundos viejos.")
            _escribir(van, ruta + ".parcial")
        os.replace(ruta + ".parcial", ruta)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(ruta + ".parcial")
    return {"ok": True, "archivo": ARCHIVO, "kb": os.path.getsize(ruta) // 1024}


def main(args):
    args = avance.tomar_opcion(args)
    if args == ["quitar"]:
        return quitar()
    if len(args) == 2 and args[0] == "mundo":
        return empacar(args[1])
    raise ValueError("BlockDeck no conoce esa opción. Actualízalo en todas tus PCs.")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except (ValueError, RuntimeError, OSError) as e:
        propio = isinstance(e, (ValueError, RuntimeError, enlaces.Enlace))
        print(json.dumps({"ok": False, "error": str(e) if propio else "No se pudo copiar el mundo. " + mm.internet.motivo(e)}, ensure_ascii=False))
        sys.exit(1)
