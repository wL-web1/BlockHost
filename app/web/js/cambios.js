/* Cambios que reinician el servidor y la barra de cambios pendientes */
"use strict";

// Cambios grandes (mundos y mods): bloquea la pagina mientras trabaja, muestra el resultado y recarga.
async function operacionLarga(pag, texto, datos, exito) {
  if (pag.ocupado) return aviso("Ya hay un cambio en marcha. Espera a que termine.", "mal");
  pag.ocupado = true; pag.raiz.classList.add("ocupado");
  pag.salida.textContent = "";
  try {
    const r = await conAvance(pag.estado, texto, "No cierres el programa. Si el servidor se reinicia, tarda de 1 a 3 minutos.", hacer(datos, exito));
    pag.salida.textContent = r.mensaje || (r.ok ? "Listo." : "No se pudo. Prueba otra vez.");
    vaciar(pag.estado, r.ok ? null : alerta("CRITICO", "Algo no se aplicó", "Abajo dice qué se aplicó, qué no y por qué."));
    return r;
  } finally {
    pag.ocupado = false; pag.raiz.classList.remove("ocupado");
    programar();
  }
}

// Cambios que reinician el servidor: ahora, cuando no haya nadie, o pendiente hasta pulsar "Aplicar ahora".
const QUE_HACE = { ahora: "Aplicar ahora", vacio: "Aplicar cuando no haya nadie", manual: "Dejar para más tarde" };
async function preguntarCuando(titulo, texto, peligro) {
  let elegido = "ahora";
  const OPS = [["ahora", "play", "verde", "Ahora", "El servidor se reinicia ya (1 a 3 minutos). Los que estén jugando saldrán."],
    ["vacio", "jugadores", "aqua", "Cuando no haya nadie jugando", "Se aplica solo cuando salga el último jugador. Deja el programa abierto."],
    ["manual", "reloj", "naranja", "Más tarde", "Queda en la lista de cambios pendientes hasta que toques \"Aplicar ahora\"."]];
  const ops = el("div", { class: "opciones" }, OPS.map(([v, i, c, t, d]) => el("button", { class: "opcion" + (v === "ahora" ? " activo" : ""), type: "button",
    "aria-pressed": String(v === "ahora"), onclick: ev => { elegido = v; btnAplicar.textContent = tr(QUE_HACE[v]); marcarUno(ops, ev.currentTarget); } },
    orbe(i, c), el("div", {}, el("b", {}, t), el("span", {}, d)))));
  const respuesta = modal([orbe(peligro ? "alerta" : "reiniciar", peligro ? "rojo" : ""), titulo], el("div", { class: "columna" },
    el("p", {}, texto), el("div", { class: "campo" }, el("label", {}, "Este cambio reinicia el servidor. ¿Cuándo lo aplico?"), ops)),
    [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: QUE_HACE.ahora, clase: peligro ? "rojo" : "", valor: true }]);
  const btnAplicar = $("#modal .botones .btn:last-child");
  const ok = await respuesta;
  return ok ? elegido : null;
}
// Si nadie juega se aplica ya, sin preguntar. Con gente (o si no se sabe), una sola pregunta: cuando.
// `peligro`: se puede perder algo, asi que se pregunta siempre.
// La promesa dice si de verdad se aplico (o quedo pendiente): si no, lo escrito se queda para corregirlo.
async function cambioConReinicio(pag, titulo, texto, trabajando, datos, peligro) {
  if (pag.ocupado) return aviso("Ya hay un cambio en marcha. Espera a que termine.", "mal"), false;
  const cuando = await hayGente() ? await preguntarCuando(titulo, texto, peligro)
    : !peligro || await confirmar(titulo, texto, true) ? "ahora" : null;
  if (!cuando) return false;
  let r;
  if (cuando === "ahora") r = await operacionLarga(pag, trabajando, { ...datos, cuando });
  else { r = await hacer({ ...datos, cuando }); if (r.mensaje) pag.salida.textContent = r.mensaje; }
  await Pendientes.cargar();
  return !!(r && r.ok);
}

// Barra de cambios pendientes (arriba de todas las paginas)
const Pendientes = {
  caja: null, datos: { lista: [] }, aplicando: false,
  async cargar() {
    if (!sesionActiva) return;
    try { this.datos = await api("/api/pendientes", {}); } catch { return; }
    const d = this.datos, firma = JSON.stringify([(d.lista || []).map(p => p.id), !!d.aplicando, d.ultimo && d.ultimo.hora]);
    if (this.firma !== undefined && firma !== this.firma && actual === "contenido" && PAGINAS.contenido) PAGINAS.contenido.cargar().catch(() => {});
    this.firma = firma;
    this.pintar();
  },
  de(tipo) { return (this.datos.lista || []).filter(p => p.tipo === tipo); },
  textoCuando(p) { return p.cuando === "vacio" ? "Se aplica cuando no haya nadie jugando" : "Se aplica cuando toques \"Aplicar ahora\" arriba"; },
  hayEsperaVacio() { return (this.datos.lista || []).some(p => p.cuando === "vacio"); },
  pintar() {
    if (!this.caja) { this.caja = el("div", { class: "pendientes" }); $(".contenido").prepend(this.caja); }
    const d = this.datos, lista = d.lista || [];
    const partes = [];
    if (d.aplicando && !Avances.n) partes.push(this.verAvance(d.aplicando.join(" · ")));      // la pagina que lo pidio ya lo muestra
    else if (this.parar) { this.parar(); this.parar = null; }
    if (d.ultimo && d.ultimo.hora * 1000 > (Number(localStorage.getItem("pendVisto")) || 0))
      partes.push(alerta(d.ultimo.ok ? "OK" : "CRITICO", d.ultimo.ok ? "Se aplicaron los cambios pendientes" : "Los cambios pendientes no funcionaron y se deshicieron",
        d.ultimo.mensaje, boton("Entendido", "check", "mini gris", () => { localStorage.setItem("pendVisto", String(Date.now())); this.pintar(); })));
    if (lista.length && !d.aplicando) partes.push(el("div", { class: "tarjeta pend-caja" },
      h3("reloj", "naranja", `Cambios pendientes (${lista.length})`, el("span", { class: "acciones" },
        lista.every(p => puedoHacer(p)) ? boton("Descartar todos", "basura", "mini gris pide-prender", () => this.quitar("todos")) : null,
        boton("Aplicar ahora", "play", "mini pide-prender", () => this.aplicar()))),
      el("div", { class: "lista" }, lista.map(p => el("div", { class: "item" },
        ico(p.cuando === "vacio" ? "jugadores" : "reloj"), el("span", {}, p.desc),
        el("span", { class: "der grupo-btn" }, el("span", { class: "muted peq" }, p.cuando === "vacio" ? "cuando no haya nadie" : "cuando toques Aplicar ahora"),
          puedoHacer(p) ? botonIco("basura", "mini gris pide-prender", "Quitar este cambio", () => this.quitar(p.id)) : null)))),
      this.hayEsperaVacio() ? el("p", { class: "muted peq" }, "Deja el programa abierto. Mientras espera a que no haya nadie, la sesión no se cierra.") : null));
    vaciar(this.caja, partes);
  },
  verAvance(que) {
    if (!this.parar) { this.avance = el("div"); this.parar = Avances.empezar(this.avance, "Aplicando cambios al servidor...", que); }
    return this.avance;
  },
  async aplicar() {
    const n = (this.datos.lista || []).length;
    if (await hayGente() && !await confirmar("Aplicar cambios pendientes", `Cambios por aplicar: ${n}. El servidor se reinicia una sola vez (1 a 3 minutos) y los que estén jugando saldrán.`, false, "Aplicar ahora")) return;
    this.datos.aplicando = (this.datos.lista || []).map(p => p.desc); this.pintar();
    await hacer({ tipo: "pendientes_aplicar" });
    await this.cargar();
    for (const p of ["mundos", "contenido", "ajustes"]) if (actual === p) PAGINAS[p].cargar().catch(() => {});
  },
  async quitar(id) {
    if (id === "todos" && !await confirmar("Descartar cambios", "No se aplicará ningún cambio pendiente.")) return;
    await hacer({ tipo: "pendientes_quitar", id }); this.cargar();
  }
};
