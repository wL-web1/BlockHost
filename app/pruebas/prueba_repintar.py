# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Lo que se lee cada pocos segundos: si salio lo mismo, la pantalla no se toca; si cambio, se ve igual que dibujandola entera."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

LEER = "async pag => { await PAGINAS[pag].cargar(); await new Promise(r => setTimeout(r, 300)); }"
# lo que se ve, sin las clases de animacion ni los nombres de los degradados, que son nuevos cada vez
FOTO = r"pag => PAGINAS[pag].raiz.innerHTML.replace(/ entra(?=[\" ])/g, '').replace(/id=\"[^\"]*\"|url\([^)]*\)/g, '')"
VISTAS = {"inicio": "inicio", "jugadores": "jugadores/conectados", "rendimiento": "ajustes/rendimiento"}


class PruebaRepintar(pi.ConNavegador):
    def abrir(self, p, pag):
        g = self.navegador.abrir(p)
        g.p.evaluate("r => irA(r)", VISTAS[pag])
        g.quieta()
        g.p.evaluate(LEER, pag)
        return g

    def test_si_no_cambio_nada_los_botones_son_los_mismos(self):
        botones = {"inicio": "#accionSrv .btn, #jugandoAhora .chip-jug", "jugadores": "#pag-jugadores .carta-acciones .btn", "rendimiento": "#pag-rendimiento .th-btn, #pag-rendimiento tbody .fila-btn"}
        for pag, cuales in botones.items():
            with self.subTest(pag), Panel(modo="windows") as p, self.abrir(p, pag) as g:
                g.p.evaluate("s => { window.antes = [...document.querySelectorAll(s)]; }", cuales)
                g.p.evaluate(LEER, pag)
                self.assertGreater(g.p.evaluate("antes.length"), 0)
                self.assertEqual(g.p.evaluate("antes.filter(b => !b.isConnected).length"), 0)

    def test_un_clic_con_una_lectura_en_medio_no_se_pierde(self):
        with Panel(modo="windows") as p, self.abrir(p, "rendimiento") as g:
            b = g.p.locator("#pag-rendimiento .th-btn").first
            b.scroll_into_view_if_needed()
            antes, caja = g.p.evaluate("PAGINAS.rendimiento.orden"), b.bounding_box()
            g.p.mouse.move(caja["x"] + 8, caja["y"] + 8)
            g.p.mouse.down()
            g.p.evaluate(LEER, "rendimiento")
            g.p.mouse.up()
            self.assertNotEqual(g.p.evaluate("PAGINAS.rendimiento.orden"), antes)

    def test_lo_que_cambia_se_ve_igual_que_dibujando_todo(self):
        def se_fue_uno(p):
            p.jugadores["conectados"].pop()

        def apagar(p):
            p.servidor = "apagado"
        for pag in VISTAS:
            for cambio in (se_fue_uno, apagar):
                with self.subTest(pag=pag, cambio=cambio.__name__), Panel(modo="windows") as p, self.abrir(p, pag) as g:
                    # las graficas guardan las ultimas lecturas: llenas, una lectura mas no las cambia
                    g.p.evaluate("async pag => { for (let i = 0; i < 26; i++) await PAGINAS[pag].cargar(); }", pag)
                    cambio(p)
                    if pag == "rendimiento":
                        g.p.evaluate("PAGINAS.rendimiento.estHora = 0")
                    g.p.evaluate(LEER, pag)
                    g.p.evaluate(LEER, pag)
                    con = g.p.evaluate(FOTO, pag)
                    g.p.evaluate("p => PAGINAS[p].estHora = 0", pag)
                    # lo mismo, pero vaciando cada caja antes: asi nada se puede quedar de la vez anterior
                    g.p.evaluate("() => { const real = Node.prototype.isEqualNode; Node.prototype.isEqualNode = () => false; window.volver = () => { Node.prototype.isEqualNode = real; }; }")
                    g.p.evaluate(LEER, pag)
                    self.assertEqual(con, g.p.evaluate(FOTO, pag))
                    self.assertEqual(g.problemas(), [])

    def test_la_tabla_quita_y_pone_filas_sin_perder_el_foco(self):
        with Panel(modo="windows") as p, self.abrir(p, "rendimiento") as g:
            r = g.p.evaluate("""() => {
                const caja = el('table', {}, el('tbody')).firstChild; document.body.append(caja.parentNode);
                const fila = (id, n) => el('tr', {}, el('td', {}, el('button', { 'data-foco': 'p' + id }, 'boton ' + id)), el('td', {}, String(n)));
                repintarFilas(caja, [fila(1, 5), fila(2, 5), fila(3, 5)]);
                const primera = caja.children[0]; caja.children[1].querySelector('button').focus();
                repintarFilas(caja, [fila(1, 5), fila(2, 6)]);
                const foco = document.activeElement.dataset.foco, texto = caja.innerText.replace(/\\s+/g, ' ').trim(), igual = caja.children[0] === primera;
                repintarFilas(caja, []); const vacia = caja.children.length; caja.parentNode.remove();
                return [foco, texto, igual, vacia]; }""")
            self.assertEqual(r, ["p2", "boton 1 5 boton 2 6", True, 0])

    def test_sin_verse_no_se_miran_los_programas_y_al_volver_si(self):
        ocultar = "si => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => si }); document.dispatchEvent(new Event('visibilitychange')); }"
        with Panel(modo="windows") as p, self.abrir(p, "rendimiento") as g:
            g.p.evaluate("PAGINAS.rendimiento.intervalo = 100; programar()")
            g.p.evaluate(ocultar, True)
            g.p.wait_for_timeout(300)
            van = len(p.enviadas("/api/procesos"))
            g.p.wait_for_timeout(700)
            self.assertEqual(len(p.enviadas("/api/procesos")), van)
            g.p.evaluate(ocultar, False)
            g.p.wait_for_timeout(700)
            self.assertGreater(len(p.enviadas("/api/procesos")), van + 1)


if __name__ == "__main__":
    unittest.main()
