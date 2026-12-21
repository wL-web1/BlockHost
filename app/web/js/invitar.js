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
    if (r.estado === "abierto" && r.bedrock) nuevas.push({ para: "Bedrock (por internet)", direccion: r.ip, puerto: r.bedrock, nota: this.nota });
    if (JSON.stringify(nuevas) === JSON.stringify(antes) || nuevas.length > 12) return;
    await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: nuevas });
    PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs();
  },
};

definir("invitar", {
  crear(r) {
    this.dirs = el("div"); this.fuera = el("div", { class: "columna" }); this.causas = el("div", { class: "columna" });
    this.necesitan = tarjeta(0, 0, "Tus amigos necesitan esto", el("div", { class: "columna", id: "paraJugar" })); this.necesitan.classList.add("oculto");
    this.amigo = el("input", { type: "text", maxlength: "17", placeholder: "Nombre en Minecraft", "aria-label": "Nombre en Minecraft", spellcheck: "false", autocapitalize: "off" });
    this.amigo.addEventListener("keydown", e => { if (e.key === "Enter") btnAmigo.click(); });
    const btnAmigo = boton("Revisar", "buscar", "", () => this.porQue());
    vaciar(r, el("div", {}, boton("Volver", "volver", "gris", () => irA("inicio"))),
      tarjeta(0, 0, "Tu dirección", this.dirs),
      this.necesitan,
      tarjeta(0, 0, "Desde otra casa", this.fuera),
      tarjeta(0, 0, "¿Tu amigo no puede entrar?", el("p", { class: "muted" }, "Escribe su nombre y BlockHost busca la causa."), el("div", { class: "fila-tunel", id: "porQue" }, this.amigo, btnAmigo), this.causas));
  },
  async cargar() {
    this.pintarDirs(await api("/api/proyecto"));
    ParaJugar.cargar(this.necesitan);
    await this.revisar();
  },
  pintarDirs(p) {
    const guardadas = p.direcciones || [], casa = guardadas.some(d => !esDirInternet(d)) ? [] : (p.sugeridas || []).slice(0, 1).map(d => ({ ...d, para: tr(d.para) }));
    const todas = [...guardadas.filter(esDirInternet), ...guardadas.filter(d => !esDirInternet(d)), ...casa];
    const mejor = todas.find(d => !/bedrock/i.test(d.para)) || todas[0], completaDe = d => d.direccion + (d.puerto && d.puerto !== "25565" ? ":" + d.puerto : "");
    const otras = el("div", { class: "lista-dirs" }, todas.map(d => {
      const completa = completaDe(d);
      return el("div", { class: "fila-dir" }, el("div", { class: "dir-txt" }, el("b", {}, esDirInternet(d) ? "Desde otra casa" : "En tu casa"),
        crudo(d.para, "muted peq")), el("code", { class: "dir-valor" }, completa), botonCopiar(completa));
    }));
    if (!mejor) return vaciar(this.dirs, vacioBonito("letrero", "Sin direcciones", "Agrega lo que tus amigos escriben en Minecraft para entrar.",
      boton("Agregar direcciones", "mas", "mini no-mirar", async () => { await PAGINAS.inicio.editarDirs(true); this.pintarDirs(await api("/api/proyecto")); })));
    const texto = completaDe(mejor);
    vaciar(this.dirs, el("div", { class: "invitacion" },
      el("div", { class: "columna" }, otras,
        el("p", { class: "muted peq" }, "En Minecraft: Multijugador, Agregar servidor, y pegan la dirección."),
        el("div", {}, boton("Copiar invitación", "copiar", "", () => this.copiarInvitacion(texto)))),
      el("figure", { class: "qr-caja" }, dibujoQR(texto, "Código QR con la dirección"), el("figcaption", { class: "muted peq" }, "Para el celular"))));
  },
  async copiarInvitacion(dir) {
    const v = ((ultimoEstado || {}).minecraft || {}).estado || {}, nombre = (PAGINAS.inicio.p || {}).nombre;
    const lineas = [tr(`Entra a mi servidor de Minecraft: ${nombre && nombre !== "Mi servidor" ? nombre : tr("Mi servidor")}`), tr("Dirección:") + " " + dir, v.version ? tr("Versión:") + " " + v.version : "", ...ParaJugar.lineas()];
    await navigator.clipboard.writeText(lineas.filter(Boolean).join("\n"));
    aviso("Invitación copiada. Pégala en el chat con tus amigos.");
  },
  async porQue() {
    vaciar(this.causas, el("p", { class: "muted" }, el("span", { class: "girando" }), " Buscando la causa..."));
    let r;
    try { r = await api("/api/amigo", { nombre: this.amigo.value.trim() }); }
    catch (e) { return vaciar(this.causas, noCargo("No se pudo revisar", e.message, () => this.porQue())); }
    const nivel = c => c.id === "dentro" ? "OK" : "AVISO";
    if (r.causas.length) return vaciar(this.causas, r.causas.map(c => alerta(nivel(c), c.titulo, c.texto,
      c.arreglo ? boton(c.arreglo.texto, c.arreglo.ir ? "flecha" : "varita", "mini no-mirar", () => this.arreglar(c.arreglo)) : null)));
    vaciar(this.causas, alerta("OK", "Tu servidor está bien", "Pídele que revise estas cosas:"),
      el("ul", { class: "lista-simple" }, [r.version ? ["Que use ", crudo(r.version), "."] : null, "Que copie la dirección completa, sin espacios.",
        "Si está en otra casa, que use la dirección de Desde otra casa."].filter(Boolean).map(x => el("li", {}, x))));
  },
  async arreglar(a) {
    if (a.ir) return irA(a.ir);
    const r = await hacer(a.accion);
    if (r.ok) await this.porQue();
  },
  async revisar() {
    vaciar(this.fuera, el("p", { class: "muted" }, el("span", { class: "girando" }), " Revisando tu router..."));
    let r;
    try { r = await Paso.revisar(); }
    catch (e) { return vaciar(this.fuera, noCargo("No se pudo revisar el router", e.message, () => this.revisar())); }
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
          paso(3, "Pega aquí la dirección que te dio", el("div", { class: "fila-tunel" }, dir, boton("Guardar", "check", "", () => this.guardarTunel(dir)))))));
  },
  async guardarTunel(campo) {
    const m = campo.value.trim().toLowerCase().match(/^([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?::(\d{1,5}))?$/);
    if (!m || !esDirInternet({ direccion: m[1] })) return errorCampo(campo, "Copia la dirección completa, como nombre.gl.joinmc.link.");
    const p = await api("/api/proyecto");
    await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: [...(p.direcciones || []).filter(d => d.direccion !== m[1]),
      { para: "Java (por internet)", direccion: m[1], puerto: m[2] || "", nota: "Túnel de playit.gg" }] });
    PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs();
    aviso("Dirección guardada. Ya puedes mandarla a tus amigos.");
    this.pintarDirs(PAGINAS.inicio.p); this.pintarTunel({ texto: "" });
  },
});
