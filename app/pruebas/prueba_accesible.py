# revisar: 1 por proceso
"""La interfaz se puede usar sin raton y con lector de pantalla: axe-core en cada pantalla y tema, y recorridos con el teclado."""
import hashlib, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
from prueba_interfaz import PANTALLAS, VENTANA, ConNavegador, ajuste, andar, menu  # noqa: E402

# axe-core 4.14.1 (MPL-2.0), tal como sale en npm: aqui adentro para no depender de internet
AXE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "falso", "axe", "axe.min.js")
AXE_SHA256 = "29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c"
REVISAR = """() => axe.run({ resultTypes: ["violations"] }).then(r => r.violations.flatMap(v => v.nodes.map(n =>
  `${v.impact} ${v.id}: ${n.target.join(" ")} (${((n.any.concat(n.all, n.none)[0] || {}).message || v.help)})`)))"""

# apunta que elementos oyen clics, para comprobar que a todos se llega con el teclado
ANOTAR_CLICS = """(() => { const real = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (tipo, ...r) { if (tipo === "click" && this instanceof Element) this.__oyeClic = true; return real.call(this, tipo, ...r); }; })()"""
SIN_TECLADO = """() => [...document.querySelectorAll("*")].filter(e => e.__oyeClic && e.checkVisibility() && !e.disabled
    && !e.matches("button, a[href], input, select, summary, label") && !e.querySelector("button, a[href], input"))
  .map(e => e.tagName + "." + e.className)"""
FOCO = """() => { const e = document.activeElement, s = getComputedStyle(e), c = e.closest("label, .buscador-caja") || e, sc = getComputedStyle(c);
  return { que: e.id || e.getAttribute("aria-label") || e.textContent.trim().slice(0, 40) || e.className, cuerpo: e === document.body,
    seVe: (s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2) || s.boxShadow !== "none" || sc.boxShadow !== "none",
    aLaVista: e.checkVisibility(), enVentana: !!e.closest("#modal, #esquina") }; }"""


def con_axe():
    with open(AXE, "rb") as f:
        datos = f.read()
    if hashlib.sha256(datos).hexdigest() != AXE_SHA256:
        raise AssertionError("axe.min.js no es el de la version fijada")
    return datos.decode("utf-8")


class PruebaAxe(ConNavegador):
    """Una prueba por tema y zona: `revisar.py` corre cada una en su proceso."""

    def zona(self, tema, zona):
        axe = con_axe()
        for x in (x for x in PANTALLAS if x.zona == zona):
            with self.subTest(pantalla=x.nombre, tema=tema), Panel(**x.panel) as panel, self.navegador.abrir(panel, tema) as g:
                if tema == "oscuro":        # a todo lo que oye un clic se llega con Tab; los dos temas usan el mismo JavaScript
                    self.anotar_clics(g)
                x.llegar(g)
                if tema == "oscuro":
                    self.assertEqual(g.p.evaluate(SIN_TECLADO), [])
                g.p.evaluate(axe + "\n;0")
                self.assertEqual(g.p.evaluate(REVISAR), [])

    def anotar_clics(self, g):
        if not getattr(self, "anotando", False):
            g.p.context.add_init_script(ANOTAR_CLICS)
            self.anotando = True
        g.p.goto(g.panel.url)
        g.quieta()

    def test_oscuro_entrada(self): self.zona("oscuro", "entrada")
    def test_oscuro_inicio(self): self.zona("oscuro", "inicio")
    def test_oscuro_contenido(self): self.zona("oscuro", "contenido")
    def test_oscuro_ajustes(self): self.zona("oscuro", "ajustes")
    def test_oscuro_crear(self): self.zona("oscuro", "crear")
    def test_oscuro_invitar(self): self.zona("oscuro", "invitar")
    def test_claro_entrada(self): self.zona("claro", "entrada")
    def test_claro_inicio(self): self.zona("claro", "inicio")
    def test_claro_contenido(self): self.zona("claro", "contenido")
    def test_claro_ajustes(self): self.zona("claro", "ajustes")
    def test_claro_crear(self): self.zona("claro", "crear")
    def test_claro_invitar(self): self.zona("claro", "invitar")

    def test_nota_un_fallo_de_verdad(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate(con_axe() + "\n;0")
            g.p.evaluate("""() => { const d = document.createElement("div"); d.className = "suelto"; d.textContent = "x"; d.__oyeClic = true; document.querySelector("#pag-inicio").append(d); }""")
            self.assertEqual(g.p.evaluate(SIN_TECLADO), ["DIV.suelto"])
            g.p.evaluate("""() => { const b = document.createElement("button"), i = document.createElement("input"); document.querySelector("#pag-inicio").append(b, i); }""")
            malos = " ".join(g.p.evaluate(REVISAR))
        self.assertIn("button-name", malos)
        self.assertIn("label", malos)

    def test_todas_las_zonas_se_revisan(self):
        for zona in {x.zona for x in PANTALLAS}:
            for tema in ("oscuro", "claro"):
                self.assertTrue(hasattr(self, f"test_{tema}_{zona}"), f"falta test_{tema}_{zona}")


class PruebaTeclado(ConNavegador):
    def tab(self, g, veces=1):
        for _ in range(veces):
            g.p.keyboard.press("Tab")
        return g.p.evaluate(FOCO)

    def test_el_foco_siempre_se_ve(self):
        for nombre in ("inicio", "consola", "jugadores-estadisticas", "contenido-mods", "respaldos", "ajustes", "ajustes-mundo", "ajustes-rendimiento", "entrada-guardados", "crear-version"):
            x = next(p for p in PANTALLAS if p.nombre == nombre)
            with self.subTest(nombre), Panel(**x.panel) as panel, self.navegador.abrir(panel) as g:
                x.llegar(g)
                g.p.evaluate("() => { const e = [...document.querySelectorAll('#menu button, h1[tabindex]')].find(x => x.checkVisibility()); e.focus(); }")
                vistos = 0
                for _ in range(25):
                    f = self.tab(g)
                    if f["cuerpo"]:
                        break
                    self.assertTrue(f["seVe"] and f["aLaVista"], f)
                    vistos += 1
                self.assertGreater(vistos, 3)

    def test_una_ventana_guarda_el_foco_y_lo_devuelve(self):
        casos = (((), "#accionSrv .btn"), ((menu("deshacer"),), "#pag-deshacer .fila-item .btn"),
                 ((menu("contenido"), "#tab-mundos"), "#pag-mundos .barra-pag .btn:last-child"))
        for pasos, abre in casos:
            with self.subTest(abre), Panel() as panel, self.navegador.abrir(panel) as g:
                andar(g, pasos)
                g.p.locator(abre).first.focus()
                g.p.keyboard.press("Enter")
                g.p.locator(VENTANA).wait_for()
                self.assertTrue(g.p.evaluate(FOCO)["enVentana"], "el foco no entro a la ventana")
                for _ in range(12):
                    f = self.tab(g)
                    self.assertTrue(f["enVentana"] or f["cuerpo"], f"el foco se salio: {f}")
                g.p.keyboard.press("Escape")
                g.p.locator(VENTANA).wait_for(state="hidden")
                self.assertTrue(g.p.evaluate("s => document.activeElement === document.querySelector(s)", abre), "el foco no volvio al boton")
                self.assertEqual(panel.enviadas("/api/accion"), [])

    def test_lo_peligroso_no_se_acepta_con_un_enter_de_mas(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.locator("#accionSrv .btn").focus()
            g.p.keyboard.press("Enter")
            g.p.locator(VENTANA).wait_for()
            g.p.keyboard.press("Enter")
            g.p.locator(VENTANA).wait_for(state="hidden")
            self.assertEqual(panel.enviadas("/api/accion"), [])

    def test_las_tablas_se_ordenan_y_se_elige_con_el_teclado(self):
        with Panel(modo="remoto") as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("rendimiento"))
            orden = "#pag-rendimiento th:has-text('PID')"
            g.p.locator(orden + " button").focus()
            g.p.keyboard.press("Enter")
            self.assertEqual(g.p.locator(orden).get_attribute("aria-sort"), "descending")
            self.assertIn("PID", g.p.evaluate(FOCO)["que"])                         # se volvio a pintar y el foco sigue ahi
            fila = g.p.locator("#pag-rendimiento tbody tr button").first
            fila.focus()
            nombre = fila.inner_text()
            g.p.keyboard.press("Enter")
            self.assertIn(nombre, g.p.locator("#pag-rendimiento .detalle h2").inner_text())
            self.assertEqual(g.p.evaluate(FOCO)["que"], nombre)
            g.p.evaluate("PAGINAS.rendimiento.pintar()")
            self.assertEqual(g.p.evaluate(FOCO)["que"], nombre)

    def test_un_comando_se_elige_con_el_teclado(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.tocar(menu("consola"))
            segundo = g.p.locator(".cmds button").nth(1)
            segundo.focus()
            g.p.keyboard.press("Enter")
            self.assertEqual(segundo.get_attribute("aria-pressed"), "true")
            self.assertIn(g.p.locator(".asistente .cifra").inner_text(), segundo.inner_text())


class PruebaMismoSitio(ConNavegador):
    """El boton principal siempre queda abajo a la derecha, y cada cosa se cambia en un solo lugar."""

    PRINCIPALES = ((ajuste("chat"), "[data-cat=chat]", {}), (ajuste("ram"), "[data-cat=ram]", {}), (ajuste("mundo"), "[data-cat=mundo]", {}),
                   (ajuste("otras"), "[data-cat=otras]", {"modo": "agente"}), (ajuste("seguridad"), "#pag-seguridad .tarjeta.solo-linux", {"modo": "remoto"}),
                   ((menu("consola"),), ".asistente .tarjeta:last-child", {}), ((menu("contenido"), "#tab-texturas", "#pag-texturas summary"), "#pag-texturas .mas-cuerpo", {}))

    def test_el_boton_principal_va_abajo_a_la_derecha(self):
        for pasos, caja, conf in self.PRINCIPALES:
            with self.subTest(caja), Panel(**conf) as panel, self.navegador.abrir(panel) as g:
                andar(g, pasos)
                medidas = g.p.evaluate("""s => { const c = document.querySelector(".cat-panel:not(.oculto)" + s) || document.querySelector(s), pie = [...c.querySelectorAll(".pie-cat")].pop();
                  const b = [...pie.querySelectorAll(".btn")].filter(x => x.checkVisibility()).pop(), e = getComputedStyle(c);
                  return [b.getBoundingClientRect().right, c.getBoundingClientRect().right - parseFloat(e.paddingRight) - parseFloat(e.borderRightWidth)]; }""", caja)
                self.assertAlmostEqual(medidas[0], medidas[1], delta=2)

    def test_en_una_ventana_el_boton_principal_es_el_ultimo(self):
        for x in PANTALLAS:
            if x.ver != VENTANA:
                continue
            with self.subTest(x.nombre), Panel(**x.panel) as panel, self.navegador.abrir(panel) as g:
                x.llegar(g)
                clases = g.p.locator("#modal .botones .btn").evaluate_all("bs => bs.map(b => b.className)")
                self.assertTrue(all("gris" in c for c in clases[:-1]), clases)

    def test_el_nombre_del_servidor_se_cambia_en_un_solo_lugar(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("mundo"))
            self.assertEqual(g.p.locator("[data-cat=mundo]:visible input[aria-label*='BlockHost']").count(), 0)
            andar(g, (menu("inicio"), "#pag-inicio .tarjeta-cab .btn:has-text('Edit')"))
            self.assertEqual(g.p.locator("#modal >> text=Nombre del servidor").count(), 0)

    def test_permiso_y_quitar_acceso_van_en_la_misma_linea(self):
        with Panel(modo="agente") as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("otras"))
            fila = g.p.locator("[data-cat=otras] .fila-item:has(select)").first
            a, b = fila.locator("select").bounding_box(), fila.locator(".btn").bounding_box()
            self.assertLess(abs((a["y"] + a["height"] / 2) - (b["y"] + b["height"] / 2)), 3)


if __name__ == "__main__":
    unittest.main()
