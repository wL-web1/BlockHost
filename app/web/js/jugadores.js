/* Jugadores */
"use strict";

const COLS_RANKING = [["nombre", "Jugador"], ["horas_jugadas", "Horas", 1], ["muertes", "Muertes", 1], ["mobs_matados", "Mobs", 1],
  ["jugadores_matados", "PvP", 1], ["bloques_minados", "Bloques", 1], ["km_caminados", "Km", 1], ["ultima_vez", "Última vez"]];
definir("jugadores", {
  cada() { return this.tab === "invitar" ? null : 6000; },
  crear(r) {
    this.res = el("div", { class: "stats" });
    this.conect = el("div"); this.sel = null;
    this.wl = el("div"); this.wlEstado = el("div", { class: "wl-estado" }); this.wlEspera = el("div", { class: "columna oculto", id: "enEspera" }); this.act = el("div", { class: "lista" });
    this.rk = el("tbody"); this.orden = "horas_jugadas";
    this.roles = el("div", {}, leyendo("Cargando..."));
    this.rkCab = el("tr"); this.tablaRk = el("div", { class: "tabla-caja" }, el("table", {}, el("thead", {}, this.rkCab), this.rk));
    const ay = ayuda("Operador: puede usar todos los comandos. Jugador: juega normal. Bloqueado: no puede entrar. El modo de juego solo se cambia a quien está jugando.");
    const ayWl = ayuda("Con la lista activada solo entran los que estén en ella. Cada mundo tiene la suya. Los que juegan en consola o celular llevan un punto antes del nombre.");
    this.wlBoton = boton("…", "candado", "mini gris pide-jugadores", () => this.wlCambiar());
    this.paneles = {
      conectados: el("div", { class: "panel", id: "jp-conectados", role: "tabpanel", "aria-labelledby": "tab-conectados" }, this.res,
        el("section", { class: "tarjeta" }, h3(0, 0, "Jugando ahora", el("span", { class: "acciones" },
          boton("Mensaje a todos", "mensaje", "mini gris pide-jugadores", () => this.mensaje(true)), boton("Comandos", "consola", "mini gris pide-consola", () => irA("consola")))), this.conect),
        this.cajaAct = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Entradas y salidas de hoy"), this.act)),
      lista: el("div", { class: "panel", id: "jp-lista", role: "tabpanel", "aria-labelledby": "tab-lista" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Lista blanca", el("span", { class: "acciones" }, ayWl.boton, this.wlBoton, boton("Agregar", "mas", "mini pide-jugadores", () => this.wlAgregar()))),
          ayWl.texto, this.wlEstado, this.wl, this.wlEspera)),
      roles: el("div", { class: "panel", id: "jp-roles", role: "tabpanel", "aria-labelledby": "tab-roles" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Roles y permisos", el("span", { class: "acciones" }, ay.boton, boton("Actualizar", "reiniciar", "mini gris", () => this.cargarRoles()))),
          ay.texto, this.roles)),
      estadisticas: el("div", { class: "panel", id: "jp-estadisticas", role: "tabpanel", "aria-labelledby": "tab-estadisticas" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Ranking", el("span", { class: "muted peq" }, "Toca el título de una columna para ordenar")), this.cajaRk = el("div"))),
      invitar: el("div", { class: "panel", id: "jp-invitar", role: "tabpanel", "aria-labelledby": "tab-invitar" }, PAGINAS.invitar.raiz)
    };
    this.tabs = pestanas([["conectados", "Jugando"], ["lista", "Lista blanca"], ["roles", "Roles"], ["estadisticas", "Estadísticas"], ["invitar", "Invitar amigos"]],
      v => this.abrir(v), "Secciones de jugadores", v => "jp-" + v);
    vaciar(r, barraPag(this.tabs), Object.values(this.paneles));
    this.abrir(sessionStorage.getItem("tabJug") || "conectados", true);
  },
  // las demas salen todas de la misma lectura
  parte() { return this.tab === "invitar" ? "invitar/" + PAGINAS.invitar.tab : this.tab === "roles" ? "roles" : ""; },
  mostrarParte() { for (const [k, p] of Object.entries(this.paneles)) p.classList.toggle("oculto", k !== this.tab); },
  // "invitar/celular" abre tambien la pestana de adentro
  abrir(v, sinCargar) {
    const [cual, sub] = v.split("/"), antes = this.tab;
    v = this.paneles[cual] ? cual : "conectados";
    if (sub && v === "invitar") PAGINAS.invitar.abrir(sub, true);
    this.tab = v; sessionStorage.setItem("tabJug", v); this.tabs.marcar(v);
    if (!enPantalla(this)) this.mostrarParte();
    if (!sinCargar && antes !== v && actual === "jugadores") Vistas.cambiar();
  },
  async cargarRoles() {
    const turno = this.turnoRoles = (this.turnoRoles || 0) + 1;
    let r; try { r = await api("/api/roles", {}); } catch (e) { return turno === this.turnoRoles && vaciar(this.roles, noCargo("No se pudieron leer los roles", e.message, () => this.cargarRoles())); }
    if (turno !== this.turnoRoles) return;          // ya se pregunto otra vez: esta respuesta es la vieja
    const admins = new Set(r.admins.map(a => a.nombre.toLowerCase())), ban = new Map(r.baneados.map(b => [b.nombre.toLowerCase(), b]));
    const online = new Set(((this.datos || {}).conectados || []).map(c => c.nombre.toLowerCase()));
    const nombres = [...new Map([...r.lista_blanca, ...r.admins.map(a => a.nombre), ...r.baneados.map(b => b.nombre), ...r.conocidos,
      ...((this.datos || {}).conectados || []).map(c => c.nombre)].map(n => [n.toLowerCase(), n])).values()].sort((a, b) => a.localeCompare(b));
    const rolDe = n => ban.has(n.toLowerCase()) ? "baneado" : admins.has(n.toLowerCase()) ? "admin" : "jugador";
    const PILL = { admin: ["aviso", "Operador"], jugador: ["ok", "Jugador"], baneado: ["critico", "Bloqueado"] };
    const ROLES = [["jugador", "Jugador"], ["admin", "Operador"], ["baneado", "Bloqueado"]];
    vaciar(this.roles, cartas(nombres.map(n => {
      const rol = rolDe(n), conectado = online.has(n.toLowerCase());
      const modo = el("select", { class: "pide-jugadores", disabled: !conectado, "aria-label": `Modo de juego de ${n}` }, [["", conectado ? "Modo de juego..." : "No está jugando"], ["survival", "Supervivencia"], ["creative", "Creativo"], ["adventure", "Aventura"], ["spectator", "Espectador"]].map(([v, t]) => el("option", { value: v }, t)));
      modo.addEventListener("change", async () => { if (modo.value) { await hacer({ tipo: "modo_jugador", nombre: n, modo: modo.value }, `Modo de ${n} cambiado.`); modo.value = ""; } });
      return el("div", { class: "carta carta-rol rol-" + rol },
        el("div", { class: "carta-cab" }, avatar(n), el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, n),
          el("span", { class: "grupo-chips" }, el("span", { class: "pill " + PILL[rol][0] }, PILL[rol][1]), conectado ? chip("jugando", null, "verde") : null,
            !r.lista_blanca.some(w => w.toLowerCase() === n.toLowerCase()) ? chip("fuera de la lista", null, "gris") : null))),
        el("div", { class: "segmentos pide-consola", role: "group", "aria-label": `Rol de ${n}` }, ROLES.map(([v, t]) => el("button", { type: "button", class: "segmento" + (v === rol ? " activo" : ""), "aria-pressed": String(v === rol),
          onclick: () => v !== rol && this.cambiarRol(n, rol, { value: v }) }, t))),
        modo);
    }), ["puerta", "Todavía no hay jugadores", "Salen aquí cuando alguien entra o lo agregas a la lista blanca.",
      boton("Agregar a un amigo", "mas", "mini pide-jugadores", () => this.wlAgregar())], "c-rol"));
  },
  async cambiarRol(n, antes, sel) {
    const nuevo = sel.value;
    const textos = { admin: `${n} será operador: podrá usar todos los comandos (dar objetos, cambiar el mundo, expulsar...). Dáselo solo a gente de mucha confianza.`,
      jugador: `${n} será un jugador normal (sin comandos).`, baneado: `${n} quedará bloqueado y no podrá entrar hasta que le cambies el rol.` };
    if (!await confirmar("Cambiar rol", textos[nuevo], nuevo !== "jugador")) return;
    await hacer({ tipo: "rol", nombre: n, rol: nuevo }, `Rol de ${n} cambiado.`);
    this.cargarRoles();
  },
  async cargar() {
    if (this.tab === "invitar") return PAGINAS.invitar.cargar();
    const j = await api("/api/jugadores"); ultimosJugadores = j; this.datos = j;
    const roles = this.rolesCargados ? null : this.cargarRoles(); this.rolesCargados = true;
    const rd = j.rendimiento || {}, tps = rd.tps;
    repintar(this.res,
      dato("jugadores", "Conectados", `${j.en_linea ?? "?"} / ${j.maximo ?? "?"}`, j.rcon_error ? "Consola: " + j.rcon_error : "jugadores"),
      dato("grafica", "Fluidez", tps !== undefined ? `${tps} / 20` : "?", "20 es lo ideal"),
      dato("sol", "Día del juego", j.dia_juego ?? "?", j.hora_juego || ""),
      dato("seguridad", "Dificultad", delJuego(j.dificultad), `Semilla: ${j.semilla || "?"}`));
    this.online = (j.conectados || []).map(c => c.nombre);
    const con = (fn, c) => () => { this.sel = c.nombre; Promise.resolve(fn()).finally(() => { this.sel = null; }); };
    repintar(this.conect, cartas((j.conectados || []).map(c => el("div", { class: "carta carta-jugador" },
      el("div", { class: "carta-cab" }, avatar(c.nombre, true), el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, c.nombre),
        el("span", { class: "grupo-chips" }, chip(c.bedrock ? "Bedrock" : "Java"), c.modo ? chip(delJuego(c.modo)) : null))),
      medidor("Vida", c.vida, 20, "rojo", "vida-" + c.nombre), medidor("Comida", c.comida, 20, "naranja", "comida-" + c.nombre),
      el("div", { class: "grupo-chips" }, chip(`Nivel ${num(c.nivel)}`, "trofeo"), chip(c.dimension || "?", "red"), chip((c.pos || []).join(" "), "pin")),
      el("div", { class: "carta-acciones pide-jugadores" },
        botonIco("mensaje", "mini gris", `Mensaje privado a ${c.nombre}`, con(() => this.mensaje(false), c)),
        botonIco("tp", "mini gris", `Teletransportar a ${c.nombre}`, con(() => this.teletransportar(), c)),
        botonIco("puerta", "mini rojo", `Expulsar a ${c.nombre}`, con(() => this.expulsar(), c))))),
      ["fogata", "Nadie está jugando", "Cuando alguien entre, sale aquí.", botonInvitar()], "c-jug"));
    const activa = j.whitelist_activa;
    repintar(this.wlEstado, el("span", { class: "pill " + (activa ? "ok" : "aviso") }, activa ? "Activada: solo entran los de la lista" : "Desactivada: entra cualquiera"));
    repintar(this.wlBoton, ico("candado"), activa ? "Desactivar lista" : "Activar lista");
    repintar(this.wl, (j.lista_blanca || []).length ? el("div", { class: "chips-jug" }, (j.lista_blanca || []).sort((a, b) => a.localeCompare(b)).map(n =>
      el("span", { class: "chip-jug" + ((this.online || []).includes(n) ? " en-linea" : "") + (esNuevo("lista", n) ? " entra" : ""), title: n.startsWith(".") ? "Bedrock" : "Java" }, avatar(n), el("span", { "data-no-tr": "" }, n),
        botonIco("x", "quitar pide-jugadores", `Quitar a ${n} de la lista blanca`, () => this.wlQuitar(n)))))
      : vacioBonito("puerta", "La lista está vacía", "Agrega a tus amigos para que puedan entrar.",
        boton("Agregar a un amigo", "mas", "mini pide-jugadores", () => this.wlAgregar())));
    this.pintarEspera(j.en_espera || []);
    this.pintarRanking();
    this.cajaAct.classList.toggle("oculto", !(j.actividad_hoy || []).length);
    repintar(this.act, (j.actividad_hoy || []).slice().reverse().map(a => el("div", { class: "item" },
      el("span", { class: "punto " + (a.evento === "entro" ? "ok" : "gris") }), el("span", { class: "muted num" }, a.hora), el("b", { "data-no-tr": "" }, a.nombre), el("span", { class: "der muted peq" }, { entro: "entró", salio: "salió" }[a.evento] || a.evento))));
    if (this.tab === "roles") await roles;
  },
  // a quien se dejo entrar con el servidor apagado (app/espera_lista.py)
  pintarEspera(lista) {
    const esperan = lista.filter(x => !x.fallo), fallaron = lista.filter(x => x.fallo);
    const quitar = (n, clase = "quitar") => botonIco("x", clase + " pide-jugadores", `Quitar a ${n} de la lista blanca`, () => this.wlQuitar(n));
    this.wlEspera.classList.toggle("oculto", !lista.length);
    repintar(this.wlEspera, esperan.length ? [el("p", { class: "muted" }, "Estos entran a la lista al prender el servidor:"),
      el("div", { class: "chips-jug" }, esperan.map(x => el("span", { class: "chip-jug" }, avatar(x.nombre), el("span", { "data-no-tr": "" }, x.nombre), quitar(x.nombre))))] : null,
      fallaron.map(x => el("div", { class: "fila-espera" }, alerta("AVISO", "No entró a la lista", el("span", {}, x.fallo)), quitar(x.nombre, "quitar gris"))));
  },
  pintarRanking() {
    repintar(this.rkCab, COLS_RANKING.map(([k, t, n]) => columna(t, n, this.orden === k ? (k === "nombre" ? "ascending" : "descending") : null, () => { this.orden = k; this.pintarRanking(); })));
    const k = this.orden, lista = ((this.datos || {}).estadisticas || []).slice();
    if (!lista.length) return vaciar(this.cajaRk, vacioBonito("podio", "Todavía no hay récords", "Horas, muertes y bloques de cada jugador, desde que alguien juegue.", botonInvitar()));
    if (!this.tablaRk.isConnected) vaciar(this.cajaRk, this.tablaRk);
    lista.sort((a, b) => k === "nombre" ? a.nombre.localeCompare(b.nombre) : (b[k] ?? -1) > (a[k] ?? -1) ? 1 : -1);
    repintarFilas(this.rk, lista.map(s => el("tr", { class: (this.online || []).includes(s.nombre) ? "online" : "" },
      el("td", {}, el("span", { class: "td-jug" }, avatar(s.nombre), s.nombre)), el("td", { class: "num" }, num(s.horas_jugadas)), el("td", { class: "num" }, s.muertes), el("td", { class: "num" }, s.mobs_matados),
      el("td", { class: "num" }, s.jugadores_matados), el("td", { class: "num" }, s.bloques_minados), el("td", { class: "num" }, num(s.km_caminados)),
      el("td", {}, fechaCorta(Date.parse(s.ultima_vez) / 1000)))));
  },
  async elegir(titulo) {
    if (this.sel) return this.sel;
    if (!(this.online || []).length) { aviso("Nadie está jugando ahora. Espera a que alguien entre.", "mal"); return null; }
    const s = el("select", {}, this.online.map(n => el("option", { value: n, "data-no-tr": "" }, n)));
    return await modal(titulo, el("div", { class: "campo" }, el("label", {}, "Jugador"), s), [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Elegir jugador", valor: () => s.value }]);
  },
  async mensaje(todos) {
    const destino = todos ? "@a" : await this.elegir("Mensaje privado");
    if (!destino) return;
    const t = await pedir([orbe("mensaje"), todos ? "Mensaje a todos" : `Mensaje para ${destino}`], "Mensaje", "", "", "Enviar");
    if (t) hacer({ tipo: "mensaje", destino, texto: t }, "Mensaje enviado.");
  },
  async teletransportar() {
    const j = await this.elegir("Teletransportar"); if (!j) return;
    const yo = (this.datos.conectados || []).find(c => c.nombre === j) || {};
    const otros = this.online.filter(n => n !== j);
    const modo = el("select", {}, el("option", { value: "jugador" }, "Junto a otro jugador"), el("option", { value: "coords" }, "A unas coordenadas"));
    const destJ = el("select", {}, otros.length ? otros.map(n => el("option", { value: n, "data-no-tr": "" }, n)) : el("option", { value: "" }, "(no hay otros jugadores)"));
    const [x, y, z] = (yo.pos || [0, 80, 0]).map(v => el("input", { type: "number", value: String(v) }));
    const dim = el("select", {}, el("option", { value: "overworld" }, "Mundo normal"), el("option", { value: "nether" }, "Nether"), el("option", { value: "end" }, "End"));
    const bloqueJ = el("div", { class: "campo" }, el("label", {}, "Llevar junto a"), destJ);
    const bloqueC = el("div", { class: "oculto" }, el("div", { class: "fila-campos" }, ["X", "Y", "Z"].map((t, i) => el("div", { class: "campo" }, el("label", {}, t), [x, y, z][i]))),
      el("div", { class: "campo" }, el("label", {}, "Dimensión"), dim));
    if (!otros.length) modo.value = "coords";
    const cambiar = () => { bloqueJ.classList.toggle("oculto", modo.value !== "jugador"); bloqueC.classList.toggle("oculto", modo.value !== "coords"); };
    modo.addEventListener("change", cambiar); cambiar();
    const ok = await modal([orbe("tp", "verde"), `Teletransportar a ${j}`], el("div", {}, el("div", { class: "campo" }, el("label", {}, "Destino"), modo), bloqueJ, bloqueC,
      el("p", { class: "muted peq" }, `Posición actual: ${(yo.pos || []).join(" ")} (${yo.dimension || "?"})`)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Teletransportar", icono: "tp", valor: true,
        revisar: () => { const falta = modo.value === "coords" && [x, y, z].find(c => !c.value.trim()); return falta ? [falta, "Escribe un número"] : null; } }]);
    if (!ok) return;
    const destino = modo.value === "jugador" ? { tipo: "jugador", jugador: destJ.value }
      : { tipo: "coords", x: Number(x.value), y: Number(y.value), z: Number(z.value), dim: dim.value };
    hacer({ tipo: "teleport", jugador: j, destino }, `${j} fue teletransportado.`);
  },
  async expulsar() {
    const j = await this.elegir("Expulsar"); if (!j) return;
    const razon = await pedir([orbe("puerta", "naranja"), `Expulsar a ${j}`], "Motivo (opcional)", "", "Podrá volver a entrar si está en la lista blanca.", "Expulsar");
    if (razon === null) return;
    hacer({ tipo: "expulsar", nombre: j, razon }, `${j} fue expulsado.`);
  },
  async wlAgregar() {
    const n = await pedirJugador();
    if (n) { await hacer({ tipo: "whitelist", op: "add", nombre: n }); this.cargar(); }
  },
  async wlQuitar(n) {
    if (await confirmar("Quitar de la lista", `¿Quitar a ${n}? Ya no podrá entrar.`, true)) { await hacer({ tipo: "whitelist", op: "remove", nombre: n }); this.cargar(); }
  },
  async wlCambiar() {
    const activa = this.datos && this.datos.whitelist_activa;
    if (activa && !await confirmar("Desactivar la lista blanca", "Podrá entrar cualquiera que tenga la dirección del servidor.", true, "Desactivar lista")) return;
    await hacer({ tipo: "whitelist", op: activa ? "off" : "on" }); this.cargar();
  }
});
