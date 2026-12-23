"""Revisa todo BlockHost con un solo comando: linter, JavaScript y todas las pruebas a la vez.

    python build/revisar.py                 todo
    python build/revisar.py pareo motor     solo las pruebas cuyo archivo contenga esas palabras (mas el linter)

Sale con 0 si todo esta bien y con 1 si algo falla. Necesita: pip install -r build/piezas.txt (y Node para el JavaScript).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
POR_PARTE = 6            # pruebas que corre cada proceso; un archivo pide otra cosa con "# revisar: 1 por proceso" al principio
LIMITE_S = 600           # las pantallas tardan si la PC esta ocupada; un proceso de pruebas colgado cuenta como fallo
JUNTOS = max(2, min(16, (os.cpu_count() or 4) * 2 // 3))


class Resultado:
    def __init__(self, nombre, bien, detalle="", pruebas=0, saltadas=()):
        self.nombre, self.bien, self.detalle, self.pruebas = nombre, bien, detalle, pruebas
        self.saltadas = sorted(set(saltadas))      # los motivos, sin repetir


def _correr(orden, cwd=RAIZ, limite=LIMITE_S):
    try:          # sin entrada: en Windows, un Python que hereda una que otro esta leyendo no llega a arrancar
        r = subprocess.run(orden, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=limite)
    except subprocess.TimeoutExpired:
        return 1, f"tardo mas de {limite} s"
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def revisar_python(raiz=RAIZ):
    carpetas = [c for c in ("app", "minipc", "build") if os.path.isdir(os.path.join(raiz, c))]
    codigo, salida = _correr([sys.executable, "-m", "ruff", "check", "--no-cache", "--output-format", "concise", *carpetas], raiz)
    return Resultado("linter de Python", codigo == 0, salida)


def revisar_js(raiz=RAIZ):
    node = shutil.which("node")
    if not node:
        return Resultado("JavaScript", False, "Falta Node: instala Node.js para revisar el JavaScript.")
    malos = []
    for ruta in sorted(glob.glob(os.path.join(raiz, "app", "web", "**", "*.js"), recursive=True)):
        codigo, salida = _correr([node, "--check", ruta], raiz)
        if codigo:
            malos.append(salida)
    return Resultado("JavaScript", not malos, "\n".join(malos))


def revisar_piezas(raiz=RAIZ):
    """Todo lo que construye la app esta fijado: las librerias con su huella y las acciones de GitHub por su commit."""
    malos = []
    with open(os.path.join(raiz, "build", "piezas.txt"), encoding="utf-8") as f:
        for pieza in re.split(r"\n(?=[A-Za-z])", re.sub(r"(?m)^\s*#.*\n?", "", f.read()).strip()):
            nombre = pieza.split()[0]
            if not re.fullmatch(r"[A-Za-z0-9._-]+==[\w.+!-]+", nombre) or not re.search(r"--hash=sha256:[0-9a-f]{64}", pieza):
                malos.append(f"piezas.txt: {nombre} sin version exacta o sin huella")
    for ruta in sorted(glob.glob(os.path.join(raiz, ".github", "workflows", "*.y*ml"))):
        with open(ruta, encoding="utf-8") as f:
            lineas = f.read().splitlines()
        for n, linea in enumerate(lineas, 1):
            usa = re.search(r"\buses:\s*(\S+)", linea)
            if usa and not re.search(r"@[0-9a-f]{40}$", usa.group(1)):
                malos.append(f"{os.path.basename(ruta)}:{n}: {usa.group(1)} no esta fijada por su commit")
            if re.search(r"\bpip3? install\b", linea) and "--require-hashes -r build/piezas.txt" not in linea:
                malos.append(f"{os.path.basename(ruta)}:{n}: instala algo que no esta en piezas.txt")
    return Resultado("piezas fijadas", not malos, "\n".join(malos))


def archivos_de_pruebas(raiz=RAIZ, filtros=()):
    rutas = sorted(glob.glob(os.path.join(raiz, "app", "pruebas", "prueba_*.py"))
                   + glob.glob(os.path.join(raiz, "minipc", "pruebas", "prueba_*.py")))
    return [r for r in rutas if not filtros or any(f in os.path.basename(r) for f in filtros)]


def partes_de(ruta):
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()
    pide = re.search(r"^# revisar: ([1-9]\d*) por proceso$", "\n".join(texto.splitlines()[:5]), re.M)
    por_parte = int(pide.group(1)) if pide else POR_PARTE
    return max(1, -(-len(re.findall(r"^\s+(?:async )?def test_", texto, re.M)) // por_parte))


def _sueltas(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _sueltas(t)
        else:
            yield t


def correr_parte(ruta, i, n, destino):
    """(proceso hijo) Corre las pruebas i, i+n, i+2n... del archivo y anota en `destino` cuantas corrieron y cuantas hay."""
    carpeta, archivo = os.path.split(ruta)
    arriba = os.path.dirname(carpeta) if os.path.exists(os.path.join(carpeta, "__init__.py")) else None
    if arriba:
        os.chdir(arriba)
    sys.path.append(os.path.join(RAIZ, "app"))
    import pruebas  # noqa: F401   desde aqui la carpeta personal es una de mentira (ver app/pruebas/__init__.py)
    todas = list(_sueltas(unittest.TestLoader().discover(carpeta, pattern=archivo, top_level_dir=arriba)))
    r = unittest.TextTestRunner(verbosity=0).run(unittest.TestSuite(todas[i::n]))
    with open(destino, "w", encoding="utf-8") as f:
        json.dump({"corridas": r.testsRun, "hay": len(todas), "saltadas": [motivo for _, motivo in r.skipped]}, f)
    return 0 if r.wasSuccessful() else 1


def correr_pruebas(rutas, juntos=JUNTOS):
    """Un Resultado por archivo. Comprueba que ninguna prueba se quede sin correr."""
    with tempfile.TemporaryDirectory() as tmp:
        def una(tarea):
            ruta, i, n, k = tarea
            destino = os.path.join(tmp, f"{k}.json")
            codigo, salida = _correr([sys.executable, "-B", os.path.abspath(__file__), "--parte", ruta, str(i), str(n), destino])
            try:
                with open(destino, encoding="utf-8") as f:
                    cuenta = json.load(f)
            except (OSError, ValueError):
                cuenta = {"corridas": 0, "hay": -1, "saltadas": []}
            return ruta, codigo, salida, cuenta

        tareas = [(ruta, i, n) for ruta in rutas for n in [partes_de(ruta)] for i in range(n)]
        with ThreadPoolExecutor(juntos) as hilos:
            partes = list(hilos.map(una, [(*t, k) for k, t in enumerate(tareas)]))
    resultados = []
    for ruta in rutas:
        mias = [p for p in partes if p[0] == ruta]
        corridas, hay = sum(p[3]["corridas"] for p in mias), max(p[3]["hay"] for p in mias)
        fallos = [p[2] for p in mias if p[1]]
        if not fallos and (corridas != hay or not hay):
            fallos = [f"corrieron {corridas} pruebas de {hay}"]
        resultados.append(Resultado(os.path.relpath(ruta, RAIZ) if ruta.startswith(RAIZ) else ruta, not fallos, "\n".join(fallos), corridas,
                                    [m for p in mias for m in p[3]["saltadas"]]))
    return resultados


def main(filtros):
    inicio = time.time()
    rutas = archivos_de_pruebas(filtros=filtros)
    if not rutas:
        print("Ningun archivo de pruebas coincide.")
        return 1
    with ThreadPoolExecutor(3) as hilos:
        lint = [hilos.submit(f) for f in (revisar_python, revisar_js, revisar_piezas)]
        resultados = [x.result() for x in lint] + correr_pruebas(rutas)
    malos = [r for r in resultados if not r.bien]
    for r in resultados:
        print(f"{'bien ' if r.bien else 'FALLA'}  {r.nombre}" + (f"  ({r.pruebas})" if r.pruebas else ""))
        for motivo in r.saltadas:
            print(f"       saltada: {motivo}")
    for r in malos:
        print(f"\n===== {r.nombre}\n{r.detalle}")
    total = sum(r.pruebas for r in resultados)
    print(f"\n{total} pruebas, {len(malos)} fallos, {time.time() - inicio:.0f} s")
    return 1 if malos else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--parte"]:
        sys.exit(correr_parte(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
