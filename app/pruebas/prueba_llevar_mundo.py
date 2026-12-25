# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Guardar un mundo en esta PC: sale entero en un .zip que Minecraft y "Traer mundo" entienden, sin tocar el original ni dejar restos."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
for carpeta in (os.path.join(AQUI, "falso"), AQUI, os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "minipc")):
    sys.path.insert(0, carpeta)
from falso.panel import Panel  # noqa: E402
from pruebas.falso.casa import Casa  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_traer import nivel  # noqa: E402

MUNDO = {"level.dat": nivel(), "region/r.0.0.mca": b"tierra" * 5000, "playerdata/a.dat": b"ana", "session.lock": b"x", "novamc-lista-blanca.json": b"[]"}


class Llevar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.casa = Casa()
        cls.addClassCleanup(cls.casa.borrar)

    def setUp(self):
        self.casa.entrar(self)
        self.S, self.L = self.casa.S, self.casa.modulos["llevar_mundo"]
        self.descargas = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.descargas, True)
        p = mock.patch.object(self.L, "carpeta_descargas", return_value=self.descargas)
        p.start()
        self.addCleanup(p.stop)
        for n in ("aldea", "aldea_nether", "aldea_the_end", "vuelta"):
            shutil.rmtree(self.casa.ruta(n), True)
        self.poner("aldea", MUNDO)

    def poner(self, mundo, archivos):
        for r, datos in archivos.items():
            ruta = self.casa.ruta(mundo, *r.split("/"))
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "wb") as f:
                f.write(datos)

    def guardar(self, nombre="aldea"):
        return self.S.accion({"tipo": "mundo_a_esta_pc", "nombre": nombre})

    def dentro(self, archivo="aldea.zip"):
        with zipfile.ZipFile(os.path.join(self.descargas, archivo)) as z:
            self.assertIsNone(z.testzip())
            return {n: z.read(n) for n in z.namelist()}

    def sin_restos(self):
        self.assertFalse(os.path.exists(self.L.SESION._ruta(self.L.SESION.en_casa("BlockHost", "mundo-para-llevar.zip"))))
        self.assertEqual([n for n in os.listdir(self.descargas) if n.endswith(".parcial")], [])

    def test_sale_entero_y_sin_la_lista_blanca(self):
        codigo, msg = self.guardar()
        self.assertEqual(codigo, 0)
        self.assertIn("aldea.zip", msg)
        self.assertEqual(self.dentro(), {f"aldea/{r}": MUNDO[r] for r in ("level.dat", "region/r.0.0.mca", "playerdata/a.dat")})
        self.assertTrue(os.path.exists(self.casa.ruta("aldea", "session.lock")))
        self.sin_restos()

    def test_no_pisa_el_que_ya_estaba(self):
        self.guardar()
        self.guardar()
        self.assertEqual(sorted(os.listdir(self.descargas)), ["aldea (2).zip", "aldea.zip"])

    def test_el_nether_de_paper_va_dentro_del_mundo(self):
        self.poner("aldea_nether", {"level.dat": b"x", "DIM-1/region/r.0.0.mca": b"fuego"})
        self.poner("aldea_the_end", {"level.dat": b"x", "DIM1/region/r.0.0.mca": b"fin"})
        self.guardar()
        d = self.dentro()
        self.assertEqual((d["aldea/DIM-1/region/r.0.0.mca"], d["aldea/DIM1/region/r.0.0.mca"]), (b"fuego", b"fin"))
        self.assertEqual({n.split("/")[0] for n in d}, {"aldea"})

    def test_se_puede_traer_de_vuelta(self):
        self.guardar()
        with open(os.path.join(self.descargas, "aldea.zip"), "rb") as f:
            datos = f.read()
        self.casa.modulos["traidos"].recibir(io.BytesIO(datos), len(datos))
        self.assertEqual(self.S.accion({"tipo": "mundo_traer", "nombre": "vuelta"})[0], 0)
        with open(self.casa.ruta("vuelta", "region", "r.0.0.mca"), "rb") as f:
            self.assertEqual(f.read(), MUNDO["region/r.0.0.mca"])

    def test_lo_que_no_se_puede(self):
        for nombre in ("../x", "", None, "a/b"):
            with self.subTest(nombre), self.assertRaises(ValueError):
                self.guardar(nombre)
        with self.assertRaisesRegex(RuntimeError, "no existe"):
            self.guardar("nadie")
        self.assertEqual(os.listdir(self.descargas), [])
        self.sin_restos()

    def test_si_la_copia_se_corta_no_queda_nada(self):
        with mock.patch.object(self.L.SESION._actual, "bajar", side_effect=RuntimeError("se corto")), self.assertRaises(RuntimeError):
            self.guardar()
        self.assertEqual(os.listdir(self.descargas), [])
        self.sin_restos()


class DesdeOtraPC(unittest.TestCase):
    """Con codigo, lo junta la otra PC y lo baja esta."""

    def setUp(self):
        import llevar_mundo
        self.L, self.pedidos = llevar_mundo, []
        self.descargas = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.descargas, True)

    def guardar(self, respuesta):
        def pedir(metodo, ruta, cuerpo, timeout, servidor=None):
            self.pedidos.append((ruta, json.loads(cuerpo), servidor))
            return respuesta

        def bajar(ruta, destino):
            with open(destino, "wb") as f:
                f.write(ruta.encode())
        sesion = mock.Mock(modo="agente", servidor="dos", pedir=pedir, bajar=bajar, en_casa=lambda *p: "/".join(p))
        with mock.patch.object(self.L, "SESION", sesion), mock.patch.object(self.L, "carpeta_descargas", return_value=self.descargas), mock.patch.object(self.L, "anotar"):
            return self.L.guardar({"nombre": "aldea"})

    def test_se_pide_se_baja_y_se_borra_alla(self):
        self.assertEqual(self.guardar((200, "", b'{"ok": true, "mensaje": "Listo."}'))[0], 0)
        self.assertEqual(self.pedidos, [("/api/accion", {"tipo": "mundo_empaquetar", "nombre": "aldea"}, "dos"), ("/api/accion", {"tipo": "mundo_empaquetar", "quitar": True}, "dos")])
        self.assertEqual(os.listdir(self.descargas), ["aldea.zip"])

    def test_si_la_otra_no_puede_dice_por_que(self):
        for respuesta, frase in (((500, "", b'{"error": "No hay espacio para la copia. Borra respaldos o mundos viejos."}'), "No hay espacio"), ((200, "", b"<html>"), "algo raro"), ((200, "", b"[]"), "algo raro")):
            with self.subTest(frase), self.assertRaisesRegex(RuntimeError, frase):
                self.guardar(respuesta)
        self.assertEqual(os.listdir(self.descargas), [])


class Pantalla(pi.ConNavegador):
    def test_desde_las_opciones_del_mundo(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, (pi.menu("mundo"), ".carta-mundo.activa .btn[aria-label^=Opciones]"))
            g.tocar("text=Guardar en esta PC")
            g.p.wait_for_function("() => !document.querySelector('.ocupado')")
            pedido, = p.enviadas("/api/accion")
            self.assertEqual(pedido["tipo"], "mundo_a_esta_pc")
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
