/* Ajustes: todo lo que se ajusta, en grupos parejos (mapa.js). Lo del servidor lo arma servidor.js, y las reglas del juego mundo.js */
"use strict";

definir("ajustes", {
  ...PaginaGrupos,
  ...PiezasServidor,
  crear(r) {
    this.armar(r);
    this.filasPest.apariencia.parentNode.classList.add("barra-gustos"); this.filasPest.apariencia.after(CambiosGusto.botones());
  },
  piezas() {
    // apariencia
    this.temaBtns = {};
    const tema = el("div", { class: "segmentos", role: "group", "aria-label": "Tema de colores" },
      [["oscuro", "luna", "Oscuro"], ["claro", "sol", "Claro"]].map(([v, i, t]) =>
        this.temaBtns[v] = el("button", { type: "button", class: "segmento", onclick: () => aplicarTema(v) }, ico(i), t)));
    const marcarTema = t => { for (const [k, b] of Object.entries(this.temaBtns)) { b.classList.toggle("activo", k === t); b.setAttribute("aria-pressed", String(k === t)); } };
    alCambiarTema.push(marcarTema); marcarTema(document.body.classList.contains("oscuro") ? "oscuro" : "claro");    this.sesion = el("div", { class: "columna" });
    return {
      letra: { titulo: "Colores y letra", nodos: panelApariencia(tema) },
      ...PiezasPersonalizar.piezas(),
      avisos: { nodos: PanelAvisos.crear(), cargar: () => PanelAvisos.cargar() },
      seguridad: { clase: "pide-revisar", nodos: $("#pag-seguridad"), cargar: () => PAGINAS.seguridad.cargar() },
      sesion: { nodos: this.sesion, cargar: () => this.pintarSesion() },
      reglas: { nodos: $("#pag-reglas"), cargar: () => PAGINAS.reglas.cargar() },
      ...this.piezasServidor()
    };
  },
  pintarSesion() {
    const s = sesionInfo || {}, local = s.modo === "local";
    vaciar(this.sesion,
      el("div", { class: "ajustes-rejilla" },
        control("Servidor abierto", el("span", { class: "ctl-dato" }, local ? "Esta PC" : (s.host || "—")), "div"),
        s.windows || s.agente ? null : control("Usuario de Linux", el("span", { class: "ctl-dato" }, s.usuario || "—"), "div"),
        s.windows || s.agente ? null : control("Cierre automático", el("span", { class: "ctl-dato" }, "20 min sin uso"), "div"),
        control("Versión de BlockDeck", el("span", { class: "ctl-dato" }, Actualizacion && Actualizacion.info ? Actualizacion.info.actual : "—",
          botonIco("reiniciar", "mini gris", "Buscar actualizaciones", () => Actualizacion.revisar(true))), "div"),
        control("Actualizar BlockDeck solo", Actualizacion.interruptor())),
      miAcceso(),
      el("div", { class: "pie-cat" }, boton("Cambiar de servidor", "servidor", "gris", cambiarServidor), el("span", { class: "espacio" }),
        boton("Cerrar sesión", "salir", "rojo", cerrarSesion)),
      el("p", { class: "muted peq aviso-mojang" }, "BlockDeck no es un producto oficial de Minecraft. No está aprobado ni asociado con Mojang ni Microsoft."));
  }
});
