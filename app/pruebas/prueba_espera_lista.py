# revisar: 240 s por prueba
# revisar: 1 por proceso
"""1.7.0, fase 3A: a quien se deja entrar con el servidor apagado espera, y entra a la lista blanca al prender. Nadie entra dos veces ni se pierde."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402
import espera_lista as espera  # noqa: E402
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import menu  # noqa: E402

NO_EXISTE = "That player does not exist"


class ConEspera(unittest.TestCase):
    def setUp(self):
        c = tempfile.TemporaryDirectory()
        self.addCleanup(c.cleanup)
        self.rcon = mock.Mock(side_effect=RuntimeError(S.RCON_APAGADO))
        self.gm = mock.Mock(return_value={"ok": True})
        self.sesion = mock.Mock(modo="remoto", _pw="x", id_servidor="principal")
        for p in (mock.patch.object(espera, "ESPERA_F", os.path.join(c.name, "espera.json")), mock.patch.object(espera, "clave_servidor", lambda: self.sesion.id_servidor),
                  mock.patch.object(espera, "SESION", self.sesion), mock.patch.object(S, "_rcon", self.rcon), mock.patch.object(S, "_gm", self.gm),
                  mock.patch.object(S, "anotar", lambda *a: None), mock.patch.object(espera, "anotar", lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)

    def agregar(self, nombre):
        return S.accion({"tipo": "whitelist", "op": "add", "nombre": nombre})

    def quitar(self, nombre):
        return S.accion({"tipo": "whitelist", "op": "remove", "nombre": nombre})

    def prender(self, dice="Added to the whitelist"):
        self.rcon.side_effect, self.rcon.return_value = None, dice
        self.rcon.reset_mock()


class PruebaEspera(ConEspera):
    def test_apagado_espera_y_al_prender_entra_una_sola_vez(self):
        codigo, dice = self.agregar("Leo_22")
        self.assertEqual(codigo, 0)
        self.assertIn("al prender", dice)
        self.agregar("leo_22")          # otra vez, escrito distinto: es el mismo
        self.agregar(".Xbox1")
        self.assertEqual([x["nombre"] for x in espera.ver()], ["Leo_22", ".Xbox1"])
        espera.aplicar()          # sigue apagado: nadie se pierde
        self.assertEqual(len(espera.ver()), 2)
        self.prender()
        espera.aplicar()
        espera.aplicar()
        self.assertEqual([c.args[0] for c in self.rcon.call_args_list], ["whitelist add Leo_22", "whitelist add .Xbox1"])
        self.assertEqual(espera.ver(), [])

    def test_prendido_no_pasa_por_la_espera(self):
        self.prender()
        self.assertEqual(self.agregar("Notch")[0], 0)
        self.assertEqual(espera.ver(), [])

    def test_consola_rota_no_se_confunde_con_apagado(self):
        self.rcon.side_effect = RuntimeError("La contraseña de la consola no coincide.")
        with self.assertRaises(RuntimeError):
            self.agregar("Leo_22")
        self.assertEqual(espera.ver(), [])

    def test_una_cuenta_que_no_existe_se_dice_y_no_se_intenta_sin_fin(self):
        self.agregar("NoExiste9")
        self.agregar("Leo_22")
        self.prender()
        self.rcon.side_effect = lambda c: NO_EXISTE if "NoExiste9" in c else "Added"
        for _ in range(3):
            espera.aplicar()
        self.assertEqual(self.rcon.call_count, 2)
        self.assertEqual([(x["nombre"], bool(x.get("fallo"))) for x in espera.ver()], [("NoExiste9", True)])
        self.agregar("NoExiste9")          # ahora prendido: contesta en el momento, y la espera se limpia si entra
        self.rcon.side_effect = lambda c: "Added"
        self.agregar("NoExiste9")
        self.assertEqual(espera.ver(), [])

    def test_quitar_a_quien_espera(self):
        self.agregar("Leo_22")
        self.gm.side_effect = RuntimeError("Leo_22 no está en la lista blanca.")
        self.assertEqual(self.quitar("LEO_22")[0], 0)
        self.assertEqual(espera.ver(), [])
        with self.assertRaises(RuntimeError):          # quien no esta en ningun lado: como siempre
            self.quitar("Otro")

    def test_si_se_quita_mientras_se_aplica_no_entra(self):
        self.agregar("Leo_22")
        self.prender()
        self.rcon.side_effect = lambda c: espera.quitar("Leo_22") and "Added" or "Added"
        espera.aplicar()
        self.gm.assert_called_once_with("lista-quitar", "Leo_22")

    def test_cada_servidor_tiene_su_espera_y_sin_sesion_no_se_hace_nada(self):
        self.agregar("Leo_22")
        self.sesion.id_servidor = "otro"
        self.assertEqual(espera.ver(), [])
        self.prender()
        espera.aplicar()
        self.rcon.assert_not_called()
        self.sesion.id_servidor = "principal"
        for modo, pw in (("remoto", None), ("agente", "x")):          # con codigo la aplica la PC del servidor
            self.sesion.modo, self.sesion._pw = modo, pw
            espera.aplicar()
        self.rcon.assert_not_called()

    def test_tiene_un_tope_y_un_archivo_danado_no_rompe(self):
        for i in range(espera.MAX):
            self.agregar(f"Amigo_{i}")
        with self.assertRaises(ValueError):
            self.agregar("Uno_mas")
        for malo in ('{"principal": "x"}', "[]", '{"principal": [1, {"nombre": "a b; op x"}, {"nombre": "Leo_22"}]}'):
            with open(espera.ESPERA_F, "w", encoding="utf-8") as f:
                f.write(malo)
            self.assertIn(espera.ver(), ([], [{"nombre": "Leo_22"}]))

    def test_el_programa_lo_aplica_solo_y_quien_espera_ya_no_quiere_entrar(self):
        import inspect
        import cambios
        self.assertIn("espera_lista.aplicar", inspect.getsource(cambios.vigilar_pendientes))
        self.agregar("Leo_22")
        e = {"minecraft": {"quieren": {"lista": [{"nombre": "leo_22", "hace_s": 1}, {"nombre": "Otro", "hace_s": 2}], "total": 2}}}
        self.assertEqual(espera.sin_los_que_esperan(e)["minecraft"]["quieren"], {"lista": [{"nombre": "Otro", "hace_s": 2}], "total": 1})
        self.assertEqual(espera.sin_los_que_esperan({"minecraft": {}}), {"minecraft": {}})


class PruebaPantallaEspera(pi.ConNavegador):
    def test_se_ve_quien_espera_y_se_puede_quitar(self):
        with Panel(servidor="apagado", quieren=["Leo_22"]) as p, self.navegador.abrir(p) as g:
            g.p.locator("#bannerQuieren .btn:has-text('Dejar entrar')").click()
            g.quieta()
            pi.andar(g, (menu("jugadores"), "#tab-lista"))
            caja = g.p.locator("#enEspera")
            self.assertIn("Leo_22", caja.inner_text())
            self.assertIn("al prender", caja.inner_text())
            self.assertEqual(g.problemas(), [])
            caja.locator(".quitar").click()
            g.tocar("#modal .botones .btn:last-child")
            self.assertFalse(caja.is_visible())
            self.assertEqual(p.enviadas("/api/accion")[-1], {"tipo": "whitelist", "op": "remove", "nombre": "Leo_22"})

    def test_la_que_fallo_dice_por_que(self):
        with Panel(en_espera=[{"nombre": "NoExiste9", "fallo": "Minecraft no encontró la cuenta 'NoExiste9'. Revisa cómo se escribe. Si juega en consola o celular, activa su interruptor al agregarlo."}]) as p, \
                self.navegador.abrir(p) as g:
            pi.andar(g, (menu("jugadores"), "#tab-lista"))
            self.assertIn("no encontró la cuenta", g.p.locator("#enEspera").inner_text())
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
