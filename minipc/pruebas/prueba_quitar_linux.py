"""Lo que root quita al desinstalar, en un Linux de mentira (una carpeta que hace de raiz y un systemctl que solo anota)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import quitar_linux as Q  # noqa: E402

NUESTRO = "[Unit]\nDescription=Servidor de Minecraft Paper 1.21.1 (BlockDeck)\n"


class QuitarLinux(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz, self.hogar = os.path.join(t.name, "raiz"), os.path.join(t.name, "casa")
        self.ordenes, self.sigue = [], set()
        for ruta, texto in (("/etc/systemd/system/minecraft.service", NUESTRO), ("/etc/systemd/system/minecraft-amigos.service", NUESTRO),
                            ("/etc/systemd/system/minecraft.service.d/blockhost-rcon.conf", ""), ("/etc/systemd/system/minecraft.service.d/blockhost-despertador.conf", ""),
                            ("/etc/systemd/system/minecraft.service.d/de-la-persona.conf", ""), ("/etc/systemd/system/blockhost-despertador.service", ""),
                            ("/etc/systemd/system/blockhost-despertador-amigos.service", ""), ("/etc/systemd/system/blockhost-horarios-amigos.timer", ""),
                            ("/etc/systemd/system/blockhost-horarios-amigos.service", ""),
                            ("/etc/systemd/system/blockhost-entrada.timer", ""), ("/etc/systemd/system/blockhost-entrada.service", ""),
                            ("/etc/systemd/system/novamc-respaldo.timer", ""), ("/etc/systemd/system/novamc-respaldo.service", ""),
                            ("/etc/systemd/system/novamc-respaldo-amigos.timer", ""), ("/etc/systemd/system/blockhost-agente.service", ""),
                            ("/etc/systemd/system/ssh.service", ""), ("/etc/sudoers.d/blockhost-agente", ""), ("/usr/local/lib/blockhost/raiz_agente.py", ""),
                            ("/usr/local/lib/blockhost/despertador.py", ""), ("/opt/novamc-java-21/bin/java", "")):
            self.poner(self.raiz + ruta, texto)
        self.poner(os.path.join(self.hogar, "BlockHost", "servidores.json"), json.dumps({"servidores": [{"id": "principal"}, {"id": "amigos"}]}))
        self.poner(os.path.join(self.hogar, "minecraft-server", "server.properties"), "rcon.port=25577\n")

    @staticmethod
    def poner(ruta, texto):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)

    def correr(self, *orden, **_):
        self.ordenes.append(" ".join(orden))
        if orden[1:2] == ("is-active",):
            return (0, "active") if orden[2] in self.sigue else (3, "inactive")
        if orden == ("ufw", "status"):
            return 0, "Status: active\n\n25565/tcp   ALLOW   Anywhere   # BlockHost\n25566/tcp   ALLOW   Anywhere"
        return 0, ""

    def hay(self):
        return sorted(os.path.relpath(os.path.join(c, a), self.raiz).replace(os.sep, "/") for c, _, aa in os.walk(self.raiz) for a in aa)

    def test_conservando_se_apaga_y_nada_se_prende_solo(self):
        self.assertTrue(Q.quitar(self.hogar, False, self.raiz, self.correr))
        for servicio in ("minecraft", "minecraft-amigos", "novamc-respaldo.timer", "blockhost-despertador.service", "blockhost-despertador-amigos.service",
                         "blockhost-horarios-amigos.timer", "blockhost-entrada.timer"):
            self.assertIn(f"systemctl disable --now {servicio}", self.ordenes)
        self.assertTrue(any("blockhost-agente" in o for o in self.ordenes))
        self.assertLess(self.ordenes.index("systemctl stop blockhost-despertador.service"), self.ordenes.index("systemctl disable --now minecraft"))
        self.assertEqual(self.hay(), ["etc/systemd/system/minecraft-amigos.service", "etc/systemd/system/minecraft.service",
                                      "etc/systemd/system/minecraft.service.d/blockhost-rcon.conf", "etc/systemd/system/minecraft.service.d/de-la-persona.conf",
                                      "etc/systemd/system/ssh.service", "opt/novamc-java-21/bin/java"])

    def test_borrando_no_queda_nada_de_blockhost(self):
        self.assertTrue(Q.quitar(self.hogar, True, self.raiz, self.correr))
        self.assertEqual(self.hay(), ["etc/systemd/system/minecraft.service.d/de-la-persona.conf", "etc/systemd/system/ssh.service"])
        self.assertTrue(any("-D INPUT" in o and "25577" in o for o in self.ordenes))
        self.assertIn("ufw delete allow 25565/tcp", self.ordenes)          # el que abrio BlockDeck
        self.assertNotIn("ufw delete allow 25566/tcp", self.ordenes)       # el que abrio la persona

    def test_conservando_el_puerto_de_java_sigue_abierto(self):
        self.assertTrue(Q.quitar(self.hogar, False, self.raiz, self.correr))
        self.assertFalse(any("25565" in o for o in self.ordenes))

    def test_si_no_se_apaga_no_quita_nada_mas(self):
        antes, self.sigue = self.hay(), {"minecraft"}
        self.assertFalse(Q.quitar(self.hogar, True, self.raiz, self.correr))
        self.assertEqual(set(antes) - set(self.hay()), {"etc/systemd/system/minecraft-amigos.service"})

    def test_un_servicio_hecho_a_mano_no_es_nuestro(self):
        a_mano = self.raiz + "/etc/systemd/system/minecraft.service"
        self.poner(a_mano, "[Unit]\nDescription=Mi servidor\n")
        self.assertTrue(Q.quitar(self.hogar, False, self.raiz, self.correr))
        self.assertNotIn("systemctl disable --now minecraft", self.ordenes)
        self.assertTrue(Q.quitar(self.hogar, True, self.raiz, self.correr))
        self.assertIn("systemctl disable --now minecraft", self.ordenes)          # va a borrar ese mundo: se apaga, pero el servicio se queda
        self.assertTrue(os.path.exists(a_mano))

    def test_root_no_deja_nada_en_la_carpeta_de_blockdeck(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(Q.AQUI, os.path.join(d, "minipc"), ignore=shutil.ignore_patterns("__pycache__", "pruebas"))
            r = subprocess.run([sys.executable, "-I", os.path.join(d, "minipc", "quitar_linux.py")], capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertFalse(os.path.exists(os.path.join(d, "minipc", "__pycache__")))

    def test_argumentos_raros(self):
        for args in ([], ["root"], ["ana; rm"], ["ana", "--otra"], ["ana", "--borrar", "x"]):
            self.assertEqual(Q.main(args), 2)


if __name__ == "__main__":
    unittest.main()
