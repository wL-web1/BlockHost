"""Un Modrinth de mentira en una carpeta. Python carga este archivo solo si esta en PYTHONPATH, asi que sirve tambien
para los programas que abre BlockDeck. La carpeta la dice MODRINTH_FALSO (ver tienda.py); nada sale a internet."""
import hashlib
import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request

CDN = "https://cdn.modrinth.com/data/"


def _sirve(v, q):
    loaders, versiones = (json.loads(q.get(k, ["[]"])[0]) for k in ("loaders", "game_versions"))
    return (not loaders or set(loaders) & set(v["loaders"])) and (not versiones or set(versiones) & set(v["game_versions"]))


def _buscar(proyectos, q):
    def cumple(p, grupo):
        datos = {"categories": {x for v in p["versiones"] for x in v["loaders"]} | set(p["categorias"]), "versions": {x for v in p["versiones"] for x in v["game_versions"]},
                 "project_type": {p["project_type"]}, "server_side": {p["server_side"]}}
        return any(valor in datos[clave] for clave, valor in (x.split(":", 1) for x in grupo))
    grupos = json.loads(q["facets"][0])
    return {"hits": [{**{k: p[k] for k in ("slug", "title", "server_side", "client_side")}, "project_id": p["id"], "downloads": 1, "description": "", "author": "yo"}
                     for p in proyectos if all(cumple(p, g) for g in grupos)]}


def _versiones_por_huella(proyectos, cuerpo, ruta):
    res = {}
    for p in proyectos:
        for v in p["versiones"]:
            h = v["files"][0]["hashes"][cuerpo["algorithm"]]
            if h in cuerpo["hashes"]:
                sirven = [x for x in p["versiones"] if set(cuerpo.get("loaders", x["loaders"])) & set(x["loaders"])
                          and set(cuerpo.get("game_versions", x["game_versions"])) & set(x["game_versions"])]
                if not sirven:
                    continue
                res[h] = max(sirven, key=lambda x: x["date_published"]) if ruta.endswith("/update") else v
    return res


def contestar(url, datos):
    carpeta = os.environ["MODRINTH_FALSO"]
    if url.startswith(CDN):
        with open(os.path.join(carpeta, os.path.basename(urllib.parse.unquote(url))), "rb") as f:
            return f.read()
    with open(os.path.join(carpeta, "proyectos.json"), encoding="utf-8") as f:
        proyectos = json.load(f)
    partes = urllib.parse.urlsplit(url)
    ruta, q = partes.path.replace("/v2", "", 1), urllib.parse.parse_qs(partes.query)
    if partes.hostname != "api.modrinth.com":
        raise urllib.error.HTTPError(url, 404, "no", {}, None)
    if ruta == "/search":
        return json.dumps(_buscar(proyectos, q)).encode()
    if ruta.startswith("/version_files"):
        return json.dumps(_versiones_por_huella(proyectos, json.loads(datos), ruta)).encode()
    if ruta == "/projects":
        return json.dumps([{k: p[k] for k in ("id", "server_side")} for p in proyectos if p["id"] in json.loads(q["ids"][0])]).encode()
    trozos = ruta.strip("/").split("/")
    if trozos[0] == "version":
        return json.dumps(next(v for p in proyectos for v in p["versiones"] if v["id"] == trozos[1])).encode()
    p = next((p for p in proyectos if trozos[1] in (p["id"], p["slug"])), None)
    if p is None:
        raise urllib.error.HTTPError(url, 404, "no", {}, None)
    return json.dumps([v for v in p["versiones"] if _sirve(v, q)] if trozos[-1] == "version" else {k: p[k] for k in ("id", "slug", "title")}).encode()


def urlopen(req, data=None, timeout=None, **_):
    url = req if isinstance(req, str) else req.full_url
    return io.BytesIO(contestar(url, data if isinstance(req, str) else req.data))


def huella(datos, cual="sha512"):
    return hashlib.new(cual, datos).hexdigest()


if os.environ.get("MODRINTH_FALSO"):
    urllib.request.urlopen = urlopen
