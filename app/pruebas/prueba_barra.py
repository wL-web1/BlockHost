# revisar: 240 s por prueba
"""La barra de arriba: siempre un vidrio suave con una linea fina; al bajar se marca mas y se sigue leyendo. Y en Inicio, un solo Prender o Apagar."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.navegador import BOTONES  # noqa: E402
from falso.panel import Panel  # noqa: E402
from prueba_interfaz import ConNavegador, menu  # noqa: E402

BAJAR = "y => { const c = document.querySelector('.contenido'); c.scrollTop = y; return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(c.scrollTop)))); }"
# lo peor que puede quedar debajo del vidrio: una tarjeta, un boton de color, o letra (que ya borrosa cubre menos de la mitad)
# arriba del todo no hay nada debajo de la barra, solo el fondo: se mide el titulo sobre el vidrio suave
CONTRASTE = """o => {
  const { vidrio = "--vidrio-fuerte", arriba = false } = o || {};
  const lienzo = document.createElement("canvas").getContext("2d", { willReadFrequently: true }); lienzo.canvas.width = lienzo.canvas.height = 1;
  const cs = getComputedStyle(document.body), color = v => cs.getPropertyValue(v).trim();
  const pintar = (...capas) => { lienzo.clearRect(0, 0, 1, 1); for (const c of capas) { lienzo.fillStyle = c; lienzo.fillRect(0, 0, 1, 1); } return [...lienzo.getImageData(0, 0, 1, 1).data].slice(0, 3); };
  const luz = c => { const [r, g, b] = c.map(x => (x /= 255) <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; };
  const razon = (a, b) => { const [x, y] = [luz(a), luz(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
  const debajo = (arriba ? [] : ["--sup", "--fondo", "--acento", "--peligro", "--pasto"].map(v => [color(v)]).concat([[color("--sup"), `color-mix(in srgb, ${color("--texto")} 45%, transparent)`]])).concat([[]])
    .map(c => pintar(color("--fondo"), ...c, color(vidrio)));
  return Math.min(...["--texto", "--suave"].flatMap(t => debajo.map(d => razon(pintar(color(t)), d))));
}"""


class PruebaBarra(ConNavegador):
    def con_transparencia(self, g, si):
        """Windows puede tener apagados los efectos de transparencia: se prueban las dos formas."""
        cdp = g.p.context.new_cdp_session(g.p)
        cdp.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-transparency", "value": "no-preference" if si else "reduce"},
                                                             {"name": "prefers-reduced-motion", "value": "reduce"}]})
        self.addCleanup(cdp.detach)

    def vidrio(self, g):
        """opaco = opacidad del ::before por la transparencia de su color de fondo; linea = alfa del color de la linea de abajo."""
        g.p.wait_for_timeout(50)
        return g.p.evaluate("""() => { const v = getComputedStyle(document.querySelector('.barra-sup'), '::before');
          const alfa = c => { const n = c.match(/[\\d.]+/g).map(Number); return c.startsWith('rgba') ? n[3] : 1; };
          return { opaco: +v.opacity * alfa(v.backgroundColor), linea: v.borderBottomWidth, tinta: alfa(v.borderBottomColor), borroso: v.backdropFilter }; }""")

    def test_siempre_tiene_fondo_y_al_bajar_se_marca_mas(self):
        for tema in ("claro", "oscuro"):
            for transparencia in (True, False):
                with self.subTest(tema, transparencia=transparencia), Panel(servidor="apagado") as panel, self.navegador.abrir(panel, tema, tamano=(1280, 600)) as g:
                    g.p.evaluate("document.body.dataset.estilo = 'cielo'")          # el vidrio es del estilo de antes: en el nuevo la barra es lisa
                    self.con_transparencia(g, transparencia)
                    arriba = self.vidrio(g)
                    self.assertGreater(arriba["opaco"], 0)
                    self.assertEqual(arriba["linea"], "1px")
                    self.assertGreater(arriba["tinta"], 0)
                    self.assertGreaterEqual(g.p.evaluate(CONTRASTE, {"vidrio": "--vidrio-barra", "arriba": True}), 4.5)      # el titulo se lee
                    self.assertGreater(g.p.evaluate(BAJAR, 120), 0)
                    v = self.vidrio(g)
                    self.assertEqual((v["linea"], "blur" in v["borroso"]), ("1px", transparencia))
                    if transparencia:
                        self.assertLess(arriba["opaco"], 0.75)      # arriba, sutil: menos que el vidrio casi opaco
                        self.assertGreater(v["opaco"], arriba["opaco"])
                    else:
                        self.assertEqual(v["opaco"], 1)
                    self.assertGreaterEqual(v["tinta"], arriba["tinta"])
                    self.assertGreaterEqual(g.p.evaluate(CONTRASTE), 4.5)
                    g.p.evaluate(BAJAR, 0)
                    self.assertEqual(self.vidrio(g), arriba)
                    self.assertEqual(g.problemas(), [])

    def test_no_tapa_el_principio_de_ninguna_pagina(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for pagina in ("inicio", "jugadores", "mundo", "contenido", "deshacer", "consola", "ayudantes", "ajustes", "ayuda"):
                g.tocar(menu(pagina))
                alto, primero = g.p.evaluate("""() => [document.querySelector('.barra-sup').getBoundingClientRect().bottom,
                  Math.min(...[...document.querySelector('.pagina.visible').querySelectorAll('*')].filter(e => e.checkVisibility() && e.offsetHeight).map(e => e.getBoundingClientRect().top))]""")
                self.assertGreaterEqual(primero, alto, pagina)

    def test_siempre_hay_un_solo_boton_de_prender_o_apagar(self):
        for servidor in ("prendido", "apagado"):
            with self.subTest(servidor), Panel(servidor=servidor) as panel, self.navegador.abrir(panel, tamano=(1280, 500)) as g:
                for y in (0, 12, 90, 200, 90, 0):
                    g.p.evaluate(BAJAR, y)
                    g.p.wait_for_timeout(60)
                    self.assertEqual(g.p.evaluate(BOTONES), 1, y)
                    en_barra = g.p.locator("#accionSrv .btn").is_visible()
                    self.assertEqual((g.p.locator("#estadoSrv").is_visible(), en_barra), (y >= 90, y >= 90), y)
                for pagina in ("jugadores", "mundo", "contenido", "deshacer", "consola", "ayudantes", "ajustes", "ayuda", "inicio"):
                    g.tocar(menu(pagina))
                    g.p.wait_for_timeout(60)
                    self.assertEqual(g.p.evaluate(BOTONES), 1, pagina)

    def test_el_foco_no_se_pierde_cuando_el_boton_cambia_de_lugar(self):
        with Panel(servidor="apagado") as panel, self.navegador.abrir(panel, tamano=(1280, 500)) as g:
            g.p.evaluate(BAJAR, 200)
            g.p.locator("#accionSrv .btn").focus()
            g.p.evaluate(BAJAR, 0)
            g.p.wait_for_timeout(60)
            self.assertTrue(g.p.evaluate("document.activeElement.matches('.hero [data-foco=prender-apagar]')"))


if __name__ == "__main__":
    unittest.main()
