# revisar: 240 s por prueba
# revisar: 1 por proceso
"""El buscador de toda la app: cada opcion se encuentra por su nombre, en los tres idiomas, y se llega a ella."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

CAMPO, RES = "#modal .buscador input", "#modal .buscador-res"
# lo primero que sale al buscar el nombre de cada cosa del mapa, tal como se lee en ese idioma
TODAS = """() => { const ind = Buscador.indice(), mal = [];
  const debe = [...SECCIONES.filter(Boolean).map(s => [s[0], s[2]]), ...Object.entries(GRUPOS).flatMap(([s, gs]) => gs.flatMap(([g, , n, , ps]) =>
    [[s + '/' + g, n], ...ps.filter(p => PAGINAS[s].lista[p].titulo && getComputedStyle(PAGINAS[s].lista[p].nodo).display !== 'none').map(p => [s + '/' + p, PAGINAS[s].lista[p].titulo])])), ...Object.entries(LUGARES_BUSCADOR).map(([r, x]) => [r, x[1]])];
  for (const [ruta, nombre] of debe) if (!Buscador.buscar(tr(nombre), ind).some(x => enPlano(x.nombre) === enPlano(tr(nombre)))) mal.push(ruta + ' ' + tr(nombre));
  return [debe.length, mal]; }"""


class PruebaBuscador(pi.ConNavegador):
    def test_todo_el_mapa_se_encuentra_en_los_tres_idiomas(self):
        for idioma in ("es", "en", "pt"):
            with self.subTest(idioma), Panel(modo="remoto") as p, self.navegador.abrir(p, "claro", idioma) as g:
                cuantas, mal = g.p.evaluate(TODAS)
                self.assertGreater(cuantas, 40)
                self.assertEqual(mal, [])
                for info in ("AJUSTES_INFO.map(x => x[1])", "Object.values(REGLAS_INFO)"):
                    perdidas = g.p.evaluate(f"() => {{ const i = Buscador.indice(); return {info}.filter(n => !Buscador.buscar(tr(n), i).some(x => x.nombre === tr(n))); }}")
                    self.assertEqual(perdidas, [])

    def test_cada_lugar_abre_su_pantalla(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            for ruta in g.p.evaluate("[...new Set(Buscador.indice().map(x => x.ruta))]"):
                with self.subTest(ruta):
                    g.p.evaluate("r => irA(r)", ruta)
                    self.assertEqual(g.p.evaluate("actual"), ruta.split("/")[0])

    def test_escribir_memoria_y_enter_lleva_a_la_memoria(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.keyboard.press("Control+k")
            self.assertTrue(g.p.locator(CAMPO).evaluate("e => e === document.activeElement"))
            g.p.locator(CAMPO).fill("memoria")
            self.assertGreaterEqual(g.p.locator(RES).count(), 2)
            g.p.keyboard.press("ArrowDown")
            self.assertTrue(g.p.locator(RES).first.evaluate("e => e === document.activeElement"))
            g.p.keyboard.press("ArrowUp")
            g.p.keyboard.press("Enter")
            g.p.locator("#pag-ajustes .vista-cat[data-grupo=memoria]").wait_for()
            self.assertEqual(g.problemas(), [])

    def test_sin_acentos_y_por_otras_palabras(self):
        casos = {"expulsar": "jugadores/conectados", "oscuro": "ajustes/letra", "xbox": "jugadores/invitar/celular", "keep": None, "dificultad": "ajustes/reglas",
                 "copia de seguridad": "deshacer", "TUNEL": "jugadores/invitar/pc", "conservar el inventario": "ajustes/reglas"}
        with Panel() as p, self.navegador.abrir(p) as g:
            for texto, ruta in casos.items():
                hay = g.p.evaluate("t => Buscador.buscar(t, Buscador.indice()).map(x => x.ruta)", texto)
                (self.assertEqual(hay, []) if ruta is None else self.assertIn(ruta, hay, texto))

    def test_nada_con_esas_palabras_ofrece_la_ayuda(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.tocar("#buscarTodo")
            g.p.locator(CAMPO).fill("zzqq")
            g.tocar("#modal .buscador-lista .btn")
            self.assertEqual(g.p.locator("#pag-ayuda input").first.input_value(), "zzqq")
            g.quieta()
            self.assertTrue(g.p.evaluate("document.activeElement === PAGINAS.ayuda.q"), "se puede seguir escribiendo")

    def test_nadie_encuentra_lo_que_no_puede_ver(self):
        rutas = "[...new Set(Buscador.indice().map(x => x.ruta))]"
        with Panel(modo="agente", permiso="mirar") as p, self.navegador.abrir(p) as g:
            suyas = g.p.evaluate(rutas)
            for prohibida in ("ayudantes", "ajustes/ram", "consola", "ajustes/todos", "ajustes/seguridad"):
                self.assertNotIn(prohibida, suyas)
        with Panel() as p, self.navegador.abrir(p) as g:
            suyas = g.p.evaluate(rutas)
            self.assertNotIn("ajustes/password", suyas)          # es solo de Linux
            for ruta in ("ajustes/ram", "consola", "ajustes/distancias"):          # ya no hay modo simple que las esconda
                self.assertIn(ruta, suyas)


if __name__ == "__main__":
    unittest.main()
