"""Deja un Linux sin pantalla listo para controlarlo con codigo, usando una sesion SSH ya abierta.

Pasos: arquitectura -> paquete en ~/.local/share/BlockDeck (solo si falta o es otra version)
-> instalador del agente con root -> codigo -> emparejar. La contrasena solo la usa sesion.root().
"""
import json
import os
import re
import shlex
import time

_dormir = time.sleep
PAQUETES = {"x86_64": "BlockDeck-linux-x86_64.tar.gz", "aarch64": "BlockDeck-linux-arm64.tar.gz",
            "arm64": "BlockDeck-linux-arm64.tar.gz"}
DESTINO, DE_ANTES = ".local/share/BlockDeck", ".local/share/BlockHost"          # quien ya tiene la de antes sigue con ella
REPO_OK = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+\Z")
VERSION_OK = re.compile(r"^[0-9A-Za-z.\-]+\Z")
ERR_CLAVE = ("incorrect password", "try again", "contraseña", "sorry")


def _fallo(texto):
    return {"ok": False, "error": texto}


def _guion_instalar(destino, casa, origen):
    """Script sh: verifica (si hay descarga), descomprime aparte y reemplaza la copia fija con mv."""
    q = shlex.quote
    return (
        "set -e; "
        f"mkdir -p {q(casa + '/.local/share')}; "
        f"T=$(mktemp -d {q(casa + '/.local/share/.bh.')}XXXXXX); "
        'trap \'rm -rf "$T"\' EXIT; '
        + origen +
        'mkdir "$T/x"; tar -xzf "$T/paquete.tar.gz" -C "$T/x"; '
        '[ -x "$T/x/BlockDeck/app/BlockDeck" ]; '
        f"D={q(destino)}; "
        'rm -rf "$D.viejo"; '
        'if [ -e "$D" ]; then mv "$D" "$D.viejo"; fi; '
        'if mv "$T/x/BlockDeck" "$D"; then rm -rf "$D.viejo"; '
        'else rm -rf "$D"; if [ -e "$D.viejo" ]; then mv "$D.viejo" "$D"; fi; exit 1; fi'
    )


def _guion_descarga(paquete, url, sha):
    """La huella sale de la firma, revisada en ESTA PC: la otra solo compara."""
    q = shlex.quote
    return (
        f"P={q(paquete)}; U={q(url)}; H={q(sha)}; "
        'if command -v curl >/dev/null 2>&1; then '
        'curl -fsSL -o "$T/$P" "$U"; '
        'elif command -v wget >/dev/null 2>&1; then '
        'wget -q -O "$T/$P" "$U"; '
        'else exit 3; fi; '
        'printf "%s  %s\\n" "$H" "$T/$P" | sha256sum -c - >/dev/null; '
        'mv "$T/$P" "$T/paquete.tar.gz"; '
    )


def _instalar_paquete(sesion, casa, destino, paquete, version, repo, huellas):
    local = os.environ.get("BLOCKHOST_PAQUETE_LINUX")
    if local:
        with open(local, "rb") as f:
            datos = f.read()
        sesion.escribir_bytes(".bh-paquete-linux.tar.gz", datos)
        origen = f"mv {shlex.quote(casa + '/.bh-paquete-linux.tar.gz')} \"$T/paquete.tar.gz\"; "
    else:
        url = f"https://github.com/{repo}/releases/download/v{version}/{paquete}"
        origen = _guion_descarga(paquete, url, huellas(version)[paquete])
    cod, _, _ = sesion.ejecutar("sh -c " + shlex.quote(_guion_instalar(destino, casa, origen)), timeout=600)
    return cod == 0


def _pedir_codigo(sesion, exe):
    for _ in range(15):
        cod, out, _ = sesion.ejecutar(f"{shlex.quote(exe)} --codigo --json", timeout=20)
        if cod == 0:
            try:
                r = json.loads(out)
            except ValueError:
                r = {}
            if isinstance(r, dict) and r.get("codigo"):
                return r
        _dormir(1)
    return None


def _activar(sesion, version, repo, emparejar=None, huellas=None):
    """-> {"ok": True, "codigo", "nombre", "emparejada": bool, "id"?} o {"ok": False, "error"}."""
    if not (REPO_OK.match(repo or "") and VERSION_OK.match(version or "")):
        return _fallo("No se pudo preparar la PC del servidor. Prueba otra vez.")
    if sesion.usuario == "root":          # el agente correria como root
        return _fallo("No entres como root. Usa tu usuario normal de esa PC.")
    cod, out, _ = sesion.ejecutar("uname -m")
    paquete = PAQUETES.get(out.strip()) if cod == 0 else None
    if not paquete:
        return _fallo("BlockDeck todavía no funciona en este tipo de PC.")
    cod, out, _ = sesion.ejecutar('echo $HOME')
    casa = out.strip()
    if cod != 0 or not casa.startswith("/"):
        return _fallo("No se pudo preparar la PC del servidor. Prueba otra vez.")
    nueva, vieja = (shlex.quote(f"{casa}/{d}") for d in (DESTINO, DE_ANTES))
    _, out, _ = sesion.ejecutar(f"if [ -d {vieja} ] && [ ! -d {nueva} ]; then echo vieja; fi")
    destino = f"{casa}/{DE_ANTES if out.strip() == 'vieja' else DESTINO}"
    exe = f"{destino}/app/BlockDeck"

    cod, out, _ = sesion.ejecutar(f"{shlex.quote(exe)} --version")
    if cod != 0 or out.strip() != version:
        if not _instalar_paquete(sesion, casa, destino, paquete, version, repo, huellas):
            return _fallo("No se pudo descargar BlockDeck en esa PC. Revisa que tenga internet.")

    instalador = f"{destino}/minipc/instalar_agente.py"
    cod, out, err = sesion.root(f"/usr/bin/python3 -I {shlex.quote(instalador)} --instalar "
                                f"{shlex.quote(sesion.usuario)} {shlex.quote(exe)}")
    if cod != 0:
        if any(t in (err or "").lower() for t in ERR_CLAVE):
            return _fallo("La contraseña no es correcta.")
        try:
            msg = json.loads(out).get("error")
        except (ValueError, AttributeError):
            msg = None
        return _fallo(msg or "No se pudo dejar lista esa PC. Prueba otra vez.")

    info = _pedir_codigo(sesion, exe)
    if not info:
        return _fallo("No se pudo crear el código. Prueba otra vez.")
    res = {"ok": True, "codigo": str(info["codigo"]), "nombre": info.get("nombre") or "", "emparejada": False}
    if emparejar:
        try:
            r = emparejar(sesion.host, int(info.get("puerto") or 25590), res["codigo"])
        except Exception:
            r = {}
        if r.get("ok"):
            res["emparejada"] = True
            res["id"] = r.get("id")
            res["nombre"] = r.get("nombre") or res["nombre"]
    return res


def activar(sesion, version, repo, emparejar=None, anotar=None, huellas=None):
    """Igual que _activar, pero un fallo de la sesion se devuelve como mensaje corto (solo se anota el tipo).
    huellas(version) -> {paquete: sha256}, ya con la firma revisada."""
    try:
        return _activar(sesion, version, repo, emparejar, huellas)
    except ValueError as e:               # firma.FirmaMala: el mensaje es para la persona
        return _fallo(str(e))
    except Exception as e:
        if anotar:
            anotar("conectar con codigo: fallo " + type(e).__name__)
        return _fallo("No se pudo preparar la PC del servidor. Prueba otra vez.")
