# revisar: 240 s por prueba
"""La prueba con Minecraft de verdad (build/probar_minecraft.py) y la cuenta de noches en verde (build/noches.py).

El servidor de verdad se prueba cada noche en GitHub; aqui, contra el servidor de mentira, que el guion hable bien con el
y que nunca acepte la licencia sin que se lo digan.

    cd app && python -m unittest pruebas.prueba_noche
"""
import contextlib
import datetime
import importlib.util
import io
import os
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.falso.casa import Casa  # noqa: E402

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _de_build(nombre):
    spec = importlib.util.spec_from_file_location(nombre, os.path.join(RAIZ, "build", nombre + ".py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


CASA = Casa()
P, N = _de_build("probar_minecraft"), _de_build("noches")
AHORA = datetime.datetime(2026, 12, 21, 15, 0, tzinfo=datetime.timezone.utc)


def noche(hace, resultado="success", hora=7):
    dia = (AHORA - datetime.timedelta(days=hace)).replace(hour=hora)
    return {"created_at": dia.strftime("%Y-%m-%dT%H:%M:%SZ"), "conclusion": resultado}


class Noches(unittest.TestCase):
    def contar(self, *corridas):
        return N.seguidas(list(corridas), AHORA)

    def test_siete_seguidas(self):
        self.assertEqual(self.contar(*map(noche, range(7))), 7)
        self.assertEqual(self.contar(*map(noche, range(1, 8))), 7)          # la de hoy aun no corre

    def test_una_mala_corta_la_cuenta(self):
        self.assertEqual(self.contar(noche(0), noche(1), noche(2, "failure"), *map(noche, range(3, 9))), 2)
        self.assertEqual(self.contar(noche(0, "cancelled"), *map(noche, range(1, 9))), 0)

    def test_una_noche_sin_correr_corta_la_cuenta(self):
        self.assertEqual(self.contar(noche(0), noche(1), *map(noche, range(3, 9))), 2)

    def test_dejaron_de_correr(self):
        self.assertEqual(self.contar(*map(noche, range(3, 12))), 0)
        self.assertEqual(self.contar(), 0)

    def test_dos_el_mismo_dia_cuenta_la_ultima(self):
        self.assertEqual(self.contar(noche(0, hora=9), noche(0, "failure", hora=7), noche(1)), 2)

    def test_publicar_las_pide(self):
        with open(os.path.join(RAIZ, ".github", "workflows", "publicar.yml"), encoding="utf-8") as f:
            publicar = f.read()
        self.assertRegex(publicar, r"needs: \[.*\bpaquete, noches\]")
        self.assertIn("python3 build/noches.py", publicar)
        with open(os.path.join(RAIZ, ".github", "workflows", "noche.yml"), encoding="utf-8") as f:
            nocturno = f.read()
        self.assertRegex(nocturno, r"schedule:\n\s+- cron: ")
        self.assertRegex(nocturno, r"permissions:\n  contents: read\n")
        self.assertEqual(set(re.search(r"tipo: \[(.+)\]", nocturno).group(1).split(", ")), set(P.TIPOS))


class Guion(unittest.TestCase):
    def test_sin_aceptar_la_licencia_no_empieza(self):
        with mock.patch.object(P, "en_su_carpeta") as empezar, contextlib.redirect_stderr(io.StringIO()) as dijo, self.assertRaises(SystemExit) as e:
            P.main(["--tipo", "paper"])
        empezar.assert_not_called()
        self.assertEqual(e.exception.code, 2)
        self.assertIn("aka.ms/MinecraftEULA", dijo.getvalue())

    def test_dos_puertos_que_no_son_los_de_siempre(self):
        n = P.dos_puertos_libres()
        self.assertTrue(P.puerto_cerrado(n) and P.puerto_cerrado(n + 1))
        self.assertTrue(26000 <= n < 32000, n)          # el sistema no reparte esos a otros programas

    def test_habla_con_un_servidor(self):
        CASA.entrar(self)
        CASA.W.prender()
        CASA.esperar(CASA.W.termino_de_prender)
        puerto = CASA.W._puerto_juego()
        estado = P.ping(puerto)
        self.assertIn("name", estado["version"])
        self.assertIn("max", estado["players"])
        self.assertFalse(P.puerto_cerrado(puerto))
        self.assertTrue(CASA.W.detener(30))
        self.assertTrue(P.puerto_cerrado(puerto))

    @unittest.skipUnless(os.name == "nt", "en Linux el servidor es un servicio, con sudo")
    def test_todo_el_guion_contra_el_servidor_de_mentira(self):
        """Los scripts de verdad (respaldo.py, winsrv.py, novamc.py) en su propio proceso. Solo crear() es de mentira."""
        CASA.entrar(self)
        with mock.patch.object(P, "dos_puertos_libres", return_value=CASA.puerto), mock.patch.object(sys, "path", list(sys.path)):
            sitio = P.EnWindows(CASA.raiz)

        def crear(sitio, tipo, version):
            CASA.escribir("server.properties", CASA.leer("server.properties").replace("max-players=10", f"max-players={P.JUGADORES}"))
            CASA.W.prender()
            return version
        with mock.patch.object(P, "crear", crear), contextlib.redirect_stdout(io.StringIO()) as dijo:
            sitio.encerrado = lambda: True          # el java de mentira va suelto; el encierro lo revisa prueba_encierro
            P.probar(sitio, "paper", "1.21.1")
        for esperado in ("contesta con los ajustes", "hay un respaldo, y sirve", "el mundo volvio a como estaba", "al apagar se guardo el mundo"):
            self.assertIn(esperado, dijo.getvalue())
        self.assertEqual(CASA.vivos(), [])


class Encerrado(unittest.TestCase):
    """Solo cuenta si Minecraft de verdad prendio encerrado: apagado, sin probar o con fallo no sirve."""
    def test_en_windows(self):
        sitio = P.EnWindows.__new__(P.EnWindows)
        sitio.winsrv = None
        for estado, vale in (("si", True), ("no", False), ("falta", False), ("fallo", False)):
            encierro = mock.Mock(estado=lambda w, dicho=estado: dicho)
            with self.subTest(estado), mock.patch.dict(sys.modules, {"encierro": encierro}):
                self.assertIs(sitio.encerrado(), vale)


class Puerto(unittest.TestCase):
    def test_el_de_la_prueba_solo_vale_si_se_pide(self):
        import perfil
        with mock.patch.dict(os.environ, {"BLOCKHOST_PRUEBA_PUERTO": "30123"}):
            self.assertEqual(perfil.puertos_para(perfil.PRINCIPAL, CASA.raiz), (30123, 30124))
        self.assertEqual(perfil.puertos_para(perfil.PRINCIPAL, os.path.join(CASA.raiz, "vacia")), (perfil.PUERTO, perfil.PUERTO_RCON))


if __name__ == "__main__":
    unittest.main()
