/* Preparar el mundo por adelantado, para que explorar no de tirones. Lo lleva la PC del servidor (minipc/preparar.py) */
"use strict";

const TAMANOS_PREPARAR = { pequeno: "Pequeño", mediano: "Mediano", grande: "Grande" };
const PREPARAR_CADA_MS = 5000;
const TARDA = { minutos: n => `unos ${n} minutos`, horas: n => `unas ${n} horas` };
const cuantoTarda = min => tr(min < 90 ? TARDA.minutos(Math.max(2, Math.round(min))) : TARDA.horas(Math.round(min / 60)));

const Preparar = {
  caja: null, reloj: null,
  panel(pag) {
    this.pag = pag; this.caja = el("div", { class: "columna" });
    const ay = ayuda("Minecraft crea el terreno cuando alguien llega por primera vez, y eso da tirones. Aquí se crea antes, alrededor del punto donde aparecen los jugadores.");
    return el("section", { class: "tarjeta", id: "prepararMundo" }, h3("varita", "", "Preparar el mundo", el("span", { class: "acciones" }, ay.boton)), ay.texto, this.caja);
  },
  async cargar() {
    clearTimeout(this.reloj);
    let d;
    try { d = await api("/api/preparar", {}); }
    catch (e) { this.firma = ""; return vaciar(this.caja, noCargo("No se pudo revisar", e.message, () => this.cargar())); }
    this.datos = d;
    this.pintar(d);
    if (d.trabajo && this.sigue(d.trabajo)) this.reloj = setTimeout(() => { if (this.caja.checkVisibility()) this.cargar(); }, PREPARAR_CADA_MS);
  },
  sigue: t => t.pedido === "correr" && !["listo", "detenido", "error"].includes(t.estado),
  // se lee cada 5 s: los botones no se vuelven a dibujar si todo sigue igual, o se perderia el foco
  pintar(d) {
    const t = d.trabajo, firma = JSON.stringify([d.usa, d.puesto, d.hay_mundo, t && [t.pedido, t.estado, t.mundo], Pendientes.de("mod_instalar").length]);
    if (firma !== this.firma) {
      this.firma = firma; this.avance = el("div", { class: "columna" });
      vaciar(this.caja, t && t.estado !== "listo" ? this.enMarcha(t) : this.paraEmpezar(d, t));
    }
    if (t && t.estado !== "listo") vaciar(this.avance, barraTrabajo(Math.floor(t.pct), "Preparando el mundo", t.estado === "avanza" ? "verde" : "", "preparar"), el("p", { class: "muted peq" }, this.comoVa(t)));
  },
  paraEmpezar(d, t) {
    const nota = texto => el("p", { class: "muted" }, texto);
    if (!d.usa) return nota("Para esto el servidor tiene que aceptar mods o plugins, y este no acepta ninguno.");
    if (!d.puesto) return [nota("Hace falta Chunky, que es gratis. Se instala solo en el servidor: tus amigos no instalan nada."),
      Pendientes.de("mod_instalar").some(p => p.datos.slug === "chunky") ? el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente")
        : el("div", { class: "grupo-btn solo-dueno" }, boton("Instalar Chunky", "descarga", "", () => this.instalar(d)))];
    if (!d.hay_mundo) return nota("Prende el servidor una vez para que se cree el mundo.");
    return [t ? alerta("OK", `El mundo "${t.mundo}" está preparado`, "Si quieres más terreno, elige un tamaño más grande.") : nota("Crea el terreno antes de que lleguen los jugadores, para que explorar no dé tirones."),
      el("div", { class: "grupo-btn solo-dueno" }, boton("Elegir tamaño", "varita", "", () => this.elegir()))];
  },
  enMarcha(t) {
    const pedir = (texto, icono, clase, que) => boton(texto, icono, "mini solo-dueno " + clase, () => this.pedir({ que }));
    return [t.estado === "error" ? alerta("AVISO", "No pudo seguir", t.motivo) : null, this.avance,
      el("div", { class: "grupo-btn" }, this.sigue(t) ? pedir("Pausar", "pausa", "gris", "pausar") : pedir("Seguir", "play", "", "seguir"),
        boton("Cancelar", "x", "mini gris solo-dueno", () => this.cancelar()))];
  },
  comoVa(t) {
    if (t.estado === "avanza") return t.falta_s === null || t.falta_s === undefined ? "Preparando el terreno..." : `Faltan ${cuantoTarda(t.falta_s / 60)}. Puedes cerrar BlockDeck.`;
    if (t.estado === "otro_mundo") return `Sigue solo cuando vuelvas a jugar en "${t.mundo}".`;
    return { empieza: "Empezando...", jugadores: "En pausa porque hay gente jugando. Sigue solo cuando se vayan.", apagado: "Espera a que el servidor esté prendido. Después sigue solo.",
      pausa: "En pausa.", detenido: "Alguien lo canceló desde la consola.", error: "Lo que ya se preparó se queda." }[t.estado];
  },
  async instalar(d) {
    const clase = d.usa === "plugins" ? "plugin" : "mod";
    if (await cambioConReinicio(this.pag, "Instalar Chunky", "Se instala Chunky y se reinicia el servidor. Si no prende, todo vuelve a como estaba.", "Instalando Chunky...", { tipo: "mod_instalar", slug: "chunky", titulo: "Chunky", clase }))
      await this.cargar();
  },
  async elegir() {
    const d = this.datos, caben = d.tamanos.filter(t => t.cabe);
    if (!caben.length) return aviso("No hay espacio en la PC del servidor. Borra algo y prueba otra vez.", "mal");
    let tamano = caben[0].id;
    const ops = el("div", { class: "opciones", id: "tamanosPreparar" }, d.tamanos.map(t => el("button", { class: "opcion" + (t.id === tamano ? " activo" : ""), type: "button", disabled: !t.cabe, "aria-pressed": String(t.id === tamano),
      onclick: ev => { tamano = t.id; marcarUno(ops, ev.currentTarget); } }, orbe("red", t.cabe ? "verde" : "gris"),
      el("div", {}, el("b", {}, TAMANOS_PREPARAR[t.id]), el("span", {}, `${num(t.bloques, 0)} bloques de lado`), el("span", {}, t.cabe ? `${mbTxt(t.mb)} de disco y ${cuantoTarda(t.minutos)}` : "No cabe en el disco")))));
    const si = await modal([orbe("varita", "verde"), "Preparar el mundo"], el("div", { class: "columna" },
      el("p", {}, `¿Cuánto terreno se prepara en "${d.mundo}"?`), ops,
      el("p", { class: "muted peq" }, "El disco y el tiempo son aproximados. Se pausa solo si entra gente, y la PC del servidor sigue aunque cierres BlockDeck.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Empezar", icono: "play", valor: true }]);
    if (si) await this.pedir({ que: "empezar", tamano });
  },
  async cancelar() {
    if (await confirmar("Dejar de preparar", "Lo que ya se preparó se queda en el mundo.", true)) await this.pedir({ que: "cancelar" });
  },
  async pedir(datos) { await hacer({ tipo: "preparar_mundo", ...datos }); await this.cargar(); }
};
