/* Ayudantes: quien mas puede manejar este servidor, y que hizo cada quien */
"use strict";

definir("ayudantes", {
  cada: null,
  crear(r) {
    this.cajaOtras = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.bitacora = el("div", { class: "columna" });
    vaciar(r, barraPag(el("p", { class: "muted" }, "Quién más puede manejar este servidor."), el("span", { class: "espacio" }), boton("Invitar a alguien a ayudar", "llave", "solo-dueno", invitarAyudante)),
      this.cajaPcs = el("section", { class: "tarjeta cat-panel", "data-cat": "otras" }, h3(0, 0, "Desde otra PC"), this.cajaOtras,
        pie(this.btnOtra = boton("Agregar otra PC", "mas", "gris solo-dueno", () => { agregarOtraPC(() => this.cargar()); }))),
      this.cajaQuien = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Quién hizo qué"), this.bitacora));
  },
  // sin ninguna, el boton va en el hueco y no se repite abajo
  sinOtras() {
    this.btnOtra.classList.add("oculto");
    return vacioBonito("casas", "Ninguna otra PC tiene acceso", "Maneja el servidor también desde tu laptop o la PC de otro.",
      porSSH() ? boton("Permitir conectar con código", "enlace", "mini", permitirConCodigo) : boton("Agregar otra PC", "mas", "mini solo-dueno", () => { agregarOtraPC(() => this.cargar()); }));
  },
  async cargar() {
    this.btnOtra.classList.remove("oculto");
    if (!soyDueno()) return vaciar(this.cajaOtras, alerta("INFO", `Tu PC tiene permiso de ${nombrePermiso(miPermiso())}`, "Solo el dueño ve y cambia quién tiene acceso."));
    if (porSSH() || !sesionInfo.agente && !estaPCDaCodigos())     // esta PC todavia no da codigos: nadie mas tiene acceso
      return vaciar(this.cajaOtras, this.sinOtras());
    let d;
    let casa = true;
    try { d = await api("/api/agente/pcs"); casa = (await api("/api/agente/red").catch(() => ({ casa: true }))).casa; }
    catch (e) { if (e.message !== "Sin sesion") vaciar(this.cajaOtras, noCargo("No se pudo ver la lista de PCs", e.message, () => this.cargar())); return; }
    const pcs = d.pcs || [];
    const otraRed = casa ? null : alerta("AVISO", TITULO_OTRA_RED, TEXTO_OTRA_RED,
      boton("Esta también es mi red", "red", "mini gris", async () => { if (await confiarEnRed()) this.cargar(); }));
    vaciar(this.cajaOtras, otraRed, el("p", { class: "muted peq" }, "Estas PCs pueden manejar el servidor desde la red de tu casa."),
      pcs.length ? el("div", { class: "lista-filas" }, pcs.map(p => {
        const yo = p.id === d.yo;
        return el("div", { class: "fila-item" }, orbe("monitor", yo ? "" : "gris"),
          el("div", { class: "fila-item-txt" }, el("span", { class: "pc-nombre" }, p.nombre ? el("b", { "data-no-tr": "" }, p.nombre) : el("b", {}, "PC sin nombre"), yo ? el("span", { class: "pill ok" }, "Esta PC") : null),
            el("span", { class: "muted peq" }, `Tiene acceso desde el ${fechaTxt(p.desde)} · Última vez: ${haceTxt(p.visto)}`)),
          yo ? el("span", { class: "muted peq" }, nombrePermiso(p.permiso)) : selectorPermiso(p, () => this.cargar()),
          boton("Quitar acceso", "basura", "mini rojo", () => this.quitarPC(p, yo)));
      })) : this.sinOtras());
    this.cajaQuien.classList.remove("oculto");
    pintarBitacora(this.bitacora);
  },
  async quitarPC(p, yo) {
    const txt = yo ? "Esta PC dejará de manejar el servidor. Para volver a entrar vas a necesitar un código nuevo."
      : `${p.nombre || "Esa PC"} ya no podrá manejar el servidor. Si la quieres de vuelta, dale un código nuevo.`;
    if (!await confirmar("Quitar acceso", txt, true)) return;
    try { await api("/api/agente/quitar", { id: p.id }); aviso("Acceso quitado."); }
    catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
    this.cargar();
  }
});
