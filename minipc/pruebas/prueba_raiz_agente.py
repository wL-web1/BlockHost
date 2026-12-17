"""Pruebas de minipc/raiz_agente.py (ayudante de root) y de app/raiz_cliente.py (traduccion de comandos).

    cd minipc && python -m unittest pruebas.prueba_raiz_agente -v
"""
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
MINIPC = os.path.dirname(AQUI)
sys.path.insert(0, MINIPC)
sys.path.insert(0, os.path.join(os.path.dirname(MINIPC), "app"))
import raiz_agente as R  # noqa: E402
import raiz_cliente as C  # noqa: E402

ENV = {"SUDO_USER": "walid"}


def uid_user(pid):
    return {1: 0, 500: 1000, 600: 0}.get(pid)


def construir(*argv, env=ENV):
    return R.construir(list(argv), env, uid_user)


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
        self.assertEqual(construir("servicio", "start", "blockhost-despertador")[-1][1][-1], "blockhost-despertador")

    def test_rechaza_lo_que_no_es_suyo(self):
        malos = [
            (), ("nada",), ("servicio", "stop", "sshd"), ("servicio", "mask", "minecraft"), ("servicio", "stop", "minecraft;id"),
            ("servicio", "stop", "../minecraft"), ("servicio", "stop"), ("servicio", "stop", "minecraft", "extra"),
            ("registro", "ssh", "10"), ("registro", "minecraft", "0"), ("registro", "minecraft", "2001"), ("registro", "minecraft", "-5"),
            ("matar", "1", "9"), ("matar", "600", "9"), ("matar", "999", "9"), ("matar", "500", "2"), ("matar", "500", "9", "x"),
            ("matar", "-1", "9"), ("matar", "5 00", "9"), ("prioridad", "1", "5"), ("prioridad", "500", "-11"), ("prioridad", "500", "20"),
            ("prioridad", "500", "abc"), ("energia", "kexec"), ("energia", "reboot", "now"),
            ("memoria", "poner", "512"), ("memoria", "poner", "a", "b"), ("memoria", "ver"), ("memoria", "poner", "1;x", "2"),
            ("despertador", "instalar", "otro", "10"), ("despertador", "instalar", "walid", "4"), ("despertador", "instalar", "walid", "241"),
            ("despertador", "instalar", "walid", "10", "x"), ("despertador", "--demonio", "walid"),
            ("restaurar", "/home/walid/respaldos/../../etc/passwd"), ("restaurar", "/home/otro/respaldos/novamc-2026-01-02_0304.tar.gz"),
            ("restaurar", "/home/walid/respaldos/novamc-2026-01-02_0304.tar.gz.sh"), ("restaurar", "/tmp/x"),
            ("restaurar", "/home/walid/respaldos/novamc-2026-01-02_0304.tar.gz", "x"),
        ]
        for m in malos:
            with self.assertRaises(R.Rechazo, msg=str(m)):
                construir(*m)

    def test_sin_sudo_user_no_hay_usuario(self):
        with self.assertRaises(R.Rechazo):
            construir("despertador", "instalar", "walid", "10", env={})
        with self.assertRaises(R.Rechazo):
            construir("restaurar", "/home/walid/respaldos/novamc-2026-01-02_0304.tar.gz", env={"SUDO_USER": "Bad;user"})

    def test_ordenes_validas(self):
        self.assertEqual(construir("registro", "minecraft", "150"),
                         [("run", ["/usr/bin/journalctl", "-u", "minecraft", "-n", "150", "--no-pager", "-o", "cat"], False)])
        self.assertEqual(construir("matar", "500", "15"), [("kill", 500, 15)])
        self.assertEqual(construir("prioridad", "500", "-5"), [("run", ["/usr/bin/renice", "-n", "-5", "-p", "500"], False)])
        self.assertEqual(construir("energia", "reboot"),
                         [("run", ["/usr/bin/systemd-run", "--on-active=3", "/usr/bin/systemctl", "reboot"], False)])
        self.assertEqual(construir("memoria", "poner", "1024", "2048")[0][1],
                         ["/usr/bin/python3", "/usr/local/lib/blockhost/memoria.py", "poner", "1024", "2048"])
        self.assertEqual(construir("memoria", "deshacer")[0][1][-1], "deshacer")
        self.assertEqual(construir("despertador", "instalar", "walid", "10")[0][1],
                         ["/usr/bin/python3", "/usr/local/lib/blockhost/despertador.py", "--instalar", "walid", "10"])
        self.assertEqual(construir("despertador", "desinstalar")[0][1][-1], "--desinstalar")
        ruta = "/home/walid/respaldos/novamc-2026-01-02_0304.tar.gz"
        self.assertEqual(construir("restaurar", ruta)[0][1],
                         ["/usr/bin/bash", "/usr/local/lib/blockhost/restaurar.sh", ruta])

    def test_nunca_hay_shell(self):
        for paso in construir("servicio", "restart", "minecraft") + construir("restaurar", "/home/walid/respaldos/novamc-2026-01-02_0304.tar.gz"):
            self.assertIsInstance(paso[1], list)
            self.assertNotIn(paso[1][0].rsplit("/", 1)[-1], ("sh", "dash"))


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
    # despertador
    ("python3 /home/walid/BlockHost/despertador.py --instalar walid 15", [["despertador", "instalar", "walid", "15"]]),
    ("python3 /home/walid/BlockHost/despertador.py --desinstalar", [["despertador", "desinstalar"]]),
]
# Lo que no se puede desde otra PC: instalar servidor, ARREGLOS de seguridad, chpasswd, ufw, sshd.
NO_REMOTO = [
    "setsid sh -c 'python3 /home/walid/BlockHost/instalar_servidor.py walid x </dev/null >>y 2>&1 &'",
    "chpasswd", "ufw status", "sshd -T",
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
                         "sudo -n /usr/bin/python3 /usr/local/lib/blockhost/raiz_agente.py servicio stop minecraft")

    def test_servidor_py_no_tiene_llamadas_sin_cubrir(self):
        """Si alguien agrega un SESION.root( nuevo en servidor.py, esta cuenta cambia y hay que decidir si el agente lo permite."""
        ruta = os.path.join(os.path.dirname(MINIPC), "app", "servidor.py")
        with open(ruta, encoding="utf-8") as f:
            n = f.read().count("SESION.root(")
        self.assertEqual(n, 15)


if __name__ == "__main__":
    unittest.main()
