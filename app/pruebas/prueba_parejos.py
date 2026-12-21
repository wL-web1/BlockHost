"""Fase 16 del plan 2: los bloques de una pantalla llenan su fila; ninguno queda a medias junto a un hueco."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pruebas.prueba_interfaz as pi  # noqa: E402
from pruebas.falso.panel import Panel  # noqa: E402

PANTALLAS = {"ajustes", "servidor", "servidor-version", "ajustes-ayudante", "ajustes-horarios", "ajustes-dormido", "ajustes-sesion", "ajustes-sesion-linux", "ayuda", "jugadores-conectados", "cambiar-version"}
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
            for experto in {x.experto, False}:
                with self.subTest(x.nombre, experto=experto), Panel(**x.panel) as panel, self.navegador.abrir(panel, experto=experto) as g:
                    x.llegar(g)
                    self.assertEqual(g.p.evaluate(HUECOS), [])


if __name__ == "__main__":
    unittest.main()
