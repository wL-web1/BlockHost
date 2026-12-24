"""Revisa todo BlockDeck con un solo comando: linter, JavaScript y todas las pruebas a la vez.

    python build/revisar.py                 todo
    python build/revisar.py pareo motor     solo las pruebas cuyo archivo contenga esas palabras (mas el linter)

Sale con 0 si todo esta bien y con 1 si algo falla. Necesita: pip install -r build/piezas.txt (y Node para el JavaScript).
"""
import configparser
import faulthandler
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
POR_PARTE = 6            # pruebas que corre cada proceso; un archivo pide otra cosa con "# revisar: 1 por proceso" al principio
VARIABLE_LIMITE = "BLOCKHOST_PRUEBA_LIMITE_S"          # otro limite por prueba, en segundos (el normal esta en pytest.ini)
GRACIA_S = 5             # si ni el hilo que corta puede correr (una expresion regular eterna no suelta Python), corta faulthandler
LIMITE_S = 600           # las pantallas tardan si la PC esta ocupada; un proceso de pruebas colgado cuenta como fallo
JUNTOS = max(2, min(16, (os.cpu_count() or 4) * 2 // 3))


class Resultado:
    def __init__(self, nombre, bien, detalle="", pruebas=0, saltadas=(), lentas=()):
        self.nombre, self.bien, self.detalle, self.pruebas = nombre, bien, detalle, pruebas
        self.saltadas = sorted(set(saltadas))      # los motivos, sin repetir
        self.lentas = sorted(lentas)               # las que pasaron de la mitad del limite


def _matar_con_hijos(pid):
    """Tambien los programas que abrio: en Windows, matar al padre los deja vivos."""
    import psutil
    try:
        padre = psutil.Process(pid)
        todos = [*padre.children(recursive=True), padre]
    except psutil.Error:
        return
    for p in todos:
        try:
            p.kill()
        except psutil.Error:
            pass


def _correr(orden, cwd=RAIZ, limite=LIMITE_S):
    """La salida va a un archivo: por una tuberia, si un hijo del que se corto la tiene abierta, Windows espera para siempre."""
    with tempfile.TemporaryFile() as salida:
        # sin entrada: en Windows, un Python que hereda una que otro esta leyendo no llega a arrancar
        p = subprocess.Popen(orden, cwd=cwd, stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT)
        try:
            codigo, aviso = p.wait(limite), ""
        except subprocess.TimeoutExpired:
            _matar_con_hijos(p.pid)
            codigo, aviso = 1, f"tardo mas de {limite} s\n"
            p.wait(GRACIA_S)
        salida.seek(0)
        return codigo, (aviso + salida.read().decode("utf-8", "replace")).strip()


def _pide(ruta, que):
    """El numero de "# revisar: 240 s por prueba" o "# revisar: 1 por proceso" en las primeras lineas del archivo, o None."""
    with open(ruta, encoding="utf-8") as f:
        m = re.search(rf"^# revisar: ([1-9]\d*) {que}$", "".join(f.readlines()[:5]), re.M)
    return int(m.group(1)) if m else None


def limite_por_prueba(ruta=None):
    """Segundos que puede tardar una prueba: los que pida su archivo o los de pytest.ini (conftest.py usa esto mismo con pytest)."""
    propio = _pide(ruta, "s por prueba") if ruta else None
    if propio:
        return propio
    ini = configparser.ConfigParser()
    ini.read(os.path.join(RAIZ, "pytest.ini"), encoding="utf-8")
    return float(os.environ.get(VARIABLE_LIMITE) or ini["pytest"]["timeout"])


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
    por_parte = _pide(ruta, "por proceso") or POR_PARTE
    return max(1, -(-len(re.findall(r"^\s+(?:async )?def test_", texto, re.M)) // por_parte))


def _sueltas(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _sueltas(t)
        else:
            yield t


class ConLimite(unittest.TextTestResult):
    """Corta el proceso si una prueba (o lo que se prepara entre dos) pasa del limite, y dice donde estaba cada hilo."""
    limite = 30.0

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._reloj, self._ultima, self._desde, self.lentas = None, "antes de la primera prueba", 0.0, []

    def _contar(self, que):
        self.soltar()
        self._ultima, self._desde = que, time.monotonic()
        self._reloj = threading.Timer(self.limite, self._cortar)
        self._reloj.daemon = True
        self._reloj.start()
        faulthandler.dump_traceback_later(self.limite + GRACIA_S, exit=True)

    def _cortar(self):
        print(f"\n{self._ultima}: tardo mas de {self.limite:g} s, asi que se corto. Donde estaba cada hilo:", file=sys.stderr, flush=True)
        faulthandler.dump_traceback(all_threads=True)
        _matar_con_hijos(os.getpid())

    def soltar(self):
        if self._reloj:
            self._reloj.cancel()
        faulthandler.cancel_dump_traceback_later()

    def startTestRun(self):
        super().startTestRun()
        self._contar(self._ultima)

    def startTest(self, prueba):
        super().startTest(prueba)
        self._contar(prueba.id())

    def stopTest(self, prueba):
        tardo = time.monotonic() - self._desde
        if tardo > self.limite / 2:
            self.lentas.append(f"{prueba.id()}: {tardo:.0f} s")
        super().stopTest(prueba)
        self._contar(f"despues de {prueba.id()}")

    def stopTestRun(self):
        super().stopTestRun()
        self.soltar()


def correr_parte(ruta, i, n, destino):
    """(proceso hijo) Corre las pruebas i, i+n, i+2n... del archivo y anota en `destino` cuantas corrieron y cuantas hay."""
    carpeta, archivo = os.path.split(ruta)
    arriba = os.path.dirname(carpeta) if os.path.exists(os.path.join(carpeta, "__init__.py")) else None
    if arriba:
        os.chdir(arriba)
    sys.path.append(os.path.join(RAIZ, "app"))
    import pruebas  # noqa: F401   desde aqui la carpeta personal es una de mentira (ver app/pruebas/__init__.py)
    todas = list(_sueltas(unittest.TestLoader().discover(carpeta, pattern=archivo, top_level_dir=arriba)))
    ConLimite.limite = limite_por_prueba(ruta)
    r = unittest.TextTestRunner(verbosity=0, resultclass=ConLimite).run(unittest.TestSuite(todas[i::n]))
    with open(destino, "w", encoding="utf-8") as f:
        json.dump({"corridas": r.testsRun, "hay": len(todas), "saltadas": [motivo for _, motivo in r.skipped], "lentas": r.lentas}, f)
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
                cuenta = {"corridas": 0, "hay": -1, "saltadas": [], "lentas": []}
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
                                    [m for p in mias for m in p[3]["saltadas"]], [x for p in mias for x in p[3]["lentas"]]))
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
        for lenta in r.lentas:
            print(f"       lenta: {lenta}")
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
