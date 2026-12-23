"""Pruebas de minipc/instalar_agente.py (con raiz falsa; no tocan systemd ni sudo).

    cd minipc && python -m unittest pruebas.prueba_instalar_agente -v
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.dirname(AQUI)
sys.path.insert(0, MINIPC)
sys.path.insert(0, os.path.join(os.path.dirname(MINIPC), "app"))
import instalar_agente as I  # noqa: E402


def visudo_ok(ruta):
    return True, ""


class PruebaInstalarAgente(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, True)
        self.unidad = os.path.join(self.raiz, "etc/systemd/system/blockhost-agente.service")
        self.sudoers = os.path.join(self.raiz, "etc/sudoers.d/blockhost-agente")

    def leer(self, ruta):
        with open(ruta, encoding="utf-8", newline="") as f:
            return f.read()

    def test_genera_unidad_exacta(self):
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.leer(self.unidad), (
            "[Unit]\nDescription=BlockHost agente (acceso desde otras PCs)\n"
            "After=network-online.target\nWants=network-online.target\n\n"
            "[Service]\nUser=walid\nExecStart=/usr/bin/python3 \"/home/walid/app/servidor.py\" --agente\n"
            "Restart=always\nKillMode=process\nRestartSec=5\nPrivateTmp=yes\n\n[Install]\nWantedBy=multi-user.target\n"))

    def test_genera_sudoers_exacto(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        self.assertEqual(self.leer(self.sudoers),
                         "walid ALL=(root) NOPASSWD: /usr/bin/python3 -I /usr/local/lib/blockhost/raiz_agente.py *\n")

    def test_copia_el_ayudante_y_lo_que_corre_root(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        lib = os.path.join(self.raiz, "usr/local/lib/blockhost")
        self.assertEqual(sorted(os.listdir(lib)), ["bedrock_puertos.py", "entrada_systemd.py", "horarios_systemd.py", "memoria.py", "raiz_agente.py", "respaldo_diario.py"])
        for n in os.listdir(lib):
            with open(os.path.join(lib, n), "rb") as a, open(os.path.join(MINIPC, n), "rb") as b:
                self.assertEqual(a.read(), b.read().replace(b"\r\n", b"\n"))

    def test_sudoers_pasa_por_visudo_antes_de_instalarse(self):
        vistos = []

        def visudo(ruta):
            vistos.append(self.leer(ruta))
            return False, "error de sintaxis"
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo)
        self.assertFalse(r["ok"])
        self.assertEqual(vistos, [I.sudoers("walid")])
        self.assertFalse(os.path.exists(self.sudoers))
        self.assertFalse(os.path.exists(self.unidad))
        self.assertEqual(os.listdir(os.path.dirname(self.sudoers)), [])
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "usr/local/lib/blockhost")))   # se deshizo todo

    def test_rechaza_usuarios_invalidos(self):
        for u in ("", "Root", "1abc", "a b", "a;b", "a\nb", "a" * 33, "../x", "x$", None):
            r = I.cmd_instalar(u, "/home/x/app", self.raiz, validar_sudoers=visudo_ok)
            self.assertFalse(r["ok"], u)
        self.assertFalse(os.path.exists(self.unidad))
        self.assertFalse(os.path.exists(self.sudoers))

    def test_rechaza_root(self):
        r = I.cmd_instalar("root", "/root/app", self.raiz, validar_sudoers=visudo_ok)
        self.assertEqual(r, {"ok": False, "error": "No uses el usuario root. Entra con tu usuario normal."})
        self.assertFalse(os.path.exists(self.unidad))
        self.assertFalse(os.path.exists(self.sudoers))

    def test_acepta_usuarios_validos(self):
        for u in ("_a", "walid", "a-b_c9", "a" * 32):
            self.assertTrue(I.cmd_instalar(u, "/home/x/app", self.raiz, validar_sudoers=visudo_ok)["ok"], u)

    def test_rechaza_rutas_invalidas(self):
        for ruta in ("", "app", "/home/x/a\nExecStart=/bin/sh", "/home/x\n", '/home/x/a"b', "/home/x/a\\b", "/home/x/a%h", "/home/x/$HOME", "/home/../etc", "/a;b"):
            r = I.cmd_instalar("walid", ruta, self.raiz, validar_sudoers=visudo_ok)
            self.assertFalse(r["ok"], ruta)
        self.assertFalse(os.path.exists(self.unidad))

    def test_quitar_borra_ambos(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        self.assertTrue(os.path.exists(self.unidad) and os.path.exists(self.sudoers))
        self.assertTrue(I.cmd_quitar(self.raiz)["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "usr/local/lib/blockhost")))
        self.assertFalse(os.path.exists(self.unidad))
        self.assertFalse(os.path.exists(self.sudoers))
        self.assertTrue(I.cmd_quitar(self.raiz)["ok"])    # repetirlo no falla

    def test_reglas_ufw_solo_lan(self):
        reglas = I.reglas_ufw()
        self.assertEqual(len(reglas), 8)
        for r in reglas[:6]:
            self.assertIn(r[1], ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
        # desde otra casa: solo por Tailscale y solo al agente
        for r in reglas[6:]:
            self.assertEqual(r[:5], ["in", "on", "tailscale0", "from", "100.64.0.0/10"])
        self.assertEqual([r[8:] for r in reglas[6:]], [["25590:25599", "proto", "tcp"], ["25591", "proto", "udp"]])
        self.assertIn(["from", "192.168.0.0/16", "to", "any", "port", "25590:25599", "proto", "tcp"], reglas)
        self.assertIn(["from", "192.168.0.0/16", "to", "any", "port", "25591", "proto", "udp"], reglas)

    def test_ufw_activo_se_detecta_por_su_estado(self):
        self.assertTrue(I._ufw_activo(lambda *a: (0, "Status: active\n\nTo  Action")))
        self.assertFalse(I._ufw_activo(lambda *a: (0, "Status: inactive")))
        self.assertFalse(I._ufw_activo(lambda *a: (127, "")))

    def test_ordenes_corren_en_ingles_para_leer_el_estado(self):
        # Un Linux en espanol responde "Estado: activo"; las ordenes se corren con LC_ALL=C
        vistos = {}
        def falso_run(args, **kw):
            vistos.update(kw.get("env") or {})
            return mock.Mock(returncode=0, stdout="Status: active", stderr="")
        with mock.patch.object(I.subprocess, "run", falso_run):
            self.assertEqual(I.ejecutar_real("ufw", "status"), (0, "Status: active"))
        self.assertEqual((vistos.get("LC_ALL"), vistos.get("LANG")), ("C", "C"))

    def ejecutor(self, fallan=()):
        self.llamadas = []

        def ejecutar(*args, timeout=60):
            self.llamadas.append(args)
            if args[:2] == ("ufw", "status"):
                return 0, "Status: active"
            if any(args[:len(f)] == f for f in fallan):
                return 1, "fallo"
            return 0, ""
        return ejecutar

    def test_instalacion_completa_con_ufw_y_systemd(self):
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, ejecutar=self.ejecutor(), validar_sudoers=visudo_ok)
        self.assertTrue(r["ok"], r)
        self.assertEqual(sum(1 for a in self.llamadas if a[:2] == ("ufw", "allow")), 8)
        self.assertIn(("/usr/bin/systemctl", "restart", "blockhost-agente.service"), self.llamadas)

    def test_si_ufw_falla_se_deshace_todo(self):
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok,
                           ejecutar=self.ejecutor(fallan=[("ufw", "allow", "from", "172.16.0.0/12")]))
        self.assertFalse(r["ok"])
        for ruta in (self.unidad, self.sudoers, os.path.join(self.raiz, "usr/local/lib/blockhost")):
            self.assertFalse(os.path.exists(ruta), ruta)
        borradas = [a for a in self.llamadas if a[:3] == ("ufw", "delete", "allow")]
        self.assertEqual(len(borradas), 2)      # las dos reglas que si se pusieron

    def test_si_no_inicia_se_deshace_todo(self):
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok,
                           ejecutar=self.ejecutor(fallan=[("/usr/bin/systemctl", "restart"), ("/usr/bin/systemctl", "is-enabled")]))
        self.assertFalse(r["ok"])
        self.assertFalse(os.path.exists(self.unidad))
        self.assertFalse(os.path.exists(self.sudoers))
        self.assertIn(("/usr/bin/systemctl", "disable", "--now", "blockhost-agente.service"), self.llamadas)

    def test_quitar_no_toca_la_copia_del_despertador_y_borra_restaurar_viejo(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        lib = os.path.join(self.raiz, "usr/local/lib/blockhost")
        for n in ("despertador.py", "restaurar.sh"):
            with open(os.path.join(lib, n), "w") as f:
                f.write("x")
        I.cmd_quitar(self.raiz)
        self.assertEqual(os.listdir(lib), ["despertador.py"])

    def test_instalar_borra_restaurar_sh_viejo(self):
        lib = os.path.join(self.raiz, "usr/local/lib/blockhost")
        os.makedirs(lib)
        with open(os.path.join(lib, "restaurar.sh"), "w") as f:
            f.write("viejo")
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        self.assertNotIn("restaurar.sh", os.listdir(lib))

    def test_al_fallar_se_restauran_archivos_antes_de_recargar_y_se_reinicia_el_agente_anterior(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        ayud = os.path.join(self.raiz, "usr/local/lib/blockhost/raiz_agente.py")
        with open(ayud, "w") as f:
            f.write("version buena")
        visto = []
        ej = self.ejecutor(fallan=[("/usr/bin/systemctl", "restart")])

        def ejecutar(*args, timeout=60):
            if args[:2] == ("/usr/bin/systemctl", "daemon-reload") and len(self.llamadas) > 8:
                visto.append(self.leer(ayud))       # contenido del ayudante cuando se recarga al deshacer
            return ej(*args, timeout=timeout)
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, ejecutar=ejecutar, validar_sudoers=visudo_ok)
        self.assertFalse(r["ok"])
        self.assertEqual(visto[-1], "version buena")
        self.assertEqual(self.llamadas[-2:], [("/usr/bin/systemctl", "daemon-reload"), ("/usr/bin/systemctl", "restart", "blockhost-agente.service")])

    def test_reinstalacion_fallida_no_pierde_las_copias_anteriores(self):
        I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok)
        ayud = os.path.join(self.raiz, "usr/local/lib/blockhost/raiz_agente.py")
        with open(ayud, "w") as f:
            f.write("version buena")
        os.chmod(ayud, 0o755)
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=lambda r: (False, "mal"))
        self.assertFalse(r["ok"])
        self.assertEqual(self.leer(ayud), "version buena")
        self.assertTrue(os.path.exists(self.unidad) and os.path.exists(self.sudoers))
        self.assertEqual(self.leer(self.sudoers), I.sudoers("walid"))

    def test_ufw_ya_existente_no_se_borra_al_deshacer(self):
        llamadas = []

        def ejecutar(*args, timeout=60):
            llamadas.append(args)
            if args[:2] == ("ufw", "status"):
                return 0, "Status: active"
            if args[:2] == ("ufw", "allow"):
                return 0, "Skipping adding existing rule"
            if args[1:2] == ("restart",):
                return 1, "no"
            return 0, ""
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, ejecutar=ejecutar, validar_sudoers=visudo_ok)
        self.assertFalse(r["ok"])
        self.assertFalse([a for a in llamadas if a[:3] == ("ufw", "delete", "allow")])

    def test_daemon_reload_fallido_deshace(self):
        r = I.cmd_instalar("walid", "/home/walid/app", self.raiz, validar_sudoers=visudo_ok,
                           ejecutar=self.ejecutor(fallan=[("/usr/bin/systemctl", "daemon-reload")]))
        self.assertFalse(r["ok"])
        self.assertFalse(os.path.exists(self.unidad))

    def test_dir_seguro(self):
        self.assertFalse(I.dir_seguro(os.path.join(self.raiz, "no-existe")))
        if hasattr(os, "geteuid"):
            self.assertFalse(I.dir_seguro(self.raiz) and os.geteuid() != 0)   # de un usuario normal no es seguro

    def test_main_uso(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(I.main(["--instalar", "x"]), 1)

    # ---- paquete (ejecutable), rutas con espacios, firewalld, sin firewall
    EXE = "/home/a/.local/share/BlockHost/app/BlockHost"

    def test_unidad_con_ejecutable(self):
        r = I.cmd_instalar("a", self.EXE, self.raiz, validar_sudoers=visudo_ok)
        self.assertTrue(r["ok"], r)
        self.assertIn('ExecStart="/home/a/.local/share/BlockHost/app/BlockHost" --agente\n', self.leer(self.unidad))
        self.assertNotIn("python3 ", self.leer(self.unidad).split("ExecStart=")[1].split("\n")[0])

    def test_unidad_ruta_con_espacios(self):
        for ruta in ("/home/a/Descargas/Mis cosas/BlockHost/app/BlockHost", "/home/a/Descargas/Música ñ/BlockHost/app/BlockHost"):
            self.assertTrue(I.cmd_instalar("a", ruta, self.raiz, validar_sudoers=visudo_ok)["ok"], ruta)
            self.assertIn('ExecStart="%s" --agente\n' % ruta, self.leer(self.unidad))
        carpeta = "/home/a/Mis cosas/app"
        self.assertTrue(I.cmd_instalar("a", carpeta, self.raiz, validar_sudoers=visudo_ok)["ok"])
        self.assertIn('ExecStart=/usr/bin/python3 "%s/servidor.py" --agente\n' % carpeta, self.leer(self.unidad))

    def test_ruta_con_bytes_invalidos_se_rechaza_sin_dejar_nada(self):
        r = I.cmd_instalar("a", "/home/x/a\udce9", self.raiz, validar_sudoers=visudo_ok)
        self.assertFalse(r["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "usr/local/lib/blockhost")))
        self.assertFalse(os.path.exists(self.unidad))

    def test_error_de_codificacion_al_escribir_deshace_todo(self):
        original = I.unidad
        I.unidad = lambda *a, **k: "x\udce9"
        self.addCleanup(setattr, I, "unidad", original)
        r = I.cmd_instalar("a", self.EXE, self.raiz, validar_sudoers=visudo_ok)
        self.assertFalse(r["ok"])
        for ruta in (self.unidad, self.sudoers, os.path.join(self.raiz, "usr/local/lib/blockhost")):
            self.assertFalse(os.path.exists(ruta), ruta)

    def test_ruta_existente_decide_ejecutable_o_carpeta(self):
        os.makedirs(os.path.join(self.raiz, "opt/app"))
        os.makedirs(os.path.join(self.raiz, "opt/bin"))
        with open(os.path.join(self.raiz, "opt/bin/programa"), "w") as f:
            f.write("x")
        self.assertFalse(I.es_ejecutable("/opt/app", self.raiz))
        self.assertTrue(I.es_ejecutable("/opt/bin/programa", self.raiz))

    def ejecutor_fw(self, ufw="inactive", firewalld="running", fallan=(), ya=False):
        self.llamadas = []

        def ejecutar(*args, timeout=60):
            self.llamadas.append(args)
            if args[:2] == ("ufw", "status"):
                return (0, "Status: " + ufw) if ufw else (127, "")
            if args[:2] == ("firewall-cmd", "--state"):
                return (0, firewalld) if firewalld else (127, "")
            if any(args[:len(f)] == f for f in fallan):
                return 1, "fallo"
            if ya and args[:2] == ("firewall-cmd", "--permanent"):
                return 0, "Warning: ALREADY_ENABLED"
            return 0, ""
        return ejecutar

    def test_firewalld(self):
        r = I.cmd_instalar("a", self.EXE, self.raiz, ejecutar=self.ejecutor_fw(), validar_sudoers=visudo_ok)
        self.assertEqual((r["ok"], r["firewall"]), (True, "firewalld"))
        reglas = [a[2] for a in self.llamadas if a[:2] == ("firewall-cmd", "--permanent")]
        self.assertEqual(len(reglas), 8)
        # esas direcciones las usan tambien algunas companias de internet: la de llegada tiene que ser igual la de Tailscale
        self.assertEqual(sum('source address="100.64.0.0/10" destination address="100.64.0.0/10"' in r for r in reglas), 2)
        for red in I.REDES_LAN:
            self.assertIn('--add-rich-rule=rule family="ipv4" source address="%s" port port="25590-25599" protocol="tcp" accept' % red, reglas)
            self.assertIn('--add-rich-rule=rule family="ipv4" source address="%s" port port="25591" protocol="udp" accept' % red, reglas)
        idx = [i for i, a in enumerate(self.llamadas) if a == ("firewall-cmd", "--reload")]
        self.assertEqual(len(idx), 1)
        self.assertGreater(idx[0], max(i for i, a in enumerate(self.llamadas) if a[:2] == ("firewall-cmd", "--permanent")))
        self.assertFalse([a for a in self.llamadas if a[0] == "ufw" and a[1] != "status"])

    def test_ufw_tiene_prioridad_y_se_informa(self):
        r = I.cmd_instalar("a", self.EXE, self.raiz, ejecutar=self.ejecutor_fw(ufw="active"), validar_sudoers=visudo_ok)
        self.assertEqual(r["firewall"], "ufw")
        self.assertFalse([a for a in self.llamadas if a[0] == "firewall-cmd"])

    def test_sin_firewall(self):
        for ej in (self.ejecutor_fw(ufw=None, firewalld=None), self.ejecutor_fw(ufw="inactive", firewalld="not running")):
            r = I.cmd_instalar("a", self.EXE, self.raiz, ejecutar=ej, validar_sudoers=visudo_ok)
            self.assertEqual((r["ok"], r["firewall"]), (True, "ninguno"), r)
            self.assertFalse([a for a in self.llamadas if a[:2] in (("firewall-cmd", "--permanent"), ("ufw", "allow"))])
            self.assertIn(("/usr/bin/systemctl", "restart", "blockhost-agente.service"), self.llamadas)

    def test_firewalld_falla_se_deshace(self):
        r = I.cmd_instalar("a", self.EXE, self.raiz, validar_sudoers=visudo_ok,
                           ejecutar=self.ejecutor_fw(fallan=[("/usr/bin/systemctl", "restart"), ("/usr/bin/systemctl", "is-enabled")]))
        self.assertFalse(r["ok"])
        quitadas = [a for a in self.llamadas if a[:2] == ("firewall-cmd", "--permanent") and a[2].startswith("--remove-rich-rule=")]
        self.assertEqual(len(quitadas), 8)
        self.assertLess(self.llamadas.index(quitadas[-1]), max(i for i, a in enumerate(self.llamadas) if a == ("firewall-cmd", "--reload")))
        self.assertFalse(os.path.exists(self.unidad))

    def test_firewalld_regla_ya_existente_no_se_borra_al_deshacer(self):
        r = I.cmd_instalar("a", self.EXE, self.raiz, validar_sudoers=visudo_ok,
                           ejecutar=self.ejecutor_fw(ya=True, fallan=[("/usr/bin/systemctl", "restart")]))
        self.assertFalse(r["ok"])
        self.assertFalse([a for a in self.llamadas if len(a) > 2 and a[2].startswith("--remove-rich-rule=")])

    def test_reinstalar_idempotente(self):
        resultados = []
        for _ in range(2):
            resultados.append(I.cmd_instalar("a", self.EXE, self.raiz, ejecutar=self.ejecutor_fw(), validar_sudoers=visudo_ok))
            self.assertEqual(self.llamadas.count(("/usr/bin/systemctl", "restart", "blockhost-agente.service")), 1)
        self.assertEqual(resultados[0], resultados[1])
        self.assertTrue(resultados[1]["ok"])
        self.assertEqual(self.leer(self.sudoers), I.sudoers("a"))
        self.assertEqual(self.leer(self.unidad).count("ExecStart="), 1)
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.sudoers))), ["blockhost-agente"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.raiz, "usr/local/lib/blockhost"))), ["bedrock_puertos.py", "entrada_systemd.py", "horarios_systemd.py", "memoria.py", "raiz_agente.py", "respaldo_diario.py"])

    def test_quitar_firewalld(self):
        ej = self.ejecutor_fw()
        I.cmd_instalar("a", self.EXE, self.raiz, ejecutar=ej, validar_sudoers=visudo_ok)
        self.llamadas.clear()
        self.assertTrue(I.cmd_quitar(self.raiz, ejecutar=ej)["ok"])
        quitadas = [a[2] for a in self.llamadas if a[:2] == ("firewall-cmd", "--permanent")]
        self.assertEqual(sorted(quitadas), sorted("--remove-rich-rule=" + r for r in I.reglas_firewalld()))
        self.assertEqual(self.llamadas[-1], ("firewall-cmd", "--reload"))

    def test_falta_python3(self):
        casos = {"apt-get": "sudo apt install python3", "dnf": "sudo dnf install python3",
                 "pacman": "sudo pacman -S python", "zypper": "sudo zypper install python3"}
        for gestor, orden in casos.items():
            r = I.cmd_instalar("a", self.EXE, self.raiz, validar_sudoers=visudo_ok, hay_python=lambda: False,
                               donde=lambda n, g=gestor: "/usr/bin/" + n if n == g else None)
            self.assertEqual(r, {"ok": False, "error": "Falta python3. Instálalo con: " + orden})
        self.assertFalse(os.path.exists(self.unidad))
        r = I.cmd_instalar("a", self.EXE, self.raiz, validar_sudoers=visudo_ok, hay_python=lambda: False, donde=lambda n: None)
        self.assertFalse(r["ok"])

    def test_sesion_local_agente_pasa_por_el_ayudante(self):
        import agente

        class SesionLocal:
            def __init__(self):
                self._pw = None
                self.vistos = []

            def ejecutar(self, comando, entrada=None, timeout=60):
                self.vistos.append(comando)
                return 0, "ok", ""

        class App:
            pass
        App.SesionLocal = SesionLocal
        s = agente.SesionLocalAgente(App)
        self.assertIsNotNone(s._pw)
        self.assertEqual(s.root("sh -c 'systemctl reset-failed minecraft 2>/dev/null; systemctl restart minecraft'"), (0, "ok", ""))
        self.assertEqual(s.vistos, ["sudo -n /usr/bin/python3 -I /usr/local/lib/blockhost/raiz_agente.py servicio restart minecraft"])
        s.vistos.clear()
        self.assertEqual(s.root("kill -15 10 11")[0], 0)
        self.assertEqual(len(s.vistos), 2)
        s.vistos.clear()
        self.assertEqual(s.root("chpasswd", extra="u:p\n"), (1, "", "Esto no se puede hacer desde otra PC. Hazlo en la PC del servidor."))
        self.assertEqual(s.vistos, [])


if __name__ == "__main__":
    unittest.main()
