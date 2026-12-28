/* Invitar amigos: una pestana para los de PC y otra para los de celular o consola. La entrada desde otras casas: el router (aqui) o un tunel (tunel.js) */
"use strict";

// la entrada del router (app/paso.py). La direccion abierta se guarda sola en "Como entrar" y se corrige si cambia
const Paso = {
  nota: "Entrada abierta en tu router",
  async revisar() { const r = await api("/api/paso"); r.proyecto = await this.anotar(r); return r; },          // `proyecto`: si se leyo, como quedo
  async anotar(r) {
    if (!["abierto", "cerrado", "proveedor", "dos_routers"].includes(r.estado)) return;       // no contesto: no se sabe, no se toca nada
    const p = await api("/api/proyecto"), antes = p.direcciones || [], casa = r.fijo && r.fijo.listo ? r.fijo.nombre : r.ip;
    const nuevas = antes.filter(d => d.nota !== this.nota);
    Cambio.mirar(r, antes, nuevas);
    if (r.estado === "abierto") nuevas.push({ para: "Java (por internet)", direccion: casa, puerto: r.puerto, nota: this.nota });
    if (r.estado === "abierto" && r.bedrock) nuevas.push({ para: "Bedrock (por internet)", direccion: casa, puerto: r.bedrock, nota: this.nota });
    if (JSON.stringify(nuevas) === JSON.stringify(antes) || nuevas.length > 12) return p;
    await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: nuevas });
    PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs();
    return PAGINAS.inicio.p;
  },
};

const ESPERA_ROUTER_MS = 250;          // menos que ESPERA_VISTA_MS: si no contesta, lo demas alcanza a salir junto
const QR_LARGO = 106;          // letras que caben en el dibujo (qr.js)
// cada direccion es de una de las dos: la de consola y celular se usa con otro puerto y en otro Minecraft
const esBedrock = d => /bedrock|celular|consola|phone|console/i.test(d.para || "") || String(d.puerto) === "19132";
// las que puso BlockDeck se leen en el idioma de la app; las que escribio la persona se quedan como estan
const esPropia = d => !!d.auto || [Paso.nota, Tunel.nota, Fijo.nota].includes(d.nota);
const nombreDir = d => esPropia(d) ? tr(d.para) : d.para;
const notaDir = d => esPropia(d) ? tr(d.nota) : d.nota;

definir("invitar", {
  crear(r) {
    this.tab = "pc"; this.bedrock = null; this.estado = el("div"); this.salida = nuevaSalida();
    this.tabs = pestanas([["pc", "En PC"], ["celular", "En celular o consola"]], v => this.abrir(v), "Dónde juega tu amigo", () => "panelInvitar");
    this.dirs = el("div", { class: "columna" }); this.fuera = el("div", { class: "columna" }); this.causas = el("div", { class: "columna" });
    this.necesitan = tarjeta(0, 0, "Tus amigos necesitan esto", el("div", { class: "columna", id: "paraJugar" })); this.necesitan.classList.add("oculto");
    this.amigo = el("input", { type: "text", maxlength: "17", placeholder: "Nombre en Minecraft", "aria-label": "Nombre en Minecraft", spellcheck: "false", autocapitalize: "off" });
    this.amigo.addEventListener("keydown", e => { if (e.key === "Enter") btnAmigo.click(); });
    const btnAmigo = boton("Revisar", "buscar", "", () => this.porQue());
    this.otraCasa = tarjeta(0, 0, "Para amigos de otras casas", this.fuera); this.otraCasa.id = "otraCasa";
    this.panel = el("div", { class: "columna panel-invitar", id: "panelInvitar", role: "tabpanel" },
      this.entrar = tarjeta(0, 0, "Lo que escribe tu amigo", this.dirs),
      this.cajaBedrock = tarjeta(0, 0, "Consola y celular", Bedrock.panel()),
      this.necesitan,
      this.otraCasa,
      Afuera.crear(),
      this.noEntra = tarjeta(0, 0, "¿Tu amigo no puede entrar?", el("p", { class: "muted" }, "Escribe su nombre y BlockDeck busca la causa."), el("div", { class: "fila-tunel", id: "porQue" }, this.amigo, btnAmigo), this.causas));
    this.cajaBedrock.classList.add("cat-panel"); this.cajaBedrock.dataset.cat = "bedrock";
    vaciar(r, this.estado, this.tabs, this.panel, resultado(this.salida));
    this.marcar();
  },
  marcar() { this.tabs.marcar(this.tab); this.panel.setAttribute("aria-labelledby", "tab-" + this.tab); },
  enCelular() { return this.tab === "celular"; },
  async abrir(v, sinCargar) {
    if (!["pc", "celular"].includes(v) || v === this.tab) return;
    this.tab = v; this.marcar();
    if (!sinCargar) await this.cargar();
  },
  async cargar() {
    const tab = this.tab, cel = this.enCelular(), sigue = () => tab === this.tab;
    const pronto = x => Promise.race([x, espera(ESPERA_ROUTER_MS)]);
    const proyecto = api("/api/proyecto"), jugar = cel ? null : ParaJugar.leer().then(datos => ({ datos }));
    if (jugar) this.jugar = jugar;
    const bedrock = cel ? Bedrock.leer().then(b => { if (b.puesto) this.bedrock = b; return b; }) : null, router = cel ? bedrock.then(d => d.puesto ? this.leerRouter(cel) : null) : this.leerRouter(cel);
    // las dos pestanas usan las mismas tarjetas: se junta lo leido y se pinta de una vez. El router y Modrinth pueden tardar: a esos no se les espera mucho
    const lento = setTimeout(() => { if (sigue() && this.pintada !== tab) this.leyendo(); }, ESPERA_VISTA_MS);
    let p, d, permiso, j, r;
    try { [p, d, permiso, j, r] = await Promise.all([proyecto, bedrock, proyecto.then(x => Afuera.leer(x.direcciones || [])), cel ? null : pronto(jugar), pronto(router)]); }
    finally { clearTimeout(lento); }
    if (!sigue()) return;
    this.p = r && r.p || p; Afuera.permiso = r && r.permiso != null ? r.permiso : permiso;
    Vistas.olvidar("jugadores/invitar/" + (cel ? "pc" : "celular"));          // lo suyo ya no esta en las tarjetas
    if (this.pintada !== tab) { this.pintada = tab; vaciar(this.causas); vaciar(this.fuera, el("p", { class: "muted" }, el("span", { class: "girando" }), " Revisando tu router...")); }
    if (cel) {
      this.necesitan.classList.add("oculto");
      const puesto = Bedrock.pintar(d);
      if (puesto) this.bedrock = puesto;
      if (!puesto || !puesto.puesto) return this.cuales("activar");
    } else if (j) ParaJugar.pintar(this.necesitan, j.datos);
    else { this.necesitan.classList.add("oculto"); jugar.then(x => { if (sigue()) ParaJugar.pintar(this.necesitan, x.datos); }); }
    this.cuales(tab); this.pintarDirs(); Afuera.mostrar(this.direcciones()[0], cel);
    if (r) return this.pintarRouter(r, cel);
    const tarde = await router;
    if (sigue()) this.pintarRouter(tarde, cel);
  },
  // la otra pestana tarda: lo de esta no se puede quedar puesto, que su "Copiar invitacion" es otra
  leyendo() {
    this.pintada = null; this.cuales("activar"); this.cajaBedrock.classList.add("oculto"); this.necesitan.classList.add("oculto");
    this.entrar.classList.remove("oculto"); vaciar(this.dirs, leyendo());
  },
  // que tarjetas van: sin consola y celular activado, en esa pestana solo esta el interruptor
  cuales(vista) {
    for (const c of [this.entrar, this.otraCasa, this.noEntra]) c.classList.toggle("oculto", vista === "activar");
    if (vista === "activar") Afuera.mostrar(null);
    this.cajaBedrock.classList.toggle("oculto", vista === "pc");
  },
  // las de esta pestana: primero la que sirve desde cualquier lado
  direcciones() {
    const guardadas = (this.p.direcciones || []).filter(d => esBedrock(d) === this.enCelular());
    const hayCasa = guardadas.some(d => !esDirInternet(d)), b = this.bedrock;
    const casa = hayCasa ? [] : this.enCelular() ? (b.casa ? [{ para: tr("En tu casa"), direccion: b.casa, puerto: String(b.puerto), nota: tr("Solo conectado a la misma red") }] : [])
      : (this.p.sugeridas || []).slice(0, 1).map(d => ({ ...d, para: tr(d.para), nota: tr(d.nota) }));
    return [...guardadas.filter(esDirInternet), ...guardadas.filter(d => !esDirInternet(d)), ...casa];
  },
  pintarDirs() {
    const todas = this.direcciones(), cel = this.enCelular();
    if (!todas.length) return vaciar(this.dirs, vacioBonito("letrero", "Sin direcciones", "Agrega lo que tus amigos escriben en Minecraft para entrar.",
      boton("Agregar direcciones", "mas", "mini no-mirar", async () => { await PAGINAS.inicio.editarDirs(true); this.p = await api("/api/proyecto"); this.pintarDirs(); })));
    const deBedrock = d => String(d.puerto || (this.bedrock || {}).puerto || 19132);
    const completa = d => cel ? d.direccion : d.direccion + (d.puerto && d.puerto !== "25565" ? ":" + d.puerto : "");
    const lista = el("div", { class: "lista-dirs" }, todas.map(d => el("div", { class: "fila-dir" },
      el("div", { class: "dir-txt" }, el("b", { "data-no-tr": "" }, nombreDir(d)), d.nota ? crudo(notaDir(d), "muted peq") : null),
      cel ? el("span", { class: "muted peq dir-puerto" }, "Puerto ", el("b", {}, deBedrock(d)), botonCopiar(deBedrock(d))) : null,
      el("code", { class: "dir-valor" }, completa(d)), botonCopiar(completa(d)))));
    const ayuda = el("p", { class: "muted peq" }, cel ? "En Minecraft: Jugar, Servidores, Agregar servidor. Escribe la dirección y el puerto." : "En Minecraft: Multijugador, Agregar servidor, y pega la dirección.");
    const invita = boton("Copiar invitación", "copiar", "", () => this.copiarInvitacion(completa(todas[0]), cel ? deBedrock(todas[0]) : ""));
    if (!cel) return vaciar(this.dirs, el("div", { class: "columna" }, lista, ayuda, pie(invita)));
    // quien escanea esta frente a esta pantalla: su celular ya esta en la red de la casa
    const cerca = todas.find(d => !esDirInternet(d)) || todas[0];
    const qr = dibujoQR(this.enlaceBedrock(cerca.direccion, deBedrock(cerca)), "Código QR que agrega el servidor en el celular");
    vaciar(this.dirs, el("div", { class: "invitacion" }, el("div", { class: "columna" }, lista, ayuda, this.deConsola()),
      qr ? el("figure", { class: "qr-caja" }, qr, el("figcaption", { class: "muted peq" }, "Escanéalo con la cámara del celular")) : null), pie(invita));
  },
  // abre Minecraft en el celular con el servidor ya escrito
  enlaceBedrock(direccion, puerto) {
    const enlace = n => `minecraft://?addExternalServer=${encodeURIComponent(n.replace(/\|/g, " "))}|${direccion}:${puerto}`;
    const suyo = enlace(this.p.nombre || "Minecraft");
    return suyo.length <= QR_LARGO ? suyo : enlace("Minecraft");
  },
  deConsola() {
    return el("p", { class: "muted peq" }, "Xbox, PlayStation y Switch necesitan un paso más. Míralo en ",
      el("button", { type: "button", class: "enlace-btn", onclick: () => Bedrock.verConsolas() }, "Consola y celular"));
  },
  async copiarInvitacion(dir, puerto) {
    if (!puerto) ParaJugar.datos = (await this.jugar).datos;          // si todavia no llega se espera: sin los mods, tu amigo no puede entrar
    const v = ((ultimoEstado || {}).minecraft || {}).estado || {}, nombre = (PAGINAS.inicio.p || {}).nombre;
    const lineas = [tr(`Entra a mi servidor de Minecraft: ${nombre && nombre !== "Mi servidor" ? nombre : tr("Mi servidor")}`), tr("Dirección:") + " " + dir,
      ...(puerto ? [tr("Puerto:") + " " + puerto, tr("En Minecraft: Jugar, Servidores, Agregar servidor.")] : [v.version ? tr("Versión:") + " " + v.version : "", ...ParaJugar.lineas()])];
    await alPortapapeles(lineas.filter(Boolean).join("\n"), "Invitación copiada. Pégala en el chat con tus amigos.");
  },
  async porQue() {
    vaciar(this.causas, el("p", { class: "muted" }, el("span", { class: "girando" }), " Buscando la causa..."));
    let r;
    try { r = await api("/api/amigo", { nombre: this.enCelular() && this.amigo.value.trim() ? nombreDeConsola(this.amigo.value) : this.amigo.value.trim() }); }
    catch (e) { return vaciar(this.causas, noCargo("No se pudo revisar", e.message, () => this.porQue())); }
    const nivel = c => c.id === "dentro" ? "OK" : "AVISO";
    if (r.causas.length) return vaciar(this.causas, r.causas.map(c => alerta(nivel(c), c.titulo, c.texto,
      c.arreglo && (c.arreglo.ir || puedoHacer(c.arreglo.accion)) ? boton(c.arreglo.texto, c.arreglo.ir ? "flecha" : "varita", "mini", () => this.arreglar(c.arreglo)) : null)));
    vaciar(this.causas, alerta("OK", "Tu servidor está bien", "Pídele que revise estas cosas:"),
      el("ul", { class: "lista-simple" }, [r.version && !this.enCelular() ? ["Que use ", crudo(r.version), "."] : null, "Que copie la dirección completa, sin espacios.",
        "Si está en otra casa, que no use la dirección de tu casa."].filter(Boolean).map(x => el("li", {}, x))));
  },
  async arreglar(a) {
    if (a.ir === "invitar/pc") await this.jugar;
    // "Ver qué necesita" ya esta en esta misma pantalla, mas arriba. Si no se sabe que piden sus mods, la lista de mods
    if (a.ir === "invitar/pc") return this.necesitan.classList.contains("oculto") ? irA("contenido/mods") : this.necesitan.scrollIntoView({ block: "start" });
    if (a.ir) return irA(a.ir);
    const r = await hacer(a.accion);
    if (r.ok) await this.porQue();
  },
  // lo pide un boton de esta pantalla: se dice que esta trabajando
  async revisar() {
    const tab = this.tab, cel = this.enCelular();
    vaciar(this.fuera, el("p", { class: "muted" }, el("span", { class: "girando" }), " Revisando tu router..."));
    const r = await this.leerRouter(cel);
    if (tab === this.tab) this.pintarRouter(r, cel);
  },
  // lo que dice el router, las direcciones como quedaron y el tunel, si hace falta. Un fallo tambien es una respuesta
  async leerRouter(cel) {
    try {
      const r = await Paso.revisar(), p = r.proyecto || await api("/api/proyecto");
      const permiso = Afuera.permiso === null ? await Afuera.leer(p.direcciones || []) : null;          // la entrada pudo traer la primera direccion de internet
      return { r, p, permiso, tunel: r.por_cerrar || r.estado === "abierto" ? null : await Tunel.pintar(cel, p) };
    } catch (error) { return { error }; }
  },
  pintarRouter({ r, p, permiso, tunel, error }, cel) {
    if (error) return vaciar(this.fuera, noCargo("No se pudo revisar el router", error.message, () => this.revisar()));
    this.p = p; if (permiso != null) Afuera.permiso = permiso;
    this.pintarDirs(); Afuera.mostrar(this.direcciones()[0], cel);
    if (r.por_cerrar) return vaciar(this.fuera, alerta("CRITICO", "La entrada puede seguir abierta", "Pediste cerrarla, pero tu router no contestó. BlockDeck lo sigue intentando.",
      boton("Cerrar la entrada", "candado", "mini solo-dueno", () => this.cambiar(false, false, true))));
    if (r.estado === "abierto") return vaciar(this.fuera, Camino.cabeza("abierto"), Fijo.pintar(r, this.p),
      pie(boton("Cerrar la entrada", "candado", "gris solo-dueno", () => this.cambiar(false))));
    const router = Camino.pintar(r.estado, tunel, () => this.revisar(), r.estado === "cerrado" ? boton("Abrir la entrada", "enlace", "solo-dueno", () => this.cambiar(true))
      : r.libre ? boton(`Abrir la ${r.libre}`, "enlace", "solo-dueno", () => this.cambiar(true, true)) : null, r.libre);
    if (!Tunel.hay(this.p, cel)) return vaciar(this.fuera, router, Fijo.pintar(r, this.p));
    // ya hay un tunel: es lo primero, y lo del router queda por si se quiere cambiar
    vaciar(this.fuera, tunel, r.estado === "cerrado" ? masDetalles("Usar la entrada de tu router", el("p", {}, CASOS_RED.cerrado.texto),
      pie(boton("Abrir la entrada", "enlace", "solo-dueno", () => this.cambiar(true)))) : null, Fijo.pintar(r, this.p));
  },
  async cambiar(abrir, otra, yaDijo) {
    if (!abrir && !yaDijo && !await confirmar("Cerrar la entrada", "Tus amigos de otras casas ya no podrán entrar.", true)) return;
    const r = await hacer({ tipo: "paso", abrir, ...(otra ? { otra } : {}) });
    if (!r.ok && /lista blanca/.test(r.mensaje || "")) return vaciar(this.fuera, alerta("AVISO", "Primero activa la lista blanca", "Así solo entran tus amigos.",
      boton("Ver la lista blanca", "candado", "mini", () => irA("jugadores"))));
    await this.revisar();
  },
});
