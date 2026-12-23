/* Vista previa: Inicio dibujado en chico, con lo que se va eligiendo en Ajustes > Personalizar. Es una copia de la ventana de verdad dentro
   de un marco aparte: usa el mismo app.css, no corre nada y no se puede tocar por dentro. */
"use strict";

const PREVIA_ANCHO = 1280;          // como en .previa-marco iframe (app.css)
const Previas = {
  vivas: new Set(),
  // `nota`: lo que se dice debajo. `poner(cuerpo)`: cambios solo de esta vista (un tema que todavia no se acepto)
  crear(nota, poner) {
    const marco = el("iframe", { title: "Así queda Inicio", tabindex: "-1", "aria-hidden": "true" }), caja = el("div", { class: "previa-marco" }, marco);
    const previa = { marco, caja, poner, nodo: el("div", { class: "previa" }, caja, nota ? el("p", { class: "muted peq" }, nota) : null) };
    previa.mide = new ResizeObserver(() => this.escalar(previa));
    previa.mide.observe(caja);
    this.vivas.add(previa);
    return previa.nodo;
  },
  // se ven pocas veces: solo se dibujan las que estan a la vista, y una vez por cambio
  pedir() {
    if (this.pedida) return;
    this.pedida = true;
    requestAnimationFrame(() => { this.pedida = false; for (const p of this.vivas) this.pintar(p); });
  },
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
    if (!previa.caja.isConnected || !previa.caja.checkVisibility()) return;
    const doc = previa.marco.contentDocument;
    if (!doc.querySelector("link")) {
      const hoja = doc.createElement("link");
      hoja.rel = "stylesheet"; hoja.href = "/app.css";
      doc.head.append(hoja);
      doc.addEventListener("click", ev => ev.preventDefault(), true);
    }
    doc.documentElement.lang = document.documentElement.lang;
    const cuerpo = doc.body, de = document.body;
    cuerpo.className = de.className;
    for (const k of Object.keys(cuerpo.dataset)) delete cuerpo.dataset[k];
    Object.assign(cuerpo.dataset, de.dataset);
    cuerpo.style.cssText = de.style.cssText;
    cuerpo.classList.add("en-previa");
    cuerpo.replaceChildren(this.copia());
    if (previa.poner) previa.poner(cuerpo);
    this.escalar(previa);
  }
};
Gustos.alCambiar.push(() => Previas.pedir());
Apariencia.alCambiar.push(() => Previas.pedir());
alCambiarTema.push(() => Previas.pedir());
