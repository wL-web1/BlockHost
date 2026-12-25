/* Deshacer y Rehacer en Ajustes > Personalizar: cada cambio de como se ve BlockDeck se puede echar atras, en orden, mientras la ventana siga
   abierta. Guarda como estaba todo antes (lo mismo que un tema), asi que sirve igual para un color, una pieza o un tema entero. */
"use strict";

const CLAVES_CAMBIO = ["tema", "acento", "letra", "espacio", "aero", "estilo", "piezas", "gustos", "fondoImagen"];
const CAMBIOS_MAX = 40, CAMBIO_JUNTA_MS = 350;          // arrastrar un deslizador es un solo cambio
const CambiosGusto = {
  atras: [], adelante: [], ahora: null,
  foto: () => Object.fromEntries(CLAVES_CAMBIO.map(k => [k, localStorage.getItem(k)])),
  iguales: (a, b) => CLAVES_CAMBIO.every(k => a[k] === b[k]),
  empezar() {
    this.ahora = this.foto(); this.pintar();
    const anotar = () => { this.pintar(); clearTimeout(this.reloj); this.reloj = setTimeout(() => this.anotar(), CAMBIO_JUNTA_MS); };
    Gustos.alCambiar.push(anotar); Apariencia.alCambiar.push(anotar); alCambiarTema.push(anotar);
    document.addEventListener("keydown", ev => {
      if (!(ev.ctrlKey || ev.metaKey) || ev.altKey || !this.barra || !this.barra.checkVisibility() || !$("#cubiertaModal").classList.contains("oculto")) return;
      if (ev.target.matches("input:not([type=range], [type=checkbox], [type=color]), textarea")) return;          // ahi Ctrl+Z es del texto
      const tecla = ev.key.toLowerCase(), rehacer = tecla === "y" || tecla === "z" && ev.shiftKey;
      if (!rehacer && tecla !== "z") return;
      ev.preventDefault(); if (rehacer) this.rehacer(); else this.deshacer();
    });
  },
  anotar() {
    clearTimeout(this.reloj);
    const foto = this.foto();
    if (this.iguales(foto, this.ahora)) return;
    this.atras = [...this.atras, this.ahora].slice(-CAMBIOS_MAX); this.adelante = []; this.ahora = foto;
    this.pintar();
  },
  // un cambio que hace BlockDeck y no la persona: no cuenta para Deshacer
  sinAnotar(hacer) {
    this.anotar(); hacer(); clearTimeout(this.reloj);
    this.ahora = this.foto(); this.pintar();
  },
  deshacer() { this.anotar(); if (this.atras.length) this.mover("atras", "adelante", "Cambio deshecho."); },
  rehacer() { this.anotar(); if (this.adelante.length) this.mover("adelante", "atras", "Cambio hecho otra vez."); },
  mover(de, a, dice) {
    const foto = this[de][this[de].length - 1];
    this[a] = [...this[a], this.ahora]; this[de] = this[de].slice(0, -1);
    Temas.revelar(foto); Temas.refrescar();
    clearTimeout(this.reloj); this.ahora = this.foto();
    this.pintar(); decir(tr(dice));
  },
  botones() {
    this.btnAtras = boton("Deshacer", "deshacer", "gris mini", () => this.deshacer()); this.btnAdelante = boton("Rehacer", "rehacer", "gris mini", () => this.rehacer());
    this.btnAtras.title = "Ctrl+Z"; this.btnAdelante.title = "Ctrl+Y";
    this.barra = el("div", { class: "grupo-btn cambios-gusto" }, this.btnAtras, this.btnAdelante);
    this.pintar();
    return this.barra;
  },
  // apagado y con el foco encima, el teclado se perderia: el foco pasa al otro
  pintar() {
    if (!this.barra || !this.ahora) return;
    const foco = document.activeElement;
    const sinAnotar = !this.iguales(this.foto(), this.ahora);          // lo que acaba de cambiar ya se puede deshacer
    this.btnAtras.disabled = !this.atras.length && !sinAnotar; this.btnAdelante.disabled = !this.adelante.length || sinAnotar;
    if (this.barra.contains(foco) && foco.disabled) (foco === this.btnAtras ? this.btnAdelante : this.btnAtras).focus();
  }
};
