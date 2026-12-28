/* Servidor > Memoria y rendimiento: servicios, red, memoria y procesos */
"use strict";

const COLS = [["nombre", "Nombre"], ["pid", "PID", 1], ["usuario", "Usuario"], ["cpu_pct", "CPU %", 1], ["ram_mb", "RAM", 1], ["pss_mb", "RAM real", 1],
  ["lectura_kbs", "Disco L", 1], ["escritura_kbs", "Disco E", 1], ["hilos", "Hilos", 1], ["estado_txt", "Estado"], ["nice", "Prior.", 1], ["activo_s", "Activo", 1], ["cmd", "Comando"]];
const SERVIDOR_RE = /java|playit|python|ssh|minecraft|discord/i;
definir("rendimiento", {
  cada() { return this.intervalo; },
  // en pausa, o con la ventana minimizada: no hace falta mirar todos los programas de la PC. Al volver, sigue en la siguiente vuelta
  quieto() { return this.pausado || document.hidden && this.datos.procesos.length > 0; },
  crear(r) {
    this.intervalo = 3000; this.orden = "cpu_pct"; this.desc = true; this.filtro = "todos"; this.sel = new Set(); this.hist = {};
    this.datos = { procesos: [] };
    this.srv = el("div"); this.red = el("div"); this.mem = el("div", { class: "columna" }); this.pc = el("div");
    this.resumen = el("div", { class: "rejilla cuatro" });
    this.buscar = el("input", { type: "search", placeholder: "Buscar: nombre, PID...  Filtros: cpu>5  ram>100  usuario:root", "aria-label": "Buscar procesos" });
    this.buscar.addEventListener("input", () => this.pintar());
    this.kernel = el("input", { type: "checkbox" }); this.kernel.addEventListener("change", () => this.pintar());
    const chips = el("div", { class: "chips" }, [["todos", "Todos"], ["servidor", "Servidor"], ["mios", "Míos"], ["sistema", "Sistema"]]
      .map(([v, t]) => el("button", { type: "button", class: "chip filtro" + (v === "todos" ? " activo" : ""), "aria-pressed": String(v === "todos"), onclick: ev => { this.filtro = v; marcarUno(chips, ev.currentTarget); this.pintar(); } }, t)));
    const vel = el("select", { "aria-label": "Cada cuánto se actualiza" }, [[2000, "Cada 2 s"], [3000, "Cada 3 s"], [5000, "Cada 5 s"], [10000, "Cada 10 s"]].map(([v, t]) => el("option", { value: v, selected: v === 3000 }, t)));
    vel.addEventListener("change", () => { this.intervalo = Number(vel.value); });
    this.btnPausa = boton("Pausar", "pausa", "gris mini", () => { this.pausado = !this.pausado; vaciar(this.btnPausa, ico(this.pausado ? "play" : "pausa"), this.pausado ? "Reanudar" : "Pausar"); });
    this.thead = el("tr"); this.tbody = el("tbody"); this.cuenta = el("span", { class: "muted peq" });
    this.det = el("div", { class: "detalle" }, el("p", { class: "muted peq" }, "Toca un proceso para ver todos sus datos."));
    document.addEventListener("keydown", ev => { if (this.tbody.checkVisibility() && ev.key === "Delete" && this.sel.size && $("#cubiertaModal").classList.contains("oculto") && ev.target.tagName !== "INPUT") this.matar(15); });
    this.fluidez = el("div", { class: "columna" }); this.estado = el("div"); this.salida = nuevaSalida();
    vaciar(r,
      this.estado, this.fluidez, resultado(this.salida),
      el("div", { class: "rejilla dos" }, tarjeta(0, 0, "Programas del servidor", this.srv), tarjeta(0, 0, "Tu servidor", this.pc), tarjeta(0, 0, "Memoria", this.mem), tarjeta(0, 0, "Red", this.red)),
      el("div", { class: "seccion-cab" }, el("h2", {}, "Administrador de tareas"), el("span", { class: "muted peq" }, "En tiempo real")),
      this.resumen,
      el("div", { class: "herramientas" }, el("label", { class: "buscador-caja chica" }, ico("buscar"), this.buscar), chips,
        el("label", { class: "peq chk solo-linux" }, this.kernel, " Kernel"), vel, this.btnPausa, this.cuenta),
      el("div", { class: "tareas" },
        el("div", { class: "tabla-caja tarjeta sin-relleno" }, el("table", {}, el("thead", {}, this.thead), this.tbody)),
        this.det));
  },
  pintarFluidez() {
    vaciar(this.fluidez, Fluidez.hay() ? el("div", {}, Fluidez.pastilla()) : null, Fluidez.causa(this, () => this.pintarFluidez()));
  },
  pintarEstado(e) {
    const s = e.sistema || {}, mem = e.memoria || {}, p = e.procesos || {}, est = (e.minecraft || {}).estado || {};
    const nombresSrv = { minecraft: ["Minecraft", "el servidor"], playit: ["Playit", "entrada por internet"], viaproxy: ["ViaProxy", "puente para Bedrock"] };
    const dormido = PAGINAS.inicio && PAGINAS.inicio.dormido();
    repintar(this.srv, el("div", { class: "lista" }, Object.entries(e.servicios || {}).map(([n, sv]) => el("div", { class: "item" },
      el("span", { class: "punto " + (sv.activo ? "ok" : sv.arranque_auto === false || (n === "minecraft" && dormido) ? "gris" : "mal") }),
      el("div", { class: "fila-item-txt" }, el("b", {}, (nombresSrv[n] || [n])[0]),
        el("span", { class: "muted peq" }, (nombresSrv[n] || [n, ""])[1] + (sv.activo && sv.activo_s != null ? ` · hace ${dur(sv.activo_s)}` : "")
          + (n === "minecraft" && !sv.activo && dormido ? " · dormido" : ""))),
      el("span", { class: "der grupo-btn " + (n === "minecraft" ? "pide-prender" : "solo-dueno") },
        sv.activo ? botonIco("reiniciar", "mini gris", `Reiniciar ${n}`, () => servicio(n, "restart")) : null,
        sv.activo ? boton("Apagar", "stop", "rojo mini", () => servicio(n, "stop"))
                  : boton("Prender", "play", "mini", () => servicio(n, "start")))))));
    const ips = ((e.red || {}).ips || []).filter(i => !i.includes(":"));
    repintar(this.red, fila("IP en casa", ips.join(", ")),
      Object.entries((e.red || {}).puertos || {}).map(([k, ok]) => fila(k, el("span", { class: "con-punto" }, el("span", { class: "punto " + (ok ? "ok" : "mal") }), ok ? "abierto" : "cerrado"))),
      fila("Latencia local", est.latencia_ms ? est.latencia_ms + " ms" : "—"));
    const tot = mem.total_mb || 1, vp = (p.java || []).find(j => j.es === "viaproxy"), mcj = (p.java || []).find(j => j.es === "minecraft");
    const linea = (nom, val, clase) => el("div", { class: "linea-mem" }, fila(nom, mbTxt(val)), barra(100 * val / tot, clase));
    repintar(this.mem, linea("Minecraft", mcj ? mcj.rss_mb : 0, "verde"), vp ? linea("Bedrock (ViaProxy)", vp.rss_mb, "") : null,
      linea(sesionInfo.windows ? "Windows y otros" : "Linux y otros", p.sistema_rss_mb || 0, "naranja"),
      fila("Disponible", mbTxt(mem.disponible_mb)), fila("Swap usada", mbTxt(mem.swap_usada_mb)),
      mcj ? el("p", { class: "muted peq" }, `Java de Minecraft: Xms ${mcj.xms} · Xmx ${mcj.xmx} · ${mcj.hilos} hilos`) : null);
    const mc = e.minecraft || {};
    repintar(this.pc,
      fila("Nombre de la PC", s.hostname || null), fila("Sistema", s.os || null),
      fila("Procesador", s.cpu_modelo ? `${s.cpu_modelo} (${s.nucleos} núcleos)` : null),
      fila("Memoria RAM", mem.total_mb ? mbTxt(mem.total_mb) : null),
      fila("Disco libre", e.disco && e.disco.libre_gb != null ? `${e.disco.libre_gb} GB de ${e.disco.total_gb} GB` : null),
      fila("Prendida hace", s.uptime ? sesionInfo.windows ? s.uptime : `${s.uptime} · ${s.modo_arranque === "multi-user.target" ? "sin escritorio" : "con escritorio"}` : null),
      mc.carpeta ? fila("Carpeta del servidor", mc.carpeta) : null);
  },
  // esa PC no contesta: los numeros de antes ya no valen
  pintarSinDatos() {
    this.estHora = 0; this.pintado = true; this.datos = { procesos: [] };
    repintar(this.resumen, [["cpu", "Procesador"], ["ram", "Memoria"], ["reiniciar", "Swap"], ["cubo", "Procesos"]].map(([i, n]) => dato(i, n, "—")));
    for (const caja of [this.srv, this.pc, this.mem, this.red]) vaciar(caja, el("p", { class: "muted peq" }, "—"));
    vaciar(this.fluidez); this.pintar(); this.pintarDetalle();
  },
  async cargar() {
    if (this.leyendo) return; this.leyendo = true;
    if (!this.estHora || Date.now() - this.estHora > 10000) {
      this.estHora = Date.now();
      if (ultimoEstado && !this.pintado) { this.pintado = true; this.pintarEstado(ultimoEstado); }
      Fluidez.medir(60, () => this.pintarFluidez()); this.pintarFluidez();
      api("/api/estado").then(e => { ultimoEstado = e; this.pintarEstado(e); }).catch(() => {});
    }
    try { this.datos = await api("/api/procesos"); }
    catch (e) { this.pintarSinDatos(); throw e; }
    finally { this.leyendo = false; }
    const d = this.datos, mem = d.memoria;
    for (const p of d.procesos) { const h = this.hist[p.pid] ||= { cpu: [], ram: [] }; h.cpu.push(p.cpu_pct); h.ram.push(p.ram_mb); if (h.cpu.length > 40) { h.cpu.shift(); h.ram.shift(); } }
    const vivos = new Set(d.procesos.map(p => p.pid)); for (const k of Object.keys(this.hist)) if (!vivos.has(Number(k))) delete this.hist[k];
    for (const pid of [...this.sel]) if (!vivos.has(pid)) this.sel.delete(pid);
    repintar(this.resumen,
      dato("cpu", "Procesador", num(d.cpu_total_pct, 0) + "%", (d.carga || []).length ? `Carga: ${d.carga.join(" / ")}` : "",
        el("div", { class: "nucleos" }, (d.nucleos || []).map((v, i) => el("div", { class: "n", title: `Núcleo ${i + 1}: ${num(v, 0)}%` }, el("i", { p: v }))))),
      dato("ram", "Memoria", num(mem.usada_pct, 0) + "%", mem.cache_mb ? `${mbTxt(mem.usada_mb)} usada · cache ${mbTxt(mem.cache_mb)}` : `${mbTxt(mem.usada_mb)} usada`, barra(mem.usada_pct, undefined, "rend-ram")),
      dato("reiniciar", "Swap", num(mem.swap_pct, 0) + "%", `${mbTxt(mem.swap_usada_mb)} de ${mbTxt(mem.swap_total_mb)}`, barra(mem.swap_pct, undefined, "rend-swap")),
      dato("cubo", "Procesos", String(d.procesos.length), `${d.total_hilos} hilos`));
    this.pintar(); this.pintarDetalle();
  },
  coincide(p) {
    if (!this.kernel.checked && p.kernel) return false;
    if (this.filtro === "servidor" && !SERVIDOR_RE.test(p.nombre + " " + p.cmd)) return false;
    if (this.filtro === "mios" && p.usuario !== usuarioActual) return false;
    if (this.filtro === "sistema" && p.usuario !== "root" && p.usuario !== "Windows") return false;
    for (const t of this.buscar.value.toLowerCase().split(/\s+/).filter(Boolean)) {
      let mm;
      if ((mm = t.match(/^(cpu|ram|hilos|pid)([<>=])(\d+(\.\d+)?)$/))) {
        const v = { cpu: p.cpu_pct, ram: p.ram_mb, hilos: p.hilos, pid: p.pid }[mm[1]], n = Number(mm[3]);
        if (!(mm[2] === ">" ? v > n : mm[2] === "<" ? v < n : v === n)) return false;
      } else if ((mm = t.match(/^(usuario|user|estado|pid):(.+)$/))) {
        const v = { usuario: p.usuario, user: p.usuario, estado: p.estado, pid: String(p.pid) }[mm[1]];
        if (String(v).toLowerCase() !== mm[2]) return false;
      } else if (!(p.nombre.toLowerCase().includes(t) || p.cmd.toLowerCase().includes(t) || String(p.pid) === t || p.usuario.toLowerCase() === t)) return false;
    }
    return true;
  },
  pintar() {
    repintar(this.thead, COLS.map(([k, t, n]) => columna(t, n, this.orden === k ? (this.desc ? "descending" : "ascending") : null,
      () => { this.desc = this.orden === k ? !this.desc : !!n; this.orden = k; this.pintar(); })));
    const k = this.orden, s = this.desc ? -1 : 1;
    const lista = this.datos.procesos.filter(p => this.coincide(p)).sort((a, b) => {
      const x = a[k] ?? -1, y = b[k] ?? -1; return (typeof x === "string" ? x.localeCompare(y) : x - y) * s;
    });
    this.cuenta.textContent = `${lista.length} de ${this.datos.procesos.length}`;
    const f = v => v === null || v === undefined ? "—" : v;
    repintarFilas(this.tbody, lista.map(p => el("tr", { class: (this.sel.has(p.pid) ? "sel " : "") + (p.cpu_pct >= 50 || p.ram_pct >= 25 ? "alto" : p.cpu_pct >= 10 || p.ram_pct >= 10 ? "medio" : ""),
        onclick: ev => { if (!ev.ctrlKey) this.sel.clear(); this.sel.has(p.pid) && ev.ctrlKey ? this.sel.delete(p.pid) : this.sel.add(p.pid); this.foco = p.pid; this.pintar(); this.pintarDetalle(); } },
      el("td", {}, el("button", { type: "button", class: "fila-btn", "data-foco": "proceso " + p.pid, "aria-pressed": String(this.sel.has(p.pid)) }, p.nombre)), el("td", { class: "num" }, p.pid), el("td", {}, p.usuario), el("td", { class: "num calor" }, num(p.cpu_pct, 1)),
      el("td", { class: "num calor" }, mbTxt(p.ram_mb)), el("td", { class: "num" }, p.pss_mb === null ? "—" : mbTxt(p.pss_mb)),
      el("td", { class: "num" }, p.lectura_kbs === null ? "—" : num(p.lectura_kbs) + " KB/s"), el("td", { class: "num" }, p.escritura_kbs === null ? "—" : num(p.escritura_kbs) + " KB/s"),
      el("td", { class: "num" }, f(p.hilos)), el("td", {}, p.estado_txt), el("td", { class: "num" }, p.nice), el("td", { class: "num" }, dur(p.activo_s)),
      el("td", { class: "cmd", title: p.cmd }, p.cmd))));
  },
  pintarDetalle() {
    const p = this.datos.procesos.find(x => x.pid === this.foco);
    if (!p) return repintar(this.det, el("p", { class: "muted peq" }, this.foco ? "El proceso ya terminó." : "Toca un proceso para ver sus datos. Ctrl+clic elige varios y Supr los finaliza."));
    const h = this.hist[p.pid] || { cpu: [], ram: [] };
    const hijos = this.datos.procesos.filter(x => x.ppid === p.pid);
    const padre = this.datos.procesos.find(x => x.pid === p.ppid);
    const n = this.sel.size > 1 ? ` (${this.sel.size} seleccionados)` : "";
    repintar(this.det, h3("tareas", "aqua", p.nombre, el("span", { class: "muted peq" }, `PID ${p.pid}`)),
      el("div", { class: "muted peq" }, `CPU ${num(p.cpu_pct, 1)}%`), spark(h.cpu, Math.max(5, ...h.cpu)),
      el("div", { class: "muted peq" }, `RAM ${mbTxt(p.ram_mb)}`), spark(h.ram, null, true),
      el("div", {},
        fila("Usuario", p.usuario), fila("Estado", p.estado_txt), fila("RAM (residente)", mbTxt(p.ram_mb) + ` · ${num(p.ram_pct, 1)}%`),
        fila("RAM real (PSS)", p.pss_mb === null ? "solo visible con permisos" : mbTxt(p.pss_mb)), fila("Swap", mbTxt(p.swap_mb)), fila("Memoria virtual", mbTxt(p.virtual_mb)),
        fila("Tiempo de CPU total", dur(p.cpu_tiempo_s)), fila("Activo desde hace", dur(p.activo_s)), fila("Hilos", p.hilos),
        fila("Prioridad (nice)", `${p.nice} ${p.nice > 0 ? "(baja)" : p.nice < 0 ? "(alta)" : "(normal)"}`),
        fila("Disco", p.lectura_kbs === null ? "solo visible con permisos" : `lee ${num(p.lectura_kbs)} KB/s · escribe ${num(p.escritura_kbs)} KB/s`),
        fila("Archivos abiertos", p.archivos_abiertos ?? "solo visible con permisos"),
        fila("Proceso padre", padre ? `${padre.nombre} (${padre.pid})` : p.ppid),
        fila("Procesos hijos", hijos.length ? hijos.map(x => `${x.nombre} (${x.pid})`).join(", ") : "ninguno")),
      el("div", { class: "cmdbox" }, p.cmd),
      el("div", { class: "grupo-btn" }, boton("Copiar comando", "copiar", "gris mini", () => alPortapapeles(p.cmd, "Comando copiado."))),
      el("div", { class: "muted peq separado" }, "Acciones" + n),
      el("div", { class: "grupo-btn" },
        boton("Finalizar", "stop", "naranja mini", () => this.matar(15)),
        boton("Forzar cierre", "alerta", "rojo mini", () => this.matar(9)),
        boton("Pausar", "pausa", "gris mini", () => this.matar(19)),
        boton("Reanudar", "play", "gris mini", () => this.matar(18))),
      el("div", { class: "grupo-btn" }, el("span", { class: "muted peq" }, "Prioridad:"),
        boton("Baja", null, "mini gris", () => this.prioridad(10)),
        boton("Normal", null, "mini gris", () => this.prioridad(0)),
        boton("Alta", null, "mini", () => this.prioridad(-5))));
  },
  elegidos() { return this.datos.procesos.filter(p => this.sel.has(p.pid)); },
  async matar(senal) {
    const ps = this.elegidos(); if (!ps.length) return aviso("Elige un proceso de la tabla.", "mal");
    const nombre = { 15: "Finalizar", 9: "Forzar el cierre de", 19: "Pausar", 18: "Reanudar" }[senal];
    const avisos = [];
    for (const p of ps) {
      if (["sshd", "systemd", "init", "dbus-daemon", "systemd-journal", "systemd-logind", "NetworkManager"].includes(p.nombre)) avisos.push(`${p.nombre} es parte del sistema: cerrarlo puede dejarte sin conexión.`);
      if (p.nombre === "java" && /fabric|server\.jar/.test(p.cmd)) avisos.push("Es el servidor de Minecraft: mejor usa el botón Apagar de arriba.");
      if (p.nombre === "java" && /ViaProxy/.test(p.cmd)) avisos.push("Es ViaProxy: los jugadores de Bedrock saldrán del servidor.");
      if (/playit/.test(p.nombre)) avisos.push("Es Playit: nadie podrá entrar desde internet.");
    }
    const texto = `${nombre}: ${ps.map(p => `${p.nombre} (${p.pid})`).join(", ")}.` + (avisos.length ? "\n\n" + avisos.join("\n") : "");
    const titulo = { 15: "Finalizar proceso", 9: "Forzar cierre", 19: "Pausar proceso" }[senal];
    if (senal !== 18 && !await confirmar(titulo, texto, senal === 9 || avisos.length > 0)) return;
    await hacer({ tipo: "matar", pids: ps.map(p => p.pid), senal }, "Listo.");
    setTimeout(() => this.cargar(), 800);
  },
  async prioridad(valor) {
    const ps = this.elegidos(); if (!ps.length) return aviso("Elige un proceso de la tabla.", "mal");
    await hacer({ tipo: "prioridad", pids: ps.map(p => p.pid), valor }, "Prioridad cambiada.");
    setTimeout(() => this.cargar(), 800);
  }
});
