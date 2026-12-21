"""Llena el Modrinth de mentira (modrinth/sitecustomize.py) y lo conecta con una prueba."""
import importlib.util
import io
import json
import os
import shutil
import tempfile
import urllib.request
import zipfile
from unittest import mock

AQUI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modrinth")
_spec = importlib.util.spec_from_file_location("modrinth_falso", os.path.join(AQUI, "sitecustomize.py"))
modrinth = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modrinth)


def jar(archivos):
    """bytes de un .jar con esos archivos ({nombre: texto o dict})."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, t in archivos.items():
            z.writestr(n, t if isinstance(t, (str, bytes)) else json.dumps(t))
    return b.getvalue()


def de_fabric(ident, version="1.0", pide=()):
    return jar({"fabric.mod.json": {"schemaVersion": 1, "id": ident, "version": version, "name": ident.capitalize(), "depends": {"minecraft": "*", **{p: "*" for p in pide}}}})


def de_paper(ident, version="1.0", pide=()):
    return jar({"plugin.yml": f"name: {ident}\nversion: '{version}'\nmain: x.Y\ndepend: [{', '.join(pide)}]\n"})


class Tienda:
    """`with`-menos: se conecta en el setUp y se quita sola al acabar la prueba."""

    def __init__(self, prueba, mc="1.21.1"):
        self.carpeta, self.mc, self.proyectos = tempfile.mkdtemp(), mc, {}
        prueba.addCleanup(shutil.rmtree, self.carpeta, True)
        for p in (mock.patch.dict(os.environ, {"MODRINTH_FALSO": self.carpeta, "PYTHONPATH": AQUI}), mock.patch.object(urllib.request, "urlopen", modrinth.urlopen)):
            p.start()
            prueba.addCleanup(p.stop)
        self._guardar()

    def _guardar(self):
        with open(os.path.join(self.carpeta, "proyectos.json"), "w", encoding="utf-8") as f:
            json.dump(list(self.proyectos.values()), f)

    def publicar(self, slug, version="1.0", datos=None, pide=(), choca=(), loaders=("fabric",), mc=None, tipo="mod", categorias=(), clase="release", fecha=None, archivo=None):
        p = self.proyectos.setdefault(slug, {"id": "P" + slug.replace("-", "")[:14], "slug": slug, "title": slug.capitalize(), "project_type": tipo, "categorias": list(categorias),
                                             "server_side": "required", "client_side": "optional", "versiones": []})
        datos = datos if datos is not None else (de_paper if tipo == "plugin" else de_fabric)(slug, version, pide)
        archivo = archivo or f"{slug}-{version}.jar"
        with open(os.path.join(self.carpeta, archivo), "wb") as f:
            f.write(datos)
        fila = lambda s, como: {"project_id": self.proyectos[s]["id"], "dependency_type": como}
        p["versiones"].insert(0, {"id": f"V{len(self.proyectos):03d}{len(p['versiones']):03d}", "project_id": p["id"], "version_number": version, "version_type": clase, "loaders": list(loaders),
                                  "game_versions": [mc or self.mc], "date_published": fecha or f"2026-01-{len(p['versiones']) + 1:02d}T00:00:00Z",
                                  "dependencies": [fila(s, "required") for s in pide] + [fila(s, "incompatible") for s in choca],
                                  "files": [{"primary": True, "url": f"{modrinth.CDN}{p['id']}/{archivo}", "filename": archivo,
                                             "hashes": {h: modrinth.huella(datos, h) for h in ("sha1", "sha512")}}]})
        self._guardar()
        return archivo

    def danar(self, archivo):
        with open(os.path.join(self.carpeta, archivo), "ab") as f:
            f.write(b"x")
