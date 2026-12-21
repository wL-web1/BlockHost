/* Cambios que reinician el servidor y la barra de cambios pendientes */
"use strict";

// Cambios grandes (mundos y mods): bloquea la pagina mientras trabaja, muestra el resultado y recarga.
async function operacionLarga(pag, texto, datos, exito) {
  if (pag.ocupado) return aviso("Ya hay un cambio en curso, espera.", "mal");
  pag.ocupado = true; pag.raiz.classList.add("ocupado");
  vaciar(pag.estado, alerta("INFO", texto, "No cierres el programa. Si el servidor se reinicia, tarda de 1 a 3 minutos."));
  pag.salida.textContent = "Trabajando...";
  try {
    const r = await hacer(datos, exito);
    pag.salida.textContent = r.mensaje || (r.ok ? "Hecho." : "No se pudo.");
    vaciar(pag.estado, r.ok ? null : alerta("CRITICO", "Algo no se aplico", "Mira el resultado abajo: dice que se aplico y que no, y por que."));
  } finally {
    pag.ocupado = false; pag.raiz.classList.remove("ocupado");
    pag.cargar().catch(e => aviso(e.message, "mal"));
  }
}

// Cambios que reinician el servidor: ahora, cuando no haya nadie, o pendiente hasta pulsar "Aplicar ahora".
async function preguntarCuando(titulo, texto, peligro) {
  let elegido = "ahora";
  const OPS = [["ahora", "play", "verde", "Ahora", "El servidor se reinicia ya (1 a 3 minutos). Los que esten jugando saldran."],
    ["vacio", "jugadores", "aqua", "Cuando no haya nadie conectado", "Se aplica solo en cuanto el ultimo jugador salga. Deja el programa abierto."],
    ["manual", "reloj", "naranja", "Dejarlo pendiente", "Se guarda en la lista de cambios pendientes y lo aplicas tu con el boton \"Aplicar ahora\"."]];
  const ops = el("div", { class: "opciones" }, OPS.map(([v, i, c, t, d]) => el("button", { class: "opcion" + (v === "ahora" ? " activo" : ""), type: "button",
    onclick: ev => { elegido = v; ops.querySelectorAll(".opcion").forEach(o => o.classList.toggle("activo", o === ev.currentTarget)); } },
    orbe(i, c), el("div", {}, el("b", {}, t), el("span", {}, d)))));
  const ok = await modal([orbe(peligro ? "alerta" : "reiniciar", peligro ? "rojo" : ""), titulo], el("div", { class: "columna" },
    el("p", {}, texto), el("div", { class: "campo" }, el("label", {}, "Este cambio necesita reiniciar el servidor. ¿Cuando lo aplico?"), ops)),
    [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Continuar", clase: peligro ? "rojo" : "", valor: true }]);
  return ok ? elegido : null;
}
async function cambioConReinicio(pag, titulo, texto, trabajando, datos, peligro) {
  const cuando = await preguntarCuando(titulo, texto, peligro);
  if (!cuando) return false;
  if (cuando === "ahora") await operacionLarga(pag, trabajando, { ...datos, cuando });
  else { const r = await hacer({ ...datos, cuando }); if (r.mensaje) pag.salida.textContent = r.mensaje; }
  await Pendientes.cargar();
  return true;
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
  textoCuando(p) { return p.cuando === "vacio" ? "Se aplica cuando no haya nadie conectado" : "Se aplica al pulsar \"Aplicar ahora\" arriba"; },
  hayEsperaVacio() { return (this.datos.lista || []).some(p => p.cuando === "vacio"); },
  pintar() {
    if (!this.caja) { this.caja = el("div", { class: "pendientes" }); $(".contenido").prepend(this.caja); }
    const d = this.datos, lista = d.lista || [];
    const partes = [];
    if (d.aplicando) partes.push(alerta("INFO", "Aplicando cambios al servidor ahora mismo...", d.aplicando.join(" · ") + " — tarda de 1 a 3 minutos, no cierres el programa."));
    if (d.ultimo && d.ultimo.hora * 1000 > (Number(localStorage.getItem("pendVisto")) || 0))
      partes.push(alerta(d.ultimo.ok ? "OK" : "CRITICO", d.ultimo.ok ? "Se aplicaron los cambios pendientes" : "Los cambios pendientes no funcionaron (se deshicieron)",
        d.ultimo.mensaje, boton("Entendido", "check", "mini gris", () => { localStorage.setItem("pendVisto", String(Date.now())); this.pintar(); })));
    if (lista.length && !d.aplicando) partes.push(el("div", { class: "tarjeta pend-caja" },
      h3("reloj", "naranja", `Cambios pendientes (${lista.length})`, el("span", { class: "acciones" },
        boton("Aplicar ahora", "play", "mini verde", () => this.aplicar()),
        boton("Descartar todos", "basura", "mini gris", () => this.quitar("todos")))),
      el("div", { class: "lista" }, lista.map(p => el("div", { class: "item" },
        ico(p.cuando === "vacio" ? "jugadores" : "reloj"), el("span", {}, p.desc),
        el("span", { class: "der grupo-btn" }, el("span", { class: "muted peq" }, p.cuando === "vacio" ? "cuando no haya nadie" : "esperando el boton"),
          botonIco("basura", "mini gris", "Quitar este cambio", () => this.quitar(p.id)))))),
      this.hayEsperaVacio() ? el("p", { class: "muted peq" }, "Deja el programa abierto: la sesion no se cerrara sola mientras espera a que no haya nadie.") : null));
    vaciar(this.caja, partes);
  },
  async aplicar() {
    const n = (this.datos.lista || []).length;
    if (!await confirmar("Aplicar cambios pendientes", `Se aplicaran ${n} cambio(s) con un solo reinicio del servidor (1 a 3 minutos). Los que esten jugando saldran.`)) return;
    aviso("Aplicando cambios... no cierres el programa.");
    this.datos.aplicando = (this.datos.lista || []).map(p => p.desc); this.pintar();
    await hacer({ tipo: "pendientes_aplicar" });
    await this.cargar();
    for (const p of ["mundos", "contenido", "ajustes"]) if (actual === p) PAGINAS[p].cargar().catch(() => {});
  },
  async quitar(id) {
    if (id === "todos" && !await confirmar("Descartar cambios", "¿Descartar todos los cambios pendientes? No se aplicara ninguno.")) return;
    await hacer({ tipo: "pendientes_quitar", id }); this.cargar();
  }
};
