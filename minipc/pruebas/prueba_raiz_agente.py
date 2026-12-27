"""Pruebas de minipc/raiz_agente.py (ayudante de root) y de app/raiz_cliente.py (traduccion de comandos).

    cd minipc && python -m unittest pruebas.prueba_raiz_agente -v
"""
import contextlib
import glob
import io
import os
import sys
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.dirname(AQUI)
sys.path.insert(0, MINIPC)
sys.path.insert(0, os.path.join(os.path.dirname(MINIPC), "app"))
import raiz_agente as R  # noqa: E402
import raiz_cliente as C  # noqa: E402

ENV = {"SUDO_USER": "walid"}
RESPALDO = "/home/walid/respaldos/novamc-2026-01-02_0304.tar.gz"


class SistemaFalso(R.Sistema):
    PROCESOS = {1: (0, 0, 0), 500: (1000, 1000, 1000), 501: (1000, 1000, 1000), 600: (0, 0, 0), 700: (1001, 1001, 1001),
                800: (0, 0, 0), 801: (1000, 1000, 1000),
                510: (1000, 0, 0), 511: (1000, 1000, 0), 512: (0, 1000, 1000)}      # uno con root efectivo / guardado
    CGROUPS = {800: "0::/system.slice/minecraft.service\n", 700: "0::/user.slice/user-1001.slice/session-1.scope\n",
               600: "0::/system.slice/ssh.service\n", 1: "0::/init.scope\n",
               # un proceso de otro usuario con un nombre que imita al servicio, sin estar bajo /system.slice/
               701: "0::/user.slice/minecraft.service\n", 702: "0::/system.slice/xminecraft.service\n",
               703: "0::/system.slice/ssh.service/minecraft.service\n"}
    PROCESOS.update({701: (1001, 1001, 1001), 702: (1001, 1001, 1001), 703: (1001, 1001, 1001)})

    def uids_de(self, pid):
        return self.PROCESOS.get(pid)

    def cgroup_de(self, pid):
        return self.CGROUPS.get(pid, "")

    def usuario(self, nombre):
        return {"walid": (1000, 1000, "/home/walid"), "root": (0, 0, "/root"), "otro": (1001, 1001, "/home/otro")}.get(nombre)


def construir(*argv, env=ENV):
    return R.construir(list(argv), env, SistemaFalso())


class PruebaAyudante(unittest.TestCase):
    def setUp(self):
        self._rb = R.ruta_bin
        R.ruta_bin = lambda n: "/usr/bin/" + n
        self.addCleanup(setattr, R, "ruta_bin", self._rb)

    def test_servicio_valido(self):
        self.assertEqual(construir("servicio", "stop", "playit"), [("run", ["/usr/bin/systemctl", "stop", "playit"], False)])
        self.assertEqual(construir("servicio", "restart", "minecraft"), [
            ("run", ["/usr/bin/systemctl", "reset-failed", "minecraft"], True),
            ("run", ["/usr/bin/systemctl", "restart", "minecraft"], False)])
        self.assertEqual(construir("servicio", "disable", "viaproxy")[-1][1], ["/usr/bin/systemctl", "disable", "--now", "viaproxy"])

    def test_version(self):
        self.assertEqual(R.VERSION_AYUDANTE, 7)
        self.assertEqual(construir("version"), [("texto", "7")])
        self.assertEqual(R.ejecutar(construir("version")), (0, "7"))
        with contextlib.redirect_stdout(io.StringIO()) as sal:
            self.assertEqual(R.main(["version"]), 0)
        self.assertEqual(sal.getvalue(), "7\n")
        with self.assertRaises(R.Rechazo):
            construir("version", "x")

    def test_restart_agente_permitido(self):
        self.assertEqual(construir("servicio", "restart", "blockhost-agente"),
                         [("run", ["/usr/bin/systemctl", "--no-block", "restart", "blockhost-agente"], False)])

    def test_stop_agente_no_permitido(self):
        for accion in ("stop", "start", "disable", "enable", "reset-failed", "mask"):
            with self.assertRaises(R.Rechazo, msg=accion):
                construir("servicio", accion, "blockhost-agente")
        for unidad in ("blockhost-agente.service", "blockhost-agente2", "blockhost-despertador"):
            with self.assertRaises(R.Rechazo, msg=unidad):
                construir("servicio", "restart", unidad)

    def test_rechaza_lo_que_no_es_suyo(self):
        malos = [
            (), ("nada",), ("servicio", "stop", "sshd"), ("servicio", "mask", "minecraft"), ("servicio", "stop", "minecraft;id"),
            ("servicio", "stop", "../minecraft"), ("servicio", "stop"), ("servicio", "stop", "minecraft", "extra"),
            ("registro", "ssh", "10"), ("registro", "minecraft", "0"), ("registro", "minecraft", "2001"), ("registro", "minecraft", "-5"),
            ("matar", "1", "9"), ("matar", "600", "9"), ("matar", "999", "9"), ("matar", "500", "2"), ("matar", "500", "9", "x"),
            ("matar", "-1", "9"), ("matar", "5 00", "9"), ("matar", "700", "9"), ("prioridad", "1", "5"), ("prioridad", "700", "5"),
            ("prioridad", "500", "-11"), ("prioridad", "500", "20"),
            ("prioridad", "500", "abc"), ("energia", "kexec"), ("energia", "reboot", "now"),
            ("memoria", "poner", "512"), ("memoria", "poner", "a", "b"), ("memoria", "ver"), ("memoria", "poner", "1;x", "2"),
            ("respaldo",), ("respaldo", "poner"), ("respaldo", "poner", "24:00"), ("respaldo", "poner", "4:00"), ("respaldo", "poner", "04:00\n"),
            ("respaldo", "poner", "otro", "04:00"), ("respaldo", "quitar", "x"), ("respaldo", "ver"),
            ("horarios",), ("horarios", "poner", "otro"), ("horarios", "poner", "minecraft", "x"), ("horarios", "quitar", "ssh"), ("horarios", "paso"),
            ("bedrock",), ("bedrock", "abrir"), ("bedrock", "abrir", "22"), ("bedrock", "abrir", "25575"), ("bedrock", "abrir", "19200"), ("bedrock", "abrir", "25564"), ("bedrock", "abrir", "25590"),
            ("bedrock", "abrir", "19132\n"), ("bedrock", "mirar", "19132"), ("bedrock", "abrir", "19132", "x"),
            ("despertador", "instalar", "walid", "10"), ("despertador", "desinstalar"),
            ("matar", "510", "9"), ("matar", "511", "9"), ("matar", "512", "9"), ("matar", "701", "9"), ("matar", "702", "9"), ("matar", "703", "9"),
            ("servicio", "start", "blockhost-despertador"),
            ("restaurar", "/home/walid/respaldos/../../etc/passwd"), ("restaurar", "/home/otro/respaldos/novamc-2026-01-02_0304.tar.gz"),
            ("restaurar", RESPALDO + ".sh"), ("restaurar", "/tmp/x"), ("restaurar", RESPALDO, "x"),
            (R.MODO_USUARIO, RESPALDO),
        ]
        for m in malos:
            with self.assertRaises(R.Rechazo, msg=str(m)):
                construir(*m)

    def test_sin_sudo_user_o_siendo_root_no_hay_usuario(self):
        for env in ({}, {"SUDO_USER": "Bad;user"}, {"SUDO_USER": "root"}, {"SUDO_USER": "noexiste"}):
            for orden in (("restaurar", RESPALDO), ("matar", "500", "9")):
                with self.assertRaises(R.Rechazo, msg=str((env, orden))):
                    construir(*orden, env=env)

    def test_matar_y_prioridad_solo_procesos_del_usuario_o_servicios(self):
        self.assertEqual(construir("matar", "500", "15"), [("kill", 500, 15)])        # del usuario
        self.assertEqual(construir("matar", "800", "9"), [("kill", 800, 9)])          # servicio minecraft (aunque sea de root)
        self.assertEqual(construir("matar", "801", "9"), [("kill", 801, 9)])
        self.assertEqual(construir("prioridad", "800", "5")[0][1][-1], "800")
        for pid in ("1", "600", "700", "999"):                                          # init, ssh de root, de otro usuario, no existe
            with self.assertRaises(R.Rechazo):
                construir("matar", pid, "15")
            with self.assertRaises(R.Rechazo):
                construir("prioridad", pid, "5")

    def test_ordenes_validas(self):
        self.assertEqual(construir("registro", "minecraft", "150"),
                         [("run", ["/usr/bin/journalctl", "-u", "minecraft", "-n", "150", "--no-pager", "-o", "cat"], False)])
        self.assertEqual(construir("prioridad", "500", "-5"), [("run", ["/usr/bin/renice", "-n", "-5", "-p", "500"], False)])
        self.assertEqual(construir("energia", "reboot"),
                         [("run", ["/usr/bin/systemd-run", "--on-active=3", "/usr/bin/systemctl", "reboot"], False)])
        self.assertEqual(construir("memoria", "poner", "1024", "2048")[0][1],
                         ["/usr/bin/python3", "-I", "/usr/local/lib/blockhost/memoria.py", "poner", "1024", "2048"])
        self.assertEqual(construir("memoria", "deshacer")[0][1][-1], "deshacer")
        horarios = ["/usr/bin/python3", "-I", "/usr/local/lib/blockhost/horarios_systemd.py"]
        self.assertEqual(construir("horarios", "poner", "minecraft-amigos")[0][1], [*horarios, "poner", "walid", "minecraft-amigos"])
        self.assertEqual(construir("horarios", "quitar")[0][1], [*horarios, "quitar"])
        entrada = ["/usr/bin/python3", "-I", "/usr/local/lib/blockhost/entrada_systemd.py"]
        self.assertEqual(construir("entrada", "poner", "minecraft-amigos")[0][1], [*entrada, "poner", "walid", "minecraft-amigos"])
        self.assertEqual(construir("entrada", "quitar")[0][1], [*entrada, "quitar"])
        for mala in (("entrada",), ("entrada", "poner", "ssh"), ("entrada", "abrir")):
            with self.subTest(mala), self.assertRaises(R.Rechazo):
                construir(*mala)
        self.assertEqual(construir("bedrock", "abrir", "25565")[0][1][-2:], ["abrir", "25565"])
        self.assertEqual(construir("bedrock", "abrir", "19132")[0][1],
                         ["/usr/bin/python3", "-I", "/usr/local/lib/blockhost/bedrock_puertos.py", "abrir", "19132"])
        self.assertEqual(construir("respaldo", "poner", "21:30")[0][1],          # siempre para quien lo llamo
                         ["/usr/bin/python3", "-I", "/usr/local/lib/blockhost/respaldo_diario.py", "poner", "walid", "21:30"])

    def test_restaurar_root_solo_para_y_prende_minecraft(self):
        pasos = construir("restaurar", RESPALDO)
        self.assertEqual([p for p in pasos if p[0] == "run"], [
            ("run", ["/usr/bin/systemctl", "stop", "minecraft"], False),
            ("run", ["/usr/bin/systemctl", "reset-failed", "minecraft"], True),
            ("run", ["/usr/bin/systemctl", "start", "minecraft"], "siempre")])
        usuario = [p for p in pasos if p[0] == "user"]
        self.assertEqual(usuario, [("user", ["/usr/bin/python3", "-I", "/usr/local/lib/blockhost/raiz_agente.py",
                                              R.MODO_USUARIO, RESPALDO], "walid")])

    def test_nunca_hay_shell(self):
        for paso in construir("restaurar", RESPALDO) + construir("servicio", "restart", "minecraft"):
            self.assertIsInstance(paso[1], list)
            self.assertNotIn(paso[1][0].rsplit("/", 1)[-1], ("sh", "dash", "bash"))

    def test_los_hijos_de_python_van_aislados(self):
        for orden in (("memoria", "deshacer"), ("restaurar", RESPALDO)):
            for paso in construir(*orden):
                if paso[1][0].endswith("python3"):
                    self.assertEqual(paso[1][1], "-I")

    def test_ejecutar_usa_cwd_raiz_y_entorno_limpio(self):
        llamadas = []

        def falso(args, **kw):
            llamadas.append(kw)
            return "", 0
        orig = R._correr
        R._correr = falso
        self.addCleanup(setattr, R, "_correr", orig)
        R.ejecutar([("run", ["/usr/bin/true"], False)])
        self.assertEqual(llamadas[0]["cwd"], "/")
        self.assertEqual(llamadas[0]["env"], {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"})

    def test_ejecutar_el_paso_de_usuario_baja_permisos_y_siempre_prende(self):
        llamadas = []

        def falso(args, **kw):
            llamadas.append((args, kw))
            return "fallo", 1 if args[0].endswith("python3") else 0
        orig = R._correr
        R._correr = falso
        self.addCleanup(setattr, R, "_correr", orig)
        codigo, _ = R.ejecutar(construir("restaurar", RESPALDO), SistemaFalso())
        self.assertEqual(codigo, 1)
        usuario = [kw for a, kw in llamadas if a[0].endswith("python3")][0]
        self.assertEqual((usuario["user"], usuario["group"]), (1000, 1000))
        self.assertEqual(usuario["env"]["HOME"], "/home/walid")
        self.assertEqual([a[1:] for a, _ in llamadas if a[0].endswith("systemctl")],
                         [["stop", "minecraft"], ["reset-failed", "minecraft"], ["start", "minecraft"]])   # prende aunque fallo


class PruebaRestaurarComoUsuario(unittest.TestCase):
    def setUp(self):
        import shutil
        import tarfile
        import tempfile
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.srv = os.path.join(self.casa, "minecraft-server")
        os.makedirs(os.path.join(self.srv, "world"))
        with open(os.path.join(self.srv, "world", "level.dat"), "w") as f:
            f.write("viejo")
        with open(os.path.join(self.srv, "server.properties"), "w") as f:
            f.write("level-name=world\n")
        self.uid = os.stat(self.srv).st_uid
        self.tar = os.path.join(self.casa, "respaldo.tar.gz")
        self.hacer_tar(self.tar, "world", {"level.dat": "nuevo"})
        self.tarfile = tarfile

    def hacer_tar(self, ruta, mundo, archivos):
        import io
        import tarfile
        with tarfile.open(ruta, "w:gz") as t:
            for n, c in archivos.items():
                d = c.encode()
                i = tarfile.TarInfo("minecraft-server/%s/%s" % (mundo, n))
                i.size = len(d)
                t.addfile(i, io.BytesIO(d))

    def restaurar(self, **kw):
        return R.restaurar_como_usuario(self.tar, self.casa, self.uid, fecha="F", salida=lambda t: None, **kw)

    def leer(self, *p):
        with open(os.path.join(self.srv, *p)) as f:
            return f.read()

    def test_restaura_y_guarda_el_mundo_anterior(self):
        self.restaurar()
        self.assertEqual(self.leer("world", "level.dat"), "nuevo")
        self.assertEqual(self.leer("world-antes-de-restaurar-F", "level.dat"), "viejo")
        self.assertEqual([n for n in os.listdir(self.casa) if n.startswith(".restaurar-")], [])

    def tar_varios(self, mundos):
        import io
        import tarfile
        with tarfile.open(self.tar, "w:gz") as t:
            for mundo, c in mundos.items():
                d = c.encode()
                i = tarfile.TarInfo("minecraft-server/%s/level.dat" % mundo)
                i.size = len(d)
                t.addfile(i, io.BytesIO(d))

    def test_en_paper_tambien_vuelven_el_nether_y_el_end(self):
        os.makedirs(os.path.join(self.srv, "world_nether"))
        with open(os.path.join(self.srv, "world_nether", "level.dat"), "w") as f:
            f.write("nether viejo")
        self.tar_varios({"world": "nuevo", "world_nether": "nether nuevo", "world_the_end": "end nuevo"})
        self.restaurar()
        self.assertEqual(self.leer("world", "level.dat"), "nuevo")
        self.assertEqual(self.leer("world_nether", "level.dat"), "nether nuevo")
        self.assertEqual(self.leer("world_the_end", "level.dat"), "end nuevo")
        self.assertEqual(self.leer("world_nether-antes-de-restaurar-F", "level.dat"), "nether viejo")

    def test_quedan_los_apartados_de_esta_semana_y_el_mas_nuevo(self):
        os.makedirs(os.path.join(self.srv, "world-antes-de-restaurar-20200101-000000"))
        ayer = "world-antes-de-restaurar-" + time.strftime("%Y%m%d-%H%M%S", time.localtime(time.time() - 86400))
        os.makedirs(os.path.join(self.srv, ayer))
        os.makedirs(os.path.join(self.srv, "world_nether-antes-de-restaurar-20200101-000000"))
        R.restaurar_como_usuario(self.tar, self.casa, self.uid, fecha="20991231-000000", salida=lambda t: None)
        apartados = sorted(n for n in os.listdir(self.srv) if "-antes-de-restaurar-" in n)
        self.assertEqual(apartados, [ayer, "world-antes-de-restaurar-20991231-000000", "world_nether-antes-de-restaurar-20200101-000000"])

    @unittest.skipUnless(hasattr(os, "fork") and os.name == "posix", "el candado de respaldos es de Linux")
    def test_no_restaura_mientras_se_hace_un_respaldo(self):
        import fcntl
        os.makedirs(os.path.join(self.casa, "BlockHost"), exist_ok=True)
        with open(os.path.join(self.casa, "BlockHost", "respaldo.lock"), "a+b") as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(R.Rechazo):
                self.restaurar()
        self.assertEqual(self.leer("world", "level.dat"), "viejo")

    def test_level_name_con_barra_o_puntos_se_rechaza(self):
        for malo in ("../x", "a/b", "..", "/etc", "a;b", "", "x" * 65, "$(id)"):
            with open(os.path.join(self.srv, "server.properties"), "w") as f:
                f.write("level-name=%s\n" % malo)
            if malo == "":
                continue            # vacio = "world" (por defecto de Minecraft)
            with self.assertRaises(R.Rechazo, msg=malo):
                self.restaurar()
        self.assertEqual(self.leer("world", "level.dat"), "viejo")

    def test_carpeta_del_servidor_con_enlace_se_rechaza(self):
        import shutil
        real = os.path.join(self.casa, "otro-sitio")
        shutil.move(self.srv, real)
        try:
            os.symlink(real, self.srv)
        except (OSError, NotImplementedError):
            self.skipTest("no se pueden crear enlaces aqui")
        with self.assertRaises(R.Rechazo):
            self.restaurar()

    def test_carpeta_de_otro_dueno_se_rechaza(self):
        with self.assertRaises(R.Rechazo):
            R.restaurar_como_usuario(self.tar, self.casa, self.uid + 1, salida=lambda t: None)

    def test_mundo_con_enlace_se_rechaza(self):
        import shutil
        shutil.rmtree(os.path.join(self.srv, "world"))
        try:
            os.symlink(self.casa, os.path.join(self.srv, "world"))
        except (OSError, NotImplementedError):
            self.skipTest("no se pueden crear enlaces aqui")
        with self.assertRaises(R.Rechazo):
            self.restaurar()

    def test_respaldo_con_rutas_peligrosas_se_rechaza(self):
        import io
        import tarfile
        for nombre in ("minecraft-server/world/../../x", "minecraft-server/world/../x"):
            with tarfile.open(self.tar, "w:gz") as t:
                i = tarfile.TarInfo(nombre)
                i.size = 1
                t.addfile(i, io.BytesIO(b"x"))
            with self.assertRaises(R.Rechazo, msg=nombre):
                self.restaurar()
        with tarfile.open(self.tar, "w:gz") as t:       # un enlace dentro del mundo
            i = tarfile.TarInfo("minecraft-server/world/malo")
            i.type = tarfile.SYMTYPE
            i.linkname = "/etc/passwd"
            t.addfile(i)
        with self.assertRaises(R.Rechazo):
            self.restaurar()
        self.assertEqual(self.leer("world", "level.dat"), "viejo")

    def test_respaldo_sin_mundo_valido(self):
        self.hacer_tar(self.tar, "world", {"otra-cosa": "x"})
        with self.assertRaises(R.Rechazo):
            self.restaurar()
        self.assertEqual(self.leer("world", "level.dat"), "viejo")

    def test_no_se_ejecuta_como_root_ni_con_argumentos_raros(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.assertEqual(R.main([R.MODO_USUARIO, self.tar]), 2)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.main([R.MODO_USUARIO]), 2)


# Cada llamada a SESION.root( de app/servidor.py (revisado a mano) y que debe pasar con el agente.
LLAMADAS_SERVIDOR = [
    # _mc(): start/restart llevan reset-failed antes; stop no
    ("sh -c 'systemctl reset-failed minecraft 2>/dev/null; systemctl start minecraft'", [["servicio", "start", "minecraft"]]),
    ("sh -c 'systemctl reset-failed minecraft 2>/dev/null; systemctl restart minecraft'", [["servicio", "restart", "minecraft"]]),
    ("sh -c 'systemctl stop minecraft'", [["servicio", "stop", "minecraft"]]),
    # registro (2 sitios)
    ("journalctl -u minecraft -n 150 --no-pager -o cat", [["registro", "minecraft", "150"]]),
    ("journalctl -u minecraft -n 120 --no-pager -o cat", [["registro", "minecraft", "120"]]),
    # _memoria
    ("python3 /home/walid/BlockHost/memoria.py poner 1024 2048", [["memoria", "poner", "1024", "2048"]]),
    ("python3 /home/walid/BlockHost/memoria.py deshacer", [["memoria", "deshacer"]]),
    # respaldo diario
    ("python3 /home/walid/BlockHost/respaldo_diario.py poner walid 21:30", [["respaldo", "poner", "21:30"]]),
    ("python3 /home/walid/BlockHost/respaldo_diario.py quitar", [["respaldo", "quitar"]]),
    # horarios
    ("python3 /home/walid/BlockHost/horarios_systemd.py poner walid", [["horarios", "poner"]]),
    ("python3 /home/walid/BlockHost/horarios_systemd.py poner walid minecraft-amigos", [["horarios", "poner", "minecraft-amigos"]]),
    ("python3 /home/walid/BlockHost/horarios_systemd.py quitar", [["horarios", "quitar"]]),
    # renovar la entrada del router
    ("python3 /home/walid/BlockHost/entrada_systemd.py poner walid", [["entrada", "poner"]]),
    ("python3 /home/walid/BlockHost/entrada_systemd.py quitar minecraft-amigos", [["entrada", "quitar", "minecraft-amigos"]]),
    # consola y celular
    ("python3 /home/walid/BlockHost/bedrock_puertos.py abrir 19132", [["bedrock", "abrir", "19132"]]),
    ("python3 /home/walid/BlockHost/bedrock_puertos.py cerrar 19133", [["bedrock", "cerrar", "19133"]]),
    # restaurar
    ("bash /home/walid/BlockHost/restaurar.sh /home/walid/respaldos/novamc-2026-01-02_0304.tar.gz",
     [["restaurar", "/home/walid/respaldos/novamc-2026-01-02_0304.tar.gz"]]),
    # energia
    ("systemd-run --on-active=3 /bin/systemctl reboot", [["energia", "reboot"]]),
    ("systemd-run --on-active=3 /bin/systemctl poweroff", [["energia", "poweroff"]]),
    # matar / prioridad (por cada pid)
    ("kill -15 123 456", [["matar", "123", "15"], ["matar", "456", "15"]]),
    ("kill -9 7", [["matar", "7", "9"]]),
    ("renice -n 5 -p 12 13", [["prioridad", "12", "5"], ["prioridad", "13", "5"]]),
    ("renice -n -5 -p 12", [["prioridad", "12", "-5"]]),
    # servicio
    ("systemctl stop playit", [["servicio", "stop", "playit"]]),
    ("sh -c 'systemctl reset-failed viaproxy 2>/dev/null; systemctl start viaproxy'", [["servicio", "start", "viaproxy"]]),
    ("systemctl disable --now playit", [["servicio", "disable", "playit"]]),
    ("sh -c 'systemctl reset-failed playit 2>/dev/null; systemctl enable --now playit'", [["servicio", "enable", "playit"]]),
]
# Lo que no se puede desde otra PC: instalar servidor, ARREGLOS de seguridad, chpasswd, ufw, sshd y el despertador.
NO_REMOTO = [
    "python3 /home/walid/BlockHost/despertador.py --instalar walid 15", "python3 /home/walid/BlockHost/despertador.py --desinstalar",
    "setsid sh -c 'python3 /home/walid/BlockHost/instalar_servidor.py walid x </dev/null >>y 2>&1 &'",
    "python3 /home/walid/BlockHost/instalar_servidor.py walid volver", "env BLOCKHOST_SERVIDOR=amigos python3 /home/walid/BlockHost/instalar_servidor.py walid java", "chpasswd", "ufw status", "sshd -T",
    "sh -c 'ufw allow from 192.168.1.0/24 to any port 22 proto tcp comment \"SSH LAN\" >/dev/null && (ufw delete allow 22/tcp >/dev/null 2>&1; true)'",
    "sh -c 'printf \"PermitRootLogin no\\n\" > /etc/ssh/sshd_config.d/10-novamc.conf && sshd -t && systemctl reload ssh'",
    "sh -c 'DEBIAN_FRONTEND=noninteractive apt-get install -y -qq unattended-upgrades'",
    "sh -c 'mkdir -p /etc/systemd/system/minecraft.service.d && systemctl daemon-reload'",
    "systemctl reload ssh", "sh -c 'systemctl stop minecraft; rm -rf /'", "kill -9", "bash /tmp/x.sh",
    "python3 /home/walid/BlockHost/memoria.py ver", "python3 /home/walid/BlockHost/otro.py", "systemd-run --on-active=3 /bin/systemctl halt",
    "sh -c 'unterminated", "", "systemctl stop minecraft; id",
]


class PruebaTraduccion(unittest.TestCase):
    def test_cada_llamada_de_servidor(self):
        for cmd, esperado in LLAMADAS_SERVIDOR:
            self.assertEqual(C.traducir(cmd), esperado, cmd)

    def test_lo_demas_no_se_puede(self):
        for cmd in NO_REMOTO:
            self.assertIsNone(C.traducir(cmd), cmd)

    def test_aviso_en_espanol(self):
        self.assertEqual(C.NO_REMOTO, "Esto no se puede hacer desde otra PC. Hazlo en la PC del servidor.")

    def test_comando_sudo_exacto(self):
        self.assertEqual(C.comando_sudo(["servicio", "stop", "minecraft"]),
                         "sudo -n /usr/bin/python3 -I /usr/local/lib/blockhost/raiz_agente.py servicio stop minecraft")

    def test_la_app_no_tiene_llamadas_sin_cubrir(self):
        """Si alguien agrega un SESION.root( nuevo en app/, esta cuenta cambia y hay que decidir si el agente lo permite."""
        n = 0
        for ruta in glob.glob(os.path.join(os.path.dirname(MINIPC), "app", "*.py")):
            with open(ruta, encoding="utf-8") as f:
                n += f.read().count("SESION.root(")
        self.assertEqual(n, 23)           # las dos de borrar un servidor (varios.py) piden la contrasena; reparar Java (crear.py) esta en NO_REMOTO


if __name__ == "__main__":
    unittest.main()
