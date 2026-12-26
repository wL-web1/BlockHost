# revisar: 240 s por prueba
"""Ningun texto encima de otro. El pie de la entrada lleva la version y el aviso de Mojang: en la 1.11.0 salieron uno sobre el otro.
`problemas()` lo revisa en todas las pantallas (ENCIMADOS, en falso/navegador.py); aqui, el pie en ventanas de todos los tamanos."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.navegador import ENCIMADOS  # noqa: E402
from falso.panel import Panel  # noqa: E402
from prueba_interfaz import PANTALLAS, ConNavegador, ajuste, menu, subir  # noqa: E402

VENTANAS = ((1280, 800), (1920, 1080), (700, 800), (1000, 520), (420, 700), (320, 560))
PIE = ".entrada-pie p:not(:empty)"
GUARDADOS = ("a1b2", "dormida", "huella", "ip")


def chocan(a, b):
    return a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]


class PruebaPieDeLaEntrada(ConNavegador):
    def revisar_pie(self, g, ancho, alto, textos=2):
        cajas = [x.bounding_box() for x in g.p.locator(PIE).all()]
        self.assertEqual(len(cajas), textos)
        self.assertFalse(textos == 2 and chocan(*cajas), cajas)
        pantalla = g.p.locator(".pantalla-login:not(.oculto)").bounding_box()
        self.assertFalse(any(chocan(c, pantalla) for c in cajas), "la pantalla pasa por debajo del pie")
        for c in cajas:
            self.assertGreater(c["width"] * c["height"], 0)
            self.assertTrue(c["x"] >= 0 and c["x"] + c["width"] <= ancho and c["y"] + c["height"] <= alto, c)
        self.assertEqual(g.p.evaluate(ENCIMADOS), [])

    def test_la_version_y_el_aviso_no_se_tocan(self):
        for idioma in ("es", "en", "pt"):
            for ancho, alto in VENTANAS:
                with self.subTest(idioma=idioma, ventana=(ancho, alto)), Panel(modo="entrada") as panel, \
                        self.navegador.abrir(panel, idioma=idioma, tamano=(ancho, alto)) as g:
                    g.p.locator("#bvPregunta").wait_for()
                    self.revisar_pie(g, ancho, alto)

    def test_lo_que_se_desplaza_no_pasa_por_debajo_del_pie(self):
        """En una ventana baja la entrada se desplaza: ni arriba ni abajo del todo queda nada debajo del pie."""
        casos = {"formulario": ({}, ("#bvOtraPC", "#bvIP")), "guardados": ({"guardados": GUARDADOS}, ()), "pin": ({"pin": "4821"}, ())}
        for nombre, (extra, pasos) in casos.items():
            for ancho, alto in ((700, 480), (360, 560)):
                panel = Panel(**({} if "pin" in extra else {"modo": "entrada"}), **extra)
                with self.subTest(nombre, ventana=(ancho, alto)), panel, self.navegador.abrir(panel, tamano=(ancho, alto)) as g:
                    for paso in pasos:
                        g.tocar(paso)
                    for donde in ("0", "c.scrollHeight / 3", "c.scrollHeight"):
                        g.p.evaluate(f"[...document.querySelectorAll('.pantalla-login')].filter(c => c.clientHeight).forEach(c => {{ c.scrollTop = {donde}; }})")
                        self.revisar_pie(g, ancho, alto, 1 if nombre == "pin" else 2)      # con PIN aun no se dice nada de la app


class PruebaPestanasFijas(ConNavegador):
    def test_al_bajar_no_asoma_nada_sobre_las_pestanas(self):
        """Entre la barra de arriba y las pestañas de Personalizar pasaban trozos de las tarjetas."""
        for tema in ("oscuro", "claro"):
            with self.subTest(tema), Panel() as panel, self.navegador.abrir(panel, tema) as g:
                for paso in ajuste("temas"):
                    g.tocar(paso)
                fotos = []
                for y in (330, 420):
                    g.p.evaluate(f"document.querySelector('.contenido').scrollTop = {y}")
                    g.quieta()
                    barra, pestanas = (g.p.locator(x).bounding_box() for x in (".barra-sup", ".barra-gustos"))
                    abajo = barra["y"] + barra["height"]
                    self.assertGreater(pestanas["y"] - abajo, 4)
                    fotos.append(g.p.screenshot(clip={"x": pestanas["x"], "y": abajo + 1, "width": pestanas["width"], "height": pestanas["y"] - abajo - 1}))
                self.assertEqual(*fotos)


class PruebaVentanaAlta(ConNavegador):
    def test_los_botones_se_quedan_a_la_vista_con_su_margen(self):
        """"Crear mundo nuevo" no cabe en una pantalla baja: sus botones quedaban pegados al borde o habia que bajar a buscarlos."""
        with Panel() as panel, self.navegador.abrir(panel, tamano=(1280, 600)) as g:
            for paso in (menu("mundo"), "#pag-mundos .barra-pag .btn:last-child"):
                g.tocar(paso)
            self.assertTrue(g.p.evaluate("document.querySelector('#modal').scrollHeight > document.querySelector('#modal').clientHeight"))
            for donde in ("0", "1e6"):
                g.p.evaluate(f"document.querySelector('#modal').scrollTop = {donde}")
                g.quieta()
                caja, boton = (g.p.locator(x).bounding_box() for x in ("#modal", "#modal .botones .btn:last-child"))
                self.assertAlmostEqual(caja["y"] + caja["height"] - boton["y"] - boton["height"], 25, delta=2)
            self.assertEqual(g.p.evaluate(ENCIMADOS), [])


class PruebaErrorEnUnaFila(ConNavegador):
    def test_el_error_no_mueve_el_interruptor(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for paso in ajuste("sonidos"):
                g.tocar(paso)
            subir("sonidos", "notas.txt", "text/plain", b"hola")(g)
            fila = g.p.locator("[data-cat=sonidos] .fila-item:has(.error-campo)")
            elegir, sw, error = (fila.locator(x).last.bounding_box() for x in (".grupo-btn", ".sw, .interruptor, input[type=checkbox]", ".error-campo"))
            self.assertAlmostEqual(elegir["y"] + elegir["height"] / 2, sw["y"] + sw["height"] / 2, delta=4)
            self.assertGreaterEqual(error["y"], elegir["y"] + elegir["height"])


class PruebaPasosDelTunel(ConNavegador):
    def test_el_primer_paso_no_queda_pegado_al_aviso(self):
        pantalla = next(x for x in PANTALLAS if x.nombre == "invitar-tunel")
        with Panel(**pantalla.panel) as panel, self.navegador.abrir(panel) as g:
            pantalla.llegar(g)
            aviso, pasos = g.p.locator("#guiaTunel .alerta").bounding_box(), g.p.locator("#guiaTunel .pasos-tunel").bounding_box()
        self.assertGreaterEqual(pasos["y"] - aviso["y"] - aviso["height"], 12)


class PruebaDetectorDeEncimados(ConNavegador):
    def test_nota_dos_textos_encimados_y_uno_cortado(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(g.p.evaluate(ENCIMADOS), [])
            g.p.evaluate("""() => {
              const caja = document.createElement("div"); caja.style.cssText = "position: relative; height: 40px";
              for (const t of ["Uno de los dos", "El otro texto"]) { const p = document.createElement("p"); p.textContent = t; p.style.cssText = "position: absolute; left: 0; bottom: 0; margin: 0"; caja.append(p); }
              const corto = document.createElement("div"); corto.textContent = "Demasiado largo para caber"; corto.style.cssText = "width: 60px; overflow: hidden; white-space: nowrap";
              document.querySelector("#pag-inicio").prepend(caja, corto); }""")
            malos = "\n".join(g.p.evaluate(ENCIMADOS))
        self.assertIn('"Uno de los dos" y "El otro texto" salen encimados', malos)
        self.assertIn('"Demasiado largo para caber" sale cortado', malos)


if __name__ == "__main__":
    unittest.main()
