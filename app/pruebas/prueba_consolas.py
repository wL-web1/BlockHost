# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Consola y celular desde la app: instalarlo como un cambio que se puede deshacer, abrir su puerto, el punto en el nombre y la pantalla.
Que pieza va en cada servidor lo prueba minipc/pruebas/prueba_bedrock.py.

  python app/pruebas/prueba_consolas.py
"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel, S  # noqa: E402

import prueba_interfaz as pi  # noqa: E402

VER = {"puesto": True, "floodgate": True, "puerto": 19132, "version": "26.3", "mods": False, "abierto": False, "puede": True, "motivo": "", "sin_revisar": False, "novedad": False}
GUION = "python3 /home/ana/BlockHost/bedrock_puertos.py "


class Pc:
    _pw, usuario, servicio, id_servidor = "x", "ana", "minecraft", "principal"

    def __init__(self, modo="remoto"):
        self.modo, self.pedido, self.de_root, self.permiso, self.falla, self.r = modo, [], [], True, "", {"puerto": 19132, "abierto": False, "chat": "false"}

    def ejecutar(self, orden, entrada=None, timeout=60):
        self.pedido.append(orden.split("bedrock.py ")[1])
        if self.falla:
            return 1, "+ Geyser.jar (1 KB)\n", self.falla + "\n"
        return 0, json.dumps(VER) if "--ver" in orden else "+ Geyser.jar (1 KB)\n" + json.dumps(self.r), ""

    def root(self, orden, extra="", timeout=60):
        self.de_root.append(orden)
        return (0, "Listo.", "") if self.permiso else (1, "", "Falta permiso")


class ConPc(unittest.TestCase):
    def setUp(self):
        self.pc, self.props, self.pasos = Pc(), [], []
        for nombre, valor in {"SESION": self.pc, "anotar": lambda t: None, "_gm": lambda *a, **k: {"carpetas": [], "antes": {"enforce-secure-profile": None}},
                              "proyecto": lambda: {"sugeridas": [{"direccion": "192.168.1.50"}]}}.items():
            self.poner(nombre, valor)

    def poner(self, nombre, valor):
        p = mock.patch.object(S, nombre, valor)
        p.start()
        self.addCleanup(p.stop)

    def aplicar(self, activo):
        self.pasos = []
        S.aplicar_paso("bedrock", {"activo": activo}, self.pasos.append)


class PruebaCambio(ConPc):
    def test_en_linux_instala_y_abre_su_puerto(self):
        self.aplicar(True)
        self.assertRegex(self.pc.pedido[0], r"^--poner --copia mods-respaldo-\d{8}-\d{6}$")
        self.assertEqual((self.pc.de_root, self.pc.pedido[1:]), ([GUION + "abrir 19132"], ["--abierto si"]))
        # todo queda apuntado antes de hacerse: la copia de los mods, el ajuste del chat y el puerto
        self.assertEqual([p[0] for p in self.pasos], ["mods", "props", "puerto_bedrock"])
        S.deshacer_paso(self.pasos[2])
        self.assertEqual((self.pc.de_root[1:], self.pc.pedido[2:]), ([GUION + "cerrar 19132"], ["--abierto no"]))

    def test_quitarlo_cierra_su_puerto(self):
        self.pc.r = {"puerto": 19133, "abierto": True, "chat": None}
        self.aplicar(False)
        self.assertTrue(self.pc.pedido[0].startswith("--quitar "))
        self.assertEqual((self.pc.de_root, [p[0] for p in self.pasos]), ([GUION + "cerrar 19133"], ["mods", "puerto_bedrock"]))

    def test_en_windows_el_puerto_lo_abre_su_boton(self):
        self.pc.modo = "windows"
        self.aplicar(True)
        self.assertEqual((self.pc.de_root, len(self.pc.pedido)), ([], 1))

    def test_sin_permiso_queda_instalado_y_se_puede_abrir_despues(self):
        self.pc.permiso = False
        self.aplicar(True)
        self.assertEqual(len(self.pc.pedido), 1)
        self.assertEqual(S.accion({"tipo": "puerto_bedrock"})[0], 1)
        self.pc.permiso = True
        self.assertEqual(S.accion({"tipo": "puerto_bedrock"})[0], 0)
        self.assertEqual(self.pc.pedido[-1], "--abierto si")

    def test_si_no_se_puede_lo_dice_antes_de_reiniciar(self):
        self.pc.falla = "Geyser todavía no funciona con Minecraft 26.4. Por ahora llega hasta 26.3."
        with mock.patch.object(S, "ejecutar_cambios") as ejecutar:
            self.assertEqual(S.accion({"tipo": "bedrock", "activo": True, "cuando": "ahora"}), (1, self.pc.falla))
            ejecutar.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, "^Geyser todavía no funciona"):
            self.aplicar(True)
        for malo in (None, "si", 1):
            with self.assertRaises(ValueError):
                S.accion({"tipo": "bedrock", "activo": malo})

    def test_lo_que_se_ve(self):
        self.assertEqual(S.ver_bedrock(), {**VER, "casa": "192.168.1.50", "windows": False})
        self.pc.modo = "windows"
        with mock.patch.object(S, "_winsrv", lambda: mock.Mock(estado_firewall=lambda: {"faltan": [25565]})):
            self.assertTrue(S.ver_bedrock()["abierto"])
        with mock.patch.object(S, "_winsrv", lambda: mock.Mock(estado_firewall=lambda: {"faltan": [19132]})):
            self.assertFalse(S.ver_bedrock()["abierto"])


class PruebaPunto(ConPc):
    """Un amigo de consola que nunca ha entrado: Minecraft no lo conoce y Floodgate lo busca en internet."""
    def setUp(self):
        super().setUp()
        self.lista, self.hay, self.dicho = ["Notch"], True, []
        self.poner("_rcon", self.rcon)
        self.poner("ESPERA_CONSOLA_S", 0)

    def rcon(self, orden):
        self.dicho.append(orden)
        if orden.startswith("whitelist add"):
            return "That player does not exist"
        if orden.startswith("fwhitelist") and not self.hay:
            return "Unknown or incomplete command, see below for error"
        if orden == "fwhitelist add Steve123":
            self.lista.append(".Steve123")
        return f"There are 2 whitelisted player(s): {', '.join(self.lista)}" if orden == "whitelist list" else ""

    def agregar(self, nombre):
        return S.accion({"tipo": "whitelist", "op": "add", "nombre": nombre})

    def test_se_agrega_sin_que_haya_entrado(self):
        self.assertEqual(self.agregar(".Steve123"), (0, "Agregaste a .Steve123 a la lista blanca."))
        self.assertEqual(self.dicho, ["whitelist add .Steve123", "fwhitelist add Steve123", "whitelist list"])

    def test_si_no_existe_o_falta_floodgate_dice_que_hacer(self):
        codigo, texto = self.agregar(".Steve")
        self.assertEqual((codigo, texto.split(".")[0]), (1, "No se encontró la cuenta de Xbox de Steve"))
        self.hay = False
        self.assertIn("Actívalo en Jugadores", self.agregar(".Steve123")[1])


class PruebaPantalla(pi.ConNavegador):
    INTERRUPTOR = "[data-cat=bedrock] .interruptor"

    def test_se_prende_y_en_windows_pide_el_puerto(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, pi.ajuste("bedrock"))
            g.tocar(self.INTERRUPTOR)
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#panelInvitar .lista-dirs").first.wait_for(state="visible")
            g.quieta()
            self.assertEqual([a for a in panel.enviadas("/api/accion")], [{"tipo": "bedrock", "activo": True, "cuando": "ahora"}, {"tipo": "firewall_windows"}])
            self.assertEqual((panel.bedrock["puesto"], g.p.locator(self.INTERRUPTOR).is_checked()), (True, True))
            self.assertIn("19132", g.p.locator("#panelInvitar .lista-dirs").first.inner_text())
            self.assertEqual(g.problemas(), [])

    def test_si_se_arrepiente_el_interruptor_vuelve(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, pi.ajuste("bedrock"))
            g.tocar(self.INTERRUPTOR)
            g.tocar("#modal .botones .btn:first-child")
            g.quieta()
            self.assertEqual((panel.enviadas("/api/accion"), g.p.locator(self.INTERRUPTOR).is_checked()), ([], False))

    def test_quien_no_es_dueno_solo_lo_ve(self):
        with Panel(modo="agente", permiso="ayudante") as panel, self.navegador.abrir(panel) as g:
            panel.bedrock.update(puesto=True, floodgate=True, novedad=True)
            pi.andar(g, pi.ajuste("bedrock"))
            g.p.locator("#panelInvitar .lista-dirs").first.wait_for(state="visible")
            self.assertEqual(g.p.locator("[data-cat=bedrock] input:enabled, [data-cat=bedrock] .alerta .btn").count(), 0)

    def test_juega_en_consola_pone_el_punto(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, (pi.menu("jugadores"), "#tab-lista"))
            for escrito, consola, sale in (("Notch", False, "Notch"), ("Steve 123", True, ".Steve_123"), (".Steve123", True, ".Steve123")):
                with self.subTest(escrito):
                    g.tocar("#jp-lista .acciones .btn:last-child")
                    g.p.locator("#modal input[type=text]").fill(escrito)
                    if consola:
                        g.tocar("#modal .interruptor")
                        self.assertIn(sale, g.p.locator("#modal").inner_text())
                    g.tocar("#modal .botones .btn:last-child")
                    g.quieta()
                    self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "whitelist", "op": "add", "nombre": sale})
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
