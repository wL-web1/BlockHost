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
    let r;
    try { r = await api("/api/modpack/buscar", { texto }); }
    catch (e) { return vaciar(donde, noCargo("No se pudo buscar", e.message, () => this.buscar(pag))); }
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
  async cargar(caja) {
    this.datos = await api("/api/para_jugar", {}).catch(() => null);          // sin internet no se sabe: no se dice nada
    const d = this.datos, hay = !!d && (!!d.modpack || d.mods.length > 0);
    caja.classList.toggle("oculto", !hay);
    if (!hay) return;
    const que = d.modpack ? [this.fila(d.modpack.nombre, d.modpack.version, d.modpack.slug && this.enlace("modpack", d.modpack.slug))]
      : [this.fila(NOMBRE_TIPO[d.tipo], `Minecraft ${d.minecraft}`, null), ...d.mods.map(m => this.fila(m.titulo, "", this.enlace("mod", m.slug)))];
    vaciar($("#paraJugar"), el("p", { class: "muted" }, d.modpack ? "Cada amigo instala este modpack en su PC antes de entrar." : "Cada amigo instala esto en su PC antes de entrar. Va también en la invitación."),
      el("div", { class: "lista-dirs" }, que), d.modpack ? null : this.paquete = el("div", { class: "columna", id: "paqueteAmigos" }, this.pedirPaquete()));
  },
  // un archivo con esos mods, para que el amigo no los busque uno por uno (app/paquete.py)
  pedirPaquete() {
    const b = boton("Guardar el paquete de mods", "descarga", "", async () => {
      const r = await sinTocar([b], () => api("/api/paquete/guardar", {})).catch(e => aviso(e.message, "mal"));
      if (r) vaciar(this.paquete, this.guardado(r));
    });
    return [el("p", { class: "muted peq" }, "BlockHost los junta en un archivo. Tu amigo lo abre y no tiene que buscar nada."), pie(b)];
  },
  PASOS_AMIGO: ["Instala Modrinth App. Es gratis, en modrinth.com/app", "Ábrela, toca el botón + y luego From File. Elige el archivo que te mandé.", "Toca Play y entra al servidor."],
  guardado(r) {
    return [alerta("OK", "El paquete está en tu carpeta de Descargas", "Mándaselo a tus amigos por el chat."), crudo(r.archivo, "codigo-ruta"),
      r.aparte.length ? alerta("AVISO", "Estos no van en el paquete", ["BlockHost no los pudo comprobar. Pregunta a quien los hizo si tus amigos también los necesitan: ", crudo(r.aparte.join(", ")), "."]) : null,
      el("b", {}, "Lo que hace tu amigo"), el("ol", { class: "ayuda-pasos" }, this.PASOS_AMIGO.map(p => el("li", {}, p))),
      pie(boton("Copiar pasos", "copiar", "", () => this.copiarPasos()))];
  },
  async copiarPasos() {
    await navigator.clipboard.writeText(this.PASOS_AMIGO.map((p, i) => `${i + 1}. ${tr(p)}`).join("\n"));
    aviso("Pasos copiados. Pégalos en el chat con tus amigos.");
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
    return d.mods.length ? [`${tr("Instala antes:")} ${NOMBRE_TIPO[d.tipo]}, Minecraft ${d.minecraft}`, ...d.mods.map(m => this.enlace("mod", m.slug))] : [];
  }
};
