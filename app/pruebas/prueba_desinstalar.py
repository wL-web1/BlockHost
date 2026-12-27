# revisar: 4 por proceso
"""Desinstalar BlockDeck en una casa de mentira: que se quita, que se queda y que se le pregunta a la persona.

Nada de aqui sale de la casa: el borrado de verdad se niega con cualquier ruta de afuera, y el registro de Windows, el
Firewall y los demas procesos estan simulados.

    cd app && python -m unittest pruebas.prueba_desinstalar
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
for carpeta in (os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "minipc")):
    sys.path.insert(0, carpeta)
from pruebas.falso.casa import Casa  # noqa: E402

CASA = Casa()
S, W = CASA.S, CASA.W
D, I = S.modulos["desinstalar"], S.modulos["instalado"]
RESPALDO = "novamc-2026-01-01_0400.tar.gz"
ESCRIBIR, LEER = W._run_escribir, W._run_leer
BORRAR, PROCESOS = D._borrar_de_verdad, D.procesos          # las de verdad, antes de que setUp las cambie


def borrar_solo_en_la_casa(ruta):
    real = os.path.realpath(ruta).replace("\\\\?\\", "")
    if not real.startswith(CASA.raiz + os.sep):
        raise AssertionError(f"iba a borrar fuera de la casa de mentira: {ruta}")
    BORRAR(ruta)


def poner(*partes, texto="x"):
    ruta = os.path.join(*partes)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)
    return ruta


class Habla(I.Callado):
    """Una persona de mentira: contesta lo que diga `respuestas` y guarda lo que leyo."""
    def __init__(self, *respuestas, idioma="es"):
        super().__init__(idioma)
        self.respuestas, self.leyo = list(respuestas), []

    def avisar(self, texto):
        self.leyo.append(texto)

    def si_no(self, texto, normal):
        self.leyo.append(texto)
        return self.respuestas.pop(0)

    def reintentar(self, texto):
        self.leyo.append(texto)
        return self.respuestas.pop(0)


class Base(unittest.TestCase):
    def setUp(self):
        self.hogar, self.datos = CASA.raiz, S.DATOS
        os.makedirs(self.datos, exist_ok=True)          # la prueba de antes la borro
        CASA.entrar(self)
        self.sistema = {}
        for modulo, nombre, valor in ((W, "poner_inicio", None), (W, "poner_inicio_agente", None), (W, "inicio_activado", False), (W, "inicio_agente_activado", False),
                                      (W, "poner_inicio_ventana", None), (W, "inicio_ventana_activado", False), (W, "apagado_en_windows", False), (W, "lanzar_ventana", None), (S.modulos["ventanas"], "pedir", False),
                                      (W, "reglas_firewall", {25565}), (W, "tarea_activada", True), (W, "quitar_con_permiso", None), (W, "quitar_inicio", None), (W, "renovar_tarea", None), (W, "lanzar_agente", None), (W, "lanzar_guardian", None),
                                      (D, "procesos", []), (D, "instalando", False), (S.modulos["ventanas"], "ventana_abierta", False)):
            p = mock.patch.object(modulo, nombre, return_value=valor)
            self.sistema[nombre] = p.start()
            self.addCleanup(p.stop)
        import router
        p = mock.patch.object(router, "olvidar_de", return_value=True)          # nunca el router de esta casa
        self.olvidar = p.start()
        self.addCleanup(p.stop)
        for modulo, nombre, valor in ((S.modulos["nucleo"], "SISTEMA", "windows"), (D, "PAUSA_S", 0.01), (W, "PASO_APAGADO_S", 0.05),
                                      (D, "_borrar_de_verdad", borrar_solo_en_la_casa)):
            p = mock.patch.object(modulo, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.respaldos = os.path.join(self.hogar, "respaldos")
        self.mundo = poner(CASA.srv, "world", "level.dat")
        self.copia = poner(self.respaldos, RESPALDO)
        self.ajeno = poner(self.respaldos, "mis fotos.zip")
        for n in ("winsrv.py", "guardian.log", "java/21/bin/java.exe", "instalacion.json", "despertador-estado.json"):
            poner(CASA.nova, *n.split("/"))
        self.raro = poner(CASA.nova, "apuntes de Ana.txt")
        poner(self.datos, "config.json", texto="{}")

    def quedan(self, *partes):
        raiz = os.path.join(self.hogar, *partes)
        rutas = (os.path.relpath(os.path.join(c, a), raiz).replace(os.sep, "/") for c, _, aa in os.walk(raiz) for a in aa)
        return sorted(r for r in rutas if not r.endswith("cambio.lock"))

    def quitar(self, conservar):
        os.makedirs(self.datos, exist_ok=True)          # cada BlockDeck que se abre la crea
        self.assertEqual(D.quitar(conservar), [])

    def lista(self, *fichas):
        poner(CASA.nova, "servidores.json", texto=json.dumps({"version": 1, "servidores": list(fichas)}))


class QueSeQuita(Base):
    def test_conservando_quedan_mundos_respaldos_y_ajustes(self):
        antes = self.quedan("minecraft-server")
        self.quitar(conservar=True)
        self.assertEqual(self.quedan("minecraft-server"), antes)
        self.assertEqual(self.quedan("respaldos"), ["mis fotos.zip", RESPALDO])
        self.assertEqual(self.quedan("BlockHost"), ["apuntes de Ana.txt", "arranque.json"])
        self.assertFalse(os.path.exists(self.datos))

    def test_borrando_no_queda_nada_de_blockhost(self):
        poner(self.hogar, "minecraft-server-anterior-2026-01-01_000000", "world", "level.dat")
        self.quitar(conservar=False)
        for ruta in (CASA.srv, CASA.nova, self.datos, CASA.srv + "-anterior-2026-01-01_000000"):
            self.assertFalse(os.path.exists(ruta), ruta)
        self.assertEqual(self.quedan("respaldos"), ["mis fotos.zip"])          # eso no es de BlockDeck

    def test_la_segunda_copia_nunca_se_borra(self):
        for usb in (os.path.join(self.hogar, "usb"), os.path.join(CASA.nova, "copias")):          # aunque la pusiera dentro de BlockDeck
            with self.subTest(usb):
                copia = poner(usb, "novamc-respaldos", RESPALDO)
                poner(CASA.nova, "config.json", texto=json.dumps({"respaldos": {"carpeta": usb}}))
                self.assertEqual(D.otras_copias(), (os.path.dirname(copia),))
                self.quitar(conservar=False)
                self.assertTrue(os.path.exists(copia))

    def test_otros_servidores_aunque_vivan_en_otra_carpeta(self):
        lejos, cerca = os.path.join(self.hogar, "otro disco"), os.path.join(CASA.nova, "servidores", "dos")
        self.lista({"id": "principal"}, {"id": "dos"}, {"id": "tres", "casa": lejos})
        mundos = [poner(casa, "minecraft-server", "world", "level.dat") for casa in (cerca, lejos)]
        for casa in (cerca, lejos):
            poner(casa, "BlockHost", "guardian.log")
            poner(casa, "BlockHost", "arranque.json", texto="{}")
        self.quitar(conservar=True)
        self.assertTrue(all(map(os.path.exists, mundos)))
        self.assertEqual(self.quedan("otro disco"), ["BlockHost/arranque.json", "minecraft-server/world/level.dat"])
        self.assertTrue(os.path.exists(os.path.join(CASA.nova, "servidores.json")))
        otro = poner(lejos, "respaldos", "recetas.txt")
        poner(lejos, "respaldos", RESPALDO)
        self.quitar(conservar=False)
        self.assertEqual(self.quedan("otro disco"), ["respaldos/recetas.txt"])
        self.assertTrue(os.path.exists(otro) and os.path.exists(self.ajeno))
        self.assertFalse(os.path.exists(CASA.nova))

    def test_un_servidor_fuera_de_la_lista_tambien_se_dice(self):
        suelto = poner(CASA.nova, "servidores", "viejo", "minecraft-server", "world", "level.dat")
        carpeta = os.path.dirname(os.path.dirname(suelto))
        self.assertIn(carpeta, D.mundos_y_respaldos())
        self.quitar(conservar=True)
        self.assertTrue(os.path.exists(suelto))

    def test_nunca_la_carpeta_personal(self):
        with mock.patch.object(D, "_borrar_de_verdad") as borrar:          # aqui no se borra nada, ni en la casa
            for ruta in (self.hogar, os.path.dirname(self.hogar), os.path.splitdrive(self.hogar)[0] + os.sep):
                self.assertTrue(D.intocable(ruta))
                self.assertFalse(D.borrar_ruta(ruta))
            borrar.assert_not_called()
        self.assertFalse(D.intocable(CASA.srv))

    def test_un_acceso_a_otra_carpeta_no_se_sigue(self):
        fuera = poner(self.hogar, "fuera", "importante.txt")
        acceso = os.path.join(CASA.nova, "minipc")
        try:
            os.symlink(os.path.dirname(fuera), acceso, target_is_directory=True)
        except OSError:
            import _winapi
            _winapi.CreateJunction(os.path.dirname(fuera), acceso)
        self.quitar(conservar=True)
        self.assertFalse(os.path.lexists(acceso))
        self.assertTrue(os.path.exists(fuera))

    def test_archivos_de_solo_lectura(self):
        os.chmod(poner(CASA.nova, "java", "21", "legal", "aviso.txt"), 0o400)
        self.quitar(conservar=True)
        self.assertFalse(os.path.exists(os.path.join(CASA.nova, "java")))


class SinServidor(Base):
    """Quien instalo BlockDeck y nunca creo un servidor: no existe ni su carpeta."""
    def test_se_quita_igual(self):
        import shutil
        shutil.rmtree(CASA.nova)
        self.assertFalse(os.path.exists(CASA.nova))
        self.quitar(True)
        self.assertTrue(os.path.exists(self.mundo))

    @unittest.skipUnless(os.name == "nt", "el registro de Windows")
    def test_un_windows_donde_nada_se_prende_solo(self):
        import winreg
        clave = r"Software\BlockDeckPruebas-%d" % os.getpid()
        with mock.patch.object(W, "RUN_KEY", clave):          # una clave que no existe, nunca la de verdad
            ESCRIBIR("BlockHost", None)
            self.assertIsNone(LEER("BlockHost"))
            self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, clave)
            ESCRIBIR("BlockHost", "algo.exe")
            self.assertEqual(LEER("BlockHost"), "algo.exe")
            ESCRIBIR("BlockHost", None)
            self.assertIsNone(LEER("BlockHost"))


class ConCuidado(Base):
    def test_apaga_guardando_el_mundo(self):
        os.remove(self.mundo)          # que Minecraft cree el suyo
        W.prender()
        CASA.esperar(W.termino_de_prender)
        with mock.patch.object(W, "_rcon", wraps=W._rcon) as orden:
            self.quitar(conservar=True)
        orden.assert_called_once_with("stop")
        self.assertEqual(CASA.vivos(), [])
        self.sistema["quitar_inicio"].assert_called_once_with()
        for n in ("poner_inicio_agente", "poner_inicio_ventana"):
            self.sistema[n].assert_called_once_with(False)

    def test_de_todos_los_servidores_con_un_solo_permiso(self):
        """Los puertos y la tarea de cada uno, y Windows pregunta una sola vez."""
        self.lista({"id": "principal"}, {"id": "creativo", "nombre": "Creativo"})
        poner(self.hogar, "BlockHost", "servidores", "creativo", "BlockHost", "config.json", texto="{}")
        self.quitar(conservar=True)
        self.assertEqual(self.sistema["quitar_inicio"].call_count, 2)
        self.sistema["quitar_con_permiso"].assert_called_once()
        (ordenes,), _ = self.sistema["quitar_con_permiso"].call_args
        for algo in ('name="BlockHost Minecraft"', 'name="BlockHost Minecraft creativo"', 'name="BlockHost Agente"', "-TaskName 'BlockHost' ", "-TaskName 'BlockHost-creativo' "):
            self.assertEqual(sum(algo in o for o in ordenes), 1, algo)

    def test_si_no_se_apaga_no_borra_nada(self):
        antes = self.quedan()
        with mock.patch.object(W, "detener", return_value=False), self.assertRaises(D.NoSePudo):
            D.quitar(conservar=False)
        self.assertEqual(self.quedan(), antes)
        self.sistema["quitar_inicio"].assert_not_called()

    def test_a_mitad_de_un_cambio_no_empieza(self):
        with S.modulos["diario"].operacion(), self.assertRaisesRegex(D.NoSePudo, "^cambio$"):
            D.quitar(conservar=True)
        poner(CASA.nova, "reemplazo.json")
        with self.assertRaisesRegex(D.NoSePudo, "^a_medias$"):
            D.quitar(conservar=True)
        self.sistema["instalando"].return_value = True
        with self.assertRaisesRegex(D.NoSePudo, "^cambio$"):
            D.quitar(conservar=False)
        self.assertTrue(os.path.exists(self.datos))

    def test_solo_cierra_los_de_esta_persona(self):
        def falso(pid, nombre, casa):
            return mock.Mock(pid=pid, info={"name": nombre}, environ=lambda: {"USERPROFILE": casa, "HOME": casa})
        lista = [falso(-1, "BlockDeck.exe", CASA.raiz), falso(-2, "BlockDeck.exe", "C:\\Users\\otra"), falso(-3, "BlockDeck-instalar.exe", CASA.raiz)]
        with mock.patch("psutil.process_iter", return_value=lista):
            self.assertEqual([p.pid for p in PROCESOS()], [-1])


class EntradaDelRouter(Base):
    """La entrada que se abrio en el router no caduca sola: hay que cerrarla antes de perder router.json."""
    def test_se_cierra_la_de_cada_servidor_antes_de_borrar(self):
        self.lista({"id": "principal"}, {"id": "dos"})
        os.makedirs(os.path.join(CASA.nova, "servidores", "dos", "BlockHost"))
        poner(CASA.nova, "router.json", texto="{}")
        habia = []
        self.olvidar.side_effect = lambda p: habia.append((p.id, os.path.exists(os.path.join(CASA.nova, "router.json")))) or True
        self.quitar(conservar=False)
        self.assertEqual(habia, [("principal", True), ("dos", True)])

    def test_tambien_si_los_mundos_se_quedan(self):
        self.quitar(conservar=True)
        self.olvidar.assert_called_once()

    def test_si_no_se_apago_no_se_cierra(self):
        with mock.patch.object(W, "detener", return_value=False), self.assertRaises(D.NoSePudo):
            D.quitar(True)
        self.olvidar.assert_not_called()

    def test_si_el_router_no_contesta_se_desinstala_y_se_avisa(self):
        self.olvidar.return_value = False
        habla = Habla(True)
        self.assertEqual(I.quitar_blockhost(habla), I.BIEN)
        self.assertFalse(os.path.exists(self.datos))
        self.assertIn(I.TEXTOS["es"]["router"], habla.leyo[-1])

    def test_si_se_cerro_no_se_dice_nada(self):
        habla = Habla(True)
        I.quitar_blockhost(habla)
        self.assertNotIn(I.TEXTOS["es"]["router"], habla.leyo[-1])


class Conversacion(Base):
    def test_por_defecto_se_quedan(self):
        habla = Habla(True)
        self.assertEqual(I.quitar_blockhost(habla), I.BIEN)
        self.assertTrue(os.path.exists(self.mundo) and os.path.exists(self.copia))
        self.assertIn(CASA.srv, habla.leyo[0])          # se dice donde estan antes de preguntar...
        self.assertIn(CASA.srv, habla.leyo[-1])         # ...y al terminar

    def test_callado_nunca_borra(self):
        with mock.patch.object(I.Callado, "avisar"), mock.patch.object(os, "geteuid", return_value=1000, create=True):
            self.assertEqual(I.cli(["--desinstalar", "--silencio"]), I.BIEN)
        self.assertTrue(os.path.exists(self.mundo) and os.path.exists(self.copia))

    def test_borrar_solo_si_se_dice_dos_veces(self):
        for respuestas in ((None,), (False, None), (False, False, None)):
            self.assertEqual(I.quitar_blockhost(Habla(*respuestas)), I.CANCELADO)
            self.assertTrue(os.path.exists(self.datos) and os.path.exists(self.mundo))
        self.assertEqual(I.quitar_blockhost(Habla(False, False, True)), I.BIEN)          # se arrepiente: se quedan
        self.assertTrue(os.path.exists(self.mundo))

    def test_borrar_de_verdad(self):
        habla = Habla(False, True)
        self.assertEqual(I.quitar_blockhost(habla), I.BIEN)
        self.assertIn(CASA.srv, habla.leyo[1])
        self.assertFalse(os.path.exists(self.mundo) or os.path.exists(self.copia))

    def test_sin_mundos_no_pregunta(self):
        with mock.patch.object(D, "mundos_y_respaldos", return_value=()):
            habla = Habla()
            self.assertEqual(I.quitar_blockhost(habla), I.BIEN)
        self.assertNotIn(I.TEXTOS["es"]["quedan"][:20], habla.leyo[-1])

    def test_pide_cerrar_la_ventana(self):
        self.sistema["ventana_abierta"].side_effect = [True, True, False]
        self.assertEqual(I.quitar_blockhost(Habla(True, True, True)), I.BIEN)
        self.sistema["ventana_abierta"].side_effect = [True]
        self.assertEqual(I.quitar_blockhost(Habla(False)), I.CANCELADO)

    def test_junto_al_reloj_se_cierra_solo_y_no_molesta(self):
        self.sistema["pedir"].return_value = True
        self.sistema["ventana_abierta"].side_effect = [True, False, False]
        with mock.patch.object(I.time, "sleep"):
            self.assertEqual(I.quitar_blockhost(Habla(True)), I.BIEN)          # la unica pregunta es por los mundos
        self.sistema["pedir"].assert_called_once_with("salir")
        self.sistema["lanzar_ventana"].assert_not_called()

    def test_si_se_arrepiente_vuelve_junto_al_reloj(self):
        self.sistema["pedir"].return_value = True
        self.sistema["ventana_abierta"].side_effect = [False, False]
        self.assertEqual(I.quitar_blockhost(Habla(None)), I.CANCELADO)
        self.sistema["lanzar_ventana"].assert_called_once_with()

    def test_un_cambio_en_curso_junto_al_reloj_lo_decide_la_persona(self):
        self.sistema["pedir"].return_value = True
        self.sistema["ventana_abierta"].return_value = True
        with mock.patch.object(I, "ESPERA_ICONO_S", 0), mock.patch.object(I.time, "sleep"):
            self.assertEqual(I.soltar(Habla(False)), I.MAL)

    def test_un_fallo_raro_se_dice(self):
        with mock.patch.object(D, "quitar", side_effect=RuntimeError("x")), mock.patch.object(I.Callado, "avisar") as avisar, \
                mock.patch.object(os, "geteuid", return_value=1000, create=True):
            self.assertEqual(I.cli(["--desinstalar", "--silencio", "--idioma", "en"]), I.MAL)
        avisar.assert_called_with(I.TEXTOS["en"]["raro"])


class DelZipAlInstalado(Base):
    """Quien ya usaba el zip: los datos son los mismos, y lo que se prendia solo pasa a la copia instalada."""
    def test_estrenar(self):
        for n in ("inicio_activado", "inicio_agente_activado", "inicio_ventana_activado"):
            self.sistema[n].return_value = True
        os.remove(self.mundo)          # no es un mundo de verdad: con el, Minecraft se cierra por mundo danado
        antes = self.quedan()
        W.prender()
        with mock.patch.object(W, "parar_guardian") as parar:
            self.assertEqual(I.estrenar(Habla()), I.BIEN)
        parar.assert_called_once_with()
        for n in ("poner_inicio", "poner_inicio_agente", "poner_inicio_ventana"):
            self.sistema[n].assert_called_once_with(True)
        for n in ("lanzar_agente", "lanzar_guardian", "lanzar_ventana"):
            self.sistema[n].assert_called_once_with()
        self.assertTrue(CASA.vivos())          # el servidor de Minecraft no se apaga
        self.assertFalse(set(antes) - set(self.quedan()))

    def test_si_windows_lo_tiene_apagado_no_lo_abre(self):
        self.sistema["inicio_ventana_activado"].return_value = self.sistema["apagado_en_windows"].return_value = True
        self.assertEqual(I.estrenar(Habla()), I.BIEN)
        self.sistema["poner_inicio_ventana"].assert_called_once_with(True)          # apunta a esta copia, por si lo vuelve a prender
        self.sistema["lanzar_ventana"].assert_not_called()

    def test_no_prende_nada_que_no_estuviera(self):
        self.assertEqual(I.estrenar(Habla()), I.BIEN)
        self.sistema["poner_inicio"].assert_called_once_with(False)
        for n in ("poner_inicio_agente", "lanzar_agente", "lanzar_guardian", "poner_inicio_ventana", "lanzar_ventana"):
            self.sistema[n].assert_not_called()


class JavaOtraVez(Base):
    """Al desinstalar se fue Java y se quedo el servidor: al prenderlo se baja el mismo."""
    def prender(self, baja):
        self.java = os.path.join(CASA.nova, "java", "17", "bin", "java.exe")
        poner(CASA.nova, "arranque.json", texto=json.dumps({"java": self.java, "args": []}))

        def instalar(n, decir):
            self.assertEqual(n, 17)
            if not baja:
                raise W.java_propio.NoSePudo("No hay internet.")
            poner(self.java)
        with mock.patch.object(W.java_propio, "instalar", instalar), mock.patch.object(W, "CONSOLA", os.path.join(CASA.srv, "eula.txt", "no se puede")):
            W.prender()          # con Java ya puesto sigue adelante, y se para al ir a escribir en la consola

    def test_lo_baja(self):
        with self.assertRaises(OSError):
            self.prender(True)
        self.assertTrue(os.path.exists(self.java))

    def test_sin_internet_lo_dice(self):
        with self.assertRaisesRegex(RuntimeError, "No hay internet"):
            self.prender(False)


class AccesosDeLinux(unittest.TestCase):
    def test_instalar_pone_los_dos(self):
        import linux_agente
        with tempfile.TemporaryDirectory() as casa, mock.patch.dict(os.environ, {"HOME": casa, "USERPROFILE": casa, "LC_ALL": "en_US.UTF-8"}):
            linux_agente.crear_acceso_menu("/x/app/BlockDeck")
            with open(os.path.join(casa, ".local/share/applications/blockhost-desinstalar.desktop"), encoding="utf-8") as f:
                self.assertRegex(f.read(), r'(?s)Name=Uninstall BlockDeck\nExec="/x/app/BlockDeck" --desinstalar --menu\n.*Terminal=true')


if __name__ == "__main__":
    unittest.main()
