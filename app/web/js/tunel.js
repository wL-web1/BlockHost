/* El tunel de playit.gg: uno para PC y otro para celular o consola. Que pasos ya estan los dice la PC del servidor (minipc/tunel.py) */
"use strict";

const Tunel = {
  nota: "Túnel de playit.gg",
  para: cel => cel ? "Bedrock (por internet)" : "Java (por internet)",
  // la direccion que ya tiene esa pestana para otras casas (la del router no: esa la cuida Paso)
  hay: (p, cel) => (p.direcciones || []).find(d => esDirInternet(d) && d.nota !== Paso.nota && esBedrock(d) === cel),
  abrir: pagina => hacer({ tipo: "abrir_tunel", pagina }),

  async pintar(cel, p, motivo, tambienRouter) {
    const ya = this.hay(p, cel);
    let e = {};
    if (!ya) e = await api("/api/tunel").catch(() => ({}));          // sin saberlo, los pasos salen sin marcar
    const guia = () => [el("ol", { class: "pasos-tunel" }, this.pasos(cel, e))];
    if (ya) return [this.probado = el("div", { class: "columna" }, this.listo(ya, cel)), masDetalles("Usar otro túnel", ...guia())];
    if (tambienRouter) return masDetalles("Prefiero un túnel de playit.gg", ...guia());
    return el("div", { class: "columna" }, motivo ? el("p", {}, motivo) : null, ...guia());
  },
  listo(d, cel, r) {
    const b = boton("Probar", "red", "mini pide-revisar", () => this.probar(d, cel));
    if (!r) return alerta("OK", "Ya tienes una dirección para otras casas", "Prueba si contesta antes de mandarla.", b);
    return alerta(r.contesta ? "OK" : r.dudoso ? "INFO" : "AVISO", r.contesta ? "La dirección funciona" : r.dudoso ? "Falta probarla con un amigo" : "La dirección no funciona", r.texto, b);
  },
  async probar(d, cel) {
    const r = await sinTocar([...this.probado.querySelectorAll(".btn")], () => api("/api/tunel/probar", { direccion: d.direccion, puerto: d.puerto || "", bedrock: cel }));
    vaciar(this.probado, this.listo(d, cel, r));
    decir(r.texto);
  },
  // cada paso: titulo, que hacer, su boton y si ya esta hecho
  pasos(cel, e) {
    const puerto = String(cel ? (PAGINAS.invitar.bedrock || {}).puerto || 19132 : puertoJuego());
    const campo = el("input", { type: "text", maxlength: "100", placeholder: cel ? "nombre.tun.ply.gg" : "nombre.joinmc.link", "aria-label": "Dirección del túnel", spellcheck: "false", autocapitalize: "off" });
    const enlace = (texto, pagina) => boton(texto, "enlace", "mini gris", () => this.abrir(pagina));
    const lista = [
      ["Instala playit.gg en la PC del servidor", "Es gratis. Descárgalo, ábrelo y termina de instalarlo.", enlace("Descargar playit.gg", "bajar"), e.puesto],
      ["Crea tu cuenta", "En su página, con tu correo. También es gratis.", enlace("Crear cuenta", "cuenta"), e.unido],
      ["Une esta PC a tu cuenta", "Abre playit en la PC del servidor. Te da un enlace: ábrelo con tu cuenta y acepta.", null, e.unido],
      ["Crea el túnel", cel ? "Toca New tunnel, elige Minecraft Bedrock (NetherNet) y marca la casilla que dice que es experimental." : `Elige tu PC y Minecraft Java. Deja el puerto ${puerto} y toca Create tunnel.`, enlace("Ver mis túneles", "tuneles")],
      cel ? ["Pasa los datos a Geyser", ["Abre el túnel, toca Configuration help y luego Geyser. Copia lo que sale en el archivo ", crudo((PAGINAS.invitar.bedrock || {}).archivo || "config.yml"), ". No se lo enseñes a nadie. Después reinicia el servidor."], enlace("Ver cómo se hace", "geyser")] : null,
      ["Copia la dirección y pégala aquí", "En el túnel, toca Copy address.", el("div", { class: "fila-tunel" }, campo, boton("Guardar", "check", "", () => this.guardar(campo, cel)))],
    ].filter(Boolean);
    return lista.map(([titulo, texto, accion, hecho], i) => el("li", { class: "paso-tunel" + (hecho ? " hecho" : "") },
      el("span", { class: "paso-num", "aria-hidden": "true" }, hecho ? ico("check") : String(i + 1)),
      el("div", { class: "columna" }, el("b", {}, titulo), hecho ? el("p", { class: "muted peq" }, "Ya está.") : [el("p", { class: "muted peq" }, texto), accion ? el("div", {}, accion) : null])));
  },
  async guardar(campo, cel) {
    const m = campo.value.trim().toLowerCase().match(/^([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?::(\d{1,5}))?$/);
    if (!m || !esDirInternet({ direccion: m[1] })) return errorCampo(campo, cel ? "Copia la dirección completa, como nombre.tun.ply.gg." : "Copia la dirección completa, como nombre.joinmc.link.");
    const p = await api("/api/proyecto"), nueva = { para: this.para(cel), direccion: m[1], puerto: m[2] || (cel ? "19132" : ""), nota: this.nota };
    // la del mismo tipo se cambia; la otra pestana no se toca
    const demas = (p.direcciones || []).filter(d => d.direccion !== m[1] && !(d.nota === this.nota && esBedrock(d) === cel));
    await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: [...demas, nueva] });
    PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs();
    aviso("Dirección guardada. Ya puedes mandarla a tus amigos.");
    await PAGINAS.invitar.cargar();
  },
};
