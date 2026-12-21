"""El avance de los trabajos largos: lo que cuentan los programas llega a /api/avance mientras corren, y no se mezcla con la respuesta."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from pruebas.programa import S

MINIPC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "minipc")
# cuenta 40 % y no sigue hasta que alguien lo oye: asi se ve que la linea llego mientras corria
PROGRAMA = textwrap.dedent("""
    import os, sys, time
    sys.path.insert(0, sys.argv[1])
    import avance
    avance.tomar_opcion(["--avance"])
    print("antes", flush=True)
    avance.decir("copiar", 40)
    print("ñ", file=sys.stderr)
    limite = time.time() + 10
    while len(sys.argv) > 2 and not os.path.exists(sys.argv[2]) and time.time() < limite:
        time.sleep(.02)
    print("después" if time.time() < limite else "tarde", flush=True)
""")


class PruebaProgreso(unittest.TestCase):
    def setUp(self):
        self.P = S.modulos["progreso"]

    def correr(self, codigo=PROGRAMA, timeout=30, extra=()):
        return self.P.correr([sys.executable, "-c", codigo, MINIPC, *extra], b"", timeout, env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    def test_llega_mientras_corre_y_no_sale_en_la_respuesta(self):
        vistos, paso, oido = [], self.P.paso, os.path.join(tempfile.mkdtemp(), "oido")
        self.addCleanup(shutil.rmtree, os.path.dirname(oido), True)

        def oir(*a):
            paso(*a)
            vistos.append(self.P.ver()["trabajo"])
            open(oido, "w").close()
        with mock.patch.object(self.P, "paso", oir), self.P.trabajo("guardar", "copiar"):
            codigo, salida, errores = self.correr(extra=[oido])
        self.assertEqual(vistos, [{"pasos": ["Guardar el mundo", "Copiar el servidor"], "paso": 2, "pct": 40}])
        self.assertEqual((codigo, salida.decode().split(), errores.decode().strip()), (0, ["antes", "después"], "ñ"))
        self.assertEqual(self.P.ver(), {"trabajo": None})

    def test_sin_trabajo_se_corre_como_siempre(self):
        self.assertIn(b"@@AVANCE", self.correr()[1])          # nadie lo pidio: no se toca la salida

    def test_si_tarda_demasiado_se_corta(self):
        with self.P.trabajo("copiar"), self.assertRaises(subprocess.TimeoutExpired):
            self.correr("import time; time.sleep(30)", timeout=1)

    def test_solo_el_hilo_del_trabajo_lo_cambia(self):
        with self.P.trabajo("copiar", "comprobar"):
            otro = threading.Thread(target=self.P.paso, args=("comprobar", 90))
            otro.start()
            otro.join()
            self.assertEqual(self.P.ver()["trabajo"]["paso"], 1)

    def test_una_linea_rara_no_rompe_el_trabajo(self):
        with self.P.trabajo("copiar"):
            for malo in (b"@@AVANCE {", b"@@AVANCE []", b'@@AVANCE {"paso": "otro", "pct": 3}', b'@@AVANCE {"paso": "copiar", "pct": "mucho"}', b"@@AVANCE {\"paso\": 4}"):
                self.assertEqual(self.P.separar([malo + b"\nqueda"]), b"queda", malo)
            self.assertEqual(self.P.ver()["trabajo"], {"pasos": ["Copiar el servidor"], "paso": 1, "pct": None})

    def test_una_linea_partida_en_dos_trozos_se_entiende(self):          # por SSH llega en trozos de cualquier tamano
        with self.P.trabajo("copiar"):
            self.assertEqual(self.P.separar([b'hola\n@@AVANCE {"paso": "co', b'piar", "pct": 7}\n{"ok"', b": true}"]), b'hola\n{"ok": true}')
            self.assertEqual(self.P.ver()["trabajo"]["pct"], 7)

    def test_copiar_cuenta_los_bytes(self):
        vistos = []
        datos = os.urandom(3 << 20)
        with mock.patch.object(self.P, "paso", lambda p, pct: vistos.append(pct)):
            destino = io.BytesIO()
            self.P.copiar(io.BytesIO(datos), destino, len(datos))
        self.assertEqual((vistos, destino.getvalue() == datos), ([33, 66, 100], True))

    def test_todo_paso_que_cuentan_los_programas_tiene_nombre(self):
        import re
        for archivo in ("respaldo.py", "restaurar.sh", "raiz_agente.py", "mundos_mods.py"):
            with open(os.path.join(MINIPC, archivo), encoding="utf-8") as f:
                texto = f.read()
            pasos = re.findall(r'(?:decir|Medidor|_avance)\("(\w+)"|^avance (\w+)$', texto, re.M)
            self.assertTrue(pasos, archivo)
            for a, b in pasos:
                self.assertIn(a or b, self.P.NOMBRES, archivo)


class PruebaRuta(unittest.TestCase):
    def test_lo_que_copia_esta_pc_se_pregunta_aqui_y_lo_demas_a_la_del_servidor(self):
        sesion = mock.Mock(modo="agente", _pw="")
        with mock.patch.object(S, "SESION", sesion):
            self.assertTrue(S.Manejador._reenviable("/api/avance"))
            with S.modulos["progreso"].trabajo("bajar"):
                self.assertFalse(S.Manejador._reenviable("/api/avance"))
            self.assertTrue(S.Manejador._reenviable("/api/estado"))


if __name__ == "__main__":
    unittest.main()
