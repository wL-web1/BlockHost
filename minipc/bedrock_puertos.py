#!/usr/bin/env python3
"""BlockDeck - abre o cierra en el firewall de Linux un puerto para jugar.

  bedrock_puertos.py abrir PUERTO      (root)
  bedrock_puertos.py cerrar PUERTO     (root)

Solo los de Geyser (consola y celular), de 19132 a 19199 por TCP y UDP, y los de Java, de 25565 a 25574 por TCP: nunca la consola interna,
SSH ni BlockDeck. Sin firewall prendido no hace falta nada.
raiz_agente.py usa una copia de este archivo que solo root puede cambiar.
"""
import os
import re
import subprocess
import sys

NOMBRE, DE_ANTES = "BlockDeck", "BlockHost"
RE_GEYSER = re.compile(r"19(?:13[2-9]|1[4-9]\d)")
RE_JAVA = re.compile(r"255(?:6[5-9]|7[0-4])")          # 25575 en adelante son consolas internas
CUANTOS_JAVA = 10


def _correr(*orden):
    try:
        r = subprocess.run(orden, capture_output=True, text=True, timeout=60, env={**os.environ, "LC_ALL": "C", "LANGUAGE": ""})
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return r.returncode, r.stdout.strip().lower()


def cambiar(que, puerto, correr=_correr):
    """-> True si quedo hecho."""
    java, bien = RE_JAVA.fullmatch(puerto), True
    codigo, texto = correr("ufw", "status")
    if codigo == 0 and texto.startswith("status: active"):
        bien = (_ufw_java if java else _ufw_geyser)(que, puerto, texto, correr)
    codigo, texto = correr("firewall-cmd", "--state")
    if codigo == 0 and texto == "running":
        cuales = ([f'rich-rule=rule family="ipv4" port port="{puerto}" protocol="tcp" accept'] if java          # asi escrita se sabe que es nuestra
                  else [f"port={puerto}/tcp", f"port={puerto}/udp"])
        orden = "--add-" if que == "abrir" else "--remove-"
        bien = not any([correr("firewall-cmd", "--permanent", orden + c)[0] for c in cuales]) and not correr("firewall-cmd", "--reload")[0] and bien
    return bien


def _ufw_geyser(que, puerto, _estado, correr):
    orden = ("ufw", "allow") if que == "abrir" else ("ufw", "delete", "allow")
    return not any([correr(*orden, p)[0] for p in (f"{puerto}/tcp", f"{puerto}/udp")])


def _ufw_java(que, puerto, estado, correr):
    """La regla de BlockDeck lleva su nombre. Si ya hay una de la persona que deja pasar a todos, no se cambia ni se quita."""
    para_todos = re.findall(rf"(?m)^{puerto}(?:/tcp)?\s+allow(?: in)?\s+anywhere(.*)$", estado)
    if que == "abrir":
        return bool(para_todos) or not correr("ufw", "allow", f"{puerto}/tcp", "comment", NOMBRE)[0]
    if any(resto.strip() in ("# " + NOMBRE.lower(), "# " + DE_ANTES.lower()) for resto in para_todos):
        return not correr("ufw", "delete", "allow", f"{puerto}/tcp")[0]
    return True


def main(a):
    if len(a) != 2 or a[0] not in ("abrir", "cerrar") or not (RE_GEYSER.fullmatch(a[1]) or RE_JAVA.fullmatch(a[1])):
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
