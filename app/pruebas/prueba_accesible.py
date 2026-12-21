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

# lo que axe no mira: que cada pantalla se anuncie, que el orden de Tab sea el que se ve y que cada error diga de que campo es
LECTOR = """() => { const malo = [], ve = e => e.checkVisibility(), texto = ids => (ids || "").split(" ").map(i => (document.getElementById(i) || {}).textContent || "").join(" ").trim();
  const nombre = e => (e.getAttribute("aria-label") || texto(e.getAttribute("aria-labelledby"))).trim(), que = e => e.id || e.getAttribute("aria-label") || e.textContent.trim().slice(0, 40) || e.className;
  const h1 = [...document.querySelectorAll("h1")].filter(ve), main = [...document.querySelectorAll("main")].filter(ve);
  if (h1.length !== 1 || !h1[0].textContent.trim()) malo.push("titulos de pagina: " + h1.length);
  if (main.length !== 1 || !nombre(main[0])) malo.push("la zona principal no tiene nombre");
  const titulo = h1[0].id === "tituloPag" ? h1[0].textContent + " - BlockHost" : "BlockHost";
  if (document.title !== titulo) malo.push(`la ventana se llama "${document.title}" y no "${titulo}"`);
  for (const id of ["avisos", "anuncios"]) { const z = document.getElementById(id); if (z.getAttribute("aria-live") !== "polite" || !ve(z)) malo.push("no se oye #" + id); }
  for (const e of document.querySelectorAll(".barra-instalar")) if (ve(e) && !(e.getAttribute("role") === "progressbar" && nombre(e) && e.getAttribute("aria-valuenow"))) malo.push("barra sin decir cuanto lleva");
  for (const e of document.querySelectorAll("input.interruptor")) if (e.getAttribute("role") !== "switch") malo.push("interruptor sin su estado: " + que(e));
  for (const e of document.querySelectorAll("[aria-invalid=true]")) if (!texto(e.getAttribute("aria-describedby"))) malo.push("campo mal sin decir por que: " + que(e));
  const paradas = [...document.querySelectorAll("button, select, input, a[href], summary, [tabindex]")].filter(e => ve(e) && !e.disabled && e.tabIndex >= 0);
  for (const e of paradas) if (e.tabIndex > 0) malo.push("tabindex a mano: " + que(e));
  paradas.forEach((e, i) => { const o = paradas[i + 1]; if (!o || o.parentElement !== e.parentElement) return;
    const a = e.getBoundingClientRect(), b = o.getBoundingClientRect();
    if (b.bottom <= a.top + 1 || (b.top < a.bottom - 1 && a.top < b.bottom - 1 && b.right <= a.left + 1)) malo.push(`Tab va hacia atras: ${que(e)} -> ${que(o)}`); });
  return malo; }"""
# reglas que ensenan algo al pasar el raton y no al llegar con el teclado
SOLO_RATON = """() => { const reglas = [], sacar = rs => { for (const r of rs) { if (r.selectorText) reglas.push(r); if (r.cssRules) sacar(r.cssRules); } };
  for (const h of document.styleSheets) sacar(h.cssRules);
  const partes = r => r.selectorText.split(",").map(s => s.trim()), conFoco = reglas.flatMap(partes).filter(s => /:focus/.test(s)).map(s => s.replace(/:focus(-visible|-within)?/g, ""));
  return reglas.filter(r => ["opacity", "visibility", "display"].some(k => r.style && r.style.getPropertyValue(k))).flatMap(partes)
    .filter(s => /:hover/.test(s) && !/:disabled|apagado/.test(s)).filter(s => { const que = s.replace(/:hover/g, ""); return !conFoco.some(f => f === que || que.endsWith(" " + f)); }); }"""
# guarda lo que se dice en voz alta y no se ve
OIR = """() => { window.oido = []; new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => window.oido.push(n.textContent)))).observe(document.querySelector("#anuncios"), { childList: true }); }"""


def con_axe():
    with open(AXE, "rb") as f:
        datos = f.read()
    if hashlib.sha256(datos).hexdigest() != AXE_SHA256:
        raise AssertionError("axe.min.js no es el de la version fijada")
    return datos.decode("utf-8")


CONSOLA = (menu("servidor"), "#pag-servidor .categoria[data-cat=consola]")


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
                    self.assertEqual(g.p.evaluate(LECTOR), [])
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
        casos = (((), ".hero [data-foco=prender-apagar]"), ((menu("deshacer"),), "#pag-deshacer .fila-item .btn"),
                 ((menu("mundo"),), "#pag-mundos .barra-pag .btn:last-child"))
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
            g.p.locator(".hero [data-foco=prender-apagar]").focus()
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
            andar(g, CONSOLA)
            segundo = g.p.locator(".cmds button").nth(1)
            segundo.focus()
            g.p.keyboard.press("Enter")
            self.assertEqual(segundo.get_attribute("aria-pressed"), "true")
            self.assertIn(g.p.locator(".asistente .cifra").inner_text(), segundo.inner_text())


class PruebaLector(ConNavegador):
    """Lo que oye quien usa un lector de pantalla: lo que cambia, una sola vez, y cada error con su campo."""

    CREAR = (menu("instalar"), "[data-jugar=plugins]")
    NUEVO_MUNDO = (menu("mundo"), "#pag-mundos .barra-pag .btn:last-child")
    ENLACE = (menu("contenido"), "#tab-texturas", "#pag-texturas summary")
    # panel, pasos, campo, lo que se escribe, boton (None: el error sale al escribir), lo que tiene que decir
    ERRORES = (
        ({}, ajuste("mundo"), "[aria-label='Máximo de jugadores']", "0", "[data-cat=mundo] .pie-cat .btn:last-child", "debe estar entre"),
        ({}, ajuste("chat"), "[data-cat=chat] input[type=text]", "", "[data-cat=chat] .pie-cat .btn:last-child", "Escribe un nombre"),
        ({}, (".btn-nombre",), ".srv-nombre-campo", "", "[aria-label='Guardar nombre']", "Escribe un nombre"),
        ({}, NUEVO_MUNDO, "#modal input", "mal nombre", VENTANA + " .botones .btn:last-child", "Nombre no válido"),
        ({}, ENLACE, "#pag-texturas input[placeholder*='mi-paquete']", "hola", "#pag-texturas .mas-cuerpo .btn", "https://"),
        ({}, (menu("deshacer"), "#pag-deshacer .fila-item .btn"), "#modal input", "restaurar", VENTANA + " .botones .btn:last-child", "Escribe RESTAURAR"),
        ({}, (menu("jugadores"), "#tab-lista", "#jp-lista .acciones .btn:last-child"), "#modal input[type=text]", "a b", VENTANA + " .botones .btn:last-child", "Ese nombre no es válido"),
        ({"paso": "sin_router", "vacio": True}, ("#btnInvitar",), ".fila-tunel input", "hola", ".fila-tunel .btn", "Copia la dirección completa"),
        ({"modo": "remoto"}, ajuste("seguridad"), "#pag-seguridad .solo-linux input", "corta", "#pag-seguridad .solo-linux .btn", "10 caracteres"),
        ({"servidor": "sin crear", "vacio": True}, CREAR, ".inst-ficha input", "", None, "Escribe un nombre"))

    def test_cada_error_va_con_su_campo(self):
        for conf, pasos, campo, texto, boton, dice in self.ERRORES:
            with self.subTest(dice, campo=campo), Panel(**conf) as panel, self.navegador.abrir(panel) as g:
                andar(g, pasos)
                caja = g.p.locator(campo).first
                caja.fill(texto)
                if boton:
                    g.tocar(boton)
                self.assertEqual(caja.get_attribute("aria-invalid"), "true")
                self.assertIn(dice, g.p.locator("#" + caja.get_attribute("aria-describedby")).inner_text())
                self.assertTrue(caja.evaluate("e => e === document.activeElement"), "el foco no fue al campo que esta mal")
                self.assertEqual(panel.enviadas("/api/accion"), [])
                caja.press("End")
                caja.press("1")
                if boton:
                    self.assertIsNone(caja.get_attribute("aria-invalid"), "el error sigue despues de corregirlo")

    def test_la_contrasena_mala_se_lee_en_su_campo(self):
        x = next(p for p in PANTALLAS if p.nombre == "entrada-ip-mala")
        with Panel(**x.panel) as panel, self.navegador.abrir(panel) as g:
            x.llegar(g)
            self.assertEqual((g.p.evaluate(FOCO)["que"], g.p.get_attribute("#lPw", "aria-invalid")), ("lPw", "true"))

    def test_el_estado_se_dice_una_vez_al_cambiar(self):
        with Panel(servidor="apagado") as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate(OIR)
            for _ in range(2):
                g.p.evaluate("PAGINAS.inicio.cargar()")
            self.assertEqual(g.p.evaluate("oido"), [], "se repite lo que no cambio")
            panel.servidor = "prendido"
            for _ in range(3):
                g.p.evaluate("PAGINAS.inicio.cargar()")
            self.assertEqual(g.p.evaluate("oido"), ["Servidor: Prendido"])

    def test_los_avisos_se_oyen(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("""() => { aviso("Guardado."); aviso("Guardado."); aviso("No se pudo guardar.", "mal"); }""")
            self.assertEqual(g.p.locator("#avisos[aria-live=polite] .bien").count(), 2)          # dos cambios, dos avisos
            self.assertEqual(g.p.locator("#avisos .mal").get_attribute("role"), "alert")
            self.assertEqual(g.p.locator("#avisos .bien[role]").count(), 0, "se leeria dos veces")

    def test_un_trabajo_dice_cada_paso_una_vez(self):
        pasos = ["Guardar el mundo", "Copiar el servidor"]
        with Panel(trabajo={"pasos": pasos, "paso": 1, "pct": 10}) as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate(OIR)
            g.p.evaluate("""() => { const c = document.createElement("div"); document.querySelector("#pag-inicio").prepend(c); window.parar = Avances.empezar(c, "Creando el respaldo..."); }""")
            barra = g.p.locator(".avance [role=progressbar]")
            for paso, pct in ((1, 40), (1, 90), (2, 5), (2, 60)):
                panel.trabajo = {"pasos": pasos, "paso": paso, "pct": pct}
                g.p.wait_for_function("n => { const b = document.querySelector('.avance [role=progressbar]'); return !!b && b.getAttribute('aria-valuenow') === n; }", arg=str(pct))
            self.assertEqual(barra.get_attribute("aria-label"), pasos[1])
            self.assertEqual(g.p.evaluate("oido"), ["Creando el respaldo...", *pasos])
            g.p.evaluate("parar()")

    def test_crear_un_servidor_no_repite_el_titulo(self):
        with Panel(servidor="creando", vacio=True) as panel, self.navegador.abrir(panel) as g:
            g.p.locator(".inst [role=progressbar]").wait_for()
            g.p.evaluate("() => { window.titulo = document.querySelector('.inst-cab [data-foco=titulo]'); titulo.focus(); }")
            g.p.evaluate(OIR)
            for _ in range(2):
                g.p.evaluate("PAGINAS.instalar.cargar()")
            self.assertTrue(g.p.evaluate("titulo.isConnected && document.activeElement === titulo"), "el titulo se volvio a pintar: el lector lo repetiria")
            self.assertEqual(g.p.evaluate("oido"), [])

    def test_nada_sale_solo_con_el_raton(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(g.p.evaluate(SOLO_RATON), [])
            g.p.evaluate("document.styleSheets[0].insertRule('.cosa:hover .nada { opacity: 1; }')")          # y se nota si alguien lo agrega
            self.assertEqual(g.p.evaluate(SOLO_RATON), [".cosa:hover .nada"])

    def test_la_revision_nota_un_fallo_de_verdad(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("""() => { document.title = "x"; document.querySelector("main.contenido").removeAttribute("aria-labelledby");
              const c = document.querySelector("#pag-inicio"), i = document.createElement("input"), b = document.createElement("div"); i.setAttribute("aria-invalid", "true"); i.tabIndex = 3; b.className = "barra-instalar"; b.textContent = "1"; c.append(i, b); }""")
            malos = " ".join(g.p.evaluate(LECTOR))
            for falta in ("la ventana se llama", "zona principal", "campo mal", "tabindex", "barra sin"):
                self.assertIn(falta, malos)


class PruebaMismoSitio(ConNavegador):
    """El boton principal siempre queda abajo a la derecha, y cada cosa se cambia en un solo lugar."""

    PRINCIPALES = ((ajuste("chat"), "[data-cat=chat]", {}), (ajuste("ram"), "[data-cat=ram]", {}), (ajuste("mundo"), "[data-cat=mundo]", {}),
                   (ajuste("otras"), "[data-cat=otras]", {"modo": "agente"}), (ajuste("seguridad"), "#pag-seguridad .tarjeta.solo-linux", {"modo": "remoto"}),
                   (CONSOLA, ".asistente .tarjeta:last-child", {}), ((menu("contenido"), "#tab-texturas", "#pag-texturas summary"), "#pag-texturas .mas-cuerpo", {}))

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
