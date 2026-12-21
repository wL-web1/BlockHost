#!/usr/bin/env python3
"""BlockHost - abre o cierra en el firewall de Linux el puerto de consola y celular (Geyser), por TCP y por UDP.

  bedrock_puertos.py abrir PUERTO      (root)
  bedrock_puertos.py cerrar PUERTO     (root)

Solo los puertos de Geyser, de 19132 a 19199: nunca la consola interna, SSH ni el panel. Sin firewall prendido no hace falta nada.
raiz_agente.py usa una copia de este archivo que solo root puede cambiar.
"""
import os
import re
import subprocess
import sys

RE_PUERTO = re.compile(r"19(?:13[2-9]|1[4-9]\d)")


def _correr(*orden):
    try:
        r = subprocess.run(orden, capture_output=True, text=True, timeout=60, env={**os.environ, "LC_ALL": "C", "LANGUAGE": ""})
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return r.returncode, r.stdout.strip().lower()


def cambiar(que, puerto, correr=_correr):
    """-> True si quedo hecho."""
    puertos, bien = [f"{puerto}/tcp", f"{puerto}/udp"], True
    codigo, texto = correr("ufw", "status")
    if codigo == 0 and texto.startswith("status: active"):
        orden = ("ufw", "allow") if que == "abrir" else ("ufw", "delete", "allow")
        bien = not any([correr(*orden, p)[0] for p in puertos])
    codigo, texto = correr("firewall-cmd", "--state")
    if codigo == 0 and texto == "running":
        orden = "--add-port=" if que == "abrir" else "--remove-port="
        bien = not any([correr("firewall-cmd", "--permanent", orden + p)[0] for p in puertos]) and not correr("firewall-cmd", "--reload")[0] and bien
    return bien


def main(a):
    if len(a) != 2 or a[0] not in ("abrir", "cerrar") or not RE_PUERTO.fullmatch(a[1]):
        print("Ese puerto no es válido.")
        return 1
    if cambiar(*a):
        print("Listo.")
        return 0
    print("No se pudo cambiar ese puerto. Prueba otra vez.")
    return 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
