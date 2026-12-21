/* Mods */
"use strict";

const CATEGORIAS_MODS = [["", "Populares"], ["optimization", "Rendimiento"], ["utility", "Utilidades"], ["management", "Administración"],
  ["game-mechanics", "Mecánicas"], ["adventure", "Aventura"], ["worldgen", "Generación de mundo"], ["storage", "Almacenamiento"],
  ["technology", "Tecnología"], ["mobs", "Criaturas"]];
const miles = n => n >= 1e6 ? num(n / 1e6, 1) + " M" : n >= 1e3 ? num(n / 1e3, 0) + " mil" : String(n);
definir("mods", {
  cada: null,
  crear(r) {
    this.estado = el("div"); this.instalados = el("div"); this.copias = el("div");
    this.cuenta = el("span", { class: "muted" });
    this.resultados = el("div", { class: "columna" });
    this.salida = nuevaSalida();
    this.categoria = "";
    this.q = el("input", { type: "search", placeholder: "Buscar mods en Modrinth: chunky, spark, backpacks...", "aria-label": "Buscar mods en Modrinth" });
    this.q.addEventListener("keydown", e => { if (e.key === "Enter") this.verResultados(); });
    const chips = el("div", { class: "chips" }, CATEGORIAS_MODS.map(([v, t]) => el("button", { type: "button", class: "chip filtro" + (v === "" ? " activo" : ""),
      onclick: ev => { this.categoria = v; chips.querySelectorAll(".chip").forEach(c => c.classList.toggle("activo", c === ev.currentTarget)); this.verResultados(); } }, t)));
    const ayAgregar = ayuda("Solo salen mods para Fabric y la versión de tu servidor. Vienen de Modrinth y se revisan antes de instalarlos. Instalar, activar o desactivar un mod reinicia el servidor: tú eliges cuándo. Si no prende, se deshace solo.");
    const ayCopias = ayuda("Antes de instalar un mod se guarda una copia de todos. Si algo quedó raro, vuelve a una de ellas.", true);
    this.cajaRes = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Resultados", el("span", { class: "acciones" },
      botonIco("x", "mini gris", "Cerrar resultados", () => this.cajaRes.classList.add("oculto")))), this.resultados);
    vaciar(r,
      el("section", { class: "buscador" },
        el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q),
          boton("Buscar", null, "", () => this.verResultados()), ayAgregar.boton),
        chips, ayAgregar.texto),
      this.cajaRes,
      this.estado,
      el("div", { class: "seccion-cab" }, el("h2", {}, "Instalados"), this.cuenta, el("span", { class: "espacio" }),
        boton("Fabric Loader", "engranaje", "mini gris", () => irA("ajustes/loader")),
        botonIco("reiniciar", "mini gris", "Actualizar", () => this.cargar().catch(e => aviso(e.message, "mal")))),
      this.instalados,
      masDetalles("Copias de la carpeta de mods", ayCopias.texto, this.copias),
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
    api("/api/iconos_mods", {}).then(r => {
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
    const faltan = d.mods.filter(m => m.falta.length);
    vaciar(this.estado, faltan.length ? alerta("AVISO", "Hay mods a los que les falta otro mod",
      faltan.map(m => `${m.nombre} necesita: ${m.falta.join(", ")}`).join(" · ")) : null);
    const carta = (m, activo) => {
      const sw = interruptor(activo, { "aria-label": (activo ? "Desactivar " : "Activar ") + m.nombre, title: activo ? "Activo" : "Desactivado" });
      sw.addEventListener("change", () => { sw.checked = activo; this.estadoMod(m, activo ? "desactivar" : "activar"); });
      const tam = m.kb >= 1024 ? num(m.kb / 1024, 1) + " MB" : m.kb + " KB";
      return el("div", { class: "carta carta-mod" + (activo ? "" : " apagado") },
        el("div", { class: "carta-cab" }, this.iconoMod(m, orbe("cubo", activo ? ((m.falta || []).length ? "naranja" : "") : "gris", true)),
          el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, m.nombre), el("span", { class: "muted peq" }, `${m.version || "—"} · ${tam}`)),
          el("span", { class: "espacio" }), sw),
        m.descripcion ? el("span", { class: "muted peq recorte" }, m.descripcion) : null,
        activo && (m.lo_usan || []).length ? el("span", { class: "muted peq" }, "Lo necesitan: " + (m.lo_usan || []).join(", ")) : null,
        this.marcar(el("div", { class: "sin-verificar muted peq", "data-archivo": m.archivo,
          title: "No está en Modrinth, así que BlockHost no puede comprobar de dónde salió." }, ico("info"), "Sin verificar")),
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
          el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo" }, meta.titulo || p.desc.replace(/^Instalar el mod /, "")),
            el("span", { class: "muted peq" }, meta.autor ? `por ${meta.autor}` : p.datos.slug)),
          el("span", { class: "espacio" }), el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente")),
        el("div", { class: "pendiente-nota peq" }, ico("reloj"), "Se instalará. " + Pendientes.textoCuando(p)));
    });
    this.cuenta.textContent = `${d.mods.length} activos` + (d.desactivados.length ? ` · ${d.desactivados.length} desactivados` : "") + (pendInst.length ? ` · ${pendInst.length} por instalar` : "");
    vaciar(this.instalados, cartas([...pendInst, ...d.mods.map(m => marcar(carta(m, true), m)), ...d.desactivados.map(m => marcar(carta(m, false), m))],
      ["cubo", "No hay mods", "Busca mods arriba para agregar."], "c-mod"));
    this.pedirIconos([...d.mods, ...d.desactivados].map(m => m.archivo));
    vaciar(this.copias, cartas(d.respaldos_mods.map(c => {
      const f = c.match(/(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/);
      return el("div", { class: "fila-item" }, orbe("carpeta", "gris"),
        el("div", { class: "fila-item-txt" }, el("b", {}, f ? `${f[3]}/${f[2]}/${f[1]} ${f[4]}:${f[5]}` : c)),
        boton("Volver a esta copia", "historial", "mini gris", () => this.restaurar(c)));
    }), ["carpeta", "Todavía no hay copias", "Antes de instalar un mod se guarda una copia."], "lista-filas"));
  },
  async buscar() {
    vaciar(this.resultados, el("p", { class: "muted" }, "Buscando..."));
    let r;
    try { r = await api("/api/mods/buscar", { q: this.q.value.trim().slice(0, 60), categoria: this.categoria }); }
    catch (e) { return vaciar(this.resultados, alerta("AVISO", "No se pudo buscar", e.message)); }
    this.metaSlug = this.metaSlug || (() => { try { return JSON.parse(localStorage.getItem("modsMeta") || "{}"); } catch { return {}; } })();
    for (const m of r.resultados) this.metaSlug[m.slug] = { titulo: m.titulo, icono: m.icono, autor: m.autor };
    const claves = Object.keys(this.metaSlug); for (const k of claves.slice(0, Math.max(0, claves.length - 200))) delete this.metaSlug[k];
    localStorage.setItem("modsMeta", JSON.stringify(this.metaSlug));
    const pend = new Set(Pendientes.de("mod_instalar").map(p => p.datos.slug));
    vaciar(this.resultados, cartas(r.resultados.map(m => el("div", { class: "carta carta-tienda" + (m.instalado ? " instalado" : "") },
      el("div", { class: "carta-cab" }, imagenRemota(m.icono, orbe("cubo", "verde", true)), el("div", { class: "columna apretada" },
        el("b", { class: "carta-titulo" }, m.titulo), el("span", { class: "muted peq" }, `por ${m.autor || "?"}`))),
      el("span", { class: "peq recorte" }, m.descripcion),
      el("div", { class: "grupo-chips" }, chip(miles(m.descargas), "descarga")),
      m.cliente === "required" ? el("div", { class: "etiqueta-peligro peq" }, ico("alerta"), "Los jugadores también lo tienen que instalar. Los de Bedrock no podrán entrar.") : null,
      el("div", { class: "carta-acciones" }, m.instalado ? el("span", { class: "pill ok" }, ico("check"), "Instalado")
        : pend.has(m.slug) ? el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente") : boton("Instalar", "descarga", "mini verde", () => this.instalar(m))))),
      ["buscar", "No se encontraron mods", "Prueba con otra palabra (en inglés funciona mejor)."], "c-tienda"));
  },
  async instalar(m) {
    const extra = m.cliente === "required" ? " Ojo: los jugadores también lo tienen que instalar, y los de Bedrock no podrán entrar." : "";
    if (await cambioConReinicio(this, "Instalar mod", `Se instalará "${m.titulo}" y los mods que necesite. Si el servidor no prende, se quita solo.${extra}`,
      `Instalando "${m.titulo}"...`, { tipo: "mod_instalar", slug: m.slug, titulo: m.titulo }, !!extra)) {
      await this.cargar().catch(() => {});
      if (!this.cajaRes.classList.contains("oculto")) this.buscar();
    }
  },
  async estadoMod(m, acc) {
    let texto = acc === "activar" ? `Se activará "${m.nombre}".` : `Se desactivará "${m.nombre}" (queda guardado).`;
    if (acc === "desactivar" && m.lo_usan.length) texto += ` Ojo: lo necesitan ${m.lo_usan.join(", ")}. Si el servidor no prende sin él, se vuelve a activar solo.`;
    await cambioConReinicio(this, acc === "activar" ? "Activar mod" : "Desactivar mod", texto,
      `${acc === "activar" ? "Activando" : "Desactivando"} "${m.nombre}"...`, { tipo: "mod_estado", archivo: m.archivo, accion: acc }, acc === "desactivar" && m.lo_usan.length > 0)
      && this.cargar().catch(() => {});
  },
  async borrar(m) {
    if (!await confirmar("Borrar mod", `¿Borrar para siempre "${m.nombre}"? Si lo necesitas después, lo puedes volver a instalar.`, true)) return;
    await operacionLarga(this, `Borrando "${m.nombre}"...`, { tipo: "mod_borrar", archivo: m.archivo });
  },
  async restaurar(c) {
    await cambioConReinicio(this, "Volver a una copia de mods", "Los mods volverán a como estaban en esa copia. Los de ahora se guardan aparte, por si acaso.",
      "Devolviendo los mods a la copia...", { tipo: "mods_restaurar", carpeta: c }, true);
  }
});
