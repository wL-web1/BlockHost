/* Tus botones: comandos con nombre en Inicio. Los crea el dueño en Ajustes > Personalizar > Inicio; un Ayudante toca los que le dejaron (app/botones.py) */
"use strict";

const Botones = {
  lista: [], caja: null, leidos: false,          // sin haberlos leido no se sabe si hay: no se dice que no hay ninguno
  crear() { return this.caja = el("div"); },
  async cargar() {
    if (!puedo("botones")) return;
    try { this.lista = await this.leer(); this.leidos = true; } catch { this.fallo = !this.leidos; }          // los que ya se leyeron se quedan
    this.pintar();
  },
  async leer() {
    try { return (await api("/api/botones")).botones || []; }
    catch (e) { if (e.codigo === 404) return []; throw e; }                // esa PC tiene un BlockDeck anterior: no hay botones propios
  },
  pintar() {
    const firma = JSON.stringify([IDIOMAS.actual, miPermiso(), this.lista, this.leidos, this.fallo]);
    if (firma === this.firma) return;
    this.firma = firma;
    vaciar(this.caja, this.lista.length ? el("section", { class: "tarjeta" },
      h3(0, 0, "Tus botones"),
      el("div", { class: "grupo-btn botones-propios" }, this.lista.map(b => {
        const n = boton(b.nombre, null, "gris", () => this.tocar(b));
        n.dataset.noTr = "";
        return n;
      }))) : null);
    if (this.filas) this.pintarPanel();
    Tarjetas.repasar();
  },
  async tocar(b) {
    if (b.confirmar && !await modal(crudo(b.nombre), b.comando ? el("p", {}, "Se manda al servidor: ", el("code", { "data-no-tr": "" }, b.comando)) : el("p", {}, "Se manda al servidor."),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Mandar", icono: "enviar", valor: true }])) return;
    await hacer({ tipo: "boton", id: b.id });
  },
  // guardar manda la lista entera: el cambio se hace sobre la que hay ahora mismo. Si no se puede leer no se guarda, o se perderian los demas
  async guardar(cambio) {
    let lista;
    try { lista = cambio(await this.leer()); } catch (e) { aviso(e.message, "mal"); return false; }
    const r = await hacer({ tipo: "botones_guardar", botones: lista }, "Botones guardados.");
    if (r.ok) { await this.cargar(); Tarjetas.mostrar("botones"); }
    return r.ok;
  },
  // un boton nuevo o cambiado. Si algo no sirve se dice y se vuelve a abrir con lo que ya se escribio
  async editar(suyo) {
    let b = { nombre: "", comando: "", confirmar: false, ayudante: false, ...suyo };
    do {
      const nombre = el("input", { type: "text", maxlength: "30", value: b.nombre, placeholder: "Hacer de día" });
      const comando = el("input", { type: "text", maxlength: "300", value: b.comando, placeholder: "time set day", spellcheck: "false", autocomplete: "off", class: "mono" });
      const pregunta = interruptor(b.confirmar), ayudante = interruptor(b.ayudante);
      const ok = await modal(suyo ? "Cambiar el botón" : "Crear un botón", el("div", { class: "columna" },
        el("div", { class: "campo" }, el("label", {}, "Nombre"), nombre), el("div", { class: "campo" }, el("label", {}, "Comando"), comando),
        el("p", { class: "muted peq" }, "El mismo que escribirías en la Consola."),
        control("Preguntar antes de mandarlo", pregunta), control("Un Ayudante también lo puede tocar", ayudante)),
        [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "check", valor: true }]);
      if (!ok) return;
      b = { ...b, nombre: nombre.value, comando: comando.value, confirmar: pregunta.checked, ayudante: ayudante.checked };
    } while (!await this.guardar(l => suyo && l.some(x => x.id === b.id) ? l.map(x => x.id === b.id ? b : x) : [...l, b]));
  },
  // ---------------------------------------------------------- en Ajustes: verlos todos, ordenarlos, cambiarlos y crear otros
  panel() {
    this.filas = el("ul", { class: "lista-filas lista-orden lista-gustos" });
    this.pintarPanel();
    return [el("p", { class: "muted" }, "Mandan un comando con un toque. Salen en Inicio."), this.filas,
      pie(boton("Crear un botón", "mas", "", () => this.editar()))];
  },
  pintarPanel() {
    if (!this.leidos) return vaciar(this.filas, this.fallo ? el("li", {}, noCargo("No se pudieron leer tus botones", "", () => this.cargar())) : null);
    vaciar(this.filas, this.lista.length ? this.lista.map((b, i) => el("li", { class: "fila-item", "data-id": b.id },
      el("div", { class: "fila-item-txt" }, el("span", { "data-no-tr": "" }, b.nombre), el("code", { class: "muted peq", "data-no-tr": "" }, b.comando)),
      b.confirmar ? el("span", { class: "pill" }, "Pregunta antes") : null, b.ayudante ? el("span", { class: "pill" }, "También Ayudantes") : null,
      moverFila(this.lista, i, b.nombre, nueva => this.ordenar(nueva)),
      botonIco("lapiz", "mini gris", "Cambiar el botón", () => this.editar(b)),
      botonIco("basura", "mini rojo", "Borrar el botón", () => this.borrar(b)))) : el("li", { class: "muted" }, "Todavía no hay botones."));
  },
  // se ve movido enseguida; si no se guarda, vuelve a como estaba
  async ordenar(nueva) {
    const antes = this.lista;
    let bien = false;
    this.lista = nueva; this.pintarPanel();
    const lugar = b => { const i = nueva.findIndex(x => x.id === b.id); return i < 0 ? nueva.length : i; };          // uno que agrego otra PC va al final
    try { bien = (await hacer({ tipo: "botones_guardar", botones: [...await this.leer()].sort((a, b) => lugar(a) - lugar(b)) })).ok; } catch (e) { aviso(e.message, "mal"); }
    if (!bien) { this.lista = antes; this.pintarPanel(); }
    await this.cargar();
  },
  async borrar(b) {
    if (await confirmar("Borrar el botón", `Se borra "${b.nombre}".`, true)) await this.guardar(l => l.filter(x => x.id !== b.id));
  }
};
