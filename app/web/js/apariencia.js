/* Apariencia: color, tamaño de letra, espacio y brillo. Se guarda en esta PC, como el tema y el idioma.
   Cada una es un data-... en <body> que cambia tokens de app.css; lo normal no pone nada, asi se ve como siempre. */
"use strict";

const OPCIONES_APARIENCIA = {
  acento: [["celeste", "Celeste"], ["turquesa", "Turquesa"], ["verde", "Verde"], ["morado", "Morado"], ["rosa", "Rosa"], ["naranja", "Naranja"]],
  letra: [["normal", "Normal"], ["grande", "Grande"], ["enorme", "Muy grande"]],
  espacio: [["junto", "Poco"], ["normal", "Normal"], ["amplio", "Mucho"]],
  aero: [["nada", "Nada"], ["suave", "Suave"], ["mas", "Más"]]
};
const Apariencia = {
  normal: { acento: "celeste", letra: "normal", espacio: "normal", aero: "suave" },
  alCambiar: [],
  de(clave) {
    const v = localStorage.getItem(clave);
    return OPCIONES_APARIENCIA[clave].some(([x]) => x === v) ? v : this.normal[clave];
  },
  esNormal() { return Object.keys(this.normal).every(c => this.de(c) === this.normal[c]); },
  aplicar() {
    for (const c of Object.keys(this.normal)) {
      const v = this.de(c);
      if (v === this.normal[c]) delete document.body.dataset[c]; else document.body.dataset[c] = v;
    }
    this.alCambiar.forEach(f => f());
  },
  poner(clave, v) {
    if (v === this.normal[clave]) localStorage.removeItem(clave); else localStorage.setItem(clave, v);
    this.aplicar();
  },
  volver() { for (const c of Object.keys(this.normal)) localStorage.removeItem(c); this.aplicar(); }
};
Apariencia.aplicar();

// circulos de color. `opciones`: [valor, nombre]; el circulo toma su color de [data-acento] en app.css
const muestraColor = (v, nombre, alTocar) => el("button", { type: "button", class: "muestra", "data-valor": v, "data-acento": v, title: nombre, "aria-label": nombre, onclick: alTocar }, ico("check"));
function grupoApariencia(clave, etiqueta) {
  const lista = OPCIONES_APARIENCIA[clave], tocar = v => () => Apariencia.poner(clave, v);
  const caja = el("div", { class: clave === "acento" ? "muestras" : "segmentos", role: "group", "aria-label": etiqueta, "data-clave": clave },
    lista.map(([v, t]) => clave === "acento" ? muestraColor(v, t, tocar(v)) : el("button", { type: "button", class: "segmento", "data-valor": v, onclick: tocar(v) }, t)));
  const marcar = () => marcarUno(caja, [...caja.children].find(b => b.dataset.valor === Apariencia.de(clave)));
  Apariencia.alCambiar.push(marcar); marcar();
  return control(etiqueta, caja, "div");
}
// un pedacito de la app para ver el cambio: es un dibujo, no se toca
const muestraApariencia = () => el("section", { class: "tarjeta" },
  h3(0, 0, "Así se ve", el("span", { class: "pill ok" }, "Prendido")),
  el("div", { class: "lista-filas", "aria-hidden": "true" }, el("div", { class: "fila-item" }, orbe("cubo"),
    el("div", { class: "fila-item-txt" }, el("b", {}, "Mi servidor"), el("span", { class: "muted peq" }, "3 amigos jugando ahora")))),
  el("div", { class: "barra-p", "aria-hidden": "true" }, el("i", { p: 60 })));
function panelApariencia(tema) {
  const volver = boton("Volver a lo normal", "deshacer", "gris", () => Apariencia.volver());
  const marcar = () => { volver.disabled = Apariencia.esNormal(); };
  Apariencia.alCambiar.push(marcar); marcar();
  return [el("div", { class: "ajustes-rejilla" }, control("Tema", tema, "div"), control("Idioma / Language", selectorIdioma(), "div"),
      grupoApariencia("acento", "Color"), grupoApariencia("letra", "Tamaño de letra"),
      grupoApariencia("espacio", "Espacio entre cosas"), grupoApariencia("aero", "Brillo y cielo")),
    muestraApariencia(),
    el("p", { class: "muted peq" }, `Automático usa el idioma de esta PC (${IDIOMAS.nombres[IDIOMAS.delDispositivo()]}).`),
    pie(volver)];
}
