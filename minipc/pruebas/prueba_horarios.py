"""Los horarios (minipc/horarios.py) con un reloj falso y un servidor de mentira: cada tarea corre una vez a su hora,
sigue ahi tras reiniciar, avisa antes y nunca se mete en medio de un cambio o de un respaldo.

  python minipc/pruebas/prueba_horarios.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import dormir_windows  # noqa: E402
import horarios  # noqa: E402
import horarios_systemd  # noqa: E402
import winsrv  # noqa: E402

SI = {"activo": True}
OTRO_PROCESO = """import sys, json
sys.path[:0] = sys.argv[1:3]
import horarios
from datetime import datetime
from prueba_horarios import Mundo
print(json.dumps([horarios.paso(sys.argv[3], Mundo(gente=0), datetime.fromisoformat(t)) for t in sys.argv[4:]]))
"""


class Mundo:
    """Un servidor de mentira."""

    def __init__(self, estado="prendido", gente=1):
        self.como, self.gente, self.ocupada, self.falla, self.dichos = estado, gente, False, False, []

    def estado(self):
        return self.como

    def ocupado(self):
        return self.ocupada

    def jugadores(self):
        return self.gente

    def mandar(self, orden):
        if self.falla:
            raise OSError("la consola no contesta")
        self.dichos.append(orden)

    def esperar(self, segundos):
        pass


class ConDatos(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.datos = carpeta.name
        self.mundo = Mundo()

    def poner(self, ahora="2026-03-01 00:00", **config):
        return horarios.guardar(self.datos, json.dumps(config), datetime.fromisoformat(ahora))

    def correr(self, desde, hasta, cada=timedelta(minutes=1)):
        """El reloj va de `desde` a `hasta`. -> [(hora, lo que hay que hacerle al servidor)]"""
        ahora, fin, hechas = datetime.fromisoformat(desde), datetime.fromisoformat(hasta), []
        while ahora <= fin:
            accion = horarios.paso(self.datos, self.mundo, ahora)
            if accion:
                hechas.append((ahora.strftime("%d %H:%M"), accion))
                self.mundo.como = "apagado" if accion == "stop" else "prendido"
            ahora += cada
        return hechas

    def textos(self):
        return [json.loads(d.partition(" @a ")[2])[1]["text"] for d in self.mundo.dichos]


class PruebaReloj(ConDatos):
    def test_cada_tarea_corre_una_vez_a_su_hora(self):
        self.poner(reinicio={**SI, "hora": "05:00"}, prender={**SI, "hora": "16:00"}, apagar={**SI, "hora": "23:00"},
                   mensajes=[{"hora": "18:30", "texto": "Hoy hay evento"}])
        self.mundo.como = "apagado"
        self.assertEqual(self.correr("2026-03-01 15:01", "2026-03-02 23:59"), [
            ("01 16:00", "start"), ("01 23:00", "stop"), ("02 16:00", "start"), ("02 23:00", "stop")])
        self.assertEqual(self.textos().count("Hoy hay evento"), 2)

    def test_el_reinicio_corre_cada_dia(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.assertEqual(self.correr("2026-03-01 00:01", "2026-03-03 23:59"), [("01 05:00", "restart"), ("02 05:00", "restart"), ("03 05:00", "restart")])

    def test_cada_quince_segundos_tampoco_repite(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.assertEqual(self.correr("2026-03-01 04:50:07", "2026-03-01 05:40", timedelta(seconds=15)), [("01 05:00", "restart")])

    def test_sigue_ahi_tras_reiniciar(self):
        """Todo esta en el disco: otro proceso (tras reiniciar la PC) no la repite ese dia y la hace al siguiente."""
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.assertEqual(self.correr("2026-03-01 04:50", "2026-03-01 05:00"), [("01 05:00", "restart")])
        r = subprocess.run([sys.executable, "-c", OTRO_PROCESO, AQUI, os.path.dirname(AQUI), self.datos,
                            "2026-03-01 05:01", "2026-03-01 05:20", "2026-03-02 05:00"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), '[null, null, "restart"]', r.stderr)

    def test_guardar_no_dispara_lo_que_ya_paso_hoy(self):
        self.poner("2026-03-01 15:00", reinicio={**SI, "hora": "14:50"})
        self.assertEqual(self.correr("2026-03-01 15:00", "2026-03-01 23:59"), [])
        self.assertEqual(self.correr("2026-03-02 14:40", "2026-03-02 14:55"), [("02 14:50", "restart")])

    def test_cambiar_la_hora_a_mas_tarde_la_hace_hoy(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.correr("2026-03-01 04:50", "2026-03-01 05:00")
        self.poner("2026-03-01 09:00", reinicio={**SI, "hora": "22:00"})
        self.assertEqual(self.correr("2026-03-01 21:50", "2026-03-01 22:10"), [("01 22:00", "restart")])

    def test_apagada_no_hace_nada(self):
        self.poner(reinicio={"activo": False, "hora": "05:00"})
        self.assertEqual(self.correr("2026-03-01 04:50", "2026-03-01 06:00"), [])
        self.assertEqual(self.mundo.dichos, [])

    def test_horario_de_verano(self):
        """La hora que se salta (02:30 no existe) se hace al llegar a las 3; la que se repite se hace una sola vez."""
        self.poner(reinicio={**SI, "hora": "02:30"})
        self.mundo.gente = 0
        self.assertEqual(self.correr("2026-03-01 02:00", "2026-03-01 02:59"), [("01 02:30", "restart")])
        self.assertEqual(self.correr("2026-03-02 01:50", "2026-03-02 01:59"), [])
        self.assertEqual(self.correr("2026-03-02 03:00", "2026-03-02 04:00"), [("02 03:00", "restart")])
        self.assertEqual(self.correr("2026-03-03 02:00", "2026-03-03 02:59"), [("03 02:30", "restart")])
        antes = len(self.mundo.dichos)
        self.assertEqual(self.correr("2026-03-03 02:00", "2026-03-03 04:00"), [])          # el reloj volvio a las 2
        self.assertEqual(len(self.mundo.dichos), antes)

    def test_un_reloj_loco_no_la_deja_trabada(self):
        self.poner("2031-01-01 04:59", reinicio={**SI, "hora": "05:00"})
        self.mundo.gente = 0
        self.correr("2031-01-01 05:00", "2031-01-01 05:01")
        self.correr("2026-03-01 04:00", "2026-03-01 04:58")
        self.assertEqual(self.correr("2026-03-01 04:59", "2026-03-01 05:05"), [("01 05:00", "restart")])


class PruebaDormida(ConDatos):
    """La PC estaba dormida o apagada a esa hora."""

    def test_el_reinicio_se_hace_si_es_poco_y_si_no_se_salta(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.mundo.gente = 0
        self.assertEqual(self.correr("2026-03-01 05:20", "2026-03-01 05:30"), [("01 05:20", "restart")])
        self.assertEqual(self.correr("2026-03-02 08:00", "2026-03-02 09:00"), [])
        self.assertEqual(horarios.ver(self.datos)["ultimo"]["como"], "tarde")

    def test_con_gente_avisa_un_minuto_antes_aunque_vaya_tarde(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.assertEqual(self.correr("2026-03-01 05:20", "2026-03-01 05:30"), [("01 05:21", "restart")])
        self.assertIn("El servidor se reinicia en 1 minuto.", self.textos())

    def test_prender_y_apagar_valen_hasta_que_toca_lo_contrario(self):
        self.poner(prender={**SI, "hora": "16:00"}, apagar={**SI, "hora": "23:00"})
        self.mundo = Mundo("apagado")
        self.assertEqual(self.correr("2026-03-01 21:00", "2026-03-01 21:05"), [("01 21:00", "start")])
        self.mundo.gente = 0
        self.assertEqual(self.correr("2026-03-02 08:00", "2026-03-02 08:05"), [("02 08:00", "stop")])      # dormida desde las 21:05
        self.assertEqual(self.correr("2026-03-02 23:30", "2026-03-02 23:35"), [])           # ni las 16:00 ni las 23:00: ya esta apagado

    def test_apagar_solo_no_te_saca_horas_despues(self):
        self.poner(apagar={**SI, "hora": "23:00"})
        self.assertEqual(self.correr("2026-03-02 08:00", "2026-03-02 09:00"), [])

    def test_un_mensaje_viejo_no_se_manda(self):
        self.poner(mensajes=[{"hora": "18:30", "texto": "Hoy hay evento"}])
        self.correr("2026-03-01 18:50", "2026-03-01 19:00")
        self.assertEqual(self.mundo.dichos, [])


class PruebaCuidados(ConDatos):
    def test_avisa_antes_de_reiniciar_y_de_apagar(self):
        self.poner(reinicio={**SI, "hora": "05:00"}, apagar={**SI, "hora": "23:00"})
        self.correr("2026-03-01 04:30", "2026-03-01 05:10")
        self.assertEqual(self.textos(), ["El servidor se reinicia en 5 minutos.", "El servidor se reinicia en 1 minuto.", "El servidor se reinicia en 10 segundos."])
        self.mundo.dichos.clear()
        self.correr("2026-03-01 22:30", "2026-03-01 23:10")
        self.assertEqual(self.textos()[0], "El servidor se apaga en 5 minutos.")

    def test_no_choca_con_un_cambio_ni_un_respaldo(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.mundo.ocupada = True
        self.assertEqual(self.correr("2026-03-01 04:50", "2026-03-01 05:12"), [])
        self.assertFalse(horarios.en_marcha(self.datos))
        self.mundo.ocupada = False
        self.assertEqual(self.correr("2026-03-01 05:13", "2026-03-01 06:00"), [("01 05:13", "restart")])

    def test_mientras_reinicia_nadie_empieza_un_cambio(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.mundo.gente = 0
        self.correr("2026-03-01 05:00", "2026-03-01 05:00")
        self.assertTrue(horarios.en_marcha(self.datos))
        with mock.patch.object(horarios.time, "time", return_value=horarios.time.time() + horarios.MARCHA_S + 1):
            self.assertFalse(horarios.en_marcha(self.datos))

    def test_no_prende_un_servidor_apagado_o_dormido(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        for dia, como in (("01", "apagado"), ("02", "dormido")):
            with self.subTest(como):
                self.mundo = Mundo(como)
                self.assertEqual(self.correr(f"2026-03-{dia} 04:50", f"2026-03-{dia} 05:40"), [])
                self.assertEqual(self.mundo.dichos, [])
                self.assertEqual(horarios.ver(self.datos)["ultimo"]["como"], "apagado")

    def test_apagar_uno_dormido_lo_deja_apagado_de_verdad(self):
        self.poner(apagar={**SI, "hora": "23:00"})
        self.mundo = Mundo("dormido")
        self.assertEqual(self.correr("2026-03-01 22:50", "2026-03-01 23:10"), [("01 23:00", "stop")])

    def test_sin_consola_reinicia_igual(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        self.mundo.falla, self.mundo.gente = True, None
        self.assertEqual(self.correr("2026-03-01 04:50", "2026-03-01 05:30"), [("01 05:00", "restart")])

    def test_un_mensaje_que_no_salio_se_intenta_otra_vez(self):
        self.poner(mensajes=[{"hora": "18:30", "texto": "Hola"}])
        self.mundo.falla = True
        self.correr("2026-03-01 18:30", "2026-03-01 18:31")
        self.mundo.falla = False
        self.correr("2026-03-01 18:32", "2026-03-01 18:50")
        self.assertEqual(self.textos(), ["Hola"])

    def test_el_mensaje_va_como_texto(self):
        malo = 'Hola "@a"}] \\ ñ'
        self.poner(mensajes=[{"hora": "18:30", "texto": malo}], emisor='Ana"')
        self.correr("2026-03-01 18:30", "2026-03-01 18:30")
        self.assertEqual(self.textos(), [malo])
        self.assertEqual(json.loads(self.mundo.dichos[0].partition(" @a ")[2])[0]["text"], '[Ana"] ')


class PruebaGuardar(ConDatos):
    def test_lo_que_no_vale(self):
        for malo in ({"reinicio": {**SI, "hora": "25:00"}}, {"reinicio": {"activo": "si", "hora": "05:00"}}, {"raro": 1}, [],
                     {"prender": {**SI, "hora": "08:00"}, "apagar": {**SI, "hora": "08:00"}}, {"mensajes": [{"hora": "08:00", "texto": " "}]},
                     {"mensajes": [{"hora": "08:00", "texto": "a\nb"}]}, {"mensajes": [{"hora": "08:00", "texto": "a" * 201}]},
                     {"mensajes": [{"hora": "08:00", "texto": "a"}] * 13}, {"mensajes": [{"hora": "08:00", "texto": "a", "id": "../x"}]}):
            with self.subTest(malo), self.assertRaises(ValueError):
                horarios.guardar(self.datos, json.dumps(malo), datetime(2026, 3, 1))
        with self.assertRaises(ValueError):
            horarios.guardar(self.datos, "{", datetime(2026, 3, 1))
        self.assertEqual(os.listdir(self.datos), [])

    def test_un_archivo_danado_es_como_no_tener_horarios(self):
        for texto in ("{", "[]", '{"reinicio": 5, "mensajes": [3]}'):
            with open(os.path.join(self.datos, "horarios.json"), "w", encoding="utf-8") as f:
                f.write(texto)
            self.assertFalse(horarios.hay(self.datos), texto)
            self.assertIsNone(horarios.paso(self.datos, self.mundo, datetime(2026, 3, 1, 5)))


class PruebaWindows(ConDatos):
    """Lo hace el vigilante de siempre, que sigue corriendo con la ventana cerrada."""

    def setUp(self):
        super().setUp()
        self.hecho = []
        activo = {"activo": True, "caido": False, "frenado": False, "instalado": True, "parado": False}
        for nombre, valor in {"NOVA": self.datos, "cambiando": lambda: False, "estado": lambda: dict(activo), "_rcon": lambda c: self.hecho.append(c) or "",
                              "detener": lambda *a, **k: self.hecho.append("detener") or True, "prender": lambda: self.hecho.append("prender"),
                              "quitar_freno": lambda: None, "jugadores_conectados": lambda: 0, "_mantener_despierta": lambda si: None,
                              "opciones": lambda: {**winsrv.OPCIONES_DEF, "respaldo_diario": False}}.items():
            self.cambiar(winsrv, nombre, valor)
        self.cambiar(horarios, "ESPERA_FINAL_S", 0)

    def cambiar(self, modulo, nombre, valor):
        parche = mock.patch.object(modulo, nombre, valor)
        parche.start()
        self.addCleanup(parche.stop)

    def vuelta(self, ahora):
        with mock.patch.object(horarios, "reloj", return_value=datetime.fromisoformat(ahora)):
            winsrv.vigilar_paso({})

    def test_el_vigilante_reinicia_una_vez(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        for ahora in ("2026-03-01 05:00:03", "2026-03-01 05:00:18", "2026-03-01 05:20"):
            self.vuelta(ahora)
        self.assertEqual([h for h in self.hecho if h in ("detener", "prender")], ["detener", "prender"])
        self.assertFalse(horarios.en_marcha(self.datos))

    def test_si_el_vigilante_se_corta_a_mitad_lo_prende_al_volver(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        with mock.patch.object(winsrv, "prender", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.vuelta("2026-03-01 05:00")
        with mock.patch.object(winsrv, "estado", return_value={"activo": False, "caido": False, "frenado": False, "instalado": True, "parado": True}):
            self.vuelta("2026-03-01 07:00")
            self.vuelta("2026-03-01 07:01")
        self.assertEqual([h for h in self.hecho if h in ("detener", "prender")], ["detener", "prender"])

    def test_dormido_lo_apaga_de_verdad(self):
        """Dormido, el vigilante contesta por Minecraft y lo prende si alguien entra: a la hora de apagar tiene que dejar de hacerlo."""
        self.poner(apagar={**SI, "hora": "05:00"})
        with open(os.path.join(self.datos, "dormido.json"), "w", encoding="utf-8") as f:
            json.dump({"durmiendo": True}, f)
        apagado = {"activo": False, "caido": False, "frenado": False, "instalado": True, "parado": True}
        with mock.patch.object(winsrv, "estado", return_value=apagado), mock.patch.object(dormir_windows, "estado", return_value={"estado": "durmiendo"}):
            self.vuelta("2026-03-01 05:00")
        self.assertEqual(self.hecho, ["detener"])
        self.assertTrue(os.path.exists(os.path.join(self.datos, "soltar-puerto")))

    def test_a_mitad_de_un_cambio_no_se_mete(self):
        self.poner(apagar={**SI, "hora": "05:00"})
        with mock.patch.object(winsrv, "cambiando", return_value=True):
            self.vuelta("2026-03-01 05:00")
        self.assertEqual(self.hecho, [])

    def test_un_error_no_para_al_vigilante(self):
        self.poner(reinicio={**SI, "hora": "05:00"})
        with mock.patch.object(horarios, "paso", side_effect=OSError("disco")), mock.patch.object(winsrv, "_anotar") as anotar:
            self.vuelta("2026-03-01 05:00")
        self.assertIn("disco", anotar.call_args[0][0])


class PruebaLinux(ConDatos):
    """Un reloj de systemd corre horarios.py cada minuto con el usuario; el programa solo dice que hacer con su codigo de salida."""

    def leer(self, nombre):
        with open(os.path.join(self.datos, nombre), encoding="utf-8") as f:
            return f.read()

    def test_unidades(self):
        llamadas = []
        self.assertEqual(horarios_systemd.poner("ana", "/home/ana", self.datos, lambda *a: llamadas.append(a) or 0, "minecraft-amigos"), "")
        unidad = self.leer("blockhost-horarios-amigos.service")
        for linea in ("User=ana", "Environment=BLOCKHOST_SERVIDOR=amigos", "ExecStart=/usr/bin/python3 /home/ana/BlockHost/horarios.py --paso",
                      "SuccessExitStatus=40 41 42"):
            self.assertIn(linea + "\n", unidad)
        (orden,) = [r for r in unidad.splitlines() if r.startswith("ExecStopPost=+")]
        for accion, codigo in horarios.CODIGOS.items():
            self.assertRegex(orden, rf" {codigo}\) [^)]*systemctl --no-block {accion} minecraft-amigos;")
        self.assertIn("test -e /run/blockhost-despertador-amigos.json && touch /run/blockhost-despertador-amigos.soltar;;", orden)      # si dormia, que no vuelva solo
        self.assertNotIn("ana", orden)                      # root nunca corre ni lee nada del usuario
        self.assertIn("OnCalendar=*-*-* *:*:00\n", self.leer("blockhost-horarios-amigos.timer"))
        self.assertEqual(llamadas, [("daemon-reload",), ("enable", "blockhost-horarios-amigos.timer"), ("restart", "blockhost-horarios-amigos.timer")])

    def test_la_orden_de_root_hace_solo_lo_suyo(self):
        """El texto que corre root, con un systemctl de mentira."""
        import shutil
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no hay sh")
        horarios_systemd.poner("ana", "/home/ana", self.datos, lambda *a: 0)
        orden = next(r for r in self.leer("blockhost-horarios.service").splitlines() if r.startswith("ExecStopPost=")).partition(" -c '")[2][:-1].replace("$$", "$")
        for codigo, esperado in (("0", ""), ("1", ""), ("KILL", ""), ("40", "reset-failed minecraft|--no-block start minecraft|"),
                                 ("41", "--no-block stop minecraft|"), ("42", "reset-failed minecraft|--no-block restart minecraft|")):
            r = subprocess.run([sh, "-c", 'systemctl() { printf "%s|" "$*"; }; touch() { :; }; ' + orden], capture_output=True, text=True,
                               env={**os.environ, "EXIT_STATUS": codigo})
            self.assertEqual((r.stdout, r.stderr), (esperado, ""), codigo)

    def test_no_acepta_nombres_raros(self):
        nunca = mock.Mock()
        for usuario, casa in (("root", "/root"), ("ana\nUser=root", "/home/ana"), ("ana", "/home/ana\nx")):
            self.assertTrue(horarios_systemd.poner(usuario, casa, self.datos, nunca))
        with self.assertRaises(ValueError):
            horarios_systemd.poner("ana", "/home/ana", self.datos, nunca, "ssh")
        nunca.assert_not_called()
        self.assertEqual(os.listdir(self.datos), [])

    def test_codigo_de_salida(self):
        for accion, codigo in (("restart", 42), ("start", 40), ("stop", 41), (None, 0)):
            with mock.patch.object(horarios, "paso", return_value=accion), mock.patch.object(horarios, "MundoLinux"):
                self.assertEqual(horarios.main(["--paso"]), codigo)

    def systemd(self, dice):
        return mock.patch.object(horarios.subprocess, "run", return_value=mock.Mock(stdout=dice + "\n"))

    def test_el_mundo_en_linux(self):
        m = horarios.MundoLinux(mock.Mock(datos=self.datos, respaldos=self.datos, servicio="minecraft"))
        for systemd, durmiendo, esperado in (("active", False, "prendido"), ("activating", False, "prendido"), ("inactive", False, "apagado"),
                                             ("failed", False, "apagado"), ("inactive", True, "dormido")):
            with open(os.path.join(self.datos, "despertador-estado.json"), "w", encoding="utf-8") as f:
                json.dump({"estado": "durmiendo" if durmiendo else "apagado"}, f)
            with self.systemd(systemd):
                self.assertEqual(m.estado(), esperado)
        with self.systemd("deactivating"):
            self.assertTrue(m.ocupado())
        with self.systemd("active"):
            self.assertFalse(m.ocupado())
            for nombre in (horarios.CAMBIO, "novamc-2026-03-01_0400.tar.gz.parcial"):
                ruta = os.path.join(self.datos, nombre)
                open(ruta, "w").close()
                self.assertTrue(m.ocupado(), nombre)
                viejo = horarios.time.time() - horarios.CAMBIO_S - 10
                os.utime(ruta, (viejo, viejo))
                self.assertFalse(m.ocupado(), nombre)


if __name__ == "__main__":
    unittest.main(verbosity=2)
