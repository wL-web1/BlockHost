"""Como se junta todo en servidor.py: con que se abre BlockDeck, a que servidor entra solo sin pagina, y como termina.
Sin ventana, sin icono y sin servidor de verdad."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402

SV, V = S.modulos["servidor"], S.modulos["ventanas"]


class EntrarSolo(unittest.TestCase):
    def setUp(self):
        self.sesion = self.enterContext(mock.patch.object(SV, "SESION"))
        self.despues = self.enterContext(mock.patch.object(SV.Manejador, "_despues_de_entrar"))
        self.enterContext(mock.patch.object(SV, "anotar"))
        self.enterContext(mock.patch.object(SV, "SesionWindows", return_value="windows"))
        self.enterContext(mock.patch.object(SV, "PUEDE_WINDOWS", True))
        self.inicial = self.enterContext(mock.patch.object(SV, "elegir_sesion_inicial", return_value=None))
        self.agente = self.enterContext(mock.patch.object(SV, "entrar_agente", return_value=(200, None)))

    def entrar(self, **config):
        with mock.patch.object(SV, "CONFIG", config):
            SV._entrar_solo()

    def test_en_esta_pc(self):
        self.entrar(modo="windows")
        self.sesion.usar.assert_called_once_with("windows")
        self.despues.assert_called_once_with()

    def test_en_esta_pc_con_el_agente(self):
        self.inicial.return_value = "agente local"
        self.entrar(modo="windows")
        self.sesion.usar.assert_called_once_with("agente local")

    def test_en_la_ultima_pc_con_codigo(self):
        self.entrar(modo="agente", ultimo_agente="a1")
        self.agente.assert_called_once_with("a1")
        self.despues.assert_called_once_with()

    def test_si_esa_pc_no_contesta_no_entra(self):
        self.agente.return_value = (502, {"error": "apagada"})
        self.entrar(modo="agente", ultimo_agente="a1")
        self.despues.assert_not_called()

    def test_quien_salio_a_proposito_se_queda_afuera(self):
        self.inicial.return_value = "agente local"
        self.entrar(modo="remoto")
        self.sesion.usar.assert_not_called()
        self.despues.assert_not_called()


class Residir(unittest.TestCase):
    def setUp(self):
        self.r = mock.Mock()
        for modulo, nombre, valor in ((SV, "AL_SALIR", []), (SV, "APARTE", [None]), (SV.segundo_plano, "RESIDENTE", [None])):
            self.enterContext(mock.patch.object(modulo, nombre, valor))
        self.enterContext(mock.patch.object(SV, "SESION", mock.Mock(_pw=None)))
        self.enterContext(mock.patch.object(SV, "anotar"))
        self.solo = self.enterContext(mock.patch.object(SV, "_entrar_solo"))
        self.fin = self.enterContext(mock.patch.object(SV, "_terminar", side_effect=SystemExit))

    def test_normal_abre_la_ventana_donde_se_pidio(self):
        SV._residir("ajustes/acerca", False, self.r)
        self.r.mostrar.assert_called_once_with(seccion="ajustes/acerca")
        self.r.empezar_escondida.assert_not_called()
        self.solo.assert_not_called()          # lo hace la pagina
        self.assertEqual((SV.AL_SALIR, SV.APARTE, SV.segundo_plano.RESIDENTE), ([self.r.soltar], [self.r.ventana], [self.r]))

    def test_si_no_abre_sigue_en_el_navegador(self):
        self.r.mostrar.return_value = False
        SV._residir(None, False, self.r)
        self.r.sin_ventana.assert_called_once_with()

    def test_si_no_se_pudo_entrar_solo_el_icono_sigue(self):
        self.r.a_la_vista, self.solo.side_effect = False, OSError("sin red")
        SV._residir(None, True, self.r)
        self.r.despierta.set.assert_called_once_with()

    def test_si_ya_se_abrio_la_ventana_entra_la_pagina(self):
        self.r.a_la_vista = True
        SV._residir(None, True, self.r)
        self.solo.assert_not_called()

    def test_con_la_pc_solo_el_icono_y_entra_solo(self):
        self.r.a_la_vista = False
        SV._residir(None, True, self.r)
        self.r.mostrar.assert_not_called()
        self.solo.assert_called_once_with()

    def test_sin_icono_no_se_queda_corriendo_a_escondidas(self):
        self.r.empezar_escondida.return_value = False
        with self.assertRaises(SystemExit):
            SV._residir(None, True, self.r)
        self.fin.assert_called_once_with()


class SegundaVez(unittest.TestCase):
    """Se vuelve a abrir BlockDeck con otro ya corriendo."""
    def setUp(self):
        self.enterContext(mock.patch.object(V, "cargar", return_value={"puerto": 1, "token": "x"}))
        self.enterContext(mock.patch.object(V.urllib.request, "urlopen"))
        self.enterContext(mock.patch.object(V, "SISTEMA", "windows"))
        self.enterContext(mock.patch.object(V, "ctypes", create=True))
        self.pedir = self.enterContext(mock.patch.object(V, "pedir", return_value=True))
        self.abre = [self.enterContext(mock.patch.object(V, n, return_value=True)) for n in ("ventana_propia", "abrir_ventana")]

    def test_vuelve_la_que_estaba(self):
        self.assertTrue(V.instancia_existente())
        self.pedir.assert_called_once_with("mostrar")
        self.assertFalse(any(a.called for a in self.abre))

    def test_una_version_de_antes_abre_otra_ventana(self):
        self.pedir.return_value = False
        self.assertTrue(V.instancia_existente())
        self.assertTrue(any(a.called for a in self.abre))

    def test_al_prender_la_pc_no_molesta_a_la_abierta(self):
        self.assertTrue(V.instancia_existente(mostrar=False))
        self.pedir.assert_not_called()
        self.assertFalse(any(a.called for a in self.abre))


class Terminar(unittest.TestCase):
    def test_quita_el_icono_aunque_algo_falle(self):
        hechos = []
        with mock.patch.object(V, "AL_SALIR", [lambda: 1 / 0, lambda: hechos.append("icono")]), mock.patch.object(V, "anotar"):
            V.despedirse()
        self.assertEqual(hechos, ["icono"])

    def test_nadie_termina_sin_despedirse(self):
        """Cada os._exit de la ventana pasa por despedirse(): si no, queda un icono muerto junto al reloj."""
        app = os.path.dirname(os.path.abspath(SV.__file__))
        for archivo in ("servidor.py", "actualizar.py"):
            with open(os.path.join(app, archivo), encoding="utf-8") as f:
                trozos = f.read().split("os._exit(")[:-1]
            self.assertTrue(trozos)
            for t in trozos:
                self.assertIn("despedirse()", t[-700:], archivo)


if __name__ == "__main__":
    unittest.main()
