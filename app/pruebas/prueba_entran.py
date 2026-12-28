# revisar: 120 s por prueba
"""Inicio > Cómo entrar: la direccion se copia de un toque, y "tus amigos ya pueden entrar" solo sale si una prueba contesto."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

DICE = ".tarjeta-entrar .entran .pill"
OTRA_VEZ = "Entran.hora = 0; Entran.revisar(PAGINAS.inicio)"
PROBAR = "/api/tunel/probar"
PONER = "l => { PAGINAS.inicio.p = { ...PAGINAS.inicio.p, direcciones: l }; PAGINAS.inicio.pintarDirs(); }"
DEL_ROUTER = {"para": "Java (por internet)", "direccion": "8.8.8.8", "puerto": "25565", "nota": "Entrada abierta en tu router"}
DE_CASA = {"para": "Java (en casa)", "direccion": "192.168.1.50", "puerto": "25565", "nota": ""}


class PruebaEntran(pi.ConNavegador):
    def dice(self, g, texto):
        g.p.locator(DICE, has_text=texto).wait_for()

    def test_se_copia_de_un_toque_la_que_se_comparte(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("navigator.clipboard.writeText = t => { window.copiado = t; return Promise.resolve(); }")
            g.tocar(".tarjeta-entrar .fila-dir:first-child .btn")
            self.assertEqual(g.p.evaluate("copiado"), "los-primos.gl.joinmc.link")
            g.p.evaluate("window.copiado = null; Gustos.poner({ comoEntrar: 'grande' })")
            g.tocar(".copiar-ip")
            self.assertEqual(g.p.evaluate("copiado"), g.p.locator(".dir-principal .dir-valor").inner_text())
            self.assertFalse(g.p.locator(".tarjeta-entrar .lista-dirs").is_visible())          # las demas, plegadas
            self.assertEqual(g.problemas(), [])

    def test_el_recorrido_ensena_como_entrar_en_las_dos_formas(self):
        """Una parada que no se encuentra se salta sin avisar."""
        with Panel() as p, self.navegador.abrir(p) as g:
            for como in ("lista", "grande"):
                with self.subTest(como):
                    g.p.evaluate("c => Gustos.poner({ comoEntrar: c })", como)
                    self.assertTrue(g.p.evaluate("PARADAS.some(([donde, titulo]) => titulo === 'Cómo entrar' && !!visible(donde))"))

    def test_ya_pueden_solo_si_la_prueba_contesto(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.dice(g, "Tus amigos ya pueden entrar")
            self.assertGreaterEqual(len(p.enviadas(PROBAR)), 1)
            p.tunel_contesta = False
            g.p.evaluate(OTRA_VEZ)
            self.dice(g, "Tus amigos no pueden entrar")
            g.tocar(".entran .btn")
            self.assertTrue(g.p.locator("#pag-invitar").is_visible())

    def test_si_no_se_pudo_probar_no_dice_que_no(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.dice(g, "Tus amigos ya pueden entrar")
            g.esperados.add(PROBAR)
            p.fallar(PROBAR, 500, "roto")
            g.p.evaluate(OTRA_VEZ)
            self.dice(g, "Falta probar si pueden entrar")

    def test_no_se_prueba_en_cada_lectura(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.dice(g, "Tus amigos ya pueden entrar")
            antes = len(p.enviadas(PROBAR))
            for _ in range(3):
                g.p.evaluate("PAGINAS.inicio.cargar()")
            g.quieta()
            self.assertEqual(len(p.enviadas(PROBAR)), antes)

    def test_apagado_o_solo_en_casa_lo_dice_y_no_prueba_nada(self):
        with Panel(servidor="apagado") as p, self.navegador.abrir(p) as g:
            self.dice(g, "Prende el servidor para que entren")
            self.assertEqual(p.enviadas(PROBAR), [])
        with Panel() as p, self.navegador.abrir(p) as g:
            self.dice(g, "Tus amigos ya pueden entrar")
            antes = len(p.enviadas(PROBAR))
            g.p.evaluate(PONER, [DE_CASA])
            self.dice(g, "Por ahora solo entran desde tu casa")
            self.assertEqual(len(p.enviadas(PROBAR)), antes)

    def test_a_la_pagina_de_afuera_solo_se_le_pregunta_con_permiso(self):
        for permiso, texto, veces in ((False, "Falta probar si pueden entrar", 0), (True, "Tus amigos ya pueden entrar", 1)):
            with self.subTest(permiso=permiso), Panel() as p, self.navegador.abrir(p) as g:
                self.dice(g, "Tus amigos ya pueden entrar")
                p.afuera_si = permiso
                g.p.evaluate(PONER, [DEL_ROUTER])
                self.dice(g, texto)
                g.quieta()
                self.assertEqual(len([x for x in p.enviadas("/api/afuera") if (x or {}).get("direccion")]), veces)

    def test_quien_solo_mira_no_lanza_pruebas(self):
        with Panel(modo="agente", permiso="mirar") as p, self.navegador.abrir(p) as g:
            self.dice(g, "Falta probar si pueden entrar")
            self.assertEqual(p.enviadas(PROBAR), [])
            self.assertEqual(g.problemas(), [])


class PruebaRapidos(pi.ConNavegador):
    def test_respaldar_con_un_toque_y_abrir_la_consola(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.tocar("[data-pieza='inicio/respaldar']")
            g.p.locator("#avisos .aviso.bien").first.wait_for()
            self.assertIn({"tipo": "respaldo_ahora"}, p.enviadas("/api/accion"))
            g.tocar("[data-pieza='inicio/ir-consola']")
            self.assertEqual(g.p.evaluate("actual"), "consola")
            self.assertEqual(g.problemas(), [])

    def test_reiniciar_esta_en_opciones(self):
        with Panel(vacio=True) as p, self.navegador.abrir(p) as g:
            g.tocar(".hero-acciones .btn:has-text('Opciones')")
            g.tocar("#modal .ctl-boton:has-text('Reiniciar')")
            g.quieta()
            self.assertIn({"tipo": "servicio", "nombre": "minecraft", "accion": "restart"}, p.enviadas("/api/accion"))

    def test_apagado_no_inventa_datos(self):
        with Panel(servidor="apagado") as p, self.navegador.abrir(p) as g:
            valores = g.p.locator("#pag-inicio .stat-valor").all_inner_texts()
            self.assertEqual([valores[0], valores[2]], ["—", "—"])


if __name__ == "__main__":
    unittest.main()
