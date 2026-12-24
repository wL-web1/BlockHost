"""Pruebas de activar_remoto.activar() con una sesion falsa que registra los comandos (sin red ni SSH reales).

    python -B -m unittest discover -s app/pruebas -p "prueba_activar_remoto.py"
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import activar_remoto as A  # noqa: E402

CASA = "/home/ana"
EXE = CASA + "/.local/share/BlockDeck/app/BlockDeck"
HUELLAS = {"BlockDeck-linux-x86_64.tar.gz": "a" * 64, "BlockDeck-linux-arm64.tar.gz": "b" * 64}
CODIGO = {"codigo": "123456", "nombre": "minipc", "expira_s": 300, "puerto": 25591, "huella": "ab"}


class FalsaSesion:
    host = "192.168.1.50"
    usuario = "ana"

    def __init__(self, arch="x86_64", version_remota="1.1.0", descarga_ok=True, codigos=None, root_res=None):
        self.cmds, self.roots, self.subidas = [], [], []
        self.arch, self.version_remota, self.descarga_ok = arch, version_remota, descarga_ok
        self.codigos = list(codigos if codigos is not None else [(0, json.dumps(CODIGO), "")])
        self.root_res = root_res or (0, json.dumps({"ok": True}), "")

    def ejecutar(self, comando, entrada=None, timeout=60):
        self.cmds.append(comando)
        if "uname -m" in comando:
            return 0, self.arch + "\n", ""
        if "echo $HOME" in comando:
            return 0, CASA + "\n", ""
        if comando.rstrip().endswith("--version"):
            return (0, self.version_remota + "\n", "") if self.version_remota else (127, "", "no existe")
        if "sha256sum -c" in comando or "tar -xzf" in comando:
            return (0, "", "") if self.descarga_ok else (1, "", "sha256sum: FALLO")
        if "--codigo --json" in comando:
            return self.codigos.pop(0) if len(self.codigos) > 1 else self.codigos[0]
        return 0, "", ""

    def root(self, comando, extra="", timeout=60):
        self.roots.append(comando)
        return self.root_res

    def escribir_bytes(self, ruta, datos, modo=None):
        self.subidas.append((ruta, datos))


def activar(s, emparejar=None, **kw):
    emparejar = emparejar or (lambda ip, puerto, codigo: {"ok": True, "id": "a" * 32, "nombre": "minipc"})
    with mock.patch.object(A, "_dormir", lambda s: None):
        return A.activar(s, "1.2.0", "dueno/Repo", emparejar=emparejar, **{"huellas": lambda v: HUELLAS, **kw})


class PruebaActivarRemoto(unittest.TestCase):
    def descargas(self, s):
        return [c for c in s.cmds if "releases/download" in c]

    def test_quien_ya_lo_tenia_como_blockhost_sigue_en_su_carpeta(self):
        s = FalsaSesion()
        ejecutar = s.ejecutar
        s.ejecutar = lambda c, *a, **k: (0, "vieja\n", "") if "echo vieja" in c else ejecutar(c, *a, **k)
        self.assertTrue(activar(s)["ok"])
        self.assertIn("D=/home/ana/.local/share/BlockHost;", self.descargas(s)[0].replace("'\"'\"'", ""))
        self.assertIn("/home/ana/.local/share/BlockHost/app/BlockDeck", s.roots[0])

    def test_arch_x86(self):
        s = FalsaSesion("x86_64")
        activar(s)
        self.assertIn("BlockDeck-linux-x86_64.tar.gz", self.descargas(s)[0])

    def test_arch_arm(self):
        for arch in ("aarch64", "arm64"):
            s = FalsaSesion(arch)
            activar(s)
            self.assertIn("BlockDeck-linux-arm64.tar.gz", self.descargas(s)[0])

    def test_arch_no_compatible(self):
        s = FalsaSesion("armv7l")
        r = activar(s)
        self.assertEqual(r, {"ok": False, "error": "BlockDeck todavía no funciona en este tipo de PC."})
        self.assertEqual(s.roots, [])
        self.assertEqual(self.descargas(s), [])

    def test_descarga_verifica_sha(self):
        s = FalsaSesion(descarga_ok=False)
        r = activar(s)
        self.assertFalse(r["ok"])
        self.assertIn("descargar", r["error"])
        self.assertEqual(s.roots, [])                       # nada instalado
        c = self.descargas(s)[0]
        self.assertIn("https://github.com/dueno/Repo/releases/download/v1.2.0/BlockDeck-linux-x86_64.tar.gz", c)
        self.assertIn("curl -fsSL", c)
        self.assertIn("wget -q", c)
        self.assertIn("H=" + "a" * 64, c)                    # la huella viene de la firma, no de internet
        self.assertNotIn(".sha256", c)
        # se verifica antes de tocar la copia fija
        self.assertLess(c.index("sha256sum -c"), c.index('mv "$T/x/BlockDeck"'))
        self.assertLess(c.index("tar -xzf"), c.index('mv "$T/x/BlockDeck"'))

    def test_sin_firma_buena_no_se_instala(self):
        def mala(version):
            raise ValueError("no tiene la firma")
        s = FalsaSesion()
        self.assertEqual(activar(s, huellas=mala), {"ok": False, "error": "no tiene la firma"})
        self.assertEqual((s.roots, self.descargas(s)), ([], []))

    def test_no_descarga_si_misma_version(self):
        s = FalsaSesion(version_remota="1.2.0")
        r = activar(s)
        self.assertTrue(r["ok"])
        self.assertEqual(self.descargas(s), [])
        self.assertEqual(s.subidas, [])
        self.assertEqual(len(s.roots), 1)                   # aun asi se instala/da codigo

    def test_instalador_via_root(self):
        s = FalsaSesion()
        activar(s)
        self.assertEqual(s.roots, ["/usr/bin/python3 -I " + CASA + "/.local/share/BlockDeck/minipc/instalar_agente.py"
                                   " --instalar ana " + EXE])

    def test_ruta_con_espacios_citada(self):
        s = FalsaSesion()
        s.usuario = "ana"
        casa = "/home/ana maria"
        orig = s.ejecutar
        s.ejecutar = lambda c, entrada=None, timeout=60: (0, casa + "\n", "") if "echo $HOME" in c else orig(c, entrada, timeout)
        activar(s)
        self.assertIn("'/home/ana maria/.local/share/BlockDeck/minipc/instalar_agente.py'", s.roots[0])
        self.assertIn("'/home/ana maria/.local/share/BlockDeck/app/BlockDeck'", s.roots[0])

    def test_usuario_root_se_niega(self):
        s = FalsaSesion()
        s.usuario = "root"
        r = activar(s)
        self.assertEqual(r, {"ok": False, "error": "No entres como root. Usa tu usuario normal de esa PC."})
        self.assertEqual(s.roots, [])
        self.assertEqual(s.subidas, [])

    def test_clave_incorrecta(self):
        s = FalsaSesion(root_res=(1, "", "Sorry, try again.\nsudo: 1 incorrect password attempt"))
        r = activar(s)
        self.assertEqual(r, {"ok": False, "error": "La contraseña no es correcta."})
        self.assertFalse([c for c in s.cmds if "--codigo" in c])

    def test_empareja_al_final(self):
        s = FalsaSesion()
        llamadas = []

        def emp(ip, puerto, codigo):
            llamadas.append((ip, puerto, codigo))
            return {"ok": True, "id": "b" * 32, "nombre": "minipc"}
        r = activar(s, emp)
        self.assertEqual(llamadas, [("192.168.1.50", 25591, "123456")])
        self.assertEqual(r, {"ok": True, "codigo": "123456", "nombre": "minipc", "emparejada": True, "id": "b" * 32})

    def test_emparejar_falla_devuelve_codigo(self):
        s = FalsaSesion()
        r = activar(s, lambda ip, p, c: {"error": "No se pudo conectar con esa PC."})
        self.assertTrue(r["ok"])
        self.assertEqual(r["codigo"], "123456")
        self.assertFalse(r["emparejada"])
        self.assertNotIn("id", r)

    def test_reintenta_codigo(self):
        s = FalsaSesion(codigos=[(1, "", "no listo"), (0, json.dumps({"error": "x"}), ""), (0, json.dumps(CODIGO), "")])
        r = activar(s)
        self.assertEqual(r["codigo"], "123456")

    def test_codigo_nunca_llega(self):
        s = FalsaSesion(codigos=[(1, "", "no listo")])
        r = activar(s)
        self.assertFalse(r["ok"])
        self.assertIn("código", r["error"])

    def test_reactivar_no_duplica(self):
        s = FalsaSesion(version_remota="1.2.0")
        r1, r2 = activar(s), activar(s)
        self.assertTrue(r1["ok"] and r2["ok"])
        self.assertEqual(self.descargas(s), [])
        self.assertEqual(s.subidas, [])
        self.assertEqual(len(s.roots), 2)                   # el instalador es idempotente (Task 2)
        self.assertEqual(s.roots[0], s.roots[1])

    def test_paquete_local_se_sube(self):
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as f:
            f.write(b"datos")
        try:
            s = FalsaSesion()
            with mock.patch.dict(os.environ, {"BLOCKHOST_PAQUETE_LINUX": f.name}):
                activar(s)
            self.assertEqual(len(s.subidas), 1)
            self.assertEqual(s.subidas[0][1], b"datos")
            self.assertEqual(self.descargas(s), [])
            self.assertTrue([c for c in s.cmds if "tar -xzf" in c])
        finally:
            os.unlink(f.name)

    def test_sin_clave_en_comandos_ni_resultado(self):
        s = FalsaSesion()
        s._pw = "secreta"
        entradas, log = [], []
        orig = s.ejecutar
        s.ejecutar = lambda c, entrada=None, timeout=60: (entradas.append(entrada), orig(c, entrada, timeout))[1]
        r = activar(s, anotar=log.append)
        self.assertNotIn("secreta", json.dumps(r) + " ".join(s.cmds + s.roots + log))
        self.assertEqual([e for e in entradas if e], [])

    def test_error_de_sesion_no_se_escapa(self):
        class Rota(FalsaSesion):
            def root(self, comando, extra="", timeout=60):
                raise PermissionError("No hay sesion secreta")
        log = []
        r = activar(Rota(), anotar=log.append)
        self.assertEqual(r, {"ok": False, "error": "No se pudo preparar la PC del servidor. Prueba otra vez."})
        self.assertEqual(log, ["conectar con codigo: fallo PermissionError"])

        class RotaEjecutar(FalsaSesion):
            def ejecutar(self, comando, entrada=None, timeout=60):
                raise OSError("red")
        self.assertFalse(activar(RotaEjecutar())["ok"])


if __name__ == "__main__":
    unittest.main()
