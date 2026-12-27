/* Traer un servidor o un mundo que ya tienes: una carpeta, un .zip o un respaldo. Lo usan crear.js y mundos.js */
"use strict";

const numeroVersion = v => String(v).split(".").map(Number).concat(0, 0).slice(0, 3);
const Traer = {
  PARA: { id: "traer", dibujo: "cofre", titulo: "Lo que ya tienes", tipos: [] },
  // no hay version mas vieja que el mundo: un mundo no se puede bajar de version
  sirve(info, version) {
    const a = numeroVersion(info.version_mundo || info.version), b = numeroVersion(version), i = a.findIndex((n, k) => n !== b[k]);
    return i < 0 || a[i] < b[i];
  },
  // los dos botones para elegir. alTener(info) recibe que es
  botones(donde, alTener) {
    const archivo = el("input", { type: "file", accept: ".zip,.gz,.tgz", class: "oculto", "aria-label": "Archivo .zip o respaldo" });
    const mirar = async pedido => {
      vaciar(donde, el("p", { class: "muted", role: "status" }, el("span", { class: "girando" }), " Viendo qué hay dentro. Si es grande, tarda un poco."));
      let r;
      try { r = await pedido(); } catch (e) { return vaciar(donde, alerta("AVISO", "Eso no se puede traer", textoError(e.message))); }
      vaciar(donde);
      if (!r.cancelado) alTener(r);
    };
    archivo.addEventListener("change", () => { const f = archivo.files[0]; archivo.value = ""; if (f) mirar(() => api("/api/traer/archivo", f)); });
    return el("div", { class: "inst-herr" }, archivo, boton("Elegir un archivo", "capas", "", () => archivo.click()),
      boton("Elegir una carpeta", "carpeta", "gris", () => mirar(() => api("/api/traer/carpeta", {}))));
  },
  // ---- en el asistente de crear
  elegir(pag) {
    const donde = el("div", { class: "columna" });
    vaciar(pag.contenido, el("h2", { class: "inst-titulo" }, "Trae lo que ya tienes"),
      el("p", { class: "muted" }, "Un respaldo de BlockDeck, un servidor de Aternos o de otro programa, o un mundo tuyo. Se copia: el original no se toca."),
      this.botones(donde, info => this.usar(pag, info)), donde);
  },
  usar(pag, info) {
    const s = pag.sel, propio = info.clase === "servidor";
    Object.assign(s, { para: { ...this.PARA, tipos: propio ? [info.tipo] : TIPOS_SRV.map(t => t[0]) }, traido: { ...info, confio: false }, cambio: null,
      tipo: info.tipo, version: info.version, suya: true, snapshots: false, loader: info.loader || null, motd: info.nombre || s.motd });
    pag.ir(2);
  },
  resumen(info) {
    const n = info.mundos.length, partes = [n === 1 ? "1 mundo" : `${n} mundos`];
    if (info.mods) partes.push(info.tipo === "paper" || info.tipo === "purpur" ? `${info.mods} plugins` : `${info.mods} mods`);
    return el("span", { class: "muted peq" }, partes.map(p => [tr(p), " · "]), mbTxt(info.mb));
  },
  avisos(info) {
    const res = [];
    if (info.sin_revisar.length) {
      const chk = el("input", { type: "checkbox", checked: info.confio, id: "traerConfio" });
      chk.addEventListener("change", () => { info.confio = chk.checked; });
      res.push(el("div", { class: "alerta AVISO" }, ico("alerta"), el("div", { class: "texto" },
        el("div", { class: "alerta-titulo" }, "Hay archivos que no están en Modrinth"), crudo(info.sin_revisar.join(", "), "peq"),
        el("p", { class: "muted peq" }, "BlockDeck no puede revisarlos, así que se copian apagados. Sin ellos, algunas cosas del mundo pueden desaparecer."),
        el("label", { class: "fila-chk peq" }, chk, el("span", {}, "Sé de dónde salieron. Déjalos prendidos.")))));
    }
    if (info.sin_cuenta) res.push(alerta("AVISO", "Aquí hay que tener Minecraft comprado", "En tu servidor de antes podía entrar cualquiera con cualquier nombre. Esos jugadores no van a poder entrar."));
    else if (info.abierto) res.push(alerta("INFO", "Solo entra quien tú digas", "Tu servidor de antes no tenía lista blanca. Agrega a tus amigos en Jugadores."));
    return res;
  },
  pedido: info => ({ traer: { confio: info.confio } }),
  // ---- en Mundos: uno mas para el servidor de siempre
  async mundo(pag) {
    const donde = el("div", { class: "columna" });
    const ventana = modal("Traer un mundo", el("div", { class: "columna" },
      el("p", { class: "muted" }, "De tu Minecraft, de Aternos o de Realms. Se copia: el original no se toca."),
      this.botones(donde, r => cerrar(r)), donde), [{ texto: "Cancelar", clase: "gris", valor: null }]);
    const cerrar = $("#modal").cerrar, info = await ventana;          // la suya: al llegar la respuesta puede haber otra abierta
    if (!info) return;
    const usados = new Set(pag.datos.mundos.map(m => m.nombre.toLowerCase()));
    const base = (info.nombre || "mundo").normalize("NFKD").replace(/[^A-Za-z0-9_ -]/g, "").trim().replace(/ +/g, "_").slice(0, 34) || "mundo";
    let libre = base;
    for (let i = 2; usados.has(libre.toLowerCase()); i++) libre = `${base}_${i}`;
    const nombre = await pedir("Traer un mundo", "Nombre", libre, `Minecraft ${info.version_mundo || info.version} · ${mbTxt(info.mb)}`, "Traer mundo", nombreMundoMalo);
    if (nombre === null) return;
    await operacionLarga(pag, "Copiando el mundo...", { tipo: "mundo_traer", nombre });
  }
};
