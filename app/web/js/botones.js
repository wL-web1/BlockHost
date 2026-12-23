/* Tus botones: comandos con nombre en Inicio. Los crea el dueño en Ajustes > Personalizar > Inicio; un Ayudante toca los que le dejaron (app/botones.py) */
"use strict";

const Botones = {
  lista: [], caja: null,
  crear() { return this.caja = el("div"); },
  async cargar() {
    if (!puedo("botones")) return;
    try { this.lista = (await api("/api/botones")).botones || []; }
    catch { this.lista = []; }                // esa PC tiene un BlockHost anterior: no hay botones propios
    this.pintar();
  },
  pintar() {
    const firma = JSON.stringify([IDIOMAS.actual, miPermiso(), this.lista]);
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
  async guardar(lista) {
    const r = await hacer({ tipo: "botones_guardar", botones: lista }, "Botones guardados.");
    if (r.ok) { await this.cargar(); Tarjetas.mostrar("botones"); }
    return r.ok;
  },
  // un boton nuevo o cambiado. Si algo no sirve se dice y se vuelve a abrir con lo que ya se escribio
  async editar(i = this.lista.length) {
    let b = { nombre: "", comando: "", confirmar: false, ayudante: false, ...this.lista[i] };
    do {
      const nombre = el("input", { type: "text", maxlength: "30", value: b.nombre, placeholder: "Hacer de día" });
      const comando = el("input", { type: "text", maxlength: "300", value: b.comando, placeholder: "time set day", spellcheck: "false", autocomplete: "off", class: "mono" });
      const pregunta = interruptor(b.confirmar), ayudante = interruptor(b.ayudante);
      const ok = await modal(this.lista[i] ? "Cambiar el botón" : "Crear un botón", el("div", { class: "columna" },
        el("div", { class: "campo" }, el("label", {}, "Nombre"), nombre), el("div", { class: "campo" }, el("label", {}, "Comando"), comando),
        el("p", { class: "muted peq" }, "El mismo que escribirías en la Consola."),
        control("Preguntar antes de mandarlo", pregunta), control("Un Ayudante también lo puede tocar", ayudante)),
        [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "check", valor: true }]);
      if (!ok) return;
      b = { ...b, nombre: nombre.value, comando: comando.value, confirmar: pregunta.checked, ayudante: ayudante.checked };
    } while (!await this.guardar(this.lista[i] ? this.lista.map((x, k) => k === i ? b : x) : [...this.lista, b]));
  },
  // ---------------------------------------------------------- en Ajustes: verlos todos, ordenarlos, cambiarlos y crear otros
  panel() {
    this.filas = el("ul", { class: "lista-filas lista-orden lista-gustos" });
    this.pintarPanel();
    return [el("p", { class: "muted" }, "Mandan un comando a tu servidor con un toque. Salen juntos en la tarjeta Tus botones de Inicio."), this.filas,
      pie(boton("Crear un botón", "mas", "", () => this.editar()))];
  },
  pintarPanel() {
    vaciar(this.filas, this.lista.length ? this.lista.map((b, i) => el("li", { class: "fila-item", "data-id": b.id },
      el("div", { class: "fila-item-txt" }, el("span", { "data-no-tr": "" }, b.nombre), el("code", { class: "muted peq", "data-no-tr": "" }, b.comando)),
      b.confirmar ? el("span", { class: "pill" }, "Pregunta antes") : null, b.ayudante ? el("span", { class: "pill" }, "También Ayudantes") : null,
      moverFila(this.lista, i, b.nombre, nueva => this.ordenar(nueva)),
      botonIco("lapiz", "mini gris", "Cambiar el botón", () => this.editar(i)),
      botonIco("basura", "mini rojo", "Borrar el botón", () => this.borrar(b)))) : el("li", { class: "muted" }, "Todavía no hay botones."));
  },
  // se ve movido enseguida; si no se guarda, vuelve a como estaba
  ordenar(nueva) {
    this.lista = nueva; this.pintarPanel();
    hacer({ tipo: "botones_guardar", botones: nueva }).then(() => this.cargar());
  },
  async borrar(b) {
    if (await confirmar("Borrar el botón", `Se borra "${b.nombre}".`, true)) await this.guardar(this.lista.filter(x => x.id !== b.id));
  }
};
