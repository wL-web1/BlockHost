"""Antes de publicar: que las ultimas noches de pruebas con Minecraft de verdad hayan salido bien.

    python build/noches.py        dice cuantas noches seguidas van en verde; termina con 1 si faltan

Mira en GitHub las corridas programadas de noche.yml. publicar.yml no sube una version nueva sin esto.
"""
import datetime
import json
import os
import sys
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY") or "wL-web1/BlockHost"
RUTA = f"https://api.github.com/repos/{REPO}/actions/workflows/noche.yml/runs?event=schedule&status=completed&per_page=50"
NOCHES = 7
RECIENTE = datetime.timedelta(hours=48)          # si la ultima es mas vieja, las noches dejaron de correr


def _cuando(corrida):
    return datetime.datetime.fromisoformat(corrida["created_at"].replace("Z", "+00:00"))


def seguidas(corridas, ahora):
    """Noches seguidas en verde hasta hoy. Una noche que fallo o que no corrio corta la cuenta."""
    por_dia = {}
    for c in sorted(corridas, key=_cuando):
        por_dia[_cuando(c).date()] = c          # si hubo dos el mismo dia, cuenta la ultima
    if not por_dia or ahora - _cuando(por_dia[max(por_dia)]) > RECIENTE:
        return 0
    dia, n = max(por_dia), 0
    while dia in por_dia and por_dia[dia]["conclusion"] == "success":
        dia, n = dia - datetime.timedelta(days=1), n + 1
    return n


def corridas():
    cabeceras = {"Accept": "application/vnd.github+json", "User-Agent": "BlockHost"}
    if os.environ.get("GH_TOKEN"):
        cabeceras["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(RUTA, headers=cabeceras), timeout=30) as r:
        return json.load(r)["workflow_runs"]


def main():
    try:
        n = seguidas(corridas(), datetime.datetime.now(datetime.timezone.utc))
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"No se pudieron leer las noches de pruebas: {e}")
    print(f"Noches seguidas en verde: {n} de {NOCHES}")
    if n < NOCHES:
        sys.exit("Todavia no se publica. Para publicar igual, crea la variable PUBLICAR_SIN_NOCHES en GitHub con la etiqueta (vX.Y.Z).")


if __name__ == "__main__":
    main()
