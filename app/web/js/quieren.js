/* "Quiere entrar": alguien que no esta en la lista blanca lo intento. Sale en cualquier pantalla y un toque lo deja pasar.
   Los nombres vienen de desconocidos: solo se ensenan los que pueden ser de Minecraft, y siempre como texto. */
"use strict";

const QUIEREN_A_LA_VISTA = 3, QUIEREN_CALLA_MS = 24 * 3600000, QUIEREN_CALLA_TODOS_MS = 3600000;
const Quieren = {
  firma: "",
  puede: () => miPermiso() !== "mirar",
  // el informe de esa PC ya trae quien quiso entrar (un BlockHost anterior no)
  sabe(e) { return this.puede() && !!((e || {}).minecraft || {}).quieren; },
  guardado() { try { return JSON.parse(localStorage.getItem(Marca.clave("quieren"))) || {}; } catch { return {}; } },
  guardar(g) { localStorage.setItem(Marca.clave("quieren"), JSON.stringify(g)); },
  // "Ahora no" vale un dia para ese nombre; "Ahora no a todos", para lo que ya paso y la hora que sigue
  callados(q) {
    const ahora = Date.now(), { no = {}, todos = 0 } = this.guardado();
    return (q.lista || []).filter(x => /^\.?\w{1,16}$/.test(x.nombre) && !(ahora - no[x.nombre.toLowerCase()] < QUIEREN_CALLA_MS)
      && ahora - x.hace_s * 1000 > todos + QUIEREN_CALLA_TODOS_MS);
  },
  mirar(e) {
    if (!this.sabe(e)) return this.poner([], 0);
    const q = e.minecraft.quieren, lista = this.callados(q);
    this.poner(lista, lista.length && lista.length === q.lista.length ? q.total : lista.length);
  },
  poner(lista, total) {
    this.lista = lista; this.total = total;
    const firma = JSON.stringify([Marca.clave("quieren"), lista.slice(0, QUIEREN_A_LA_VISTA).map(x => x.nombre), total]);
    if (firma === this.firma) return;          // igual que antes: no se repinta bajo el dedo de quien va a tocar
    this.firma = firma;
    const viejo = $("#bannerQuieren");
    if (!lista.length) return void (viejo && viejo.remove());
    const caja = viejo || el("div", { id: "bannerQuieren", class: "banner-act quieren", role: "status" }), mas = total - QUIEREN_A_LA_VISTA;
    vaciar(caja, orbe("puerta", ""), el("div", { class: "columna apretada" },
      el("div", { class: "fila-item-txt" }, el("b", {}, total === 1 ? "Alguien quiere entrar" : `${total} personas quieren entrar`),
        el("span", { class: "muted peq" }, "Deja entrar solo a quien conoces.")),
      lista.slice(0, QUIEREN_A_LA_VISTA).map(x => this.fila(x.nombre)),
      mas > 0 ? el("div", { class: "quieren-fila" }, el("span", { class: "muted peq" }, `Y otros ${mas}`),
        boton("Ahora no a todos", "x", "mini gris", () => this.callarTodos())) : null));
    if (!viejo) $("#esquina").append(caja);
  },
  fila(nombre) {
    const si = boton("Dejar entrar", "check", "mini", async () => {
      const r = await sinTocar([si, no], () => hacer({ tipo: "whitelist", op: "add", nombre }));
      if (r.ok) this.quitar(nombre);
    });
    const no = boton("Ahora no", null, "mini gris", () => {
      const g = this.guardado(), ahora = Date.now(), siguen = Object.entries(g.no || {}).filter(([, t]) => ahora - t < QUIEREN_CALLA_MS);
      this.guardar({ ...g, no: { ...Object.fromEntries(siguen), [nombre.toLowerCase()]: ahora } }); this.quitar(nombre);
    });
    return el("div", { class: "quieren-fila" }, avatar(nombre), el("b", { "data-no-tr": "" }, nombre), el("span", { class: "grupo-btn" }, si, no));
  },
  quitar(nombre) { this.poner(this.lista.filter(x => x.nombre !== nombre), this.total - 1); },
  callarTodos() { this.guardar({ ...this.guardado(), todos: Date.now() }); this.poner([], 0); }
};
