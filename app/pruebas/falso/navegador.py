"""Ayudas para abrir la interfaz en un navegador automatico (Playwright), revisarla y sacarle capturas.

    python app/pruebas/falso/navegador.py --comparar carpetaA carpetaB     capturas que cambiaron (sale con 1 si hay alguna)
"""
import argparse, glob, os, re, sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CAPTURAS = os.path.join(RAIZ, "capturas")
TAMANO = (1280, 800)
# en Windows, Chrome antes que Edge: cada Edge sin ventana le deja 6 objetos GDI al Explorador y no los devuelve; con cientos de pruebas se
# llega a su tope de 10 000 y desaparecen los nombres de las carpetas (medido el 2026-12-24: Edge +6 por arranque, Chrome 0)
CANALES = ("chrome", "msedge", None) if os.name == "nt" else (None, "msedge", "chrome")       # None = el Chromium de "playwright install": en Linux, el Chrome de GitHub se atora
# sin tarjeta de video tarda la mitad con muchos a la vez; las demas hacen que la misma pantalla salga igual pixel por pixel
OPCIONES = ("--disable-gpu", "--disable-partial-raster", "--disable-lcd-text", "--disable-checker-imaging",
            "--run-all-compositor-stages-before-draw", "--force-color-profile=srgb")
LOCAL = {"es": "es-MX", "en": "en-US", "pt": "pt-BR"}
ESPERA_MS = int(os.environ.get("BLOCKHOST_PRUEBA_ESPERA", 45000))      # las maquinas de GitHub son lentas, y esta tambien si corre varias revisiones a la vez

# cuenta las llamadas a la API en curso (hasta tener la respuesta entera), para saber cuando la pantalla ya termino de cargar
CONTAR_LLAMADAS = """(() => {
  const real = window.fetch.bind(window);
  window.__enCurso = 0;
  window.fetch = async (...a) => { window.__enCurso++; try { const r = await real(...a); await r.clone().arrayBuffer(); return r; } finally { window.__enCurso--; } };
})()"""

# quieta = sin llamadas y con las imagenes a la vista ya puestas, y sigue asi tres cuadros despues.
# un Chrome sin ventana puede dejar de pintar cuadros: si en un segundo no pinta ninguno se sigue sin el, o la prueba se cuelga entera
ESPERAR_QUIETA = """async limite => {
  const fin = performance.now() + limite, cuadro = () => new Promise(r => { requestAnimationFrame(r); setTimeout(r, 1000); });
  const aLaVista = i => { const c = i.getBoundingClientRect(); return c.width && c.bottom > 0 && c.top < innerHeight; };
  const falta = () => window.__enCurso ? "llamadas a la API" : document.querySelector("#arranque:not(.oculto)") ? "el arranque" : document.fonts.status !== "loaded" ? "fuentes"
    : [...document.images].some(i => i.hasAttribute("src") && aLaVista(i) && !i.complete) ? "imagenes"
    : document.querySelector(".avatar.con-cabeza:not(.lista)") ? "caras" : "";
  for (let seguidos = 0; ;) {
    const f = falta();
    if (f && performance.now() > fin) return f;
    seguidos = f ? 0 : seguidos + 1;
    if (seguidos > 3) return "";      // si algo empezo en el ultimo cuadro, se sigue esperando
    if (f) await new Promise(r => setTimeout(r, 30));      // pintar todos los cuadros mientras carga gasta de mas
    await cuadro();
  }
}"""

# lo que se sale a lo ancho: la pagina, el contenido con scroll, o una cosa suelta que nadie recorta
DESBORDES = """() => {
  const malos = [], ancho = document.documentElement.clientWidth;
  const nombre = e => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className ? "." + e.className.trim().replace(/\\s+/g, ".") : "");
  const cajas = [document.documentElement, ...document.querySelectorAll(".contenido, .pantalla-login, .login, .modal")];
  for (const e of cajas) if (e.clientWidth && e.scrollWidth > e.clientWidth) malos.push(`${nombre(e)} mide ${e.scrollWidth} y caben ${e.clientWidth}`);
  const recortado = e => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
    if (getComputedStyle(p).overflowX !== "visible" && p.getBoundingClientRect().right <= ancho + 1) return true; return false; };
  for (const e of document.body.querySelectorAll("*")) {
    const c = e.getBoundingClientRect();
    if (c.width && c.height && (c.right > ancho + 1 || c.left < -1) && e.checkVisibility({ visibilityProperty: true }) && !recortado(e))
      malos.push(`${nombre(e)} va de ${Math.round(c.left)} a ${Math.round(c.right)} (la ventana mide ${ancho})`);
  }
  return malos.slice(0, 6);
}"""

# los botones de Prender o Apagar que se ven enteros: ni bajo la barra ni cortados por abajo
BOTONES = """() => [...document.querySelectorAll("[data-foco=prender-apagar]")].filter(e => { const c = e.getBoundingClientRect();
  return e.checkVisibility() && (e.closest(".barra-sup") || c.top >= document.querySelector(".barra-sup").getBoundingClientRect().bottom && c.bottom <= innerHeight); }).length"""

# dos textos uno encima del otro, y textos que su caja corta sin puntos suspensivos. Se miden las letras (Range), no la caja del parrafo.
# lo que flota con su propio fondo (una ventana, un aviso, la barra de arriba) si puede ir sobre lo demas: cada CAPA se compara solo consigo misma
ENCIMADOS = """() => {
  const CAPAS = "#modal > .botones, #cubiertaModal, #esquina, .barra-sup, .franja, .riel, .tip, #recorrido, #arranque, .previa, .barra-gustos";
  const TOCA = 0.3, MINIMO = 2;      // las letras de dos renglones seguidos se rozan un poco: encimado es compartir mas de esta parte del alto
  const nombre = t => t.trim().replace(/\\s+/g, " ").slice(0, 45);
  const recorte = (c, e) => {        // lo que de verdad se ve de esa caja, y si alguien la corto sin avisar
    let { left, top, right, bottom } = c, cortado = false;
    for (let p = e; p && p !== document.body; p = p.parentElement) {
      const s = getComputedStyle(p);
      if (s.overflowX === "visible" && s.overflowY === "visible" || s.display === "inline") { if (s.position === "fixed") break; continue; }
      const r = p.getBoundingClientRect(), rueda = /auto|scroll/.test(s.overflowX + s.overflowY), avisa = s.textOverflow === "ellipsis" || s.webkitLineClamp !== "none";
      if (!rueda && !avisa && r.width > 2 && r.height > 2 && (right > r.right + MINIMO || left < r.left - MINIMO || bottom > r.bottom + 4 || top < r.top - 4)) cortado = true;
      left = Math.max(left, r.left); right = Math.min(right, r.right); top = Math.max(top, r.top); bottom = Math.min(bottom, r.bottom);
      if (s.position === "fixed") break;
    }
    return { left, top, right, bottom, cortado };
  };
  const letras = [], malos = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) {
    const e = n.parentElement;
    if (!n.data.trim() || e.closest("svg, script, style, option, .visualmente-oculto") || !e.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
    const rango = document.createRange(); rango.selectNodeContents(n);
    for (const c of rango.getClientRects()) {
      const v = recorte(c, e);
      if (v.right - v.left < MINIMO || v.bottom - v.top < MINIMO) continue;
      if (v.cortado) malos.add(`"${nombre(n.data)}" sale cortado`);
      letras.push({ ...v, n, capa: e.closest(CAPAS), alto: c.height });
    }
  }
  letras.sort((a, b) => a.top - b.top);
  letras.forEach((a, i) => {
    for (let j = i + 1; j < letras.length && letras[j].top < a.bottom; j++) {
      const b = letras[j];
      if (a.n === b.n || a.capa !== b.capa) continue;
      const ancho = Math.min(a.right, b.right) - Math.max(a.left, b.left), alto = Math.min(a.bottom, b.bottom) - b.top;
      if (ancho > MINIMO && alto > TOCA * Math.min(a.alto, b.alto)) malos.add(`"${nombre(a.n.data)}" y "${nombre(b.n.data)}" salen encimados`);
    }
  });
  return [...malos];
}"""

# titulos que dicen lo mismo en una pantalla ("Consola" y "Consola del servidor"), y subtitulos que solo repiten su titulo
# docs/DISENO.md, "Donde va cada boton": el principal a la derecha y solo uno; borrar o quitar al otro lado y aparte; nunca dos pegados
REGLA_BOTONES = """() => {
  const vis = e => e.checkVisibility({ visibilityProperty: true });
  const fila = '.pie-cat, #modal .botones, .pie-login, .inst-pie, .tarjeta-cab .acciones, .barra-pag, .sub-cab';
  const malos = [];
  for (const c of document.querySelectorAll(fila)) {
    if (!vis(c)) continue;
    const todos = [...c.querySelectorAll(':scope > .btn, :scope > * > .btn')].filter(b => vis(b) && !b.closest('.segmentos, .grupo-btn'));
    const nombre = b => (b.getAttribute('aria-label') || b.textContent || '').trim().slice(0, 40);
    const conTexto = todos.filter(b => b.textContent.trim());          // los de solo icono (cerrar una tarjeta, subir) no cuentan para el orden
    const enVentana = c.matches('#modal .botones');
    const tipo = b => b.classList.contains('rojo') ? (enVentana ? 'principal' : 'peligro') : (b.classList.contains('gris') || b.classList.contains('naranja')) ? 'otro' : 'principal';
    const donde = (c.id ? '#' + c.id : '') + '.' + [...c.classList].join('.');
    const ps = conTexto.filter(b => tipo(b) === 'principal');
    if (conTexto.length > 1 && ps.length && conTexto[conTexto.length - 1] !== ps[ps.length - 1]) malos.push(`${donde}: el principal "${nombre(ps[0])}" no va a la derecha`);
    if (ps.length > 1) malos.push(`${donde}: hay ${ps.length} principales`);
    conTexto.forEach((b, i) => {
      if (tipo(b) !== 'peligro' || conTexto.length < 2) return;
      const vecino = conTexto[i ? i - 1 : 1], a = vecino.getBoundingClientRect(), r = b.getBoundingClientRect();
      const lejos = i ? r.left - a.right : a.left - r.right;
      if (lejos < 24 || (ps.length && i === conTexto.length - 1)) malos.push(`${donde}: "${nombre(b)}" (borrar o quitar) no va aparte al otro lado`);
    });
    todos.forEach((b, i) => { if (!i) return; const a = todos[i - 1].getBoundingClientRect(), r = b.getBoundingClientRect();
      if (Math.abs(a.top - r.top) < 4 && r.left - a.right < 8) malos.push(`${donde}: "${nombre(todos[i - 1])}" y "${nombre(b)}" van pegados`); });
  }
  return [...new Set(malos)];
}"""
PEGADAS = """() => [...document.querySelectorAll("section.tarjeta")].filter(e => {
  const s = e.nextElementSibling;
  if (!s || !s.matches("section.tarjeta") || !e.checkVisibility() || !s.checkVisibility() || e.closest(".previa")) return false;
  const a = e.getBoundingClientRect(), b = s.getBoundingClientRect();
  return a.height && b.height && b.left < a.right && b.right > a.left && b.top - a.bottom < 6 && b.top >= a.bottom - 1;
}).map(e => (e.innerText || "").trim().split("\\n")[0])"""
REPETIDOS = """() => {
  const MUDAS = new Set("de del la las el los un una tu tus tu su sus mi en con sin para por y o a que se me the your of in to a and with my its servidor server".split(" "));
  const claves = t => [...new Set(t.toLowerCase().match(/[\\p{L}\\p{N}.]+/gu) || [])].filter(p => !MUDAS.has(p)).map(p => p.slice(0, 5).replace(/r$/, "")).sort();
  const ventana = document.querySelector("#cubiertaModal"), raiz = ventana.checkVisibility() ? ventana : document;
  const seVe = e => e.checkVisibility() && e.getBoundingClientRect().width > 2, decir = e => (e.innerText || "").trim();
  const titulos = [...raiz.querySelectorAll("h1, h2, h3, .fila-dir b, .paso-tunel b")].filter(e => seVe(e) && !e.closest("[data-no-tr]")), malos = [], vistos = new Map();
  for (const e of titulos) {
    const c = claves(decir(e)).join(" ");
    if (c && vistos.has(c)) malos.push(`dos titulos dicen lo mismo: "${vistos.get(c)}" y "${decir(e)}"`); else vistos.set(c, decir(e));
  }
  for (const e of raiz.querySelectorAll("h1, h2, h3, b")) {
    const s = e.nextElementSibling;
    if (!s || !s.matches("p, span, .muted") || s.children.length || !seVe(e) || !seVe(s) || e.closest("[data-no-tr], .carta") || s.closest("[data-no-tr]")) continue;
    const t = claves(decir(e)), sub = claves(decir(s));
    if (sub.length && sub.length <= t.length && sub.every(p => t.includes(p))) malos.push(`el subtitulo repite su titulo: "${decir(e)}" y "${decir(s)}"`);
  }
  return malos;
}"""

# cuantas capturas hacen falta para ver la pantalla entera (con una ventana encima, una)
TRAMOS = """async () => {
  // se repinta todo de una vez: una imagen que llego despues del primer cuadro deja un borde un poco distinto
  const cuadro = () => new Promise(r => requestAnimationFrame(r));
  document.body.style.opacity = ".99"; await cuadro(); await cuadro(); document.body.style.opacity = "";
  if (document.querySelector("#cubiertaModal").checkVisibility()) return 1;
  const c = [...document.querySelectorAll(".contenido, .pantalla-login")].find(x => x.clientHeight);
  return c ? Math.ceil((c.scrollHeight - 1) / c.clientHeight) : 1;
}"""

# todo lo que la persona puede leer: texto a la vista, valores de los campos y etiquetas
TEXTOS = """() => {
  const t = [document.body.innerText];
  for (const e of document.body.querySelectorAll("*")) {
    if (!e.checkVisibility()) continue;
    for (const a of ["title", "placeholder", "aria-label", "alt"]) if (e.hasAttribute(a)) t.push(e.getAttribute(a));
    if (e.matches("input, textarea") && e.value) t.push(e.value);
  }
  return t.join("\\n");
}"""
BASURA = re.compile(r"\b(?:undefined|null|NaN)\b|\[object \w+\]")

PIDE_PIN = 423                 # la app contesta esto mientras falta el PIN: es lo esperado


class SinNavegador(Exception):
    pass


class Navegador:
    """Un Edge o Chrome sin ventana, que se reutiliza para todas las pantallas del proceso."""

    def __init__(self):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            raise SinNavegador("Falta Playwright: python -m pip install playwright")
        self._pw, self.pestanas = sync_playwright().start(), {}
        # Edge y Chrome no abren en Windows si la carpeta personal es la de mentira de las pruebas. Su perfil es siempre uno temporal
        entorno = {**os.environ, "USERPROFILE": os.environ.get("BLOCKHOST_PRUEBAS_CASA_REAL") or os.path.expanduser("~")}
        for canal in CANALES:
            try:
                self.navegador = self._pw.chromium.launch(channel=canal, headless=True, args=OPCIONES, env=entorno)
                return
            except Error:
                continue
        self._pw.stop()
        raise SinNavegador("No encontre Edge ni Chrome en esta PC: las pantallas quedan sin revisar.")

    def cerrar(self):
        self.navegador.close()
        self._pw.stop()

    def abrir(self, panel, tema="oscuro", idioma="es", tamano=TAMANO, primera_vez=False, escala=1):
        """La misma pestana sirve para todas las pantallas de un tema e idioma: abrir otra cada vez tarda mucho mas."""
        clave = (tema, idioma, tamano, primera_vez, escala)
        if clave not in self.pestanas:
            self.pestanas[clave] = self._pestana(*clave)
        return Pagina(self.pestanas[clave], panel)

    def _pestana(self, tema, idioma, tamano, primera_vez, escala):
        contexto = self.navegador.new_context(viewport={"width": tamano[0], "height": tamano[1]}, locale=LOCAL.get(idioma, idioma), timezone_id="America/Mexico_City",
                                              color_scheme="dark" if tema == "oscuro" else "light", reduced_motion="reduce", device_scale_factor=escala)
        contexto.set_default_timeout(ESPERA_MS)
        contexto.add_init_script(CONTAR_LLAMADAS)
        contexto.add_init_script(f"if (location.protocol === 'http:') {{ localStorage.setItem('tema', '{tema}'); if (!localStorage.getItem('idioma')) localStorage.setItem('idioma', '{idioma}'); }}")
        if not primera_vez:      # el recorrido taparia todas las demas pantallas
            contexto.add_init_script("if (location.protocol === 'http:') { localStorage.setItem('recorridoVisto', '1'); localStorage.setItem('estiloVisto', '1'); }")
        return contexto.new_page()


class Pagina:
    """La interfaz abierta contra un Panel. Anota todo lo que sale mal; `problemas()` lo devuelve."""

    def __init__(self, pestana, panel):
        self.p, self.panel, self.errores, self.esperados = pestana, panel, [], set()
        self.oidos = {"pageerror": lambda e: self.errores.append(f"error de JavaScript: {e}"), "console": self._consola, "response": self._respuesta}
        for evento, oido in self.oidos.items():
            self.p.on(evento, oido)
        self.p.clock.set_fixed_time(panel.ahora)      # la hora no avanza; los temporizadores si
        self.p.goto(panel.url)
        self.quieta()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for evento, oido in self.oidos.items():
            self.p.remove_listener(evento, oido)
        self.p.evaluate("localStorage.clear()")       # el puerto se puede repetir: que la siguiente empiece limpia
        self.p.goto("about:blank")

    def _ruta(self, url):
        return "/" + url.split("/", 3)[-1].split("?")[0].split("#")[0]

    def _consola(self, m):
        # el navegador repite en la consola cada respuesta 4xx/5xx: las esperadas no cuentan
        if m.type == "error" and "status of 423" not in m.text and self._ruta((m.location or {}).get("url", "")) not in self.esperados:
            self.errores.append(f"consola: {m.text}")

    def _respuesta(self, r):
        if r.status >= 400 and r.status != PIDE_PIN and self._ruta(r.url) not in self.esperados:
            self.errores.append(f"respuesta {r.status} en {self._ruta(r.url)}")

    def quieta(self):
        falta = self.p.evaluate(ESPERAR_QUIETA, ESPERA_MS)
        if falta:
            self.errores.append(f"la pantalla no termino de cargar: esperando {falta}")

    def tocar(self, selector):
        self.p.locator(selector).first.click()
        self.quieta()

    def escribir(self, selector, texto):
        self.p.locator(selector).first.fill(texto)
        self.quieta()

    def problemas(self):
        """Lo que esta mal en la pantalla de ahora (y lo que fallo para llegar a ella)."""
        malos = self.errores + [f"se sale a lo ancho: {x}" for x in self.p.evaluate(DESBORDES)]
        if self.p.evaluate(BOTONES) > 1:
            malos.append("hay dos botones de Prender o Apagar a la vista")
        malos += self.p.evaluate(REPETIDOS)
        malos += [f"textos: {x}" for x in self.p.evaluate(ENCIMADOS)]
        malos += [f"dos tarjetas pegadas, sin espacio: {x}" for x in self.p.evaluate(PEGADAS)]
        malos += [f"botones: {x}" for x in self.p.evaluate(REGLA_BOTONES)]
        malos += [f"icono que no existe: {x}" for x in self.p.evaluate("[...document.querySelectorAll('svg[data-falta]')].map(s => s.getAttribute('data-falta'))")]
        for linea in self.p.evaluate(TEXTOS).splitlines():
            if BASURA.search(linea):
                malos.append(f"texto roto: {linea.strip()[:120]}")
        return malos

    def texto(self):
        """Lo que dice BlockDeck en la pantalla de ahora, sin lo que viene de fuera (nombres, descripciones de mods)."""
        return self.p.evaluate("""() => { const fuera = [...document.querySelectorAll('[data-no-tr]')], antes = fuera.map(e => e.style.display);
          fuera.forEach(e => { e.style.display = 'none'; });
          const t = document.body.innerText; fuera.forEach((e, i) => { e.style.display = antes[i]; }); return t; }""")

    def capturar(self, ruta):
        """`ruta`.png y, si la pantalla tiene mas para abajo, `ruta`-2.png, `ruta`-3.png..."""
        self.p.mouse.move(0, 0)            # que ningun boton salga resaltado
        tramos = self.p.evaluate(TRAMOS)
        fotos = []
        for i in range(min(9, max(1, tramos))):
            self.p.evaluate("""i => { const c = [...document.querySelectorAll('.contenido, .pantalla-login')].find(x => x.clientHeight);
              if (c) c.scrollTop = i * c.clientHeight; }""", i)
            self.quieta()
            fotos.append(self.p.screenshot(animations="disabled"))
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        nombres = [ruta + (f"-{i + 1}" if i else "") + ".png" for i in range(len(fotos))]
        for nombre, foto in zip(nombres, fotos):
            with open(nombre, "wb") as f:
                f.write(foto)
        for vieja in set(glob.glob(glob.escape(ruta) + "-[0-9].png")) - {os.path.normpath(n) for n in nombres} - set(nombres):
            os.remove(vieja)               # de cuando la pantalla era mas larga


# ---------------------------------------------------------------- comparar dos carpetas de capturas
def _iguales(a, b):
    with open(a, "rb") as x, open(b, "rb") as y:
        if x.read() == y.read():
            return True
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return False              # sin Pillow solo se puede comparar el archivo
    with Image.open(a) as x, Image.open(b) as y:
        return x.size == y.size and ImageChops.difference(x.convert("RGB"), y.convert("RGB")).getbbox() is None


def comparar(a, b):
    """[(captura, "cambio" | "falta en A" | "falta en B")] de dos carpetas de capturas."""
    def lista(carpeta):
        return {os.path.relpath(r, carpeta).replace(os.sep, "/") for r in glob.glob(os.path.join(glob.escape(carpeta), "**", "*.png"), recursive=True)}
    en_a, en_b = lista(a), lista(b)
    if not en_a or not en_b:
        raise ValueError(f"No hay capturas en {b if en_a else a}")
    cambios = [(n, "falta en B") for n in en_a - en_b] + [(n, "falta en A") for n in en_b - en_a]
    cambios += [(n, "cambio") for n in en_a & en_b if not _iguales(os.path.join(a, n), os.path.join(b, n))]
    return sorted(cambios)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Lista las capturas que cambiaron entre dos carpetas.")
    ap.add_argument("--comparar", nargs=2, metavar=("carpetaA", "carpetaB"), required=True)
    try:
        dif = comparar(*ap.parse_args().comparar)
    except ValueError as e:
        sys.exit(str(e))
    for captura, que in dif:
        print(f"{que:10}  {captura}")
    print(f"{len(dif)} capturas distintas" if dif else "Todas las capturas son iguales.")
    sys.exit(1 if dif else 0)
