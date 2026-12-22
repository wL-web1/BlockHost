"""perfil.py y servidores.py: cada servidor en su carpeta, nunca borrar la de otro, y guardar sin pisarse.

    python -B -m unittest minipc/pruebas/prueba_perfil.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import horarios  # noqa: E402
import perfil  # noqa: E402
import router  # noqa: E402
import servidores  # noqa: E402


class ConHogar(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.hogar = t.name
        p = mock.patch.dict(os.environ, {"HOME": t.name, "USERPROFILE": t.name})
        p.start()
        self.addCleanup(p.stop)
        for v in (perfil.VARIABLE, "NOVAMC_DIR"):
            os.environ.pop(v, None)
        self.principal = os.path.join(self.hogar, "minecraft-server")
        os.makedirs(self.principal)
        with open(os.path.join(self.principal, "server.properties"), "w") as f:
            f.write("motd=mio\n")

    def fichas(self, *fichas):
        os.makedirs(perfil.comun(), exist_ok=True)
        with open(perfil.registro(), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "servidores": [{"id": "principal"}, *fichas]}, f)


class PruebaCarpetaPropia(ConHogar):
    def test_novamc_dir_es_solo_del_primero(self):
        self.fichas({"id": "amigos"})
        os.environ["NOVAMC_DIR"] = os.path.join(self.hogar, "otra")
        self.assertEqual(perfil.actual().carpeta, os.path.join(self.hogar, "otra"))
        self.assertEqual(perfil.actual(ident="amigos").carpeta, os.path.join(perfil.casa_normal("amigos"), "minecraft-server"))

    def test_quitar_el_segundo_con_novamc_dir_no_toca_la_del_primero(self):
        self.fichas({"id": "amigos"})
        os.environ["NOVAMC_DIR"] = self.principal
        with mock.patch.object(servidores, "_respaldar"), mock.patch.object(servidores, "_soltar_windows"), \
                mock.patch.object(servidores, "_prendidos", lambda p: set()):
            servidores.quitar("amigos")
        self.assertTrue(os.path.isfile(os.path.join(self.principal, "server.properties")))

    def test_uno_que_apunta_a_la_casa_del_primero_no_se_borra(self):
        self.fichas({"id": "raro", "casa": self.hogar})          # servidores.json escrito a mano
        with mock.patch.object(servidores, "_respaldar"), mock.patch.object(servidores, "_soltar_windows"), \
                mock.patch.object(servidores, "_prendidos", lambda p: set()), \
                self.assertRaisesRegex(servidores.NoSePuede, "carpeta de otro"):
            servidores.quitar("raro")
        self.assertTrue(os.path.isfile(os.path.join(self.principal, "server.properties")))
        self.assertEqual([p.id for p in perfil.todos()], ["principal", "raro"])


class PruebaGuardar(ConHogar):
    def test_cada_uno_con_su_temporal(self):
        """Dos que guardan a la vez no comparten "archivo.tmp": aqui el de otro esta ocupado y aun asi se guarda."""
        carpeta = os.path.join(self.hogar, "datos")
        casos = (("servidores", perfil.registro(), lambda: servidores._guardar([{"id": "principal"}])),
                 ("router", os.path.join(carpeta, "router.json"), lambda: router._guardar({"abierto": False})),
                 ("horarios", os.path.join(carpeta, "horarios.json"), lambda: horarios._escribir(os.path.join(carpeta, "horarios.json"), {"a": 1})))
        for nombre, ruta, guardar in casos:
            with self.subTest(nombre), mock.patch.object(router, "GUARDADO", os.path.join(carpeta, "router.json")):
                os.makedirs(ruta + ".tmp")
                guardar()
                with open(ruta, encoding="utf-8") as f:
                    self.assertTrue(json.load(f))
                self.assertEqual([n for n in os.listdir(os.path.dirname(ruta)) if n.endswith(".tmp")], [os.path.basename(ruta) + ".tmp"])
                os.rmdir(ruta + ".tmp")

    def test_si_falla_no_deja_el_temporal(self):
        with self.assertRaises(TypeError):
            perfil.escribir_json(os.path.join(self.hogar, "x.json"), {"no": object()})
        self.assertEqual([n for n in os.listdir(self.hogar) if n.startswith("x.json")], [])


if __name__ == "__main__":
    unittest.main()
