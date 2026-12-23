# revisar: 240 s por prueba
# revisar: 1 por proceso
"""La franja de abajo: como va la PC, siempre a la vista. Y las tarjetas de Inicio que se ocultan y vuelven."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import BOTONES, menu  # noqa: E402

SECCIONES = ("inicio", "jugadores", "mundo", "contenido", "deshacer", "consola", "ayudantes", "ayuda", "ajustes")
FRANJA = "#franja"


class PruebaFranja(pi.ConNavegador):
    def texto(self, g):
        return g.p.locator(FRANJA).inner_text().replace("\n", " ")

    def test_esta_en_todas_las_secciones_con_los_tres_permisos_y_con_el_servidor_apagado(self):
        casos = [(p, s) for p in ("dueno", "ayudante", "mirar") for s in ("prendido", "apagado")]
        for permiso, servidor in casos:
            with self.subTest(permiso=permiso, servidor=servidor), Panel(modo="agente", permiso=permiso, servidor=servidor) as p, self.navegador.abrir(p) as g:
                for s in SECCIONES:
                    if not g.p.locator(menu(s)[1] if isinstance(menu(s), tuple) else menu(s)).is_visible():
                        continue
                    pi.andar(g, (menu(s),))
                    t = self.texto(g)
                    self.assertTrue(g.p.locator(FRANJA).is_visible(), s)
                    for dato in ("23%", "42%", "63%", "Último respaldo"):
                        self.assertIn(dato, t, (s, t))
                    self.assertEqual("/ 10" in t, servidor == "prendido", t)
                self.assertEqual(g.problemas(), [])

    def test_no_tapa_lo_ultimo_de_la_pantalla(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            caja, franja = g.p.locator(".contenido").bounding_box(), g.p.locator(FRANJA).bounding_box()
            self.assertLessEqual(caja["y"] + caja["height"], franja["y"] + 1)
            self.assertLessEqual(franja["height"], 40)

    def test_amarillo_y_rojo_cuando_se_llena(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            clases = g.p.evaluate("[79, 80, 89, 90].map(v => Franja.color(v))")
            self.assertEqual(clases, ["", "aviso", "aviso", "critico"])
            g.p.evaluate("ultimoEstado = { ...ultimoEstado, disco: { ...ultimoEstado.disco, usado_pct: 93 } }; Franja.pintar()")
            self.assertIn("93%", g.p.locator(FRANJA + " .critico").inner_text())
            self.assertIn("casi lleno", g.p.locator(FRANJA + " .critico").text_content())

    def test_sin_conexion_lo_dice_y_no_muestra_numeros_viejos(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            self.assertIn("23%", self.texto(g))
            g.esperados.add("/api/estado")
            p.fallar("/api/estado", 502, "sin conexion")
            g.p.evaluate("PAGINAS.inicio.cargar().catch(() => {})")
            g.p.locator(FRANJA + ".caido").wait_for()
            self.assertIn("no responde", self.texto(g))
            self.assertIn("Última lectura", self.texto(g))
            self.assertNotIn("%", self.texto(g))

    def test_una_lectura_de_hace_rato_ya_no_vale(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Franja.hora = Date.now() - FRANJA_VIEJO_MS - 1000; Franja.pintar()")
            self.assertNotIn("%", self.texto(g))

    def test_dice_en_cuanto_se_duerme_y_deja_seguir_despierto(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.assertNotIn("Se duerme", self.texto(g))
            p.dormir.update(activo=True, faltan_s=350)
            g.p.evaluate("PAGINAS.inicio.despHora = 0; PAGINAS.inicio.cargar()")
            g.p.locator(FRANJA, has_text="Se duerme en 6 min").wait_for()
            g.tocar(FRANJA + " .btn")
            g.p.locator(FRANJA + " .btn").wait_for(state="detached")
            self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "seguir_despierto"}])
            self.assertEqual(g.problemas(), [])

    def test_quien_solo_mira_ve_la_cuenta_pero_no_el_boton(self):
        with Panel(modo="agente", permiso="mirar") as p, self.navegador.abrir(p) as g:
            p.dormir.update(activo=True, faltan_s=100)
            g.p.evaluate("PAGINAS.inicio.despHora = 0; PAGINAS.inicio.cargar()")
            g.p.locator(FRANJA, has_text="Se duerme en 2 min").wait_for()
            self.assertEqual(g.p.locator(FRANJA + " .btn:visible").count(), 0)


class PruebaTarjetas(pi.ConNavegador):
    def test_todas_se_ocultan_y_vuelven_y_las_nuevas_vienen_guardadas(self):
        with Panel(botones=BOTONES) as p, self.navegador.abrir(p) as g:
            ver = "[aria-label='Mostrar en Inicio: {}']"
            self.assertEqual(g.p.locator("#pag-inicio .como-va .stat:visible").count(), 4)
            self.assertEqual(g.p.evaluate("Tarjetas.leer().ocultas"), ["mundo", "ayudantes"])   # las nuevas, hasta que las pongas
            g.p.evaluate("irA('ajustes/tarjetas')")
            self.assertFalse(g.p.locator(ver.format("Ayudantes conectados")).is_visible())     # esta PC no da codigos: no se ofrece
            for nombre in ("Cómo va la PC", "Cómo entrar", "Jugando ahora", "Tus botones"):
                g.tocar(ver.format(nombre))
            self.assertEqual(g.p.evaluate("Tarjetas.leer().ocultas"), ["pc", "entrar", "jugando", "botones", "mundo", "ayudantes"])
            g.p.evaluate("irA('inicio')")
            with g.p.expect_navigation():
                g.p.reload()
            g.p.locator(".hero").wait_for()
            self.assertEqual(g.p.locator(".lista-dirs:visible, #pag-inicio .como-va:visible").count(), 0)          # siguen ocultas
            g.p.evaluate("irA('ajustes/tarjetas')")
            for nombre in ("Cómo va la PC", "Cómo entrar", "Jugando ahora", "Mundo"):
                g.tocar(ver.format(nombre))
            g.p.evaluate("irA('inicio')")
            self.assertTrue(g.p.locator(".lista-dirs").is_visible())
            self.assertEqual(g.p.locator("#pag-inicio .como-va .stat:visible").count(), 4)
            g.p.evaluate("TarjetasNuevas.leidas = {}; TarjetasNuevas.cargar()")
            g.p.locator(".inicio-tarjetas .tarjeta:has(h2:text-is('Mundo')) .dato-grande").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_lo_guardado_roto_queda_como_venia(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("localStorage.setItem('inicioTarjetas', '{roto'); Tarjetas.acomodar()")
            self.assertEqual(g.p.locator("#pag-inicio .como-va .stat:visible").count(), 4)
            g.p.evaluate("Tarjetas.guardar({ orden: ['nada', 7], ocultas: 'x', anchos: { pc: 'gigante' } })")
            self.assertEqual(g.p.evaluate("Tarjetas.leer()"), g.p.evaluate("Tarjetas.leer({})"))


if __name__ == "__main__":
    unittest.main()
