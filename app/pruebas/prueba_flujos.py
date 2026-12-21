# revisar: 1 por proceso
"""Lo que hace una persona, de principio a fin, en un navegador de verdad: toca botones y se mira que llega al programa."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import ajuste  # noqa: E402

CONFIRMAR = "#modal .botones .btn:last-child"


class PruebaFlujos(pi.ConNavegador):
    def test_apagar_la_actualizacion_automatica_y_descargar_a_mano(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in ajuste("sesion"):
                g.tocar(paso)
            g.tocar("[data-cat=sesion] .interruptor")
            self.assertEqual(panel.enviadas("/api/accion"), [{"tipo": "actualizar_solo", "activo": False}])
            g.p.evaluate("Actualizacion.revisar(true)")
            self.assertEqual(panel.actualizacion, "preguntar")                 # no la baja sin permiso
            g.tocar("#bannerActualizacion .btn.mini:not(.gris)")
            g.p.locator(".act-bajando").wait_for(state="visible")
            self.assertEqual(panel.enviadas("/api/accion")[-1], {"tipo": "descargar_actualizacion"})
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
