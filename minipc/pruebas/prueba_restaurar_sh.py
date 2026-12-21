"""restaurar.sh con systemctl de mentira: si falla a mitad, el mundo de antes vuelve y el servidor se prende."""
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "restaurar.sh")
BASH = next((b for b in (r"C:\Program Files\Git\bin\bash.exe", "/bin/bash", "/usr/bin/bash") if os.path.exists(b)), None)
NOMBRE = "novamc-2026-01-02_0304.tar.gz"
MENTIRA = {
    "systemctl": 'echo "$1" >>"$CASA/ordenes"\ncase "$1" in is-active) [ "$(cat "$CASA/estado")" = on ];;\n'
                 'stop) echo off >"$CASA/estado"; [ -z "$FALLA_STOP" ];; start) echo on >"$CASA/estado";; esac\n',
    "sudo": 'shift 2\nexec "$@"\n', "chown": "exit 0\n", "id": "exit 0\n", "sync": "exit 0\n", "python3": "exit 1\n",
    "mv": 'case "$1" in *.restaurar-*) if [ -n "$FALLA_MV" ]; then mkdir -p "$2"; exit 1; fi;; esac\nexec /usr/bin/mv "$@"\n',
}


@unittest.skipUnless(BASH, "sin bash")
class PruebaRestaurarSh(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, True)
        self.casa = os.path.join(self.raiz, "ana")
        self.srv = os.path.join(self.casa, "minecraft-server")
        self.bin = os.path.join(self.raiz, "bin")
        for c in (self.srv, self.bin, os.path.join(self.casa, "respaldos")):
            os.makedirs(c)
        for n, t in MENTIRA.items():
            self.escribir(os.path.join(self.bin, n), "#!/bin/bash\n" + t)
            os.chmod(os.path.join(self.bin, n), 0o755)
        self.escribir(os.path.join(self.srv, "server.properties"), "level-name=Mi mundo\n")
        self.escribir(os.path.join(self.srv, "Mi mundo", "level.dat"), "del respaldo")
        with tarfile.open(os.path.join(self.casa, "respaldos", NOMBRE), "w:gz") as t:
            t.add(self.srv, "minecraft-server")
        self.escribir(os.path.join(self.srv, "Mi mundo", "level.dat"), "de ahora")
        self.escribir(os.path.join(self.casa, "estado"), "on")

    @staticmethod
    def escribir(ruta, texto):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)

    def leer(self, *partes):
        with open(os.path.join(self.casa, *partes), encoding="utf-8") as f:
            return f.read().strip()

    @staticmethod
    def en_bash(ruta):
        return ("/" + ruta[0].lower() + ruta[2:]).replace("\\", "/") if os.name == "nt" else ruta

    def restaurar(self, **entorno):
        raiz = self.en_bash(self.raiz)
        with open(SCRIPT, encoding="utf-8") as f:
            texto = f.read().replace("/home/", raiz + "/")          # el usuario "ana" vive en la carpeta temporal
        self.escribir(os.path.join(self.raiz, "restaurar.sh"), f'export PATH="{raiz}/bin:$PATH"\n' + texto)
        r = subprocess.run([BASH, f"{raiz}/restaurar.sh", f"{raiz}/ana/respaldos/{NOMBRE}"], capture_output=True, encoding="utf-8", timeout=60,
                           env={**os.environ, "CASA": raiz + "/ana", **entorno})
        self.assertEqual([n for n in os.listdir(self.casa) if n.startswith(".restaurar")], [], r.stdout + r.stderr)
        return r.returncode, r.stdout + r.stderr

    def apartados(self):
        return [n for n in os.listdir(self.srv) if "-antes-de-restaurar-" in n]

    def test_bien(self):
        codigo, salida = self.restaurar()
        self.assertEqual(codigo, 0, salida)
        self.assertEqual((self.leer("minecraft-server", "Mi mundo", "level.dat"), self.leer("estado")), ("del respaldo", "on"))
        self.assertEqual(self.leer("minecraft-server", self.apartados()[0], "level.dat"), "de ahora")

    def test_si_falla_a_mitad_vuelve_el_mundo_y_se_prende(self):
        for estado in ("on", "off"):
            for falla in ("FALLA_STOP", "FALLA_MV"):
                with self.subTest(estado=estado, falla=falla):
                    self.escribir(os.path.join(self.casa, "estado"), estado)
                    codigo, salida = self.restaurar(**{falla: "1"})
                    self.assertNotEqual(codigo, 0)
                    self.assertIn("Quedó el de antes.", salida)
                    self.assertEqual((self.leer("minecraft-server", "Mi mundo", "level.dat"), self.leer("estado")), ("de ahora", estado))
                    self.assertEqual((os.listdir(os.path.join(self.srv, "Mi mundo")), self.apartados()), (["level.dat"], []))

    def test_un_respaldo_danado_ni_apaga(self):
        ruta = os.path.join(self.casa, "respaldos", NOMBRE)
        with open(ruta, "r+b") as f:
            f.truncate(os.path.getsize(ruta) // 2)
        self.assertNotEqual(self.restaurar()[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.casa, "ordenes")))
        self.assertEqual(self.leer("minecraft-server", "Mi mundo", "level.dat"), "de ahora")


if __name__ == "__main__":
    unittest.main()
