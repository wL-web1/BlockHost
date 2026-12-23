"""La entrada del router desde la app: que le pide a router.py y quien queda renovandola en cada modo."""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import S  # noqa: E402

GUION = "python3 /home/ana/BlockHost/entrada_systemd.py "
PUERTOS = "python3 /home/ana/BlockHost/bedrock_puertos.py "
ABIERTA = {"ok": True, "estado": "abierto", "ip": "203.0.113.9", "puerto": 25566, "bedrock": None}


class Pc:
    _pw, usuario, servicio, id_servidor = "x", "ana", "minecraft-amigos", "amigos"

    def __init__(self, modo, contesta, root=0):
        self.modo, self.contesta, self.root_da, self.pedido, self.de_root = modo, contesta, root, [], []

    def ejecutar(self, comando, **_):
        self.pedido.append(comando.partition("router.py ")[2])
        return 0, json.dumps(self.contesta), ""

    def root(self, comando, **_):
        self.de_root.append(comando)
        if isinstance(self.root_da, Exception):
            raise self.root_da
        return self.root_da, "", ""


class PruebaPaso(unittest.TestCase):
    def con(self, modo="remoto", contesta=ABIERTA, root=0):
        pc = Pc(modo, contesta, root)
        for nombre, valor in {"SESION": pc, "anotar": lambda t: None, "puerto_servidor": lambda: 25570}.items():
            p = mock.patch.object(S, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        return pc

    def test_pide_la_otra_entrada_solo_si_la_persona_la_eligio(self):
        for d, orden in (({"abrir": True}, "abrir"), ({"abrir": True, "otra": True}, "abrir otra"), ({"abrir": True, "sin_lista": True, "otra": True}, "abrir sin-lista otra"),
                         ({"abrir": True, "otra": "x; id"}, "abrir"), ({"abrir": False, "otra": True}, "cerrar")):
            with self.subTest(d):
                pc = self.con("windows")
                S.accion({"tipo": "paso", **d})
                self.assertEqual(pc.pedido, [orden])

    def test_en_linux_queda_un_reloj_que_la_renueva_y_se_quita_al_cerrar(self):
        for modo in ("remoto", "local"):
            with self.subTest(modo):
                pc = self.con(modo)
                self.assertEqual(S.accion({"tipo": "paso", "abrir": True})[0], 0)
                self.assertEqual(pc.de_root, [PUERTOS + "abrir 25570", GUION + "poner ana minecraft-amigos"])
                pc.contesta = {"ok": True, "estado": "cerrado"}
                S.accion({"tipo": "paso", "abrir": False})
                self.assertEqual(pc.de_root[2:], [GUION + "quitar minecraft-amigos"])          # el puerto sigue: en casa tambien se entra por ahi

    def test_si_no_se_pudo_cerrar_se_dice_que_puede_seguir_abierta(self):
        pc = self.con(contesta={"ok": False, "estado": "sin_router"})
        codigo, mensaje = S.accion({"tipo": "paso", "abrir": False})
        self.assertEqual((codigo, mensaje), (1, S.PASO_SIN_CERRAR))
        self.assertEqual(pc.de_root, [])          # el reloj sigue: es quien lo vuelve a intentar
        pc.contesta = {"ok": True, "estado": "sin_router", "por_cerrar": True}
        self.assertIs(S.ver_paso()["por_cerrar"], True)

    def test_en_windows_lo_hace_el_vigilante(self):
        pc = self.con("windows")
        S.accion({"tipo": "paso", "abrir": True})
        self.assertEqual(pc.de_root, [])

    def test_si_no_se_abrio_no_se_pone_ningun_reloj(self):
        pc = self.con(contesta={"ok": False, "estado": "ocupado", "libre": 25566})
        self.assertEqual(S.accion({"tipo": "paso", "abrir": True})[0], 1)
        self.assertEqual(pc.de_root, [])

    def test_sin_el_reloj_la_entrada_queda_abierta_igual(self):
        """Sin el, la entrada no lleva plazo: no se cae."""
        for root in (1, RuntimeError("sin permiso")):
            with self.subTest(root):
                self.con(root=root)
                codigo, texto = S.accion({"tipo": "paso", "abrir": True})
                self.assertEqual((codigo, texto), (0, S.PASO_SIN_PUERTO))          # y se dice que Linux puede estar cortando el paso

    def test_en_windows_tambien_se_dice_si_falta_abrir_el_firewall(self):
        for abierto, dice in ((True, S.PASO_MENSAJES["abierto"]), (False, S.PASO_SIN_PUERTO)):
            w = mock.Mock(**{"return_value.estado_firewall.return_value": {"abierto": abierto}})
            with self.subTest(abierto), mock.patch.object(S, "_winsrv", w):
                self.con("windows")
                self.assertEqual(S.accion({"tipo": "paso", "abrir": True}), (0, dice))

    def test_ver_dice_cual_esta_libre(self):
        self.con(contesta={"ok": True, "estado": "ocupado", "libre": 25566})
        self.assertEqual(S.ver_paso()["libre"], "25566")
        self.con(contesta={"ok": True, "estado": "ocupado", "libre": None})
        self.assertEqual(S.ver_paso()["libre"], "")


if __name__ == "__main__":
    unittest.main()
