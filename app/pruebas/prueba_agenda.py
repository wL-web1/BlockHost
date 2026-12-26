# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Los horarios desde la app: guardarlos, dejarlos corriendo en Windows y en Linux, no chocar con un cambio y la pantalla.
Cuando corre cada uno lo prueba minipc/pruebas/prueba_horarios.py.

  python app/pruebas/prueba_agenda.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel, S  # noqa: E402

import horarios  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

APAGADOS = {"reinicio": {"activo": False, "hora": "05:00"}, "prender": {"activo": False, "hora": "16:00"}, "apagar": {"activo": False, "hora": "23:00"}, "mensajes": []}
PUESTO = {**APAGADOS, "reinicio": {"activo": True, "hora": "05:00"}}


class Pc:
    """La PC del servidor: horarios.py de verdad, con sus datos en una carpeta."""
    _pw, usuario, servicio, id_servidor = "x", "ana", "minecraft-amigos", "amigos"

    def __init__(self, modo, datos):
        self.modo, self.datos, self.pedido, self.programado, self.marcha = modo, datos, [], False, ""

    def ejecutar(self, orden, entrada=None, timeout=60):
        self.pedido.append(orden)
        if orden.endswith("--ver"):
            return 0, json.dumps({**horarios.ver(self.datos), "programado": self.programado}), ""
        if orden.endswith("--poner"):
            try:
                horarios.guardar(self.datos, entrada)
            except ValueError as e:
                return 1, str(e), ""
            return 0, "Guardado.", ""
        return 0, self.marcha if "find" in orden else "", ""

    def root(self, orden, extra="", timeout=60):
        self.pedido.append("root: " + orden)
        if self.programado is None:
            return 1, "", "Falta permiso"
        self.programado = " poner " in orden
        return 0, "Guardado.", ""

    def en_casa(self, *partes):
        return "/".join(["BlockHost/servidores/amigos", *partes])

    def sh(self, ruta):
        return "~/" + ruta


class ConPc(unittest.TestCase):
    modo = "remoto"

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.pc = Pc(self.modo, carpeta.name)
        for nombre, valor in {"SESION": self.pc, "anotar": lambda t: None}.items():
            p = mock.patch.object(S, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def poner(self, h):
        return S.accion({"tipo": "horarios", "horarios": h})

    def de_root(self):
        return [p[6:] for p in self.pc.pedido if p.startswith("root: ")]


class PruebaLinux(ConPc):
    def test_solo_pide_permiso_para_empezar_y_para_quitar(self):
        guion = "python3 /home/ana/BlockHost/horarios_systemd.py "
        self.assertEqual(self.poner(PUESTO), (0, "Guardado."))
        self.assertEqual(self.poner({**PUESTO, "mensajes": [{"hora": "18:00", "texto": "Hola"}]}), (0, "Guardado."))
        self.assertEqual(self.de_root(), [guion + "poner ana minecraft-amigos"])
        self.assertEqual(self.poner(APAGADOS), (0, "Guardado."))
        self.assertEqual(self.de_root()[1:], [guion + "quitar minecraft-amigos"])

    def test_si_no_se_pudo_programar_lo_dice(self):
        self.pc.programado = None
        codigo, texto = self.poner(PUESTO)
        self.assertEqual((codigo, texto), (1, S.NO_CORREN))
        self.assertTrue(S.ver_horarios()["hay"])

    def test_lo_que_no_vale_no_se_guarda(self):
        self.assertEqual(self.poner({**PUESTO, "reinicio": {"activo": True, "hora": "5:00; id"}})[0], 1)
        for malo in (None, [], "x"):
            with self.assertRaises(ValueError):
                self.poner(malo)
        self.assertEqual((os.listdir(self.pc.datos), self.de_root()), ([], []))

    def test_hablan_con_el_nombre_de_la_app(self):
        with mock.patch.dict(S.CONFIG, nombre_mensajes="Servidor"), mock.patch.object(S, "guardar"):
            S.accion({"tipo": "nombre_mensajes", "valor": "Nova"})
            self.assertEqual(os.listdir(self.pc.datos), [])                  # sin horarios no hay nada que cambiar
            self.poner(PUESTO)
            S.accion({"tipo": "nombre_mensajes", "valor": "La Granja"})
        self.assertEqual(horarios.leer(self.pc.datos)["emisor"], "La Granja")

    def test_un_cambio_deja_su_marca_mientras_dura(self):
        with S.operacion():
            self.assertIn("touch ~/BlockHost/servidores/amigos/BlockHost/cambio-en-curso", self.pc.pedido[-1])
        self.assertEqual(self.pc.pedido[-1], "rm -f ~/BlockHost/servidores/amigos/BlockHost/cambio-en-curso")

    def test_mientras_un_horario_reinicia_no_empieza_un_cambio(self):
        self.pc.marcha = "/home/ana/BlockHost/horario-en-marcha\n"
        with self.assertRaisesRegex(ValueError, "por su horario"), S.operacion():
            self.fail("no debia empezar")
        self.assertIn("rm -f", self.pc.pedido[-1])
        self.assertFalse(S.OPERACION.locked())


class PruebaWindows(ConPc):
    modo = "windows"

    def setUp(self):
        super().setUp()
        self.w = mock.Mock(NOVA=self.pc.datos, **{"guardian_vivo.return_value": 7, "inicio_activado.return_value": False})
        p = mock.patch.object(S, "_winsrv", lambda: self.w)
        p.start()
        self.addCleanup(p.stop)

    def test_queda_corriendo_el_vigilante_tambien_al_reiniciar(self):
        self.assertEqual(self.poner(PUESTO), (0, "Guardado."))
        self.w.poner_inicio.assert_called_once_with(False)                   # no prende el servidor con Windows si no se pidio
        self.w.lanzar_guardian.assert_called_once_with()
        self.assertEqual(self.de_root(), [])
        self.assertTrue(S.ver_horarios()["programado"])

    def test_un_cambio_y_un_horario_no_van_a_la_vez(self):
        with S.operacion():
            self.w.marcar_cambio.assert_called_with(True)
        horarios.marcar(self.pc.datos)
        with self.assertRaisesRegex(ValueError, "por su horario"), S.operacion():
            self.fail("no debia empezar")
        self.w.marcar_cambio.assert_called_with(False)


class PruebaInicioDeWindows(unittest.TestCase):
    """Lo que queda en el arranque de Windows, sin tocar el registro."""

    def test_que_arranca_con_windows(self):
        import winsrv
        with tempfile.TemporaryDirectory() as datos, mock.patch.object(winsrv, "NOVA", datos), mock.patch.object(winsrv, "_run_escribir") as escribir:
            def queda(activo):
                winsrv.poner_inicio(activo)
                nombre, linea = escribir.call_args[0]
                self.assertEqual(nombre, "BlockHost")
                return linea and linea.partition("guardian")[2].strip()
            self.assertEqual((queda(True), queda(False)), ("--prender", None))
            horarios.guardar(datos, json.dumps(PUESTO))
            self.assertEqual((queda(True), queda(False)), ("--prender", ""))
        for linea, esperado in ((None, False), ('x.exe guardian --prender', os.name == "nt"), ("x.exe guardian", False)):
            with mock.patch.object(winsrv, "_run_leer", return_value=linea):
                self.assertEqual(winsrv.inicio_activado(), esperado)


class PruebaPantalla(pi.ConNavegador):
    def test_poner_y_quitar(self):
        with Panel(vacio=True) as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, pi.ajuste("horarios"))
            enviado = lambda: panel.enviadas("/api/accion")[-1]["horarios"]
            g.tocar("[data-cat=horarios] [aria-label='Reiniciar cada día']")
            g.quieta()
            self.assertEqual(enviado()["reinicio"], {"activo": True, "hora": "05:00"})
            g.p.locator("[data-cat=horarios] input[type=time]").first.fill("06:30")
            g.quieta()
            self.assertEqual(enviado()["reinicio"], {"activo": True, "hora": "06:30"})
            g.tocar("[data-cat=horarios] .lista-filas .btn")
            g.p.locator("#modal input[type=text]").fill("<b>Hoy</b> hay evento")
            g.tocar("#modal .botones .btn:last-child")
            g.quieta()
            self.assertEqual(enviado()["mensajes"], [{"hora": "18:00", "texto": "<b>Hoy</b> hay evento"}])
            self.assertIn("<b>Hoy</b> hay evento", g.p.locator("[data-cat=horarios] .fila-item").inner_text())
            g.tocar("[data-cat=horarios] .fila-item .btn")
            g.quieta()
            self.assertEqual(enviado()["mensajes"], [])
            self.assertEqual(g.problemas(), [])

    def test_quien_no_es_dueno_solo_los_ve(self):
        with Panel(modo="agente", permiso="ayudante") as panel, self.navegador.abrir(panel) as g:
            pi.andar(g, pi.ajuste("horarios"))
            g.p.locator("[data-cat=horarios] .alerta.INFO").wait_for(state="visible")
            self.assertEqual(g.p.locator("[data-cat=horarios] input:enabled").count(), 0)
            self.assertEqual(g.p.locator("[data-cat=horarios] .cat-panel .btn").count(), 0)


if __name__ == "__main__":
    unittest.main()
