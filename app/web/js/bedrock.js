/* Ajustes > Consola y celular: que entren desde Minecraft Bedrock (app/consolas.py). Y "Juega en consola o celular" al agregar un amigo. */
"use strict";

// asi queda su nombre en el servidor: Floodgate le pone un punto y cambia los espacios por guiones bajos
const nombreDeConsola = n => "." + n.trim().replace(/^\.+/, "").replace(/\s+/g, "_");

async function pedirJugador() {
  const nombre = el("input", { type: "text", maxlength: "17", spellcheck: "false", autocapitalize: "off" });
  const consola = interruptor(false, { "aria-label": "Juega en consola o celular" });
  const final = () => consola.checked ? nombreDeConsola(nombre.value) : nombre.value.trim();
  const nota = el("p", { class: "muted peq" });
  const pintar = () => vaciar(nota, !consola.checked ? "Si juega en Xbox, PlayStation, Switch o celular, activa el interruptor."
    : nombre.value.trim() ? ["En la lista sale así: ", crudo(final())] : "Escribe el nombre de su cuenta de Xbox. BlockHost le pone un punto adelante.");
  nombre.addEventListener("input", pintar); consola.addEventListener("change", pintar); pintar();
  nombre.addEventListener("keydown", e => { if (e.key === "Enter") aceptarVentana(); });
  return modal([orbe("mas", "verde"), "Agregar a la lista blanca"], el("div", { class: "columna" },
    el("div", { class: "campo" }, el("label", {}, "Nombre del jugador, escrito igual"), nombre), control("Juega en consola o celular", consola), nota),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Agregar a la lista", valor: final,
      revisar: () => /^\.?[A-Za-z0-9_]{1,16}$/.test(final()) ? null : [nombre, "Ese nombre no es válido. Usa letras, números o _."] }]);
}

const Bedrock = {
  caja: null,
  panel() { return [this.caja = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."))]; },
  async cargar() {
    let d;
    try { d = await api("/api/bedrock"); }
    catch (e) { return vaciar(this.caja, noCargo("No se pudo revisar", e.message, () => this.cargar())); }
    this.datos = d;
    if (!d.puesto && d.sin_revisar) return vaciar(this.caja, noCargo("No se pudo revisar", d.motivo, () => this.cargar()));
    const cambia = soyDueno(), pendiente = Pendientes.de("bedrock").length > 0;
    vaciar(this.caja,
      cambia ? null : alerta("INFO", `Tu PC tiene permiso de ${nombrePermiso(miPermiso())}`, "Solo el dueño cambia esto."),
      pendiente ? alerta("INFO", "Hay un cambio pendiente", "Aplícalo o quítalo en la barra de arriba.") : null,
      !d.puesto && !d.puede ? alerta("AVISO", "En este servidor no se puede", d.motivo) : this.interruptor(d, cambia && !pendiente),
      d.puesto ? this.avisos(d, cambia && !pendiente) : null,
      d.puesto ? this.comoEntran(d) : null,
      d.puesto || d.puede ? this.consolas() : null);
  },
  interruptor(d, cambia) {
    const sw = interruptor(d.puesto, { "aria-label": "Entrar desde consola y celular", disabled: !cambia });
    sw.addEventListener("change", () => this.cambiar(sw.checked));
    return el("div", { class: "opcion-pc" }, control("Entrar desde consola y celular", sw),
      el("p", { class: "muted peq" }, "Tus amigos juegan con su cuenta de Xbox, sin comprar Minecraft Java. Se instalan Geyser y Floodgate, que son gratis."),
      el("p", { class: "muted peq" }, "En celular entran directo. En consola, cada amigo tiene que hacer algo más: míralo abajo."),
      d.mods ? el("p", { class: "muted peq" }, "Si un mod también se instala en la PC de cada jugador, los de consola y celular no podrán entrar.") : null);
  },
  // Windows solo da el permiso en la propia PC del servidor
  lejos() { const a = (sesionInfo || {}).agente; return this.datos.windows && !!a && a.id !== "local"; },
  avisos(d, cambia) {
    const actualizar = () => cambia && d.puede ? boton("Actualizar", "reiniciar", "mini", () => this.cambiar(true)) : null;
    const lejos = this.lejos();
    return [
      !d.floodgate ? alerta("AVISO", "Falta Floodgate", "Sin él solo entran los que también compraron Minecraft Java.", actualizar()) : null,
      !d.puede ? alerta("AVISO", d.sin_revisar ? "No se pudo revisar si está al día" : "Geyser ya no se puede actualizar aquí", d.motivo) : null,
      d.floodgate && d.novedad ? alerta("INFO", "Hay una versión nueva", "El Minecraft de consola y celular se actualiza solo. Sin esta versión, tus amigos pueden quedarse fuera.", actualizar()) : null,
      !d.abierto ? alerta("AVISO", "Falta abrir su puerto", lejos ? "Ábrelo desde la PC del servidor." : `Sin el puerto ${d.puerto} abierto, no pueden entrar.`,
        cambia && !lejos ? boton("Abrir el puerto", "candado", "mini", () => this.abrirPuerto()) : null) : null];
  },
  comoEntran(d) {
    const dato = (titulo, valor) => el("div", { class: "fila-dir" }, el("div", { class: "dir-txt" }, el("b", {}, titulo)), el("code", { class: "dir-valor" }, valor), botonCopiar(valor));
    return [el("h3", { class: "sub-seccion" }, "Cómo entran"),
      el("div", { class: "lista-dirs" }, d.casa ? dato("Dirección en tu casa", d.casa) : null, dato("Puerto", String(d.puerto))),
      el("p", { class: "muted" }, "En celular o tableta: Jugar, Servidores, Agregar servidor. La primera vez, Minecraft pregunta si confían en el servidor."),
      el("div", { class: "fila-icono" }, el("span", { class: "muted" }, "Desde otra casa usan la dirección de Invitar amigos, con este mismo puerto."),
        el("span", { class: "espacio" }), boton("Invitar amigos", "jugadores", "mini gris", () => irA("invitar"))),
      el("p", { class: "muted peq" }, "Si usas playit.gg, crea también un túnel de Minecraft Bedrock con este puerto.")];
  },
  consolas() {
    return masDetalles("Xbox, PlayStation y Switch",
      el("p", { class: "muted" }, "Las consolas no dejan escribir la dirección de un servidor. Cada amigo necesita una app en su celular o cambiar el DNS de su consola."),
      el("p", { class: "muted" }, "Son programas de otras personas y pueden fallar. La guía de Geyser dice cuáles hay y cómo se usan."),
      el("div", {}, boton("Abrir la guía de Geyser", "enlace", "mini gris", () => hacer({ tipo: "abrir_guia_consolas" }))));
  },
  async cambiar(activo) {
    const quitar = !activo, ya = this.datos.puesto;
    const hecho = await cambioConReinicio(PAGINAS.ajustes, quitar ? "Quitar consola y celular" : ya ? "Actualizar consola y celular" : "Entrar desde consola y celular",
      quitar ? "Los que juegan en consola o celular ya no podrán entrar. El mundo no se toca." : "Se baja de sus páginas oficiales y se guarda una copia de lo que tienes.",
      quitar ? "Quitando Geyser y Floodgate..." : "Instalando Geyser y Floodgate...", { tipo: "bedrock", activo }, quitar);
    await this.cargar();
    // recien puesto en esta PC: lo unico que falta es el permiso de Windows
    if (hecho && activo && !ya && this.datos.puesto && !this.datos.abierto && this.datos.windows && !this.lejos()) await this.abrirPuerto();
  },
  async abrirPuerto() {
    if (this.datos.windows) aviso("Windows te va a pedir permiso: toca \"Sí\".");
    await hacer({ tipo: this.datos.windows ? "firewall_windows" : "puerto_bedrock" });
    await this.cargar();
  }
};
