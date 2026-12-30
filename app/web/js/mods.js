/* Mods o plugins, segun lo que use el servidor */
"use strict";
const ESPERA_ADORNOS_MS = 120;

const CATEGORIAS_MODS = [["", "Populares"], ["optimization", "Rendimiento"], ["utility", "Utilidades"], ["management", "Administración"],
  ["game-mechanics", "Mecánicas"], ["adventure", "Aventura"], ["worldgen", "Generación de mundo"], ["storage", "Almacenamiento"],
  ["technology", "Tecnología"], ["mobs", "Criaturas"]];
const CATEGORIAS_PLUGINS = [["", "Populares"], ["management", "Administración"], ["utility", "Utilidades"], ["economy", "Economía"], ["game-mechanics", "Mecánicas"],
  ["minigame", "Minijuegos"], ["social", "Chat"], ["worldgen", "Generación de mundo"], ["optimization", "Rendimiento"], ["transportation", "Transporte"]];
// lo mismo dicho para cada tipo de servidor: Paper y Purpur usan plugins; Fabric, Quilt, Forge y NeoForge usan mods
const DICE = {
  mods: { clase: "mod", pestana: "Mods", categorias: CATEGORIAS_MODS, buscar: "Buscar mods en Modrinth: chunky, spark, backpacks...",
    ayuda: "Solo salen mods que sirven en tu servidor. Vienen de Modrinth y se revisan antes de instalarlos. Instalar, activar o desactivar un mod reinicia el servidor. Si hay gente jugando, te pregunta cuándo. Si no prende, se deshace solo.",
    ayudaCopias: "Antes de instalar un mod se guarda una copia de todos. Si algo quedó raro, vuelve a una de ellas.", copias: "Copias de la carpeta de mods",
    falta: "Hay mods a los que les falta otro mod", vacio: ["No hay mods", "Busca mods arriba para agregar."], sinCopias: "Antes de instalar un mod se guarda una copia.",
    nada: "No se encontraron mods", instalar: "Instalar mod", activar: "Activar mod", desactivar: "Desactivar mod", borrar: "Borrar mod", volver: "Volver a una copia de mods",
    volverTexto: "Los mods volverán a como estaban en esa copia. Los de ahora se guardan aparte, por si acaso.", volviendo: "Devolviendo los mods a la copia...", actualizar: "Actualizar mods",
    instalara: t => `Se instalará "${t}" y los mods que necesite. Si el servidor no prende, se quita solo.` },
  plugins: { clase: "plugin", pestana: "Plugins", categorias: CATEGORIAS_PLUGINS, buscar: "Buscar plugins en Modrinth: LuckPerms, EssentialsX...",
    ayuda: "Solo salen plugins que sirven en tu servidor. Vienen de Modrinth y se revisan antes de instalarlos. Los jugadores no instalan nada. Instalar, activar o desactivar un plugin reinicia el servidor. Si hay gente jugando, te pregunta cuándo. Si no prende, se deshace solo.",
    ayudaCopias: "Antes de instalar un plugin se guarda una copia de todos. Volver a una de ellas no toca los datos de los plugins.", copias: "Copias de los plugins",
    falta: "Hay plugins a los que les falta otro plugin", vacio: ["No hay plugins", "Busca plugins arriba para agregar."], sinCopias: "Antes de instalar un plugin se guarda una copia.",
    nada: "No se encontraron plugins", instalar: "Instalar plugin", activar: "Activar plugin", desactivar: "Desactivar plugin", borrar: "Borrar plugin", volver: "Volver a una copia de los plugins",
    volverTexto: "Los plugins volverán a como estaban en esa copia. Sus datos no se tocan. Los de ahora se guardan aparte, por si acaso.", volviendo: "Devolviendo los plugins a la copia...", actualizar: "Actualizar plugins",
    instalara: t => `Se instalará "${t}" y los plugins que necesite. Si el servidor no prende, se quita solo.` }
};
const NUEVAS_A_LA_VISTA = 3;          // con mas, la lista se dobla para no tapar los instalados
const miles = n => n >= 1e6 ? num(n / 1e6, 1) + " M" : n >= 1e3 ? num(n / 1e3, 0) + " mil" : String(n);
definir("mods", {
  cada: null,
  crear(r) { this.raiz = r; this.armar(localStorage.getItem("usaExtras") ?? "mods"); },
  nombrar() { const t = $("#tab-mods"); if (t) t.replaceChildren(this.usa ? this.t.pestana : "Mods y plugins"); },
  // la pagina se arma otra vez solo si el servidor es de otro tipo
  armar(usa) {
    const r = this.raiz;
    this.usa = usa; this.t = DICE[usa] || DICE.mods; localStorage.setItem("usaExtras", usa);
    this.iconosClave = this.novedadesClave = null;
    this.nombrar();
    this.estado = el("div"); this.instalados = el("div"); this.copias = el("div");
    this.cuenta = el("span", { class: "muted" });
    this.resultados = el("div", { class: "columna" });
    this.salida = nuevaSalida();
    this.categoria = ""; this.nuevas = el("div");
    if (!usa) return vaciar(r, el("section", { class: "tarjeta" }, vacioBonito("cubo", "Tu servidor es Vanilla", "Es Minecraft tal cual, sin mods ni plugins. Sí puedes ponerle un paquete de texturas.",
      boton("Ver texturas", "pincel", "mini", () => irASub("contenido", "texturas")))));
    this.q = el("input", { type: "search", placeholder: this.t.buscar, "aria-label": this.t.instalar });
    this.q.addEventListener("keydown", e => { if (e.key === "Enter") this.verResultados(); });
    const chips = el("div", { class: "chips" }, this.t.categorias.map(([v, t]) => el("button", { type: "button", class: "chip filtro" + (v === "" ? " activo" : ""), "aria-pressed": String(v === ""),
      onclick: ev => { this.categoria = v; marcarUno(chips, ev.currentTarget); this.verResultados(); } }, t)));
    const ayAgregar = ayuda(this.t.ayuda);
    const ayCopias = ayuda(this.t.ayudaCopias, true);
    this.cajaRes = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Resultados", el("span", { class: "acciones" },
      botonIco("x", "mini gris", "Cerrar resultados", () => this.cajaRes.classList.add("oculto")))), this.resultados);
    vaciar(r,
      el("section", { class: "buscador pide-contenido" },
        el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q),
          boton("Buscar", null, "", () => this.verResultados()), ayAgregar.boton),
        chips, ayAgregar.texto),
      this.cajaRes,
      this.estado, this.nuevas,
      el("div", { class: "seccion-cab" }, el("h2", {}, "Instalados"), this.cuenta, el("span", { class: "espacio" }),
        this.btnLoader = boton("Cargador de mods", "engranaje", "mini gris", () => irA("ajustes/loader")),
        botonIco("reiniciar", "mini gris", "Actualizar", () => programar())),
      this.instalados,
      masDetalles(this.t.copias, ayCopias.texto, this.copias),
      resultado(this.salida));
  },
  verResultados() { this.cajaRes.classList.remove("oculto"); this.buscar(); },
  // icono de Modrinth de cada mod instalado (si no esta en Modrinth se queda el cubo)
  iconoMod(m, respaldo) {
    const caja = el("span", { class: "img-remota", "data-archivo": m.archivo }, respaldo);
    const img = (this.iconos || {})[m.archivo];
    if (img) vaciar(caja, el("img", { src: img, alt: "", draggable: "false" }));
    return caja;
  },
  marcar(marca) {
    marca.classList.toggle("oculto", !(this.sinVerificar && this.sinVerificar.has(marca.dataset.archivo)));
    return marca;
  },
  pedirIconos(archivos) {
    const clave = archivos.slice().sort().join("|");
    if (!archivos.length || clave === this.iconosClave) return;
    this.iconosClave = clave;
    return api("/api/iconos_mods", {}).then(r => {
      this.iconos = { ...(this.iconos || {}), ...(r.iconos || {}) };
      this.sinVerificar = new Set(r.sin_verificar || []);
      for (const marca of this.instalados.querySelectorAll(".sin-verificar")) this.marcar(marca);
      for (const caja of this.instalados.querySelectorAll(".img-remota[data-archivo]")) {
        const src = this.iconos[caja.dataset.archivo];
        if (!src || caja.querySelector("img")) continue;
        const i = el("img", { src, alt: "", draggable: "false", class: "aparece" });
        vaciar(caja, i);
      }
    }).catch(() => { this.iconosClave = null; });
  },
  async cargar() {
    const d = await api("/api/mundos"); this.datos = d;
    if ((d.usa ?? "mods") !== this.usa) this.armar(d.usa ?? "mods");
    if (!this.usa) return;
    this.btnLoader.classList.toggle("oculto", (d.tipo_servidor || "fabric") !== "fabric");
    const faltan = d.mods.filter(m => m.falta.length);
    vaciar(this.estado, faltan.length ? alerta("AVISO", this.t.falta,
      faltan.map(m => `${m.nombre} necesita: ${m.falta.join(", ")}`).join(" · ")) : null);
    const carta = (m, activo) => {
      const sw = interruptor(activo, { "data-foco": "mod " + m.archivo, disabled: !puedo("contenido"), "aria-label": (activo ? "Desactivar " : "Activar ") + m.nombre, title: activo ? "Activo" : "Desactivado" });
      sw.addEventListener("change", () => { sw.checked = activo; this.estadoMod(m, activo ? "desactivar" : "activar"); });
      const tam = m.kb >= 1024 ? num(m.kb / 1024, 1) + " MB" : m.kb + " KB";
      return el("div", { class: "carta carta-mod" + (activo ? "" : " apagado") },
        el("div", { class: "carta-cab" }, this.iconoMod(m, orbe("cubo", activo ? ((m.falta || []).length ? "naranja" : "") : "gris", true)),
          el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, m.nombre), el("span", { class: "muted peq" }, `${m.version || "—"} · ${tam}`)),
          el("span", { class: "espacio" }), sw),
        m.descripcion ? crudo(m.descripcion, "muted peq recorte") : null,
        activo && (m.lo_usan || []).length ? el("span", { class: "muted peq" }, "Lo necesitan: " + (m.lo_usan || []).join(", ")) : null,
        this.marcar(el("div", { class: "sin-verificar muted peq", "data-archivo": m.archivo }, ico("info"), "Sin verificar: no está en Modrinth")),
        (m.falta || []).length ? el("div", { class: "etiqueta-peligro peq" }, ico("alerta"), "Le falta: " + (m.falta || []).join(", ")) : null,
        m.entorno === "client" ? el("div", { class: "etiqueta-peligro peq" }, ico("alerta"), "No sirve en servidores, solo en el juego") : null,
        activo ? null : el("div", { class: "carta-acciones" }, el("span", { class: "muted peq" }, "Desactivado"), el("span", { class: "espacio" }),
          botonIco("basura", "mini rojo solo-dueno", `Borrar ${m.nombre}`, () => this.borrar(m))));
    };
    // cambios que esperan reinicio: se ven ya en la lista
    const pendEstado = Object.fromEntries(Pendientes.de("mod_estado").map(p => [p.datos.archivo, p]));
    const marcar = (nodo, m) => { const p = pendEstado[m.archivo]; if (p) nodo.append(el("div", { class: "pendiente-nota peq" }, ico("reloj"),
      (p.datos.accion === "activar" ? "Se activará. " : "Se desactivará. ") + Pendientes.textoCuando(p))); return nodo; };
    const pendInst = Pendientes.de("mod_instalar").map(p => {
      if (!this.metaSlug) { try { this.metaSlug = JSON.parse(localStorage.getItem("modsMeta") || "{}"); } catch { this.metaSlug = {}; } }
      const meta = this.metaSlug[p.datos.slug] || {};
      return el("div", { class: "carta carta-mod pendiente" },
        el("div", { class: "carta-cab" }, imagenRemota(meta.icono, orbe("cubo", "", true)),
          el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, meta.titulo || p.desc.replace(/^Instalar el (mod|plugin) /, "")),
            el("span", { class: "muted peq" }, meta.autor ? `por ${meta.autor}` : p.datos.slug)),
          el("span", { class: "espacio" }), el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente")),
        el("div", { class: "pendiente-nota peq" }, ico("reloj"), "Se instalará. " + Pendientes.textoCuando(p)));
    });
    this.cuenta.textContent = `${d.mods.length} activos` + (d.desactivados.length ? ` · ${d.desactivados.length} desactivados` : "") + (pendInst.length ? ` · ${pendInst.length} por instalar` : "");
    vaciar(this.instalados, cartas([...pendInst, ...d.mods.map(m => marcar(carta(m, true), m)), ...d.desactivados.map(m => marcar(carta(m, false), m))],
      ["cubo", ...this.t.vacio], "c-mod"));
    const iconos = this.pedirIconos([...d.mods, ...d.desactivados].map(m => m.archivo));
    const novedades = this.buscarNovedades(d.mods.map(m => m.archivo));
    vaciar(this.copias, cartas(d.respaldos_mods.map(c => {
      const f = c.match(/(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/);
      return el("div", { class: "fila-item" }, orbe("carpeta", "gris"),
        el("div", { class: "fila-item-txt" }, el("b", {}, f ? `${f[3]}/${f[2]}/${f[1]} ${f[4]}:${f[5]}` : c)),
        boton("Volver a esta copia", "historial", "mini gris solo-dueno", () => this.restaurar(c)));
    }), ["carpeta", "Todavía no hay copias", this.t.sinCopias], "lista-filas"));
    await Promise.race([Promise.all([iconos, novedades]), espera(ESPERA_ADORNOS_MS)]);          // vienen de internet: la lista no los espera mucho
  },
  // versiones nuevas: se pregunta una vez por cada lista de archivos, no en cada recarga
  buscarNovedades(archivos) {
    const clave = archivos.slice().sort().join("|");
    if (clave === this.novedadesClave || !puedo("contenido")) return;
    this.novedadesClave = clave;
    if (!archivos.length) return vaciar(this.nuevas);
    return api("/api/mods/novedades", {}).then(r => this.verNovedades(r.novedades || [])).catch(() => { this.novedadesClave = null; });
  },
  verNovedades(lista) {
    const una = n => el("div", { class: "fila-item" }, el("div", { class: "fila-item-txt" }, el("b", { "data-no-tr": "" }, n.nombre), el("span", { class: "muted peq", "data-no-tr": "" }, `${n.de || "?"} → ${n.a}`)),
      boton("Actualizar", "descarga", "mini gris", () => this.actualizar([n])));
    vaciar(this.nuevas, lista.length ? el("section", { class: "tarjeta" },
      h3(0, 0, lista.length === 1 ? "Hay 1 actualización" : `Hay ${lista.length} actualizaciones`, el("span", { class: "acciones" }, lista.length > 1 ? boton("Actualizar todo", "descarga", "mini", () => this.actualizar(lista)) : null)),
      lista.length > NUEVAS_A_LA_VISTA ? masDetalles("Ver cuáles", el("div", { class: "lista-filas" }, lista.map(una))) : el("div", { class: "lista-filas" }, lista.map(una))) : null);
  },
  async actualizar(lista) {
    const texto = lista.length === 1 ? `"${lista[0].nombre}" pasará de ${lista[0].de || "?"} a ${lista[0].a}. Si el servidor no prende, vuelve solo a la de antes.`
      : `Se actualizarán ${lista.length}. Si el servidor no prende, vuelven solos a los de antes.`;
    if (await cambioConReinicio(this, this.t.actualizar, texto, "Actualizando...", { tipo: "mods_actualizar", archivos: lista.map(n => n.archivo), clase: this.t.clase })) {
      this.novedadesClave = null; await this.cargar().catch(() => {});
    }
  },
  async buscar() {
    vaciar(this.resultados, el("p", { class: "muted" }, "Buscando..."));
    const turno = this.turnoBuscar = (this.turnoBuscar || 0) + 1;
    let r;
    try { r = await api("/api/mods/buscar", { q: this.q.value.trim().slice(0, 60), categoria: this.categoria }); }
    catch (e) { return turno === this.turnoBuscar && vaciar(this.resultados, noCargo("No se pudo buscar", e.message, () => this.buscar())); }
    if (turno !== this.turnoBuscar) return;          // ya se busco otra cosa
    this.metaSlug = this.metaSlug || (() => { try { return JSON.parse(localStorage.getItem("modsMeta") || "{}"); } catch { return {}; } })();
    for (const m of r.resultados) this.metaSlug[m.slug] = { titulo: m.titulo, icono: m.icono, autor: m.autor };
    const claves = Object.keys(this.metaSlug); for (const k of claves.slice(0, Math.max(0, claves.length - 200))) delete this.metaSlug[k];
    localStorage.setItem("modsMeta", JSON.stringify(this.metaSlug));
    const pend = new Set(Pendientes.de("mod_instalar").map(p => p.datos.slug));
    vaciar(this.resultados, cartas(r.resultados.map(m => el("div", { class: "carta carta-tienda" + (m.instalado ? " instalado" : "") },
      el("div", { class: "carta-cab" }, imagenRemota(m.icono, orbe("cubo", "verde", true)), el("div", { class: "columna apretada" },
        el("b", { class: "carta-titulo", "data-no-tr": "" }, m.titulo), el("span", { class: "muted peq" }, `por ${m.autor || "?"}`))),
      crudo(m.descripcion, "peq recorte"),
      el("div", { class: "grupo-chips" }, chip(miles(m.descargas), "descarga")),
      this.pideJuego(m) ? el("div", { class: "etiqueta-peligro peq" }, ico("alerta"), "Los jugadores también lo tienen que instalar. Los de Bedrock no podrán entrar.") : null,
      el("div", { class: "carta-acciones" }, m.instalado ? el("span", { class: "pill ok" }, ico("check"), "Instalado")
        : pend.has(m.slug) ? el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente") : boton("Instalar", "descarga", "mini", () => this.instalar(m))))),
      ["buscar", this.t.nada, "Prueba con otra palabra (en inglés funciona mejor)."], "c-tienda"));
  },
  // un plugin nunca hay que ponerlo en el juego, aunque Modrinth diga que tambien es un mod
  pideJuego(m) { return this.usa === "mods" && m.cliente === "required"; },
  async instalar(m) {
    const extra = this.pideJuego(m) ? " Ojo: los jugadores también lo tienen que instalar, y los de Bedrock no podrán entrar." : "";
    if (await cambioConReinicio(this, this.t.instalar, this.t.instalara(m.titulo) + extra,
      `Instalando "${m.titulo}"...`, { tipo: "mod_instalar", slug: m.slug, titulo: m.titulo, clase: this.t.clase })) {
      await this.cargar().catch(() => {});
      if (!this.cajaRes.classList.contains("oculto")) this.buscar();
    }
  },
  async estadoMod(m, acc) {
    let texto = acc === "activar" ? `Se activará "${m.nombre}".` : `Se desactivará "${m.nombre}" (queda guardado).`;
    if (acc === "desactivar" && this.usa === "mods") texto += " Si agrega bloques u objetos, desaparecen del mundo.";
    if (acc === "desactivar" && m.lo_usan.length) texto += ` Ojo: lo necesitan ${m.lo_usan.join(", ")}. Si el servidor no prende sin él, se vuelve a activar solo.`;
    await cambioConReinicio(this, acc === "activar" ? this.t.activar : this.t.desactivar, texto,
      `${acc === "activar" ? "Activando" : "Desactivando"} "${m.nombre}"...`, { tipo: "mod_estado", archivo: m.archivo, accion: acc, clase: this.t.clase }, acc === "desactivar" && this.usa === "mods")
      && this.cargar().catch(() => {});
  },
  async borrar(m) {
    if (!await confirmar(this.t.borrar, `¿Borrar para siempre "${m.nombre}"? Si lo necesitas después, lo puedes volver a instalar.`, true)) return;
    await operacionLarga(this, `Borrando "${m.nombre}"...`, { tipo: "mod_borrar", archivo: m.archivo });
  },
  async restaurar(c) {
    await cambioConReinicio(this, this.t.volver, this.t.volverTexto,
      this.t.volviendo, { tipo: "mods_restaurar", carpeta: c, clase: this.t.clase }, true);
  }
});
