/* Teclado y lector de pantalla: el foco no se pierde, lo que cambia se dice una sola vez y cada error va con su campo */
"use strict";

// ------------------------------------------------------------ el foco
const SE_USA = "button, select, input, textarea, a[href], summary, [tabindex='0']";
function ponerFoco(e) {
  if (!e.matches(SE_USA)) e.tabIndex = -1;       // un titulo o una zona: se puede enfocar, pero Tab no para ahi
  e.focus({ preventScroll: true });
}
const tituloVisible = () => [...document.querySelectorAll("h1")].find(h => h.checkVisibility()) || $("#tituloPag");
const alcanzables = raiz => [...raiz.querySelectorAll(SE_USA)].filter(e => !e.disabled && e.tabIndex >= 0 && e.checkVisibility());
// Lo que tenia el foco ya no esta: pasa al titulo de la pantalla nueva, a lo que quedo en su lugar o a la zona misma. Nunca a la nada.
function dejarFocoCerca(raiz, lugar) {
  const quedan = alcanzables(raiz);
  ponerFoco(raiz.querySelector("[data-foco=titulo]") || quedan[Math.min(lugar, quedan.length - 1)] || (raiz.childElementCount && raiz.checkVisibility() ? raiz : tituloVisible()));
}
// Mientras se guarda, estos controles no se tocan. Uno desactivado suelta el foco: al terminar se le devuelve.
async function sinTocar(controles, trabajo) {
  const tenia = controles.find(c => c === document.activeElement);
  for (const c of controles) c.disabled = true;
  try { return await trabajo(); }
  finally {
    for (const c of controles) c.disabled = false;
    if (tenia && tenia.isConnected && document.activeElement === document.body) tenia.focus({ preventScroll: true });
  }
}

// ------------------------------------------------------------ lo que se dice en voz alta
const DICHO_MS = 5000;
// Para lo que cambia solo (el servidor, los pasos de un trabajo). Los avisos ya se leen en #avisos: aqui no se repiten.
function decir(texto) {
  const dicho = el("p", {}, texto);
  $("#anuncios").append(dicho);
  setTimeout(() => dicho.remove(), DICHO_MS);
}
// el titulo de la pagina, y el de la ventana: es lo primero que lee un lector de pantalla. Sin texto: las pantallas de entrada
function titular(texto) {
  if (texto) $("#tituloPag").textContent = texto;
  document.title = texto ? [tr(texto), "BlockDeck"].join(" - ") : "BlockDeck";
}

// ------------------------------------------------------------ errores de un campo
let nError = 0;
function marcarCampo(campo, idError) {       // idError: el elemento que dice que esta mal; null = ya esta bien
  if (!idError) { campo.removeAttribute("aria-invalid"); campo.removeAttribute("aria-describedby"); return; }
  campo.setAttribute("aria-invalid", "true"); campo.setAttribute("aria-describedby", idError);
}
function quitarError(campo) {
  const viejo = campo.dataset.error && document.getElementById(campo.dataset.error);
  if (viejo) viejo.remove();
  delete campo.dataset.error; marcarCampo(campo, null);
}
// Escribe el error junto a su campo y lleva el foco ahi: el lector lee el campo con su error. Se va al corregirlo.
function errorCampo(campo, texto) {
  quitarError(campo);
  const id = `error${++nError}`, yaEstaba = campo === document.activeElement;      // sin moverse de campo hay que decirlo; si no, se lee al llegar
  const nota = el("span", { class: "error-campo", id, role: yaEstaba ? "alert" : null }, texto);
  const caja = campo.closest(".ctl, div.campo");
  if (caja) caja.append(nota); else (campo.closest(".campo") || campo.parentElement).after(nota);
  campo.dataset.error = id; marcarCampo(campo, id);
  campo.addEventListener("input", () => quitarError(campo), { once: true });
  campo.focus();
}
