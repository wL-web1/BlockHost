"""Reparar Java: la misma accion en cualquier PC, solo para el dueno.

    cd app && python -m unittest pruebas.prueba_reparar_java
"""
import contextlib
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import permisos  # noqa: E402
from pruebas.programa import S  # noqa: E402
from raiz_cliente import NO_REMOTO  # noqa: E402


class RepararJava(unittest.TestCase):
    def hacer(self, modo, contesta, turno=contextlib.nullcontext):
        if contesta is None:
            contesta, err = "", NO_REMOTO
        else:
            err = ""
        dicho = lambda *a, **k: (0, contesta if isinstance(contesta, str) else "algo antes\n" + json.dumps(contesta) + "\n", err)
        self.sesion = mock.Mock(modo=modo, usuario="ana", id_servidor="amigos", ejecutar=mock.Mock(side_effect=dicho), root=mock.Mock(side_effect=dicho))
        with mock.patch.object(S, "SESION", self.sesion), mock.patch.object(S, "anotar"), mock.patch.object(S.modulos["cambios"], "turno", turno):
            return S.accion({"tipo": "reparar_java"})

    def test_en_windows(self):
        self.assertEqual(self.hacer("windows", {"ok": True, "cambio": True, "java": 21}), (0, "Java 21 quedó reparado. Prende el servidor."))
        self.assertEqual(self.sesion.ejecutar.call_args.args[0], "python3 ~/BlockHost/instalar_servidor.py --windows java")

    def test_en_linux_lo_hace_root_para_ese_servidor(self):
        self.assertEqual(self.hacer("remoto", {"ok": True, "cambio": False, "java": 21}), (0, "Java 21 está bien. No hacía falta repararlo."))
        self.assertEqual(self.sesion.root.call_args.args[0], "env BLOCKHOST_SERVIDOR=amigos python3 /home/ana/BlockHost/instalar_servidor.py ana java")

    def test_lo_que_sale_mal(self):
        with self.assertRaisesRegex(ValueError, "No hay internet"):
            self.hacer("windows", {"ok": False, "error": "No hay internet."})
        with self.assertRaisesRegex(RuntimeError, "No se pudo reparar Java"):
            self.hacer("windows", "se rompio")

    def test_un_agente_de_linux_dice_donde_hacerlo(self):
        with self.assertRaisesRegex(RuntimeError, "Hazlo en la PC del servidor"):
            self.hacer("local", None)

    def test_mientras_se_cambia_el_servidor_no(self):
        turno = S.modulos["cambios"].turno
        with S.OPERACION, self.assertRaisesRegex(ValueError, "Espera a que termine"):
            self.hacer("windows", {"ok": True, "cambio": True, "java": 21}, turno)
        self.sesion.ejecutar.assert_not_called()

    def test_solo_el_dueno(self):
        self.assertIn("reparar_java", permisos.ACCIONES[permisos.DUENO])


if __name__ == "__main__":
    unittest.main()
