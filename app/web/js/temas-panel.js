/* La pestaña Temas de Ajustes > Personalizar, y los botones por revisar que llegaron con un tema (temas.js) */
"use strict";

Object.assign(Temas, {
  panel() {
    const [traer, entrada] = campoArchivo(".blocktheme,.json,application/json", "Traer un tema", "carpeta", (f, b) => this.traer(f, b));
    this.cajaPuesto = el("div", { class: "tema-puesto" }); this.cajaLista = el("div", { class: "temas-lista" }); this.previas = [];
    const nodos = [el("section", { class: "tarjeta" }, h3(0, 0, "El que tienes puesto"), this.cajaPuesto, segGustos("modo", "Este tema es para"),
      el("p", { class: "muted" }, "¿Te pasaron un archivo .blocktheme? Tráelo. ¿Quieres compartir el tuyo? Guárdalo."),
      el("div", { class: "pie-cat" }, traer, entrada, el("span", { class: "espacio" }), boton("Guardar en un archivo", "descarga", "", () => this.guardar()))),
    el("div", { class: "columna" }, el("h3", { class: "sub-seccion" }, "Elige un tema"), this.cajaLista)];
    Gustos.alCambiar.push(() => this.pintar());
    return nodos;
  },
  alCambiar() { this.pintar(); this.pintarRevisar(); },
  // se vuelve a dibujar solo si cambio la lista o cual esta puesto
  pintar() {
    if (!this.cajaLista || !this.cajaLista.isConnected) return;
    const lista = this.lista(), puesto = this.puesto(), antes = this.antes(), n = soyDueno() ? this.porRevisar().length : 0, cual = puesto ? lista.findIndex(t => t.nombre === puesto.nombre && t.autor === puesto.autor && !!t.listo === !!puesto.listo) : -1;
    const firma = JSON.stringify([lista.map(t => [t.nombre, t.autor, t.datos.gustos, t.datos.piezas, t.datos.apariencia]), cual, antes && antes.nombre, n]);
    if (firma === this.firma) return Previas.pedir();          // si se armo sin estar a la vista, los dibujos faltan
    this.firma = firma;
    vaciar(this.cajaPuesto, el("div", { class: "fila-item-txt" }, puesto ? el("b", { "data-tema": "puesto", "data-no-tr": "" }, this.nombre(puesto)) : el("b", { "data-tema": "puesto" }, "El tuyo, sin guardar")),
      n ? boton(n === 1 ? "1 botón por revisar" : `${n} botones por revisar`, "alerta", "gris mini", () => irA("ajustes/botones")) : null,
      antes ? boton(antes.nombre ? el("span", {}, "Volver a", " ", crudo(antes.nombre)) : "Volver a lo que tenías", "deshacer", "gris mini", () => this.volver()) : null);
    this.previas.forEach(p => Previas.soltar(p));
    this.previas = lista.map(t => Previas.crear(null, { tema: t.datos }));
    vaciar(this.cajaLista, lista.map((t, i) => el("div", { class: "tema-op" + (i === cual ? " puesto" : "") }, this.previas[i],
      el("div", { class: "fila-item-txt" }, el("b", { "data-no-tr": "" }, this.nombre(t)), el("span", { class: "muted peq" }, t.fabrica ? "Como viene de fábrica" : t.listo ? "Viene con BlockDeck" : t.autor ? el("span", {}, "De", " ", crudo(t.autor)) : "Tuyo")),
      el("div", { class: "pie-cat" }, t.fabrica || t.listo ? null : botonIco("basura", "mini rojo", `${tr("Quitar el tema")}: ${t.nombre}`, () => this.quitar(t)), el("span", { class: "espacio" }),
        i === cual ? el("span", { class: "pill ok" }, "Puesto") : this.botonUsar(t)))));
    Previas.pedir();
  },
  botonUsar(t) {
    const b = boton("Usar", null, "gris mini", () => this.usarDeLaLista(t));
    b.setAttribute("aria-label", `${tr("Usar")}: ${this.nombre(t)}`);
    return b;
  },
  usarDeLaLista(t) {
    try { this.usar(t, { anotarlo: false, suyos: t.fabrica ? { letra: null, movimiento: null, fondoImagen: null } : {} }); }
    catch (e) { aviso(e.name === "QuotaExceededError" ? "No queda lugar en esta PC. No cambié nada." : e.message, "mal"); }
  },
  // ---------------------------------------------------------- dentro de "Tus botones": lo que trajo un tema y el dueño aun no acepta
  cajaRevisar() { this.revisar = el("div", { class: "columna oculto" }); this.pintarRevisar(); return this.revisar; },
  pintarRevisar() {
    if (!this.revisar) return;
    const l = this.porRevisar();
    this.revisar.classList.toggle("oculto", !l.length);
    vaciar(this.revisar, l.length ? [el("h4", {}, "Botones por revisar"),
      el("p", { class: "muted" }, "Llegaron con un tema. Están apagados hasta que aceptes cada uno. Al tocarlos, mandan este comando a tu servidor."),
      el("div", {}, l.map(b => { const riesgo = riesgoComando(b.comando); return el("div", { class: "por-revisar" },
        el("div", { class: "fila-item-txt" }, el("b", { "data-no-tr": "" }, b.nombre), el("span", { class: "muted peq", "data-no-tr": "" }, b.tema)), el("code", { class: "comando-tema", "data-no-tr": "" }, b.comando),
        el("div", { class: "grupo-btn" }, boton("Quitar", "basura", "rojo mini", () => this.quitarBoton(b)), boton("Aceptar el botón", "check", "gris mini", () => this.aceptarBoton(b))),
        riesgo ? el("p", { class: "riesgo-comando peq" }, el("b", {}, "Cuidado:"), " ", el("span", {}, riesgo)) : null); }))] : null);
  }
});
