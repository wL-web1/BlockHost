/* Ajustes > Horarios: reinicio diario, prender, apagar y mensajes. Los cumple la PC del servidor (minipc/horarios.py), aunque BlockDeck este cerrado. */
"use strict";

const HORARIOS = [
  ["reinicio", "Reiniciar cada día", "Ayuda a que el servidor no se ponga lento. Se avisa en el chat 5 minutos antes."],
  ["prender", "Prender el servidor", "Se prende solo a esa hora, si estaba apagado."],
  ["apagar", "Apagar el servidor", "Se avisa en el chat 5 minutos antes y el mundo se guarda."]];
const HORARIO_HECHO = { reinicio: "Se reinició", prender: "Se prendió", apagar: "Se apagó" };
const HORARIO_NO = {
  apagado: ["INFO", "El último reinicio no hizo falta", "El servidor estaba apagado a esa hora."],
  tarde: ["AVISO", "El último horario se saltó", "La PC del servidor estaba apagada, dormida u ocupada a esa hora."],
  sigue: ["AVISO", "El último horario no se pudo hacer", "El servidor no se dejó apagar. Mira por qué en Inicio."] };
const MAX_MENSAJE_HORARIO = 200;

const Horarios = {
  caja: null,
  panel() { return [this.caja = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."))]; },
  async cargar() {
    let d;
    try { d = await api("/api/horarios"); }
    catch (e) { return vaciar(this.caja, noCargo("No se pudieron leer los horarios", e.message, () => this.cargar())); }
    this.datos = d.horarios;
    const cambia = puedo("horarios");
    vaciar(this.caja,
      cambia ? null : alerta("INFO", "Tu PC no cambia los horarios", "Pídeselo al dueño del servidor."),
      d.hay && !d.programado ? alerta("AVISO", "Los horarios no están corriendo", "Están guardados, pero la PC del servidor no los está mirando.",
        cambia ? boton("Reintentar", "reiniciar", "mini gris", () => this.guardar({})) : null) : null,
      this.problema(d.ultimo),
      el("p", { class: "muted" }, `Se cumplen solos, aunque cierres BlockDeck. En la PC del servidor son las ${d.ahora}.`),
      el("div", { class: "ajustes-rejilla" }, HORARIOS.map(x => this.tarea(x, cambia))),
      this.ultimo(d.ultimo),
      el("h3", { class: "sub-seccion" }, "Mensajes en el chat"), this.mensajes(cambia),
      el("p", { class: "muted peq" }, "Si la PC está dormida o apagada a esa hora, prender y apagar se hacen en cuanto vuelve. El reinicio se salta si ya pasó media hora."),
      d.windows ? el("p", { class: "muted peq" }, "Si reinicias la PC, entra a tu usuario de Windows para que los horarios sigan.") : null);
  },
  problema(u) { return u && HORARIO_NO[u.como] ? alerta(...HORARIO_NO[u.como]) : null; },
  ultimo(u) {
    if (!u || HORARIO_NO[u.como]) return null;
    const cuando = new Date(u.hora * 1000).toLocaleString(IDIOMAS.local, { weekday: "long", hour: "2-digit", minute: "2-digit" });
    return el("p", { class: "muted peq" }, "Lo último: ", HORARIO_HECHO[u.que], " · ", crudo(cuando));
  },
  tarea([que, titulo, nota], cambia) {
    const t = this.datos[que], sw = interruptor(t.activo, { "aria-label": titulo, disabled: !cambia });
    const hora = el("input", { type: "time", value: t.hora, disabled: !cambia || !t.activo, "aria-label": `Hora: ${tr(titulo)}`, "data-no-tr": "" });
    sw.addEventListener("change", () => this.guardar({ [que]: { activo: sw.checked, hora: hora.value || t.hora } }));
    hora.addEventListener("change", () => { if (hora.value && hora.value !== t.hora) this.guardar({ [que]: { activo: t.activo, hora: hora.value } }); });
    return el("div", { class: "opcion-pc" }, control(titulo, [hora, sw], "div"), el("p", { class: "muted peq" }, nota));
  },
  mensajes(cambia) {
    const lista = [...this.datos.mensajes].sort((a, b) => a.hora.localeCompare(b.hora));
    const nuevo = clase => boton("Agregar mensaje", "mas", clase, () => this.pedirMensaje());
    if (!lista.length) return cambia ? el("div", { class: "lista-filas" }, el("div", { class: "fila-item" }, orbe("mensaje"), el("span", { class: "fila-item-txt muted" }, "Por ejemplo: \"Hoy a las 8 hay evento\"."), nuevo("mini")))
      : el("p", { class: "muted" }, "No hay mensajes.");
    return [el("div", { class: "lista-filas" }, lista.map(m => el("div", { class: "fila-item" }, orbe("mensaje"),
        el("div", { class: "fila-item-txt" }, crudo(m.texto), el("span", { class: "muted peq" }, `Cada día a las ${m.hora}`)),
        cambia ? boton("Quitar", "basura", "mini gris", () => this.guardar({ mensajes: this.datos.mensajes.filter(x => x.id !== m.id) })) : null))),
      cambia ? pie(nuevo("gris")) : null];
  },
  async pedirMensaje() {
    const hora = el("input", { type: "time", value: "18:00", "aria-label": "Hora del mensaje" });
    const texto = el("input", { type: "text", maxlength: MAX_MENSAJE_HORARIO, "aria-label": "Mensaje" });
    const r = await modal("Mensaje de cada día", el("div", { class: "columna" },
      el("div", { class: "campo" }, el("label", {}, "Mensaje"), texto), el("div", { class: "campo" }, el("label", {}, "Hora"), hora)),
      [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Agregar", valor: () => ({ hora: hora.value, texto: texto.value.trim() }),
        revisar: () => texto.value.trim() && hora.value ? null : [texto.value.trim() ? hora : texto, "Escribe el mensaje y su hora."] }]);
    if (!r) return;
    await this.guardar({ mensajes: [...this.datos.mensajes, r] });
  },
  async guardar(cambios) {
    await sinTocar([...this.caja.querySelectorAll("input")], () => hacer({ tipo: "horarios", horarios: { ...this.datos, ...cambios } }, "Guardado."));
    await this.cargar();
  }
};
