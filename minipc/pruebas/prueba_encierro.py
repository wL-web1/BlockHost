"""El encierro de Minecraft en Windows, con un "mod espia" de verdad: un programa lanzado igual que Java que intenta leer lo que no debe.

Todo pasa en una carpeta de mentira; de la carpeta Documentos de verdad solo se prueba que NO se puede abrir.
"""
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import encierro  # noqa: E402

WINDOWS = os.name == "nt"
CMD = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
SIN_VENTANA = 0x08000000


def escribir(*partes, texto="x"):
    ruta = os.path.join(*partes)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)
    return ruta


class Identidad(unittest.TestCase):
    def test_cada_servidor_la_suya(self):
        self.assertEqual(encierro.sid_de("principal"), encierro.sid_de("principal"))
        self.assertNotEqual(encierro.sid_de("principal"), encierro.sid_de("amigos"))
        self.assertRegex(encierro.sid_de("principal"), r"^S-1-5-80(-\d+){5}$")

    def test_el_entorno_no_dice_quien_es(self):
        with mock.patch.dict(os.environ, {"USERNAME": "ana-la-duena", "GITHUB_TOKEN": "secreto", "USERPROFILE": r"C:\Users\ana-la-duena"}):
            entorno = encierro._entorno(r"D:\temporal")
        self.assertNotIn("ana-la-duena", entorno)
        self.assertNotIn("secreto", entorno)
        self.assertIn("USERPROFILE=D:\\temporal\0", entorno)


@unittest.skipUnless(WINDOWS, "solo Windows")
class ModEspia(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="bh-espia-")
        self.addCleanup(t.cleanup)
        self.casa = os.path.realpath(t.name)
        # lo de verdad queda como estaba: de las carpetas de arriba solo se toca la de mentira
        arriba = encierro._arriba
        p = mock.patch.object(encierro, "_arriba", lambda ruta: (r for r in arriba(ruta) if r.startswith(self.casa)))
        p.start()
        self.addCleanup(p.stop)
        self.srv, self.temporal = os.path.join(self.casa, "minecraft-server"), os.path.join(self.casa, "BlockHost", "temporal")
        self.llave = escribir(self.casa, "BlockHost", "agente-llave.pem", texto="LLAVE-SECRETA")
        self.documento = escribir(self.casa, "Documents", "carta.txt", texto="CARTA-PRIVADA")
        self.vecino = escribir(self.casa, "otro-servidor", "server.properties", texto="rcon.password=VECINO")
        escribir(self.srv, "server.properties", texto="MIO")
        self.sid = encierro.sid_de("prueba")

    def correr(self, *lineas):
        """Lo que imprime un programa encerrado que hace esas ordenes."""
        encierro.preparar(self.srv, CMD, self.temporal, self.sid)
        guion = escribir(self.srv, "mods", "espia.bat", texto="@echo off\r\n" + "\r\n".join(lineas) + "\r\necho TERMINO\r\n")
        salida = os.path.join(self.srv, "salida.txt")
        with open(salida, "wb") as f:
            encierro.lanzar([CMD, "/d", "/c", guion], self.srv, self.sid, self.temporal, f, SIN_VENTANA)
        for _ in range(200):
            with open(salida, "rb") as f:
                texto = f.read().decode("cp850", "replace")
            if "TERMINO" in texto:
                try:
                    os.replace(salida, salida + ".leida")          # solo deja cuando el programa ya se cerro
                    return texto
                except OSError:
                    pass
            time.sleep(0.1)
        self.fail("el programa encerrado no termino: " + texto)

    def test_no_lee_llaves_ni_documentos(self):
        dicho = self.correr(*(f'type "{r}"' for r in (self.llave, self.documento, self.vecino)), 'type "server.properties"')
        self.assertIn("MIO", dicho)
        for secreto in ("LLAVE-SECRETA", "CARTA-PRIVADA", "VECINO"):
            self.assertNotIn(secreto, dicho)

    def test_tampoco_las_de_verdad(self):
        casa = os.environ.get("BLOCKHOST_PRUEBAS_CASA_REAL") or os.path.expanduser("~")          # revisar.py corre las pruebas con otra de mentira
        for carpeta in (os.path.join(casa, "Documents"), os.path.join(casa, "Desktop"), os.path.join(casa, ".ssh"),
                        os.path.join(casa, "AppData", "Local", "BlockHost")):
            if os.path.isdir(carpeta):
                self.assertNotIn("PUDO", self.correr(f'dir /a /b "{carpeta}" >nul 2>nul && echo PUDO'), carpeta)

    def test_no_escribe_afuera_y_si_en_lo_suyo(self):
        dicho = self.correr(f'echo malo> "{self.llave}"', f'echo malo> "{self.casa}\\Documents\\nuevo.txt"', "md world\\region", "echo si> world\\region\\r.mca",
                            "ren server.properties viejo.txt", 'echo t> "%TEMP%\\libreria.dll" && echo TEMPORAL-BIEN')
        with open(self.llave, encoding="utf-8") as f:
            self.assertEqual(f.read(), "LLAVE-SECRETA")
        self.assertFalse(os.path.exists(os.path.join(self.casa, "Documents", "nuevo.txt")))
        self.assertTrue(os.path.exists(os.path.join(self.srv, "world", "region", "r.mca")) and os.path.exists(os.path.join(self.srv, "viejo.txt")), dicho)
        self.assertIn("TEMPORAL-BIEN", dicho)

    def test_un_enlace_a_otra_carpeta_no_le_abre_la_puerta(self):
        """Un mod deja un enlace a Documentos en su carpeta: al volver a prender, BlockHost no debe dar permiso al otro lado."""
        enlace = os.path.join(self.srv, "enlace")
        subprocess.run([CMD, "/c", "mklink", "/J", enlace, os.path.dirname(self.documento)], capture_output=True, check=True)
        self.addCleanup(os.rmdir, enlace)
        self.assertNotIn("CARTA-PRIVADA", self.correr("type enlace\\carta.txt", f'type "{self.documento}"'))

    def test_un_mundo_que_llega_de_otro_lado(self):
        """Un mundo restaurado se mueve entero y trae los permisos de donde estaba."""
        escribir(self.casa, "aparte", "world", "level.dat", texto="MUNDO-RESTAURADO")
        self.correr()
        os.rename(os.path.join(self.casa, "aparte", "world"), os.path.join(self.srv, "world"))
        self.assertIn("MUNDO-RESTAURADO", self.correr("type world\\level.dat"))

    def test_la_segunda_vez_no_cambia_nada_y_olvidar_lo_deja_como_estaba(self):
        def permisos():
            return subprocess.run(["icacls", self.casa], capture_output=True).stdout
        antes = permisos()
        encierro.preparar(self.srv, CMD, self.temporal, self.sid)
        self.assertEqual(encierro.permitir(self.srv, self.sid, encierro.CAMBIAR, True), 0)
        self.assertNotEqual(permisos(), antes)
        encierro.olvidar((self.srv, self.temporal), self.sid)
        self.assertEqual(permisos(), antes)

    def test_ve_los_nombres_de_las_carpetas_de_arriba(self):
        """Java resuelve la ruta de su carpeta mirando los nombres de cada carpeta de arriba (toRealPath): si no puede, no prende."""
        privada = os.path.join(self.casa, "privada")
        self.srv = os.path.join(privada, "minecraft-server")
        escribir(self.srv, "server.properties", texto="MIO")
        yo = encierro._yo(*encierro._apis())
        subprocess.run(["icacls", self.srv, "/grant", f"*{yo}:(OI)(CI)F"], capture_output=True, check=True)
        # como la deja Python (mkdtemp) o un BlockHost abierto como administrador: solo Windows, los administradores y su duenio
        subprocess.run(["icacls", privada, "/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F",
                        f"*{yo}:(RC,WDAC,S,RA)"], capture_output=True, check=True)          # la persona aparece, pero no puede ver que hay
        self.addCleanup(subprocess.run, ["icacls", privada, "/reset", "/T", "/Q"], capture_output=True)
        self.assertIn("ARRIBA-BIEN", self.correr(f'dir /b "{privada}" | findstr minecraft-server >nul && echo ARRIBA-BIEN'))

    def test_no_se_queda_con_otras_asas_de_quien_lo_prende(self):
        """Si Minecraft heredara la salida del instalador, quien espera al instalador esperaria hasta que se apague Minecraft."""
        import threading
        leer, escribir_fd = os.pipe()
        import msvcrt
        asa = msvcrt.get_osfhandle(escribir_fd)
        os.set_handle_inheritable(asa, True)          # como la salida de un programa que otro lanzo con su salida en un tubo
        encierro.preparar(self.srv, CMD, self.temporal, self.sid)
        with open(os.path.join(self.srv, "salida.txt"), "wb") as f:
            pid = encierro.lanzar([CMD, "/d", "/c", "ping -n 20 127.0.0.1 >nul"], self.srv, self.sid, self.temporal, f, SIN_VENTANA)
        self.addCleanup(time.sleep, 0.5)          # Windows tarda un momento en soltar la carpeta de un programa cerrado
        self.addCleanup(subprocess.run, ["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        os.close(escribir_fd)
        listo = threading.Event()
        threading.Thread(target=lambda: (os.read(leer, 1), listo.set()), daemon=True).start()
        self.assertTrue(listo.wait(5), "el programa encerrado se quedo con la salida de quien lo prendio")
        os.close(leer)

    def test_la_persona_sigue_pudiendo_todo(self):
        self.correr("echo suyo> de-minecraft.txt")
        with open(os.path.join(self.srv, "de-minecraft.txt"), encoding="utf-8") as f:
            self.assertIn("suyo", f.read())
        escribir(self.srv, "mods", "nuevo.jar")
        os.remove(os.path.join(self.srv, "de-minecraft.txt"))


class DondeAcaba(unittest.TestCase):
    def test_nunca_pasa_de_la_carpeta_personal(self):
        casa = os.path.join(tempfile.gettempdir(), "ana")
        with mock.patch.object(encierro.os.path, "expanduser", return_value=casa):
            self.assertEqual(list(encierro._arriba(os.path.join(casa, "juegos", "servidor"))), [os.path.join(casa, "juegos"), casa])


class CarpetaDeJava(unittest.TestCase):
    """Al Java encerrado se le deja leer su carpeta; nunca la personal entera porque Java no estaba en ...\\bin."""
    def setUp(self):
        self.casa = os.path.join(tempfile.gettempdir(), "ana")
        p = mock.patch.object(encierro.os.path, "expanduser", return_value=self.casa)
        p.start()
        self.addCleanup(p.stop)

    def test_la_de_arriba_de_bin(self):
        java = os.path.join(self.casa, "BlockHost", "java", "21", "bin", "java.exe")
        self.assertEqual(encierro.carpeta_java(java), os.path.join(self.casa, "BlockHost", "java", "21"))

    def test_fuera_de_bin_o_demasiado_arriba_ninguna(self):
        for java in (os.path.join(self.casa, "java.exe"), os.path.join(self.casa, "cosas", "java.exe"),
                     os.path.join(self.casa, "bin", "java.exe"), os.path.join(os.path.dirname(self.casa), "bin", "java.exe"),
                     os.path.join(os.path.abspath(os.sep), "bin", "java.exe"), os.path.join(self.casa, "x", "bin", "otro.exe")):
            with self.subTest(java):
                self.assertIsNone(encierro.carpeta_java(java))

    def test_preparar_no_toca_la_carpeta_personal(self):
        tocadas, dijo = [], []
        with tempfile.TemporaryDirectory() as t, mock.patch.object(encierro, "_apis", return_value=(None, None)), \
                mock.patch.object(encierro, "_yo", return_value="S-1-5-21-1-2-3-4"), \
                mock.patch.object(encierro, "permitir", side_effect=lambda ruta, *a, **k: tocadas.append(ruta)), \
                mock.patch.object(encierro, "_de_todos", return_value=False), mock.patch.object(encierro, "_dar"):
            encierro.preparar(os.path.join(t, "srv"), os.path.join(self.casa, "java.exe"), os.path.join(t, "tmp"), "S-1-5-80-1-2-3-4-5", dijo.append)
        self.assertEqual(tocadas, [os.path.join(t, "srv"), os.path.join(t, "tmp")])
        self.assertTrue(dijo)


class ComoQuedo(unittest.TestCase):
    """Que se recuerda de una vez a otra."""
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        entorno = mock.patch.dict(os.environ)
        entorno.start()
        self.addCleanup(entorno.stop)
        os.environ.pop(encierro.PRUEBA, None)
        self.nota, self.opciones, self.dijo = {}, {"encerrado": True}, []
        self.w = types.SimpleNamespace(NOVA=t.name, DIR=t.name, FLAGS=0, PERFIL=types.SimpleNamespace(id="principal"), PARADO_F=os.path.join(t.name, "parado"),
                                       _leer_json=lambda r, d=None: dict(self.nota), _guardar_json=lambda r, d: (self.nota.clear(), self.nota.update(d)),
                                       opciones=lambda: self.opciones, termino_de_prender=lambda: self.termino, _anotar=self.dijo.append)
        self.termino = False

    def prender(self, **extra):
        encierro.como_fue(self.w)
        with mock.patch.object(encierro.os, "name", "nt"), mock.patch.object(encierro, "preparar"), mock.patch.object(encierro, "lanzar", return_value=77, **extra) as lanzar:
            r = encierro.prender(self.w, ["java", "-jar", "server.jar"], None)
        self.orden = lanzar.call_args and lanzar.call_args[0][0]
        return r

    def test_normal(self):
        self.assertEqual(encierro.estado(self.w), "falta")
        self.assertEqual(self.prender(), 77)
        self.assertEqual(self.orden[0], "java")
        self.assertEqual(self.orden[-2:], ["-jar", "server.jar"])
        self.assertEqual(encierro.estado(self.w), "si")

    def test_si_la_primera_vez_se_cae_sigue_encerrado_y_se_dice(self):
        """Un mod no puede salirse tirando el servidor, tampoco la primera vez: solo la persona lo apaga."""
        self.prender()
        for _ in range(3):
            self.assertEqual(self.prender(), 77)
            self.assertEqual(encierro.estado(self.w), "caida")
        self.termino = True
        self.assertEqual(encierro.estado(self.w), "si")
        self.prender()
        self.termino = False
        self.assertEqual(encierro.estado(self.w), "si")

    def test_al_que_una_version_vieja_dejo_suelto_se_encierra_otra_vez(self):
        self.nota.update(encerrado=False, fallo="caida")
        self.assertEqual(self.prender(), 77)

    def test_si_ya_se_pudo_y_ahora_no_se_deja_no_prende_suelto(self):
        """Un mod puede poner en su carpeta algo a lo que no se le puedan dar permisos."""
        self.prender()
        self.termino = True
        with self.assertRaises(RuntimeError):
            self.prender(side_effect=encierro.NoSePudo("no"))
        self.assertEqual(self.prender(), 77)

    def test_si_ya_habia_prendido_encerrado_una_caida_no_lo_suelta(self):
        """Un mod no puede salirse tirando el servidor."""
        self.prender()
        self.termino = True
        self.prender()
        self.termino = False
        self.assertEqual(self.prender(), 77)
        self.assertEqual(self.prender(), 77)

    def test_apagarlo_a_medias_no_cuenta_como_caida(self):
        self.prender()
        with open(self.w.PARADO_F, "w"):
            pass
        self.assertEqual(self.prender(), 77)

    def test_si_windows_no_deja_prende_igual_y_se_dice(self):
        self.assertIsNone(self.prender(side_effect=encierro.NoSePudo("no")))
        self.assertEqual(encierro.estado(self.w), "fallo")
        self.assertTrue(self.dijo)

    def test_un_fallo_de_una_vez_no_lo_deja_suelto_para_siempre(self):
        self.assertIsNone(self.prender(side_effect=encierro.NoSePudo("no")))
        self.assertEqual(self.prender(), 77)
        self.assertEqual(encierro.estado(self.w), "si")

    def test_un_permiso_raro_de_windows_tampoco_deja_sin_servidor(self):
        for error in (encierro.struct.error("corto"), ValueError("raro")):
            with self.subTest(error):
                self.nota.clear()
                self.assertIsNone(self.prender(side_effect=error))
                self.assertEqual(encierro.estado(self.w), "fallo")

    def test_apagado_en_ajustes(self):
        self.opciones["encerrado"] = False
        self.assertIsNone(self.prender())
        self.assertEqual(encierro.estado(self.w), "no")


if __name__ == "__main__":
    unittest.main()
