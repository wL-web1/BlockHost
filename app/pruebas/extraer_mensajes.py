"""Saca de app/*.py y minipc/*.py los textos que ve la persona (errores, avisos, titulos, pasos del instalador...).

    cd app && python pruebas/extraer_mensajes.py             # todos
    cd app && python pruebas/extraer_mensajes.py --faltan    # los que no tienen traduccion en algun idioma

`mensajes()` -> [(archivo, linea, texto)]: lo que va entre llaves (o con %s, %d) sale como "7", y un texto con
`"a" if x else "b"` sale una vez por cada caso. Se queda con todo lo que parece una frase; lo que no es para la
persona (registro, comandos, regex, comparaciones) se descarta por donde esta escrito o por NO_SON.
"""
import ast
import glob
import itertools
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
CARPETAS = ("app", "minipc")

# lo que se pasa a estas funciones es del registro, de una regex o del sistema, no de la persona
NO_LEER = {"anotar", "_anotar", "log", "log_error", "compile", "search", "match", "fullmatch", "findall", "finditer", "sub", "subn",
           "startswith", "endswith", "getheader", "send_header", "add_argument", "ArgumentParser", "Request", "split", "strip",
           "cambiar", "entrar_durmiendo", "despertar", "HuellaCambiada", "ErrorProtocolo", "leer_json", "OpenKey", "getenv", "anclas", "trozo"}
# comandos que se mandan a otro programa
ORDEN = {"ejecutar", "root", "ejecutar_real", "_rcon", "cmd", "correr", "run", "Popen", "json_remoto", "write", "join", "isfile"}
# textos que no son frases para la persona aunque lo parezcan
NO_SON = [re.compile(p) for p in (
    r"^(Proton Drive|Mi unidad|My Drive|Meu Drive)$",          # carpetas de la nube
    r"^\s*(sh|sudo|systemctl|python3|cd|set|if|for|mv|cp|rm|kill|renice|bash|mkdir|env|netsh|Get-|Start-|say|ban|execute|tellraw|"
    r"whitelist|gamerule|kick|printf|setsid|DEBIAN|ufw|INPUT|mspt|x64)\b",
    r"&&|\$\(|\$\{?[A-Za-z_]|2>/dev/null|\[Unit\]|\[Service\]|\[Desktop Entry\]|^#|</?\w+>|\{q\(|^=====|Remove-Item",
    r"^(BlockDeck|Mozilla|Java)/|https?://\S+$|^[A-Z]:\\|^/|\.(exe|py|tar\.gz|service|json|jar|zip)$",
    r"^[A-Z][A-Za-z]+(-[A-Za-z]+)+$",                       # cabeceras: Content-Type
    r"^(incorrect password|try again)$",                    # lo que contesta sudo
    r"^(espera|ocupado)$|^(active|inactive|failed) \(",          # codigos entre PCs y estados de systemd
    r"NOPASSWD:|^(rich-rule=)?rule family=|^source address=|^(text|image|application)/|max-age=|^Block(Host|Deck) (Minecraft|Agente|otra casa|consola interna|respaldos$|\()|^Uso: |tipo NBT|^varint ",
    r"^\s*\W*(CPU|RAM|Temperatura max|Disco|Red|Reparto|Log|Mods|MOTD|TPS|EN LINEA|FUERA DE LINEA)\b.*[:|(]",
)]
# privacidad.py: lo que busca en los registros. reporte.py: el archivo que lee quien ayuda (siempre en espanol)
SIN_MENSAJES = {"privacidad.py", "reporte.py"}
INFORMES = {"imprimir", "imprimir_jugadores"}            # el informe de novamc.py en la terminal: solo numeros y nombres tecnicos
PALABRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,}")
CLAVES = {"mensaje", "error", "titulo", "detalle", "texto", "aviso", "nota", "para", "confirmar"}


def _constantes(arbol):
    """NOMBRE = "texto" del modulo, para armar los mensajes que las usan."""
    return {n.targets[0].id: n.value.value for n in arbol.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Constant)
            and isinstance(n.value.value, str)}


def _variantes(n, fijas):
    """Los textos que puede dar una expresion ("7" = algo que no se sabe), o None si no es un texto."""
    if isinstance(n, ast.Constant):
        return [n.value] if isinstance(n.value, str) else None
    if isinstance(n, ast.JoinedStr):
        trozos = [_variantes(v, fijas) or ["7"] for v in n.values]
        return ["".join(p) for p in itertools.islice(itertools.product(*trozos), 12)]
    if isinstance(n, ast.FormattedValue):
        v = _variantes(n.value, fijas)
        return v if v and isinstance(n.value, (ast.Name, ast.IfExp)) else ["7"]
    if isinstance(n, ast.Name):
        return [fijas[n.id]] if n.id in fijas else None
    if isinstance(n, ast.IfExp):
        a, b = _variantes(n.body, fijas), _variantes(n.orelse, fijas)
        return (a or ["7"]) + (b or ["7"]) if a or b else None
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a, b = _variantes(n.left, fijas), _variantes(n.right, fijas)
        return [x + y for x in (a or ["7"]) for y in (b or ["7"])][:12] if a or b else None
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
        v = _variantes(n.left, fijas)
        return [re.sub(r"%[sd]", "7", t) for t in v] if v else None
    return None


def _es_frase(t, clave=False):
    if any(p.search(t) for p in NO_SON):
        return False
    palabras = PALABRA.findall(t)
    if len(palabras) >= 2:
        return " " in t.strip()
    return bool(palabras) and (clave or t[-1:] == ".")


def _del_archivo(ruta):
    with open(ruta, encoding="utf-8") as f:
        arbol = ast.parse(f.read())
    fijas, res = _constantes(arbol), []
    docs = {id(n.body[0].value) for n in ast.walk(arbol)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}

    def mirar(n, clave=False):
        if id(n) in docs or isinstance(n, ast.Compare) or getattr(n, "name", "") in INFORMES:
            return
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "EN_MINECRAFT" for t in n.targets):          # lo leen los jugadores en su juego, ya en cada idioma
            return
        if isinstance(n, ast.Call):
            f = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            if (f in NO_LEER or f in ORDEN) and not (f == "log" and ruta.endswith("respaldo.py")):      # ese registro sale en Respaldos
                return
        textos = _variantes(n, fijas) if not isinstance(n, ast.Name) else None
        if textos is not None:
            res.extend((n.lineno, t) for t in textos if _es_frase(t, clave))
            _dentro(n)
            return
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                mirar(v, isinstance(k, ast.Constant) and k.value in CLAVES)
            return
        for h in ast.iter_child_nodes(n):
            mirar(h)

    def _dentro(n):
        """Dentro de un texto armado puede haber otro: `"No se pudo: " + (err or "sin respuesta")`."""
        if isinstance(n, (ast.JoinedStr, ast.BinOp, ast.IfExp)):
            for h in ast.iter_child_nodes(n):
                if _variantes(h, fijas) is None:
                    mirar(h)
                else:
                    _dentro(h)
        elif isinstance(n, ast.FormattedValue):
            mirar(n.value)

    mirar(arbol)
    return res


def _del_shell(ruta):
    """Lo que imprimen los .sh con echo ($VARIABLE sale como "7")."""
    with open(ruta, encoding="utf-8") as f:
        return [(n, re.sub(r"\$\(.*?\)(?=[. ]|$)|\$\w+", "7", t)) for n, linea in enumerate(f, 1)
                for t in re.findall(r'\becho "((?:\$\([^)]*\)|[^"])+)"', linea)]


def mensajes():
    res = [("minipc/" + os.path.basename(ruta), linea, texto) for ruta in sorted(glob.glob(os.path.join(RAIZ, "minipc", "*.sh")))
           for linea, texto in _del_shell(ruta)]
    for carpeta in CARPETAS:
        for ruta in sorted(glob.glob(os.path.join(RAIZ, carpeta, "*.py"))):
            if os.path.basename(ruta) in SIN_MENSAJES:
                continue
            vistos = set()
            for linea, texto in _del_archivo(ruta):
                if texto not in vistos:
                    vistos.add(texto)
                    res.append((carpeta + "/" + os.path.basename(ruta), linea, texto))
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    lista = mensajes()
    if "--faltan" in sys.argv:
        sys.path.insert(0, AQUI)
        import extraer_textos
        faltan = {i: set(extraer_textos.sin_traduccion([t for _, _, t in lista], i)) for i in extraer_textos.traducidos()}
        lista = [(a, n, t + "   (falta: " + ", ".join(i for i in faltan if t in faltan[i]) + ")") for a, n, t in lista if any(t in f for f in faltan.values())]
    for archivo, linea, texto in lista:
        print(f"{archivo}:{linea}: {texto!r}")
