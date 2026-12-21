# revisar: 1 por proceso
"""Donde todavia no hay nada: siempre un dibujo propio y un boton que lleva a algo. E Inicio: primero tu servidor, lo tecnico plegado."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import VENTANA, ajuste, menu  # noqa: E402

BUSCAR_NADA = "nada"           # el panel falso no encuentra nada con esa palabra
# (nombre, pasos para llegar, donde esta el hueco, dibujo, que se ve al tocar su boton, como abrir el panel)
VACIAS = (
    ("sin direcciones", (), "#pag-inicio .tarjeta:has(#btnInvitar)", "letrero", VENTANA, {}),
    ("nadie juega", (), "#jugandoAhora", "fogata", "#pag-invitar", {}),
    ("nadie juega, apagado", (), "#jugandoAhora", "fogata-apagada", "#jp-lista", {"servidor": "apagado"}),
    ("jugadores", (menu("jugadores"),), "#jp-conectados", "fogata", "#pag-invitar", {}),
    ("lista blanca", (menu("jugadores"), "#tab-lista"), "#jp-lista", "puerta", VENTANA, {}),
    ("roles", (menu("jugadores"), "#tab-roles"), "#jp-roles", "puerta", VENTANA, {}),
    ("ranking", (menu("jugadores"), "#tab-estadisticas"), "#jp-estadisticas", "podio", "#pag-invitar", {}),
    ("mods", (menu("contenido"),), "#pag-mods", "mesa", "#pag-mods .c-tienda", {}),
    ("mods que no hay", (menu("contenido"), ("#pag-mods input[type=search]", BUSCAR_NADA), "#pag-mods .buscador .btn"), "#pag-mods .tarjeta", "mapa", "#pag-mods .c-tienda", {}),
    ("texturas", (menu("contenido"), "#tab-texturas"), "#pag-texturas", "cuadro", "#pag-texturas .c-tienda", {}),
    ("texturas que no hay", (menu("contenido"), "#tab-texturas", ("#pag-texturas input[type=search]", BUSCAR_NADA), "#pag-texturas .buscador .btn"),
     "#pag-texturas .tarjeta", "mapa", "#pag-texturas .c-tienda", {}),
    ("mundos", (menu("mundo"),), "#pag-mundos", "terreno", VENTANA, {}),
    ("respaldos", (menu("deshacer"),), "#pag-deshacer", "cofre", "#avisos .aviso.bien", {}),
    ("otras PCs", ajuste("otras"), ".cat-panel[data-cat=otras]", "casas", VENTANA, {}),
    ("otras PCs, con codigos", ajuste("otras"), ".cat-panel[data-cat=otras]", "casas", VENTANA, {"modo": "agente"}),
)


class PruebaVacias(pi.ConNavegador):
    def test_cada_pantalla_vacia_tiene_dibujo_y_un_boton_que_sirve(self):
        for nombre, pasos, donde, dibujo, despues, panel in VACIAS:
            with self.subTest(pantalla=nombre), Panel(**{"vacio": True, **panel}) as p, self.navegador.abrir(p) as g:
                pi.andar(g, pasos)
                hueco = g.p.locator(donde).first.locator(".vacio:visible")
                hueco.first.wait_for()
                self.assertEqual(hueco.count(), 1)
                self.assertEqual(hueco.locator("svg.dibujo:visible").get_attribute("data-dibujo"), dibujo)
                self.assertEqual(hueco.locator(".btn:visible").count(), 1, "un solo boton: el que sirve ahi")
                hueco.locator(".btn").click()
                g.quieta()
                g.p.locator(despues).first.wait_for()
                self.assertEqual(g.problemas(), [])

    def test_invitar_sin_ninguna_direccion(self):
        with Panel(vacio=True) as p, self.navegador.abrir(p) as g:
            p.sugeridas = []                                                  # la PC todavia no tiene ni direccion de casa
            pi.andar(g, (pi.INVITAR, "#pag-invitar .vacio:has(svg[data-dibujo=letrero]) .btn", (".editor-fila input:nth-child(1)", "Casa"),
                         (".editor-fila input:nth-child(2)", "192.168.1.50"), "#modal .botones .btn:last-child"))
            g.p.locator("#pag-invitar .dir-valor", has_text="192.168.1.50").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_ninguna_pantalla_vacia_se_queda_sin_dibujo(self):
        """Tambien las que no estan en la lista de arriba: todo hueco a la vista, en toda la app."""
        caminos = [()] + [(menu(m),) for m in ("jugadores", "mundo", "contenido", "deshacer", "servidor", "ayudantes", "ayuda", "ajustes")] + [(pi.INVITAR,)]
        with Panel(vacio=True, modo="remoto") as p, self.navegador.abrir(p) as g:
            for pasos in caminos:
                pi.andar(g, (menu("inicio"), *pasos))
                for hueco in g.p.locator(".vacio:visible").all():
                    self.assertEqual((hueco.locator("svg.dibujo").count(), hueco.locator(".btn").count()), (1, 1), (pasos, hueco.inner_text()))


class PruebaInicio(pi.ConNavegador):
    def test_primero_tu_servidor_y_lo_tecnico_plegado(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            alto = {k: g.p.locator(s).first.bounding_box()["y"] for k, s in (("servidor", ".hero"), ("entrar", ".lista-dirs"), ("juegan", "#jugandoAhora .chip-jug"),
                                                                      ("tecnico", "#pag-inicio .como-va"))}
            self.assertLess(alto["servidor"], alto["entrar"])
            self.assertLess(alto["servidor"], alto["juegan"])
            self.assertLess(max(alto["entrar"], alto["juegan"]), alto["tecnico"])
            self.assertEqual(g.p.locator("#pag-inicio .stat:visible").count(), 0)
            g.tocar("#pag-inicio .como-va summary")
            self.assertEqual(g.p.locator("#pag-inicio .stat:visible").count(), 4)
            self.assertEqual(g.problemas(), [])

    def test_un_problema_grave_va_arriba_y_un_dato_suelto_abajo(self):
        for servidor, arriba in (("apagado", True), ("prendido", False)):
            with self.subTest(servidor=servidor), Panel(servidor=servidor) as p, self.navegador.abrir(p) as g:
                aviso, entrar = (g.p.locator(s).bounding_box()["y"] for s in ("#pag-inicio .diag", ".lista-dirs"))
                self.assertEqual(aviso < entrar, arriba)

    def test_quien_solo_mira_no_ve_botones_que_no_puede_usar(self):
        with Panel(vacio=True, modo="agente", permiso="mirar") as p, self.navegador.abrir(p) as g:
            pi.andar(g, (menu("deshacer"),))
            self.assertEqual(g.p.locator("#pag-deshacer .vacio .btn:visible").count(), 0)


if __name__ == "__main__":
    unittest.main()
