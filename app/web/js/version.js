/* Cambiar la version o el tipo del servidor que ya se tiene. Usa la lista de versiones de crear.js */
"use strict";

const CambioVersion = {
  PARA: { id: "version", dibujo: "mesa", titulo: "", tipos: TIPOS_SRV.map(t => t[0]) },
  ESTADOS: { cambia: ["reiniciar", "Se cambian por los de esa versión"], apaga: ["alerta", "Se apagan: no hay para esa versión, o no están en Modrinth"], sigue: ["check", "Siguen igual"] },
  async abrir(pag) {
    irA("instalar");
    let r;
    try { r = await api("/api/version/revisar", {}); } catch (e) {
      Object.assign(pag.sel, { cambio: {} }); pag.paso = 5; pag.vista = "asistente";
      return vaciar(pag.cuerpo, noCargo("No se pudo revisar", e.message, () => this.abrir(pag)));
    }
    Object.assign(pag.sel, { para: this.PARA, pack: null, traido: null, cambio: { tipo: r.tipo, version: r.version }, tipo: r.tipo, version: null, suya: false, snapshots: false, loader: null });
    pag.vista = "asistente"; pag.ir(5);
  },
  pintar(pag) {
    const s = pag.sel;
    pag.resumen = el("div", { class: "inst-resumen" }); pag.sinRed = el("div"); pag.motor = el("div"); pag.avisoVer = el("div", { class: "columna" });
    this.mods = el("div", { class: "columna", role: "status" }); this.listo = false;
    vaciar(pag.contenido, pag.sinRed,
      el("section", { class: "tarjeta version-ahora" }, dibujoTipo(s.cambio.tipo), el("div", { class: "columna apretada" }, el("span", { class: "muted peq" }, "Ahora tienes"),
        el("b", {}, `Minecraft ${s.cambio.version} · ${NOMBRE_TIPO[s.cambio.tipo]}`)), el("span", { class: "espacio" }), this.cargador = el("div", { class: "version-cargador" })),
      tarjeta(null, null, "¿A cuál quieres cambiar?", pag.resumen, pag.motor, pag.versiones()),
      pag.avisoVer, this.mods,
      el("p", { class: "muted peq" }, "Primero se hace un respaldo. Si el servidor no prende, todo vuelve a quedar como estaba. Tarda de 5 a 15 minutos y nadie puede jugar mientras tanto."));
    pag.pintarMotor(); pag.cargarVersiones();
    Cargador.enVersion(this.cargador);
  },
  igual(s) { return s.version === s.cambio.version && s.tipo === s.cambio.tipo; },
  // que pasa con cada mod: se mira cada vez que se elige otra version
  async revisar(pag) {
    const s = pag.sel, clave = `${s.tipo}|${s.version}`;
    this.listo = false; this.clave = clave; pag.revisar();
    if (this.igual(s)) return vaciar(this.mods, el("p", { class: "muted" }, "Es la que ya tienes. Elige otra versión u otro tipo."));
    vaciar(this.mods, el("p", { class: "muted" }, el("span", { class: "girando" }), " Revisando tus mods y plugins..."));
    let r;
    try { r = await api("/api/version/revisar", { servidor: s.tipo, version: s.version }); }
    catch (e) { return this.clave === clave && vaciar(this.mods, noCargo("No se pudo revisar", e.message, () => this.revisar(pag))); }
    if (this.clave !== clave || pag.paso !== 5) return;
    this.listo = true; pag.revisar();
    vaciar(this.mods, r.pierde ? alerta("CRITICO", r.pierde === "mods" ? "Tus mods dejan de funcionar" : "Tus plugins dejan de funcionar",
      r.pierde === "mods" ? "Ese tipo de servidor no usa mods. Lo que pusieron en el mundo desaparece." : "Ese tipo de servidor no usa plugins. Sus protecciones y comandos dejan de servir.") : null, this.lista(r));
  },
  lista(r) {
    if (!r.mods.length) return null;
    return tarjeta(null, null, r.usa === "plugins" ? "Tus plugins" : "Tus mods",
      Object.entries(this.ESTADOS).map(([estado, [icono, titulo]]) => {
        const suyos = r.mods.filter(m => m.estado === estado);
        return suyos.length ? el("div", { class: "version-grupo", "data-estado": estado }, ico(icono), el("div", { class: "version-textos" }, el("b", {}, titulo), crudo(suyos.map(m => m.archivo).join(", "), "muted peq"))) : null;
      }),
      r.mods.some(m => m.estado === "apaga") ? el("p", { class: "muted peq" }, "Los apagados no se borran: están en Contenido. Sin un mod, lo que puso en el mundo puede desaparecer.") : null,
      r.sumar ? el("p", { class: "muted peq" }, `Se agregan los que hacen falta para los demás: ${r.sumar}.`) : null);
  },
  async aplicar(pag) {
    const s = pag.sel;
    let r;
    try { r = await api("/api/accion", { tipo: "cambiar_version", servidor: s.tipo, version: s.version, loader: s.loader || "" }); } catch (e) { return aviso(e.message, "mal"); }
    if (r && r.cancelado) return;
    if (r && r.ok === false) return aviso(r.mensaje || "No se pudo empezar. Prueba otra vez.", "mal");
    pag.mirando = true; pag.vista = null; programar();
  }
};
