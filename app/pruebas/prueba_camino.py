# revisar: 120 s por prueba
"""Invitar amigos: por donde pasan tus amigos, en que parte se corta y que se puede hacer en cada caso."""
import contextlib, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

# estado -> (titulo, parada donde se corta, su letrero, botones de izquierda a derecha)
CASOS = {
    "cerrado": ("La entrada está cerrada", "Tu router", "Cerrado", ["Prefiero un túnel", "Abrir la entrada"]),
    "abierto": ("La entrada está abierta", None, None, ["Cerrar la entrada"]),
    "proveedor": ("Tu compañía de internet no deja entrar directo", "Tu compañía", "Aquí se corta", ["Copiar qué decirles", "Usar un túnel"]),
    "dos_routers": ("Tienes dos routers, uno detrás del otro", "Tu router", "Uno sigue cerrado", ["Ya lo hice, revisar", "Usar un túnel"]),
    "sin_internet": ("Tu router no tiene internet", "Tu compañía", "Sin señal", ["Revisar otra vez"]),
    "ocupado": ("Otra PC de tu casa ya usa esa entrada", "Tu router", "Ocupado", ["Usar un túnel"]),
    "sin_router": ("Tu router no deja que BlockDeck abra la entrada", "Tu router", "No contesta", ["Ya la prendí, revisar", "Usar un túnel"]),
}
CAJA = "#otraCasa"


class PruebaCamino(pi.ConNavegador):
    @contextlib.contextmanager
    def abrir(self, estado, **panel):
        with Panel(**{"paso": estado, "vacio": True, **panel}) as p, self.navegador.abrir(p) as g:
            pi.andar(g, [pi.INVITAR])
            g.p.locator(CAJA + " .camino").wait_for()
            g.quieta()
            yield p, g

    def test_cada_caso_dice_donde_se_corta_y_que_hacer(self):
        for estado, (titulo, donde, letrero, botones) in CASOS.items():
            with self.subTest(estado), self.abrir(estado) as (_, g):
                caja = g.p.locator(CAJA)
                self.assertEqual(caja.locator(".caso-titulo").inner_text(), titulo)
                self.assertEqual(caja.locator(".parada").count(), 5)
                cortes = caja.locator(".parada.no")
                self.assertEqual(cortes.count(), 1 if donde else 0)
                if donde:
                    self.assertEqual(cortes.locator("b").inner_text(), donde)
                    self.assertEqual(cortes.locator("small").inner_text(), letrero)
                self.assertEqual([t.strip() for t in caja.locator(".btn:visible:not(.solo-icono)").all_inner_texts() if t.strip()], botones)
                self.assertEqual(g.problemas(), [])

    def test_revisar_vuelve_a_preguntar_al_router(self):
        with self.abrir("dos_routers") as (p, g):
            p.paso = "cerrado"
            g.p.locator(CAJA + " .btn", has_text="Ya lo hice, revisar").click()
            g.p.locator(CAJA + " .btn", has_text="Abrir la entrada").wait_for()

    def test_usar_un_tunel_ensena_los_pasos(self):
        with self.abrir("proveedor") as (_, g):
            self.assertEqual(g.p.locator(CAJA + " .pasos-tunel:visible").count(), 0)
            g.p.locator(CAJA + " .btn", has_text="Usar un túnel").click()
            g.p.locator(CAJA + " .pasos-tunel").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_ocupada_se_abre_otra_y_sale_en_la_direccion(self):
        with self.abrir("ocupado", libre="25566") as (p, g):
            caja = g.p.locator(CAJA)
            self.assertIn("BlockDeck puede abrir la 25566 para este servidor sin tocar la otra.", caja.inner_text())
            self.assertEqual([t.strip() for t in caja.locator(".btn:visible").all_inner_texts() if t.strip()], ["Prefiero un túnel", "Abrir la 25566"])
            self.assertEqual(g.problemas(), [])
            caja.locator(".btn", has_text="Abrir la 25566").click()
            caja.locator(".camino.entera").wait_for()
            self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "paso", "abrir": True, "otra": True}])
            g.p.locator("#panelInvitar .dir-valor", has_text=p.casa + ":25566").wait_for()

    def test_si_el_router_no_contesta_al_cerrar_queda_el_boton_para_reintentar(self):
        with self.abrir("abierto") as (p, g):
            p.router_mudo = True
            g.p.locator(CAJA + " .btn", has_text="Cerrar la entrada").click()
            g.p.locator("#modal .btn", has_text="Cerrar la entrada").click()
            g.p.locator(CAJA + " .alerta.CRITICO", has_text="La entrada puede seguir abierta").wait_for()
            self.assertEqual(g.problemas(), [])
            p.router_mudo = False
            g.p.locator(CAJA + " .alerta .btn", has_text="Cerrar la entrada").click()
            g.p.locator(CAJA + " b", has_text="La entrada está cerrada").wait_for()

    def test_playit_se_instala_con_un_boton_y_el_paso_se_marca(self):
        with self.abrir("proveedor") as (p, g):
            p.tunel = {**p.tunel, "instalable": True}
            g.p.evaluate("PAGINAS.invitar.revisar()")
            g.p.locator(CAJA + " .btn", has_text="Usar un túnel").click()
            paso = g.p.locator(CAJA + " .paso-tunel").first
            self.assertEqual([t.strip() for t in paso.locator(".btn").all_inner_texts()], ["Descargarlo yo", "Instalar playit.gg"])
            self.assertEqual(g.problemas(), [])
            paso.locator(".btn", has_text="Instalar playit.gg").click()
            g.p.locator(CAJA + " .paso-tunel.hecho").first.wait_for()
            self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "tunel_instalar"}])
            self.assertTrue(g.p.locator(CAJA + " .pasos-tunel").is_visible(), "los pasos se cerraron")

    def test_los_pasos_se_marcan_solos_sin_borrar_lo_escrito(self):
        with self.abrir("proveedor") as (p, g):
            g.p.locator(CAJA + " .btn", has_text="Usar un túnel").click()
            campo = g.p.locator(CAJA + " .pasos-tunel input")
            campo.fill("primos.joinmc")
            p.tunel = {**p.tunel, "puesto": True, "unido": True}
            g.p.locator(CAJA + " .paso-tunel.hecho").nth(2).wait_for(timeout=15000)
            self.assertEqual(campo.input_value(), "primos.joinmc")
            self.assertTrue(campo.evaluate("e => e === document.activeElement"), "el foco se perdio")

    def test_sin_internet_no_se_borra_la_direccion_de_los_amigos(self):
        for estado, queda in (("sin_internet", True), ("sin_router", True), ("dos_routers", False), ("proveedor", False)):
            with self.subTest(estado), self.abrir("abierto") as (p, g):
                g.p.locator("#panelInvitar .dir-valor", has_text=p.casa).wait_for()
                p.paso = estado
                g.p.evaluate("PAGINAS.invitar.revisar()")
                g.p.locator(CAJA + " .parada.no").wait_for()
                g.quieta()
                self.assertEqual(any(d["direccion"] == p.casa for d in p.proyecto["direcciones"]), queda)


if __name__ == "__main__":
    unittest.main()
