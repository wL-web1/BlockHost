"""Los programas de minipc/ no se caen ni rompen los acentos aunque la PC no tenga UTF-8 (LANG=C, consola de Windows).

    cd minipc && python -m unittest pruebas.prueba_acentos -v
"""
import glob
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.dirname(AQUI)
sys.path.insert(0, MINIPC)
import novamc  # noqa: E402
import respaldo  # noqa: E402

# orden que falla enseguida, sin tocar nada -> un trozo de lo que tiene que decir
ORDENES = {
    ("respaldo.py", "--borrar", "nada"): "Ese respaldo no es válido.",
    ("raiz_agente.py", "registro", "minecraft", "muchas"): "Ese número no es válido: cantidad de líneas.",
    ("rcon_local.py", "--quitar", "../x"): "Ese nombre de servidor no es válido.",
}


class PruebaSalida(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.mkdtemp(prefix="bh-acentos-")
        self.addCleanup(shutil.rmtree, self.casa, ignore_errors=True)

    def _correr(self, orden):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "LANG", "LANGUAGE", "LC_CTYPE")}
        env.update(LANG="C", LC_ALL="C", PYTHONUTF8="0", HOME=self.casa, USERPROFILE=self.casa)
        r = subprocess.run([sys.executable, os.path.join(MINIPC, orden[0]), *orden[1:]], capture_output=True, env=env, cwd=self.casa, timeout=60)
        return (r.stdout + r.stderr).decode("utf-8")        # sin "replace": un acento roto tiene que fallar aqui

    def test_los_acentos_salen_bien_sin_utf8(self):
        for orden, dice in ORDENES.items():
            with self.subTest(orden=orden):
                self.assertIn(dice, self._correr(orden))

    def test_todos_los_programas_fijan_la_salida(self):
        """El que imprima algo nuevo con acentos ya esta cubierto: todos ponen UTF-8 antes de empezar."""
        for ruta in glob.glob(os.path.join(MINIPC, "*.py")):
            with open(ruta, encoding="utf-8") as f:
                _, hay, principal = f.read().partition('\nif __name__ == "__main__":')
            if hay:
                self.assertIn('reconfigure(encoding="utf-8"', "\n".join(principal.splitlines()[:5]), os.path.basename(ruta))


class ServidorRcon:
    """Consola de Minecraft de mentira: guarda los bytes de cada orden y contesta con acentos."""

    def __init__(self):
        self.recibido = []
        self.s = socket.create_server(("127.0.0.1", 0))
        self.puerto = self.s.getsockname()[1]
        threading.Thread(target=self._atender, daemon=True).start()

    def _atender(self):
        c, _ = self.s.accept()
        with c, c.makefile("rb") as f:
            while True:
                largo = f.read(4)
                if len(largo) < 4:
                    return
                datos = f.read(struct.unpack("<i", largo)[0])
                self.recibido.append(datos[8:-2])
                cuerpo = datos[:8] + "Se guardó el mundo de Íñigo".encode("utf-8") + b"\0\0"
                c.sendall(struct.pack("<i", len(cuerpo)) + cuerpo)


class PruebaRcon(unittest.TestCase):
    def _probar(self, clase, texto, bytes_):
        servidor = ServidorRcon()
        self.addCleanup(servidor.s.close)
        rcon = clase(servidor.puerto, "clave")
        self.addCleanup(rcon.cerrar)
        self.assertEqual(rcon.cmd(texto), "Se guardó el mundo de Íñigo")
        self.assertEqual(servidor.recibido[-1], bytes_)

    def test_los_avisos_del_chat_van_en_utf8(self):
        aviso = "say El servidor se reinicia en 1 minuto. ¡Vuelve después!"
        for clase in (novamc.Rcon, respaldo.Rcon):
            with self.subTest(clase=clase.__module__):
                self._probar(clase, aviso, aviso.encode("utf-8"))

    def test_una_orden_que_llego_sin_utf8_no_se_rompe(self):
        """Con LANG=C, Linux entrega los acentos de la orden como bytes sueltos: salen igual que entraron."""
        orden = "say ¡Mañana hay torneo!".encode("utf-8")
        self._probar(novamc.Rcon, orden.decode("ascii", "surrogateescape"), orden)


if __name__ == "__main__":
    unittest.main()
