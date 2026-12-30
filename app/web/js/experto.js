/* La pantalla "Todos los ajustes" (en Ajustes > Servidor de Minecraft > Más opciones). El nombre del archivo viene del modo experto
   de antes, que ya no existe: no hay modo simple ni experto,
   lo que se usa poco queda plegado en "Más opciones" (masOpciones, navegacion.js). */
"use strict";

localStorage.removeItem("modo");          // lo guardaba el selector de antes

const NOTAS_AJUSTE = { "online-mode": "Si lo apagas, cualquiera puede entrar con el nombre de otro." };
const TodosLosAjustes = {
  cambios: {},
  panel(pagina) {
    this.pagina = pagina;
    this.q = el("input", { type: "search", placeholder: "Buscar un ajuste", "aria-label": "Buscar un ajuste" });
    this.q.addEventListener("input", () => this.filtrar());
    this.lista = el("div", { class: "lista-filas todos-ajustes" });
    this.nada = el("p", { class: "muted oculto" }, "Ningún ajuste se llama así.");
    this.guardarBtn = boton("Guardar cambios", "guardar", "", () => this.guardar());
    return [el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q)),
      el("p", { class: "muted peq" }, "Si el servidor no prende con el cambio, vuelve a como estaba."),
      this.lista, this.nada, pie(this.guardarBtn)];
  },
  async cargar() {
    if (Object.keys(this.cambios).length && this.lista.querySelector(".fila-item")) return;          // hay algo escrito sin guardar
    let d;
    try { d = await api("/api/ajustes_todos"); }
    catch (e) { this.guardarBtn.disabled = true; return vaciar(this.lista, noCargo("No se pudieron leer los ajustes", e.message, () => this.cargar())); }
    this.cambios = {};
    vaciar(this.lista, d.ajustes.map(a => this.fila(a)));
    this.marcar(); this.filtrar();
  },
  marcar() { this.guardarBtn.disabled = !Object.keys(this.cambios).length; },
  control(a, tipo, nombre) {
    const attrs = { "aria-label": nombre };
    if (a.valor === "true" || a.valor === "false") return interruptor(a.valor === "true", attrs);
    if (Array.isArray(tipo) && Array.isArray(tipo[0])) return el("select", attrs, tipo.map(([v, t]) => el("option", { value: v, selected: v === a.valor }, t)));
    if (/^-?\d{1,10}$/.test(a.valor)) return el("input", { ...attrs, type: "number", step: "1", required: true, value: a.valor, class: "corto" });
    return el("input", { ...attrs, type: "text", maxlength: "500", value: a.valor, spellcheck: "false" });
  },
  fila(a) {
    const [, conocido, tipo] = AJUSTES_INFO.find(([k]) => k === a.clave) || [];
    const nota = a.fijo ? "BlockDeck lo cambia en otra pantalla" : NOTAS_AJUSTE[a.clave];
    let ctl = el("span", { class: "ctl-dato", "data-no-tr": "" }, a.valor || "—");
    if (!a.fijo) {
      ctl = this.control(a, tipo, conocido || a.clave);
      ctl.addEventListener(ctl.tagName === "SELECT" || ctl.type === "checkbox" ? "change" : "input", () => {
        const v = ctl.type === "checkbox" ? String(ctl.checked) : ctl.value;
        if (v === a.valor) delete this.cambios[a.clave]; else this.cambios[a.clave] = v;
        this.marcar();
      });
    }
    const f = el("div", { class: "fila-item" }, el("div", { class: "fila-item-txt" }, conocido ? el("b", {}, conocido) : null,
      el("code", { "data-no-tr": "", class: conocido ? "muted peq" : "" }, a.clave), nota ? el("span", { class: "muted peq" }, nota) : null), ctl);
    f.dataset.busca = `${a.clave} ${conocido ? tr(conocido) : ""} ${a.valor}`.toLowerCase();
    return f;
  },
  filtrar() {
    const palabras = this.q.value.toLowerCase().split(/\s+/).filter(Boolean), filas = [...this.lista.querySelectorAll(".fila-item")];
    for (const f of filas) f.classList.toggle("oculto", !palabras.every(p => f.dataset.busca.includes(p)));
    this.nada.classList.toggle("oculto", !filas.length || filas.some(f => !f.classList.contains("oculto")));
  },
  async guardar() {
    const lista = Object.entries(this.cambios), mal = this.lista.querySelector("input:invalid");
    if (mal) return errorCampo(mal, "Ahí va un número entero.");
    const ok = await cambioConReinicio(this.pagina, "Guardar ajustes", `Se cambiará: ${lista.map(([k, v]) => `${k} = ${v || "—"}`).join(" · ")}.`,
      "Guardando ajustes y reiniciando...", { tipo: "ajustes_todos", cambios: this.cambios });
    if (ok) { this.cambios = {}; await this.cargar(); }
  }
};
