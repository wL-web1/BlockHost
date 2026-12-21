# revisar: 1 por proceso
"""Lo de todos los dias en pocos toques, y ninguna pantalla se hace esperar. Los topes son los de hoy: si algo pide mas, falla."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

CONFIRMAR = "#modal .botones .btn:last-child"
# que se quiere hacer: (como esta el panel, los toques, que se le pide al programa)
TAREAS = {
    "crear el primer servidor": ({"modo": "entrada", "servidor": "sin crear", "vacio": True}, ("#bvEstaPC", ".inst-tarjeta[data-jugar=normal]", "#instEula", ".inst-pie .btn.grande"), "instalar_servidor"),
    "prender": ({"servidor": "apagado"}, ("#btnEncender:visible, [data-foco=prender-apagar]:visible",), "servicio"),
    "hacer un respaldo": ({}, (pi.menu("deshacer"), "#pag-copias .barra-pag .btn.pide-respaldos"), "respaldo_ahora"),
}
MAX_PANTALLA_MS = 1000
# de tocar el menu a que la pantalla deje de cambiar. Se queda con el mejor intento: los demas miden a la PC, no a la app
ABRIR = """async pag => {
  const antes = performance.now(), cuadro = () => new Promise(r => requestAnimationFrame(r));
  document.querySelector(`#menu button[data-pag=${pag}]`).click();
  for (let quietos = 0; quietos < 3; ) { await cuadro(); quietos = window.__enCurso ? 0 : quietos + 1; if (performance.now() - antes > 5000) break; }
  return performance.now() - antes;
}"""
INTENTOS = 3


class PruebaRapidez(pi.ConNavegador):
    def test_pocos_toques(self):
        for que, (como, toques, pide) in TAREAS.items():
            with self.subTest(que), Panel(**como) as panel, self.navegador.abrir(panel, experto=False) as g:
                g.p.evaluate("() => { window.clics = 0; addEventListener('click', e => { if (e.isTrusted && e.detail) window.clics++; }, true); }")
                pi.andar(g, toques)
                self.assertIn(pide, [d["tipo"] for d in panel.enviadas("/api/accion")])
                self.assertFalse(g.p.locator("#cubiertaModal").is_visible())          # nada mas que contestar
                self.assertEqual(g.p.evaluate("window.clics"), len(toques))
                self.assertEqual(g.problemas(), [])

    def test_invitar_en_dos_toques(self):
        with Panel() as panel, self.navegador.abrir(panel, experto=False) as g:
            g.p.context.grant_permissions(["clipboard-read", "clipboard-write"])
            pi.andar(g, ("#btnInvitar", "#panelInvitar .btn:has-text('Copiar') >> nth=0"))
            self.assertGreater(len(g.p.evaluate("navigator.clipboard.readText()")), 20)

    def test_ninguna_pantalla_tarda(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            paginas = g.p.evaluate("[...document.querySelectorAll('#menu button[data-pag]')].filter(b => b.checkVisibility()).map(b => b.dataset.pag)")
            self.assertGreater(len(paginas), 6)
            lentas = {}
            for pag in paginas:
                mejor = min(self._abrir(g, pag, paginas) for _ in range(INTENTOS))
                if mejor > MAX_PANTALLA_MS:
                    lentas[pag] = round(mejor)
            self.assertEqual(lentas, {})

    def _abrir(self, g, pag, paginas):
        g.tocar(pi.menu(next(p for p in paginas if p != pag)))
        return g.p.evaluate(ABRIR, pag)


if __name__ == "__main__":
    unittest.main()
