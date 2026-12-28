/* Vista previa: Inicio dibujado en chico, con lo que se va eligiendo en Ajustes > Personalizar. Es una copia de la ventana de verdad dentro
   de un marco aparte: usa el mismo app.css, no corre nada y no se puede tocar por dentro. */
"use strict";

const PREVIA_ANCHO = 1280;          // como en .previa-marco iframe (app.css)
const Previas = {
  vivas: new Set(),
  // `zonas`: las partes cuyas piezas se eligen tocandolas en el dibujo (piezas-editor.js)
  // `nota`: lo que se dice debajo. `tema`: los datos de un tema que no esta puesto (temas.js)
  crear(nota, { tema, zonas } = {}) {
    const marco = el("iframe", { title: "Así queda Inicio", tabindex: "-1", "aria-hidden": "true" }), caja = el("div", { class: "previa-marco" + (zonas ? " se-elige" : "") }, marco);
    const previa = { marco, caja, tema, zonas, nodo: el("div", { class: "previa" }, caja, nota ? el("p", { class: "muted peq" }, nota) : null) };
    previa.mide = new ResizeObserver(() => { this.escalar(previa); if (previa.falta) this.pedir(); });
    previa.mide.observe(caja);
    this.vivas.add(previa);
    return previa.nodo;
  },
  // se ven pocas veces: solo se dibujan las que estan a la vista, y una vez por cambio
  pedir() {
    if (this.pedida || this.probando) return;
    this.pedida = true;
    requestAnimationFrame(() => { this.pedida = false; for (const p of this.vivas) this.pintar(p); });
  },
  soltar(nodo) { for (const p of this.vivas) if (p.nodo === nodo) { p.mide.disconnect(); this.vivas.delete(p); } },
  escalar({ marco, caja }) { marco.style.setProperty("--escala", caja.clientWidth / PREVIA_ANCHO); },
  copia() {
    const app = $("#app").cloneNode(true);
    for (const p of app.querySelectorAll(".pagina")) if (p.id === "pag-inicio") p.classList.add("visible"); else p.remove();
    for (const b of app.querySelectorAll("#menu button")) b.classList.toggle("activo", b.dataset.pag === "inicio");
    app.querySelector(".principal").className = "principal con-hero";
    app.querySelector("#tituloPag").textContent = tr("Inicio");
    app.classList.remove("oculto");
    return app;
  },
  pintar(previa) {
    previa.falta = !previa.caja.isConnected || !previa.caja.checkVisibility();          // todavia no se ve: se dibuja al salir
    if (previa.falta) return;
    if (!previa.tema) return this.dibujar(previa);
    const firma = Gustos.temaDeAhora() + Apariencia.de("letra") + Gustos.de("movimiento");          // un tema guardado no cambia: se dibuja una vez
    if (previa.hecho === firma) return;
    previa.hecho = firma;
    Temas.probar(previa.tema, () => this.dibujar(previa));
  },
  dibujar(previa) {
    const doc = previa.marco.contentDocument;
    if (!doc.querySelector("link")) {
      const hoja = doc.createElement("link");
      hoja.rel = "stylesheet"; hoja.href = "/app.css";
      doc.head.append(hoja);
      doc.addEventListener("click", ev => {
        ev.preventDefault(); ev.stopPropagation();
        const pieza = previa.zonas && ev.target.closest("[data-pieza]");
        if (pieza) EditorPiezas.elegirDelDibujo(pieza.dataset.pieza, previa.zonas);
      }, true);
    }
    doc.documentElement.lang = document.documentElement.lang;
    const cuerpo = doc.body, de = document.body;
    cuerpo.className = de.className;
    for (const k of Object.keys(cuerpo.dataset)) delete cuerpo.dataset[k];
    Object.assign(cuerpo.dataset, de.dataset);
    cuerpo.style.cssText = de.style.cssText;
    cuerpo.classList.add("en-previa");
    const copia = this.copia();
    IDIOMAS.traducirArbol(copia);
    cuerpo.replaceChildren(copia, HojaIconos.copia());
    if (previa.zonas) {
      cuerpo.classList.add("se-elige");
      const elegida = EditorPiezas.elegida && previa.zonas.includes(EditorPiezas.elegida.split("/")[0]) && cuerpo.querySelector(`[data-pieza="${EditorPiezas.elegida}"]`);
      if (elegida) elegida.classList.add("elegida");
    }
    this.escalar(previa);
  }
};
Gustos.alCambiar.push(() => Previas.pedir());
Apariencia.alCambiar.push(() => Previas.pedir());
alCambiarTema.push(() => Previas.pedir());
