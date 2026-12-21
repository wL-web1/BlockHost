/* Datapacks: cambios al juego que se guardan dentro de cada mundo. Quien juega no instala nada */
"use strict";

const MAX_DATAPACK = 50 * 1024 * 1024;
const DE_OTRA_VERSION = "Parece hecho para otra versión de Minecraft. Puede que no haga nada o que falle.";

definir("datapacks", {
  cada: null, mundo: null,
  crear(r) {
    this.estado = el("div"); this.lista = el("div"); this.elegirMundo = el("span"); this.salida = nuevaSalida();
    this.archivo = el("input", { type: "file", accept: ".zip", class: "oculto", "aria-label": "Archivo del datapack" });
    this.archivo.addEventListener("change", () => { const f = this.archivo.files[0]; this.archivo.value = ""; if (f) this.subir(f); });
    this.agregar = boton("Agregar datapack", "mas", "solo-dueno", () => this.archivo.click());
    const ay = ayuda("Un datapack cambia el juego: recetas, cofres, misiones. Se guarda en su mundo y funciona en cualquier servidor. Tus amigos no instalan nada.");
    vaciar(r, barraPag(this.elegirMundo, el("span", { class: "espacio" }), ay.boton, botonIco("reiniciar", "gris", "Actualizar", () => programar()), this.archivo, this.agregar),
      ay.texto, this.estado, this.lista, resultado(this.salida));
  },
  async cargar() {
    const { mundos, mundo_activo: activo } = await api("/api/mundos");
    if (!mundos.some(m => m.nombre === this.mundo)) this.mundo = mundos.some(m => m.nombre === activo) ? activo : mundos.length ? mundos[0].nombre : null;
    this.agregar.classList.toggle("oculto", !mundos.length);
    this.pintarMundos(mundos);
    if (!this.mundo) return vaciar(this.lista, vacioBonito("terreno", "Aquí falta un mundo", "Los datapacks se guardan dentro de un mundo. Crea uno primero.", boton("Ver los mundos", "red", "mini", () => irASub("mundo", "mundos"))));
    const pedido = this.mundo, d = await api("/api/datapacks", { nombre: pedido });
    if (pedido === this.mundo) this.pintar(d);
  },
  pintarMundos(mundos) {
    if (mundos.length < 2) return vaciar(this.elegirMundo);
    const sel = el("select", { "aria-label": "Mundo" }, mundos.map(m => el("option", { value: m.nombre, selected: m.nombre === this.mundo, "data-no-tr": "" }, m.activo ? `${m.nombre} (${tr("Jugando")})` : m.nombre)));
    sel.addEventListener("change", () => { this.mundo = sel.value; programar(); });
    vaciar(this.elegirMundo, sel);
  },
  pintar(d) {
    this.agregar.disabled = !d.hay || !!d.prendiendo;
    if (!d.hay) return vaciar(this.lista, vacioBonito("paquete", "Este servidor no usa datapacks", `Empezaron en Minecraft 1.13 y este servidor usa ${d.version}.`));
    if (d.prendiendo) return vaciar(this.lista, alerta("INFO", "El servidor todavía no contesta", "Si se está prendiendo, espera un momento.", boton("Reintentar", "reiniciar", "mini gris", () => programar())));
    vaciar(this.lista, cartas(d.datapacks.map(x => this.carta(x)),
      ["paquete", "Este mundo no tiene datapacks", "Descarga uno en .zip y agrégalo aquí.", boton("Agregar el primero", "mas", "mini solo-dueno", () => this.archivo.click())], "c-mod"),
      d.de_fabrica.length ? el("div", { class: "solo-experto" }, masDetalles("Los que trae el servidor", el("p", { class: "muted peq" }, "Son parte del juego o de tus mods. No se pueden quitar."),
        el("div", { class: "grupo-chips" }, d.de_fabrica.map(n => el("span", { class: "chip", "data-no-tr": "" }, n))))) : null);
  },
  carta(x) {
    const sw = interruptor(x.activo, { "aria-label": `Usar ${x.nombre}`, class: "interruptor solo-dueno" });
    sw.addEventListener("change", () => this.cambiar(x, sw));
    return el("div", { class: "carta carta-mod" + (x.activo ? "" : " apagado") },
      el("div", { class: "carta-cab" }, orbe("cubo", x.activo ? "verde" : "gris", true),
        el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "", title: x.archivo }, x.nombre), el("span", { class: "muted peq" }, x.kb >= 1024 ? mbTxt(x.kb / 1024) : `${x.kb} KB`)),
        el("span", { class: "espacio" }), sw),
      x.descripcion ? crudo(x.descripcion, "peq recorte") : null,
      x.roto ? el("div", { class: "pendiente-nota peq" }, ico("alerta"), "Está dañado y Minecraft no lo puede usar. Quítalo y agrégalo otra vez.")
        : x.otra_version ? el("div", { class: "pendiente-nota peq" }, ico("alerta"), DE_OTRA_VERSION) : null,
      el("div", { class: "carta-acciones" }, el("span", { class: "pill " + (x.activo ? "ok" : "gris") }, x.activo ? "Activo" : "Apagado"), el("span", { class: "espacio" }),
        botonIco("basura", "mini rojo solo-dueno", `Quitar ${x.nombre}`, () => this.quitar(x))));
  },
  async subir(archivo) {
    if (archivo.size > MAX_DATAPACK) return this.malo("Ese archivo pasa de 50 MB. Un datapack pesa mucho menos: elige otro.");
    const mundo = this.mundo;
    let r;
    try { r = await conAvance(this.estado, "Revisando el datapack...", "", api("/api/datapacks/archivo", archivo)); }
    catch (e) { return this.malo(e.message); }
    vaciar(this.estado);
    const si = await modal([orbe("cubo", "verde"), "Agregar datapack"], el("div", { class: "columna" },
      el("p", {}, `Se agrega al mundo "${mundo}".`), el("b", { "data-no-tr": "" }, archivo.name), r.descripcion ? crudo(r.descripcion, "muted peq") : null,
      r.otra_version ? alerta("AVISO", "Quizá no es para tu versión", `Tu servidor usa Minecraft ${r.version} y este datapack parece hecho para otra. Puede que no haga nada o que falle.`) : null),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: r.otra_version ? "Agregar de todos modos" : "Agregar", icono: "mas", valor: true }]);
    if (si) await this.pedir({ tipo: "datapack_agregar", mundo, archivo: archivo.name, huella: r.huella }, "Agregando el datapack...");
  },
  malo(texto) { vaciar(this.estado, alerta("AVISO", "Ese archivo no sirve", textoError(texto), botonIco("x", "mini gris", "Cerrar aviso", () => vaciar(this.estado)))); },
  // Minecraft vuelve a cargar todo el mundo: puede tardar unos segundos
  async pedir(datos, texto) {
    const r = await conAvance(this.estado, texto, "", hacer(datos));
    vaciar(this.estado);
    await programar();
    return r;
  },
  async cambiar(x, sw) {
    const r = await this.pedir({ tipo: "datapack_estado", mundo: this.mundo, archivo: x.archivo, activo: sw.checked }, sw.checked ? "Activando el datapack..." : "Desactivando el datapack...");
    if (!r.ok) sw.checked = !sw.checked;
  },
  async quitar(x) {
    const mundo = this.mundo;
    if (await confirmar("Quitar datapack", `"${x.nombre}" se borra del mundo "${mundo}". Lo que ya construyeron se queda. Para usarlo otra vez tendrás que agregar el archivo.`, true, "Quitar"))
      await this.pedir({ tipo: "datapack_quitar", mundo, archivo: x.archivo }, "Quitando el datapack...");
  }
});
