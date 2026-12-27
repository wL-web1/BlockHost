# revisar: 90 s por prueba
"""Al abrir BlockDeck nunca se ve, ni un cuadro, algo que no es cierto: la bienvenida o "Primeros pasos" de quien ya tiene su servidor."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

# cada respuesta tarda distinto, como por SSH, y se anota lo que se ve en cada cuadro
GRABAR = """(() => {
  if (location.protocol !== 'http:') return;
  const TARDA = %s, real = window.fetch.bind(window);
  window.fetch = async (u, ...a) => { const k = String(u).split('/api/')[1]?.split('?')[0]; if (k) await new Promise(r => setTimeout(r, TARDA[k] ?? 60)); return real(u, ...a); };
  window.__cuadros = [];
  const seVe = s => [...document.querySelectorAll(s)].filter(e => e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && e.getBoundingClientRect().height);
  const cuadro = () => {
    if (document.body) {
      const c = JSON.stringify({ logo: !!seVe('#arranque').length, nombre: seVe('.srv-nombre').map(e => e.textContent).join(), estado: seVe('.srv-estado').map(e => e.textContent).join(),
        pasos: !!seVe('.pasos').length, nada: !!seVe('.sin-servidor').length, crear: !!seVe('#pag-instalar').length,
        pregunta: !!seVe('#bvPregunta').length, lista: !!seVe('#bvLista').length, app: !!seVe('#app').length, claro: !document.body.classList.contains('oscuro') });
      if (c !== window.__cuadros.at(-1)) window.__cuadros.push(c);
    }
    requestAnimationFrame(cuadro);
  };
  requestAnimationFrame(cuadro);
})()"""
LENTO = {"sesion": 150, "login": 150, "instalado": 450, "estado": 600, "despertador": 200, "jugadores": 900, "respaldos": 1100, "proyecto": 700}


class AlAbrir(pi.ConNavegador):
    def cuadros(self, espera, tarda=LENTO, tema="oscuro", fallan=(), **panel):
        """Lo que se vio desde que abrio la pagina hasta 1 s despues de que salio `espera`."""
        p = self.enterContext(Panel(**panel))
        for ruta in fallan:
            p.fallar(ruta)
        contexto = self.navegador.navegador.new_context(viewport={"width": 1280, "height": 800}, locale="es-MX")          # el idioma sale del navegador, y el de GitHub esta en ingles
        self.addCleanup(contexto.close)
        contexto.add_init_script(f"if (location.protocol === 'http:') {{ localStorage.setItem('tema', '{tema}'); localStorage.setItem('recorridoVisto', '1'); localStorage.setItem('estiloVisto', '1'); }}")
        contexto.add_init_script(GRABAR % json.dumps(tarda))
        g = contexto.new_page()
        g.goto(p.url)
        g.locator(espera).first.wait_for(state="visible", timeout=20000)
        g.wait_for_timeout(1000)
        return [json.loads(c) for c in g.evaluate("window.__cuadros")]

    def nunca(self, cuadros, *cosas):
        for cosa in cosas:
            self.assertFalse([c for c in cuadros if c[cosa]], f"se vio '{cosa}' al abrir")

    def test_con_servidor_va_del_logo_a_inicio_ya_leido(self):
        for modo in ("windows", "remoto", "agente"):
            with self.subTest(modo=modo):
                extra = {"guardados": ("casa",)} if modo == "agente" else {}
                c = self.cuadros("#app .srv-estado", modo=modo, **extra)
                self.nunca(c, "pasos", "nada", "crear", "pregunta", "lista")
                self.assertTrue(c[0]["logo"] and not c[0]["app"], c[0])
                app = [x for x in c if x["app"]]
                self.assertEqual({x["nombre"] for x in app}, {"Los primos"})
                self.assertEqual({x["estado"] for x in app}, {"Prendido"})

    def test_el_nombre_de_relleno_no_sale_si_tarda_mas_que_todo(self):
        c = self.cuadros("#app .srv-estado", {**LENTO, "proyecto": 1500}, modo="windows")
        self.assertNotIn("Mi servidor", {x["nombre"] for x in c})

    def test_una_pc_nueva_si_ve_la_pregunta_y_va_directo(self):
        c = self.cuadros("#bvPregunta", modo="entrada")
        self.nunca(c, "lista", "app")
        self.assertTrue(c[0]["logo"])

    def test_sin_servidor_creado_va_directo_a_crearlo(self):
        c = self.cuadros("#pag-instalar", modo="windows", servidor="sin crear", vacio=True)
        self.nunca(c, "nombre", "pasos", "nada", "pregunta")

    def test_con_servidores_guardados_sale_la_lista_y_no_la_pregunta(self):
        c = self.cuadros("#bvLista", modo="entrada", guardados=("ip",))
        self.nunca(c, "pregunta", "app")

    def test_si_la_pc_no_contesta_se_dice_y_no_parece_nuevo(self):
        c = self.cuadros("#app .srv-estado", modo="remoto", fallan=("/api/estado",))
        self.nunca(c, "pasos", "nada", "crear", "pregunta")
        self.assertEqual({x["estado"] for x in c if x["app"]}, {"Sin conexión"})

    def test_al_volver_a_entrar_el_logo_no_se_queda(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            info = g.p.evaluate("() => api('/api/sesion')")
            # se pregunta en la misma llamada: en una PC rapida, para la siguiente ya cargo todo y el logo ya se quito
            self.assertTrue(g.p.evaluate("info => { mostrarLogin(); mostrarApp(info); return Arranque.puesto; }", info))
            g.p.locator("#arranque").wait_for(state="hidden", timeout=4000)          # muy lejos del limite de 15 s

    def test_con_el_tema_claro_no_hay_un_destello_oscuro(self):
        c = self.cuadros("#app .srv-estado", tema="claro", modo="windows")
        self.assertTrue(all(x["claro"] for x in c), c)


if __name__ == "__main__":
    unittest.main()
