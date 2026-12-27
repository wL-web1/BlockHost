"""restaurar.sh con systemctl de mentira: si falla a mitad, el mundo de antes vuelve y el servidor se prende."""
import json
import os
import random
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

MINIPC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(MINIPC, "restaurar.sh")
BASH = next((b for b in (r"C:\Program Files\Git\bin\bash.exe", "/bin/bash", "/usr/bin/bash") if os.path.exists(b)), None)
NOMBRE = "novamc-2026-01-02_0304.tar.gz"
MENTIRA = {
    "systemctl": 'echo "$1" >>"$CASA/ordenes"\ncase "$1" in is-active) [ "$(cat "$CASA/estado")" = on ];;\n'
                 'stop) echo off >"$CASA/estado"; [ -z "$FALLA_STOP" ];; start) echo on >"$CASA/estado";; esac\n',
    "sudo": 'shift 2\nexec "$@"\n', "chown": "exit 0\n", "id": "exit 0\n", "sync": "exit 0\n", "flock": '[ -z "$OCUPADO" ]\n',
    "python3": 'case "$1" in */avance.py) exec "$PYTHON" "$RAIZ/avance.py" "$2" "$(cygpath -w "$3" 2>/dev/null || echo "$3")";; esac\nexit 1\n',
    "mv": 'a=("$@")\n[ "$1" != -T ] || shift\ncase "$1" in *.restaurar-*) if [ -n "$FALLA_MV" ]; then mkdir -p "$2"; exit 1; fi;; esac\nexec /usr/bin/mv "${a[@]}"\n',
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
        with open(os.path.join(self.srv, "Mi mundo", "region.mca"), "wb") as f:
            f.write(random.Random(1).randbytes(5 << 20))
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
                           env={**os.environ, "CASA": raiz + "/ana", "RAIZ": MINIPC, "PYTHON": self.en_bash(sys.executable), **entorno})
        self.assertEqual([n for n in os.listdir(self.casa) if n.startswith(".restaurar")], [], r.stdout + r.stderr)
        return r.returncode, r.stdout + r.stderr

    def apartados(self):
        return [n for n in os.listdir(self.srv) if "-antes-de-restaurar-" in n]

    def test_bien(self):
        codigo, salida = self.restaurar()
        self.assertEqual(codigo, 0, salida)
        self.assertEqual((self.leer("minecraft-server", "Mi mundo", "level.dat"), self.leer("estado")), ("del respaldo", "on"))
        self.assertEqual(self.leer("minecraft-server", self.apartados()[0], "level.dat"), "de ahora")
        cuenta = [json.loads(x.split(" ", 1)[1]) for x in salida.splitlines() if x.startswith("@@AVANCE ")]
        self.assertEqual(list(dict.fromkeys(c["paso"] for c in cuenta)), ["sacar", "apagar", "cambiar", "prender"], salida)
        pct = [c["pct"] for c in cuenta if c["paso"] == "sacar"]
        self.assertEqual((pct[0], pct[-1], pct), (0, 100, sorted(set(pct))))
        self.assertGreater(len(pct), 4)          # conforme se lee, no solo al final

    def test_si_estaba_apagado_sigue_apagado(self):
        self.escribir(os.path.join(self.casa, "estado"), "off")
        codigo, salida = self.restaurar()
        self.assertEqual((codigo, self.leer("estado")), (0, "off"), salida)
        self.assertEqual(self.leer("minecraft-server", "Mi mundo", "level.dat"), "del respaldo")

    def test_si_falla_a_mitad_vuelve_el_mundo_y_se_prende(self):
        for estado in ("on", "off"):
            for falla in ("FALLA_STOP", "FALLA_MV"):
                with self.subTest(estado=estado, falla=falla):
                    self.escribir(os.path.join(self.casa, "estado"), estado)
                    codigo, salida = self.restaurar(**{falla: "1"})
                    self.assertNotEqual(codigo, 0)
                    self.assertIn("Quedó el de antes.", salida)
                    self.assertEqual((self.leer("minecraft-server", "Mi mundo", "level.dat"), self.leer("estado")), ("de ahora", estado))
                    self.assertEqual((sorted(os.listdir(os.path.join(self.srv, "Mi mundo"))), self.apartados()), (["level.dat", "region.mca"], []))

    def test_un_respaldo_danado_ni_apaga(self):
        ruta = os.path.join(self.casa, "respaldos", NOMBRE)
        with open(ruta, "r+b") as f:
            f.truncate(os.path.getsize(ruta) // 2)
        self.assertNotEqual(self.restaurar()[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.casa, "ordenes")))
        self.assertEqual(self.leer("minecraft-server", "Mi mundo", "level.dat"), "de ahora")

    def test_paper_el_nether_y_el_end_tambien_vuelven_y_queda_una_sola_copia_de_antes(self):
        for dim in ("Mi mundo_nether", "Mi mundo_the_end"):
            self.escribir(os.path.join(self.srv, dim, "level.dat"), "de ahora")
        with tarfile.open(os.path.join(self.casa, "respaldos", NOMBRE), "w:gz") as t:
            self.escribir(os.path.join(self.raiz, "r", "Mi mundo", "level.dat"), "del respaldo")
            self.escribir(os.path.join(self.raiz, "r", "Mi mundo_nether", "level.dat"), "nether del respaldo")
            self.escribir(os.path.join(self.raiz, "r", "Mi mundo2", "level.dat"), "otro mundo")
            t.add(os.path.join(self.raiz, "r"), "minecraft-server")
        self.escribir(os.path.join(self.srv, "Mi mundo-antes-de-restaurar-20200101-000000", "level.dat"), "vieja")
        codigo, salida = self.restaurar()
        self.assertEqual(codigo, 0, salida)
        self.assertEqual((self.leer("minecraft-server", "Mi mundo", "level.dat"), self.leer("minecraft-server", "Mi mundo_nether", "level.dat")),
                         ("del respaldo", "nether del respaldo"))
        self.assertEqual(self.leer("minecraft-server", "Mi mundo_the_end", "level.dat"), "de ahora")          # no venia en el respaldo
        self.assertFalse(os.path.exists(os.path.join(self.srv, "Mi mundo2")))
        apartados = sorted(self.apartados())
        self.assertEqual([a.split("-antes-")[0] for a in apartados], ["Mi mundo", "Mi mundo_nether"])
        self.assertNotIn("20200101", " ".join(apartados))

    def test_restaurar_dos_veces_no_pierde_el_mundo_de_verdad(self):
        for _ in range(2):
            codigo, salida = self.restaurar()
            self.assertEqual(codigo, 0, salida)
            time.sleep(1.1)          # la fecha del nombre va por segundos
        guardados = sorted(self.apartados())
        self.assertEqual(len(guardados), 2)
        self.assertEqual(self.leer("minecraft-server", guardados[0], "level.dat"), "de ahora")

    def test_con_un_respaldo_en_curso_no_toca_nada(self):
        codigo, salida = self.restaurar(OCUPADO="1")
        self.assertNotEqual(codigo, 0)
        self.assertIn("Ya se está haciendo un respaldo", salida)
        self.assertFalse(os.path.exists(os.path.join(self.casa, "ordenes")))
        self.assertEqual(self.leer("minecraft-server", "Mi mundo", "level.dat"), "de ahora")

    def test_un_enlace_en_la_casa_no_se_sigue(self):
        fuera = os.path.join(self.raiz, "etc")
        shutil.move(self.srv, fuera)
        try:
            os.symlink(fuera, self.srv, target_is_directory=True)
        except OSError:
            self.skipTest("esta PC no deja crear enlaces")
        codigo, salida = self.restaurar()
        self.assertNotEqual(codigo, 0)
        self.assertIn("No se cambió nada", salida)
        self.assertFalse(os.path.exists(os.path.join(self.casa, "ordenes")))
        self.assertEqual((sorted(os.listdir(fuera)), self.leer("..", "etc", "Mi mundo", "level.dat")), (["Mi mundo", "server.properties"], "de ahora"))


if __name__ == "__main__":
    unittest.main()
