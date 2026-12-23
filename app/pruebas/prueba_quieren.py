# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Alguien que no esta en la lista blanca quiere entrar: el aviso sale en cualquier pantalla y un toque lo deja entrar."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import menu  # noqa: E402

TARJETA = "#bannerQuieren"
DEJAR, NO = f"{TARJETA} .btn:has-text('Dejar entrar')", f"{TARJETA} .btn:has-text('Ahora no')"
MIRAR = "PAGINAS.inicio.cargar()"


class PruebaQuieren(pi.ConNavegador):
    def mirar(self, g):
        g.p.evaluate(MIRAR)
        g.quieta()

    def nombres(self, g):
        return g.p.locator(f"{TARJETA} b[data-no-tr]").all_inner_texts()

    def test_un_toque_lo_deja_entrar_desde_cualquier_pantalla(self):
        for permiso in ("dueno", "ayudante"):
            with self.subTest(permiso=permiso), Panel(modo="agente", permiso=permiso) as p, self.navegador.abrir(p) as g:
                pi.andar(g, (menu("deshacer"),))
                self.assertEqual(g.p.locator(TARJETA).count(), 0)
                p.quieren = ["Leo_22"]
                self.mirar(g)
                self.assertEqual(self.nombres(g), ["Leo_22"])
                g.p.locator(DEJAR).click()
                g.quieta()
                self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "whitelist", "op": "add", "nombre": "Leo_22"}])
                self.assertEqual(g.p.locator(TARJETA).count(), 0)
                self.assertEqual(g.problemas(), [])

    def test_ahora_no_lo_quita_y_no_insiste(self):
        with Panel(quieren=["Leo_22"]) as p, self.navegador.abrir(p) as g:
            g.p.locator(NO).click()
            self.mirar(g)
            self.assertEqual((g.p.locator(TARJETA).count(), p.enviadas("/api/accion")), (0, []))
            p.quieren = ["Leo_22", "Otra_Persona"]
            self.mirar(g)
            self.assertEqual(self.nombres(g), ["Otra_Persona"])
            self.assertEqual(g.problemas(), [])

    def test_cien_nombres_no_llenan_la_pantalla(self):
        with Panel(quieren=[f"Bot_{i}" for i in range(100)]) as p, self.navegador.abrir(p) as g:
            self.assertEqual(len(self.nombres(g)), 3)
            self.assertIn("97", g.p.locator(TARJETA).inner_text())
            g.p.locator(f"{TARJETA} .btn:has-text('Ahora no a todos')").click()
            p.quieren = ["Bot_nuevo"]
            self.mirar(g)
            self.assertEqual(g.p.locator(TARJETA).count(), 0)
            self.assertEqual(g.problemas(), [])

    def test_quien_solo_mira_no_lo_ve_y_un_nombre_raro_tampoco_sale(self):
        with Panel(modo="agente", permiso="mirar", quieren=["Leo_22"]) as p, self.navegador.abrir(p) as g:
            self.assertEqual(g.p.locator(TARJETA).count(), 0)
        with Panel(quieren=["<b>hola</b>", "a b"]) as p, self.navegador.abrir(p) as g:
            self.assertEqual(g.p.locator(TARJETA).count(), 0)

    def test_al_salir_del_servidor_no_se_queda_en_la_entrada(self):
        with Panel(quieren=["Leo_22"]) as p, self.navegador.abrir(p) as g:
            g.p.locator(TARJETA).wait_for()
            g.p.evaluate("cerrarSesion()")
            g.quieta()
            self.assertFalse(g.p.locator(TARJETA).is_visible())


if __name__ == "__main__":
    unittest.main()
