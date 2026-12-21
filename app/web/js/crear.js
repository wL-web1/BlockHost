/* Crear un servidor (asistente) */
"use strict";

Object.assign(ICONOS, {      // iconos de los tipos de servidor (solo los usa esta pagina)
  rayo: ["M13 2L4 14h7l-1 8 9-12h-7z"],
  enchufe: ["M9 2v6M15 2v6", "M6 8h12v4a6 6 0 0 1-12 0z", "M12 18v4"],
  pluma: ["M20 4C12 4 6 10 6 18v2", "M6 18c5 0 11-3 13-9", "M10 14h6"],
  parche: ["M4 4h16v16H4z", "M4 12h16M12 4v16", "M7 7h.01M17 17h.01"],
  yunque: ["M3 6h13a4 4 0 0 1-4 4h-1v3h2v3H8v-3h2v-3H8A5 5 0 0 1 3 6z", "M5 20h14", "M8 16l-1 4M16 16l1 4"],
  martillo: ["M13 3l7 7-3 3-7-7z", "M11.5 8.5L3 17l3 3 8.5-8.5"]
});
const TIPOS_SRV = [
  ["vanilla", "cubo", "Vanilla", "Minecraft tal cual, el oficial"],
  ["paper", "rayo", "Paper", "Rápido y con plugins"],
  ["purpur", "enchufe", "Purpur", "Como Paper, con más opciones"],
  ["fabric", "pluma", "Fabric", "Mods ligeros"],
  ["quilt", "parche", "Quilt", "Mods ligeros, compatible con Fabric"],
  ["forge", "yunque", "Forge", "Mods grandes y modpacks"],
  ["neoforge", "martillo", "NeoForge", "Mods grandes, la versión nueva de Forge"]];
const NOMBRE_TIPO = Object.fromEntries(TIPOS_SRV.map(t => [t[0], t[2]]));
const CON_LOADER = new Set(["fabric", "quilt", "forge", "neoforge"]);
const PASOS_ASIST = ["Tipo", "Versión", "Opciones", "Crear"];
const MODOS_TXT = { survival: "Supervivencia", creative: "Creativo", adventure: "Aventura" };
const DIFICULTAD_TXT = { peaceful: "Pacífico", easy: "Fácil", normal: "Normal", hard: "Difícil" };
const gbTxt = mb => `${(mb / 1024).toFixed(2).replace(/\.?0+$/, "")} GB`;
definir("instalar", {
  cada() { return this.est && (this.est.instalando || (this.est.progreso && !this.est.progreso.fin)) ? 3000 : null; },
  crear(r) {
    this.cuerpo = el("div", { class: "inst" });
    vaciar(r, this.cuerpo);
    const m = $("#menuInstalar"); m.setAttribute("aria-label", "Crear servidor"); const tip = $(".tip", m); if (tip) tip.textContent = "Crear servidor";
    this.sel = { tipo: null, version: null, loader: null, snapshots: false, motd: "Servidor de mis amigos", ram: null,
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
  },
  hayServidor() { return !!(this.est && (this.est.carpeta || this.est.servicio)); },
  // ---- armazon: cabecera, pasos, contenido y botones Atras / Siguiente
  pintar() {
    const s = this.sel, nuevo = !this.hayServidor();
    const marcas = el("ol", { class: "inst-pasos", "aria-label": "Pasos" }, PASOS_ASIST.map((t, i) => {
      const n = i + 1, hecho = n < this.paso, ahora = n === this.paso;
      return el("li", {}, el("button", { type: "button", class: "inst-marca" + (hecho ? " hecho" : "") + (ahora ? " ahora" : ""),
        disabled: !hecho, "aria-current": ahora ? "step" : null, onclick: () => this.ir(n) },
        el("span", { class: "inst-marca-num" }, hecho ? ico("check") : String(n)), el("span", {}, t)));
    }));
    this.contenido = el("div", { class: "inst-contenido" });
    this.btnSig = boton(this.paso === 4 ? "Crear servidor" : "Siguiente", this.paso === 4 ? "check" : "flecha", this.paso === 4 ? "grande" : "", () => this.siguiente());
    const elegido = [s.tipo && NOMBRE_TIPO[s.tipo], this.paso > 2 && s.version].filter(Boolean).join(" ");
    const pie = el("div", { class: "inst-pie" },
      this.paso > 1 ? boton("Atrás", "volver", "gris", () => this.ir(this.paso - 1)) : null,
      el("span", { class: "espacio" }), elegido ? el("span", { class: "inst-elegido" }, elegido) : null, this.btnSig);
    vaciar(this.cuerpo,
      el("div", { class: "inst-cab" },
        el("h2", {}, nuevo ? "Crea tu servidor" : "Crear otro servidor"),
        el("p", { class: "muted" }, nuevo ? "Son cuatro pasos. Todo se descarga de las páginas oficiales." : "El servidor que ya tienes se guarda aparte, no se borra.")),
      this.est && !this.est.apt ? alerta("CRITICO", "Aquí no se puede crear un servidor", "En Linux funciona con Linux Mint, Ubuntu o Debian.") : null,
      marcas, this.contenido, pie);
    [null, () => this.pasoTipo(), () => this.pasoVersion(), () => this.pasoOpciones(), () => this.pasoResumen()][this.paso]();
  },
  ir(n) { this.paso = n; this.pintar(); animarEntrada(this.contenido, "entra-der"); $(".contenido").scrollTop = 0; },
  listo() {     // se puede pasar al siguiente paso?
    const s = this.sel, d = this.detalles[`${s.tipo}|${s.version}`];
    if (this.paso === 1) return !!s.tipo;
    if (this.paso === 2) return !!(s.version && d && !d.error && (!CON_LOADER.has(s.tipo) || s.loader) && (!["paper", "purpur"].includes(s.tipo) || d.build));
    if (this.paso === 3) { const err = this.errorOpciones(); return !err && s.eula && Number.isFinite(s.ram) && s.ram >= 512 && (!this.mem || s.ram <= this.mem.maximo_mb) && (!this.hayServidor() || s.reemplazar); }
    return !!(this.est && this.est.apt);
  },
  revisar() { if (this.btnSig) this.btnSig.disabled = !this.listo(); },
  siguiente() { if (!this.listo()) return; if (this.paso < 4) return this.ir(this.paso + 1); return this.crearServidor(); },
  // ---- paso 1: tipo
  pasoTipo() {
    const s = this.sel;
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, "¿Qué tipo de servidor quieres?"),
      el("div", { class: "inst-tipos", role: "radiogroup", "aria-label": "Tipo de servidor" }, TIPOS_SRV.map(([v, i, t, d]) =>
        el("button", { type: "button", role: "radio", "aria-checked": String(s.tipo === v), class: "inst-tipo" + (s.tipo === v ? " elegido" : ""),
          onclick: () => { if (s.tipo !== v) { s.tipo = v; s.version = s.loader = null; } this.ir(2); } },
          el("span", { class: "inst-tipo-ico" }, ico(i)), el("span", { class: "inst-tipo-txt" }, el("b", {}, t), el("span", {}, d)),
          s.tipo === v ? el("span", { class: "inst-tipo-check" }, ico("check")) : null))),
      el("p", { class: "muted peq" }, "Si no sabes cuál, elige Paper: es el más rápido y acepta plugins. Para jugar con mods, Fabric o Forge."));
    this.revisar();
  },
  // ---- paso 2: version exacta
  pasoVersion() {
    const s = this.sel;
    this.buscar = el("input", { type: "search", placeholder: "Buscar versión, por ejemplo 1.20.1", "aria-label": "Buscar versión", spellcheck: "false" });
    this.buscar.addEventListener("input", () => this.pintarLista());
    const sw = interruptor(s.snapshots, { "aria-label": "Mostrar versiones de prueba" });
    sw.addEventListener("change", () => { s.snapshots = sw.checked; this.cargarVersiones(); });
    this.lista = el("div", { class: "inst-lista", role: "listbox", "aria-label": "Versiones de Minecraft" }, el("p", { class: "muted inst-cargando" }, el("span", { class: "girando" }), "Buscando versiones..."));
    this.detalle = el("div", { class: "columna" }, el("p", { class: "muted" }, "Elige una versión de la lista."));
    this.sinRed = el("div");
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, `¿Qué versión de ${NOMBRE_TIPO[s.tipo]}?`),
      this.sinRed,
      el("div", { class: "inst-dos" },
        el("section", { class: "tarjeta" }, el("div", { class: "inst-herr" }, this.buscar,
          el("label", { class: "fila-interruptor peq" }, sw, el("span", {}, "Mostrar versiones de prueba"))), this.lista),
        el("section", { class: "tarjeta" }, this.detalle)));
    this.revisar();
    this.cargarVersiones();
  },
  async cargarVersiones() {
    const s = this.sel, clave = `${s.tipo}|${s.snapshots}`;
    if (!this.listas[clave]) {
      try { this.listas[clave] = await api("/api/instalar/versiones", { tipo: s.tipo, snapshots: s.snapshots }); }
      catch (e) { return vaciar(this.lista, noCargo("No se pudo traer la lista de versiones", e.message, () => this.cargarVersiones())); }
    }
    if (this.paso !== 2 || `${s.tipo}|${s.snapshots}` !== clave) return;
    const r = this.listas[clave];
    vaciar(this.sinRed, r.guardada ? alerta("AVISO", "No hay internet", `La lista se guardó el ${new Date(r.guardada * 1000).toLocaleDateString(IDIOMAS.local, { day: "numeric", month: "long" })}. Para crear el servidor hace falta internet.`,
      boton("Reintentar", "reiniciar", "mini", () => { delete this.listas[clave]; this.cargarVersiones(); })) : null);
    if (!s.version || !r.versiones.some(v => v.id === s.version)) s.version = r.recomendada;
    this.pintarLista(true);
    if (s.version) this.elegirVersion(s.version);
  },
  pintarLista(enfocar) {
    const s = this.sel, r = this.listas[`${s.tipo}|${s.snapshots}`];
    if (!r) return;
    const q = this.buscar.value.trim().toLowerCase();
    const vs = r.versiones.filter(v => !q || v.id.toLowerCase().includes(q));
    if (!vs.length) return vaciar(this.lista, el("p", { class: "muted inst-cargando" }, q ? `Ninguna versión tiene "${q}".` : "No hay versiones."));
    vaciar(this.lista, vs.map(v => el("button", { type: "button", role: "option", "aria-selected": String(v.id === s.version),
      class: "inst-ver" + (v.id === s.version ? " elegido" : ""), "data-v": v.id, onclick: () => this.elegirVersion(v.id) },
      el("span", { class: "inst-ver-id" }, v.id), el("span", { class: "espacio" }),
      v.recomendada ? el("span", { class: "pill ok" }, "Recomendada") : v.snapshot ? el("span", { class: "pill aviso" }, "De prueba") : null)));
    if (enfocar) { const b = this.lista.querySelector(".elegido"); if (b) b.scrollIntoView({ block: "nearest" }); }
  },
  async elegirVersion(v) {
    const s = this.sel;
    if (s.version !== v) s.loader = null;
    s.version = v;
    this.lista.querySelectorAll(".inst-ver").forEach(b => { const si = b.dataset.v === v; b.classList.toggle("elegido", si); b.setAttribute("aria-selected", String(si)); });
    this.revisar();
    const clave = `${s.tipo}|${v}`;
    if (!this.detalles[clave]) {
      vaciar(this.detalle, el("h3", { class: "inst-sub" }, `Minecraft ${v}`), el("p", { class: "muted inst-cargando" }, el("span", { class: "girando" }), "Revisando..."));
      try { this.detalles[clave] = await api("/api/instalar/detalle", { tipo: s.tipo, version: v }); }
      catch (e) { this.detalles[clave] = { error: e.message }; }
    }
    if (this.paso !== 2 || s.version !== v) return;
    const d = this.detalles[clave];
    if (d.error) { this.revisar(); return vaciar(this.detalle, el("h3", { class: "inst-sub" }, `Minecraft ${v}`), noCargo("No se pudo revisar esta versión", d.error, () => { delete this.detalles[clave]; return this.elegirVersion(v); })); }
    if (CON_LOADER.has(s.tipo) && !s.loader) s.loader = d.loader;
    if (["paper", "purpur"].includes(s.tipo)) s.loader = d.build ? d.build.id : null;
    const filas = [fila("Java que necesita", `Java ${d.java}`), el("p", { class: "muted peq" }, "Si falta, se instala solo.")];
    if (CON_LOADER.has(s.tipo) && d.loaders.length) {
      const sel = el("select", { "aria-label": `Versión de ${NOMBRE_TIPO[s.tipo]}` }, d.loaders.map(x => el("option", { value: x.version, selected: x.version === s.loader },
        x.version + (x.version === d.loader ? " (recomendada)" : x.estable ? "" : " (beta)"))));
      sel.addEventListener("change", () => { s.loader = sel.value; });
      filas.unshift(el("div", { class: "campo" }, el("label", {}, `Versión de ${NOMBRE_TIPO[s.tipo]}`), sel));
    }
    if (d.build) filas.unshift(fila("Build", `${d.build.id}${d.build.estable ? "" : " (experimental)"}`));
    vaciar(this.detalle, el("h3", { class: "inst-sub" }, `Minecraft ${v}`), filas,
      d.aviso ? alerta("AVISO", d.aviso, null) : null,
      (this.listas[`${s.tipo}|${s.snapshots}`].versiones.find(x => x.id === v) || {}).snapshot
        ? alerta("AVISO", "Es una versión de prueba", "Puede romper el mundo. Mejor no la uses para jugar en serio.") : null);
    this.revisar();
  },
  // ---- paso 3: opciones basicas
  async pasoOpciones() {
    const s = this.sel;
    if (!this.mem) { try { this.mem = await api("/api/memoria", {}); } catch { this.mem = {}; } if (!this.mem.ok) this.mem = { recomendado_mb: 2048, maximo_mb: 16384, total_mb: null }; }
    if (this.paso !== 3) return;
    const m = this.mem;
    if (!Number.isFinite(s.ram)) s.ram = m.recomendado_mb;
    const motd = el("input", { type: "text", maxlength: "59", value: s.motd, "aria-label": "Nombre del servidor" });
    motd.addEventListener("input", () => { s.motd = motd.value; this.revisar(); });
    const numero = el("input", { type: "number", class: "ram-numero", min: "0.5", step: "any", inputmode: "decimal", value: String(Math.round(s.ram / 1024 * 100) / 100), "aria-label": "Memoria RAM para Minecraft" });
    const unidad = el("select", { class: "ram-unidad", "aria-label": "Unidad" }, el("option", { value: "gb" }, "GB"), el("option", { value: "mb" }, "MB"));
    const consejo = el("span", { class: "peq" });
    const leerRam = () => { const n = Number(String(numero.value).replace(",", ".")); s.ram = Number.isFinite(n) && n > 0 ? Math.round(unidad.value === "gb" ? n * 1024 : n) : NaN; pintarRam(); this.revisar(); };
    const pintarRam = () => {
      const v = s.ram;
      if (!Number.isFinite(v) || v < 512 || v > m.maximo_mb) return vaciar(consejo, el("span", { class: "pill critico" }, `Entre 0.5 y ${gbTxt(m.maximo_mb)}`));
      vaciar(consejo, v === m.recomendado_mb ? el("span", { class: "pill ok" }, ico("check"), "Lo recomendado")
        : v > m.recomendado_mb + 512 ? el("span", { class: "pill aviso" }, "Es mucha para esta PC") : v < 1536 ? el("span", { class: "pill aviso" }, "Muy poca") : el("span", { class: "pill ok" }, "Bien"));
    };
    numero.addEventListener("input", leerRam);
    unidad.addEventListener("change", () => { const v = s.ram; numero.value = Number.isFinite(v) ? (unidad.value === "gb" ? String(Math.round(v / 1024 * 100) / 100) : String(v)) : ""; leerRam(); });
    const sel = (pares, val, etq, k) => { const x = el("select", { "aria-label": etq }, Object.entries(pares).map(([a, b]) => el("option", { value: a, selected: a === val }, b))); x.addEventListener("change", () => { s[k] = x.value; }); return x; };
    const max = el("input", { type: "number", min: "1", max: "100", value: String(s.max), class: "corto", "aria-label": "Máximo de jugadores" });
    max.addEventListener("input", () => { s.max = Number(max.value); this.revisar(); });
    const jugador = el("input", { type: "text", maxlength: "16", value: s.jugador, placeholder: "Opcional", spellcheck: "false", "aria-label": "Tu nombre en Minecraft Java" });
    jugador.addEventListener("input", () => { s.jugador = jugador.value.trim(); this.revisar(); });
    const eula = el("input", { type: "checkbox", checked: s.eula, id: "instEula" });
    eula.addEventListener("change", () => { s.eula = eula.checked; this.revisar(); });
    const leerEula = el("a", { href: "https://aka.ms/MinecraftEULA", class: "inst-enlace", onclick: ev => { ev.preventDefault(); api("/api/instalar/eula", {}).catch(e => aviso(e.message, "mal")); } }, "Leer la EULA");
    let guardar = null;
    if (this.hayServidor()) {
      const chk = el("input", { type: "checkbox", checked: s.reemplazar });
      chk.addEventListener("change", () => { s.reemplazar = chk.checked; this.revisar(); });
      guardar = el("div", { class: "alerta AVISO" }, ico("alerta"), el("div", { class: "texto" },
        el("div", { class: "alerta-titulo" }, "Ya tienes un servidor en esta PC"),
        el("label", { class: "fila-chk peq" }, chk, el("span", {}, "Guardarlo aparte y crear este en su lugar"))));
    }
    this.avisoOpc = el("p", { class: "peq inst-error", role: "alert" });
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, "Lo básico"),
      el("div", { class: "ajustes-rejilla" },
        control("Nombre del servidor", motd, "label", "ancho"),
        control(el("span", {}, el("b", {}, "Memoria RAM"), el("span", { class: "muted peq" }, m.total_mb ? `La PC tiene ${gbTxt(m.total_mb)}. Recomendado: ${gbTxt(m.recomendado_mb)}` : `Recomendado: ${gbTxt(m.recomendado_mb)}`)), [numero, unidad, consejo], "div"),
        control("Máximo de jugadores", max),
        control("Modo de juego", sel(MODOS_TXT, s.modo, "Modo de juego", "modo")),
        control("Dificultad", sel(DIFICULTAD_TXT, s.dificultad, "Dificultad", "dificultad")),
        control(el("span", {}, el("b", {}, "Tu nombre en Minecraft"), el("span", { class: "muted peq" }, "Te hace operador. Solo Java.")), jugador, "label", "ancho")),
      this.avisoOpc, guardar,
      el("div", { class: "inst-eula" }, el("label", { class: "fila-chk", for: "instEula" }, eula, el("span", {}, "Acepto la licencia de Minecraft (EULA) de Mojang")), leerEula));
    pintarRam(); this.revisar();
  },
  errorOpciones() {
    const s = this.sel, n = Number(s.max);
    const err = !s.motd.trim() ? "Escribe un nombre para el servidor." : !(Number.isInteger(n) && n >= 1 && n <= 100) ? "Máximo de jugadores: de 1 a 100."
      : s.jugador && !/^[A-Za-z0-9_]{3,16}$/.test(s.jugador) ? "Tu nombre en Minecraft debe tener de 3 a 16 letras, números o _." : "";
    if (this.avisoOpc) this.avisoOpc.textContent = err;
    return err;
  },
  // ---- paso 4: resumen
  pasoResumen() {
    const s = this.sel, d = this.detalles[`${s.tipo}|${s.version}`] || {};
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, "Revisa y crea"),
      el("div", { class: "inst-dos" },
        el("section", { class: "tarjeta" },
          fila("Tipo", NOMBRE_TIPO[s.tipo]), fila("Minecraft", s.version),
          CON_LOADER.has(s.tipo) ? fila(`Versión de ${NOMBRE_TIPO[s.tipo]}`, s.loader) : s.loader ? fila("Build", s.loader) : null,
          fila("Java", `Java ${d.java || "?"}`), fila("Memoria RAM", gbTxt(s.ram))),
        el("section", { class: "tarjeta" },
          fila("Nombre", crudo(s.motd.trim())), fila("Modo de juego", MODOS_TXT[s.modo]), fila("Dificultad", DIFICULTAD_TXT[s.dificultad]),
          fila("Jugadores", String(s.max)), fila("Operador", s.jugador || "Nadie por ahora"))),
      s.reemplazar ? alerta("AVISO", "El servidor actual se guarda aparte", "Se apaga y su carpeta pasa a llamarse minecraft-server-anterior y la fecha, con su mundo adentro. El nuevo empieza con un mundo nuevo. No se borra nada.") : null,
      el("p", { class: "muted peq" }, document.body.classList.contains("modo-windows") ? "Tarda de 5 a 15 minutos."
        : "Tarda de 5 a 15 minutos. Linux te va a pedir tu contraseña."));
    this.revisar();
  },
  async crearServidor() {
    const s = this.sel;
    let r;
    try {
      r = await api("/api/accion", { tipo: "instalar_servidor", servidor: s.tipo, version: s.version, loader: s.loader || "", motd: s.motd.trim(), jugador: s.jugador,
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
        fila("Desde tu casa (Java)", p.ip ? `${p.ip}` : "la IP de esta PC"),
        fila("Lista blanca", p.jugador_agregado ? "Ya estás en la lista y eres operador" : "Agrega a tus amigos en Jugadores > Lista blanca"),
        p.anterior ? fila("Servidor anterior", p.anterior.split(/[\\/]/).pop()) : null,
        document.body.classList.contains("modo-windows") ? el("p", { class: "muted peq" }, "Si Windows pregunta, toca \"Permitir acceso\" para que tus amigos puedan entrar.") : null,
        p.mods_fallidos && p.mods_fallidos.length ? fila("Mods que no se instalaron", p.mods_fallidos.join(", ")) : null,
        el("p", { class: "muted peq" }, "Para que tus amigos entren por internet, instala Playit (playit.gg) en esta PC. Luego crea ahí un túnel Minecraft Java al puerto 25565."),
        el("div", { class: "grupo-btn" }, boton("Ir a Inicio", "inicio", "", () => this.terminar(true)))));
    else if (p.fin) final = el("div", { class: "columna" }, alerta("CRITICO", "No se pudo terminar la instalación", sinTecnico(tr(p.error || p.texto))),
      el("p", { class: "muted peq" }, "Lo que ya se descargó se queda guardado. Corrige el problema y prueba otra vez."),
      el("div", { class: "grupo-btn" }, boton("Volver a los pasos", "volver", "gris", () => this.terminar(false))));
    vaciar(this.cuerpo, el("div", { class: "inst-cab" }, el("h2", {}, p.fin ? (p.ok ? "Servidor creado" : "No se pudo crear el servidor") : "Creando tu servidor..."),
        nombre ? el("p", { class: "muted" }, nombre) : null),
      el("section", { class: "tarjeta" },
        el("div", { class: "barra-instalar" }, barra(pct, p.fin && !p.ok ? "rojo" : "verde"), el("b", {}, pct + "%")),
        el("p", { class: "inst-progreso-txt" }, p.texto || ""), !p.fin && !corriendo ? el("p", { class: "muted peq" }, "Preparando la instalación...") : null, lista), final);
  },
  terminar(aInicio) {
    this.mirando = false; this.vista = null; this.paso = 1;
    Object.assign(this.sel, { tipo: null, version: null, loader: null, eula: false, reemplazar: false });
    if (aInicio) { $("#menuInstalar").classList.add("oculto"); irA("inicio"); } else programar();
  }
});
