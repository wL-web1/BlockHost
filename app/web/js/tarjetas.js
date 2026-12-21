/* Inicio a tu gusto: que tarjetas salen y en que orden. Se guarda en esta PC, como la apariencia */
"use strict";

// (id, nombre, si cabe otra al lado). Tu servidor va siempre arriba
const TARJETAS = [["entrar", "Cómo entrar", true], ["jugando", "Jugando ahora", true], ["botones", "Tus botones"],
  ["pasos", "Primeros pasos"], ["pc", "Cómo va la PC"]];

const Tarjetas = {
  leer() {
    let d = {};
    try { d = JSON.parse(localStorage.getItem("inicioTarjetas")) || {}; } catch { /* dañado: lo de siempre */ }
    const ids = TARJETAS.map(t => t[0]), orden = [...new Set(Array.isArray(d.orden) ? d.orden : [])].filter(i => ids.includes(i));
    // una tarjeta nueva (de una version nueva) sale al final
    return { orden: [...orden, ...ids.filter(i => !orden.includes(i))], ocultas: ids.filter(i => Array.isArray(d.ocultas) && d.ocultas.includes(i)) };
  },
  guardar(d) { localStorage.setItem("inicioTarjetas", JSON.stringify(d)); this.acomodar(); },
  // `nodos`: { id: elemento }
  crear(nodos) {
    this.nodos = nodos;
    for (const [id, , media] of TARJETAS) nodos[id].classList.toggle("media", !!media);
    this.caja = el("div", { class: "inicio-tarjetas" });
    this.acomodar();
    return this.caja;
  },
  acomodar() {
    const d = this.leer();
    vaciar(this.caja, d.orden.filter(i => !d.ocultas.includes(i)).map(i => this.nodos[i]));
  },
  mostrar(id) { const d = this.leer(); if (d.ocultas.includes(id)) this.guardar({ ...d, ocultas: d.ocultas.filter(i => i !== id) }); },
  async cambiar() {
    let d = this.leer();
    const filas = el("ul", { class: "lista-filas lista-orden" });
    const pintar = () => vaciar(filas, d.orden.map((id, i) => {
      const nombre = TARJETAS.find(t => t[0] === id)[1], sw = interruptor(!d.ocultas.includes(id), { "aria-label": `Mostrar: ${tr(nombre)}` });
      sw.addEventListener("change", () => { d = { ...d, ocultas: sw.checked ? d.ocultas.filter(x => x !== id) : [...d.ocultas, id] }; });
      return el("li", { class: "fila-item", "data-id": id }, el("div", { class: "fila-item-txt" }, el("span", {}, nombre)),
        moverFila(d.orden, i, nombre, orden => { d = { ...d, orden }; pintar(); }), sw);
    }));
    pintar();
    const r = await modal("Ordenar Inicio", el("div", { class: "columna" }, el("p", { class: "muted" }, "Tu servidor va siempre arriba."), filas),
      [{ texto: "Como venía", clase: "gris", valor: "fabrica" }, { texto: "Cancelar", clase: "gris", valor: null }, { texto: "Guardar", icono: "check", valor: "guardar" }]);
    if (r === "guardar") this.guardar(d);
    else if (r === "fabrica") { localStorage.removeItem("inicioTarjetas"); this.acomodar(); }
  }
};

// Subir y bajar una fila. `poner` recibe la lista ya cambiada y vuelve a pintar; el foco sigue en la misma fila
function moverFila(lista, i, nombre, poner) {
  const mover = (a, clase) => ev => {
    const caja = ev.currentTarget.closest(".lista-orden"), nueva = [...lista];
    nueva.splice(a, 0, ...nueva.splice(i, 1));
    poner(nueva);
    const fila = caja.children[a], b = fila.querySelector(clase);
    (b.disabled ? fila.querySelector(".mover:not(:disabled)") : b).focus();
  };
  const flecha = (a, icono, texto) => {
    const b = botonIco(icono, "mini gris", `${texto}: ${tr(nombre)}`, mover(a, "." + icono));
    b.classList.add("mover", icono);
    b.disabled = a < 0 || a >= lista.length;
    return b;
  };
  return el("div", { class: "grupo-btn" }, flecha(i - 1, "arriba", tr("Subir")), flecha(i + 1, "abajo", tr("Bajar")));
}
