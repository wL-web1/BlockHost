"""Los mods que no estan en Modrinth (puestos a mano) salen como "sin verificar"."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402

A, B, C = "a" * 40, "b" * 40, "c" * 40
SALIDA = f"{A}  mods/lithium.jar\n{B} *mods/raro.jar\n{C}  mods-desactivados/sin-dibujo.jar\n"


class PruebaVerificados(unittest.TestCase):
    def pedir(self, modrinth):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(S, "ICONOS_MODS_F", os.path.join(tmp, "i.json")), \
                mock.patch.dict(S.ICONOS_HASH, clear=True), mock.patch.object(S, "SESION", mock.Mock(ejecutar=lambda c: (0, SALIDA, ""))), \
                mock.patch.object(S, "imagen_modrinth", side_effect=lambda u: "data:" + u), mock.patch.object(S, "_modrinth_json", side_effect=modrinth):
            return S.iconos_mods()

    def test_solo_el_que_no_esta_en_modrinth(self):
        def modrinth(ruta, datos=None, timeout=8):
            if ruta == "version_files":
                return {A: {"project_id": "aaaa1111"}, C: {"project_id": "cccc1111"}}
            return [{"id": "aaaa1111", "icon_url": "https://x/i.png"}, {"id": "cccc1111", "icon_url": None}]
        self.assertEqual(self.pedir(modrinth), {"iconos": {"lithium.jar": "data:https://x/i.png"}, "sin_verificar": ["raro.jar"]})

    def test_sin_internet_no_se_acusa_a_nadie(self):
        self.assertEqual(self.pedir(OSError("sin red")), {"iconos": {}, "sin_verificar": []})

    def test_en_windows_tambien(self):
        with tempfile.TemporaryDirectory() as tmp:
            for ruta in ("mods/uno.jar", "mods/leeme.txt", "mods-desactivados/dos.jar"):
                os.makedirs(os.path.join(tmp, "minecraft-server", os.path.dirname(ruta)), exist_ok=True)
                with open(os.path.join(tmp, "minecraft-server", ruta), "wb") as f:
                    f.write(b"hola")
            sesion = mock.Mock(modo="windows", _ruta=lambda r: os.path.join(tmp, r), en_servidor=lambda *p: "/".join(("minecraft-server", *p)))
            with mock.patch.object(S, "SESION", sesion):
                hola = "99800b85d3383e3a2fb45eb7d0066a4879a9dad0"
                self.assertEqual(S._huellas_mods(), {"uno.jar": hola, "dos.jar": hola})


if __name__ == "__main__":
    unittest.main()
