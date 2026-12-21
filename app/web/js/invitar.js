/* Invitar amigos: las direcciones para copiar y la entrada desde otras casas (router o tunel) */
"use strict";

// la entrada del router (app/paso.py). La direccion abierta se guarda sola en "Como entrar" y se corrige si cambia
const Paso = {
  nota: "Entrada abierta en tu router",
  async revisar() { const r = await api("/api/paso"); await this.anotar(r); return r; },
  async anotar(r) {
    if (!["abierto", "cerrado", "proveedor"].includes(r.estado)) return;       // no contesto: no se sabe, no se toca nada
    const p = await api("/api/proyecto"), antes = p.direcciones || [];
    const nuevas = antes.filter(d => d.nota !== this.nota);
    if (r.estado === "abierto") nuevas.push({ para: "Java (por internet)", direccion: r.ip, puerto: r.puerto, nota: this.nota });
    if (JSON.stringify(nuevas) === JSON.stringify(antes) || nuevas.length > 12) return;
    await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: nuevas });
    PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs();
  },
};

definir("invitar", {
  crear(r) {
    this.dirs = el("div"); this.fuera = el("div", { class: "columna" });
    vaciar(r, el("div", {}, boton("Volver", "volver", "gris", () => irA("inicio"))),
      tarjeta(0, 0, "Tu dirección", this.dirs),
      tarjeta(0, 0, "Desde otra casa", this.fuera));
  },
  async cargar() {
    this.pintarDirs(await api("/api/proyecto"));
    await this.revisar();
  },
  pintarDirs(p) {
    const guardadas = p.direcciones || [], casa = guardadas.some(d => !esDirInternet(d)) ? [] : (p.sugeridas || []).slice(0, 1);
    vaciar(this.dirs, el("div", { class: "lista-dirs" }, [...guardadas.filter(esDirInternet), ...guardadas.filter(d => !esDirInternet(d)), ...casa].map(d => {
      const completa = d.direccion + (d.puerto && d.puerto !== "25565" ? ":" + d.puerto : "");
      return el("div", { class: "fila-dir" }, el("div", { class: "dir-txt" }, el("b", {}, esDirInternet(d) ? "Desde otra casa" : "En tu casa"),
        crudo(d.para, "muted peq")), el("code", { class: "dir-valor" }, completa), botonCopiar(completa));
    })));
  },
  async revisar() {
    vaciar(this.fuera, el("p", { class: "muted" }, el("span", { class: "girando" }), " Revisando tu router..."));
    let r;
    try { r = await Paso.revisar(); }
    catch (e) { return vaciar(this.fuera, alerta("AVISO", "No se pudo revisar el router", e.message, boton("Reintentar", "reiniciar", "mini", () => this.revisar()))); }
    this.pintarDirs(await api("/api/proyecto"));
    if (r.estado === "abierto") return vaciar(this.fuera,
      alerta("OK", "La entrada está abierta", "Tus amigos entran con la dirección de arriba. Si tu compañía de internet la cambia, aquí sale la nueva."),
      el("div", { class: "pie-cat" }, el("span", { class: "espacio" }), boton("Cerrar la entrada", "candado", "gris solo-dueno", () => this.cambiar(false))));
    if (r.estado === "cerrado") return vaciar(this.fuera,
      el("p", {}, "BlockHost puede abrir la entrada en tu router. Solo se abre Minecraft, nada más de tu PC."),
      el("div", { class: "pie-cat" }, el("span", { class: "espacio" }), boton("Abrir la entrada", "enlace", "solo-dueno", () => this.cambiar(true))));
    this.pintarTunel(r);
  },
  async cambiar(abrir) {
    if (!abrir && !await confirmar("Cerrar la entrada", "Tus amigos de otras casas ya no podrán entrar.", true)) return;
    const r = await hacer({ tipo: "paso", abrir });
    if (!r.ok && /lista blanca/.test(r.mensaje || "")) return vaciar(this.fuera, alerta("AVISO", "Primero activa la lista blanca", "Así solo entran tus amigos.",
      boton("Ver la lista blanca", "candado", "mini", () => irA("jugadores"))));
    await this.revisar();
  },
  // el router no puede: un tunel de playit.gg, paso a paso
  pintarTunel(r) {
    const dir = el("input", { type: "text", maxlength: "100", placeholder: "nombre.gl.joinmc.link", "aria-label": "Dirección del túnel", spellcheck: "false", autocapitalize: "off" });
    const paso = (n, t, ...x) => el("li", { class: "paso-tunel" }, el("span", { class: "paso-num", "aria-hidden": "true" }, String(n)), el("div", { class: "columna" }, el("b", {}, t), ...x));
    const yaTiene = ((PAGINAS.inicio.p || {}).direcciones || []).some(d => esDirInternet(d) && d.nota !== Paso.nota);
    vaciar(this.fuera, yaTiene ? alerta("OK", "Ya tienes una dirección para otras casas", "Es la de arriba.") : el("p", {}, r.texto),
      (yaTiene ? (...h) => masDetalles("Usar otro túnel", ...h) : (...h) => el("div", { class: "columna" }, ...h))(
        el("ol", { class: "pasos-tunel" },
          paso(1, "Instala playit.gg en la PC del servidor", el("p", { class: "muted peq" }, "Es gratis y la dirección no cambia. Crea tu cuenta y sigue sus pasos."),
            el("div", {}, boton("Abrir playit.gg", "enlace", "gris", () => hacer({ tipo: "abrir_tunel" })))),
          paso(2, "Crea un túnel", el("p", { class: "muted peq" }, "Elige Minecraft Java y deja el puerto como está.")),
          paso(3, "Pega aquí la dirección que te dio", el("div", { class: "fila-tunel" }, dir, boton("Guardar", "check", "", () => this.guardarTunel(dir.value)))))));
  },
  async guardarTunel(texto) {
    const m = texto.trim().toLowerCase().match(/^([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?::(\d{1,5}))?$/);
    if (!m || !esDirInternet({ direccion: m[1] })) return aviso("Copia la dirección completa, como nombre.gl.joinmc.link.", "mal");
    const p = await api("/api/proyecto");
    await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: [...(p.direcciones || []).filter(d => d.direccion !== m[1]),
      { para: "Java (por internet)", direccion: m[1], puerto: m[2] || "", nota: "Túnel de playit.gg" }] });
    PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs();
    aviso("Dirección guardada. Ya puedes mandarla a tus amigos.");
    this.pintarDirs(PAGINAS.inicio.p); this.pintarTunel({ texto: "" });
  },
});
