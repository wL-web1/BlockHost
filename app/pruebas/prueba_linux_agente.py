"""Pruebas de linux_agente: todo simulado (sin sudo, systemctl ni firewall reales).

    cd app && python -m unittest pruebas.prueba_linux_agente -v
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import linux_agente as L  # noqa: E402

PW = "clave-secreta-123"


class FalsaApp:
    """Lo minimo de servidor.py que usa linux_agente."""
    VERSION = "1.2.0"
    SISTEMA = "linux"

    def __init__(self, raiz, agente=None, codigo="123456"):
        self.RAIZ = raiz
        self.agente = agente
        self.codigo = codigo
        self.registro = []
        self.tras_instalar = None

    def _agente_local(self):
        return self.agente

    def _pedir_codigo_local(self, d):
        return self.codigo

    def anotar(self, texto):
        self.registro.append(texto)


def paquete(base):
    for sub, nombre in (("app", "BlockDeck"), ("app", "icono.png"), ("minipc", "instalar_agente.py")):
        os.makedirs(os.path.join(base, sub), exist_ok=True)
        with open(os.path.join(base, sub, nombre), "w") as f:
            f.write("x")
    return base


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.casa = os.path.join(self.d.name, "casa", "BlockDeck")
        os.makedirs(os.path.dirname(self.casa))
        self.pm = mock.patch.object(L, "CASA_APP", self.casa)
        self.pm.start()
        self.addCleanup(self.pm.stop)
        env = mock.patch.dict(os.environ, {"HOME": os.path.join(self.d.name, "casa"), "USERPROFILE": os.path.join(self.d.name, "casa")})
        env.start()
        self.addCleanup(env.stop)
        self.origen = paquete(os.path.join(self.d.name, "Descargas", "Mis cosas ñ", "BlockDeck"))


class PruebaCopia(Base):
    def test_copiar_a_fijo_atomico(self):
        exe = L.copiar_a_fijo(self.origen)
        self.assertEqual(exe, os.path.join(self.casa, "app", "BlockDeck"))
        self.assertTrue(os.path.isfile(exe))
        self.assertTrue(os.path.isfile(os.path.join(self.casa, "minipc", "instalar_agente.py")))
        # una copia que falla a la mitad no toca la que ya estaba ni deja restos
        with open(os.path.join(self.casa, "marca"), "w") as f:
            f.write("vieja")
        with mock.patch.object(L.shutil, "copytree", side_effect=OSError("disco lleno")):
            with self.assertRaises(OSError):
                L.copiar_a_fijo(self.origen)
        self.assertTrue(os.path.isfile(os.path.join(self.casa, "marca")))
        self.assertEqual(os.listdir(os.path.dirname(self.casa)), ["BlockDeck"])

    def test_copiar_a_fijo_reemplaza_y_no_copia_si_ya_es_la_fija(self):
        L.copiar_a_fijo(self.origen)
        with open(os.path.join(self.casa, "marca"), "w") as f:
            f.write("vieja")
        L.copiar_a_fijo(self.origen)
        self.assertFalse(os.path.exists(os.path.join(self.casa, "marca")))
        with mock.patch.object(L.shutil, "copytree", side_effect=AssertionError("no debia copiar")):
            self.assertEqual(L.copiar_a_fijo(self.casa), os.path.join(self.casa, "app", "BlockDeck"))

    def test_desktop_ruta_con_espacios(self):
        exe = L.copiar_a_fijo(self.origen)
        casa_rara = os.path.join(self.d.name, "casa", "Mis cosas ñ", "BlockDeck")
        with mock.patch.object(L, "CASA_APP", casa_rara):
            L.copiar_a_fijo(self.origen)
            exe = L.exe_fijo()
            ruta = L.crear_acceso_menu(exe)
        self.assertTrue(ruta.endswith(os.path.join(".local", "share", "applications", "blockhost.desktop")))
        with open(ruta, encoding="utf-8") as f:
            txt = f.read()
        self.assertIn('Exec="' + exe.replace("\\", "\\\\") + '"', txt)     # barras escapadas (solo se nota en Windows)
        self.assertIn("Mis cosas", txt)
        self.assertIn("Icon=" + os.path.join(os.path.dirname(exe), "icono.png"), txt)
        self.assertIn("[Desktop Entry]", txt)


class PruebaExec(unittest.TestCase):
    def test_comillas_exec(self):
        self.assertEqual(L._comillas_exec('/a b/$x"y`z%'), '"/a b/\\$x\\"y\\`z%%"')


class Sudo:
    """Falso subprocess.run: guarda las llamadas y contesta como sudo + instalador."""
    def __init__(self, pw_ok=True, salida=None, rc=0, stderr=""):
        self.llamadas = []
        self.pw_ok = pw_ok
        self.salida = salida if salida is not None else json.dumps({"ok": True, "firewall": "ufw"})
        self.rc = rc
        self.stderr = stderr

    def __call__(self, argv, **kw):
        self.llamadas.append((list(argv), kw))
        if "version" in argv:
            return subprocess.CompletedProcess(argv, 0, L.VERSION_AYUDANTE + "\n", "")
        if "-v" in argv and self.pw_ok:
            return subprocess.CompletedProcess(argv, 0, "", "")
        if not self.pw_ok:
            return subprocess.CompletedProcess(argv, 1, "", "sudo: Sorry, try again.\nsudo: 1 incorrect password attempt\n")
        return subprocess.CompletedProcess(argv, self.rc, self.salida, self.stderr)


class PruebaActivar(Base):
    def app(self, **kw):
        return FalsaApp(self.origen, **kw)

    def test_activar_ok(self):
        sudo = Sudo()
        app = self.app()
        vivo = {"puerto": 1, "huella": "a", "credencial": "b"}
        app._agente_local = mock.Mock(side_effect=[None, None, vivo])
        with mock.patch.object(L.time, "sleep"):
            r = L.activar(PW, app, correr=sudo)
        self.assertEqual(r["ok"], True)
        self.assertEqual(r["codigo"], "123456")
        self.assertEqual(r["expira_s"], 300)
        self.assertTrue(r["nombre"])
        argv, kw = next(c for c in sudo.llamadas if "--instalar" in c[0])
        exe = os.path.join(self.casa, "app", "BlockDeck")
        self.assertEqual(argv[:6], ["sudo", "-k", "-S", "-p", "", "/usr/bin/python3"])
        self.assertEqual(argv[6], "-I")
        self.assertEqual(argv[7], os.path.join(self.casa, "minipc", "instalar_agente.py"))
        self.assertEqual(argv[8], "--instalar")
        self.assertEqual(argv[-1], exe)
        self.assertEqual(kw["input"], PW + "\n")
        self.assertNotIn(PW, " ".join(argv))
        self.assertFalse(kw.get("shell"))

    def test_activar_pw_mala_no_toca_la_copia_fija(self):
        sudo = Sudo(pw_ok=False)
        app = self.app()
        r = L.activar(PW, app, correr=sudo)
        self.assertEqual(r, {"ok": False, "error": "La contraseña no es correcta."})
        self.assertFalse(os.path.exists(self.casa))
        self.assertFalse([a for a, _ in sudo.llamadas if "--instalar" in a])

    def test_actualizar_ayudante_no_pide_codigo(self):
        sudo = Sudo()
        app = self.app()
        app._agente_local = mock.Mock(return_value={"puerto": 1, "huella": "a", "credencial": "b"})
        app._pedir_codigo_local = mock.Mock(side_effect=AssertionError("no debia pedir codigo"))
        r = L.actualizar_ayudante(PW, app, correr=sudo)
        self.assertEqual(r, {"ok": True})
        self.assertTrue([a for a, _ in sudo.llamadas if "--instalar" in a])
        self.assertEqual(L.actualizar_ayudante(PW, self.app(), correr=Sudo(pw_ok=False))["error"], "La contraseña no es correcta.")

    def test_activar_error_del_instalador(self):
        sudo = Sudo(salida=json.dumps({"ok": False, "error": "Falta systemd."}), rc=1)
        r = L.activar(PW, self.app(), correr=sudo)
        self.assertEqual(r, {"ok": False, "error": "Falta systemd."})

    def test_activar_agente_no_arranca(self):
        sudo = Sudo()
        with mock.patch.object(L.time, "sleep"), mock.patch.object(L.time, "time", side_effect=[0, 1, 99, 100]):
            r = L.activar(PW, self.app(), correr=sudo)
        self.assertFalse(r["ok"])
        self.assertIn("no pudo prepararse", r["error"])

    def test_activar_ya_instalado_no_reinstala(self):
        sudo = Sudo()
        app = self.app(agente={"puerto": 1, "huella": "a", "credencial": "b"})
        r = L.activar(PW, app, correr=sudo)
        self.assertTrue(r["ok"])
        self.assertEqual(r["codigo"], "123456")
        self.assertFalse([a for a, _ in sudo.llamadas if "--instalar" in a])

    def test_activar_agente_vivo_pero_ayudante_viejo_reinstala(self):
        def viejo(argv, **kw):
            if "version" in argv:
                return subprocess.CompletedProcess(argv, 1, "", "Orden no permitida.")
            return sudo(argv, **kw)
        sudo = Sudo()
        app = self.app(agente={"puerto": 1, "huella": "a", "credencial": "b"})
        with mock.patch.object(L.os.path, "exists", return_value=True):
            r = L.activar(PW, app, correr=viejo)
        self.assertTrue(r["ok"])
        self.assertTrue([a for a, _ in sudo.llamadas if "--instalar" in a])

    def test_pw_no_en_registro(self):
        for sudo in (Sudo(), Sudo(pw_ok=False), Sudo(salida="basura " + PW, rc=3, stderr="error " + PW)):
            app = self.app(agente={"puerto": 1, "huella": "a", "credencial": "b"} if sudo.pw_ok and sudo.rc == 0 else None)
            with mock.patch.object(L.time, "sleep"), mock.patch.object(L.time, "time", side_effect=[0, 1, 99, 100, 101, 102]):
                r = L.activar(PW, app, correr=sudo)
            self.assertNotIn(PW, json.dumps(r))
            self.assertNotIn(PW, "\n".join(app.registro))


class PruebaAyudante(Base):
    def test_ayudante_viejo(self):
        with mock.patch.object(L.os.path, "exists", return_value=False):
            self.assertFalse(L.ayudante_viejo(correr=Sudo()))       # no hay ayudante instalado: nada que actualizar
        with mock.patch.object(L.os.path, "exists", return_value=True):
            self.assertFalse(L.ayudante_viejo(correr=Sudo()))
            malo = lambda a, **k: subprocess.CompletedProcess(a, 1, "", "Orden no permitida.")
            self.assertTrue(L.ayudante_viejo(correr=malo))
            sin_permiso = lambda a, **k: subprocess.CompletedProcess(a, 1, "", "sudo: a password is required")
            self.assertFalse(L.ayudante_viejo(correr=sin_permiso))     # otro fallo de sudo: no se sabe
            raro = lambda a, **k: subprocess.CompletedProcess(a, 0, "1\n", "")
            self.assertTrue(L.ayudante_viejo(correr=raro))
            def falla(a, **k):
                raise OSError("sin sudo")
            self.assertFalse(L.ayudante_viejo(correr=falla))        # no se sabe: no se molesta


class PruebaEndpoint(Base):
    def test_solo_ayudante_no_cambia_sesion_ni_pide_codigo(self):
        from pruebas.programa import S
        with mock.patch.object(S, "SISTEMA", "linux"), \
                mock.patch.object(L, "actualizar_ayudante", return_value={"ok": True}) as act, \
                mock.patch.object(L, "activar", side_effect=AssertionError("no debia activar")), \
                mock.patch.object(S, "elegir_sesion_inicial", side_effect=AssertionError("no debia tocar la sesion")):
            d = {"pw": PW, "solo_ayudante": True}
            self.assertEqual(S.activar_agente(d), {"ok": True})
        self.assertNotIn("pw", d)
        self.assertEqual(act.call_args[0][0], PW)


class PruebaCache(Base):
    def test_cache_y_olvidar(self):
        llamadas = []
        def viejo(a, **k):
            llamadas.append(a)
            return subprocess.CompletedProcess(a, 1, "", "Orden no permitida.")
        L.olvidar_cache()
        self.addCleanup(L.olvidar_cache)
        with mock.patch.object(L.os.path, "exists", return_value=True):
            self.assertTrue(L.ayudante_viejo_cache(correr=viejo))
            self.assertTrue(L.ayudante_viejo_cache(correr=viejo))
            self.assertEqual(len(llamadas), 1)                          # la segunda sale de la cache
            L.olvidar_cache()
            self.assertFalse(L.ayudante_viejo_cache(correr=Sudo()))     # tras reinstalar se vuelve a mirar
        self.assertEqual(len(llamadas), 1)

    def test_activar_olvida_cache(self):
        L._cache_viejo[:] = [L.time.time(), True]
        self.addCleanup(L.olvidar_cache)
        app = FalsaApp(self.origen)
        app._agente_local = mock.Mock(side_effect=[None, {"puerto": 1, "huella": "a", "credencial": "b"}])
        L.activar(PW, app, correr=Sudo())
        self.assertFalse(L._cache_viejo[1])


class PruebaPwMala(unittest.TestCase):
    def test_error_del_instalador_no_es_pw_mala(self):
        r = mock.Mock(return_value=mock.Mock(returncode=1, stdout="", stderr="E: Could not get lock. Please try again later."))
        self.assertNotEqual(L._verificar_pw(PW, r), L.ERROR_PW)

    def test_sudo_pw_mala(self):
        r = mock.Mock(return_value=mock.Mock(returncode=1, stdout="", stderr="Sorry, try again.\nsudo: 1 incorrect password attempt\n"))
        self.assertEqual(L._verificar_pw(PW, r), L.ERROR_PW)


class PruebaCli(Base):
    def test_no_linux(self):
        app = FalsaApp(self.origen)
        app.SISTEMA = "windows"
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertEqual(L.cli(["--servidor"], app), 1)
        self.assertIn("solo funciona en Linux", err.getvalue())

    def test_codigo_json_sin_agente(self):
        app = FalsaApp(self.origen, agente=None)
        out = io.StringIO()
        with redirect_stdout(out):
            rc = L.cli(["--codigo", "--json"], app)
        self.assertEqual(rc, 1)
        self.assertIn("error", json.loads(out.getvalue()))

    def test_codigo_json_con_agente(self):
        app = FalsaApp(self.origen, agente={"puerto": 25590, "huella": "ab" * 32, "credencial": "c"})
        out = io.StringIO()
        with redirect_stdout(out):
            rc = L.cli(["--codigo", "--json"], app)
        self.assertEqual(rc, 0)
        j = json.loads(out.getvalue())
        self.assertEqual((j["codigo"], j["puerto"], j["huella"], j["expira_s"]), ("123456", 25590, "ab" * 32, 300))
        self.assertNotIn("credencial", j)

    def test_version(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(L.cli(["--version"], FalsaApp(self.origen)), 0)
        self.assertEqual(out.getvalue().strip(), "1.2.0")

    def test_servidor_pide_pw_y_muestra_codigo(self):
        app = FalsaApp(self.origen)
        out = io.StringIO()
        with mock.patch.object(L.getpass, "getpass", return_value=PW) as gp, \
                mock.patch.object(L, "activar", return_value={"ok": True, "codigo": "123456", "nombre": "pc", "expira_s": 300}), \
                redirect_stdout(out):
            rc = L.cli(["--servidor"], app)
        self.assertEqual(rc, 0)
        self.assertIn("Contraseña de Linux (solo para instalar el acceso con código): ", gp.call_args[0][0])
        self.assertIn("123456", out.getvalue())
        self.assertIn("toca Tengo una invitación", out.getvalue())
        self.assertNotIn(PW, out.getvalue())

    def test_servidor_con_sudo_se_niega(self):
        out = io.StringIO()
        with mock.patch.object(L.os, "geteuid", create=True, return_value=0), \
                mock.patch.object(L.getpass, "getpass", side_effect=AssertionError("no debe pedir")), \
                mock.patch.object(L, "activar", side_effect=AssertionError("no debe activar")), \
                redirect_stdout(out), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            rc = L.cli(["--servidor"], FalsaApp(self.origen))
        self.assertEqual(rc, 1)
        self.assertIn("No uses sudo: escribe solo  BlockDeck --servidor", err.getvalue())

    def test_activar_como_root_se_niega(self):
        app = FalsaApp(self.origen)
        correr = mock.Mock(side_effect=AssertionError("no debe correr sudo"))
        with mock.patch.object(L.os, "geteuid", create=True, return_value=0):
            r = L.activar(PW, app, correr=correr)
        self.assertFalse(r["ok"])
        self.assertIn("sudo", r["error"])

    def test_servidor_error(self):
        out = io.StringIO()
        with mock.patch.object(L.getpass, "getpass", return_value=PW), \
                mock.patch.object(L, "activar", return_value={"ok": False, "error": "La contraseña no es correcta."}), \
                redirect_stdout(out):
            rc = L.cli(["--servidor"], FalsaApp(self.origen))
        self.assertEqual(rc, 1)
        self.assertIn("La contraseña no es correcta.", out.getvalue())


if __name__ == "__main__":
    unittest.main()
