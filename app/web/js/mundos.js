/* Mundos */
"use strict";

const fechaCorta = s => s ? new Date(s * 1000).toLocaleString(IDIOMAS.local, { dateStyle: "medium", timeStyle: "short" }) : "—";
const TIPOS_MUNDO = [["normal", "Normal", "El mundo de siempre."], ["plano", "Plano", "Todo plano, ideal para construir."],
  ["grandes", "Biomas grandes", "Como el normal, pero cada bioma es mucho mas grande."],
  ["amplificado", "Amplificado", "Montanas gigantes. MUY pesado para la PC del servidor."]];
const NOMBRE_MUNDO_RE = /^[A-Za-z0-9_-]{1,40}$/;
const SI_NO = [["true", "Si"], ["false", "No"]];
const AJUSTES_INFO = [
  ["motd", "Mensaje en la lista", "texto"],
  ["difficulty", "Dificultad", [["peaceful", "Pacifico"], ["easy", "Facil"], ["normal", "Normal"], ["hard", "Dificil"]]],
  ["gamemode", "Modo de juego (nuevos)", [["survival", "Supervivencia"], ["creative", "Creativo"], ["adventure", "Aventura"], ["spectator", "Espectador"]]],
  ["force-gamemode", "Forzar ese modo al entrar", SI_NO],
  ["pvp", "PVP (pelear entre jugadores)", SI_NO],
  ["hardcore", "Hardcore (una sola vida)", SI_NO],
  ["allow-flight", "Permitir volar", SI_NO],
  ["allow-nether", "Permitir el Nether", SI_NO],
  ["spawn-monsters", "Aparecen monstruos", SI_NO], ["spawn-animals", "Aparecen animales", SI_NO], ["spawn-npcs", "Aparecen aldeanos", SI_NO],
  ["enable-command-block", "Bloques de comandos", SI_NO],
  ["max-players", "Maximo de jugadores", [1, 100], "jugadores"],
  ["spawn-protection", "Proteccion del spawn (0 = no)", [0, 64], "bloques"],
  ["view-distance", "Distancia de vision", [3, 16], "chunks"],
  ["simulation-distance", "Distancia de simulacion", [3, 16], "chunks"],
  ["player-idle-timeout", "Expulsar inactivos (0 = nunca)", [0, 240], "min"]];
const REGLAS_INFO = { keep_inventory: "Conservar el inventario al morir", mob_griefing: "Creepers y mobs rompen bloques",
  advance_time: "Ciclo de dia y noche", advance_weather: "Cambios de clima", spawn_mobs: "Aparecen mobs", pvp: "PVP (pelear entre jugadores)",
  fire_damage: "Dano por fuego", fall_damage: "Dano por caida", immediate_respawn: "Reaparecer sin pantalla de muerte",
  players_sleeping_percentage: "% de jugadores que deben dormir para pasar la noche" };
const sino = v => v === true || v === "true" || v === "1" ? "Si" : v === false || v === "false" || v === "0" ? "No" : v;

definir("mundos", {
  cada: null,
  crear(r) {
    this.estado = el("div"); this.resumen = el("div", { class: "resumen-linea" }); this.tabla = el("div");
    this.salida = nuevaSalida();
    const ay = ayuda("Solo se juega un mundo a la vez. Los demas quedan guardados y puedes volver a ellos cuando quieras. Cada mundo tiene su propia lista blanca, inventarios y casas; los administradores y los mods son los mismos en todos.");
    this.reglas = el("div", { class: "ajustes-rejilla" }, el("p", { class: "muted" }, "Cargando..."));
    vaciar(r, barraPag(this.resumen, el("span", { class: "espacio" }), ay.boton,
        botonIco("reiniciar", "gris", "Actualizar", () => this.cargar().catch(e => aviso(e.message, "mal"))),
        boton("Crear mundo", "mas", "", () => this.nuevo())),
      ay.texto, this.estado, this.tabla,
      el("section", { class: "tarjeta" }, h3(0, 0, "Reglas del mundo activo", el("span", { class: "muted peq" }, "Se aplican al instante"),
          el("span", { class: "acciones" }, boton("Ajustes del servidor", "engranaje", "mini gris", () => irA("ajustes/mundo")),
            botonIco("reiniciar", "mini gris", "Volver a leer las reglas", () => this.cargarReglas()))),
        this.reglas),
      resultado(this.salida));
  },
  async cargarReglas() {
    vaciar(this.reglas, el("p", { class: "muted" }, "Cargando..."));
    let r; try { r = await api("/api/reglas", {}); } catch (e) { return vaciar(this.reglas, alerta("AVISO", "No se pudieron leer las reglas", e.message)); }
    const filas = Object.entries(REGLAS_INFO).filter(([k]) => r.reglas[k]).map(([k, t]) => {
      const g = r.reglas[k];
      if (g.tipo === "bool") {
        const chk = interruptor(g.valor === "true");
        chk.addEventListener("change", async () => {
          const res = await hacer({ tipo: "regla", nombre: g.nombre, valor: chk.checked ? "true" : "false" }, `${t}: ${chk.checked ? "Si" : "No"}`);
          if (!res.ok) chk.checked = !chk.checked;
        });
        return control(t, chk);
      }
      const inp = el("input", { type: "number", min: 0, max: 100, value: g.valor, class: "corto", "aria-label": t });
      return control(t, [inp, botonIco("check", "mini gris", "Aplicar", () => hacer({ tipo: "regla", nombre: g.nombre, valor: String(Math.max(0, Math.min(100, parseInt(inp.value) || 0))) }, "Regla cambiada."))], "div");
    });
    vaciar(this.reglas, filas.length ? filas : el("p", { class: "muted" }, "El servidor no respondio con las reglas (¿esta apagado?)."));
  },
  async detalles(m) {
    let d; try { d = await api("/api/mundos/detalle", { nombre: m.nombre }); } catch (e) { return aviso(e.message, "mal"); }
    const tabla = (pares) => el("div", {}, pares.filter(p => p[1] !== undefined && p[1] !== null && p[1] !== "").map(([k, v]) => fila(k, String(v))));
    const reglas = Object.entries(d.reglas || {});
    await modal([orbe("red", "verde"), `Mundo "${m.nombre}"`], el("div", { class: "columna detalle-mundo" },
      d.error ? alerta("AVISO", d.error) : null,
      el("div", { class: "detalle-grid" }, tabla([["Version de Minecraft", d.version + (d.version_snapshot ? " (snapshot)" : "")], ["Version de datos", d.version_datos],
        ["Semilla", d.semilla], ["Tipo de mundo", d.tipo], ["Modo de juego", d.modo], ["Dificultad", d.dificultad + (d.dificultad_bloqueada ? " (bloqueada)" : "")],
        ["Hardcore", sino(d.hardcore)], ["Trucos (comandos)", sino(d.trucos)], ["Estructuras (aldeas, templos)", sino(d.estructuras)],
        ["Punto de aparicion (spawn)", d.spawn], ["Dia del juego", d.dia], ["Clima", d.tormenta ? "tormenta" : d.lluvia ? "lluvia" : "despejado"],
        ["Nether / End explorados", `${sino(d.dimensiones?.nether)} / ${sino(d.dimensiones?.end)}`],
        ["Jugadores que han entrado", d.jugadores_guardados], ["Tamano", mbTxt(d.mb)], ["Ultima vez jugado", fechaCorta(d.ultima_vez)],
        ["Cargado con", (d.mods_detectados || []).join(", ")], ["Nombre interno", d.nombre_interno]])),
      reglas.length ? [el("h3", {}, orbe("cubo", "aqua"), `Reglas guardadas (${reglas.length})`),
        el("div", { class: "lista reglas-lista" }, reglas.map(([k, v]) => fila(k, sino(v))))] : null),
      [{ texto: "Cerrar", valor: true }]);
  },
  async listaBlanca(m) {
    let d; try { d = await api("/api/mundos/lista", { nombre: m.nombre }); } catch (e) { return aviso(e.message, "mal"); }
    const elegidos = new Set(d.jugadores.map(j => j.toLowerCase()));
    const todos = [...new Map([...d.conocidos, ...d.jugadores].map(n => [n.toLowerCase(), n])).values()].sort((a, b) => a.localeCompare(b));
    const caja = el("div", { class: "casillas-lista" });
    const fila = n => { const c = el("input", { type: "checkbox", checked: elegidos.has(n.toLowerCase()), value: n }); return el("label", { class: "item" }, c, n); };
    vaciar(caja, todos.map(fila));
    const nuevo = el("input", { type: "text", placeholder: "Nombre exacto del jugador", maxlength: 17 });
    const agregar = () => { const n = nuevo.value.trim(); if (!/^\.?[A-Za-z0-9_]{1,16}$/.test(n)) return aviso("Nombre no valido.", "mal");
      if (![...caja.querySelectorAll("input")].some(i => i.value.toLowerCase() === n.toLowerCase())) caja.append(fila(n));
      caja.querySelectorAll("input").forEach(i => { if (i.value.toLowerCase() === n.toLowerCase()) i.checked = true; }); nuevo.value = ""; };
    nuevo.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); agregar(); } });
    const ok = await modal([orbe("lista", ""), `Lista blanca de "${m.nombre}"`], el("div", { class: "columna" },
      el("p", { class: "muted peq" }, m.activo ? "Es el mundo activo: los cambios se aplican al instante." :
        (d.propia ? "Se usara cuando cambies a este mundo." : "Este mundo todavia no tiene lista propia: si la guardas aqui, se usara al cambiar a el (si no, usara la lista actual).")),
      el("p", { class: "muted peq" }, "Los administradores pueden entrar aunque no esten en la lista."),
      caja, el("div", { class: "grupo-btn" }, nuevo, boton("Agregar", "mas", "mini", agregar)),
      m.activo ? null : el("p", { class: "muted peq" }, "Solo se pueden agregar jugadores que ya hayan entrado alguna vez al servidor; a los nuevos agregalos cuando este mundo este activo.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar lista", clase: "verde", icono: "guardar", valor: true }]);
    if (!ok) return;
    const jugadores = [...caja.querySelectorAll("input:checked")].map(i => i.value);
    const r = await hacer({ tipo: "lista_mundo", nombre: m.nombre, jugadores });
    if (r.mensaje) this.salida.textContent = r.mensaje;
  },
  async renombrar(m) {
    const nuevo = await pedir("Cambiar nombre del mundo", "Nombre nuevo", m.nombre,
      m.activo ? "Es el mundo que se esta jugando: hay que reiniciar el servidor (te preguntare cuando)." : "El servidor sigue funcionando normal.");
    if (nuevo === null || nuevo === m.nombre) return;
    if (!NOMBRE_MUNDO_RE.test(nuevo)) return aviso("Nombre no valido: usa letras, numeros, - o _ (sin espacios ni acentos).", "mal");
    const datos = { tipo: "mundo_renombrar", nombre: m.nombre, nuevo };
    if (m.activo) await cambioConReinicio(this, "Cambiar nombre del mundo", `"${m.nombre}" pasara a llamarse "${nuevo}".`, `Cambiando el nombre de "${m.nombre}"...`, datos);
    else await operacionLarga(this, `Cambiando el nombre de "${m.nombre}"...`, datos);
  },
  async cargar() {
    const d = await api("/api/mundos"); this.datos = d;
    if (!this.reglasCargadas) { this.reglasCargadas = true; this.cargarReglas(); }
    const libreGB = d.disco_libre_mb / 1024;
    vaciar(this.resumen, el("span", { class: "muted" }, "Jugando: "), el("b", {}, d.mundo_activo),
      el("span", { class: "muted" }, ` · ${d.mundos.length} mundos guardados · `),
      el("span", { class: libreGB < 3 ? "txt-peligro" : "muted" }, `${mbTxt(d.disco_libre_mb)} libres en disco`));
    const orden = d.mundos.slice().sort((a, b) => (b.activo - a.activo) || (a.copia - b.copia) || String(b.jugado || "").localeCompare(String(a.jugado || "")));
    vaciar(this.tabla, cartas(orden.map(m => el("div", { class: "carta carta-mundo" + (m.activo ? " activa" : "") + (m.copia ? " copia" : "") },
      el("div", { class: "carta-cab" }, orbe(m.copia ? "historial" : "red", m.activo ? "" : "gris", true),
        el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, m.nombre),
          el("span", { class: "muted peq" }, `${m.version || "?"} · ${m.tipo || "?"} · ${mbTxt(m.mb)}`)),
        el("span", { class: "espacio" }),
        m.activo ? el("span", { class: "pill ok" }, "Jugando") : m.copia ? el("span", { class: "pill gris" }, "Copia") : null),
      el("span", { class: "muted peq" }, m.copia ? "Se guardo sola al restaurar un respaldo." : "Jugado: " + fechaCorta(m.jugado)),
      el("div", { class: "carta-acciones" },
        m.activo ? null : boton("Jugar", "play", "mini", () => this.cambiar(m)),
        el("span", { class: "espacio" }),
        botonIco("info", "mini gris", "Ver todos los datos del mundo", () => this.detalles(m)),
        botonIco("lista", "mini gris", "Lista blanca de este mundo", () => this.listaBlanca(m)),
        botonIco("lapiz", "mini gris", "Cambiar nombre", () => this.renombrar(m)),
        botonIco("copiar", "mini gris", "Hacer una copia", () => this.duplicar(m)),
        m.activo ? null : botonIco("basura", "mini rojo", "Borrar mundo", () => this.borrar(m))))),
      ["red", "No se encontro ningun mundo", "Crea uno nuevo con el boton de arriba."], "c-mundo"));
  },
  async nuevo() {
    const nombre = el("input", { type: "text", placeholder: "ej: survival2", maxlength: 40 });
    const semilla = el("input", { type: "text", placeholder: "vacio = al azar", maxlength: 40 });
    let tipo = "normal";
    const lista = el("select", {}, el("option", { value: "copiar" }, "Copiar la lista blanca actual"), el("option", { value: "vacia" }, "Empezar vacia (solo entran los administradores)"));
    const ops = el("div", { class: "opciones" }, TIPOS_MUNDO.map(([v, t, desc]) => el("button", { class: "opcion" + (v === "normal" ? " activo" : ""), type: "button",
      onclick: ev => { tipo = v; ops.querySelectorAll(".opcion").forEach(o => o.classList.toggle("activo", o === ev.currentTarget)); } },
      orbe(v === "amplificado" ? "alerta" : "red", v === "amplificado" ? "naranja" : "verde"), el("div", {}, el("b", {}, t), el("span", {}, desc)))));
    const ok = await modal([orbe("red", "verde"), "Crear mundo nuevo"], el("div", { class: "columna" },
      el("div", { class: "campo" }, el("label", {}, "Nombre del mundo (letras, numeros, - o _ ; sin espacios)"), nombre),
      el("div", { class: "campo" }, el("label", {}, "Tipo de mundo"), ops),
      el("div", { class: "campo" }, el("label", {}, "Semilla (opcional)"), semilla),
      el("div", { class: "campo" }, el("label", {}, "Lista blanca del mundo nuevo"), lista),
      el("p", { class: "muted peq" }, "Se pasa a jugar el mundo nuevo. El mundo actual NO se borra: queda guardado en la lista, con su propia lista blanca.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Siguiente", clase: "verde", icono: "flecha", valor: true }]);
    if (!ok) return;
    const n = nombre.value.trim(), s = semilla.value.trim();
    if (!NOMBRE_MUNDO_RE.test(n)) return aviso("Nombre no valido: usa letras, numeros, - o _ (sin espacios ni acentos).", "mal");
    if (this.datos && this.datos.mundos.some(m => m.nombre.toLowerCase() === n.toLowerCase())) return aviso(`Ya existe un mundo llamado "${n}".`, "mal");
    if (!/^-?[A-Za-z0-9_ ]{0,40}$/.test(s)) return aviso("La semilla solo puede tener letras, numeros, espacios o _.", "mal");
    await cambioConReinicio(this, "Crear mundo nuevo", `Se creara el mundo "${n}" (${tipo}) y se pasara a jugar en el. Generarlo tarda de 1 a 3 minutos.`,
      `Creando el mundo "${n}"...`, { tipo: "mundo_crear", nombre: n, tipo_mundo: tipo, semilla: s, lista: lista.value });
  },
  async cambiar(m) {
    await cambioConReinicio(this, "Cambiar de mundo", `Se pasara a jugar "${m.nombre}", con su propia lista blanca. El mundo actual queda guardado.`,
      `Cambiando al mundo "${m.nombre}"...`, { tipo: "mundo_cambiar", nombre: m.nombre });
  },
  async duplicar(m) {
    const destino = await pedir("Hacer copia del mundo", "Nombre de la copia", m.nombre + "-copia",
      "Sirve para probar cosas sin arriesgar el mundo original. El servidor sigue funcionando mientras se copia.");
    if (destino === null) return;
    if (!NOMBRE_MUNDO_RE.test(destino)) return aviso("Nombre no valido: usa letras, numeros, - o _ (sin espacios ni acentos).", "mal");
    await operacionLarga(this, `Copiando "${m.nombre}" (${mbTxt(m.mb)})...`, { tipo: "mundo_duplicar", origen: m.nombre, destino });
  },
  async borrar(m) {
    const inp = el("input", { type: "text", placeholder: m.nombre });
    const ok = await modal([orbe("alerta", "rojo"), "Borrar mundo"], el("div", {},
      el("p", {}, `Se borrara para siempre el mundo "${m.nombre}" (${mbTxt(m.mb)}) con todo lo construido en el.`),
      el("p", { class: "muted peq" }, "Si fue jugado en los ultimos 7 dias, todavia esta dentro de los respaldos diarios."),
      el("div", { class: "campo separado" }, el("label", {}, `Escribe ${m.nombre} para confirmar`), inp)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Borrar para siempre", clase: "rojo", icono: "basura", valor: () => inp.value.trim() === m.nombre }]);
    if (!ok) return;
    await operacionLarga(this, `Borrando "${m.nombre}"...`, { tipo: "mundo_borrar", nombre: m.nombre });
  }
});
