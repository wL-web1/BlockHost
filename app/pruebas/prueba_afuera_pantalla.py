# revisar: 240 s por prueba
# revisar: 1 por proceso
"""La tarjeta "¿Se puede entrar desde afuera?": pregunta una vez, guarda el si, se puede quitar y solo sale con una direccion de internet."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

CAJA, SI, CANCELAR = "#desdeAfuera", "#modal .botones .btn:last-child", "#modal .botones .btn:first-child"
COMPROBAR, QUITAR = f"{CAJA} .btn:has-text('Comprobar')", f"{CAJA} .btn:has-text('Quitar permiso')"


class PruebaAfueraPantalla(pi.ConNavegador):
    def test_sin_decir_que_si_no_se_pregunta_a_nadie(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.andar(g, (pi.INVITAR, COMPROBAR, CANCELAR))
            self.assertEqual((p.enviadas("/api/afuera")[1:], p.enviadas("/api/accion")), ([None] * (len(p.enviadas("/api/afuera")) - 1), []))
            pi.andar(g, (COMPROBAR, SI))
            self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "afuera_permiso", "si": True}])
            self.assertEqual([x for x in p.enviadas("/api/afuera") if x], [{"direccion": "los-primos.gl.joinmc.link", "puerto": "", "bedrock": False}])
            self.assertIn("Sí se puede entrar", g.p.locator(CAJA).inner_text())
            pi.andar(g, (COMPROBAR,))          # la segunda vez ya no pregunta
            self.assertEqual(len([x for x in p.enviadas("/api/afuera") if x]), 2)
            pi.andar(g, (QUITAR,))
            self.assertEqual(p.enviadas("/api/accion")[-1], {"tipo": "afuera_permiso", "si": False})
            self.assertEqual(g.p.locator(QUITAR).count(), 0)
            self.assertEqual(g.problemas(), [])

    def test_las_tres_respuestas_se_distinguen(self):
        for dice, titulo in (("no", "No se puede entrar desde afuera"), ("duda", "No se pudo comprobar")):
            with self.subTest(dice), Panel(afuera=dice) as p, self.navegador.abrir(p) as g:
                pi.andar(g, (pi.INVITAR, COMPROBAR, SI))
                self.assertIn(titulo, g.p.locator(CAJA).inner_text())

    def test_no_sale_sin_direccion_de_internet_ni_a_quien_no_es_dueno(self):
        for datos in ({"vacio": True}, {"modo": "agente", "permiso": "ayudante"}, {"modo": "agente", "permiso": "mirar"}):
            with self.subTest(datos), Panel(**datos) as p, self.navegador.abrir(p) as g:
                pi.andar(g, (pi.INVITAR,))
                self.assertFalse(g.p.locator(CAJA).is_visible())
                self.assertEqual(p.enviadas("/api/afuera"), [])


if __name__ == "__main__":
    unittest.main()
