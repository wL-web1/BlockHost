"""Una PC que contesta cuando la persona ya se fue a otra no la cambia de servidor."""
import os, sys, threading, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from programa import S  # noqa: E402


class SesionLenta:
    """Contesta cuando la prueba quiere."""
    id, nombre, ip, host, puerto, macs, modo = "abc", "La lenta", "10.0.0.9", "10.0.0.9", 25590, (), "agente"

    def __init__(self, info=None):
        self.empezo, self.contesta, self.cerrada = threading.Event(), threading.Event(), False

    def cerrar(self):
        self.cerrada = True

    def conectar(self, *_):
        self.empezo.set()
        self.contesta.wait(10)


class EntrarTarde(unittest.TestCase):
    def setUp(self):
        self.lenta = SesionLenta()
        for nombre, por in (("SesionAgente", lambda info: self.lenta), ("poner_config", mock.Mock()), ("anotar", mock.Mock()),
                            ("CONOCIDOS", mock.Mock(obtener=lambda i: {"ip": "10.0.0.9", "puerto": 25590}))):
            p = mock.patch.object(S, nombre, por)
            p.start()
            self.addCleanup(p.stop)
        self.usadas = []
        antes = object.__getattribute__(S.SESION, "_actual")
        self.addCleanup(object.__setattr__, S.SESION, "_actual", antes)
        real = type(S.SESION).usar
        p = mock.patch.object(type(S.SESION), "usar", lambda yo, s: (self.usadas.append(s), real(yo, s)))
        p.start()
        self.addCleanup(p.stop)

    def pedir(self, ruta, d):
        """Lo que contesta el servidor a esa peticion, sin red."""
        dicho = []
        yo = mock.Mock(_json=lambda r, codigo=200: dicho.append((codigo, r)), _despues_de_entrar=lambda: {"ok": True}, _ventana=lambda: True)
        yo._login_local = lambda *a: S.Manejador._login_local(yo, *a)
        yo._login_remoto = lambda *a: S.Manejador._login_remoto(yo, *a)
        getattr(S.Manejador, ruta)(yo, d)
        return dicho[0]

    def entrar_mientras(self, pasa, entrar=lambda: S.entrar_agente("abc")):
        salio = []
        h = threading.Thread(target=lambda: salio.append(entrar()))
        h.start()
        self.assertTrue(self.lenta.empezo.wait(5))
        pasa()
        self.lenta.contesta.set()
        h.join(10)
        return salio[0]

    def test_si_nadie_se_fue_entra(self):
        self.assertEqual(self.entrar_mientras(lambda: None), (200, None))
        self.assertEqual(self.usadas, [self.lenta])

    def test_si_la_persona_toco_volver_no_entra(self):
        codigo, r = self.entrar_mientras(S.nuevo_intento)
        self.assertEqual((codigo, self.usadas), (200, []))
        self.assertTrue(r["cancelado"])

    def test_si_ya_entro_a_otra_no_la_cambia(self):
        otra = SesionLenta()
        self.entrar_mientras(lambda: S.usar_si_sigue(S.nuevo_intento(), otra))
        self.assertEqual(self.usadas, [otra])

    def cancelar(self):
        self.pedir("_cerrar_sesion", {"cancelar": True})

    def cancelar_entrando(self, d, con_agente=False):
        """Entra con `d`, toca Volver mientras contesta, y mira que no haya quedado nada."""
        lenta, guardar = self.lenta, mock.Mock()
        lenta_ya = mock.Mock(side_effect=lambda: (lenta.conectar(), lenta)[1] if con_agente else None)
        nueva = mock.Mock(return_value=lenta)
        with mock.patch.object(S, "Sesion", nueva), mock.patch.object(S, "SesionLocal", nueva), mock.patch.object(S, "elegir_sesion_inicial", lenta_ya), \
                mock.patch.object(S, "PUEDE_LOCAL", True), mock.patch.object(S, "USUARIO_LOCAL", "nova"), mock.patch.object(S, "poner_config", guardar):
            codigo, r = self.entrar_mientras(self.cancelar, lambda: self.pedir("_entrar", d))
        self.assertEqual((codigo, r.get("cancelado"), self.usadas), (200, True, []))
        self.assertTrue(lenta.cerrada, "la conexion quedo abierta con su contrasena")
        guardar.assert_not_called()

    def test_por_ip_no_sigue_despues_de_volver(self):
        """Se conectaba la sesion que ya estaba puesta: cancelar no servia de nada."""
        self.cancelar_entrando({"modo": "remoto", "host": "10.0.0.9", "usuario": "nova", "pw": "x"})

    def test_en_esta_pc_no_sigue_despues_de_volver(self):
        """El intento se apuntaba al final, y por eso siempre ganaba."""
        self.cancelar_entrando({"modo": "local", "pw": "x"})

    def test_con_el_agente_de_esta_pc_no_sigue_despues_de_volver(self):
        self.cancelar_entrando({"modo": "windows"}, con_agente=True)

    def test_volver_cuando_ya_habia_contestado_cierra_la_sesion(self):
        self.entrar_mientras(lambda: None)
        self.cancelar()
        self.assertTrue(self.lenta.cerrada)


if __name__ == "__main__":
    unittest.main()
