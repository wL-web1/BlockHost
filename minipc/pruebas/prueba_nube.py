"""Lugares de respaldo que no son una carpeta, y el candado. Con un rclone de mentira.

Para probar con el de verdad (contra servidores de esta misma PC): BLOCKHOST_RCLONE=ruta/al/rclone
"""
import contextlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from prueba_lugares import ConLugares  # noqa: E402

import nube as N  # noqa: E402

DE_VERDAD = os.environ.get("BLOCKHOST_RCLONE")
WEBDAV = {"clase": "webdav", "direccion": "https://nube.ejemplo.com/remote.php/dav/files/ana", "usuario": "ana", "clave": "MiClaveLarga77"}
CANDADO = "una frase larga ñ"


class PruebaDatos(unittest.TestCase):
    def test_lo_que_se_acepta(self):
        visto, secreto = N.revisar(WEBDAV)
        self.assertEqual((visto["nombre"], secreto["clave"]), ("nube.ejemplo.com", "MiClaveLarga77"))
        self.assertNotIn("MiClaveLarga77", json.dumps(visto))
        self.assertEqual(N.revisar({**WEBDAV, "direccion": "http://192.168.1.9:8080/dav"})[0]["ruta"], "http://192.168.1.9:8080/dav")
        self.assertEqual(N.revisar({"clase": "sftp", "direccion": "casa.ejemplo.com:2222", "usuario": "a", "clave": "b", "carpeta": "/srv/x/"})[1]["puerto"], 2222)
        self.assertEqual(N.revisar({"clase": "s3", "direccion": "s3.ejemplo.com", "usuario": "a", "clave": "b", "carpeta": "mis-mundos"})[0]["nombre"], "mis-mundos (s3.ejemplo.com)")

    def test_un_archivo_danado_no_se_pisa(self):
        """Trae la contrasena de las copias cifradas: sin ella no se podrian abrir."""
        with tempfile.TemporaryDirectory() as datos:
            s = N.Secretos(datos)
            with open(s.ruta, "w", encoding="utf-8") as f:
                f.write('{"a": {"clave": "la-de-siempre"')
            s.poner("b", {"clave": "otra"})
            self.assertEqual(s.todos(), {"b": {"clave": "otra"}})
            with open(s.ruta + ".danado", encoding="utf-8") as f:
                self.assertIn("la-de-siempre", f.read())
            abrir = open

            def ocupado(ruta, *a, **k):
                if ruta == s.ruta:
                    raise PermissionError(13, "lo tiene un antivirus")
                return abrir(ruta, *a, **k)
            with mock.patch("builtins.open", ocupado), self.assertRaises(PermissionError):
                s.poner("c", {"clave": "x"})
            self.assertEqual(s.todos(), {"b": {"clave": "otra"}})

    def test_lo_que_no(self):
        for mal in ({"direccion": "http://nube.ejemplo.com"}, {"direccion": "https://u:p@nube.ejemplo.com"}, {"direccion": "https://:p@nube.ejemplo.com"}, {"direccion": "file:///etc"}, {"direccion": ""}, {"usuario": ""}, {"clave": "a\nb"}, {"clase": "otra"},
                    {"direccion": "https://-x.com"}, {"clase": "sftp", "direccion": "-oProxyCommand=x"}, {"clase": "sftp", "direccion": "a.com:99999"}, {"clase": "sftp", "direccion": "a.com", "carpeta": "../x"},
                    {"clase": "s3", "direccion": "s3.ejemplo.com", "carpeta": "../otro"}):
            with self.subTest(mal=mal), self.assertRaises(N.Fallo):
                N.revisar({**WEBDAV, **mal})

    def test_un_programa_que_no_es_el_bueno_no_se_usa(self):
        with mock.patch.object(N.internet, "bajar", return_value=b"otra cosa"), mock.patch.object(N, "_donde", lambda: os.path.join(AQUI, "no-existe")), self.assertRaisesRegex(N.Fallo, "dañado"):
            N.programa()
        self.assertFalse(os.path.exists(os.path.join(AQUI, "no-existe")))


    def test_el_programa_queda_en_el_disco_antes_de_ponerle_su_nombre(self):
        import hashlib
        import io
        import tempfile
        import zipfile
        sistema, exe = N._sistema(), "rclone" + (".exe" if N.WINDOWS else "")
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr(f"rclone-{N.VERSION}-{sistema}/{exe}", b"programa")
        zip_ = b.getvalue()
        orden, fsync, replace = [], os.fsync, os.replace
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(N.HUELLAS, {sistema: hashlib.sha256(zip_).hexdigest()}), \
                mock.patch.object(N.internet, "bajar", return_value=zip_) as leer, mock.patch.object(N, "_donde", lambda: os.path.join(d, exe)), \
                mock.patch.object(N.os, "fsync", lambda f: (orden.append("fsync"), fsync(f))), mock.patch.object(N.os, "replace", lambda a, c: (orden.append("replace"), replace(a, c))):
            self.assertEqual(N.programa(), [os.path.join(d, exe)])
            with open(os.path.join(d, exe), "rb") as f:
                self.assertEqual(f.read(), b"programa")
            self.assertEqual(os.listdir(d), [exe])
        self.assertEqual(orden, ["fsync", "replace"])
        self.assertTrue(leer.call_args.kwargs.get("maximo"))


class PruebaRemoto(ConLugares):
    def setUp(self):
        super().setUp()
        self.nube = os.path.join(self.casa, "la-nube")
        os.makedirs(self.nube)
        falso = mock.patch.object(N, "programa", lambda: [sys.executable, os.path.join(AQUI, "rclone_falso.py")])
        falso.start()
        self.addCleanup(falso.stop)
        os.environ["BLOCKHOST_FALSA_NUBE"] = self.nube

    def falla(self, texto):
        with open(os.path.join(self.nube, "falla.txt"), "w") as f:
            f.write(texto)

    def agregar(self, **mas):
        self.pedir(op="poner", lugar={**WEBDAV, **mas})
        return self.lista()["lugares"][-1]

    def test_se_copia_se_ve_y_vuelve(self):
        self.escribir("server.properties", b"level-name=Mi mundo\nrcon.password=SuperSecreta9\n")
        x = self.agregar()
        self.assertEqual((x["tipo"], x["conectado"], x["fuera"], x["libre_gb"]), ("remoto", True, True, 5.0))
        self.respaldar()
        nombre, = self.nombres()
        self.assertEqual([c["archivo"] for c in self.lista()["lugares"][0]["copias"]], [nombre])
        os.remove(os.path.join(self.respaldos, nombre))
        self.assertEqual(self.correr(self.R.traer, x["id"], nombre)[0], 0)
        self.assertEqual(self.nombres(), [nombre])
        with open(os.path.join(self.nube, "novamc-respaldos", nombre), "rb") as f:
            subido = f.read()
        with open(os.path.join(self.respaldos, nombre), "rb") as f:
            self.assertEqual(f.read(), subido)          # lo que subio ya iba sin contrasenas

    def test_las_contrasenas_no_salen_por_ningun_lado(self):
        x = self.agregar()
        self.pedir(op="candado", id=x["id"], clave=CANDADO)
        salida = self.respaldar() + self.correr(self.R.lista)[1]
        with open(os.path.join(self.nube, "llamadas.jsonl"), encoding="utf-8") as f:
            salida += f.read()
        for ruta in (self.R.LUGARES.config_f, self.R.LUGARES.estado_f):
            with open(ruta, encoding="utf-8") as f:
                salida += f.read()
        for secreto in ("MiClaveLarga77", CANDADO, json.dumps(CANDADO)[1:-1]):
            self.assertNotIn(secreto, salida)
        if os.name != "nt":
            self.assertEqual(os.stat(self.R.LUGARES.secretos.ruta).st_mode & 0o777, 0o600)
        self.pedir(op="quitar", id=x["id"])
        self.assertEqual(self.R.LUGARES.secretos.todos(), {})

    def test_si_no_se_puede_entrar_no_se_agrega(self):
        for error, dice in (("401 Unauthorized", "El usuario o la contraseña"), ("dial tcp: no such host", "No contesta"), ("x509: certificate has expired", "no es segura"), ("raro", "Prueba otra vez")):
            self.falla(error)
            self.assertIn(dice, self.pedir(bien=False, op="poner", lugar=WEBDAV))
        self.assertEqual((self.lista()["lugares"], self.R.LUGARES.secretos.todos()), ([], {}))

    def test_si_un_dia_no_contesta_se_avisa_y_los_demas_terminan(self):
        x, disco = self.agregar(), self.lugar("disco")
        self.falla("507 Insufficient Storage")
        self.respaldar()
        va = {y["id"]: y for y in self.lista()["lugares"]}
        self.assertEqual((va[x["id"]]["estado"]["bien"], len(self.en(disco))), (False, 1))
        self.assertIn("No queda espacio", va[x["id"]]["estado"]["error"])

    def test_ahi_tambien_se_borran_los_que_sobran(self):
        x = self.agregar()
        self.pedir(op="poner", lugar={"id": x["id"], "guardar": {"ultimos": 1, "semanas": 0, "meses": 0}})
        carpeta = os.path.join(self.nube, "novamc-respaldos")
        for n in ("novamc-2026-01-01_0400.tar.gz", "novamc-2026-01-02_0400.tar.gz", "tuyo.txt"):
            with open(os.path.join(carpeta, n), "wb") as f:
                f.write(b"x")
        with open(os.path.join(carpeta, "novamc-2025-01-01_0400.tar.gz"), "wb") as f:
            f.write(b"de otra PC")
        self.R.LUGARES._anotar_lugar(x["id"], huellas={"novamc-2026-01-01_0400.tar.gz": "a", "novamc-2026-01-02_0400.tar.gz": "b"})
        self.respaldar()
        self.assertEqual(sorted(os.listdir(carpeta)), ["novamc-2025-01-01_0400.tar.gz", self.nombres()[0], "tuyo.txt"])

    def test_el_candado(self):
        for hacer in (self.agregar, lambda: self.lugar("OneDrive")):
            x = hacer()
            with self.subTest(x["tipo"]):
                self.pedir(bien=False, op="candado", id=x["id"], clave="corta")
                self.pedir(op="candado", id=x["id"], clave=CANDADO)
                self.respaldar()
                nombre = self.nombres()[-1]
                donde = os.path.join(self.nube if x["tipo"] == "remoto" else x["ruta"], "novamc-respaldos", "con-candado", nombre)
                with open(donde, "rb") as f:
                    self.assertNotEqual(f.read(2), b"\x1f\x8b")          # cifrado
                os.remove(os.path.join(self.respaldos, nombre))
                self.assertEqual(self.correr(self.R.traer, x["id"], nombre)[0], 0)
                # en otra PC, o al agregarlo otra vez, hay que saberse la contrasena
                self.pedir(op="quitar", id=x["id"])
                otro = hacer()
                self.assertIn("Esa no es la contraseña", self.pedir(bien=False, op="candado", id=otro["id"], clave="otra que no es"))
                self.assertFalse(self.lista()["lugares"][-1]["candado"])
                self.pedir(op="candado", id=otro["id"], clave=CANDADO)
                self.assertEqual([c["archivo"] for c in self.lista()["lugares"][-1]["copias"]], [nombre])
                self.pedir(op="quitar", id=otro["id"])

    def test_si_el_candado_falla_a_medias_no_queda_puesto(self):
        x = self.agregar()
        for error in (OSError("x"), ValueError("x"), KeyError("x")):
            with mock.patch.object(N.EnNube, "probar", side_effect=error):
                self.pedir(bien=False, op="candado", id=x["id"], clave=CANDADO)
            self.assertNotIn("candado", self.R.LUGARES.secretos.de(x["id"]))
        self.pedir(bien=False, op="candado", id=x["id"], clave="con un\nsalto")

    def test_el_candado_solo_donde_toca(self):
        self.pedir(bien=False, op="candado", id=self.lugar("disco")["id"], clave=CANDADO)

    def test_la_prueba_del_mes(self):
        x = self.agregar()
        self.diario()
        l = self.R.LUGARES
        l.probar_si_toca(self.R.revisar, time.time() + 31 * 86400)
        self.assertTrue(l.estado()["lugares"][x["id"]]["prueba"]["bien"])
        with open(os.path.join(self.nube, "novamc-respaldos", self.nombres()[0]), "r+b") as f:
            f.truncate(300)
        l.probar_si_toca(self.R.revisar, time.time() + 65 * 86400)
        self.assertFalse(l.estado()["lugares"][x["id"]]["prueba"]["bien"])
        self.assertFalse(os.path.exists(os.path.join(self.respaldos, ".prueba")))


@unittest.skipUnless(DE_VERDAD, "BLOCKHOST_RCLONE no dice donde esta rclone")
class PruebaDeVerdad(ConLugares):
    """El programa de verdad contra servidores de verdad, en esta misma PC."""

    def servir(self, clase, *extra):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        carpeta = os.path.join(self.casa, "servido-" + clase)
        os.makedirs(os.path.join(carpeta, "cubo"))
        p = subprocess.Popen([DE_VERDAD, "serve", clase, "--addr", f"127.0.0.1:{puerto}", *extra, carpeta], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        for _ in range(100):
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", puerto), 1):
                break
            time.sleep(0.1)
        return puerto, carpeta

    def los_dos(self, clase, extra, datos):
        with mock.patch.object(N, "programa", lambda: [DE_VERDAD]):
            for candado in (False, True):
                with self.subTest(candado=candado):
                    self.ida_y_vuelta(clase, extra, datos, candado)

    def test_webdav(self):
        self.los_dos("webdav", ("--user", "ana", "--pass", "clave-1"), {"direccion": "http://127.0.0.1:%d"})

    def test_sftp(self):
        self.los_dos("sftp", ("--user", "ana", "--pass", "clave-1"), {"direccion": "127.0.0.1:%d"})

    def test_s3(self):
        self.los_dos("s3", ("--auth-key", "ana,clave-1"), {"direccion": "http://127.0.0.1:%d", "carpeta": "cubo"})

    def ida_y_vuelta(self, clase, extra, datos, candado):
        puerto, carpeta = self.servir(clase, *extra) if not candado else self.anterior
        self.anterior = puerto, carpeta
        datos = {"clase": clase, "usuario": "ana", "clave": "clave-1", **datos}
        datos["direccion"] %= puerto
        self.assertIn("El usuario o la contraseña", self.pedir(bien=False, op="poner", lugar={**datos, "clave": "mala"}))
        self.pedir(op="poner", lugar=datos)
        x = self.lista()["lugares"][-1]
        if candado:
            self.pedir(op="candado", id=x["id"], clave=CANDADO)
        self.respaldar()
        nombre = self.nombres()[-1]
        self.assertTrue(self.lista()["lugares"][-1]["estado"]["bien"], self.lista()["lugares"][-1])
        os.remove(os.path.join(self.respaldos, nombre))
        codigo, salida = self.correr(self.R.traer, x["id"], nombre)
        self.assertEqual((codigo, self.R.revisar(os.path.join(self.respaldos, nombre))), (0, ""), salida)
        if candado:
            hay = [os.path.join(r, n) for r, _, ns in os.walk(carpeta) for n in ns if "con-candado" in r]
            with open(hay[0], "rb") as f:
                self.assertEqual(f.read(6), b"RCLONE")
            self.pedir(op="quitar", id=x["id"])
            self.pedir(op="poner", lugar=datos)
            x = self.lista()["lugares"][-1]
            self.assertIn("Esa no es la contraseña", self.pedir(bien=False, op="candado", id=x["id"], clave="otra que no es"))
        self.pedir(op="quitar", id=x["id"])


if __name__ == "__main__":
    unittest.main()
