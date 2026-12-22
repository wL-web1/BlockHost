"""La logica de la app en los bordes: lo que pasa cuando algo falla a la mitad, con la PC del servidor de mentira.

    cd app && python -B -m unittest pruebas.prueba_logica -v
"""
import contextlib
import glob
import os
import re
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pruebas.programa import S  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class ConParches(unittest.TestCase):
    def parchar(self, **cambios):
        for nombre, valor in cambios.items():
            p = mock.patch.object(S, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def setUp(self):
        self.notas = []
        self.parchar(anotar=self.notas.append)


class _Diario:
    def __init__(self, prendido, pasos=()):
        self.datos, self.pasos, self.cerrado = {"prendido": prendido}, list(pasos), False

    def cerrar(self):
        self.cerrado = True


class PruebaTeletransporte(ConParches):
    def test_coordenadas_grandes_o_con_decimales_van_tal_cual(self):
        """{x:g} escribia 1.23457e+06: Minecraft no lo entiende, y ademas redondeaba."""
        self.parchar(_rcon=mock.Mock(return_value="ok"))
        casos = (((1234567, 70, -2345678.5), "1234567 70 -2345678.5"), ((10.0, 64, 0.25), "10 64 0.25"),
                 ((0.0000001, -64, 29999999.75), "0.0000001 -64 29999999.75"))
        for (x, y, z), sale in casos:
            with self.subTest(sale):
                S.accion({"tipo": "teleport", "jugador": "Ana", "destino": {"tipo": "coords", "dim": "overworld", "x": x, "y": y, "z": z}})
                self.assertEqual(S._rcon.call_args[0][0], f"execute in minecraft:overworld run tp Ana {sale}")


class PruebaDejarComoEstaba(ConParches):
    """Si el servidor estaba apagado antes del cambio, deshacerlo no lo deja prendido."""
    def test_sin_poder_prender_respeta_si_estaba_apagado(self):
        for prendido in (False, True):
            with self.subTest(prendido=prendido):
                self.parchar(_deshacer=mock.Mock(return_value=True), _mc=mock.Mock())
                S._no_prende_ni_sin_cambios(_Diario(prendido), RuntimeError("No contesta."))
                self.assertEqual(S._mc.call_args_list, [mock.call("start")] if prendido else [])

    def test_no_prendio_y_estaba_apagado(self):
        self.parchar(_mc=mock.Mock(), servidor_arranca=mock.Mock(return_value=False))
        d = _Diario(False)
        self.assertEqual(S._dejar_como_estaba(d), "Todo quedó como estaba.")
        self.assertEqual((S._mc.call_args_list, d.cerrado), ([], True))
        self.parchar(servidor_arranca=mock.Mock(return_value=True))
        self.assertEqual(S._dejar_como_estaba(_Diario(True)), "Todo quedó como estaba y el servidor volvió a prender.")
        self.assertEqual(S._mc.call_args_list, [mock.call("start")])


class _Sesion:
    def __init__(self, modo="windows"):
        self.modo, self.id_servidor, self.usuario, self._pw = modo, "otro", "ana", ""
        self.root = mock.Mock(return_value=(0, "", ""))

    @staticmethod
    def sh(texto):
        return "'" + texto + "'"

    @staticmethod
    def en_casa(*partes):
        return "/".join(partes)


class PruebaBorrarServidor(ConParches):
    def setUp(self):
        super().setUp()
        self.sesion = _Sesion()
        self.parchar(SESION=self.sesion, turno=contextlib.nullcontext, estado_instalacion=lambda: {"instalando": False, "servicio": True},
                     _servidor_prendido=lambda: True, _mc=mock.Mock(), _lista=lambda: [], _abrir=mock.Mock(), olvidar_proyecto=mock.Mock())

    def test_si_no_se_pudo_borrar_vuelve_a_prenderlo(self):
        self.parchar(_orden=mock.Mock(side_effect=ValueError("No se pudo respaldar.")))
        with self.assertRaises(ValueError):
            S.borrar("otro")
        self.assertEqual(S._mc.call_args_list, [mock.call("stop"), mock.call("start")])

    def test_si_no_se_quito_su_servicio_queda_anotado(self):
        self.sesion.modo = "remoto"
        self.sesion.root.side_effect = [(0, "", ""), (1, "", "no se pudo quitar la unidad")]
        self.parchar(_orden=mock.Mock(return_value={"ok": True}))
        with mock.patch("os.remove"):
            self.assertEqual(S.borrar("otro")[0], 0)
        self.assertTrue([n for n in self.notas if "no se pudo quitar la unidad" in n], self.notas)


class PruebaRecuperarAntesDeReemplazar(ConParches):
    """Cambiar de version o crear otro servidor encima: primero se arregla un cambio que haya quedado cortado."""
    def test_cambiar_version_y_crear_toman_el_turno(self):
        orden = []
        self.parchar(_recuperar=lambda: orden.append("recuperar"), _avisar=mock.Mock(), _json_de=mock.Mock(),
                     estado_instalacion=lambda: {"instalado": True, "instalando": False, "carpeta": True, "servicio": True, "puede": True},
                     _empezar=lambda op, respaldar: orden.append("empezar") or (0, "ok"), SESION=_Sesion())
        with mock.patch("diario.operacion", contextlib.nullcontext):
            S.cambiar_version({"servidor": "paper", "version": "1.21.1"})
            S.instalar_servidor({"servidor": "paper", "version": "1.21.1", "eula": True, "reemplazar": True})
        self.assertEqual(orden, ["recuperar", "empezar", "recuperar", "empezar"])


class PruebaReemplazoAMedias(ConParches):
    def test_si_no_se_pudo_mirar_se_mira_otra_vez(self):
        sesion = _Sesion("remoto")
        sesion._actual = object()
        sesion.ejecutar = mock.Mock(side_effect=ConnectionError("No contestó."))
        self.parchar(SESION=sesion, _MIRADA=[None])
        with self.assertRaises(ConnectionError):
            S.recuperar_reemplazo()
        sesion.ejecutar = mock.Mock(return_value=(0, "", ""))
        S.recuperar_reemplazo()
        sesion.ejecutar.assert_called_once()           # la segunda vez si miro
        S.recuperar_reemplazo()
        sesion.ejecutar.assert_called_once()           # y ya mirado bien, no otra vez


class PruebaGuardadoEnPausa(ConParches):
    def test_se_mira_al_entrar_y_despues_de_un_respaldo_cortado(self):
        sesion = _Sesion("remoto")
        sesion._actual = object()
        sesion.ejecutar = mock.Mock(return_value=(0, "EN_USO\n", ""))
        self.parchar(SESION=sesion, _SIN_PAUSA=[None])
        S.recuperar_guardado()
        sesion.ejecutar.return_value = (0, "", "")
        S.recuperar_guardado()          # el respaldo seguia: se mira otra vez
        S.recuperar_guardado()
        self.assertEqual(sesion.ejecutar.call_count, 2)
        self.assertIn("--reanudar", sesion.ejecutar.call_args[0][0])
        self.parchar(turno=contextlib.nullcontext)
        sesion.ejecutar.side_effect = TimeoutError("Tardó más de 1800 segundos y se canceló.")
        with self.assertRaises(TimeoutError):
            S.accion({"tipo": "respaldo_ahora"})
        sesion.ejecutar.side_effect = None
        S.recuperar_guardado()
        self.assertEqual(sesion.ejecutar.call_count, 4)


class PruebaMientrasSeInstala(ConParches):
    def test_ningun_cambio_empieza(self):
        """El turno se suelta al lanzar el instalador, que sigue solo varios minutos."""
        sesion = _Sesion("remoto")
        sesion.ejecutar = mock.Mock(return_value=(0, "INSTALANDO\n", ""))
        self.parchar(SESION=sesion)
        with self.assertRaisesRegex(ValueError, "instalando"), S.operacion():
            self.fail("no debia empezar")
        import reemplazo
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            w = mock.Mock(NOVA=t)
            self.parchar(SESION=_Sesion(), _winsrv=lambda: w)
            with reemplazo.turno(t), self.assertRaisesRegex(ValueError, "instalando"), S.operacion():
                self.fail("no debia empezar")
            with S.operacion():
                pass
        self.assertEqual([c.args for c in w.marcar_cambio.call_args_list], [(True,), (False,)])          # mientras se instala, ni la marca


class PruebaCopiarRespaldo(ConParches):
    ARCHIVO = "novamc-2026-01-01_0000.tar.gz"

    def test_del_servidor_abierto_y_sin_dejar_pedazos(self):
        import tempfile
        sesion = _Sesion("remoto")
        sesion.en_casa = lambda *p: "/".join(["BlockHost/servidores/otro", *p])
        with tempfile.TemporaryDirectory() as t:
            self.parchar(SESION=sesion, COPIAS_PC=t)

            def bajar(ruta, destino):
                with open(destino, "w") as f:
                    f.write(ruta)
                if falla:
                    raise RuntimeError("se corto")
            sesion.bajar, falla = bajar, True
            with self.assertRaises(RuntimeError):
                S.accion({"tipo": "copiar_respaldo", "archivo": self.ARCHIVO})
            self.assertEqual(os.listdir(t), [])
            falla = False
            S.accion({"tipo": "copiar_respaldo", "archivo": self.ARCHIVO})
            with open(os.path.join(t, self.ARCHIVO)) as f:
                self.assertEqual(f.read(), "BlockHost/servidores/otro/respaldos/" + self.ARCHIVO)

    def test_copiar_en_la_misma_pc_se_comprueba(self):
        import io
        with self.assertRaisesRegex(RuntimeError, "No se pudo copiar el respaldo"):
            S.progreso.copiar(io.BytesIO(b"cort"), io.BytesIO(), 8)


class PruebaPendientesDeCadaPC(ConParches):
    def setUp(self):
        super().setUp()
        import tempfile
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.parchar(PENDIENTES_F=os.path.join(t.name, "pendientes.json"), _hay_servidor_aqui=lambda: False)
        self.cambio = {"id": "a", "tipo": "mundo_borrar", "datos": {"x": 1}, "desc": "d", "cuando": "vacio"}

    def entrar(self, modo, host=""):
        s = _Sesion(modo)
        s.id_servidor, s.host = "principal", host
        self.parchar(SESION=s)

    def test_los_de_una_pc_no_se_aplican_en_otra(self):
        self.entrar("remoto", "192.168.1.5")
        S.guardar(S.pendientes_de(), [self.cambio])
        self.assertEqual(len(S._pendientes()), 1)
        for modo, host in (("remoto", "192.168.1.6"), ("windows", "")):
            self.entrar(modo, host)
            self.assertEqual(S._pendientes(), [])

    def test_los_de_antes_pasan_a_esa_pc_pero_esperan_a_la_persona(self):
        S.guardar(S.PENDIENTES_F, [self.cambio])          # no se sabe de que PC eran: solos no se aplican
        self.entrar("remoto", "192.168.1.5")
        self.assertEqual([p["cuando"] for p in S._pendientes()], ["manual"])
        self.entrar("remoto", "192.168.1.6")
        self.assertEqual(S._pendientes(), [])

    def test_si_aqui_hay_un_servidor_eran_suyos(self):
        self.parchar(_hay_servidor_aqui=lambda: True)
        S.guardar(S.PENDIENTES_F, [self.cambio])
        self.entrar("remoto", "192.168.1.5")
        self.assertEqual(S._pendientes(), [])
        self.entrar("windows")
        self.assertEqual(S._pendientes(), [self.cambio])


class PruebaErroresQueNoSeCallan(ConParches):
    def test_recuperar_cambio_solo_calla_que_otro_lo_este_haciendo(self):
        self.parchar(SESION=_Sesion())
        with mock.patch("diario.hay", return_value=True), mock.patch("diario.operacion", contextlib.nullcontext):
            for error, anotado in ((S.YA_HAY, False), ("Ese mundo no existe.", True)):
                with self.subTest(error), mock.patch.object(S, "_recuperar", side_effect=ValueError(error)):
                    self.notas.clear()
                    S.recuperar_cambio()
                    self.assertEqual(any(error in n for n in self.notas), anotado, self.notas)

    def test_aplicar_si_vacio_calla_la_consola_apagada_pero_no_lo_demas(self):
        pendientes = [{"id": "a", "cuando": "vacio"}]
        self.parchar(SESION=_Sesion(), _pendientes=lambda *a: pendientes)
        self.parchar(_rcon=mock.Mock(side_effect=RuntimeError("La consola no contesta.")))
        S.aplicar_si_vacio()                          # apagado o dormido: todavia no
        self.parchar(_rcon=mock.Mock(return_value="There are 0 of a max of 10 players online"))
        with mock.patch.object(S, "aplicar_pendientes", side_effect=ValueError(S.YA_HAY)):
            S.aplicar_si_vacio()                      # otro cambio le gano el turno: a la vuelta siguiente
        with mock.patch.object(S, "aplicar_pendientes", side_effect=S.NoSePudo("Falta Java.")), self.assertRaises(S.NoSePudo):
            S.aplicar_si_vacio()

    def test_vigilar_anota_lo_que_falla_al_aplicar(self):
        class Basta(BaseException):
            pass
        def aplicar_si_vacio():
            raise S.NoSePudo("Falta Java.")
        self.parchar(recuperar_cambio=lambda: None, recuperar_reemplazo=lambda: None, aplicar_si_vacio=aplicar_si_vacio)
        with mock.patch.object(S.REVISAR_YA, "wait", side_effect=Basta), self.assertRaises(Basta):
            S.vigilar_pendientes()
        self.assertTrue([n for n in self.notas if "Falta Java." in n], self.notas)


class PruebaMundosConCambioEnCurso(ConParches):
    def test_renombrar_y_su_lista_esperan_al_cambio(self):
        self.parchar(_gm=mock.Mock(side_effect=AssertionError("no debe tocar el mundo")))
        S.OPERACION.acquire()
        try:
            for d in ({"tipo": "mundo_renombrar", "nombre": "Viejo", "nuevo": "Nuevo"}, {"tipo": "lista_mundo", "nombre": "Viejo", "jugadores": ["Ana"]}):
                with self.subTest(d["tipo"]), self.assertRaisesRegex(ValueError, "Espera"):
                    S.accion(d)
        finally:
            S.OPERACION.release()


class PruebaDesinstalarAMedias(ConParches):
    def test_cualquier_diario_cortado_cuenta(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t, mock.patch("nucleo.DATOS", t), mock.patch.object(S, "_perfiles", lambda: []):
            self.assertFalse(S.quedo_a_medias())
            for nombre in ("cambio_en_curso_abc123.json", "cambio_en_curso-ana-192.168.1.5.json"):
                with self.subTest(nombre):
                    open(os.path.join(t, nombre), "w").close()
                    self.assertTrue(S.quedo_a_medias())
                    os.remove(os.path.join(t, nombre))


class PruebaHoraDelRespaldo(ConParches):
    def test_cambiar_solo_la_hora_no_prende_el_diario(self):
        sesion = _Sesion("remoto")
        self.parchar(SESION=sesion, de_servicio=lambda: [], ver_respaldos=lambda: {"diario": {"respaldo_diario": False, "hora_respaldo": "06:30"}})
        S._programar({"hora_respaldo": "05:00"})
        self.assertIn("respaldo_diario.py quitar", sesion.root.call_args[0][0])
        S._programar({"respaldo_diario": True})
        self.assertIn("respaldo_diario.py poner ana 06:30", sesion.root.call_args[0][0])        # la hora que tenia


class PruebaDetalles(ConParches):
    def test_numeros_solo_de_los_de_siempre(self):
        """"²".isdigit() es True y int("²") revienta: un puerto o un tiempo asi es un error claro, no un fallo."""
        self.parchar(guardar=mock.Mock(side_effect=AssertionError("no debe guardar")))
        with self.assertRaisesRegex(ValueError, "no es válido"):
            S._guardar_proyecto({"nombre": "Casa", "direcciones": [{"para": "Java", "direccion": "casa.example.com", "puerto": "²"}]})
        self.assertFalse(S.EN_VIVO["player-idle-timeout"][0]("²"))
        self.assertTrue(S.EN_VIVO["player-idle-timeout"][0]("30"))

    def test_opciones_de_windows_dice_guardado(self):
        with open(os.path.join(APP, "acciones.py"), encoding="utf-8") as f:
            self.assertEqual(f.read().count('"Guardado." if o else "Guardado."'), 0)

    def test_el_registro_de_la_instalacion_se_cierra_si_no_arranca(self):
        import tempfile
        abiertos = []
        abrir = open
        def espia(ruta, modo="r", *a, **k):
            f = abrir(ruta, modo, *a, **k)
            if str(ruta).endswith("instalacion.log"):
                abiertos.append(f)
            return f
        with tempfile.TemporaryDirectory() as t:
            w = mock.Mock(NOVA=t, entorno=lambda: {})
            with mock.patch.object(S, "_winsrv", lambda: w), mock.patch("builtins.open", espia), \
                    mock.patch("subprocess.Popen", side_effect=OSError("no hay programa")), self.assertRaises(OSError):
                S._instalar_windows({"tipo": "paper", "version": "1.21.1", "loader": ""})
            self.assertTrue(abiertos and all(f.closed for f in abiertos))

    def test_cambiar_un_archivo_del_servidor_lo_manda_al_disco(self):
        """Se va la luz justo despues: sin fsync, el archivo nuevo puede quedar vacio."""
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            import enlaces
            with mock.patch("os.fsync") as fsync:
                enlaces.escribir("server.properties", b"motd=Hola\n", t)
            self.assertTrue(fsync.called)
            for clase in (S.SesionWindows, S.SesionLocal):
                with self.subTest(clase.__name__), mock.patch("os.fsync") as fsync:
                    s = clase.__new__(clase)
                    with mock.patch.object(clase, "_ruta", lambda self, r: os.path.join(t, r), create=True):
                        s.escribir_bytes("x.txt", b"hola")
                    self.assertTrue(fsync.called)


class PruebaConfigConCandado(ConParches):
    def test_se_guarda_una_copia_con_el_candado(self):
        vistos = []
        self.parchar(guardar=lambda ruta, datos, **k: vistos.append((datos is S.CONFIG, S.CONFIG_LOCK.locked(), dict(datos))))
        with mock.patch.dict(S.CONFIG, {}):
            S.poner_config(nombre_mensajes="Hola")
            S.poner_config(quitar=("nombre_mensajes",))
        self.assertEqual([v[:2] for v in vistos], [(False, True), (False, True)])
        self.assertEqual((vistos[0][2]["nombre_mensajes"], "nombre_mensajes" in vistos[1][2]), ("Hola", False))

    def test_nadie_guarda_config_sin_el_candado(self):
        malos = []
        for f in set(glob.glob(os.path.join(APP, "*.py"))) - {os.path.join(APP, "nucleo.py")}:          # alli vive poner_config
            with open(f, encoding="utf-8") as h:
                texto = h.read()
            malos += [f"{os.path.basename(f)}: {m}" for m in re.findall(r"guardar\(CONFIG_F, CONFIG\)|(?<![\w.])CONFIG\[[^\]]+\] = |(?<![\w.])CONFIG\.(?:update|pop)\(", texto)]
        self.assertEqual(malos, [])

    def test_dos_hilos_a_la_vez_no_rompen_el_guardado(self):
        self.parchar(guardar=lambda ruta, datos, **k: [None for _ in datos.items()])
        errores = []
        def muchas(n):
            try:
                for i in range(300):
                    S.poner_config(**{f"prueba_{n}_{i % 7}": i})
            except Exception as e:
                errores.append(e)
        with mock.patch.dict(S.CONFIG, {}):
            hilos = [threading.Thread(target=muchas, args=(n,)) for n in range(4)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join()
        self.assertEqual(errores, [])


if __name__ == "__main__":
    unittest.main()
