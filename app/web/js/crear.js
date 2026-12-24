/* Crear un servidor (asistente) */
"use strict";

const TIPOS_SRV = [
  ["vanilla", "Vanilla", "Minecraft tal cual, el oficial"],
  ["paper", "Paper", "Rápido, el más usado"],
  ["purpur", "Purpur", "Como Paper, con más opciones"],
  ["fabric", "Fabric", "Mods ligeros"],
  ["quilt", "Quilt", "Mods ligeros, compatible con Fabric"],
  ["forge", "Forge", "Mods grandes"],
  ["neoforge", "NeoForge", "Mods grandes, la versión nueva de Forge"]];
// La primera pregunta: que quieres jugar. `tipos` son los que sirven para eso; el primero ya viene elegido.
// Un modpack trae su programa y su version: se elige en modpacks.js.
const PARA_JUGAR = [
  { id: "normal", dibujo: "terreno", titulo: "Normal", texto: "El Minecraft de siempre, sin nada extra.", tipos: ["vanilla"] },
  { id: "plugins", dibujo: "letrero", titulo: "Con plugins", texto: "Comandos y protecciones. Tus amigos no instalan nada.", tipos: ["paper", "purpur"] },
  { id: "mods", dibujo: "mesa", titulo: "Con mods", texto: "Cosas nuevas en el juego. Cada quien pone los mismos mods en su PC.", tipos: ["fabric", "quilt", "forge", "neoforge"] },
  { id: "modpack", dibujo: "paquete", titulo: "Un modpack", texto: "Muchos mods ya juntos. Cada quien pone el mismo modpack en su PC.", tipos: [] }];
const NOMBRE_TIPO = Object.fromEntries(TIPOS_SRV.map(t => [t[0], t[1]]));
const CON_LOADER = new Set(["fabric", "quilt", "forge", "neoforge"]);
const MODOS_TXT = { survival: "Supervivencia", creative: "Creativo", adventure: "Aventura" };
const DIFICULTAD_TXT = { peaceful: "Pacífico", easy: "Fácil", normal: "Normal", hard: "Difícil" };
const gbTxt = mb => `${(mb / 1024).toFixed(2).replace(/\.?0+$/, "")} GB`;
definir("instalar", {
  cada() { return this.est && (this.est.instalando || (this.est.progreso && !this.est.progreso.fin)) ? 3000 : null; },
  crear(r) {
    this.cuerpo = el("div", { class: "inst" });
    vaciar(r, this.cuerpo);
    const m = $("#menuInstalar"); m.setAttribute("aria-label", "Crear servidor"); const tip = $(".tip", m); if (tip) tip.textContent = "Crear servidor";
    this.sel = { para: null, pack: null, tipo: null, version: null, loader: null, suya: false, snapshots: false, motd: tr("Servidor de mis amigos"), ram: null,
      modo: "survival", dificultad: "easy", max: 10, jugador: "", eula: false, reemplazar: false };
    this.paso = 1; this.listas = {}; this.detalles = {};
  },
  async cargar() {
    const e = await api("/api/instalado", {}); this.est = e;
    if (!e.instalando && !e.progreso) this.mirando = false;      // no hay nada creandose: no quedarse en la pantalla de progreso
    $("#menuInstalar").classList.toggle("oculto", !!e.instalado && !e.instalando && !(e.progreso && !e.progreso.fin) && !this.mirando);
    if (e.instalando || (e.progreso && (!e.progreso.fin || this.mirando))) {
      this.mirando = true; this.vista = "progreso";
      const ini = PAGINAS.inicio;
      if (e.progreso && e.progreso.fin && e.progreso.ok && ini.instalado === false) { ini.instHora = 0; ini.cargar().catch(() => {}); }     // ya se puede prender desde arriba
      return this.progreso(e.progreso || { paso: 0, total: 8, pasos: [], texto: "Empezando..." }, e.instalando);
    }
    if (this.vista !== "asistente") { this.vista = "asistente"; this.pintar(); }
    this.seguirNuevo();
  },
  // el nombre y el paso que se eligieron antes de que la pantalla se cargara otra vez (servidores.js)
  seguirNuevo() {
    const n = JSON.parse(sessionStorage.getItem("servidorNuevo") || "null");
    if (!n || this.hayServidor()) return;
    sessionStorage.removeItem("servidorNuevo");
    this.sel.motd = n.nombre;
    if (n.paso === 3) this.elegir(PARA_JUGAR.find(j => j.id === "modpack")); else if (n.paso > 1) this.ir(n.paso);
  },
  hayServidor() { return !!(this.est && (this.est.carpeta || this.est.servicio)); },
  esPack() { return !!this.sel.para && this.sel.para.id === "modpack"; },
  // ---- armazon: cabecera, contenido y pie. Pantallas: 1 que quieres jugar, 2 crear, 3 elegir el modpack, 4 traer lo que ya tienes, 5 cambiar la version del que hay
  pintar() {
    if (this.paso === 5) return this.pintarCambio();
    const nuevo = !this.hayServidor(), puede = !this.est || this.est.puede;
    titular(nuevo ? "Crear servidor" : "Crear otro servidor");
    this.contenido = el("div", { class: "inst-contenido" });
    this.btnCrear = boton("Crear servidor", "check", "grande", () => this.crearServidor());
    vaciar(this.cuerpo,
      el("div", { class: "inst-cab" },
        el("p", { class: "muted", "data-foco": "titulo", tabindex: "-1" }, nuevo ? "Todo se descarga de las páginas oficiales." : "El servidor que ya tienes se guarda aparte, no se borra.")),
      puede ? null : alerta("CRITICO", "Aquí no se puede crear un servidor", "Este Linux no usa systemd, y BlockDeck lo necesita."),
      this.contenido,
      el("div", { class: "inst-pie" }, boton("Atrás", "volver", "gris", () => this.atras()), el("span", { class: "espacio" }), this.paso === 2 ? this.btnCrear : null));
    if (this.paso === 1) this.pasoJugar(); else if (this.paso === 3) Modpacks.elegir(this); else if (this.paso === 4) Traer.elegir(this); else this.pasoCrear();
  },
  atras() {
    if (this.paso > 1) return this.ir(this.paso !== 2 ? 1 : this.esPack() ? 3 : this.sel.traido ? 4 : 1);
    return this.hayServidor() ? irA("ajustes/version") : Servidores.dejarDeCrear();
  },
  pintarCambio() {
    this.contenido = el("div", { class: "inst-contenido" });
    titular("Cambiar la versión");
    this.btnCrear = boton("Cambiar la versión", "check", "grande", () => CambioVersion.aplicar(this));
    vaciar(this.cuerpo, el("div", { class: "inst-cab" }, el("p", { class: "muted" }, "Tu mundo, tus ajustes y tus jugadores se quedan.")), this.contenido,
      el("div", { class: "inst-pie" }, boton("Atrás", "volver", "gris", () => { this.olvidar(); irA("ajustes/version"); }), el("span", { class: "espacio" }), this.btnCrear));
    CambioVersion.pintar(this);
  },
  eligiendo() { return this.paso === 2 || this.paso === 5; },
  ir(n) { this.paso = n; this.pintar(); animarEntrada(this.contenido, "entra-der"); $(".contenido").scrollTop = 0; },
  listo() {     // ya se puede crear?
    const s = this.sel, d = this.detalles[`${s.tipo}|${s.version}`];
    if (this.paso === 5) return !!(s.version && d && !d.error && CambioVersion.listo);
    const version = this.esPack() ? s.pack : s.version && d && !d.error && (!CON_LOADER.has(s.tipo) || s.loader) && (!["paper", "purpur"].includes(s.tipo) || d.build);
    const ram = Number.isFinite(s.ram) && s.ram >= 512 && (!this.mem || s.ram <= this.mem.maximo_mb);
    return !!(version && ram && !this.errorOpciones() && s.eula && (!this.hayServidor() || s.reemplazar) && this.est && this.est.puede);
  },
  revisar() { this.btnCrear.disabled = !this.listo(); },
  // ---- primera pantalla: que quieres jugar
  pasoJugar() {
    vaciar(this.contenido, el("h2", { class: "inst-titulo" }, "¿Qué quieres jugar?"),
      el("div", { class: "inst-jugar", role: "group", "aria-label": "Qué quieres jugar" }, PARA_JUGAR.map(j =>
        el("button", { type: "button", class: "inst-tarjeta", "data-jugar": j.id, onclick: () => this.elegir(j) },
          dibujo(j.dibujo), el("b", {}, j.titulo), el("span", { class: "muted peq" }, j.texto)))),
      Modpacks.puedeArchivo() ? el("div", { class: "inst-herr" }, boton("Traer un servidor o un mundo que ya tengo", "carpeta", "gris", () => this.ir(4))) : null);
  },
  elegir(j) {
    if (this.sel.para !== j) { this.sel.suya = false; this.ponerTipo(j.tipos[0]); }
    Object.assign(this.sel, { para: j, traido: null, cambio: null });
    this.ir(this.esPack() ? 3 : 2);
  },
  // la version que eligio la persona se queda si ese programa tambien la tiene; si no eligio, va la recomendada
  ponerTipo(t) { const s = this.sel; Object.assign(s, { tipo: t, loader: null, version: s.suya ? s.version : null }); },
  // ---- segunda pantalla: todo ya elegido; falta la licencia
  pasoCrear() {
    const s = this.sel;
    this.resumen = el("div", { class: "inst-resumen" }); this.sinRed = el("div"); this.motor = el("div"); this.avisoVer = el("div", { class: "columna" }); this.opciones = el("div", { class: "columna" });
    this.campos = {};       // cada uno con su error (errorOpciones)
    const nombre = this.campos.motd = el("input", { type: "text", maxlength: "59", value: s.motd });
    nombre.addEventListener("input", () => { s.motd = nombre.value; this.revisar(); });
    const eula = el("input", { type: "checkbox", checked: s.eula, id: "instEula" });
    eula.addEventListener("change", () => { s.eula = eula.checked; this.revisar(); });
    const leerEula = el("a", { href: "https://aka.ms/MinecraftEULA", class: "inst-enlace", onclick: ev => { ev.preventDefault(); api("/api/instalar/eula", {}).catch(e => aviso(e.message, "mal")); } }, "Leer la EULA");
    this.avisoOpc = el("p", { class: "peq inst-error", role: "alert", id: "instError" });
    vaciar(this.contenido, this.sinRed,
      el("section", { class: "tarjeta inst-ficha" }, dibujo(s.para.dibujo), el("div", { class: "columna" },
        el("label", { class: "campo" }, el("span", {}, "Nombre del servidor"), nombre), this.resumen)),
      s.traido ? Traer.avisos(s.traido) : null, this.avisoVer, this.avisoOpc, this.guardarAparte(),
      el("div", { class: "inst-eula" }, el("label", { class: "fila-chk", for: "instEula" }, eula, el("span", {}, "Acepto la licencia de Minecraft (EULA) de Mojang")), leerEula),
      this.esPack() ? Modpacks.versiones(this) : this.cambiarVersion(),
      masDetalles("Más opciones", this.opciones),
      el("p", { class: "muted peq" }, document.body.classList.contains("modo-windows") ? "Tarda de 5 a 15 minutos."
        : "Tarda de 5 a 15 minutos. Linux te va a pedir tu contraseña."));
    this.revisar(); this.pintarOpciones();
    if (this.esPack()) return this.pintarResumen();
    this.pintarMotor(); this.cargarVersiones();
  },
  // un servidor que se trae sigue con su programa y su version
  cambiarVersion() {
    const lista = this.versiones(), t = this.sel.traido;
    return t && t.clase === "servidor" ? null : masDetalles("Cambiar la versión", this.motor, lista);
  },
  guardarAparte() {
    if (!this.hayServidor()) return null;
    const s = this.sel, chk = el("input", { type: "checkbox", id: "instReemplazar", checked: s.reemplazar });
    chk.addEventListener("change", () => { s.reemplazar = chk.checked; this.revisar(); });
    return el("div", { class: "alerta AVISO" }, ico("alerta"), el("div", { class: "texto" },
      el("div", { class: "alerta-titulo" }, "Ya tienes un servidor en esta PC"),
      el("label", { class: "fila-chk peq" }, chk, el("span", {}, "Guardarlo aparte y crear este en su lugar")),
      el("p", { class: "muted peq" }, "Se apaga y su carpeta pasa a llamarse minecraft-server-anterior y la fecha. No se borra nada.")));
  },
  // con que programa: solo si para eso hay mas de uno
  pintarMotor() {
    const s = this.sel, tipos = TIPOS_SRV.filter(([v]) => s.para.tipos.includes(v));
    vaciar(this.motor, tipos.length < 2 ? null : el("div", { class: "inst-tipos", role: "group", "aria-label": "Programa del servidor" }, tipos.map(([v, t, d]) =>
      el("button", { type: "button", "aria-pressed": String(s.tipo === v), class: "inst-tipo" + (s.tipo === v ? " elegido" : ""), "data-tipo": v, "data-foco": "tipo " + v,
        onclick: () => { if (s.tipo === v) return; this.ponerTipo(v); this.pintarMotor(); this.cargarVersiones(); } },
        dibujoTipo(v), el("span", { class: "inst-tipo-txt" }, el("b", {}, t), el("span", {}, d)),
        s.tipo === v ? el("span", { class: "inst-tipo-check" }, ico("check")) : null))));
  },
  // lo que se va a crear, en una linea; o por que todavia no se puede
  pintarResumen(problema) {
    const s = this.sel, d = this.detalles[`${s.tipo}|${s.version}`];
    if (problema) return vaciar(this.resumen, problema);
    if (this.esPack()) return vaciar(this.resumen, Modpacks.resumen(s.pack));
    if (!d) return vaciar(this.resumen, el("p", { class: "muted" }, el("span", { class: "girando" }), " Buscando la última versión..."));
    vaciar(this.resumen, dibujoTipo(s.tipo), el("b", {}, `Minecraft ${s.version}`), el("span", { class: "muted" }, NOMBRE_TIPO[s.tipo]),
      s.version === (this.listas[`${s.tipo}|${s.snapshots}`] || {}).recomendada ? el("span", { class: "pill ok" }, "Recomendada") : null, s.traido ? Traer.resumen(s.traido) : null);
  },
  versiones() {
    const s = this.sel;
    this.buscar = el("input", { type: "search", placeholder: "Buscar versión, por ejemplo 1.20.1", "aria-label": "Buscar versión", spellcheck: "false" });
    this.buscar.addEventListener("input", () => this.pintarLista());
    const sw = interruptor(s.snapshots, { "aria-label": "Mostrar versiones de prueba" });
    sw.addEventListener("change", () => { s.snapshots = sw.checked; this.cargarVersiones(); });
    this.lista = el("div", { class: "inst-lista", role: "group", "aria-label": "Versiones de Minecraft", onkeydown: ev => this.flechas(ev) });
    this.detalle = el("div", { class: "columna" });
    return el("div", { class: "inst-dos" },
      el("div", { class: "columna" }, el("div", { class: "inst-herr" }, this.buscar,
        s.traido || s.cambio ? null : el("label", { class: "fila-interruptor peq" }, sw, el("span", {}, "Mostrar versiones de prueba"))), this.lista),
      this.detalle);
  },
  async cargarVersiones() {
    const s = this.sel, clave = `${s.tipo}|${s.snapshots}`;
    this.revisar();
    if (!this.listas[clave]) {
      vaciar(this.lista); vaciar(this.detalle); this.pintarResumen(el("p", { class: "muted" }, el("span", { class: "girando" }), " Buscando la última versión..."));
      try { this.listas[clave] = await api("/api/instalar/versiones", { tipo: s.tipo, snapshots: s.snapshots }); }
      catch (e) { return this.pintarResumen(noCargo("No se pudo traer la lista de versiones", e.message, () => this.cargarVersiones())); }
    }
    if (!this.eligiendo() || `${s.tipo}|${s.snapshots}` !== clave) return;
    const r = this.listas[clave];
    vaciar(this.sinRed, r.guardada ? alerta("AVISO", "No hay internet", `La lista se guardó el ${new Date(r.guardada * 1000).toLocaleDateString(IDIOMAS.local, { day: "numeric", month: "long" })}. Para crear el servidor hace falta internet.`,
      boton("Reintentar", "reiniciar", "mini", () => { delete this.listas[clave]; this.cargarVersiones(); })) : null);
    const hay = r.versiones.some(v => v.id === s.version);
    if (s.traido && !hay) {
      if (s.traido.clase === "servidor") { s.version = null; this.revisar(); return this.pintarResumen(el("p", { class: "muted" }, `${NOMBRE_TIPO[s.tipo]} ya no se puede descargar para Minecraft ${s.traido.version}.`)); }
      s.version = (r.versiones.filter(v => Traer.sirve(s.traido, v.id)).pop() || {}).id;          // la mas parecida a la del mundo
    } else if (!hay) s.version = r.recomendada;
    if (s.cambio && !(s.version && Traer.sirve(s.cambio, s.version))) s.version = (r.versiones.find(v => Traer.sirve(s.cambio, v.id)) || {}).id;
    this.pintarLista(true);
    if (s.version) this.elegirVersion(s.version);
    else this.pintarResumen(el("p", { class: "muted" }, "No hay versiones para esto. Elige otro programa en Cambiar la versión."));
  },
  pintarLista(enfocar) {
    const s = this.sel, r = this.listas[`${s.tipo}|${s.snapshots}`];
    if (!r) return;
    const q = this.buscar.value.trim().toLowerCase();
    const vs = r.versiones.filter(v => (!q || v.id.toLowerCase().includes(q)) && (!(s.traido || s.cambio) || Traer.sirve(s.traido || s.cambio, v.id)));
    if (!vs.length) return vaciar(this.lista, el("p", { class: "muted inst-cargando" }, q ? `Ninguna versión tiene "${q}".` : "No hay versiones."));
    const parada = vs.some(v => v.id === s.version) ? s.version : vs[0].id, tuya = v => s.cambio && s.cambio.version === v.id && s.cambio.tipo === s.tipo;
    vaciar(this.lista, vs.map(v => el("button", { type: "button", "aria-pressed": String(v.id === s.version), tabindex: v.id === parada ? "0" : "-1",
      class: "inst-ver" + (v.id === s.version ? " elegido" : ""), "data-v": v.id, onclick: () => { s.suya = true; this.elegirVersion(v.id); } },
      el("span", { class: "inst-ver-id" }, v.id), el("span", { class: "espacio" }),
      tuya(v) ? el("span", { class: "pill" }, "La que tienes") : null,
      v.recomendada ? el("span", { class: "pill ok" }, "Recomendada") : v.snapshot ? el("span", { class: "pill aviso" }, "De prueba") : null, ico("check", "inst-ver-check"))));
    if (enfocar) { const b = this.lista.querySelector(".elegido"); if (b) b.scrollIntoView({ block: "nearest" }); }
  },
  // la lista es una sola parada de Tab; dentro se camina con las flechas y se elige con Enter
  flechas(ev) {
    const filas = [...this.lista.querySelectorAll(".inst-ver")], i = filas.indexOf(document.activeElement);
    const a = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: filas.length - 1 }[ev.key];
    if (i < 0 || a === undefined) return;
    ev.preventDefault();
    const va = filas[Math.min(Math.max(a, 0), filas.length - 1)];
    filas.forEach(f => { f.tabIndex = f === va ? 0 : -1; });
    va.focus();
  },
  async elegirVersion(v) {
    const s = this.sel;
    if (s.version !== v) s.loader = null;
    s.version = v;
    this.lista.querySelectorAll(".inst-ver").forEach(b => { const si = b.dataset.v === v; b.classList.toggle("elegido", si); b.setAttribute("aria-pressed", String(si)); b.tabIndex = si ? 0 : -1; });
    this.revisar(); this.pintarResumen(); vaciar(this.avisoVer);
    const clave = `${s.tipo}|${v}`;
    if (!this.detalles[clave]) {
      vaciar(this.detalle, el("h2", { class: "inst-sub" }, `Minecraft ${v}`), el("p", { class: "muted inst-cargando" }, el("span", { class: "girando" }), "Revisando..."));
      try { this.detalles[clave] = await api("/api/instalar/detalle", { tipo: s.tipo, version: v }); }
      catch (e) { this.detalles[clave] = { error: e.message }; }
    }
    if (!this.eligiendo() || `${s.tipo}|${s.version}` !== clave) return;
    const d = this.detalles[clave];
    if (d.error) { this.revisar(); vaciar(this.detalle); return this.pintarResumen(noCargo("No se pudo revisar esta versión", d.error, () => { delete this.detalles[clave]; return this.elegirVersion(v); })); }
    if (CON_LOADER.has(s.tipo) && !d.loaders.some(x => x.version === s.loader)) s.loader = d.loader;
    if (["paper", "purpur"].includes(s.tipo)) s.loader = d.build ? d.build.id : null;
    const filas = [fila("Java que necesita", `Java ${d.java}`), el("p", { class: "muted peq" }, "Si falta, se instala solo.")];
    if (CON_LOADER.has(s.tipo) && d.loaders.length) {
      const sel = el("select", { "aria-label": `Versión de ${NOMBRE_TIPO[s.tipo]}` }, d.loaders.map(x => el("option", { value: x.version, selected: x.version === s.loader },
        x.version + (x.version === d.loader ? " (recomendada)" : x.estable ? "" : " (beta)"))));
      sel.addEventListener("change", () => { s.loader = sel.value; });
      filas.unshift(el("label", { class: "campo" }, el("span", {}, `Versión de ${NOMBRE_TIPO[s.tipo]}`), sel));
    }
    if (d.build) filas.unshift(fila("Build", `${d.build.id}${d.build.estable ? "" : " (experimental)"}`));
    vaciar(this.detalle, el("h2", { class: "inst-sub" }, `Minecraft ${v}`), filas);
    vaciar(this.avisoVer, d.aviso ? alerta("AVISO", d.aviso, null) : null,
      (this.listas[`${s.tipo}|${s.snapshots}`].versiones.find(x => x.id === v) || {}).snapshot
        ? alerta("AVISO", "Es una versión de prueba", "Puede romper el mundo. Mejor no la uses para jugar en serio.") : null);
    this.pintarResumen(); this.revisar();
    if (this.paso === 5) CambioVersion.revisar(this);
  },
  // ---- lo que casi nadie cambia
  async pintarOpciones() {
    const s = this.sel;
    if (!this.mem) { try { this.mem = await api("/api/memoria", {}); } catch { this.mem = {}; } if (!this.mem.ok) this.mem = { recomendado_mb: 2048, maximo_mb: 16384, total_mb: null }; }
    if (this.paso !== 2) return;
    const m = this.mem;
    if (!Number.isFinite(s.ram)) s.ram = m.recomendado_mb;
    const numero = el("input", { type: "number", class: "ram-numero", min: "0.5", step: "any", inputmode: "decimal", value: String(Math.round(s.ram / 1024 * 100) / 100), "aria-label": "Memoria RAM para Minecraft" });
    const unidad = el("select", { class: "ram-unidad", "aria-label": "Unidad" }, el("option", { value: "gb" }, "GB"), el("option", { value: "mb" }, "MB"));
    const consejo = el("span", { class: "peq", id: "ramConsejo" });
    const leerRam = () => { const n = Number(String(numero.value).replace(",", ".")); s.ram = Number.isFinite(n) && n > 0 ? Math.round(unidad.value === "gb" ? n * 1024 : n) : NaN; pintarRam(); this.revisar(); };
    const pintarRam = () => {
      const v = s.ram, mal = !Number.isFinite(v) || v < 512 || v > m.maximo_mb;
      marcarCampo(numero, mal ? "ramConsejo" : null);
      if (mal) return vaciar(consejo, el("span", { class: "pill critico" }, `Entre 0.5 y ${gbTxt(m.maximo_mb)}`));
      vaciar(consejo, v === m.recomendado_mb ? el("span", { class: "pill ok" }, ico("check"), "Lo recomendado")
        : v > m.recomendado_mb + 512 ? el("span", { class: "pill aviso" }, "Es mucha para esta PC") : v < 1536 ? el("span", { class: "pill aviso" }, "Muy poca") : el("span", { class: "pill ok" }, "Bien"));
    };
    numero.addEventListener("input", leerRam);
    unidad.addEventListener("change", () => { const v = s.ram; numero.value = Number.isFinite(v) ? (unidad.value === "gb" ? String(Math.round(v / 1024 * 100) / 100) : String(v)) : ""; leerRam(); });
    const sel = (pares, val, etq, k) => { const x = el("select", { "aria-label": etq }, Object.entries(pares).map(([a, b]) => el("option", { value: a, selected: a === val }, b))); x.addEventListener("change", () => { s[k] = x.value; }); return x; };
    const max = el("input", { type: "number", min: "1", max: "100", value: String(s.max), class: "corto", "aria-label": "Máximo de jugadores" }); this.campos.max = max;
    max.addEventListener("input", () => { s.max = Number(max.value); this.revisar(); });
    const jugador = el("input", { type: "text", maxlength: "16", value: s.jugador, placeholder: "Opcional", spellcheck: "false", "aria-label": "Tu nombre en Minecraft Java" }); this.campos.jugador = jugador;
    jugador.addEventListener("input", () => { s.jugador = jugador.value.trim(); this.revisar(); });
    const suyo = s.traido && s.traido.clase === "servidor";          // como se juega ya lo trae
    vaciar(this.opciones, el("div", { class: "ajustes-rejilla" },
        control(el("span", {}, el("b", {}, "Memoria RAM"), el("span", { class: "muted peq" }, m.total_mb ? `La PC tiene ${gbTxt(m.total_mb)}. Recomendado: ${gbTxt(m.recomendado_mb)}` : `Recomendado: ${gbTxt(m.recomendado_mb)}`)), [numero, unidad, consejo], "div"),
        suyo ? null : [control("Máximo de jugadores", max),
          control("Modo de juego", sel(MODOS_TXT, s.modo, "Modo de juego", "modo")),
          control("Dificultad", sel(DIFICULTAD_TXT, s.dificultad, "Dificultad", "dificultad"))],
        control(el("span", {}, el("b", {}, "Tu nombre en Minecraft"), el("span", { class: "muted peq" }, "Te hace operador. Solo Java.")), jugador, "label", "ancho")));
    pintarRam(); this.revisar();
  },
  errorOpciones() {
    const s = this.sel, n = Number(s.max);
    const [malo, err] = !s.motd.trim() ? ["motd", "Escribe un nombre para el servidor."] : !(Number.isInteger(n) && n >= 1 && n <= 100) ? ["max", "Máximo de jugadores: de 1 a 100."]
      : s.jugador && !/^[A-Za-z0-9_]{3,16}$/.test(s.jugador) ? ["jugador", "Tu nombre en Minecraft debe tener de 3 a 16 letras, números o _."] : [null, ""];
    for (const [k, campo] of Object.entries(this.campos || {})) marcarCampo(campo, k === malo ? "instError" : null);
    if (this.avisoOpc && this.avisoOpc.textContent !== tr(err)) this.avisoOpc.textContent = err;      // se revisa en cada tecla: se dice una vez
    return err;
  },
  async crearServidor() {
    if (!this.listo()) return;
    const s = this.sel;
    let r;
    try {
      r = await api("/api/accion", { tipo: "instalar_servidor", ...(this.esPack() ? Modpacks.pedido(s.pack) : { servidor: s.tipo, version: s.version, loader: s.loader || "", ...(s.traido ? Traer.pedido(s.traido) : {}) }), motd: s.motd.trim(), jugador: s.jugador,
        dificultad: s.dificultad, modo: s.modo, max_jugadores: Number(s.max), ram_mb: s.ram, eula: s.eula, reemplazar: s.reemplazar });
    } catch (e) { return aviso(e.message, "mal"); }
    if (r && r.cancelado) return;
    if (r && r.ok === false) return aviso(r.mensaje || "No se pudo empezar. Prueba otra vez.", "mal");
    this.mirando = true; this.vista = null; programar();
  },
  // ---- progreso
  progreso(p, corriendo) {
    const pasos = p.pasos && p.pasos.length ? p.pasos : ["Preparando"];
    const lista = el("div", { class: "pasos" }, pasos.map((t, i) => {
      const n = i + 1, hecho = p.fin && p.ok ? true : n < p.paso, ahora = n === p.paso && !p.fin, malo = p.fin && !p.ok && n === p.paso;
      return el("div", { class: "paso" + (hecho ? " hecho" : "") + (ahora ? " ahora" : "") + (malo ? " malo" : "") },
        el("span", { class: "paso-num" }, hecho ? ico("check") : malo ? ico("x") : String(n)), el("span", {}, t));
    }));
    const pct = p.fin && p.ok ? 100 : Math.round(Math.max(0, (p.paso - 1)) / (p.total || 8) * 100);
    const nombre = [NOMBRE_TIPO[p.tipo] || "", p.version ? `Minecraft ${p.version}` : ""].filter(Boolean).join(" · ");
    let final = null;
    if (p.fin && p.ok) final = el("div", { class: "columna" },
      alerta("OK", "Tu servidor está listo y prendido", `${nombre}${p.loader ? ` (${p.loader})` : ""}, Java ${p.java || "?"}, ${gbTxt(p.ram_mb || 0)} de RAM.`),
      tarjeta("enlace", "aqua", "Cómo entrar",
        fila("Desde tu casa (Java)", p.ip ? p.ip + (p.puerto && p.puerto !== 25565 ? ":" + p.puerto : "") : "la IP de esta PC"),
        p.cambio ? null : fila("Lista blanca", p.jugador_agregado ? "Ya estás en la lista y eres operador" : "Agrega a tus amigos en Jugadores > Lista blanca"),
        p.anterior ? fila("Servidor anterior", p.anterior.split(/[\\/]/).pop()) : null,
        document.body.classList.contains("modo-windows") ? el("p", { class: "muted peq" }, "Si Windows pregunta, toca \"Permitir acceso\" para que tus amigos puedan entrar.") : null,
        p.mods_fallidos && p.mods_fallidos.length ? fila("Mods apagados o sin instalar", p.mods_fallidos.join(", ")) : null,
        pie(p.cambio ? null : boton("Invitar amigos", "jugadores", "gris", () => { this.terminar(true); irA("invitar"); }), boton("Ir a Inicio", "inicio", "", () => this.terminar(true)))));
    else if (p.fin) final = el("div", { class: "columna" }, alerta("CRITICO", "No se pudo terminar la instalación", sinTecnico(tr(p.error || p.texto))),
      el("p", { class: "muted peq" }, "Lo que ya se descargó se queda guardado. Corrige el problema y prueba otra vez."),
      pie(boton("Volver a los pasos", "volver", "gris", () => this.terminar(false))));
    const titulo = p.cambio ? (p.fin ? (p.ok ? "Versión cambiada" : "No se pudo cambiar la versión") : "Cambiando la versión...") : p.fin ? (p.ok ? "Servidor creado" : "No se pudo crear el servidor") : "Creando tu servidor...";
    this.cabProgreso(titulo, nombre);
    const paso = pasos[Math.max(1, p.paso) - 1];
    if (!p.fin && paso !== this.pasoDicho) decir(this.pasoDicho = paso);
    vaciar(this.cajaProgreso,
      el("section", { class: "tarjeta" },
        barraTrabajo(pct, titulo, p.fin && !p.ok ? "rojo" : "verde"),
        el("p", { class: "inst-progreso-txt" }, p.texto || ""), !p.fin && !corriendo ? el("p", { class: "muted peq" }, "Preparando la instalación...") : null, lista), final);
  },
  // esto se lee cada 3 s: el titulo solo se toca si cambia, o un lector de pantalla lo repetiria cada vez
  cabProgreso(titulo, nombre) {
    const firma = titulo + "|" + nombre, cab = () => [el("h2", { "data-foco": "titulo", tabindex: "-1" }, titulo), nombre ? el("p", { class: "muted" }, nombre) : null];
    if (!this.cajaProgreso || !this.cajaProgreso.isConnected)
      vaciar(this.cuerpo, this.cabecera = el("div", { class: "inst-cab" }, cab()), this.cajaProgreso = el("div", { class: "inst" }));
    else if (firma !== this.firmaProgreso) {
      vaciar(this.cabecera, cab());
      if (!this.cabecera.contains(document.activeElement)) decir(titulo);      // con el foco ahi ya se lee solo
    }
    this.firmaProgreso = firma;
  },
  terminar(aInicio) {
    this.mirando = false; this.vista = null;
    this.olvidar();
    if (aInicio) { $("#menuInstalar").classList.add("oculto"); irA("inicio"); } else programar();
  },
  olvidar() {
    this.paso = 1; this.vista = null;
    Object.assign(this.sel, { para: null, pack: null, traido: null, cambio: null, tipo: null, version: null, suya: false, loader: null, eula: false, reemplazar: false });
  }
});
