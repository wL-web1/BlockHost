# revisar: 240 s por prueba
"""Fase 16 del plan 2: los bloques de una pantalla llenan su fila; ninguno queda a medias junto a un hueco."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pruebas.prueba_interfaz as pi  # noqa: E402
from pruebas.falso.panel import Panel  # noqa: E402

PANTALLAS = {"ajustes", "servidor-version", "ajustes-ayudante", "ajustes-horarios", "ajustes-dormido", "ajustes-sesion", "ajustes-sesion-linux", "ayuda", "jugadores-conectados", "cambiar-version"}
HUECOS = """() => [...document.querySelectorAll('.categorias, .ajustes-rejilla, .stats, .inst-tipos')].filter(g => g.checkVisibility()).flatMap(g => {
  const filas = {}, borde = g.getBoundingClientRect().right;
  for (const c of g.children) if (c.checkVisibility()) { const r = c.getBoundingClientRect(); (filas[Math.round(r.top)] ??= []).push(r.right); }
  return Object.values(filas).filter(f => borde - Math.max(...f) > 4).map(() => g.className);
})"""


class PruebaParejos(pi.ConNavegador):
    def test_ninguna_fila_queda_a_medias(self):
        elegidas = [x for x in pi.PANTALLAS if x.nombre in PANTALLAS]
        self.assertEqual({x.nombre for x in elegidas}, PANTALLAS)
        for x in elegidas:
            with self.subTest(x.nombre), Panel(**x.panel) as panel, self.navegador.abrir(panel) as g:
                x.llegar(g)
                self.assertEqual(g.p.evaluate(HUECOS), [])


class PruebaReglaBotones(pi.ConNavegador):
    """Fase 15 del plan 4: problemas() avisa cuando una fila de botones no sigue docs/DISENO.md."""
    def fila(self, g, *botones):
        g.p.evaluate("""bs => { document.querySelector('.pie-prueba')?.remove();
          const f = el('div', { class: 'pie-cat pie-prueba' }, bs.map(([t, c]) => t === '-' ? el('span', { class: 'espacio' }) : boton(t, null, c, () => {})));
          document.querySelector('#pag-inicio').prepend(f); }""", [list(b) for b in botones])
        return [m for m in g.problemas() if m.startswith("botones:")]

    def test_avisa_lo_mal_puesto_y_deja_lo_bien_puesto(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(self.fila(g, ("Quitar", "rojo"), ("-", ""), ("Cancelar", "gris"), ("Guardar", "")), [])
            self.assertIn("no va a la derecha", " ".join(self.fila(g, ("-", ""), ("Guardar", ""), ("Cancelar", "gris"))))
            self.assertIn("hay 2 principales", " ".join(self.fila(g, ("-", ""), ("Uno", ""), ("Otro", ""))))
            self.assertIn("no va aparte", " ".join(self.fila(g, ("-", ""), ("Cancelar", "gris"), ("Borrar", "rojo"), ("Guardar", ""))))


if __name__ == "__main__":
    unittest.main()
