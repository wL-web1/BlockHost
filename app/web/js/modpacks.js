/* Crear un servidor con un modpack: se busca en Modrinth o se trae el archivo .mrpack. Lo usa crear.js */
"use strict";

const Modpacks = {
  puedeArchivo: () => !document.body.classList.contains("modo-agente"),       // es grande para mandarlo por la red: solo en la PC del servidor
  elegir(pag) {
    this.q = el("input", { type: "search", placeholder: "Buscar un modpack por su nombre", "aria-label": "Buscar modpack", maxlength: "60", spellcheck: "false" });
    this.q.addEventListener("keydown", e => { if (e.key === "Enter") this.buscar(pag); });
    this.resultados = el("div", { class: "columna" });
    const archivo = el("input", { type: "file", accept: ".mrpack", class: "oculto", "aria-label": "Archivo del modpack" });
    archivo.addEventListener("change", () => { if (archivo.files[0]) this.abrir(pag, archivo.files[0]); archivo.value = ""; });
    vaciar(pag.contenido, el("h2", { class: "inst-titulo" }, "Elige un modpack"),
      el("section", { class: "buscador" }, el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q), boton("Buscar", null, "", () => this.buscar(pag)))),
      this.puedeArchivo() ? el("div", { class: "inst-herr" }, archivo, boton("Usar un archivo .mrpack", "carpeta", "gris", () => archivo.click()),
        el("span", { class: "muted peq" }, "Si ya lo descargaste o lo hiciste tú.")) : null,
      this.resultados);
    return this.buscar(pag);
  },
  async buscar(pag) {
    const texto = this.q.value.trim(), donde = this.resultados;
    vaciar(donde, el("p", { class: "muted" }, el("span", { class: "girando" }), " Buscando..."));
    const turno = this.turnoBuscar = (this.turnoBuscar || 0) + 1;
    let r;
    try { r = await api("/api/modpack/buscar", { texto }); }
    catch (e) { return turno === this.turnoBuscar && vaciar(donde, noCargo("No se pudo buscar", e.message, () => this.buscar(pag))); }
    if (turno !== this.turnoBuscar) return;          // ya se busco otra cosa
    vaciar(donde, cartas(r.resultados.map(m => el("div", { class: "carta carta-tienda" },
      el("div", { class: "carta-cab" }, imagenRemota(m.icono, orbe("cubo", "verde", true)), el("div", { class: "columna apretada" },
        el("b", { class: "carta-titulo", "data-no-tr": "" }, m.titulo), el("span", { class: "muted peq" }, `por ${m.autor || "?"}`))),
      crudo(m.descripcion, "peq recorte"), el("div", { class: "grupo-chips" }, chip(miles(m.descargas), "descarga")),
      el("div", { class: "carta-acciones" }, boton("Elegir", "check", "mini", () => this.usar(pag, m))))),
      ["buscar", "No se encontraron modpacks", "Prueba con otra palabra (en inglés funciona mejor)."], "c-tienda"));
  },
  async usar(pag, m) {
    let r;
    try { r = await api("/api/modpack/versiones", { slug: m.slug }); } catch (e) { return aviso(e.message, "mal"); }
    pag.sel.pack = { nombre: m.titulo, slug: m.slug, versiones: r.versiones, elegida: r.versiones[0] };
    pag.ir(2);
  },
  async abrir(pag, archivo) {
    vaciar(this.resultados, el("p", { class: "muted" }, el("span", { class: "girando" }), " Leyendo el modpack..."));
    let r;
    try { r = await api("/api/modpack/archivo", archivo); }
    catch (e) { return vaciar(this.resultados, alerta("AVISO", "Ese archivo no sirve", textoError(e.message))); }
    pag.sel.pack = { nombre: r.nombre, archivo: true, mods: r.mods, soloJugador: r.solo_jugador, versiones: [], elegida: { nombre: r.version, tipo: r.tipo, minecraft: r.minecraft } };
    pag.ir(2);
  },
  // en la segunda pantalla: que modpack es y que trae
  resumen(pack) {
    const v = pack.elegida;
    return [crudo(pack.nombre, "inst-pack"), el("span", { class: "muted" }, `Minecraft ${v.minecraft} · ${NOMBRE_TIPO[v.tipo]}`),
      pack.archivo ? el("span", { class: "muted peq" }, pack.soloJugador ? `${pack.mods} mods. Otros ${pack.soloJugador} son solo para quien juega.` : `${pack.mods} mods`) : null];
  },
  versiones(pag) {
    const pack = pag.sel.pack;
    if (pack.versiones.length < 2) return null;
    const sel = el("select", { "aria-label": "Versión del modpack" }, pack.versiones.map(v => el("option", { value: v.id, selected: v === pack.elegida },
      `${v.nombre} · Minecraft ${v.minecraft}${v.terminada ? "" : " (beta)"}`)));
    sel.addEventListener("change", () => { pack.elegida = pack.versiones.find(v => v.id === sel.value); pag.pintarResumen(); });
    return masDetalles("Cambiar la versión", el("label", { class: "campo" }, el("span", {}, "Versión del modpack"), sel));
  },
  pedido(pack) {
    return { servidor: pack.elegida.tipo, version: pack.elegida.minecraft, loader: "", modpack: pack.archivo ? { archivo: true } : { version: pack.elegida.id, slug: pack.slug } };
  }
};

/* Invitar: lo que cada amigo tiene que instalar en su PC para entrar */
const ParaJugar = {
  datos: null,
  enlace: (clase, slug) => `https://modrinth.com/${clase}/${slug}`,
  async cargar(caja) { this.pintar(caja, await this.leer()); },
  leer: () => api("/api/para_jugar", {}).catch(() => null),          // sin internet no se sabe: no se dice nada
  pintar(caja, d) {
    this.datos = d;
    const sin = ((d || {}).lista || []).filter(m => m.necesita === "sin_comprobar").length;
    caja.classList.toggle("oculto", !(d && (d.modpack || d.mods.length || sin)));
    if (!d || !d.modpack && !d.mods.length && !sin) return;
    const revisar = (d.lista || []).length && !d.modpack ? el("div", { class: "fila-corregir" },
      el("span", { class: "muted" }, sin ? (sin === 1 ? "Hay 1 mod sin comprobar: BlockDeck no sabe si tus amigos lo necesitan." : `Hay ${sin} mods sin comprobar: BlockDeck no sabe si tus amigos los necesitan.`) : "¿Falta o sobra alguno?"),
      boton("Revisar los mods", "lista", "mini gris solo-dueno", () => this.corregir(caja))) : null;
    if (!d.modpack && !d.mods.length) return vaciar($("#paraJugar"), revisar);
    const que = d.modpack ? [this.fila(d.modpack.nombre, d.modpack.version, d.modpack.slug && this.enlace("modpack", d.modpack.slug))]
      : [this.fila(NOMBRE_TIPO[d.tipo], `Minecraft ${d.minecraft}`, null), ...d.mods.map(m => this.fila(m.titulo, "", m.slug && this.enlace("mod", m.slug)))];
    vaciar($("#paraJugar"), el("p", { class: "muted" }, d.modpack ? "Cada amigo instala este modpack en su PC antes de entrar." : "Cada amigo lo instala antes de entrar."),
      el("div", { class: "lista-dirs" }, que), revisar, d.modpack ? null : this.paquete = el("div", { class: "columna", id: "paqueteAmigos" }, this.pedirPaquete()));
  },
  // el dueño corrige lo que BlockDeck no sabe o dice mal (app/mods_jugador.py). Lo que falta comprobar va primero
  async corregir(caja) {
    const DICE = { obligatorio: "Lo necesitan", opcional: "Opcional", no: "No hace falta", sin_comprobar: "Sin comprobar" }, CLASE = { obligatorio: "ok", sin_comprobar: "aviso" };
    const SEGUN = { modrinth: "Lo dice Modrinth", archivo: "Lo dice el mod", otro: "Lo pide otro mod que necesitan", dueno: "Lo elegiste tú" };
    const lista = [...this.datos.lista].sort((a, b) => (b.necesita === "sin_comprobar") - (a.necesita === "sin_comprobar") || a.nombre.localeCompare(b.nombre));
    const elegir = lista.map(m => el("select", { "aria-label": m.nombre, "data-no-tr": null }, [["", "Automático"], ["obligatorio", "Lo necesitan"], ["opcional", "Opcional"], ["no", "No hace falta"]]
      .map(([v, t]) => el("option", { value: v, selected: v === (m.segun === "dueno" ? m.necesita : "") }, t))));
    const antes = elegir.map(s => s.value);
    const ok = await modal("Qué mods necesitan tus amigos", el("div", { class: "columna" }, el("p", { class: "muted" }, "Si uno que necesitan falta en su juego, no pueden entrar. En Automático decide BlockDeck."),
      el("div", { class: "lista-corregir" }, lista.map((m, i) => el("div", { class: "mod-jugador" }, el("div", { class: "fila-item-txt" }, el("b", { "data-no-tr": "" }, m.nombre), el("span", { class: "muted peq" }, SEGUN[m.segun] || "Nadie lo dice. Pregunta a quien lo hizo.")),
        el("span", { class: "pill " + (CLASE[m.necesita] || "") }, DICE[m.necesita]), elegir[i])))),
    [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "check", valor: true }]);
    const cambios = Object.fromEntries(lista.map((m, i) => [m.id, elegir[i].value]).filter((_, i) => elegir[i].value !== antes[i]));
    if (ok && Object.keys(cambios).length && (await hacer({ tipo: "mods_jugador", cambios }, "Guardado.")).ok) await this.cargar(caja);
  },
  // un archivo con esos mods, para que el amigo no los busque uno por uno (app/paquete.py)
  pedirPaquete() {
    const b = boton("Guardar el paquete de mods", "descarga", "", async () => {
      const r = await sinTocar([b], () => api("/api/paquete/guardar", {})).catch(e => aviso(e.message, "mal"));
      if (r) vaciar(this.paquete, this.guardado(r));
    });
    return [el("p", { class: "muted peq" }, "Van juntos en un archivo para tu amigo."), pie(b)];
  },
  PASOS_AMIGO: ["Instala Modrinth App. Es gratis, en modrinth.com/app", "Ábrela, toca el botón + y luego From File. Elige el archivo que te mandé.", "Toca Play y entra al servidor."],
  guardado(r) {
    return [alerta("OK", "El paquete está en tu carpeta de Descargas", "Mándaselo a tus amigos por el chat."), crudo(r.archivo, "codigo-ruta"),
      r.aparte.length ? alerta("AVISO", "Estos no van en el paquete", ["No están en Modrinth o BlockDeck no los pudo comprobar. Si tus amigos los necesitan, pásaselos tú: ", crudo(r.aparte.join(", ")), "."]) : null,
      el("b", {}, "Lo que hace tu amigo"), el("ol", { class: "ayuda-pasos" }, this.PASOS_AMIGO.map(p => el("li", {}, p))),
      pie(boton("Copiar pasos", "copiar", "", () => this.copiarPasos()))];
  },
  async copiarPasos() {
    await alPortapapeles(this.PASOS_AMIGO.map((p, i) => `${i + 1}. ${tr(p)}`).join("\n"), "Pasos copiados. Pégalos en el chat con tus amigos.");
  },
  fila(nombre, detalle, enlace) {
    return el("div", { class: "fila-dir" }, el("div", { class: "dir-txt" }, el("b", { "data-no-tr": "" }, nombre), detalle ? crudo(detalle, "muted peq") : null),
      enlace ? el("span", { class: "espacio" }) : null, enlace ? botonCopiar(enlace) : null);
  },
  // para el texto de la invitacion
  lineas() {
    const d = this.datos;
    if (!d) return [];
    if (d.modpack) return [`${tr("Instala el modpack:")} ${d.modpack.nombre} ${d.modpack.version}`.trim(), d.modpack.slug ? this.enlace("modpack", d.modpack.slug) : ""];
    return d.mods.length ? [`${tr("Instala antes:")} ${NOMBRE_TIPO[d.tipo]}, Minecraft ${d.minecraft}`, ...d.mods.map(m => m.slug ? this.enlace("mod", m.slug) : m.titulo)] : [];
  }
};
