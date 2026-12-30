/* Ajustes > Avisos: que avisa BlockDeck, en Discord o en esta PC (app/avisos.py) */
"use strict";

const COSAS_QUE_AVISAR = [["prendio", "El servidor se prende"], ["apago", "El servidor se apaga"], ["cayo", "El servidor se cae"],
  ["entro", "Alguien entra a jugar"], ["quiere", "Alguien quiere entrar y no está en la lista"], ["respaldo", "Se hace un respaldo"]];

const PanelAvisos = {
  crear() { return this.caja = el("div", { class: "columna" }, leyendo("Revisando...")); },
  async cargar() {
    if (this.caja.contains(document.activeElement) && document.activeElement.type === "password") return;      // esta pegando el enlace
    try { [this.discord, this.pc] = await Promise.all([soyDueno() ? this.leerDiscord() : null, api("/api/avisos/pc")]); }
    catch (e) { return vaciar(this.caja, noCargo("No se pudieron leer los avisos", e.message, () => this.cargar())); }
    this.pintar();
  },
  // null: esa PC tiene un BlockDeck anterior, que no sabe avisar
  async leerDiscord() { try { return await api("/api/avisos"); } catch (e) { if (e.codigo === 404) return null; throw e; } },
  pintar() {
    const lados = [soyDueno() && this.discord ? ["discord", "Discord", this.discord, !this.discord.discord] : null,
      this.pc.puede ? ["pc", "Esta PC", this.pc, false] : null].filter(Boolean);
    vaciar(this.caja,
      soyDueno() ? this.discord ? this.conexion() : alerta("INFO", "La PC del servidor todavía no puede mandar avisos a Discord", "Actualiza BlockDeck en esa PC.") : null,
      lados.length ? el("section", { class: "tarjeta" }, el("table", { class: "avisos-tabla" },
        el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Avisar cuando"), lados.map(l => el("th", { scope: "col" }, l[1])))),
        el("tbody", {}, COSAS_QUE_AVISAR.map(([id, texto]) => el("tr", {}, el("th", { scope: "row" }, texto),
          lados.map(([donde, nombre, datos, sinUso]) => el("td", {}, this.interruptor(donde, id, `${tr(texto)}, ${tr(nombre)}`, datos, sinUso)))))))) : null,
      this.pc.puede ? el("p", { class: "muted peq" }, AlCerrar.hay ? "En esta PC salen con BlockDeck abierto o junto al reloj." : "En esta PC salen mientras BlockDeck está abierto.") : null,
      this.pc.puede ? pie(boton("Probar en esta PC", "campana", "gris", () => this.probarPC())) : null);
  },
  conexion() {
    const nota = el("p", { class: "muted peq" }, sesionInfo.agente ? "Los de Discord los manda la PC del servidor, aunque cierres esta ventana."
      : AlCerrar.hay ? "Los de Discord salen con BlockDeck abierto o junto al reloj en esta PC." : "Los de Discord salen mientras BlockDeck está abierto en esta PC.");
    if (this.discord.discord) return el("section", { class: "tarjeta" }, h3(0, 0, "Discord", el("span", { class: "pill ok" }, "Conectado"), el("span", { class: "acciones" },
        boton("Quitar", "basura", "mini gris", () => this.quitar()), boton("Probar", "enviar", "mini", () => this.probarDiscord()))),
      this.discord.error ? alerta("AVISO", "El último aviso no llegó", this.discord.error) : null, nota);
    const enlace = el("input", { type: "password", "aria-label": "Enlace de Discord", placeholder: "https://discord.com/api/webhooks/...", autocomplete: "off", spellcheck: "false" });
    const conectar = async () => {
      if (!enlace.value.trim()) return errorCampo(enlace, "Pega el enlace de Discord.");
      const r = await hacer({ tipo: "avisos_guardar", discord: enlace.value.trim(), idioma: IDIOMAS.actual }, "Discord conectado.");
      if (r.ok) { enlace.type = "text"; enlace.value = ""; this.cargar(); }      // ya no se esta pegando nada: se puede volver a pintar
    };
    enlace.addEventListener("keydown", e => { if (e.key === "Enter") conectar(); });
    return el("section", { class: "tarjeta" }, h3(0, 0, "Discord"),
      el("p", { class: "muted" }, "En los ajustes del canal, abre Integraciones, crea un webhook y copia su URL."),
      el("div", { class: "fila-enlace" }, enlace, boton("Conectar", "enlace", "", conectar)),
      el("p", { class: "muted peq" }, "Quien tenga ese enlace puede escribir en tu canal."), nota);
  },
  interruptor(donde, id, etiqueta, datos, sinUso) {
    const sw = interruptor(datos.cuando.includes(id) && !sinUso, { "aria-label": etiqueta, "data-aviso": `${donde}-${id}`, disabled: sinUso });
    // de uno en uno: cada cambio manda la lista entera, y dos seguidos se borraban entre si
    const guardar = async () => {
      const cuando = sw.checked ? [...datos.cuando, id] : datos.cuando.filter(x => x !== id), idioma = IDIOMAS.actual;
      if (donde === "pc") {
        try { await api("/api/avisos/pc", { cuando, idioma }); aviso("Guardado."); } catch (e) { aviso(e.message, "mal"); return void (sw.checked = !sw.checked); }
      } else if (!(await hacer({ tipo: "avisos_guardar", cuando, idioma }, "Guardado.")).ok) return void (sw.checked = !sw.checked);
      datos.cuando = cuando;
    };
    sw.addEventListener("change", () => { this.cola = (this.cola || Promise.resolve()).then(guardar, guardar); });
    return sw;
  },
  async probarDiscord() { await hacer({ tipo: "avisos_probar" }); this.cargar(); },
  async probarPC() {
    try { await api("/api/avisos/pc", { probar: true, idioma: IDIOMAS.actual }); aviso("Mira la esquina de tu pantalla."); } catch (e) { aviso(e.message, "mal"); }
  },
  async quitar() {
    if (!await confirmar("Quitar Discord", "Ya no llegarán avisos a ese canal. Para volver a conectarlo necesitas el enlace otra vez.", true)) return;
    if ((await hacer({ tipo: "avisos_guardar", discord: "", idioma: IDIOMAS.actual }, "Discord quitado.")).ok) this.cargar();
  }
};
