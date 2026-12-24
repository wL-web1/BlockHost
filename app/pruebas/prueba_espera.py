# revisar: 240 s por prueba
# revisar: 1 por proceso
"""La PC del servidor tarda: la pantalla no se queda esperando para siempre ni junta preguntas, y lo que cambia algo no se corta."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

# un fetch que apunta lo que se pide y no contesta hasta que se suelta; el corte lo termina, como el de verdad
LENTO = """() => {
  window.pedidas = []; window.cortadas = []; window.soltar = [];
  window.fetch = (ruta, op) => new Promise((bien, mal) => {
    pedidas.push(ruta);
    op.signal.addEventListener("abort", () => { cortadas.push(ruta); mal(new DOMException("corte", "AbortError")); });
    soltar.push(d => bien(new Response(JSON.stringify(d), { status: 200 })));
  });
  clearTimeout(reloj); ESPERA.seguido = 200;
}"""


class PruebaEspera(pi.ConNavegador):
    def con(self, guion, **panel):
        with Panel(**panel) as p, self.navegador.abrir(p) as g:
            g.p.evaluate(LENTO)
            return g.p.evaluate(guion)

    def test_lo_que_se_pregunta_a_cada_rato_se_corta_y_dice_que_tardo(self):
        r = self.con("""async () => { const e = await api("/api/estado").catch(e => e); return [e.message, e.tardo, cortadas]; }""")
        self.assertEqual(r, ["El servidor tardó demasiado en contestar. Prueba otra vez.", True, ["/api/estado"]])

    def test_no_se_juntan_preguntas_iguales(self):
        r = self.con("""async () => {
            const todas = [api("/api/estado"), api("/api/estado"), api("/api/estado")];
            await new Promise(r => setTimeout(r, 20)); const n = pedidas.length; soltar[0]({ a: [1] });
            const r = await Promise.all(todas); r[0].a.push(2);
            api("/api/estado").catch(() => {}); await new Promise(r => setTimeout(r, 20));
            return [n, r[1], r[2], pedidas.length]; }""")
        self.assertEqual(r, [1, {"a": [1]}, {"a": [1]}, 2])          # cada quien con su copia, y la siguiente se pregunta de nuevo

    def test_tras_un_cambio_no_vale_la_respuesta_de_antes(self):
        r = self.con("""async () => {
            api("/api/estado").catch(() => {}); const c = api("/api/accion", { tipo: "x" }); await new Promise(r => setTimeout(r, 20));
            soltar[1]({ ok: true }); await c; api("/api/estado").catch(() => {}); await new Promise(r => setTimeout(r, 20)); return pedidas; }""")
        self.assertEqual(r, ["/api/estado", "/api/accion", "/api/estado"])

    def test_un_cambio_que_tarda_no_se_corta(self):
        r = self.con("""async () => {
            const c = api("/api/accion", { tipo: "respaldo_ahora" }); await new Promise(r => setTimeout(r, 600)); const n = cortadas.length;
            soltar[0]({ ok: true, mensaje: "Listo." }); return [n, (await c).ok]; }""")
        self.assertEqual(r, [0, True])

    def test_todo_lo_que_se_lee_tiene_limite(self):
        r = self.con("""() => [limiteDe("/api/mundos"), limiteDe("/api/estado?x=1"), limiteDe("/api/pendientes", {}), limiteDe("/api/accion", { tipo: "x" }), limiteDe("/api/modpack/archivo", new Blob(["x"]))]""")
        self.assertEqual(r, [330000, 200, 200, 0, 0])

    def test_inicio_dice_que_no_responde_y_se_recupera_solo(self):
        with Panel(modo="remoto") as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Piezas.poner('abajo', ['ram'])")          # vacia, la franja se quita al recuperarse
            g.p.evaluate("window.deVerdad = window.fetch; 0")          # el 0: si termina en una funcion, evaluate la llama
            g.p.evaluate(LENTO)
            g.p.evaluate("PAGINAS.inicio.cargar().catch(() => {})")
            g.p.locator("#franja.caido").wait_for()
            g.p.evaluate("window.fetch = window.deVerdad; PAGINAS.inicio.cargar()")
            g.p.locator("#franja:not(.caido)").wait_for()
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
