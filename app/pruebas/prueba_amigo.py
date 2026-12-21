"""¿Por que no entra mi amigo? Cada causa simulada da su frase y su boton. Y el QR sale igual que uno ya comprobado con un lector."""
import hashlib
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402

BIEN = {"nombre": "Beto_99", "prendido": True, "conectados": ["Alex"], "maximo": 10, "lista_activa": True, "lista": ["Alex", "beto_99"], "baneados": [],
        "version": "Minecraft 1.21.4", "firewall": True, "registro": []}
# comprobados con OpenCV: un lector de verdad los lee
QR = {"192.168.1.50": "4e0a529e16ecf971", "a": "c8b94007197ad57d", "los-primos.gl.joinmc.link": "ed82fa2e5651eec8",
      "nombre-largo-de-verdad.con-cosas.gl.joinmc.link:40213": "7990f69cd09f24bc", "x" * 78: "c39873ccd15e9985", "y" * 100 + ":25565": "c2d3c32936316085"}


class PruebaCausas(unittest.TestCase):
    def ids(self, **cambios):
        return [c["id"] for c in S.causas({**BIEN, **cambios})]

    def test_si_todo_esta_bien_no_inventa_nada(self):
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.ids(nombre="", lista=[], firewall=None), [])

    def test_cada_causa_con_su_boton(self):
        for cambios, causa, arreglo in (
                ({"prendido": False}, "apagado", {"tipo": "servicio", "nombre": "minecraft", "accion": "start"}),
                ({"baneados": ["BETO_99"]}, "bloqueado", {"tipo": "rol", "nombre": "Beto_99", "rol": "jugador"}),
                ({"lista": ["Alex"]}, "lista", {"tipo": "whitelist", "op": "add", "nombre": "Beto_99"}),
                ({"firewall": False}, "windows", {"tipo": "firewall_windows"}),
                ({"maximo": 1}, "lleno", "ajustes/mundo"),
                ({"registro": ["version_distinta"]}, "version", None),
                ({"registro": ["mods_amigo"]}, "mods", "contenido/mods"),
                ({"registro": ["cuenta"]}, "cuenta", None),
                ({"conectados": ["Beto_99"]}, "dentro", None)):
            with self.subTest(causa):
                c, = S.causas({**BIEN, **cambios})
                self.assertEqual(c["id"], causa)
                self.assertTrue(c["titulo"] and c["texto"])
                a = c.get("arreglo") or {}
                self.assertEqual(a.get("accion") or a.get("ir"), arreglo)

    def test_apagado_no_marea_con_lo_demas(self):
        self.assertEqual(self.ids(prendido=False, lista=[], maximo=1), ["apagado"])

    def test_la_version_dice_cual(self):
        self.assertIn("Minecraft 1.21.4", S.causas({**BIEN, "registro": ["version_distinta"]})[0]["texto"])


class PruebaPorQue(unittest.TestCase):
    """Con lo que de verdad contestan los programas del servidor y el registro."""

    def preguntar(self, nombre, registro):
        informes = {"--json": {"minecraft": {"estado": {"en_linea": True, "version": "1.21.4", "max_jugadores": 10}}},
                    "--jugadores --json": {"conectados": [{"nombre": "Alex"}], "whitelist_activa": False, "lista_blanca": [], "baneados": [{"nombre": "Malo", "razon": "x"}]}}
        sesion = mock.Mock(modo="remoto", json_remoto=informes.__getitem__)
        with mock.patch.object(S, "SESION", sesion), mock.patch.object(S, "anotar"), \
                mock.patch.object(S, "diagnostico", lambda: {"problemas": S.explicar_errores(registro)}):
            return [c["id"] for c in S.por_que_no_entra({"nombre": nombre})["causas"]]

    def test_el_registro_solo_cuenta_para_ese_amigo(self):
        registro = ("[10:00:00] [Server thread/INFO]: Beto_99 lost connection: Outdated client! Please use 1.21.4\n"
                    "[10:01:00] [Server thread/INFO]: Ana lost connection: This server requires Fabric API\n"
                    "[10:02:00] [Server thread/INFO]: com.mojang.authlib.GameProfile@1a2b[id=<null>,name=Luis,properties={}] (/10.0.0.5:5123) lost connection: Failed to verify username!\n")
        for nombre, ids in (("beto_99", ["version"]), ("Ana", ["mods"]), ("Luis", ["cuenta"]), ("Beto", []), ("Malo", ["bloqueado"]), ("Alex", ["dentro"])):
            self.assertEqual(self.preguntar(nombre, registro), ids, nombre)

    def test_un_nombre_raro_no_pasa(self):
        for nombre in ("a b", "x; op x", "a" * 30):
            with self.assertRaises(ValueError):
                S.por_que_no_entra({"nombre": nombre})


class PruebaQR(unittest.TestCase):
    def test_igual_que_los_comprobados(self):
        with open(os.path.join(S.WEB, "js", "qr.js"), encoding="utf-8") as f:
            js = f.read()
        r = subprocess.run(["node", "-e", f"{js};console.log(JSON.stringify({json.dumps([*QR, 'z' * 107])}.map(qrMatriz)))"], capture_output=True, text=True, check=True)
        *matrices, larga = json.loads(r.stdout)
        self.assertIsNone(larga)
        for texto, m in zip(QR, matrices):
            self.assertEqual(hashlib.sha256("".join("1" if x else "0" for f in m for x in f).encode()).hexdigest()[:16], QR[texto], texto)


if __name__ == "__main__":
    unittest.main()
