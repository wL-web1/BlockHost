# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Varios servidores en una PC: dos prendidos a la vez sin estorbarse, cada uno con sus respaldos, y nada cae en el que no es."""
import json
import os
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
from pruebas.falso.casa import WINDOWS, Casa  # noqa: E402
from pruebas.programa import S  # noqa: E402
from prueba_interfaz import ConNavegador, ajuste, andar  # noqa: E402
import despertador  # noqa: E402
import perfil  # noqa: E402
import router  # noqa: E402
import servidores  # noqa: E402

CONFIRMAR = "#modal .botones .btn:last-child"


@unittest.skipUnless(WINDOWS, "en Linux los prende systemd")
class DosALaVez(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.casa = Casa()
        cls.addClassCleanup(cls.casa.borrar)

    def setUp(self):
        casa = self.casa
        casa.mudar()
        casa.entrar(self)
        self.S = casa.S
        for modulo, nombre, valor in ((self.S, "PASO_ARRANQUE_WIN_S", 0.2), (self.S, "AVISO_S", 0), (casa.W, "PASO_APAGADO_S", 0.05)):
            p = mock.patch.object(modulo, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.uno = casa.puerto
        self.assertEqual(self.hacer("servidor_crear", nombre="Mis Amigos")[0], 0)
        self.dos = perfil.actual(casa.raiz, "mis-amigos")
        casa.mudar(self.dos.casa)
        casa.nuevo_servidor(matar=False)
        self.addCleanup(self.S.SESION._actual.__dict__.pop, "servidor", None)

    def hacer(self, tipo, **d):
        return (self.S.accion_varios if tipo.startswith("servidor_") else self.S.accion)({"tipo": tipo, **d})

    def abrir(self, ident):
        self.hacer("servidor_abrir", servidor=ident)

    def servicio(self, accion):
        self.hacer("servicio", nombre="minecraft", accion=accion)
        if accion == "start":
            self.assertTrue(self.S.servidor_arranca(20))

    def prendidos(self):
        return {x["id"] for x in self.S.ver_servidores()["servidores"] if x["prendido"]}

    def los_dos(self):
        self.servicio("start")
        self.abrir("principal")
        self.servicio("start")
        self.assertEqual(self.prendidos(), {"principal", "mis-amigos"})

    def test_apagar_uno_no_toca_al_otro(self):
        self.los_dos()
        self.servicio("stop")
        self.assertEqual(self.prendidos(), {"mis-amigos"})
        self.assertTrue(self.casa.N.ping_minecraft("127.0.0.1", self.casa.puerto).get("en_linea"))
        self.abrir("mis-amigos")
        self.servicio("stop")
        self.assertEqual(self.prendidos(), set())

    def test_los_respaldos_no_se_mezclan(self):
        for ident, casa in (("mis-amigos", self.dos.casa), ("principal", self.casa.raiz)):
            self.abrir(ident)
            with open(os.path.join(casa, "minecraft-server", "de-quien.txt"), "w", encoding="utf-8") as f:
                f.write(ident)
            codigo, msg = self.hacer("respaldo_ahora")
            self.assertEqual(codigo, 0, msg)
            uno, = self.S.ver_respaldos()["respaldos"]
            with tarfile.open(os.path.join(casa, "respaldos", uno["archivo"])) as t:
                self.assertEqual(t.extractfile("minecraft-server/de-quien.txt").read().decode(), ident)

    def test_borrar_apaga_respalda_y_deja_al_otro(self):
        self.los_dos()
        with self.assertRaisesRegex(ValueError, "Abre primero"):
            self.hacer("servidor_borrar", servidor="mis-amigos")
        self.abrir("mis-amigos")
        codigo, msg = self.hacer("servidor_borrar", servidor="mis-amigos")
        self.assertEqual(codigo, 0, msg)
        self.assertEqual((self.S.SESION.id_servidor, self.prendidos()), ("principal", {"principal"}))
        self.assertFalse(os.path.exists(self.dos.carpeta) or os.path.exists(self.dos.datos))
        self.assertEqual(len([n for n in os.listdir(self.dos.respaldos) if n.endswith(".tar.gz")]), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.casa.raiz, "minecraft-server", "server.properties")))
        self.hacer("servidor_crear", nombre="Mis amigos")           # el mismo nombre no cae en la carpeta del borrado
        self.assertEqual(self.S.SESION.id_servidor, "mis-amigos-2")

    def test_borrar_dice_si_la_entrada_del_router_siguio_abierta(self):
        orden = self.S.modulos["varios"]._orden
        with mock.patch.object(self.S.modulos["varios"], "_orden", lambda que, *a, **k: {**orden(que, *a, **k), **({"router": False} if que == "quitar" else {})}):
            codigo, msg = self.hacer("servidor_borrar", servidor="mis-amigos")
        self.assertEqual(codigo, 0)
        self.assertRegex(msg, r"^Servidor borrado\. Tu router no contestó.*\. Sus respaldos siguen en ")

    def test_si_el_respaldo_falla_no_se_borra_nada(self):
        with open(self.dos.respaldos, "w"):         # donde iria la carpeta hay un archivo
            pass
        with self.assertRaisesRegex(ValueError, "no se borró nada"):
            self.hacer("servidor_borrar", servidor="mis-amigos")
        self.assertEqual(self.S.SESION.id_servidor, "mis-amigos")
        self.assertTrue(os.path.isfile(os.path.join(self.dos.carpeta, "server.properties")))
        self.assertTrue(os.path.isfile(os.path.join(self.dos.datos, "arranque.json")))

    def test_los_pendientes_son_de_cada_uno_y_se_recuerda_el_abierto(self):
        self.S.cambio_con_reinicio("ajustes_servidor", {"cambios": {"motd": "Hola"}, "cuando": "manual"})
        self.abrir("principal")
        self.assertEqual(self.S._pendientes(), [])
        self.assertEqual({x["id"]: x["pendientes"] for x in self.S.ver_servidores()["servidores"]}, {"principal": 0, "mis-amigos": 1})
        self.abrir("mis-amigos")
        self.S.SESION.servidor = None
        self.S.retomar()
        self.assertEqual(self.S.SESION.id_servidor, "mis-amigos")

    def test_en_medio_de_un_cambio_no_se_abre_otro(self):
        with self.S.diario.operacion(), self.assertRaisesRegex(ValueError, "Ya se están aplicando"):
            self.abrir("principal")
        self.assertEqual(self.S.SESION.id_servidor, "mis-amigos")

    def test_en_windows_cada_uno_tiene_sus_reglas_y_su_arranque(self):
        W = self.casa.W
        self.abrir("mis-amigos")
        self.S._winsrv()
        otro = (W.REGLA_FW, W.REGLA_FW_RCON, W.RUN_SERVIDOR)
        self.assertEqual(W.comando_guardian()[-3:], ["guardian", "--servidor", "mis-amigos"])
        self.abrir("principal")
        self.S._winsrv()
        self.assertEqual((W.REGLA_FW, W.REGLA_FW_RCON, W.RUN_SERVIDOR), ("BlockHost Minecraft", "BlockHost consola interna", "BlockHost"))
        self.assertEqual(W.comando_guardian()[-1], "guardian")
        self.assertEqual(otro, ("BlockHost Minecraft mis-amigos", "BlockHost consola interna mis-amigos", "BlockHost-mis-amigos"))


class LaLista(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.hogar = t.name
        p = mock.patch.dict(os.environ, {"HOME": t.name, "USERPROFILE": t.name})
        p.start()
        self.addCleanup(p.stop)
        for v in (perfil.VARIABLE, "NOVAMC_DIR"):
            os.environ.pop(v, None)
        os.makedirs(os.path.join(self.hogar, "minecraft-server"))
        with open(os.path.join(self.hogar, "minecraft-server", "server.properties"), "w") as f:
            f.write("motd=x\n")

    def ids(self):
        return [p.id for p in perfil.todos()]

    def test_nombres(self):
        self.assertEqual(servidores.crear("Los Ñandúes  1")["id"], "los-nandues-1")
        self.assertEqual(servidores.crear("日本")["id"], "servidor")
        self.assertEqual(servidores.crear("Principal")["id"], "principal-2")
        for malo in ("", "   ", "x" * 41, "a\nb\x07"):
            with self.assertRaises(servidores.NoSePuede):
                servidores.crear(malo)
        self.assertEqual(self.ids(), ["principal", "los-nandues-1", "servidor", "principal-2"])
        for i in self.ids():
            self.assertTrue(perfil.ID_OK.fullmatch(i))

    def test_una_lista_danada_se_rehace_con_las_carpetas(self):
        servidores.crear("Uno")
        with open(perfil.registro(), "w") as f:
            f.write("{roto")
        servidores.crear("Dos")
        self.assertEqual(self.ids(), ["principal", "uno", "dos"])

    def test_borrado_el_primero_el_siguiente_usa_su_sitio(self):
        servidores.crear("Uno")
        os.makedirs(perfil.comun(), exist_ok=True)
        for n in ("arranque.json", "config.json", "respaldo.py", "servidores.json.bak"):
            with open(os.path.join(perfil.comun(), n), "w") as f:
                f.write("{}")
        with mock.patch.object(servidores, "_respaldar") as respaldar, mock.patch.object(servidores, "_soltar_windows"), mock.patch.object(servidores, "_prendidos", lambda p: set()):
            servidores.quitar("principal")
        respaldar.assert_called_once()
        self.assertEqual(self.ids(), ["uno"])
        self.assertEqual(sorted(n for n in os.listdir(perfil.comun()) if "." in n and n != "servidores.json"), ["respaldo.py", "servidores.json.bak"])      # los programas siguen
        self.assertEqual(servidores.crear("Otra vez")["id"], "principal")

    def _borrar_con_router(self, cerro, carpeta_ocupada=False):
        """-> (lo que contesta quitar, lo que habia en el momento de cerrar la entrada)"""
        servidores.crear("Uno")
        p, visto = perfil.actual(ident="uno"), []
        os.makedirs(p.carpeta)
        with open(os.path.join(p.datos, "router.json"), "w") as f:
            json.dump({"version": 1, "abierto": True, "puerto": 25570}, f)

        def olvidar_de(cual):
            visto.append((cual.id, os.path.exists(os.path.join(cual.datos, "router.json")), os.path.exists(cual.carpeta)))
            return cerro
        ocupada = mock.patch.object(servidores, "_borrar_carpeta", side_effect=servidores.NoSePuede("ocupada")) if carpeta_ocupada else mock.MagicMock()
        with mock.patch.object(router, "olvidar_de", olvidar_de), mock.patch.object(servidores, "_respaldar"), mock.patch.object(servidores, "_soltar_windows"), \
                mock.patch.object(servidores, "_prendidos", lambda p: set()), ocupada:
            try:
                return servidores.quitar("uno"), visto
            except servidores.NoSePuede:
                return None, visto

    def test_al_borrar_se_cierra_antes_la_entrada_del_router(self):
        r, visto = self._borrar_con_router(True)
        self.assertEqual((r["router"], visto), (True, [("uno", True, False)]))
        self.assertEqual(self.ids(), ["principal"])

    def test_si_el_router_no_contesta_se_borra_igual_y_se_dice(self):
        r, _ = self._borrar_con_router(False)
        self.assertFalse(r["router"])
        self.assertEqual(self.ids(), ["principal"])

    def test_si_no_se_pudo_borrar_la_entrada_sigue_abierta(self):
        self.assertEqual(self._borrar_con_router(True, carpeta_ocupada=True), (None, []))

    def test_la_ram_de_los_demas_cuenta(self):
        with mock.patch.object(servidores, "WINDOWS", True):
            servidores.crear("Uno")
            with open(os.path.join(perfil.casa_normal("uno"), "BlockHost", "arranque.json"), "w") as f:
                json.dump({"xmx": 3072}, f)
            self.assertEqual((servidores.ram_de_otros("principal"), servidores.ram_de_otros("uno")), (3072, 0))

    def test_como_root_solo_nombres_de_blockhost(self):
        for malo in ("../x", "a;b", "", "A"):
            with self.assertRaises(servidores.NoSePuede):
                servidores.quitar_servicio(malo)
        with tempfile.TemporaryDirectory() as systemd, mock.patch.object(servidores, "SYSTEMD", systemd), mock.patch.object(servidores.subprocess, "run") as correr:
            for n in ("minecraft-a.service", "minecraft-b-a.service", "minecraft.service", "novamc-respaldo-a.timer", "blockhost-despertador-a.service", "blockhost-entrada-a.timer"):
                with open(os.path.join(systemd, n), "w"):
                    pass
            servidores.quitar_servicio("a")
            self.assertEqual(sorted(os.listdir(systemd)), ["minecraft-b-a.service", "minecraft.service"])
        self.assertEqual({c.args[0][-1] for c in correr.call_args_list if "disable" in c.args[0]},
                         {"minecraft-a.service", "novamc-respaldo-a.timer", "blockhost-despertador-a.service", "blockhost-entrada-a.timer"})


class Dormido(unittest.TestCase):
    def test_cada_uno_con_su_servicio(self):
        self.addCleanup(despertador.usar, "principal")
        despertador.usar("amigos")
        self.assertEqual((despertador.RUTA_UNIDAD, despertador.BANDERA, despertador.SERVICIO_DEFECTO),
                         ("/etc/systemd/system/blockhost-despertador-amigos.service", "/run/blockhost-despertador-amigos.soltar", "minecraft-amigos"))
        self.assertIn("--demonio nova amigos\n", despertador._unidad("nova", "minecraft-amigos"))
        self.assertIn("--soltar amigos\n", despertador._dropin())
        self.assertEqual(despertador._casa("/home/nova"), os.path.join("/home/nova", "BlockHost", "servidores", "amigos"))
        despertador.usar("principal")
        self.assertIn("--demonio nova\n", despertador._unidad("nova", "minecraft"))
        with self.assertRaises(ValueError):
            despertador.usar("../x")


class SeEsperan(unittest.TestCase):
    def test_no_se_cambia_con_algo_a_medias_y_lo_nuevo_espera(self):
        uso, orden = S.EnUso(), []
        with uso.usando():
            with self.assertRaisesRegex(ValueError, "ocupado"), uso.solo(0.05):
                pass

        def otra():
            with uso.usando():
                orden.append("peticion")
        with uso.solo(1):
            h = threading.Thread(target=otra)
            h.start()
            time.sleep(0.1)
            orden.append("cambio")
        h.join(5)
        self.assertEqual(orden, ["cambio", "peticion"])


class Pantalla(ConNavegador):
    def test_abrir_crear_y_borrar(self):
        with Panel(varios=True) as panel, self.navegador.abrir(panel) as g:
            self.assertIn("Los primos", g.p.locator("#infoConexion").inner_text())
            g.tocar("#infoConexion")
            g.p.click("#modal .bv-opcion:has-text('Creativo')")          # se carga otra vez
            g.p.wait_for_selector("#infoConexion:has-text('Creativo')")
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "servidor_abrir", "servidor": "creativo"}])
            andar(g, ("#infoConexion", "#modal .btn[aria-label='Borrar Creativo']"))
            g.p.click(CONFIRMAR)
            g.p.wait_for_selector(".aviso:has-text('Sus respaldos siguen')")
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "servidor_borrar", "servidor": "creativo"})
            andar(g, ("#infoConexion", "#modal .bv-opcion:has-text('Crear otro servidor')"))
            g.p.fill("#modal input", "Aldea")
            g.p.click(CONFIRMAR)
            g.p.wait_for_selector(".inst-tarjeta")          # llega solo al asistente de siempre
            self.assertEqual(g.problemas(), [])

    def test_desde_ajustes_tambien_se_quedan_los_dos(self):
        for boton, llega in ((2, ".inst-tarjeta"), (3, ".c-tienda"), (4, "#pag-instalar input[type=file]")):
            with self.subTest(boton), Panel() as panel, self.navegador.abrir(panel) as g:
                andar(g, (*ajuste("version"), f"[data-cat=version] .ctl-boton:nth-child({boton})"))
                g.p.fill("#modal input", "Aldea")
                g.p.click(CONFIRMAR)
                g.p.locator(llega).first.wait_for(state="attached")
                self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "servidor_crear", "nombre": "Aldea"}])
                self.assertEqual(g.p.evaluate("[PAGINAS.instalar.sel.motd, sessionStorage.getItem('servidorNuevo')]"), ["Aldea", None])
                self.assertEqual(g.problemas(), [])

    def test_arrepentirse_de_crear_otro_vuelve_al_que_estaba_abierto(self):
        with Panel(varios=True) as panel, self.navegador.abrir(panel) as g:
            g.tocar("#infoConexion")
            g.p.click("#modal .bv-opcion:has-text('Creativo')")          # no es el primero de la lista
            g.p.wait_for_selector("#infoConexion:has-text('Creativo')")
            andar(g, ("#infoConexion", "#modal .bv-opcion:has-text('Crear otro servidor')"))
            g.p.fill("#modal input", "Aldea")
            g.p.click(CONFIRMAR)
            g.p.wait_for_selector(".inst-tarjeta")
            g.p.click(".inst-pie .btn:has-text('Atrás')")
            g.p.wait_for_selector("#infoConexion:has-text('Creativo')")
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "servidor_abrir", "servidor": "creativo"})
            self.assertEqual([s["id"] for s in panel.servidores], ["principal", "creativo", "nuevo"])      # no se borra nada
            self.assertEqual(g.problemas(), [])

    def test_si_otra_pc_abrio_otro_no_se_manda_nada_al_que_no_es(self):
        with Panel(modo="agente", varios=True) as panel, self.navegador.abrir(panel) as g:
            panel.abierto = "creativo"
            g.p.evaluate("api('/api/accion', { tipo: 'servicio', nombre: 'minecraft', accion: 'stop' }).catch(() => {})")
            g.p.wait_for_selector(".aviso:has-text('Desde otra PC se abrió otro servidor')")
            self.assertEqual(panel.enviadas("/api/accion"), [])

    def test_quien_solo_mira_no_cambia_nada(self):
        with Panel(modo="agente", varios=True, permiso="mirar") as panel, self.navegador.abrir(panel) as g:
            g.tocar("#infoConexion")
            self.assertEqual(g.p.locator("#modal .bv-opcion:enabled:has-text('Creativo')").count(), 0)
            self.assertEqual(g.p.locator("#modal .bv-opcion:has-text('Crear otro servidor'), #modal .sel-fila .btn[aria-label^=Borrar]").count(), 0)


if __name__ == "__main__":
    unittest.main()
