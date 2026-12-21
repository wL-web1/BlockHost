/* Actualizaciones de BlockHost */
"use strict";

var Actualizacion = {     // var: pintarSesion la puede leer aunque se llame antes de esta linea
  info: null, mostrada: false, sondeo: null, reiniciando: false, errorAvisado: null,
  async revisar(aMano) {
    let i;
    try { i = await api("/api/actualizacion" + (aMano ? "?forzar=1" : "")); }
    catch (e) { if (aMano) aviso(e.message, "mal"); return; }
    this.info = i;
    if (PAGINAS.ajustes && PAGINAS.ajustes.cat === "sesion") PAGINAS.ajustes.pintarSesion();
    if (i.hay && i.puede_instalar) {          // se baja sola: indicador / "Reiniciar para actualizar" arriba
      this.pintarBarra();
      if (aMano && !i.error) aviso(i.lista ? "La actualización está lista." : "Descargando actualización…");
    } else if (i.hay) this.mostrar(aMano);     // no se puede instalar sola (carpeta protegida...): "Descargar" abre la pagina
    else if (aMano) aviso(i.error || `Ya tienes la version mas nueva (${i.actual}).`, i.error ? "mal" : "bien");
    clearTimeout(this.sondeo);
    if (i.descargando) this.sondeo = setTimeout(() => this.revisar(false), 3000);
    // otro proceso tenia la actualizacion ocupada: se vuelve a probar en un rato
    else if (i.hay && i.puede_instalar && !i.lista && !i.error) this.sondeo = setTimeout(() => this.revisar(false), 60000);
  },
  // arriba, junto al nombre del servidor: discreto mientras baja; boton cuando esta lista
  pintarBarra() {
    const i = this.info, barra = $(".barra-sup");
    if (!barra) return;
    let caja = $("#actBarra");
    if (!caja) { caja = el("span", { id: "actBarra", class: "act-barra", role: "status", "aria-live": "polite" }); barra.insertBefore(caja, $("#infoConexion")); }
    if (i.descargando) vaciar(caja, el("span", { class: "act-bajando" }, el("span", { class: "girando", "aria-hidden": "true" }), "Descargando actualización…"));
    else if (i.lista) vaciar(caja, boton("Reiniciar para actualizar", "reiniciar", "mini act-reiniciar", () => this.reiniciar()));
    else if (i.error) {
      vaciar(caja, el("span", { class: "act-error", title: i.error }, ico("alerta"), "Falló la actualización"),
        boton("Reintentar", null, "mini gris", () => this.revisar(true)));
      if (this.errorAvisado !== i.error) { this.errorAvisado = i.error; aviso(i.error, "mal"); }     // el detalle, una vez
    }
    else caja.remove();
  },
  mostrar(aMano) {
    if (this.mostrada && !aMano) return;
    this.mostrada = true;
    const i = this.info, viejo = $("#bannerActualizacion");
    if (viejo) viejo.remove();
    const caja = el("div", { id: "bannerActualizacion", class: "banner-act", role: "status" },
      orbe("descarga", ""),
      el("div", { class: "fila-item-txt" }, el("b", {}, `Hay una version nueva de BlockHost: ${i.nueva}`),
        el("span", { class: "muted peq" }, `Tienes la ${i.actual}. Tus servidores y mundos no se tocan.`)),
      el("div", { class: "grupo-btn" },
        i.notas ? boton("Novedades", "lista", "mini gris", () => modal([orbe("info", ""), "Novedades de la " + i.nueva],
          el("pre", { class: "notas-version" }, i.notas), [{ texto: "Cerrar", valor: null }])) : null,
        boton("Descargar", "descarga", "mini", () => hacer({ tipo: "abrir_pagina_blockhost" }, "Abriendo la pagina de descarga...")),
        botonIco("x", "mini gris", "Mas tarde", () => caja.remove())));
    document.body.append(caja);
  },
  // sin preguntar: pantalla "Actualizando…", BlockHost se cierra y se vuelve a abrir en la misma seccion
  async reiniciar() {
    if (this.reiniciando) return;
    this.reiniciando = true;
    const seccion = seccionActual();
    localStorage.setItem("seccionAlVolver", seccion);
    const pantalla = el("div", { class: "pantalla-actualizando", role: "alert", "aria-live": "assertive" },
      el("div", { class: "pa-caja" }, el("span", { class: "girando pa-girando", "aria-hidden": "true" }),
        el("h2", {}, "Actualizando…"), el("p", { class: "muted" }, "BlockHost se vuelve a abrir en unos segundos.")));
    document.body.append(pantalla);
    try {
      const r = await api("/api/accion", { tipo: "reiniciar_actualizacion", seccion });
      if (!r.ok) throw new Error(r.mensaje || "No se pudo actualizar.");
    } catch (e) {
      this.reiniciando = false; pantalla.remove(); localStorage.removeItem("seccionAlVolver");
      return aviso(e.message || "No se pudo actualizar.", "mal");
    }
    // la version nueva abre su propia ventana: esta se cierra cuando el programa viejo deja de contestar
    const esperar = () => setTimeout(() => apiReal("/api/ping").then(esperar, () => window.close()), 1500);
    esperar();
  }
};
