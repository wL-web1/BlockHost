# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Cada cosa en su lugar (js/mapa.js): lo que habia antes de ordenar la app sigue estando, los atajos viejos llegan,
y ningun grupo abre una pantalla con una o dos cosas."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import ajuste, andar, menu  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
CASOS = {"windows": dict(modo="windows", bedrock=pi.BEDROCK), "linux": dict(modo="remoto", fabric_viejo=True), "agente": dict(modo="agente", discord=True)}
# el nombre de cada cosa que se puede tocar o escribir dentro de `raiz` y se ve
NOMBRES = """raiz => { const limpio = s => (s || '').replace(/\\s+/g, ' ').trim();
 const nombre = e => { if (e.getAttribute('aria-label')) return limpio(e.getAttribute('aria-label')); if (e.title) return limpio(e.title);
   if (e.matches('button')) return limpio((e.querySelector('b') || e).textContent);
   const l = e.closest('label') || (e.id && document.querySelector(`label[for="${e.id}"]`)) || e.closest('.ctl'); return limpio(l && (l.querySelector('.ctl-etq') || l).textContent); };
 document.querySelectorAll(raiz + ' details').forEach(d => { d.open = true; });
 document.querySelectorAll(raiz + ' [aria-controls=guiaTunel][aria-expanded=false]').forEach(b => b.click());
 return [...document.querySelectorAll(['button', 'input', 'select', 'textarea', 'summary'].map(t => raiz + ' ' + t).join())]
   .filter(e => e.checkVisibility({ visibilityProperty: true }) && !e.closest('[data-no-tr]') && !e.closest('.categorias')).map(nombre).filter(Boolean); }"""
# opciones de verdad: sin Volver, sin los signos de ayuda y contando una vez cada grupo de botones que elige UNA cosa
CUENTA = """raiz => { const ok = e => e.checkVisibility({ visibilityProperty: true }) && !e.closest('.sub-cab, .ayuda-boton, .salida');
 const juntos = new Set(); let n = 0;
 for (const e of document.querySelectorAll(['button', 'input', 'select', 'summary'].map(t => raiz + ' ' + t).join())) { if (!ok(e)) continue;
   const g = e.closest('.segmentos, .muestras, .fila-icono'); if (g) { if (juntos.has(g)) continue; juntos.add(g); } n++; }
 return n; }"""
LUGARES = ["inicio", *(f"jugadores/{t}" for t in ("conectados", "lista", "roles", "estadisticas", "invitar/pc", "invitar/celular")), "mundo/mundos", "mundo/datapacks",
           "contenido/mods", "contenido/modpacks", "contenido/texturas", "deshacer", "deshacer/lugares", "deshacer/diario", "ayudantes", "consola", "ayuda", "ajustes"]
# lo que cambio de nombre a proposito (antes -> ahora)
CAMBIO = {"Panel de pizarra": "Usar", "Cielo y pasto": "Usar", "Ajustes del servidor": "Volver a leer las reglas", "Reglas de juego": "Volver a leer las reglas", "Activar consola y celular": "Entrar desde consola y celular",
          "Carpeta de la segunda copia": "Agregar lugar", "Cuántos respaldos guardar": "Cuántos guardar", "Ordenar Inicio": "Ver Inicio", "Poco": "Compacta", "Mucho": "Espaciosa",
          "Volver a lo normal": "Volver a como venía", "Fabric Loader": "Cargador de mods", "Firma SHA-1 (opcional)": "Huella del archivo (opcional)"}


def lugares(g):
    grupos = g.p.evaluate("Object.entries(GRUPOS).flatMap(([s, gs]) => gs.filter(x => x[4].length).map(x => s + '/' + x[0]))")
    pestanas = g.p.evaluate("Object.values(PESTANAS_GRUPO).flatMap(ps => ps.slice(1).map(p => 'ajustes/' + p[2][0]))")          # la primera se abre con su grupo
    return LUGARES + grupos + pestanas


class PruebaMapa(pi.ConNavegador):
    def ir(self, g, lugar):
        g.p.evaluate("l => { irA(l); }", lugar)
        g.quieta()

    def sigue_todo(self, caso):
        with open(os.path.join(AQUI, "falso", "inventario.json"), encoding="utf-8") as f:
            antes = json.load(f)[caso]
        with Panel(**CASOS[caso]) as panel, self.navegador.abrir(panel) as g:
            hay = {}
            for lugar in lugares(g):
                self.ir(g, lugar)
                for n in g.p.evaluate(NOMBRES, ".pagina.visible"):
                    hay.setdefault(n, set()).add(lugar)
                opciones = g.p.locator(".pagina.visible .btn[aria-label^='Opciones: ']")          # lo que hay detras de cada boton "Opciones"
                for i in range(opciones.count()):
                    if not opciones.nth(i).is_visible():
                        continue
                    opciones.nth(i).click()
                    for n in g.p.evaluate(NOMBRES, "#modal"):
                        hay.setdefault(n, set()).add(lugar)
                    g.p.keyboard.press("Escape")
                    g.p.locator("#cubiertaModal").wait_for(state="hidden")
            g.p.evaluate("Apariencia.poner('estilo', 'cielo')")          # Nada, Suave y Mas son del estilo de antes
            self.ir(g, "ajustes/letra")
            for n in g.p.evaluate(NOMBRES, ".pagina.visible"):
                hay.setdefault(n, set()).add("ajustes/apariencia")
            faltan = [n for n in antes if CAMBIO.get(n, n) not in hay]
            self.assertEqual(faltan, [], "esto se podia hacer antes y ya no se encuentra")

    def test_no_se_perdio_nada_en_windows(self): self.sigue_todo("windows")
    def test_no_se_perdio_nada_en_linux(self): self.sigue_todo("linux")
    def test_no_se_perdio_nada_desde_otra_pc(self): self.sigue_todo("agente")

    def test_cada_ajuste_del_juego_esta_en_un_solo_lugar(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            veces = {}
            for lugar in lugares(g):
                if lugar in ("ajustes/todos", "ajustes"):                 # la lista completa, a proposito; y "ajustes" abre el ultimo grupo visto
                    continue
                self.ir(g, lugar)
                for clave in g.p.evaluate("""() => [...document.querySelectorAll('.pagina.visible [data-clave], .pagina.visible [data-regla]')].filter(e => e.checkVisibility())
                      .map(e => (e.querySelector('.ctl-etq') || e).textContent.trim())"""):
                    veces.setdefault(clave, []).append(lugar)
            self.assertGreater(len(veces), 20)
            self.assertEqual({k: v for k, v in veces.items() if len(v) > 1}, {})

    def grupos_llenos(self, **conf):
        with Panel(**conf) as panel, self.navegador.abrir(panel) as g:
            for seccion in ("ajustes",):
                g.tocar(menu(seccion))
                for grupo in g.p.evaluate("s => [...document.querySelectorAll(`#pag-${s} .categoria`)].filter(e => e.checkVisibility()).map(e => e.dataset.cat)", seccion):
                    if grupo == "acerca":          # la version y como se actualiza: no se mezcla con nada mas
                        continue
                    g.tocar(f"#pag-{seccion} .categoria[data-cat={grupo}]")
                    self.assertGreaterEqual(g.p.evaluate(CUENTA, f"#pag-{seccion}"), 4, f"{seccion} > {grupo}")
                    g.tocar(f"#pag-{seccion} .sub-cab .btn")

    def test_ningun_grupo_con_una_o_dos_cosas(self):
        for conf in (dict(modo="windows"), dict(modo="remoto"), dict(modo="agente")):
            with self.subTest(**conf):
                self.grupos_llenos(**conf)

    def test_los_atajos_de_antes_llegan(self):
        casos = {"ajustes/ram": ".cat-panel[data-cat=ram]", "ajustes/mundo": "#pag-reglas", "ajustes/bedrock": ".cat-panel[data-cat=bedrock]", "ajustes/otras": ".cat-panel[data-cat=otras]", "ajustes/rendimiento": "#pag-rendimiento",
                 "ajustes/loader": ".cat-panel[data-cat=loader]", "ajustes/horarios": ".cat-panel[data-cat=horarios]", "ajustes/chat": ".cat-panel[data-cat=chat]", "ajustes/pc": ".cat-panel[data-cat=pc]", "ajustes/todos": ".cat-panel[data-cat=todos]",
                 "ajustes/version": ".cat-panel[data-cat=version]", "ajustes/crear": ".cat-panel[data-cat=version]", "contenido/mundos": "#pag-mundos", "invitar": "#panelInvitar", "invitar/celular": ".cat-panel[data-cat=bedrock]",
                 "mods": "#pag-mods", "texturas": "#pag-texturas", "respaldos": "#pag-deshacer", "seguridad": "#pag-seguridad", "ajustes/sesion": ".cat-panel[data-cat=sesion]", "no-existe": "#pag-inicio", "constructor": "#pag-inicio"}
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for viejo, destino in casos.items():
                with self.subTest(viejo):
                    self.ir(g, "inicio")
                    self.ir(g, viejo)
                    self.assertTrue(g.p.locator(destino).first.is_visible())
            self.assertEqual(g.problemas(), [])

    def test_cada_seccion_queda_marcada_en_el_menu(self):
        """Consola es su propia entrada del menu: al abrirla queda marcada (y la lee asi un lector de pantalla)."""
        with Panel() as panel, self.navegador.abrir(panel) as g:
            for sec in ("consola", "inicio", "ajustes"):
                with self.subTest(sec):
                    self.ir(g, sec)
                    marcados = g.p.evaluate("() => [...document.querySelectorAll('#menu button[aria-current=page]')].map(b => b.dataset.pag)")
                    self.assertEqual(marcados, [sec])
                    self.assertEqual(g.p.locator("#menu button.activo").count(), 1)

    def test_armar_otra_vez_no_suma_otro_esc(self):
        """Esc = Volver se escucha una sola vez por pagina, aunque la pagina se vuelva a armar."""
        with Panel() as panel, self.navegador.abrir(panel) as g:
            nuevos = g.p.evaluate("""() => { let n = 0; const antes = document.addEventListener;
              document.addEventListener = function (tipo, ...resto) { if (tipo === 'keydown') n++; return antes.call(this, tipo, ...resto); };
              try { PAGINAS.ajustes.crear(PAGINAS.ajustes.raiz); PAGINAS.ayuda.crear(PAGINAS.ayuda.raiz); } finally { document.addEventListener = antes; }
              return n; }""")
            self.assertEqual(nuevos, 0)
            self.ir(g, "ajustes/chat")
            g.p.keyboard.press("Escape")
            self.assertTrue(g.p.locator("#pag-ajustes .categorias").is_visible())

    def test_un_atajo_a_algo_que_esta_abajo_lo_deja_a_la_vista(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.ir(g, "ajustes/chat")
            g.p.wait_for_timeout(200)
            y = g.p.locator("[data-cat=chat] .sub-seccion").bounding_box()["y"]
            self.assertTrue(60 <= y < 760, y)

    def test_todo_arreglo_apunta_a_un_lugar_que_existe(self):
        import re
        from glob import glob
        raiz = os.path.dirname(os.path.dirname(AQUI))
        destinos = set()
        for f in glob(os.path.join(raiz, "app", "*.py")) + glob(os.path.join(raiz, "minipc", "*.py")) + glob(os.path.join(raiz, "app", "web", "js", "*.js")):
            with open(f, encoding="utf-8") as h:
                destinos |= set(re.findall(r'(?:"ir": |\birA\()"([a-z/-]+)"', h.read()))
        self.assertGreater(len(destinos), 10)
        with Panel() as panel, self.navegador.abrir(panel) as g:
            malos = g.p.evaluate("""ds => ds.filter(d => { const [s, x] = resolver(d); if (!PAGINAS[s] || !TITULOS[s]) return true; if (!x) return false;
              return !(PAGINAS[s].lista ? PAGINAS[s].lista[x] || GRUPOS[s].some(g => g[0] === x) : document.querySelector('#tab-' + x)); })""", sorted(destinos))
            self.assertEqual(malos, [])

    def test_invitar_en_dos_toques(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, (menu("jugadores"), "#tab-invitar"))
            g.p.locator("#panelInvitar .btn", has_text="Copiar invitación").wait_for()

    def test_lo_que_se_estaba_escribiendo_no_se_borra(self):
        """Donde se escribe no hay nada que se lea solo cada poco: volveria a pintar encima de lo que uno escribe."""
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("ram"))
            campo = g.p.locator("[data-cat=ram] input").first
            campo.fill("5")
            self.assertIsNone(g.p.evaluate("PAGINAS.ajustes.cada()"))
            g.quieta()
            self.assertEqual(campo.input_value(), "5")


if __name__ == "__main__":
    unittest.main(verbosity=2)
