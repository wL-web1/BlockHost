"""BlockDeck junto al reloj: que hace la X, cuando se ve el icono, que ofrece y que pasa mientras no hay ventana.
La ventana y el icono son de mentira: aqui solo se prueba quien decide."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402

M, A = S.modulos["segundo_plano"], S.modulos["actualizar"]
URL = "http://127.0.0.1:1/#t=x"


def estado(activo=True, jugadores=0, dormido=False):
    return {"minecraft": {"estado": {"en_linea": activo, "jugadores": jugadores, "dormido": dormido}}, "servicios": {"minecraft": {"activo": activo}}}


class Ventana:
    """Contesta la pregunta de la X si `pagina_viva`."""
    def __init__(self, al_pedir_cerrar, al_salir):
        self.pedido, self.abre, self.pagina_viva, self.seccion = [], True, True, "mundo/mundos"

    def abrir(self, url):
        self.pedido.append(("abrir", url))
        return self.abre

    def js(self, codigo):
        self.pedido.append(("js", codigo))
        if ("preguntarAlCerrar" in codigo or "dondeEstoy" in codigo) and self.pagina_viva:
            M.usar({"op": "contesta", "seccion": self.seccion})
        return True

    def cerrar(self):
        self.pedido.append(("cerrar",))

    def preparar(self):
        self.pedido.append(("preparar",))


class Bandeja:
    def __init__(self, al_abrir, al_elegir, menu):
        self.pedido, self.acepta, self.puesta = [], True, False

    def poner(self, espera_s=0):
        self.pedido.append(("poner", espera_s))
        self.puesta = self.acepta
        return self.acepta

    def quitar(self):
        self.puesta = False

    def decir(self, texto):
        self.texto = texto

    def avisar(self, titulo, texto):
        self.pedido.append(("avisar", titulo, texto))


class Base(unittest.TestCase):
    x = None

    def setUp(self):
        carpeta = self.enterContext(tempfile.TemporaryDirectory())
        self.sesion = mock.Mock(modo="windows", _pw="", json_remoto=mock.Mock(side_effect=lambda a: self.estado))
        self.estado, self.fin = estado(), []
        self.pin = {"hay": False, "bloqueada": False}
        self.w = mock.Mock(RUN_VENTANA="BlockDeckVentana")
        self.w.inicio_ventana_activado.return_value = self.w.apagado_en_windows.return_value = False
        for nombre, valor in (("AJUSTES_F", os.path.join(carpeta, "s.json")), ("Ventana", Ventana), ("Bandeja", Bandeja), ("SESION", self.sesion), ("CONTESTA_S", 0.05),
                              ("_winsrv", lambda: self.w), ("_pendientes", lambda: []), ("aplicar_escondida", mock.Mock()), ("anotar", mock.Mock()), ("RESIDENTE", [None])):
            self.enterContext(mock.patch.object(M, nombre, valor))
        self.enterContext(mock.patch.object(M.avisos, "_servidor", lambda: "Los primos"))
        self.enterContext(mock.patch.multiple(M.pin, usar_pin=mock.DEFAULT, estado_pin=lambda: self.pin, bloqueada=lambda: self.pin["bloqueada"]))
        M._guardar(x=self.x, idioma="es")
        self.r = M.RESIDENTE[0] = M.Residente(URL, mock.Mock(), lambda: (self.r.soltar(), self.fin.append("terminar")), lambda: self.fin.append("navegador"))
        self.v, self.b = self.r.ventana, self.r.bandeja

    def esperar(self, condicion):
        fin = time.monotonic() + 5
        while not condicion():
            self.assertLess(time.monotonic(), fin, "no paso")
            time.sleep(0.01)

    def ordenes(self):
        return [p[0] for p in self.v.pedido]


class LaPrimeraVez(Base):
    def test_pregunta_y_no_cierra_hasta_que_se_elija(self):
        self.r.mostrar()
        self.r.al_pedir_cerrar()
        self.assertEqual((self.ordenes(), self.fin, self.b.puesta), (["abrir", "js"], [], False))
        self.assertEqual(M.usar({"op": "elegir", "x": "reloj"})["x"], "reloj")
        self.esperar(lambda: self.b.puesta)
        self.esperar(lambda: self.ordenes()[-1] == "cerrar")
        self.assertEqual(self.fin, [])

    def test_cerrar_del_todo_cierra_y_se_recuerda(self):
        self.r.mostrar()
        self.r.al_pedir_cerrar()
        M.usar({"op": "elegir", "x": "cerrar"})
        self.esperar(lambda: self.fin == ["terminar"])
        self.assertEqual((M.leer()["x"], self.b.puesta), ("cerrar", False))

    def test_si_la_pagina_no_contesta_se_cierra_como_siempre(self):
        self.r.mostrar()
        self.v.pagina_viva = False
        self.r.al_pedir_cerrar()
        self.assertEqual(self.fin, ["terminar"])
        self.assertIsNone(M.leer()["x"])          # la proxima vez se vuelve a preguntar

    def test_sin_haber_entrado_o_con_el_pin_puesto_no_pregunta(self):
        for prepara in (lambda: setattr(self.sesion, "_pw", None), lambda: self.pin.update(bloqueada=True)):
            with self.subTest():
                self.setUp()
                prepara()
                self.r.mostrar()
                self.r.al_pedir_cerrar()
                self.assertEqual((self.fin, "js" in self.ordenes()), (["terminar"], False))


class ConReloj(Base):
    x = "reloj"

    def test_la_x_deja_el_icono_y_suelta_la_ventana(self):
        self.r.mostrar()
        self.r.al_pedir_cerrar()
        self.assertEqual((self.ordenes(), self.b.puesta, self.r.a_la_vista, self.fin), (["abrir", "js", "cerrar"], True, False, []))
        M.pin.usar_pin.assert_called_once_with({"op": "bloquear"})
        self.r.al_salir_ventana(True)          # el programa de la ventana termina: es lo que se le pidio
        self.assertEqual(self.fin, [])

    def test_vuelve_donde_estaba_y_quita_el_icono(self):
        self.r.mostrar(seccion="contenido/mods")
        self.r.al_pedir_cerrar()
        self.assertTrue(self.r.mostrar())
        self.assertEqual([p[1] for p in self.v.pedido if p[0] == "abrir"], [URL + "&p=contenido/mods", URL + "&p=mundo/mundos"])
        self.assertEqual((self.b.puesta, self.r.a_la_vista), (False, True))

    def test_con_la_pagina_trabada_tambien_se_esconde(self):
        self.r.mostrar()
        self.v.pagina_viva = False
        self.r.al_pedir_cerrar()
        self.assertTrue(self.b.puesta)
        self.r.mostrar()
        self.assertEqual(self.v.pedido[-1], ("abrir", URL))

    def test_una_seccion_rara_no_llega_a_la_direccion(self):
        M.usar({"op": "contesta", "seccion": "x&h=apagar"})
        self.r.mostrar()
        self.assertEqual(self.v.pedido, [("abrir", URL)])

    def test_si_la_ventana_no_abre_el_icono_se_queda(self):
        self.r.empezar_escondida()
        self.v.abre = False
        self.assertFalse(self.r.mostrar())
        self.assertTrue(self.b.puesta)
        self.assertEqual(self.b.pedido[-1][0], "avisar")

    def test_sin_icono_no_hay_segundo_plano(self):
        self.r.mostrar()
        self.b.acepta = False
        self.r.al_pedir_cerrar()
        self.assertEqual(self.fin, ["terminar"])

    def test_si_la_ventana_se_cae_queda_el_icono(self):
        self.r.mostrar()
        self.r.al_salir_ventana(True)
        self.assertEqual((self.b.puesta, self.fin), (True, []))

    def test_al_prender_la_pc_solo_sale_el_icono(self):
        self.assertTrue(self.r.empezar_escondida())
        self.assertEqual((self.v.pedido, self.b.pedido), ([], [("poner", M.BARRA_LISTA_S)]))

    def test_abrir_mientras_la_barra_no_esta_lista_no_cierra_blockdeck(self):
        """Al prender la PC el icono insiste un minuto. Si en eso se abre la ventana, el icono ya no hace falta."""
        def poner(espera_s=0):
            self.r.mostrar()          # la persona lo abre mientras tanto
            return False
        self.b.poner = poner
        self.assertTrue(self.r.empezar_escondida())
        self.assertTrue(self.r.a_la_vista)

    def test_un_cambio_en_curso_no_estorba_para_esconderse(self):
        self.r.mostrar()
        with S.modulos["nucleo"].OPERACION:
            self.r.al_pedir_cerrar()
            self.assertTrue(self.b.puesta)


class ConCerrar(Base):
    x = "cerrar"

    def test_la_x_cierra_todo(self):
        self.r.mostrar()
        self.r.al_pedir_cerrar()
        self.assertEqual((self.fin, self.b.pedido), (["terminar"], []))

    def test_espera_el_cambio_en_curso_y_lo_dice(self):
        self.r.mostrar()
        with S.modulos["nucleo"].OPERACION:
            t = threading.Thread(target=self.r.al_pedir_cerrar)
            t.start()
            self.esperar(lambda: "js" in self.ordenes())
            self.r.al_pedir_cerrar()          # insistir solo repite el aviso
            self.assertEqual(self.ordenes().count("js"), 2)
            self.assertEqual(self.fin, [])
        t.join(5)
        self.assertEqual(self.fin, ["terminar"])

    def test_si_la_ventana_se_cae_se_cierra(self):
        self.r.mostrar()
        self.r.al_salir_ventana(True)
        self.assertEqual(self.fin, ["terminar"])

    def test_mientras_se_cierra_no_se_abre_otra(self):
        self.r.saliendo = True
        self.assertEqual(M.usar({"op": "mostrar"}), {"ok": True})          # con False, la segunda copia abriria su propia ventana
        self.assertEqual((self.ordenes(), self.b.pedido[-1][2]), ([], M.texto("cerrando")))

    def test_si_nunca_pudo_abrirse_se_usa_el_navegador(self):
        self.r.mostrar()
        self.r.al_salir_ventana(False)
        self.assertEqual((self.fin, M.RESIDENTE[0], M.ver()), (["navegador"], None, {"puede": False}))


class ElMenu(Base):
    x = "reloj"

    def setUp(self):
        super().setUp()
        self.r.empezar_escondida()
        self.servicio = self.enterContext(mock.patch.object(M, "_servicio", return_value=True))

    def claves(self):
        self.r.refrescar()
        return [p[0] for p in self.r.menu() if p and p[2]]

    def test_dice_como_va(self):
        for e, dice, claves in ((estado(jugadores=2), ["Los primos: prendido", "2 jugando"], ["abrir", "apagar", "salir"]), (estado(jugadores=1), ["Los primos: prendido", "1 jugando"], ["abrir", "apagar", "salir"]),
                                (estado(), ["Los primos: prendido", "Nadie está jugando"], ["abrir", "apagar", "salir"]), (estado(False), ["Los primos: apagado"], ["abrir", "prender", "salir"]),
                                (estado(False, dormido=True), ["Los primos: durmiendo"], ["abrir", "prender", "salir"]), ({"raro": 1}, ["La PC del servidor no contesta"], ["abrir", "salir"])):
            with self.subTest(dice):
                self.estado = e
                self.assertEqual(self.claves(), claves)
                self.assertEqual([p[1] for p in self.r.menu() if p and not p[2]], dice)
                self.assertEqual(self.b.texto, "\n".join(["BlockDeck", *dice]))

    def test_sin_sesion_pide_abrir(self):
        self.sesion._pw = None
        self.assertEqual(self.claves(), ["abrir", "salir"])
        self.assertEqual(self.b.texto, "BlockDeck\nAbre BlockDeck para conectarte")

    def test_quien_solo_mira_no_prende_ni_apaga(self):
        self.sesion.modo, self.sesion.pedir = "agente", mock.Mock(side_effect=lambda *a, **k: (200, "", json.dumps(self.estado)))
        for permiso, medida, puede in (("mirar", [], False), ("medida", ["consola"], False), ("medida", ["prender"], True), ("ayudante", [], True), ("dueno", [], True)):
            with self.subTest(permiso=permiso, medida=medida):
                self.sesion.permiso, self.sesion.medida = permiso, medida
                self.assertEqual("apagar" in self.claves(), puede)

    def test_prender_y_apagar_sin_nadie(self):
        self.estado = estado(False)
        self.r.elegir("prender")
        self.estado = estado()
        self.r.elegir("apagar")
        self.assertEqual([c[0][0] for c in self.servicio.call_args_list], ["start", "stop"])
        self.assertEqual(self.v.pedido, [])

    def test_con_gente_jugando_pregunta_en_la_ventana(self):
        sin_saber = estado()
        sin_saber["minecraft"]["estado"]["en_linea"] = False
        for e in (estado(jugadores=1), sin_saber):
            with self.subTest(e):
                self.setUp()
                self.estado = e
                self.r.elegir("apagar")
                self.servicio.assert_not_called()
                self.assertEqual(self.v.pedido, [("abrir", URL + "&h=apagar")])

    def test_con_pin_lo_pide_la_ventana(self):
        self.pin["hay"] = True
        for que in ("prender", "apagar"):
            self.r.elegir(que)
        self.servicio.assert_not_called()
        self.assertEqual(self.v.pedido, [("abrir", URL + "&h=prender"), ("abrir", URL + "&h=apagar")])

    def test_dos_clics_no_lo_hacen_dos_veces_y_salir_espera(self):
        sigue, hechos = threading.Event(), []

        def lento(d):
            hechos.append(d)
            sigue.wait(5)
            return True
        self.servicio.side_effect = lento
        hilo = threading.Thread(target=self.r.elegir, args=("apagar",), daemon=True)
        hilo.start()
        self.esperar(lambda: hechos)
        self.r.elegir("apagar")
        fuera = threading.Thread(target=self.r.salir, daemon=True)
        fuera.start()
        time.sleep(0.05)
        self.assertEqual((len(hechos), self.fin), (1, []))
        sigue.set()
        self.esperar(lambda: self.fin == ["terminar"])

    def test_si_no_se_pudo_lo_dice(self):
        self.servicio.side_effect = RuntimeError("sin Java")
        self.r.elegir("prender")
        self.assertEqual(self.b.pedido[-1], ("avisar", "Los primos", "No se pudo prender el servidor. Abre BlockDeck para ver qué pasó."))
        self.assertIsNone(self.r.haciendo)

    def test_salir(self):
        self.r.elegir("salir")
        self.assertEqual((self.fin, self.b.puesta), (["terminar"], False))


class SinVentana(Base):
    x = "reloj"

    def setUp(self):
        super().setUp()
        self.r.empezar_escondida()
        self.t0 = self.r.desde

    def test_la_contrasena_de_una_pc_por_ip_se_olvida(self):
        self.sesion.modo = "remoto"
        self.r.vuelta(self.t0 + M.OLVIDAR_S - 1)
        self.sesion.cerrar.assert_not_called()
        with mock.patch.object(M, "_pendientes", lambda: [{"cuando": "vacio"}]):          # espera a que no haya nadie para aplicarse
            self.r.vuelta(self.t0 + M.OLVIDAR_S + 1)
        self.sesion.cerrar.assert_not_called()
        self.r.vuelta(self.t0 + M.OLVIDAR_S + 1)
        self.sesion.cerrar.assert_called_once_with()

    def test_en_esta_pc_no_se_olvida(self):
        self.r.vuelta(self.t0 + M.OLVIDAR_S * 10)
        self.sesion.cerrar.assert_not_called()

    def test_vuelve_a_entrar_sola_de_vez_en_cuando(self):
        self.sesion._pw = None
        for s in (10, 20, M.OTRA_VEZ_S + 1, M.OTRA_VEZ_S + 10):
            self.r.vuelta(self.t0 + s)
        self.assertEqual(self.r.entrar.call_count, 1)

    def test_se_actualiza_sola_solo_si_nadie_juega(self):
        tarde = self.t0 + M.OTRA_VEZ_S + 1
        for e, si in ((estado(jugadores=1), 0), ({"raro": 1}, 0), (estado(), 1)):
            self.estado, self.r.probe = e, self.t0
            self.r.vuelta(tarde)
            self.assertEqual(M.aplicar_escondida.call_count, si)

    def test_mientras_se_actualiza_no_abre_la_ventana(self):
        def aplicar():
            self.assertFalse(self.r.mostrar())
            return False
        M.aplicar_escondida.side_effect = aplicar
        self.r.vuelta(self.t0 + M.OTRA_VEZ_S + 1)
        M.aplicar_escondida.assert_called_once_with()
        self.assertEqual(self.b.pedido[-1][2], M.texto("actualizando"))
        self.assertTrue(self.r.mostrar())          # no habia nada nuevo: abre normal

    def test_el_instalador_le_puede_pedir_que_salga(self):
        self.assertEqual(M.usar({"op": "salir"}), {"ok": True})
        self.esperar(lambda: self.fin == ["terminar"])

    def test_con_la_ventana_abierta_no_se_cierra_por_el_instalador(self):
        self.r.mostrar()
        self.assertEqual(M.usar({"op": "salir"}), {"ok": False})
        self.assertEqual(self.fin, [])


class LosAjustes(Base):
    def test_se_cambian_y_se_ven(self):
        self.assertEqual(M.usar({"op": "ver", "idioma": "pt"}), {"puede": True, "x": None, "inicio": False, "apagado_en_windows": False})
        self.assertEqual(M.texto("salir"), "Sair do BlockDeck")
        self.assertEqual(M.usar({"op": "poner", "x": "reloj"})["x"], "reloj")
        self.assertEqual(M.usar({"op": "poner", "x": "inventado", "inicio": True})["x"], "reloj")
        self.w.poner_inicio_ventana.assert_called_once_with(True)

    def test_dice_la_verdad_si_windows_lo_tiene_apagado(self):
        self.w.apagado_en_windows.return_value = True
        self.assertFalse(M.ver()["apagado_en_windows"])
        self.w.inicio_ventana_activado.return_value = True
        self.assertTrue(M.ver()["apagado_en_windows"])

    def test_con_el_pin_puesto_no_se_cambia_nada(self):
        self.pin["bloqueada"] = True
        with self.assertRaises(ValueError):
            M.usar({"op": "poner", "x": "cerrar"})
        self.w.poner_inicio_ventana.assert_not_called()

    def test_en_linux_y_en_el_navegador_no_existe(self):
        M.RESIDENTE[0] = None
        self.assertEqual(M.usar({"op": "ver"}), {"puede": False})
        self.assertEqual(M.usar({"op": "mostrar"}), {"ok": False})
        with self.assertRaises(ValueError):
            M.usar({"op": "poner", "x": "reloj"})

    def test_un_archivo_roto_no_rompe_nada(self):
        with open(M.AJUSTES_F, "w") as f:
            f.write('["raro"]')
        self.assertIsNone(M.leer()["x"])


class Actualizarse(unittest.TestCase):
    def probar(self, info, sola=True, fallo=False):
        with mock.patch.object(A, "actualiza_sola", return_value=sola), mock.patch.object(A, "info_actualizacion", return_value=info), \
                mock.patch.object(A, "fallo_antes", return_value=fallo), mock.patch.object(A, "reiniciar_actualizacion") as r:
            return A.aplicar_escondida(), r

    def test_cuando(self):
        lista = {"lista": True, "nueva": "9.9.9"}
        for esperado, args in ((True, [lista]), (False, [{"lista": False, "nueva": "9.9.9"}]), (False, [{"lista": True, "nueva": None}]), (False, [lista, False]), (False, [lista, True, True])):
            with self.subTest(args):
                hizo, r = self.probar(*args)
                self.assertEqual((hizo, r.called), (esperado, esperado))
        r.assert_not_called()

    def test_vuelve_escondida(self):
        _, r = self.probar({"lista": True, "nueva": "9.9.9"})
        r.assert_called_once_with(escondida=True)
        with tempfile.TemporaryDirectory() as t, mock.patch.object(A, "guardar"), mock.patch.object(A, "SISTEMA", "windows"), mock.patch.object(A, "_winsrv"), mock.patch.object(A, "anotar"), \
                mock.patch.object(A, "_preparar_windows", return_value="x.ps1") as preparar, mock.patch.object(A.subprocess, "Popen"), mock.patch.object(A, "_salir_pronto"):
            A._aplicar_paquete({"ruta": os.path.join(t, "x.zip"), "version": "9.9.9"}, escondida=True)
        self.assertEqual(preparar.call_args[0][2], ["--junto-al-reloj"])


if __name__ == "__main__":
    unittest.main()
