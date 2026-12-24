/* Las dos formas de una seccion: con grupos (se elige uno y adentro esta todo lo de ese tema) o con pestanas */
"use strict";

const botonGrande = (icono, titulo, detalle, clase, fn) => el("button", { type: "button", class: "ctl ctl-boton " + (clase || ""), onclick: fn },
  el("span", { class: "ctl-etq" }, ico(icono), el("span", {}, el("b", {}, titulo), el("span", { class: "muted peq" }, detalle))), ico("flecha", "categoria-flecha"));

// Lo que se hace poco con una cosa (un mundo, un respaldo): un solo boton "Opciones" y adentro cada una con su nombre, en vez de una fila de
// iconos. `opciones`: [icono, titulo, detalle, clase, fn]; null no sale
function botonOpciones(nombre, opciones, clase) {
  const b = boton("Opciones", "puntos", "mini gris " + (clase || ""), async () => {
    const hay = opciones.filter(Boolean);
    const cual = await modal(crudo(nombre), el("div", { class: "columna" }, hay.map(([icono, titulo, detalle, suya], i) => botonGrande(icono, titulo, detalle, suya, () => $("#modal").cerrar(i)))),
      [{ texto: "Cerrar", clase: "gris", valor: null }]);
    if (typeof cual === "number") await hay[cual][4]();
  });
  b.setAttribute("aria-label", `${tr("Opciones")}: ${nombre}`);
  return b;
}

// La pagina da `piezas()`: id -> { titulo, clase, nodos, cargar, cada }. En que grupo va cada una lo dice GRUPOS (mapa.js).
const PaginaGrupos = {
  cat: null,
  armar(r, arriba) {
    this.estado = el("div"); this.salida = nuevaSalida(); this.leidas = new Set();
    this.lista = this.piezas(); this.grupos = GRUPOS[this.nombre];
    for (const [id, p] of Object.entries(this.lista)) p.nodo = el("section", { class: ("cat-panel pieza " + (p.clase || "")).trim(), "data-cat": id }, p.titulo ? el("h3", { class: "sub-seccion" }, p.titulo) : null, p.nodos);
    const comunes = suyas => suyas.filter(p => !this.lista[p].avanzada), avanzadas = suyas => suyas.filter(p => this.lista[p].avanzada);
    this.pest = {}; this.filasPest = {};
    for (const [g, , titulo] of this.grupos) if (PESTANAS_GRUPO[g]) {
      this.filasPest[g] = pestanas(PESTANAS_GRUPO[g], v => { this.elegirPestana(g, v); programar(); }, titulo);
      this.elegirPestana(g, sessionStorage.getItem("pestana-grupo-" + g));
    }
    this.cajas = Object.fromEntries(this.grupos.map(([g, , , , suyas]) => [g, el("div", { class: "vista-cat oculto", "data-grupo": g }, this.filasPest[g] ? barraPag(this.filasPest[g]) : null, comunes(suyas).map(p => this.lista[p].nodo),
      avanzadas(suyas).length ? masOpciones(avanzadas(suyas).map(p => this.lista[p].nodo)) : null)]));
    this.rejilla = el("div", { class: "categorias" }, this.grupos.map(([g, icono, titulo, texto]) => el("button", { type: "button", class: "categoria", "data-cat": g, onclick: () => this.abrir(g) },
      el("span", { class: "categoria-ico" }, ico(icono)), el("span", { class: "categoria-txt" }, el("b", {}, titulo), el("span", {}, texto)), ico("flecha", "categoria-flecha"))));
    this.titulo = el("h2", { class: "sub-titulo" });
    this.vistaCat = el("div", { class: "vista-cat oculto" }, el("div", { class: "sub-cab" }, boton("Volver", "volver", "gris", () => this.abrir(null)), this.titulo),
      this.estado, Object.values(this.cajas), resultado(this.salida));
    this.menuCat = el("div", {}, arriba, this.rejilla);
    vaciar(r, this.menuCat, this.vistaCat);
    if (!this.escuchaEsc) {             // armar otra vez no suma otro: se escucha una sola vez por pagina
      this.escuchaEsc = true;
      document.addEventListener("keydown", ev => {
        if (ev.key === "Escape" && actual === this.nombre && this.cat && $("#cubiertaModal").classList.contains("oculto")) { this.abrir(null); ev.preventDefault(); }
      });
    }
    this.repasar();
    this.abrir(sessionStorage.getItem("grupo-" + this.nombre), true, true);
  },
  elegirPestana(g, v) {
    const defs = PESTANAS_GRUPO[g];
    if (!defs.some(d => d[0] === v)) v = defs[0][0];
    this.pest[g] = v; this.filasPest[g].marcar(v);
    sessionStorage.setItem("pestana-grupo-" + g, v);
    for (const [t, , suyas] of defs) for (const p of suyas) this.lista[p].nodo.classList.toggle("otra-pestana", t !== v);
    if (this.cajas) this.repasar();
  },
  // las que esta persona puede ver; con pestanas, tambien las de las otras
  seVe(p) {
    const n = this.lista[p].nodo, tapada = n.classList.contains("otra-pestana");
    n.classList.remove("otra-pestana");
    const si = getComputedStyle(n).display !== "none";
    n.classList.toggle("otra-pestana", tapada);
    return si;
  },
  todasVisibles(g) { return (this.grupos.find(x => x[0] === g) || [])[4].filter(p => this.seVe(p)); },
  visibles(g) { return this.todasVisibles(g).filter(p => !this.lista[p].nodo.classList.contains("otra-pestana")); },
  // segun el permiso, la PC y el modo: un grupo sin nada adentro no sale, y con una sola pieza su titulo sobra
  repasar() {
    for (const [g, , , , suyas] of this.grupos) {
      const vistas = this.visibles(g), quedan = vistas.length;
      for (const p of suyas) this.lista[p].nodo.classList.toggle("primera", p === vistas[0]);
      const mas = this.cajas[g].querySelector(".mas-opciones");
      if (mas) mas.classList.toggle("oculto", !vistas.some(p => this.lista[p].avanzada));
      this.rejilla.querySelector(`[data-cat=${g}]`).classList.toggle("oculto", !quedan && !this.todasVisibles(g).length);
      this.cajas[g].classList.toggle("una-pieza", quedan === 1);
    }
  },
  alEntrar() { this.leidas.clear(); this.repasar(); if (this.cat && !this.todasVisibles(this.cat).length) this.abrir(null, true); },
  // `v`: un grupo, o una pieza (se abre su grupo y se baja hasta ella)
  abrir(v, sinCargar, alArmar) {
    const pieza = !this.cajas[v] && this.lista[v] ? v : null, g = pieza ? this.grupos.find(x => x[4].includes(pieza))[0] : this.cajas[v] ? v : null;
    const antes = this.cat; this.cat = g; this.leidas.clear();
    if (pieza && this.lista[pieza].avanzada) this.lista[pieza].nodo.closest("details").open = true;
    for (const p of Object.values(this.lista)) p.nodo.classList.remove("oculto");
    const mostrar = pieza || (alArmar ? null : v);          // al entrar al grupo, la primera pestana; al abrir BlockDeck, la que estaba
    if (mostrar && PESTANAS_GRUPO[g]) this.elegirPestana(g, (PESTANAS_GRUPO[g].find(d => d[2].includes(mostrar)) || PESTANAS_GRUPO[g][0])[0]);
    this.repasar();
    if (g) sessionStorage.setItem("grupo-" + this.nombre, g); else sessionStorage.removeItem("grupo-" + this.nombre);
    this.menuCat.classList.toggle("oculto", !!g); this.vistaCat.classList.toggle("oculto", !g);
    if (antes !== g && !sinCargar) animarEntrada(g ? this.vistaCat : this.menuCat, g ? "entra-der" : "entra-izq");
    for (const [k, c] of Object.entries(this.cajas)) c.classList.toggle("oculto", k !== g);
    this.titulo.textContent = g ? tr(this.grupos.find(x => x[0] === g)[2]) : "";
    if (antes !== g) $(".contenido").scrollTop = 0;
    if (!sinCargar && actual === this.nombre) {
      programar().then(() => { if (pieza && this.cat === g && this.visibles(g)[0] !== pieza) this.lista[pieza].nodo.scrollIntoView({ block: "start" }); });
      if (g) this.vistaCat.querySelector(".sub-cab .btn").focus();
      else if (antes) this.rejilla.querySelector(`[data-cat=${antes}]`).focus();
    } else if (pieza) this.alLlegar = pieza;
  },
  cada() { const vivas = this.cat ? this.visibles(this.cat).map(p => this.lista[p].cada).filter(Boolean) : []; return vivas.length ? vivas[0]() : null; },
  // las que cambian solas se leen en cada vuelta; las demas, al entrar: leerlas otra vez borraria lo que se esta escribiendo
  async cargar() {
    if (!this.cat) return;
    const suyas = this.visibles(this.cat), viva = suyas.some(p => this.lista[p].cada);
    const toca = suyas.filter(p => this.lista[p].cargar && (!viva || this.lista[p].cada || !this.leidas.has(p)));
    for (const p of toca) this.leidas.add(p);
    await Promise.all(toca.map(p => this.lista[p].cargar()));
    if (this.alLlegar) { const p = this.alLlegar; this.alLlegar = null; if (this.visibles(this.cat)[0] !== p) this.lista[p].nodo.scrollIntoView({ block: "start" }); }
  }
};

// al cambiar de modo, de permiso o de servidor cambia lo que se ve
const repasarGrupos = () => { PAGINAS.ajustes.alEntrar(); };

// `defs`: (id de la subpagina, nombre). Cada subpagina es una pagina de definir() dentro de #pag-<id>
const paginaPestanas = (defs, etiqueta) => ({
  cada: null, tab: defs[0][0],
  crear(r) {
    this.tabs = pestanas(defs, v => this.abrir(v), etiqueta, v => "pag-" + v);
    r.prepend(barraPag(this.tabs));
    if (this.alCrear) this.alCrear();
    this.abrir(sessionStorage.getItem("pestana-" + this.nombre), true);
  },
  abrir(v, sinCargar) {
    if (!defs.some(d => d[0] === v)) v = defs[0][0];
    const cambio = this.tab !== v; this.tab = v;
    sessionStorage.setItem("pestana-" + this.nombre, v);
    this.tabs.marcar(v);
    for (const [k] of defs) $("#pag-" + k).classList.toggle("visible", k === v);
    if (!sinCargar && cambio && actual === this.nombre) programar();
  },
  cargar() { return PAGINAS[this.tab].cargar(); }
});
