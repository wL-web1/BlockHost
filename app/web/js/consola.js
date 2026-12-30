/* Consola y asistente de comandos */
"use strict";

const OPC = {
  modo: [["survival", "Supervivencia"], ["creative", "Creativo"], ["adventure", "Aventura"], ["spectator", "Espectador"]],
  dif: [["peaceful", "Pacífico"], ["easy", "Fácil"], ["normal", "Normal"], ["hard", "Difícil"]],
  valor: [["true", "Activado"], ["false", "Desactivado"]],
  efecto: [["speed", "Velocidad"], ["haste", "Prisa minera"], ["strength", "Fuerza"], ["jump_boost", "Súper salto"], ["regeneration", "Regeneración"],
    ["resistance", "Resistencia"], ["fire_resistance", "Resistencia al fuego"], ["water_breathing", "Respirar bajo el agua"], ["night_vision", "Visión nocturna"],
    ["invisibility", "Invisibilidad"], ["slow_falling", "Caída lenta"], ["glowing", "Brillar (se ve a través de paredes)"]],
  estructura: [["#minecraft:village", "Aldea"], ["minecraft:stronghold", "Fortaleza (portal al End)"], ["minecraft:ancient_city", "Ciudad antigua"],
    ["minecraft:trial_chambers", "Cámaras de desafío"], ["minecraft:mansion", "Mansión del bosque"], ["minecraft:monument", "Monumento oceánico"],
    ["#minecraft:ruined_portal", "Portal en ruinas"], ["minecraft:fortress", "Fortaleza del Nether"], ["minecraft:bastion_remnant", "Bastión del Nether"]],
};
const OBJETOS = ["diamond", "iron_ingot", "gold_ingot", "emerald", "netherite_ingot", "coal", "cooked_beef", "bread", "golden_apple", "golden_carrot",
  "torch", "oak_log", "oak_planks", "cobblestone", "stone_bricks", "glass", "white_bed", "chest", "crafting_table", "furnace",
  "diamond_pickaxe", "diamond_sword", "diamond_axe", "bow", "arrow", "shield", "elytra", "firework_rocket", "ender_pearl", "totem_of_undying",
  "experience_bottle", "name_tag", "saddle", "lead", "bucket", "water_bucket", "shulker_box", "spyglass"];
const J = { tipo: "jugador" }, N = (min, max, def, etiqueta) => ({ tipo: "numero", min, max, def, etiqueta });
const COMANDOS = [
  { grupo: "Tiempo y clima", icono: "sol", lista: [
    { n: "Hacer de día", d: "Pone la hora en la mañana.", c: "time set day" },
    { n: "Hacer de noche", d: "Pone la hora en la noche.", c: "time set night" },
    { n: "Mediodía", d: "El sol en lo más alto.", c: "time set noon" },
    { n: "Quitar la lluvia", d: "Cielo despejado.", c: "weather clear" },
    { n: "Hacer llover", d: "Empieza a llover.", c: "weather rain" },
    { n: "Tormenta", d: "Lluvia con rayos.", c: "weather thunder" }] },
  { grupo: "Jugadores", icono: "usuario", lista: [
    { n: "Cambiar modo de juego", d: "Supervivencia, creativo, aventura o espectador.", c: "gamemode {modo} {jugador}", campos: { modo: { tipo: "opcion", etiqueta: "Modo" }, jugador: J } },
    { n: "Curar", d: "Le llena la vida al momento.", c: "effect give {jugador} minecraft:instant_health 1 10", campos: { jugador: J } },
    { n: "Quitar el hambre", d: "Le llena la comida.", c: "effect give {jugador} minecraft:saturation 1 20", campos: { jugador: J } },
    { n: "Dar experiencia", d: "Le suma niveles de experiencia.", c: "xp add {jugador} {niveles} levels", campos: { jugador: J, niveles: N(1, 100, 5, "Niveles") } },
    { n: "Fijar su punto de aparición", d: "Reaparecerá donde está ahora.", c: "spawnpoint {jugador}", campos: { jugador: J } },
    { n: "Quitar efectos", d: "Le quita todas las pociones y efectos.", c: "effect clear {jugador}", campos: { jugador: J } },
    { n: "Vaciar inventario", d: "Borra todo lo que lleva encima.", c: "clear {jugador}", campos: { jugador: J }, peligro: true }] },
  { grupo: "Objetos y efectos", icono: "cubo", lista: [
    { n: "Dar objeto", d: "Le da un objeto al jugador.", c: "give {jugador} minecraft:{objeto} {cantidad}", campos: { jugador: J, objeto: { tipo: "objeto", etiqueta: "Objeto (en inglés, ej. diamond)" }, cantidad: N(1, 64, 1, "Cantidad") } },
    { n: "Dar efecto", d: "Como una poción: velocidad, fuerza, visión nocturna...", c: "effect give {jugador} minecraft:{efecto} {segundos} {nivel}", campos: { jugador: J, efecto: { tipo: "opcion", etiqueta: "Efecto" }, segundos: N(1, 3600, 60, "Segundos"), nivel: N(0, 4, 0, "Fuerza (0 = nivel I)") } }] },
  { grupo: "Mundo", icono: "red", lista: [
    { n: "Dificultad", d: "Qué tan peligrosos son los mobs.", c: "difficulty {dif}", campos: { dif: { tipo: "opcion", etiqueta: "Dificultad" } } },
    { n: "Guardar inventario al morir", d: "Si está activado, nadie pierde sus cosas al morir.", c: "gamerule keepInventory {valor}", alt: "gamerule keep_inventory {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Ciclo de día y noche", d: "Si lo desactivas, la hora se queda fija.", c: "gamerule doDaylightCycle {valor}", alt: "gamerule advance_time {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Ciclo del clima", d: "Si lo desactivas, el clima no cambia solo.", c: "gamerule doWeatherCycle {valor}", alt: "gamerule advance_weather {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Los mobs rompen bloques", d: "Creepers que destruyen, endermans que roban bloques...", c: "gamerule mobGriefing {valor}", alt: "gamerule mob_griefing {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Buscar estructura", d: "Dice dónde está la más cercana a un jugador.", c: "execute as {jugador} at {jugador} run locate structure {estructura}", campos: { jugador: J, estructura: { tipo: "opcion", etiqueta: "Estructura" } } },
    { n: "Guardar el mundo ahora", d: "Guarda en el disco lo último que se construyó.", c: "save-all" },
    { n: "Borrar objetos tirados", d: "Borra los objetos sueltos en el suelo. Ayuda si va lento.", c: "kill @e[type=item]", peligro: true },
    { n: "Tamaño del borde del mundo", d: "Limita hasta dónde se puede caminar (en bloques de lado).", c: "worldborder set {tamano}", campos: { tamano: N(100, 59999968, 20000, "Tamaño") }, peligro: true }] },
  { grupo: "Moderación", icono: "seguridad", lista: [
    { n: "Decir algo en el chat", d: "Sale como [Server] en el chat.", c: "say {texto}", campos: { texto: { tipo: "texto", etiqueta: "Mensaje" } } },
    { n: "Expulsar", d: "Lo saca del servidor (puede volver).", c: "kick {jugador} {razon}", campos: { jugador: J, razon: { tipo: "texto", etiqueta: "Motivo (opcional)", opcional: true } } },
    { n: "Bloquear", d: "Le prohíbe entrar para siempre.", c: "ban {jugador} {razon}", campos: { jugador: J, razon: { tipo: "texto", etiqueta: "Motivo (opcional)", opcional: true } }, peligro: true },
    { n: "Quitar bloqueo", d: "Le permite volver a entrar.", c: "pardon {jugador}", campos: { jugador: J } },
    { n: "Hacer operador", d: "Podrá usar todos los comandos.", c: "op {jugador}", campos: { jugador: J }, peligro: true },
    { n: "Quitar operador", d: "Ya no podrá usar comandos.", c: "deop {jugador}", campos: { jugador: J }, peligro: true }] },
  { grupo: "Información", icono: "info", lista: [
    { n: "Jugando ahora", d: "Lista de quién está jugando.", c: "list" },
    { n: "Semilla del mundo", d: "El código con el que se creó el mundo.", c: "seed" },
    { n: "Ver la lista blanca", d: "Quién tiene permiso de entrar.", c: "whitelist list" },
    { n: "Ver bloqueados", d: "Quién tiene prohibida la entrada.", c: "banlist" },
    { n: "Fluidez del servidor", d: "Qué tan rápido va, en TPS y milisegundos por tick.", c: "tick query" }] },
];
const BASICOS = ["list", "say ", "tp ", "give ", "gamemode ", "time set ", "weather ", "difficulty ", "effect give ", "effect clear ", "xp add ", "kick ", "ban ",
  "pardon ", "whitelist add ", "whitelist remove ", "whitelist list", "op ", "deop ", "gamerule ", "save-all", "seed", "tick query", "kill @e[type=item]",
  "clear ", "spawnpoint ", "setworldspawn", "worldborder set ", "locate structure ", "banlist", "tellraw @a "];

const CONSOLA_MAX = 1000;          // lineas que se guardan a la vista
const CONSOLA_FALLO = /^(unknown|incorrect|invalid|expected|no player was found|that player|an unexpected error)|desconocid|<--\[HERE\]/i;

definir("consola", {
  cada: null,
  crear(r) {
    this.buscar = el("input", { type: "search", placeholder: "Buscar comando...", "aria-label": "Buscar comando" });
    this.buscar.addEventListener("input", () => this.pintarLista());
    this.lista = el("div", { class: "cmds" });
    this.form = el("div", { class: "columna" });
    this.salida = el("div", { class: "salida consola-salida", tabindex: "0", role: "log", "aria-label": "Respuestas de la consola" });
    this.salida.addEventListener("scroll", () => { if (this.estaAbajo()) this.vistas(); }, { passive: true });
    this.nuevasBtn = boton(this.nuevasTxt = el("span"), "abajo", "mini consola-nuevas oculto", () => { this.salida.focus({ preventScroll: true }); this.bajar(); });
    this.libre = el("input", { type: "text", placeholder: "Escribe un comando sin la /", list: "sugerencias", spellcheck: "false", "aria-label": "Comando" });
    this.historial = []; this.pos = 0; this.escrito = new Map();
    this.libre.addEventListener("keydown", ev => {
      if (ev.key === "Enter") this.libreEjecutar();
      else if (ev.key === "ArrowUp" && this.historial.length) { this.pos = Math.max(0, this.pos - 1); this.libre.value = this.historial[this.pos]; ev.preventDefault(); }
      else if (ev.key === "ArrowDown" && this.historial.length) { this.pos = Math.min(this.historial.length, this.pos + 1); this.libre.value = this.historial[this.pos] || ""; ev.preventDefault(); }
    });
    vaciar(r,
      el("datalist", { id: "sugerencias" }, BASICOS.map(b => el("option", { value: b }))),
      el("datalist", { id: "objetos" }, OBJETOS.map(o => el("option", { value: o }))),
      el("div", { class: "consola-dos" }, el("section", { class: "tarjeta consola" },
        h3(0, 0, "Comandos y respuestas", el("span", { class: "acciones" }, el("span", { class: "muted peq" }, "Flechas: comandos anteriores"),
          boton("Limpiar", "basura", "mini gris", () => this.limpiar()))),
        el("div", { class: "consola-marco" }, this.salida, this.nuevasBtn),
        el("div", { class: "consola-entrada" }, el("span", { class: "prompt", "aria-hidden": "true" }, "/"), this.libre, boton("Ejecutar", "enviar", "", () => this.libreEjecutar()))),
      el("div", { class: "asistente" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Comandos rápidos"), this.buscar, this.lista),
        el("section", { class: "tarjeta" }, h3(0, 0, "Asistente"), this.form))));
    this.limpiar();
    this.pintarLista(); this.elegir(COMANDOS[0].lista[0]);
  },
  async cargar() { try { this.nombres = await jugadoresConocidos(); } catch { this.nombres = { online: [], todos: [] }; } if (this.actual) this.elegir(this.actual); },
  pintarLista() {
    const q = this.buscar.value.trim().toLowerCase();
    vaciar(this.lista, COMANDOS.map(g => {
      const items = g.lista.filter(c => !q || (c.n + " " + c.d + " " + c.c).toLowerCase().includes(q));
      if (!items.length) return null;
      return [el("div", { class: "grupo" }, ico(g.icono), g.grupo), items.map(c => {
        const it = el("button", { type: "button", class: "item" + (c === this.actual ? " activo" : ""), "aria-pressed": String(c === this.actual), onclick: () => this.elegir(c) }, el("b", {}, c.n), el("span", {}, c.d));
        c._el = it; return it;
      })];
    }));
  },
  elegir(c) {
    this.actual = c;
    marcarUno(this.lista, c._el);
    const nombres = this.nombres || { online: [], todos: [] };
    const campos = {};
    const cuerpo = Object.entries(c.campos || {}).map(([k, f]) => {
      let inp;
      if (f.tipo === "jugador") {
        inp = el("input", { type: "text", list: "jug-" + k, placeholder: "Elige o escribe un nombre", value: nombres.online[0] || "", spellcheck: "false" });
        const dl = el("datalist", { id: "jug-" + k }, el("option", { value: "@a" }, "Todos los que están jugando"),
          nombres.online.map(n => el("option", { value: n }, "jugando")), nombres.todos.filter(n => !nombres.online.includes(n)).map(n => el("option", { value: n })));
        campos[k] = inp; return el("div", { class: "campo" }, el("label", {}, "Jugador"), inp, dl);
      }
      if (f.tipo === "opcion") inp = el("select", {}, (OPC[k] || []).map(([v, t]) => el("option", { value: v }, t)));
      else if (f.tipo === "numero") inp = el("input", { type: "number", min: f.min, max: f.max, value: f.def });
      else if (f.tipo === "objeto") inp = el("input", { type: "text", list: "objetos", value: "diamond", spellcheck: "false" });
      else inp = el("input", { type: "text", maxlength: "200" });
      campos[k] = inp; return el("div", { class: "campo" }, el("label", {}, f.etiqueta || k), inp);
    });
    // lo que ya se escribio en este comando sigue ahi al volver a la seccion, o a el
    const escrito = this.escrito.get(c) || {};
    for (const [k, i] of Object.entries(campos)) {
      if (k in escrito) i.value = escrito[k];
      for (const ev of ["input", "change"]) i.addEventListener(ev, () => { escrito[k] = i.value; this.escrito.set(c, escrito); });
    }
    const vista = el("div", { class: "vista-cmd" });
    const actualizar = () => { const r = this.armar(c, campos); vista.textContent = r.error ? "Falta completar: " + r.error : "/" + r.cmd; };
    Object.values(campos).forEach(i => { i.addEventListener("input", actualizar); i.addEventListener("change", actualizar); });
    vaciar(this.form, el("div", {}, el("div", { class: "cifra" }, c.n), el("p", { class: "muted" }, c.d)),
      c.peligro ? el("div", { class: "etiqueta-peligro separado" }, ico("alerta"), "Comando delicado: te pedirá confirmación") : null,
      cuerpo.length ? el("div", { class: "fila-campos separado" }, cuerpo) : el("p", { class: "muted separado" }, "Este comando no necesita datos."),
      el("div", { class: "campo" }, el("span", {}, "Se enviará:"), vista),
      pie(boton("Ejecutar", "enviar", c.peligro ? "naranja" : "", () => this.ejecutarAsistente(c, campos))));
    etiquetar(this.form);
    actualizar();
  },
  armar(c, campos) {
    let cmd = c.c;
    for (const [k, f] of Object.entries(c.campos || {})) {
      const v = String(campos[k].value || "").trim();
      const campo = campos[k];
      if (!v && !f.opcional) return { campo, error: f.etiqueta || "Jugador" };
      if (f.tipo === "jugador" && v !== "@a" && !/^\.?[A-Za-z0-9_]{1,16}$/.test(v)) return { campo, error: "nombre de jugador válido" };
      if (f.tipo === "numero" && (isNaN(Number(v)) || Number(v) < f.min || Number(v) > f.max)) return { campo, error: `${f.etiqueta} entre ${f.min} y ${f.max}` };
      if (f.tipo === "objeto" && !/^[a-z0-9_]{2,40}$/.test(v)) return { campo, error: "objeto en inglés (ej. diamond)" };
      if (/[\r\n]/.test(v)) return { campo, error: "texto válido" };
      cmd = cmd.split("{" + k + "}").join(v);
    }
    return { cmd: cmd.replace(/\s+/g, " ").trim(), alt: c.alt ? c.alt.replace("{valor}", (campos.valor || {}).value || "") : null };
  },
  escribir(cmd, resp, mal) {
    const abajo = this.estaAbajo(), hora = new Date().toTimeString().slice(0, 8), dice = String(resp || tr("(sin respuesta)")).trimEnd();
    if (!this.salida.querySelector(".con-linea")) vaciar(this.salida);
    const linea = (texto, clase) => el("div", { class: "con-linea " + clase, "data-no-tr": "" }, el("span", { class: "con-hora" }, hora), el("span", { class: "con-txt" }, texto));
    this.salida.append(linea("/" + cmd, "con-tuya"), ...dice.split("\n").map(t => linea(t, mal || CONSOLA_FALLO.test(t.trim()) ? "con-mal" : "")));
    while (this.salida.childElementCount > CONSOLA_MAX) this.salida.firstElementChild.remove();
    if (abajo) return this.bajar();
    // subio a leer: no se le mueve el texto, solo se le avisa que hay mas abajo
    this.sinVer++;
    this.nuevasTxt.textContent = this.sinVer === 1 ? "1 respuesta nueva" : `${this.sinVer} respuestas nuevas`;
    this.nuevasBtn.classList.remove("oculto");
  },
  estaAbajo() { const s = this.salida; return s.scrollHeight - s.clientHeight - s.scrollTop < 24; },
  bajar() { this.salida.scrollTop = this.salida.scrollHeight; this.vistas(); },
  vistas() { this.sinVer = 0; this.nuevasBtn.classList.add("oculto"); },
  limpiar() { vaciar(this.salida, el("p", { class: "consola-vacia" }, "Aquí sale la respuesta del servidor.")); this.vistas(); },
  async enviar(cmd) {
    try { const r = await api("/api/accion", { tipo: "rcon", comando: cmd }); return { bien: true, dice: r.mensaje || "" }; }
    catch (e) { return { bien: false, dice: textoError(e.message) }; }
  },
  async ejecutarAsistente(c, campos) {
    const r = this.armar(c, campos);
    if (r.error) return errorCampo(r.campo, "Falta completar: " + r.error);
    if (c.peligro && !await confirmar("Ejecutar comando", `Se ejecutará: /${r.cmd}`, true)) return;
    const resp = await this.enviar(r.cmd);
    this.escribir(r.cmd, resp.dice, !resp.bien);
    if (r.alt && /unknown|incorrect|invalid|expected|desconocid/i.test(resp.dice)) { const otra = await this.enviar(r.alt); this.escribir(r.alt, otra.dice, !otra.bien); }
    if (resp.bien) aviso("Comando enviado.");
  },
  async libreEjecutar() {
    const c = this.libre.value.trim().replace(/^\//, ""); if (!c) return;
    if (/^(stop|ban |op |deop|kill @|whitelist off|save-off|clear )/i.test(c) && !await confirmar("Ejecutar comando", `"${c}" puede afectar a los jugadores o al servidor.`, true)) return;
    this.historial.push(c); this.pos = this.historial.length; this.libre.value = "";
    const resp = await this.enviar(c);
    this.escribir(c, resp.dice, !resp.bien);
  }
});
