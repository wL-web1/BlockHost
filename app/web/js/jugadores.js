/* Jugadores */
"use strict";

definir("jugadores", {
  cada: () => 6000,
  crear(r) {
    this.res = el("div", { class: "stats" });
    this.conect = el("div"); this.sel = null;
    this.wl = el("div"); this.wlEstado = el("div", { class: "wl-estado" }); this.act = el("div", { class: "lista" });
    this.rk = el("tbody"); this.orden = "horas_jugadas";
    this.roles = el("div", {}, el("p", { class: "muted" }, "Cargando..."));
    const cab = (...c) => el("thead", {}, el("tr", {}, c.map(([k, t, n]) => el("th", { class: n ? "num" : "", onclick: k ? () => { this.orden = k; this.pintarRanking(); } : null }, t))));
    const ay = ayuda("Administrador: puede usar comandos y construir en el spawn. Jugador: juega normal. Bloqueado: no puede entrar al servidor. El modo de juego solo se puede cambiar a quien esta conectado.");
    const ayWl = ayuda("Con la lista activada solo entran los jugadores de la lista. Es la lista del mundo activo. Bedrock: pon un punto antes del nombre (ej: .Steve123).");
    this.wlBoton = boton("…", "candado", "mini gris", () => this.wlCambiar());
    this.paneles = {
      conectados: el("div", { class: "panel", id: "jp-conectados", role: "tabpanel" }, this.res,
        el("section", { class: "tarjeta" }, h3(0, 0, "Conectados ahora", el("span", { class: "acciones" },
          boton("Mensaje a todos", "mensaje", "mini gris", () => this.mensaje(true)), boton("Comandos", "consola", "mini gris", () => irA("consola")))), this.conect),
        el("section", { class: "tarjeta" }, h3(0, 0, "Entradas y salidas de hoy"), this.act)),
      lista: el("div", { class: "panel", id: "jp-lista", role: "tabpanel" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Lista blanca", el("span", { class: "acciones" }, ayWl.boton, this.wlBoton, boton("Agregar", "mas", "mini", () => this.wlAgregar()))),
          ayWl.texto, this.wlEstado, this.wl)),
      roles: el("div", { class: "panel", id: "jp-roles", role: "tabpanel" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Roles y permisos", el("span", { class: "acciones" }, ay.boton, boton("Actualizar", "reiniciar", "mini gris", () => this.cargarRoles()))),
          ay.texto, this.roles)),
      estadisticas: el("div", { class: "panel", id: "jp-estadisticas", role: "tabpanel" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Ranking", el("span", { class: "muted peq" }, "Toca una columna para ordenar")),
          el("div", { class: "tabla-caja" }, el("table", {}, cab(["nombre", "Jugador"], ["horas_jugadas", "Horas", 1], ["muertes", "Muertes", 1], ["mobs_matados", "Mobs", 1],
            ["jugadores_matados", "PvP", 1], ["bloques_minados", "Bloques", 1], ["km_caminados", "Km", 1], ["ultima_vez", "Ultima vez"]), this.rk))))
    };
    this.tabs = pestanas([["conectados", "Conectados"], ["lista", "Lista blanca"], ["roles", "Roles"], ["estadisticas", "Estadisticas"]],
      v => this.abrir(v), "Secciones de jugadores", v => "jp-" + v);
    vaciar(r, barraPag(this.tabs), Object.values(this.paneles));
    this.abrir(sessionStorage.getItem("tabJug") || "conectados");
  },
  abrir(v) {
    if (!this.paneles[v]) v = "conectados";
    this.tab = v; sessionStorage.setItem("tabJug", v); this.tabs.marcar(v);
    for (const [k, p] of Object.entries(this.paneles)) p.classList.toggle("oculto", k !== v);
  },
  async cargarRoles() {
    let r; try { r = await api("/api/roles", {}); } catch (e) { return vaciar(this.roles, alerta("AVISO", "No se pudieron leer los roles", e.message)); }
    const admins = new Set(r.admins.map(a => a.nombre.toLowerCase())), ban = new Map(r.baneados.map(b => [b.nombre.toLowerCase(), b]));
    const online = new Set(((this.datos || {}).conectados || []).map(c => c.nombre.toLowerCase()));
    const nombres = [...new Map([...r.lista_blanca, ...r.admins.map(a => a.nombre), ...r.baneados.map(b => b.nombre), ...r.conocidos,
      ...((this.datos || {}).conectados || []).map(c => c.nombre)].map(n => [n.toLowerCase(), n])).values()].sort((a, b) => a.localeCompare(b));
    const rolDe = n => ban.has(n.toLowerCase()) ? "baneado" : admins.has(n.toLowerCase()) ? "admin" : "jugador";
    const PILL = { admin: ["aviso", "Administrador"], jugador: ["ok", "Jugador"], baneado: ["critico", "Bloqueado"] };
    const ROLES = [["jugador", "Jugador", "usuario"], ["admin", "Admin", "llave"], ["baneado", "Bloqueado", "candado"]];
    vaciar(this.roles, cartas(nombres.map(n => {
      const rol = rolDe(n), conectado = online.has(n.toLowerCase());
      const modo = el("select", { disabled: !conectado, "aria-label": `Modo de juego de ${n}` }, [["", conectado ? "Modo de juego..." : "Desconectado"], ["survival", "Supervivencia"], ["creative", "Creativo"], ["adventure", "Aventura"], ["spectator", "Espectador"]].map(([v, t]) => el("option", { value: v }, t)));
      modo.addEventListener("change", async () => { if (modo.value) { await hacer({ tipo: "modo_jugador", nombre: n, modo: modo.value }, `Modo de ${n} cambiado.`); modo.value = ""; } });
      return el("div", { class: "carta carta-rol rol-" + rol },
        el("div", { class: "carta-cab" }, avatar(n), el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo" }, n),
          el("span", { class: "grupo-chips" }, el("span", { class: "pill " + PILL[rol][0] }, PILL[rol][1]), conectado ? chip("en linea", null, "verde") : null,
            !r.lista_blanca.some(w => w.toLowerCase() === n.toLowerCase()) ? chip("fuera de la lista", null, "gris") : null))),
        el("div", { class: "segmentos", role: "group", "aria-label": `Rol de ${n}` }, ROLES.map(([v, t, i]) => el("button", { type: "button", class: "segmento" + (v === rol ? " activo" : ""), "aria-pressed": String(v === rol),
          onclick: () => v !== rol && this.cambiarRol(n, rol, { value: v }) }, ico(i), t))),
        modo);
    }), ["usuario", "Todavia no hay jugadores", "Aparecen cuando alguien entra o lo agregas a la lista blanca."], "c-rol"));
  },
  async cambiarRol(n, antes, sel) {
    const nuevo = sel.value;
    const textos = { admin: `${n} sera Administrador: podra usar TODOS los comandos (dar objetos, cambiar el mundo, expulsar...). Dalo solo a gente de mucha confianza.`,
      jugador: `${n} sera un jugador normal (sin comandos).`, baneado: `${n} quedara bloqueado y no podra entrar al servidor hasta que le cambies el rol.` };
    if (!await confirmar("Cambiar rol", textos[nuevo], nuevo !== "jugador")) return;
    await hacer({ tipo: "rol", nombre: n, rol: nuevo }, `Rol de ${n} cambiado.`);
    this.cargarRoles();
  },
  async cargar() {
    const j = await api("/api/jugadores"); ultimosJugadores = j; this.datos = j;
    if (!this.rolesCargados) { this.rolesCargados = true; this.cargarRoles(); }
    const rd = j.rendimiento || {}, tps = rd.tps;
    vaciar(this.res,
      dato("jugadores", "En linea", `${j.en_linea ?? "?"} / ${j.maximo ?? "?"}`, j.rcon_error ? "RCON: " + j.rcon_error : "jugadores"),
      dato("grafica", "Fluidez (TPS)", tps !== undefined ? `${tps} / 20` : "?", `${rd.mspt ?? "?"} ms por tick`),
      dato("sol", "Dia del juego", j.dia_juego ?? "?", j.hora_juego || ""),
      dato("seguridad", "Dificultad", j.dificultad || "?", `Semilla: ${j.semilla || "?"}`));
    this.online = (j.conectados || []).map(c => c.nombre);
    const con = (fn, c) => () => { this.sel = c.nombre; Promise.resolve(fn()).finally(() => { this.sel = null; }); };
    vaciar(this.conect, cartas((j.conectados || []).map(c => el("div", { class: "carta carta-jugador" },
      el("div", { class: "carta-cab" }, avatar(c.nombre, true), el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo" }, c.nombre),
        el("span", { class: "grupo-chips" }, chip(c.bedrock ? "Bedrock" : "Java"), c.modo ? chip(c.modo) : null))),
      medidor("Vida", c.vida, 20, "rojo", "vida-" + c.nombre), medidor("Comida", c.comida, 20, "naranja", "comida-" + c.nombre),
      el("div", { class: "grupo-chips" }, chip(`Nivel ${num(c.nivel)}`, "trofeo"), chip(c.dimension || "?", "red"), chip((c.pos || []).join(" "), "pin")),
      el("div", { class: "carta-acciones" },
        botonIco("mensaje", "mini gris", `Mensaje privado a ${c.nombre}`, con(() => this.mensaje(false), c)),
        botonIco("tp", "mini gris", `Teletransportar a ${c.nombre}`, con(() => this.teletransportar(), c)),
        botonIco("puerta", "mini rojo", `Expulsar a ${c.nombre}`, con(() => this.expulsar(), c))))),
      ["jugadores", "Nadie conectado", "Cuando alguien entre aparece aqui."], "c-jug"));
    const activa = j.whitelist_activa;
    vaciar(this.wlEstado, el("span", { class: "pill " + (activa ? "ok" : "aviso") }, activa ? "Activada: solo entran los de la lista" : "Apagada: entra cualquiera"));
    vaciar(this.wlBoton, ico("candado"), activa ? "Apagar lista" : "Activar lista");
    vaciar(this.wl, (j.lista_blanca || []).length ? el("div", { class: "chips-jug" }, (j.lista_blanca || []).sort((a, b) => a.localeCompare(b)).map(n =>
      el("span", { class: "chip-jug" + ((this.online || []).includes(n) ? " en-linea" : "") + (esNuevo("lista", n) ? " entra" : ""), title: n.startsWith(".") ? "Bedrock" : "Java" }, avatar(n), el("span", {}, n),
        botonIco("x", "quitar", `Quitar a ${n} de la lista blanca`, () => this.wlQuitar(n)))))
      : vacioBonito("lista", "La lista esta vacia", "Agrega a tus amigos para que puedan entrar."));
    this.pintarRanking();
    vaciar(this.act, (j.actividad_hoy || []).slice().reverse().map(a => el("div", { class: "item" },
      el("span", { class: "punto " + (a.evento === "entro" ? "ok" : "gris") }), el("span", { class: "muted num" }, a.hora), el("b", {}, a.nombre), el("span", { class: "der muted peq" }, a.evento))),
      (j.actividad_hoy || []).length ? null : el("p", { class: "muted" }, "Nadie ha entrado hoy."));
  },
  pintarRanking() {
    const k = this.orden, lista = ((this.datos || {}).estadisticas || []).slice();
    lista.sort((a, b) => k === "nombre" ? a.nombre.localeCompare(b.nombre) : (b[k] ?? -1) > (a[k] ?? -1) ? 1 : -1);
    vaciar(this.rk, lista.map(s => el("tr", { class: (this.online || []).includes(s.nombre) ? "online" : "" },
      el("td", {}, el("span", { class: "td-jug" }, avatar(s.nombre), s.nombre)), el("td", { class: "num" }, num(s.horas_jugadas)), el("td", { class: "num" }, s.muertes), el("td", { class: "num" }, s.mobs_matados),
      el("td", { class: "num" }, s.jugadores_matados), el("td", { class: "num" }, s.bloques_minados), el("td", { class: "num" }, num(s.km_caminados)),
      el("td", {}, (s.ultima_vez || "—").replace("T", " ")))));
  },
  async elegir(titulo) {
    if (this.sel) return this.sel;
    if (!(this.online || []).length) { aviso("No hay jugadores conectados.", "mal"); return null; }
    const s = el("select", {}, this.online.map(n => el("option", { value: n }, n)));
    return await modal(titulo, el("div", { class: "campo" }, el("label", {}, "Jugador"), s), [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Aceptar", valor: () => s.value }]);
  },
  async mensaje(todos) {
    const destino = todos ? "@a" : await this.elegir("Mensaje privado");
    if (!destino) return;
    const t = await pedir([orbe("mensaje"), todos ? "Mensaje a todos" : `Mensaje para ${destino}`], "Mensaje");
    if (t) hacer({ tipo: "mensaje", destino, texto: t }, "Mensaje enviado.");
  },
  async teletransportar() {
    const j = await this.elegir("Teletransportar"); if (!j) return;
    const yo = (this.datos.conectados || []).find(c => c.nombre === j) || {};
    const otros = this.online.filter(n => n !== j);
    const modo = el("select", {}, el("option", { value: "jugador" }, "Junto a otro jugador"), el("option", { value: "coords" }, "A unas coordenadas"));
    const destJ = el("select", {}, otros.length ? otros.map(n => el("option", { value: n }, n)) : el("option", { value: "" }, "(no hay otros jugadores)"));
    const [x, y, z] = (yo.pos || [0, 80, 0]).map(v => el("input", { type: "number", value: String(v) }));
    const dim = el("select", {}, el("option", { value: "overworld" }, "Mundo normal"), el("option", { value: "nether" }, "Nether"), el("option", { value: "end" }, "End"));
    const bloqueJ = el("div", { class: "campo" }, el("label", {}, "Llevar junto a"), destJ);
    const bloqueC = el("div", { class: "oculto" }, el("div", { class: "fila-campos" }, ["X", "Y", "Z"].map((t, i) => el("div", { class: "campo" }, el("label", {}, t), [x, y, z][i]))),
      el("div", { class: "campo" }, el("label", {}, "Dimension"), dim));
    if (!otros.length) modo.value = "coords";
    const cambiar = () => { bloqueJ.classList.toggle("oculto", modo.value !== "jugador"); bloqueC.classList.toggle("oculto", modo.value !== "coords"); };
    modo.addEventListener("change", cambiar); cambiar();
    const ok = await modal([orbe("tp", "verde"), `Teletransportar a ${j}`], el("div", {}, el("div", { class: "campo" }, el("label", {}, "Destino"), modo), bloqueJ, bloqueC,
      el("p", { class: "muted peq" }, `Posicion actual: ${(yo.pos || []).join(" ")} (${yo.dimension || "?"})`)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Teletransportar", icono: "tp", clase: "verde", valor: true }]);
    if (!ok) return;
    const destino = modo.value === "jugador" ? { tipo: "jugador", jugador: destJ.value }
      : { tipo: "coords", x: Number(x.value), y: Number(y.value), z: Number(z.value), dim: dim.value };
    hacer({ tipo: "teleport", jugador: j, destino }, `${j} fue teletransportado.`);
  },
  async expulsar() {
    const j = await this.elegir("Expulsar"); if (!j) return;
    const razon = await pedir([orbe("puerta", "naranja"), `Expulsar a ${j}`], "Razon (opcional)", "", "Podra volver a entrar si esta en la lista blanca.");
    if (razon === null) return;
    hacer({ tipo: "expulsar", nombre: j, razon }, `${j} fue expulsado.`);
  },
  async wlAgregar() {
    const n = await pedir([orbe("mas", "verde"), "Agregar a la lista blanca"], "Nombre exacto del jugador", "",
      "Bedrock: pon un punto antes del nombre (ej: .Steve123). Si nunca ha entrado, apaga la lista un momento, deja que entre y luego agregalo.");
    if (n) { await hacer({ tipo: "whitelist", op: "add", nombre: n }); this.cargar(); }
  },
  async wlQuitar(n) {
    if (await confirmar("Quitar de la lista", `¿Quitar a ${n}? Ya no podra entrar.`, true)) { await hacer({ tipo: "whitelist", op: "remove", nombre: n }); this.cargar(); }
  },
  async wlCambiar() {
    const activa = this.datos && this.datos.whitelist_activa;
    if (activa && !await confirmar("Apagar la lista blanca", "Cualquier persona con la direccion del servidor podra entrar.", true)) return;
    await hacer({ tipo: "whitelist", op: activa ? "off" : "on" }); this.cargar();
  }
});
