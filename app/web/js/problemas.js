/* La tarjeta "Que paso" de Inicio: la causa principal con sus botones, y lo demas plegado en "Tambien paso" */
"use strict";

const NIVEL_ALERTA = { mal: "CRITICO", aviso: "AVISO", info: "INFO" };
const SIN_CAUSA = ["desconocido", "crash"];          // no se sabe que arreglar: lo mejor es pedir ayuda
const MAX_NOMBRE_MOD = 40;
const nombreCorto = n => n.length > MAX_NOMBRE_MOD ? n.slice(0, MAX_NOMBRE_MOD - 1) + "…" : n;
// Los botones salen de aqui, nunca del registro. Lo que dice el registro (un nombre, un archivo) solo sirve para buscarlo en la lista de mods.
const Problemas = {
  ocupado: false,
  tarjeta(ini, lista) {
    this.ini = ini;
    this.avance = this.avance || el("div");
    const principal = lista.find(p => p.nivel !== "info" && p.id !== "freno") || null;
    const resto = lista.filter(p => p !== principal);
    const alertas = resto.map(p => this.alerta(p));
    const grave = !!principal && principal.nivel === "mal";
    if (!principal) return el("section", { class: "diag columna", "aria-label": "Para que sepas" }, alertas);
    const [accion, ...otras] = this.botones(principal, lista);
    return el("section", { class: "tarjeta diag " + (grave ? "grave" : "dudoso"), "aria-label": "Qué pasó" },
      el("div", { class: "problema" }, ico("alerta"), el("div", { class: "texto" },
        el("h3", { class: "problema-titulo" }, principal.titulo), el("p", { class: "muted" }, principal.texto)),
        el("div", { class: "problema-pie" }, accion, grave ? null : botonIco("x", "mini cerrar", "Ocultar", () => ini.ocultar(principal)))),
      this.avance,
      alertas.length ? masDetalles(`También pasó (${alertas.length})`, el("div", { class: "columna" }, alertas)) : null,
      masOpciones(principal.linea ? el("p", { class: "muted peq" }, "Esto dice el registro del servidor:") : null, principal.linea ? crudo(principal.linea, "problema-linea") : null, el("div", { class: "grupo-btn" }, otras)));
  },
  copiar(clase) { return boton("Copiar para pedir ayuda", "copiar", clase, () => this.ini.copiarAyuda()); },
  registro(clase) { return boton("Ver registro", "registro", clase, () => this.ini.verRegistro()); },
  puedeArreglar: p => !!p.arreglo && (p.arreglo.ir ? puedoIr(p.arreglo.ir) : puedoHacer(p.arreglo.accion)),
  alerta(p) {
    return alerta(NIVEL_ALERTA[p.nivel] || "INFO", p.titulo, p.texto,
      this.puedeArreglar(p) ? boton(p.arreglo.texto || "Arreglar", p.arreglo.accion ? "varita" : "flecha", "mini gris", () => this.ini.arreglar(p)) : null,
      p.nivel !== "mal" ? botonIco("x", "mini cerrar", "Ocultar", () => this.ini.ocultar(p)) : null);
  },
  // el primero es el que se ve; los demas van en "Más opciones"
  botones(p, lista) {
    const fila = [];          // [texto, icono, que hace]; el mejor, al final
    const culpables = p.segura ? this.culpables(lista) : [];
    if (p.id === "desconocido") fila.push(["Ver respaldos", "historial", () => irA("deshacer")]);
    if (this.puedeArreglar(p) && !p.falta) fila.push([p.arreglo.texto || "Arreglar", p.arreglo.accion ? "varita" : "flecha", () => this.ini.arreglar(p)]);
    if (culpables.length && puedoHacer({ tipo: "mods_apagar" }) && puedoHacer({ tipo: "respaldo_ahora" }))
      fila.push([culpables.length > 1 ? `Desactivar los ${culpables.length} mods` : `Desactivar ${this.nombre(culpables[0])}`, "energia", () => this.desactivar(culpables)]);
    if (p.falta && puedo("contenido")) fila.push([`Buscar ${nombreCorto(p.falta_nombre || p.falta)}`, "buscar", () => this.buscar(p.falta_nombre || p.falta)]);
    const pedirAyuda = SIN_CAUSA.includes(p.id) || !fila.length;
    const mejor = pedirAyuda ? null : fila.pop();
    return [mejor ? boton(...mejor.slice(0, 2), "", mejor[2]) : this.copiar(""), ...fila.map(([texto, icono, f]) => boton(texto, icono, "gris mini", f)),
      this.registro("gris mini"), mejor ? this.copiar("gris mini") : null];
  },
  nombre: c => nombreCorto(c.nombre || c.archivo),
  // todos los que no dejan prender: de uno en uno no se podria, porque con otro roto el cambio se deshace
  culpables(lista) {
    const vistos = new Map();
    for (const p of lista) if (p.nivel === "mal" && p.segura && p.culpable) vistos.set((p.culpable.id || p.culpable.archivo).toLowerCase(), p.culpable);
    return [...vistos.values()];
  },
  buscar(nombre) {
    irA("contenido/mods");
    const pag = PAGINAS.mods;
    if (!pag.q) return;
    pag.q.value = nombre; pag.categoria = "";
    pag.verResultados();
  },
  async desactivar(culpables) {
    if (this.ocupado) return aviso("Ya hay un cambio en marcha. Espera a que termine.", "mal");
    let d;
    try { d = await api("/api/mundos"); } catch (e) { return aviso(e.message, "mal"); }
    const es = (m, c) => c.archivo ? m.archivo === c.archivo : (m.id || "").toLowerCase() === c.id.toLowerCase();
    const mods = d.mods.filter(m => culpables.some(c => es(m, c)));
    if (!mods.length) { aviso("No encontré ese mod en tu lista. Puede venir dentro de otro: míralos en Contenido.", "mal"); return irA("contenido/mods"); }
    const titulo = mods.length > 1 ? `¿Desactivar ${mods.length} mods?` : `¿Desactivar ${mods[0].nombre}?`, conMundo = d.mundos.length > 0;
    const si = await modal([orbe("info"), titulo], el("div", { class: "columna" },
      mods.length > 1 ? crudo(mods.map(m => m.nombre).join(", ")) : null,
      el("p", {}, mods.length > 1 ? "Se guardan apagados en tu servidor: no se borran y los puedes activar otra vez en Contenido." : "Se guarda apagado en tu servidor: no se borra y lo puedes activar otra vez en Contenido."),
      conMundo ? el("p", {}, "Antes se hace un respaldo del mundo, por si el mod agregó algo en él.") : null),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Desactivar y prender", valor: true }]);
    if (!si) return;
    const cuando = await hayGente() ? await preguntarCuando("Desactivar mod", "Los que estén jugando salen mientras se reinicia.", false) : "ahora";
    if (!cuando) return;
    await this.trabajar(async () => {
      if (conMundo && !(await this.paso("Creando el respaldo...", { tipo: "respaldo_ahora" }, "Respaldo creado.")).ok) return;
      await this.paso("Desactivando y prendiendo...", { tipo: "mods_apagar", archivos: mods.map(m => m.archivo), cuando });
      Pendientes.cargar();
    });
  },
  paso(texto, datos, exito) { return conAvance(this.avance, texto, "No cierres el programa.", hacer(datos, exito)); },
  async trabajar(f) {
    if (this.ocupado) return aviso("Ya hay un cambio en marcha. Espera a que termine.", "mal");
    this.ocupado = true;
    try { await sinTocar([...this.ini.diag.querySelectorAll("button")], f); } finally { this.ocupado = false; this.ini.revisar(false); }
  }
};
