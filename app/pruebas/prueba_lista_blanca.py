"""Lista blanca: prender/apagar con el servidor prendido, apagado o con la consola rota; agregar y quitar."""
import os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402


class Sesion(S.Lugar):
    """Sesion remota falsa: guarda los comandos y contesta 0."""
    modo = "remoto"

    def __init__(self):
        self.cmds = []

    def ejecutar(self, cmd, entrada=None, timeout=60):
        self.cmds.append(cmd)
        return 0, "", ""


class Base(unittest.TestCase):
    def setUp(self):
        self.ses = Sesion()
        self.rcon = mock.Mock(return_value="Whitelist is now turned on")
        self.gm = mock.Mock(return_value={"ok": True})
        self.p = [mock.patch.object(S, "SESION", self.ses), mock.patch.object(S, "_rcon", self.rcon),
                  mock.patch.object(S, "_gm", self.gm), mock.patch.object(S, "anotar", lambda *a: None)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()


class Activar(Base):
    def test_prendido_va_por_la_consola_y_guarda_el_archivo(self):
        self.assertEqual(S.accion({"tipo": "whitelist", "op": "on"}), (0, "Lista blanca prendida."))
        self.rcon.assert_called_once_with("whitelist on")
        self.assertIn("white-list=true", self.ses.cmds[-1])

    def test_apagado_avisa_que_se_aplica_al_prender(self):
        self.rcon.side_effect = RuntimeError(S.RCON_APAGADO)
        codigo, msg = S.accion({"tipo": "whitelist", "op": "off"})
        self.assertEqual(codigo, 0)
        self.assertIn("Se aplica al prender", msg)
        self.assertIn("white-list=false", self.ses.cmds[-1])

    def test_consola_rota_no_dice_apagado(self):
        error = "La contrasena de la consola (RCON) no coincide. Reinicia el servidor e intenta otra vez."
        self.rcon.side_effect = RuntimeError(error)
        codigo, msg = S.accion({"tipo": "whitelist", "op": "on"})
        self.assertEqual(codigo, 0)
        self.assertNotIn("apagado", msg)
        self.assertIn(error, msg)
        self.assertIn("reiniciar", msg)

    def test_si_no_se_puede_guardar_el_archivo_es_error(self):
        self.ses.ejecutar = lambda *a, **k: (1, "", "sed: couldn't open temporary file: Permission denied")
        with self.assertRaisesRegex(RuntimeError, "Permission denied"):
            S.accion({"tipo": "whitelist", "op": "on"})

    def test_windows_reescribe_server_properties(self):
        tmp = tempfile.mkdtemp()
        ruta = os.path.join(tmp, "server.properties")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("motd=x\nwhite-list=false\nenforce-whitelist=true\n")
        self.ses.modo = "windows"
        with mock.patch.object(S, "_winsrv", lambda: mock.Mock(DIR=tmp)):
            S.accion({"tipo": "whitelist", "op": "on"})
        with open(ruta, encoding="utf-8") as f:
            self.assertEqual(f.read(), "motd=x\nwhite-list=true\nenforce-whitelist=true\n")


class AgregarQuitar(Base):
    def test_agregar_cuenta_que_no_existe_es_error(self):
        self.rcon.return_value = "That player does not exist"
        codigo, msg = S.accion({"tipo": "whitelist", "op": "add", "nombre": "NoExiste123"})
        self.assertEqual(codigo, 1)
        self.assertIn("NoExiste123", msg)

    def test_agregar_bien(self):
        self.rcon.return_value = "Added Notch to the whitelist"
        self.assertEqual(S.accion({"tipo": "whitelist", "op": "add", "nombre": "Notch"}), (0, "Added Notch to the whitelist"))

    def test_quitar_edita_el_archivo_aunque_este_apagado(self):
        self.rcon.side_effect = RuntimeError(S.RCON_APAGADO)
        codigo, _ = S.accion({"tipo": "whitelist", "op": "remove", "nombre": ".Bedrock1"})
        self.assertEqual(codigo, 0)
        self.gm.assert_called_once_with("lista-quitar", ".Bedrock1")


class ListaDelMundoActivo(Base):
    def setUp(self):
        super().setUp()
        respuestas = {"info": {"mundo_activo": "world"}, "lista-ver": {"jugadores": [".Viejo", "Notch"]}}
        self.gm.side_effect = lambda *a, **k: respuestas.get(a[0], {"ok": True})

    def test_quitar_usa_el_archivo_y_agregar_la_consola(self):
        self.rcon.return_value = "Added jeb_ to the whitelist"
        codigo, _ = S.accion({"tipo": "lista_mundo", "nombre": "world", "jugadores": ["Notch", "jeb_"]})
        self.assertEqual(codigo, 0)
        self.assertIn(mock.call("lista-quitar", ".Viejo"), self.gm.call_args_list)
        self.assertIn(mock.call("whitelist add jeb_"), self.rcon.call_args_list)
        self.assertFalse(any("whitelist remove" in c.args[0] for c in self.rcon.call_args_list))

    def test_cuenta_inexistente_se_avisa(self):
        self.rcon.return_value = "That player does not exist"
        codigo, msg = S.accion({"tipo": "lista_mundo", "nombre": "world", "jugadores": [".Viejo", "Notch", "Fantasma9"]})
        self.assertEqual(codigo, 1)
        self.assertIn("Fantasma9", msg)


if __name__ == "__main__":
    unittest.main()
