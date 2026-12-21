/* Ayudantes: quien mas puede manejar este servidor, y que hizo cada quien */
"use strict";

definir("ayudantes", {
  cada: null,
  crear(r) {
    this.cajaOtras = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    vaciar(r, barraPag(el("p", { class: "muted" }, "Quién más puede manejar este servidor."), el("span", { class: "espacio" }), boton("Invitar a alguien a ayudar", "llave", "solo-dueno", invitarAyudante)),
      this.cajaPcs = el("section", { class: "tarjeta cat-panel", "data-cat": "otras" }, h3(0, 0, "Desde otra PC"), this.cajaOtras,
        pie(this.btnOtra = boton("Agregar otra PC", "mas", "gris solo-dueno", () => { agregarOtraPC(() => this.cargar()); }))),
      this.cajaQuien = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Quién hizo qué", el("span", { class: "acciones" }, Bitacora.selector)), Bitacora.caja));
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
      return vaciar(this.cajaOtras, this.sinOtras(), porSSH() ? null : await Privada.fila());
    let d;
    let casa = true, otraCasa = null;
    try { d = await api("/api/agente/pcs"); casa = (await api("/api/agente/red").catch(() => ({ casa: true }))).casa; otraCasa = await Privada.fila(); }
    catch (e) { if (e.message !== "Sin sesion") vaciar(this.cajaOtras, noCargo("No se pudo ver la lista de PCs", e.message, () => this.cargar())); return; }
    const pcs = d.pcs || [];
    const otraRed = casa ? null : alerta("AVISO", TITULO_OTRA_RED, TEXTO_OTRA_RED,
      boton("Esta también es mi red", "red", "mini gris", async () => { if (await confiarEnRed()) this.cargar(); }));
    vaciar(this.cajaOtras, otraRed, el("p", { class: "muted peq" }, "Estas PCs pueden manejar el servidor."),
      pcs.length ? el("div", { class: "lista-filas" }, pcs.map(p => {
        const yo = p.id === d.yo;
        return el("div", { class: "fila-item", "data-pc": p.id }, orbe("monitor", yo ? "" : "gris"),
          el("div", { class: "fila-item-txt" }, el("span", { class: "pc-nombre" }, p.nombre ? el("b", { "data-no-tr": "" }, p.nombre) : el("b", {}, "PC sin nombre"),
            yo ? el("span", { class: "pill ok" }, "Esta PC") : null, p.vencida ? el("span", { class: "pill aviso" }, "Terminó") : p.pausada ? el("span", { class: "pill aviso" }, "En pausa") : null),
            el("span", { class: "peq" }, quePuede(p.permiso, p.puede)),
            el("span", { class: "muted peq" }, `Tiene acceso desde el ${fechaTxt(p.desde)} · Última vez: ${haceTxt(p.visto)}`),
            p.vence ? el("span", { class: "muted peq" }, p.vencida ? "Su acceso se acabó. Para que vuelva, haz otra invitación." : `Vale hasta el ${fechaTxt(p.vence)}`) : null),
          el("div", { class: "grupo-btn" }, yo ? el("span", { class: "muted peq" }, nombrePermiso(p.permiso)) : selectorPermiso(p, () => this.cargar()),
            yo || p.vencida ? null : boton(p.pausada ? "Reanudar" : "Pausar", p.pausada ? "play" : "pausa", "mini gris", () => this.pausarPC(p)),
            boton("Quitar acceso", "basura", "mini rojo", () => this.quitarPC(p, yo))));
      })) : this.sinOtras(), otraCasa);
    this.cajaQuien.classList.remove("oculto");
    Bitacora.pintar();
  },
  // en pausa no entra, pero sigue en la lista con su permiso: se le devuelve con un toque
  async pausarPC(p) {
    try {
      const r = await api("/api/agente/pausar", { id: p.id, pausada: !p.pausada });
      if (!r.ok) throw new Error(r.error || "Esa PC ya no tiene acceso.");
      aviso(p.pausada ? "Ya puede entrar otra vez." : "En pausa: ya no puede entrar.");
    } catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
    this.cargar();
  },
  async quitarPC(p, yo) {
    const txt = yo ? "Esta PC dejará de manejar el servidor. Para volver a entrar vas a necesitar otra invitación."
      : `${p.nombre || "Esa PC"} ya no podrá manejar el servidor. Si la quieres de vuelta, haz otra invitación.`;
    if (!await confirmar("Quitar acceso", txt, true)) return;
    try { await api("/api/agente/quitar", { id: p.id }); aviso("Acceso quitado."); }
    catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
    this.cargar();
  }
});
