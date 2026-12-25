# revisar: 240 s por prueba
# revisar: 1 por proceso
"""1.7.0, fase 2b: cada pieza se agrega, se quita, se mueve, cambia de tamaño y pasa de zona; el menu va a la izquierda, arriba o abajo.
Se elija lo que se elija: nada se corta, no quedan huecos, y los avisos y lo fijo no se pierden."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.navegador import TAMANO  # noqa: E402
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_apariencia import CORTADOS, MINIMA  # noqa: E402
from prueba_personalizar import FIJO, FRANJA_CORTA, HUECOS_INICIO, TITULO_CORTADO  # noqa: E402

FRANJA, BARRA = "#franja", ".barra-sup"
NORMAL = {"inicio": [["entrar", 4], ["gente", 1], ["ram", 1], ["ritmo", 1], ["respaldar", 2], ["ir-consola", 2], ["botones", 4], ["pasos", 4]],
          "arriba": ["buscar", "conexion", "hora", "estado", "prender"], "abajo": []}
VISTAS = "() => [...document.querySelector('.inicio-tarjetas').children].filter(c => c.checkVisibility()).map(c => c.dataset.pieza.split('/')[1])"
ARRIBA = "() => [...document.querySelectorAll('.barra-sup [data-pieza]')].filter(c => c.checkVisibility()).map(c => c.dataset.pieza.split('/')[1])"


def fila(zona, pieza):
    return f"[data-zona={zona}] [data-id={pieza}]"


def arrastrar(g, de, a):
    """Como una persona: las dos filas a la vista (debajo de las pestañas fijas) antes de tomar, y sin desplazar a medio camino."""
    g.p.evaluate("""([a, b]) => { const caja = document.querySelector('.contenido'), libre = document.querySelector('.barra-gustos').getBoundingClientRect().height + document.querySelector('.barra-sup').getBoundingClientRect().bottom + 10;
      const arriba = Math.min(...[a, b].map(s => document.querySelector(s).getBoundingClientRect().top)); caja.scrollTop += arriba - libre; }""", [de, a])
    (x, y), (x2, y2) = (g.p.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }", s) for s in (de, a))
    g.p.mouse.move(x, y)
    g.p.mouse.down()
    g.p.mouse.move(x2, y2, steps=10)
    g.p.mouse.up()


class ConPiezas(pi.ConNavegador):
    def poner(self, g, **zonas):
        g.p.evaluate("d => { for (const [z, l] of Object.entries(d)) Piezas.poner(z, l); }", zonas)
        g.quieta()

    def abrir(self, g, lugar):
        g.p.evaluate("r => irA('ajustes/' + r)", lugar)
        g.quieta()


class PruebaGuardado(ConPiezas):
    def test_de_fabrica_y_solo_se_guarda_lo_que_cambia(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.assertEqual(g.p.evaluate("Piezas.leer()"), NORMAL)
            self.assertIsNone(g.p.evaluate("localStorage.getItem('piezas')"))
            self.poner(g, abajo=["ram"])
            self.assertEqual(g.p.evaluate("JSON.parse(localStorage.getItem('piezas'))"), {"abajo": ["ram"]})
            self.poner(g, abajo=NORMAL["abajo"])
            self.assertIsNone(g.p.evaluate("localStorage.getItem('piezas')"))

    def test_lo_guardado_raro_no_rompe_nada(self):
        casos = [("{", NORMAL), ("7", NORMAL), ("null", NORMAL), ('{"inicio": 4, "abajo": "x"}', NORMAL), ('{"inicio": [["virus", 1], 7]}', NORMAL),
                 ('{"inicio": [["cpu", 9], ["cpu", 1], ["virus", 1], ["buscar", 1]]}', {**NORMAL, "inicio": [["cpu", 1]]}),
                 ('{"inicio": [], "arriba": [], "abajo": []}', {"inicio": [], "arriba": [], "abajo": []})]
        with Panel() as p, self.navegador.abrir(p) as g:
            for texto, queda in casos:
                with self.subTest(texto):
                    self.assertEqual(g.p.evaluate("t => { localStorage.setItem('piezas', t); Piezas.aplicar(); return Piezas.leer(); }", texto), queda)
            self.assertEqual(g.problemas(), [])

    def test_lo_que_ya_tenias_elegido_sigue_igual(self):
        """Quien viene de la 1.6 no pierde nada: el orden, lo escondido y los anchos pasan a piezas, una sola vez."""
        antes = {"inicioTarjetas": '{"orden": ["mundo", "pc", "entrar"], "ocultas": ["jugando", "botones"], "anchos": {"entrar": "entera", "pc": "media"}}',
                 "gustos": '{"fondo": "liso", "barraOcultas": ["hora"], "franjaOrden": ["respaldo", "disco"], "franjaOcultas": ["memoria", "estado"], "menuOcultas": ["consola"]}'}
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("d => { for (const [k, v] of Object.entries(d)) localStorage.setItem(k, v); }", antes)
            with g.p.expect_navigation():
                g.p.reload()
            g.p.locator(".hero").wait_for()
            self.assertEqual(g.p.evaluate("Piezas.leer()"), {
                "inicio": [["mundo", 2], ["cpu", 1], ["ram", 1], ["temp", 1], ["disco", 1], ["entrar", 4], ["respaldo", 4], ["pasos", 4]],
                "arriba": ["buscar", "conexion", "estado", "prender"], "abajo": ["hace", "disco", "gente", "cpu"]})
            self.assertEqual(g.p.evaluate("[localStorage.getItem('inicioTarjetas'), JSON.parse(localStorage.getItem('gustos'))]"), [None, {"fondo": "liso", "menuOcultas": ["consola"]}])
            self.assertEqual(g.problemas(), [])


class PruebaEditor(ConPiezas):
    def test_agregar_cambiar_tamano_mover_y_quitar_en_inicio(self):
        with Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p) as g:
            pi.como_antes(g)
            self.abrir(g, "tarjetas")
            g.tocar("[data-cat=tarjetas] .btn:has-text('Agregar')")
            self.assertTrue(g.p.locator("#modal [data-pieza-nueva=cpu]").is_disabled())
            g.tocar("#modal [data-pieza-nueva=ir-consola]")
            self.assertTrue(g.p.locator("#modal [data-pieza-nueva=ir-consola]").is_disabled())
            g.tocar("#modal .botones .btn")
            self.assertEqual(g.p.evaluate("Piezas.leer().inicio.at(-1)"), ["ir-consola", 1])
            g.tocar(fila("inicio", "ir-consola") + " .nombre")
            self.assertEqual(g.p.locator(fila("inicio", "ir-consola") + " .nombre").get_attribute("aria-expanded"), "true")
            g.tocar(fila("inicio", "ir-consola") + " [data-valor='2']")
            self.assertEqual(g.p.evaluate("Piezas.leer().inicio.at(-1)"), ["ir-consola", 2])
            g.tocar(fila("inicio", "ir-consola") + " .arriba")
            self.assertEqual(g.p.evaluate("document.activeElement.closest('li').dataset.id"), "ir-consola")
            self.assertEqual(g.p.evaluate("Piezas.leer().inicio.map(x => x[0]).slice(-3)"), ["ir-consola", "botones", "pasos"])
            self.assertEqual(g.problemas(), [])
            g.tocar(fila("inicio", "jugando") + " .nombre")
            g.tocar(fila("inicio", "jugando") + " .btn:has-text('Quitar')")
            self.assertEqual(g.p.locator(fila("inicio", "jugando")).count(), 0)
            self.assertNotEqual(g.p.evaluate("document.activeElement.tagName"), "BODY")          # el foco no se pierde
            g.tocar("#avisos .btn:has-text('Deshacer')")
            self.assertEqual(g.p.evaluate("Piezas.leer().inicio[5]"), ["jugando", 2])          # donde estaba
            g.p.evaluate("irA('inicio')")
            g.tocar(".inicio-tarjetas [data-pieza='inicio/ir-consola']")
            self.assertEqual(g.p.evaluate("actual"), "consola")
            self.assertEqual(g.problemas(), [])

    def test_con_el_teclado_y_arrastrando(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.como_antes(g)
            self.abrir(g, "franja")
            ids = lambda z: g.p.evaluate("z => Piezas.ids(z)", z)
            asa = g.p.locator(fila("abajo", "ram") + " .asa")
            asa.focus()
            g.p.keyboard.press("ArrowUp")
            g.p.keyboard.press("ArrowUp")
            self.assertEqual(ids("abajo"), ["gente", "ram", "ritmo", "cpu", "disco", "hace"])
            self.assertEqual(g.p.evaluate("[document.activeElement.className.includes('asa'), document.activeElement.closest('li').dataset.id]"), [True, "ram"])
            for _ in range(9):
                g.p.keyboard.press("ArrowDown")
            self.assertEqual(ids("abajo")[-1], "ram")
            arrastrar(g, fila("abajo", "ram"), fila("abajo", "gente"))
            self.assertEqual(ids("abajo"), ["ram", "gente", "ritmo", "cpu", "disco", "hace"])
            # de una lista a otra, si ahi cabe; si no, se queda
            arrastrar(g, fila("abajo", "hace"), fila("arriba", "hora"))
            self.assertEqual((ids("abajo"), ids("arriba")), (["ram", "gente", "ritmo", "cpu", "disco"], ["buscar", "conexion", "hace", "hora", "estado", "prender"]))
            arrastrar(g, fila("arriba", "buscar"), fila("abajo", "ram"))
            self.assertEqual(ids("arriba")[0], "buscar")
            arrastrar(g, fila("menu", "consola"), fila("menu", "jugadores"))
            self.assertEqual(g.p.evaluate("Gustos.menuOrden()[0]"), "consola")
            self.assertEqual(g.problemas(), [])

    def test_pasar_de_una_barra_a_otra(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            pi.como_antes(g)
            self.abrir(g, "barra")
            g.tocar(fila("abajo", "gente") + " .nombre")
            g.tocar(fila("abajo", "gente") + " [data-pasar=arriba]")
            self.assertNotIn("gente", g.p.evaluate("Piezas.ids('abajo')"))
            self.assertEqual(g.p.evaluate("Piezas.ids('arriba').at(-1)"), "gente")
            self.assertIn("3 / 10", g.p.locator(BARRA + " [data-pieza='arriba/gente']").inner_text())
            self.assertEqual(g.problemas(), [])

    def test_se_elige_tocando_el_dibujo(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "tarjetas")
            dibujo = g.p.frame_locator("[data-cat=tarjetas] iframe")
            dibujo.locator("[data-pieza='inicio/entrar']").click(force=True)
            g.quieta()
            self.assertEqual(g.p.locator(fila("inicio", "entrar") + " .nombre").get_attribute("aria-expanded"), "true")
            self.assertIn("elegida", dibujo.locator("[data-pieza='inicio/entrar']").get_attribute("class"))
            self.assertEqual(g.p.evaluate("actual"), "ajustes")
            self.assertEqual(g.problemas(), [])

    def test_volver_a_como_venia(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.poner(g, inicio=[], arriba=[], abajo=[])
            g.p.evaluate("Gustos.poner({ menuLugar: 'abajo', menuOcultas: ['mundo'] })")
            for lugar in ("tarjetas", "barras"):
                self.abrir(g, lugar)
                b = g.p.locator(f"[data-cat={lugar}] .pie-cat .btn").first
                b.click()
                g.quieta()
                self.assertTrue(b.is_disabled())
            self.assertEqual(g.p.evaluate("Piezas.leer()"), NORMAL)
            self.assertIsNone(g.p.evaluate("localStorage.getItem('gustos')"))

    def test_lo_que_esta_persona_no_puede_usar_no_se_ofrece(self):
        with Panel(modo="agente", permiso="mirar") as p, self.navegador.abrir(p) as g:
            self.poner(g, inicio=[["ir-consola", 1], ["ir-ayudantes", 1], ["ir-mundo", 1]])
            g.p.evaluate("irA('inicio')")
            self.assertEqual(g.p.evaluate(VISTAS), ["ir-mundo"])
            self.abrir(g, "tarjetas")
            g.tocar("[data-cat=tarjetas] .btn:has-text('Agregar')")
            self.assertFalse(g.p.locator("#modal [data-pieza-nueva=ir-consola]").is_visible())
            self.assertEqual(g.problemas(), [])


class PruebaBarras(ConPiezas):
    def test_sin_piezas_la_franja_no_ocupa_nada_pero_los_avisos_salen(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            self.assertFalse(g.p.locator(FRANJA).is_visible())          # asi viene
            self.poner(g, abajo=["ram"])
            self.assertTrue(g.p.locator(FRANJA).is_visible())
            self.poner(g, abajo=[])
            self.assertFalse(g.p.locator(FRANJA).is_visible())
            g.p.evaluate("ultimoEstado = { ...ultimoEstado, temperatura: { max_c: 91 } }; Franja.pintar()")
            self.assertIn("91 °C", g.p.locator(FRANJA).inner_text())
            p.dormir.update(activo=True, faltan_s=350)
            g.p.evaluate("PAGINAS.inicio.despHora = 0; PAGINAS.inicio.cargar()")
            g.p.locator(FRANJA, has_text="Se duerme en 6 min").wait_for()
            g.esperados.add("/api/estado")
            p.fallar("/api/estado", 502, "sin conexion")
            g.p.evaluate("PAGINAS.inicio.cargar().catch(() => {})")
            g.p.locator(FRANJA + ".caido").wait_for()
            self.assertIn("no responde", g.p.locator(FRANJA).inner_text())

    def test_sin_conexion_arriba_tampoco_quedan_numeros_viejos(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            self.poner(g, arriba=["cpu", "ram", "gente", "buscar"])
            self.assertIn("23%", g.p.locator(BARRA).inner_text())
            g.esperados.add("/api/estado")
            p.fallar("/api/estado", 502, "sin conexion")
            g.p.evaluate("PAGINAS.inicio.cargar().catch(() => {})")
            g.p.locator(FRANJA + ".caido").wait_for()
            self.assertNotIn("%", g.p.locator(BARRA).inner_text())

    def test_todo_arriba_cabe_y_lo_que_no_cabe_se_esconde(self):
        with Panel() as p, self.navegador.abrir(p, idioma="pt", tamano=MINIMA) as g:
            g.p.evaluate("Apariencia.poner('letra', 'enorme')")
            todas = g.p.evaluate("Object.keys(PIEZAS).filter(i => PIEZAS[i][2].includes('arriba'))")
            self.poner(g, arriba=todas, abajo=[i for i in g.p.evaluate("Object.keys(PIEZAS).filter(i => PIEZAS[i][2].includes('abajo'))")])
            for lugar in ("inicio", "jugadores/estadisticas", "ajustes/tarjetas"):
                g.p.evaluate("r => irA(r)", lugar)
                g.quieta()
                self.assertFalse(g.p.evaluate(TITULO_CORTADO), lugar)
                self.assertLessEqual(g.p.evaluate("(() => { const b = document.querySelector('.barra-sup'); return b.scrollWidth - b.clientWidth; })()"), 1)
                self.assertEqual(g.p.evaluate(FRANJA_CORTA), [])
                self.assertIn("buscar", g.p.evaluate(ARRIBA))
            self.assertEqual(g.problemas(), [])


class PruebaMenuLugar(ConPiezas):
    def test_el_menu_en_cada_lugar_cabe_con_todo(self):
        for lugar in ("izquierda", "arriba", "abajo"):
            for tamano, idioma, letra in ((TAMANO, "es", "normal"), (MINIMA, "pt", "enorme"), (MINIMA, "en", "normal")):
                with self.subTest(lugar=lugar, tamano=tamano, idioma=idioma), Panel() as p, self.navegador.abrir(p, idioma=idioma, tamano=tamano) as g:
                    g.p.evaluate("l => Apariencia.poner('letra', l)", letra)
                    for nombres in ("auto", "siempre", "nunca"):
                        g.p.evaluate("([m, n]) => Gustos.poner({ menuLugar: m, menuNombres: n })", [lugar, nombres])
                        g.quieta()
                        menu, todo = g.p.locator("#menu").bounding_box(), g.p.locator(".principal").bounding_box()
                        if lugar == "izquierda":
                            self.assertAlmostEqual(menu["x"] + menu["width"], todo["x"], delta=1)
                        elif lugar == "arriba":
                            self.assertAlmostEqual(menu["y"] + menu["height"], todo["y"], delta=1)
                        else:
                            self.assertAlmostEqual(todo["y"] + todo["height"], menu["y"], delta=1)
                        self.assertEqual(g.p.evaluate("document.querySelectorAll('#menu [data-pag]:not(.oculto)').length"), 9)
                        self.assertEqual(g.p.evaluate("""() => { const c = document.querySelector('#menu').getBoundingClientRect(); return [...document.querySelectorAll('#menu button')]
                          .filter(b => b.checkVisibility()).filter(b => { const r = b.getBoundingClientRect(); return r.right > c.right + 1 || r.left < c.left - 1 || r.bottom > c.bottom + 1; }).map(b => b.dataset.pag); }"""), [], nombres)
                        self.assertEqual(g.p.evaluate(CORTADOS), [], nombres)
                        self.assertEqual(g.p.evaluate(FIJO), {"logo": True, "inicio": True, "ajustes": True, "titulo": True, "avisos": True})
                        self.assertEqual(g.problemas(), [])

    def test_se_elige_y_sigue_al_recargar(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g, "menu")
            g.tocar("[data-clave=menuLugar] [data-valor=abajo]")
            self.assertEqual(g.p.evaluate("document.body.dataset.menu"), "abajo")
            with g.p.expect_navigation():
                g.p.reload()
            g.quieta()
            self.assertEqual(g.p.evaluate("document.body.dataset.menu"), "abajo")
            g.p.evaluate("Gustos.poner({ menuLugar: 'izquierda' })")
            self.assertIsNone(g.p.evaluate("document.body.dataset.menu ?? null"))


class PruebaSinHuecos(ConPiezas):
    def test_cualquier_mezcla_llena_cada_renglon(self):
        azar = random.Random(17)
        for tamano in (MINIMA, pi.ANGOSTA, TAMANO):
            with Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p, tamano=tamano) as g:
                caben = {k: v for k, v in g.p.evaluate("Object.fromEntries(Object.entries(PIEZAS).filter(([, p]) => p[2].includes('inicio')).map(([i, p]) => [i, p[3]]))").items()
                         if k not in ("pasos", "ayudantes")}
                for vuelta in range(8):
                    lista = [[i, azar.choice(caben[i])] for i in azar.sample(sorted(caben), azar.randint(1, len(caben)))]
                    with self.subTest(tamano=tamano, vuelta=vuelta, lista=lista):
                        self.poner(g, inicio=lista)
                        self.assertEqual(g.p.evaluate(VISTAS), [i for i, _ in lista])
                        self.assertEqual(g.p.evaluate(HUECOS_INICIO), [])
                        self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
