/* Mientras BlockDeck no sabe que servidor hay, se ve su logo: nunca una pantalla de "primera vez" que despues cambia.
   Va en <head>, antes del primer dibujo: por eso no usa las ayudas de base.js. */
"use strict";

const ARRANQUE_LIMITE_MS = 15000;          // una PC que no contesta: mejor ver BlockDeck a medias que el logo para siempre
// el tema se pone en cuanto existe <body>: con el claro no hay un destello oscuro
new MutationObserver((_, ve) => {
  if (!document.body) return;
  ve.disconnect(); document.body.classList.toggle("oscuro", localStorage.getItem("tema") !== "claro");
  let c = null;
  try { c = JSON.parse(localStorage.getItem("primerCuadro")); } catch { /* dañado: los de siempre */ }
  for (const k of ["fondo", "texto"]) if (c && /^#[0-9a-f]{6}$/.test(c[k])) document.body.style.setProperty("--" + k, c[k]);          // con tus colores desde el primer instante
}).observe(document.documentElement, { childList: true });

const Arranque = {
  falta: null, limite: 0, alQuitar: [],
  get puesto() { return !document.getElementById("arranque").classList.contains("oculto"); },
  // `partes`: lo que hay que saber antes de ensenar la ventana. Quien la termina de leer (o falla) lo dice con listo()
  esperar(partes) {
    this.falta = new Set(partes);
    document.getElementById("arranque").classList.remove("oculto");
    clearTimeout(this.limite); this.limite = setTimeout(() => this.quitar(), ARRANQUE_LIMITE_MS);
  },
  listo(parte) { if (this.falta && this.falta.delete(parte) && !this.falta.size) this.quitar(); },
  quitar() {
    clearTimeout(this.limite); this.falta = null;
    if (!this.puesto) return;
    document.getElementById("arranque").classList.add("oculto");
    for (const f of this.alQuitar) f();
  }
};
