/* Actualizaciones de BlockDeck. La version se ve siempre al pie del menu; con una nueva solo le sale un punto. Todo lo demas
   (buscar, bajar, instalar y las novedades) esta en Ajustes > Acerca de, sin tapar nunca lo del servidor. */
"use strict";

const REVISAR_CADA_MS = 6 * 3600000, SONDEO_VIENDO_MS = 1000, SONDEO_MS = 3000, SONDEO_OCUPADA_MS = 60000;
const EN_CAMINO = ["nueva", "bajando", "lista"];          // mientras siga en uno de estos, lo que pidio la persona sigue en pie
const FIN_NOVEDADES = /^#+\s*(c[oó]mo instalar|how to install)/i;          // lo que sigue en la pagina de GitHub es para quien no la tiene

var Actualizacion = {     // var: otras pantallas la pueden leer aunque se llame antes de esta linea
  info: null, buscando: false, sondeo: null, reiniciando: false, pedida: false, version: "",
  // en que va: de aqui salen el punto del menu y lo que dice Acerca de
  estado() {
    const i = this.info;
    if (this.buscando) return "buscando";
    if (!i) return "sinrevisar";
    if (!i.hay) return i.error ? "sinred" : "aldia";
    if (!i.puede_instalar) return "manual";
    return i.descargando ? "bajando" : i.lista ? "lista" : i.error ? "fallo" : "nueva";
  },
  // sin `aMano` GitHub se revisa como mucho cada 6 horas: lo decide el programa
  async revisar(aMano) {
    if (this.buscando) return;
    if (aMano) { this.buscando = true; this.pintar(); }
    try { this.info = await api("/api/actualizacion" + (aMano ? "?forzar=1" : "")); this.version = this.info.actual; }
    catch (e) { if (aMano) this.info = { ...this.info, actual: this.version, hay: false, error: e.message }; }
    finally { this.buscando = false; }
    if (!EN_CAMINO.includes(this.estado())) this.pedida = false;          // si no, una descarga de horas despues la reiniciaria sola
    this.pintar();
    if (this.pedida && this.estado() === "lista") return this.seguir();
    this.sondear();
  },
  sondear() {
    clearTimeout(this.sondeo);
    const en = this.estado(), i = this.info || {};
    if (en === "bajando") this.sondeo = setTimeout(() => this.revisar(false), this.alaVista() ? SONDEO_VIENDO_MS : SONDEO_MS);
    else if (en === "nueva" && i.sola) this.sondeo = setTimeout(() => this.revisar(false), SONDEO_OCUPADA_MS);          // otro proceso la tenia ocupada
  },
  alaVista: () => actual === "ajustes" && PAGINAS.ajustes.cat === "acerca",
  pintar() { this.pintarMenu(); if (this.caja) this.pintarCaja(); },
  // al pie del menu: "v1.11.0", y un punto cuando hay otra
  pintarMenu() {
    const b = $("#verApp"), hay = !!(this.info && this.info.hay);
    b.textContent = this.version ? "v" + this.version : "";
    $("#verEntrada").textContent = this.version ? ["BlockDeck", this.version].join(" ") : "";
    b.classList.toggle("hay-nueva", hay);
    const dice = hay ? `Hay una versión nueva de BlockDeck: ${this.info.nueva}` : `BlockDeck ${this.version}`;
    b.title = tr(dice);
    b.setAttribute("aria-label", `BlockDeck ${b.textContent}` + (hay ? ". " + tr(dice) : ""));          // empieza por lo que se ve escrito
  },
  crear() { return this.caja = el("div", { class: "columna" }); },
  // [nivel, titulo, explicacion, boton]
  dice() {
    const i = this.info || {}, buscar = (texto = "Buscar actualizaciones") => boton(texto, "reiniciar", "gris", () => this.revisar(true));
    return {
      sinrevisar: () => ["INFO", "Todavía no se ha buscado", "BlockDeck busca solo al abrirse.", buscar()],
      buscando: () => ["INFO", "Buscando actualizaciones...", null, null],
      aldia: () => ["OK", "Tienes la versión más nueva", "BlockDeck busca solo al abrirse. También puedes buscar tú.", buscar()],
      sinred: () => ["AVISO", "No se pudo buscar", textoError(i.error), buscar("Buscar otra vez")],
      nueva: () => ["INFO", `Hay una versión nueva: ${i.nueva}`, "Tus servidores y mundos no se tocan.", boton("Actualizar ahora", "descarga", "", () => this.ahora())],
      bajando: () => ["INFO", `Descargando la ${i.nueva}`, this.pedida ? "Al terminar, BlockDeck se cierra y se abre solo." : "Puedes seguir usando BlockDeck.", null],
      lista: () => ["OK", `La ${i.nueva} está lista`, "BlockDeck se cierra y se abre solo en unos segundos. Tus servidores y mundos no se tocan.", boton("Actualizar ahora", "reiniciar", "", () => this.reiniciar())],
      fallo: () => ["AVISO", "No se pudo actualizar", textoError(i.error), boton("Reintentar", "reiniciar", "", () => this.ahora())],
      manual: () => ["INFO", `Hay una versión nueva: ${i.nueva}`, "Esta copia no se puede actualizar sola. Descárgala y ábrela.", boton("Descargar", "descarga", "", () => this.verPagina())]
    }[this.estado()]();
  },
  pintarCaja() {
    const i = this.info || {}, en = this.estado(), [nivel, titulo, texto, accion] = this.dice(), pct = i.pct || 0;
    const notas = i.notas && (i.hay || i.nueva === i.actual) ? novedades(i.notas) : null, abierta = $("details", this.caja);
    if (accion) accion.dataset.foco = "actualizar";          // aunque cambie de nombre es el mismo: no pierde el foco
    const caja = alerta(nivel, titulo, texto, accion);
    caja.dataset.act = en; caja.setAttribute("role", "status");
    if (en === "buscando") $(".icono", caja).replaceWith(el("span", { class: "girando", "aria-hidden": "true" }));
    if (en === "bajando") $(".texto", caja).append(barraTrabajo(pct, "Descarga de la versión nueva", "", "act"));
    const lista = !notas ? null : i.hay ? el("section", { class: "tarjeta" }, h3(0, 0, `Novedades de la ${i.nueva}`), notas) : masDetalles("Qué trae esta versión", notas);
    if (lista && !i.hay && abierta) lista.open = abierta.open;
    vaciar(this.caja,
      el("section", { class: "tarjeta acerca" },
        el("div", { class: "acerca-cab" }, el("img", { src: "/icono.png", alt: "", width: 40, height: 40 }),
          el("div", { class: "fila-item-txt" }, el("b", {}, "BlockDeck"), el("span", { class: "muted peq", id: "acercaVersion" }, this.version ? `Versión ${this.version}` : "—"))), caja),
      lista,
      el("div", { class: "ajustes-rejilla" },
        control(el("span", {}, el("b", {}, "Actualizar BlockDeck solo"), el("span", { class: "muted peq" }, "La nueva se descarga sola y se pone al abrir BlockDeck.")), this.interruptor()),
        control(el("span", {}, el("b", {}, "Todas las versiones"), el("span", { class: "muted peq" }, "Qué trajo cada una y cómo descargarla.")), boton("Ver", "enlace", "gris", () => this.verPagina(true)), "div")),
      el("p", { class: "aviso-mojang" }, "BlockDeck no es un producto oficial de Minecraft. No está aprobado ni asociado con Mojang ni Microsoft."));
  },
  verPagina: todas => hacer({ tipo: "abrir_pagina_blockhost", ...(todas ? { todas } : {}) }, "Abriendo la página de descarga..."),
  // un solo toque: la baja y, si la persona sigue aqui mirando, la pone
  async ahora() {
    if (this.estado() === "fallo") await this.revisar(true);          // vuelve a permitir la descarga que fallo
    if (!EN_CAMINO.includes(this.estado())) return;
    this.pedida = true;
    if (this.estado() === "nueva" && !(await hacer({ tipo: "descargar_actualizacion" })).ok) { this.pedida = false; return; }
    await this.revisar(false);
  },
  // termino de bajar: no se cierra BlockDeck en la cara de quien ya se fue a hacer otra cosa
  seguir() { this.pedida = false; if (this.alaVista() && !ventanaAbierta()) return this.reiniciar(); },
  interruptor() {
    const sw = interruptor(!this.info || this.info.sola !== false, { "aria-label": "Actualizar BlockDeck solo" });
    sw.addEventListener("change", async () => {
      const r = await sinTocar([sw], () => hacer({ tipo: "actualizar_solo", activo: sw.checked }));
      if (!r.ok) sw.checked = !sw.checked;
      else if (this.info) this.info.sola = sw.checked;
      if (r.ok && sw.checked) this.revisar(false);
    });
    return sw;
  },
  // sin preguntar: pantalla "Actualizando…", BlockDeck se cierra y se vuelve a abrir en la misma seccion
  async reiniciar() {
    if (this.reiniciando) return;
    this.reiniciando = true;
    const seccion = seccionActual();
    localStorage.setItem("seccionAlVolver", seccion);
    const pantalla = el("div", { class: "pantalla-actualizando", role: "alert", "aria-live": "assertive" },
      el("div", { class: "pa-caja" }, el("span", { class: "girando pa-girando", "aria-hidden": "true" }),
        el("h2", {}, "Actualizando…"), el("p", { class: "muted" }, "BlockDeck se vuelve a abrir en unos segundos.")));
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

// las notas de GitHub (titulos, viñetas y **negritas**) como texto de verdad: nada de lo que traen se interpreta como HTML
function novedades(texto) {
  const caja = el("div", { class: "novedades", "data-no-tr": "" });
  const conNegritas = t => t.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/`/g, "").split(/\*\*(.+?)\*\*/).map((p, i) => i % 2 ? el("b", {}, p) : p);
  let lista = null;
  for (const linea of String(texto).split(/\r?\n/)) {
    if (FIN_NOVEDADES.test(linea)) break;
    const t = linea.trim(), vineta = /^[-*]\s+(.+)/.exec(t), titulo = /^#+\s*(.+)/.exec(t);
    if (vineta) { if (!lista) caja.append(lista = el("ul")); lista.append(el("li", {}, conNegritas(vineta[1]))); continue; }
    lista = null;
    if (t) caja.append(el(titulo ? "h4" : "p", {}, conNegritas(titulo ? titulo[1] : t)));
  }
  return caja;
}
$("#verApp").addEventListener("click", () => irA("ajustes/acerca"));
setInterval(() => { if (sesionActiva) Actualizacion.revisar(false); }, REVISAR_CADA_MS);
