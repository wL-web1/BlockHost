/* La lista de piezas de Ajustes > Personalizar: se arrastran con el raton o con las flechas del teclado, y al tocar una se abre lo demas
   (tamaño, pasar a otra parte, quitar). Sirve igual para Inicio, la barra de arriba, la franja de abajo y el menu. */
"use strict";

const TITULOS_AGREGAR = { inicio: "Agregar a Inicio", arriba: "Agregar a la barra de arriba", abajo: "Agregar a la franja de abajo" };

const EditorPiezas = {
  elegida: null, lleva: null,          // "zona/id"
  // lo que se ve en la lista de una zona: lo que no tendria nada que mostrar en este servidor no se ensena, pero no se pierde
  visibles(zona) { return zona === "menu" ? Gustos.menuOrden() : Piezas.leer()[zona].filter(x => zona !== "inicio" || Tarjetas.seEdita(x[0])).map(idPieza); },
  ordenar(zona, ids) {
    if (zona === "menu") return Gustos.poner({ menuOrden: ids });
    const todas = Piezas.leer()[zona], de = id => todas.find(x => idPieza(x) === id);
    Piezas.poner(zona, [...ids.map(de), ...todas.filter(x => !ids.includes(idPieza(x)))]);
  },
  elegir(cual) {
    this.elegida = this.elegida === cual ? null : cual;
    Gustos.alCambiar.forEach(f => f());
  },
  // tocada en el dibujo: se abre su fila y se va a ella
  elegirDelDibujo(cual, zonas) {
    const [zona, id] = cual.split("/"), fila = () => this.parte(zona, id, "nombre");
    if (!zonas.includes(zona) || !fila()) return;
    this.elegida = cual;
    Gustos.alCambiar.forEach(f => f());
    fila().scrollIntoView({ block: "nearest" }); fila().focus({ preventScroll: true });
  },
  // de una fila, su asa o su nombre
  parte(zona, id, clase) { const li = [...document.querySelectorAll(".piezas .fila-item")].find(x => x.dataset.id === id && x.parentNode.dataset.zona === zona); return li && li.querySelector("." + clase); },
  lista(zona) {
    const ul = el("ul", { class: "lista-filas lista-orden lista-gustos piezas", "data-zona": zona });
    const pintar = () => this.pintar(ul, zona);
    Gustos.alCambiar.push(pintar); pintar();
    this.recibir(ul, zona);
    return ul;
  },
  pintar(ul, zona) {
    const ids = this.visibles(zona);
    vaciar(ul, ids.length ? ids.map((id, i) => this.fila(zona, id, i, ids)) : el("li", { class: "muted" }, "Nada por aquí. Agrega una pieza."),
      zona === "menu" ? this.filaAyuda() : null);
  },
  datosDe(zona, id) {
    if (zona === "menu") { const [, icono, nombre, clase] = SECCIONES.find(s => s && s[0] === id); return { nombre, icono, clase, tamanos: [], otras: [] }; }
    const [nombre, icono, zonas, tamanos, , clase] = PIEZAS[id];
    return { nombre, icono, clase, tamanos: zona === "inicio" ? tamanos : [], otras: zonas.filter(z => z !== zona) };
  },
  fila(zona, id, i, ids) {
    const cual = `${zona}/${id}`, abierta = this.elegida === cual, d = this.datosDe(zona, id), tam = zona === "inicio" ? Piezas.leer().inicio.find(x => x[0] === id)[1] : 0;
    const asa = el("button", { type: "button", class: "asa", title: "Arrastra para mover, o usa las flechas", "aria-label": `${tr("Mover")}: ${tr(d.nombre)}`, onkeydown: ev => this.flechas(ev, zona, id), onclick: () => this.elegir(cual) }, el("i"));
    const nombre = el("button", { type: "button", class: "nombre", "aria-expanded": String(abierta), onclick: () => this.elegir(cual) }, ico(d.icono), el("span", {}, d.nombre));
    const li = el("li", { class: ("fila-item " + (abierta ? "elegida " : "") + (d.clase || "")).trim(), "data-id": id, draggable: "true" }, asa, nombre,
      zona === "menu" ? this.verEnMenu(id, d.nombre) : !abierta && d.tamanos.length > 1 ? el("span", { class: "muted peq" }, TAMANOS_PIEZA.find(([t]) => t === tam)[1]) : null,
      abierta ? this.detalle(zona, id, i, ids, d, tam) : null);
    li.addEventListener("dragstart", ev => { this.lleva = cual; ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", cual); li.classList.add("llevando"); });
    li.addEventListener("dragend", () => { this.lleva = null; li.classList.remove("llevando"); this.marcarDestino(null); });
    return li;
  },
  detalle(zona, id, i, ids, d, tam) {
    const tamanos = d.tamanos.length > 1 ? el("div", { class: "segmentos", role: "group", "aria-label": `${tr("Tamaño")}: ${tr(d.nombre)}` },
      TAMANOS_PIEZA.filter(([t]) => d.tamanos.includes(t)).map(([t, texto]) => el("button", { type: "button", class: "segmento", "data-valor": t, onclick: () => Piezas.tamano(id, t) }, texto))) : null;
    if (tamanos) marcarUno(tamanos, tamanos.querySelector(`[data-valor="${tam}"]`));
    const otras = d.otras.length ? el("div", { class: "grupo-btn" }, d.otras.map(o => { const b = boton(ZONAS_PIEZA[o], null, "gris mini", () => this.pasar(id, zona, o)); b.dataset.pasar = o; return b; })) : null;
    return el("div", { class: "pieza-mas" }, tamanos ? [el("span", {}, "Tamaño"), tamanos] : null, otras ? [el("span", {}, "Pasar a"), otras] : null,
      el("div", { class: "pie-pieza" }, zona === "menu" ? el("span") : boton("Quitar", "x", "rojo mini", () => this.quitar(zona, id)),
        moverFila(ids, i, d.nombre, nueva => this.ordenar(zona, nueva))));
  },
  pasar(id, de, a) {
    this.elegida = `${a}/${id}`;
    Piezas.pasar(id, de, a);
    decir(`${tr(PIEZAS[id][0])}: ${tr(ZONAS_PIEZA[a])}`);
    const n = this.parte(a, id, "nombre");
    if (n) n.focus();
  },
  quitar(zona, id) {
    const antes = Piezas.leer(), i = this.visibles(zona).indexOf(id);
    this.elegida = null;
    Piezas.quitar(zona, id);
    const filas = [...document.querySelectorAll(".piezas .nombre")].filter(n => n.closest(".piezas").dataset.zona === zona), cerca = filas[Math.min(i, filas.length - 1)] || $(`[data-agregar=${zona}]`);
    if (cerca) cerca.focus();
    const a = aviso(`${tr("Quitaste")}: ${tr(PIEZAS[id][0])}`);
    a.append(boton("Deshacer", "deshacer", "mini gris", () => { cerrarAviso(a); Piezas.poner(zona, antes[zona]); }));
  },
  // ---------------------------------------------------------- mover
  flechas(ev, zona, id) {
    const salto = { ArrowUp: -1, ArrowDown: 1 }[ev.key], ids = this.visibles(zona), i = ids.indexOf(id), a = i + salto;
    if (!salto) return;
    ev.preventDefault();
    if (a < 0 || a >= ids.length) return;
    ids.splice(a, 0, ...ids.splice(i, 1));
    this.ordenar(zona, ids);
    this.parte(zona, id, "asa").focus();
    decir(`${tr(this.datosDe(zona, id).nombre)}: ${a + 1} / ${ids.length}`);
  },
  puedeCaer(zona) { if (!this.lleva) return false; const [de, id] = this.lleva.split("/"); return de === zona || de !== "menu" && zona !== "menu" && cabePieza(zona, id); },
  marcarDestino(li) { for (const x of document.querySelectorAll(".piezas .aqui")) x.classList.remove("aqui"); if (li) li.classList.add("aqui"); },
  recibir(ul, zona) {
    ul.addEventListener("dragover", ev => { if (this.puedeCaer(zona)) { ev.preventDefault(); this.marcarDestino(ev.target.closest("li")); } });
    ul.addEventListener("drop", ev => {
      if (!this.puedeCaer(zona)) return;
      ev.preventDefault();
      const [de, id] = this.lleva.split("/"), sobre = ev.target.closest(".fila-item"), antes = sobre ? sobre.dataset.id : null;
      this.lleva = null;
      if (antes === id) return this.marcarDestino(null);
      if (de !== zona) return Piezas.pasar(id, de, zona, antes);
      const ids = this.visibles(zona), i = ids.indexOf(id), a = ids.includes(antes) ? ids.indexOf(antes) : ids.length - 1;
      ids.splice(a, 0, ...ids.splice(i, 1));
      this.ordenar(zona, ids);
    });
  },
  // ---------------------------------------------------------- el menu: sus secciones no se quitan, se esconden
  verEnMenu(id, nombre) {
    const ocultas = Gustos.de("menuOcultas");
    return interruptorGusto(!ocultas.includes(id), `${tr("Mostrar en el menú")}: ${tr(nombre)}`, si => Gustos.poner({ menuOcultas: si ? ocultas.filter(x => x !== id) : [...ocultas, id] }));
  },
  filaAyuda() { const { icono, nombre } = this.datosDe("menu", "ayuda"); return el("li", { class: "fila-item fija", "data-id": "ayuda" }, el("span", { class: "nombre" }, ico(icono), el("span", {}, nombre)), this.verEnMenu("ayuda", nombre)); },
  // ---------------------------------------------------------- agregar
  botonAgregar(zona) { const b = boton("Agregar", "mas", "gris mini", () => this.agregar(zona)); b.dataset.agregar = zona; return b; },
  async agregar(zona) {
    const grupos = {}, caja = el("div", { class: "columna" });
    for (const [id, p] of Object.entries(PIEZAS)) if (p[2].includes(zona) && (zona !== "inicio" || Tarjetas.hayAlgo(id))) (grupos[p[4]] ??= []).push(id);
    const pintar = () => {
      const puestas = zona === "inicio" ? this.visibles(zona) : Piezas.ids(zona);
      vaciar(caja, Object.entries(grupos).map(([g, ids]) => el("section", { class: "catalogo-grupo" }, el("h3", {}, g), el("div", { class: "catalogo" }, ids.map(id => {
        const [nombre, icono, , , , clase] = PIEZAS[id], ya = puestas.includes(id);
        const b = boton(nombre, icono, `gris ${clase || ""}`.trim(), () => { if (id === "pasos") { Guia.volverPasos(); Tarjetas.avisar(); } Piezas.agregar(zona, id); pintar(); });
        b.dataset.piezaNueva = id; b.disabled = ya;
        if (ya) { b.append(ico("check", "ya")); b.setAttribute("aria-label", `${tr(nombre)}: ${tr("Ya está")}`); }
        return b;
      })))));
    };
    pintar();
    await modal(TITULOS_AGREGAR[zona], caja, [{ texto: "Cerrar", valor: true }]);
  }
};
