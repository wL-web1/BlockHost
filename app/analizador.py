"""De lo que dijo el servidor a lo que paso, en palabras simples. Solo lee texto: ni archivos, ni red, ni ordenes.

`fuentes` es {"log": latest.log, "crash": crash-reports, "salida": journal o consola, "java": hs_err}, ya de este arranque.
"""
import re

from privacidad import limpiar
from reglas import CHAT, EJECUCION, MAX_LINEA, REGLAS, Regla  # noqa: F401  (Regla y EJECUCION: para las pruebas)

NIVELES = {"mal": 0, "aviso": 1, "info": 2}
MAXIMO = 8
# Forge escribe igual las dependencias opcionales, que no impiden prender
OPCIONALES = re.compile(r"Unsupported installed optional dependencies:\n(?:\tMod ID:[^\n]*\n?)+")
# (lo general, lo concreto que lo explica mejor)
SOBRA_SI = (
    ("mods_incompatibles", {"mod_falta", "mod_version", "mod_conflicto", "mod_cliente", "mod_java", "mod_loader", "mod_otra_version", "mod_danado", "danado_sin_nombre"}),
    ("danado_sin_nombre", {"mod_danado", "mod_no_es", "plugin_danado"}),
    ("mod_java", {"plugin_java"}),
)


def recortar(texto):
    return "\n".join(linea[:MAX_LINEA] for linea in texto.split("\n"))


def _limpio(texto):
    return OPCIONALES.sub("", "\n".join(linea for linea in recortar(texto).split("\n") if not CHAT.match(linea)))


def _aplicar(regla, texto, vistos):
    """Los problemas que esa regla ve en ese texto. `vistos`: {(id, titulo): problema}, los de las reglas de antes."""
    if not any(a in texto for a in regla.ancla):
        return []
    problemas = []
    for m in regla.patron.finditer(texto):
        titulo, explicacion, arreglo, *datos = regla.hacer(m)
        p = {"id": regla.id, "nivel": regla.nivel, "titulo": titulo, "texto": explicacion, "linea": limpiar(m.group(0).strip(), jugadores=False)[:240],
             **({"arreglo": arreglo} if arreglo else {}), **(datos[0] if datos else {})}
        antes = vistos.get((regla.id, titulo))
        if antes:          # lo mismo por culpa de otro: quitar solo al primero no lo arregla
            if antes.get("culpable") != p.get("culpable"):
                antes.pop("segura", None)
            continue
        vistos[regla.id, titulo] = p
        problemas.append(p)
        if not regla.varias:
            break
    return problemas


def _sin_repetir(problemas, texto):
    """Lo general sobra cuando ya hay una explicacion mas concreta."""
    ids = {p["id"] for p in problemas}
    sobran = {general for general, concretas in SOBRA_SI if ids & concretas}
    if "direccion_mala" in ids and "Address already in use" not in texto:
        sobran.add("puerto")          # Minecraft dice "FAILED TO BIND TO PORT" en los dos casos
    con_nombre = {p["id"] for p in problemas if p.get("culpable")}
    return [p for p in problemas if p["id"] not in sobran and not (p["id"] == "mod_cliente" and "mod_cliente" in con_nombre and not p.get("culpable"))]


def _lento(texto):
    veces = len(re.findall(r"Can't keep up!", texto))
    return [{"id": "lag", "nivel": "aviso", "titulo": "El servidor va lento",
             "texto": f"Se atrasó {veces} veces desde que prendió. Baja la distancia de visión, dale más RAM o prepara el mundo por adelantado."}] if veces >= 5 else []


def analizar(fuentes, tipo=None, resultado=""):
    """Los problemas conocidos, de la causa a las consecuencias. `tipo` es el del servidor (fabric, paper...). El chat no cuenta."""
    limpias = {k: _limpio(v) for k, v in fuentes.items() if v}
    todo = "\n".join(limpias.values())
    problemas, vistos = [], {}
    for r in sorted(REGLAS, key=lambda r: r.capa):
        if r.cargadores and tipo and tipo not in r.cargadores:
            continue
        problemas += _aplicar(r, todo if r.fuentes is None else "\n".join(limpias.get(f, "") for f in r.fuentes), vistos)
    problemas = _sin_repetir([_puerto_de_un_mod(p, todo) for p in problemas], todo) + _lento(todo)
    problemas.sort(key=lambda p: NIVELES[p["nivel"]])
    freno = [{"id": "freno", "nivel": "mal", "titulo": "El servidor se cayó varias veces seguidas y se quedó apagado",
              "texto": "Se quedó apagado para no caerse una y otra vez. Abajo está la causa probable. Cuando la arregles, toca Prender."}] if resultado == "start-limit-hit" else []
    return (freno + problemas)[:MAXIMO]


def _puerto_de_un_mod(p, todo):
    """Minecraft termino de prender y no se quejo de su puerto: el ocupado es el de un mod (mapas web, voz...)."""
    if p["id"] != "puerto" or "FAILED TO BIND TO PORT" in todo or "Done (" not in todo:
        return p
    return {**{k: v for k, v in p.items() if k != "arreglo"}, "id": "puerto_mod", "nivel": "aviso", "titulo": "Un mod o plugin no pudo abrir su puerto",
            "texto": "Otro programa ya usa el puerto que pide, por ejemplo el de un mapa web o el de voz. El servidor funciona, pero esa parte no. Cambia ese puerto en la configuración del mod o plugin."}


def sin_causa(crash):
    """El servidor se cayo y ninguna regla dice por que: lo que senala el informe de Minecraft o, si no, que no se sabe."""
    desc = re.search(r"^Description: .+$", crash, re.M)
    bloque = re.search(r"Suspected Mods?:([^\n]*(?:\n[ \t]{2,}[^\n]+)*)", crash)
    linea = {"linea": limpiar(desc.group(0).strip(), jugadores=False)[:240]} if desc else {}
    mods = [n.strip() for n, _ in re.findall(r"([^\n\t,:]+?) \(([\w\-.]+)\)", bloque.group(1))][:3] if bloque else []
    if mods:
        return {"id": "crash", "nivel": "mal", "titulo": "Minecraft se cerró de golpe", "texto": "Su informe dice que puede ser culpa de: " + ", ".join(mods) + ".", **linea,
                "arreglo": {"ir": "contenido/mods", "texto": "Ir a Mods"}}
    return {"id": "desconocido", "nivel": "aviso", "titulo": "Minecraft se cerró y no reconocemos la causa",
            "texto": "El registro no coincide con ningún problema que BlockHost conozca, así que no vamos a adivinar. Copia el informe y pégalo donde pidas ayuda: ya no lleva IPs ni contraseñas.", **linea}
