/* Utilidades, iconos, tema, idioma, llamadas a la API, ventanas y graficas */
"use strict";

// ------------------------------------------------------------ utilidades
const $ = (s, r = document) => r.querySelector(s);
const NS = "http://www.w3.org/2000/svg";
// atributos con texto para la persona (se traducen con tr(), ver idiomas.js)
const ATRIB_TEXTO = new Set(["title", "placeholder", "aria-label", "alt"]);
IDIOMAS.vigilar();
function el(tag, attrs, ...hijos) {
  const e = document.createElement(tag);
  // data-no-tr: datos de la persona (nombres de mundos, jugadores, direcciones): nunca se traducen
  const t = attrs && attrs["data-no-tr"] !== undefined && attrs["data-no-tr"] !== false ? (x => x) : tr;
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = t(v);
    else if (k === "p") e.style.setProperty("--p", Math.max(0, Math.min(100, Number(v) || 0)));
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : ATRIB_TEXTO.has(k) ? t(v) : v);
  }
  for (const h of hijos.flat(Infinity)) {
    if (h === null || h === undefined || h === false) continue;
    e.append(h instanceof Node ? h : document.createTextNode(typeof h === "string" ? t(h) : String(h)));
  }
  return e;
}
// texto escrito por la persona o que viene del servidor tal cual (no se traduce)
const crudo = (texto, clase) => el("span", { class: clase || null, "data-no-tr": "" }, texto);
// Las pantallas se vuelven a pintar cada pocos segundos: si el foco del teclado estaba en un boton, sigue en ese mismo boton.
const CON_FOCO = "button, select, input, textarea, a[href], summary, [data-foco]";
const claveFoco = e => e.dataset.foco || e.getAttribute("aria-label") || e.textContent;
const iguales = (raiz, clave) => [...raiz.querySelectorAll(CON_FOCO)].filter(e => claveFoco(e) === clave);
function recordarFoco(raiz, e = document.activeElement) {
  if (!e || !raiz.contains(e) || !e.matches(CON_FOCO)) return null;
  const clave = claveFoco(e);
  return { clave, n: iguales(raiz, clave).indexOf(e), lugar: alcanzables(raiz).indexOf(e) };
}
function devolverFoco(raiz, foco) {
  const e = foco && iguales(raiz, foco.clave)[foco.n];
  if (e) e.focus({ preventScroll: true });
  return !!e && e === document.activeElement;
}
function sinPerderFoco(e, cambiar) {
  const foco = recordarFoco(e);
  cambiar();
  if (foco && !e.contains(document.activeElement) && !devolverFoco(e, foco)) dejarFocoCerca(e, foco.lugar);
  return e;
}
const losQueHay = hijos => hijos.flat(Infinity).filter(h => h !== null && h !== undefined && h !== false);
const vaciar = (e, ...hijos) => sinPerderFoco(e, () => e.replaceChildren(...losQueHay(hijos)));
// Como `vaciar`, para lo que se lee cada pocos segundos: si salio lo mismo no toca nada. Un clic que cae justo en medio ya no se pierde y la PC trabaja menos.
// Se queda lo de antes con sus botones: lo que un boton use y pueda cambiar tiene que verse (el nombre, el numero), o leerse al tocarlo.
const mismoNodo = (v, n) => v === n || v.isEqualNode(n);
function repintar(e, ...hijos) {
  const antes = [...e.childNodes], ahora = losQueHay(hijos).map(h => h instanceof Node ? h : document.createTextNode(String(h)));
  return antes.length === ahora.length && antes.every((v, i) => mismoNodo(v, ahora[i])) ? e : vaciar(e, ahora);
}
// una tabla: solo cambian las filas que cambiaron
function repintarFilas(e, filas) {
  const antes = [...e.children];
  return sinPerderFoco(e, () => {
    filas.forEach((f, i) => { if (!antes[i]) e.append(f); else if (!mismoNodo(antes[i], f)) antes[i].replaceWith(f); });
    antes.slice(filas.length).forEach(v => v.remove());
  });
}

// ------------------------------------------------------------ iconos: los de Lucide 1.94.0 (https://lucide.dev, licencia ISC en LICENCIA-iconos.txt),
// rejilla de 24, trazo 2, extremos redondeados. Circulos y rectangulos pasados a "d" de path. Los nombres son los nuestros.
// "pcs" (una PC con su torre) no esta en Lucide: se dibujo aqui con las mismas reglas (margen 2, esquinas de radio 2 o 1).
const ICONOS = {
  puntos: ["M4.6 12a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0", "M11.6 12a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0", "M18.6 12a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0"],
  corazon: ["M2 9.5a5.5 5.5 0 0 1 9.591-3.676.56.56 0 0 0 .818 0A5.49 5.49 0 0 1 22 9.5c0 2.29-1.5 4-3 5.5l-5.492 5.313a2 2 0 0 1-3 .019L5 15c-1.5-1.5-3-3.2-3-5.5"],
  estrella: ["M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.12 2.12 0 0 0 1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.12 2.12 0 0 0-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.12 2.12 0 0 0-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.12 2.12 0 0 0-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.12 2.12 0 0 0 1.597-1.16z"],
  inicio: ["M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8", "M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"],
  jugadores: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M16 3.128a4 4 0 0 1 0 7.744", "M22 21v-2a4 4 0 0 0-3-3.87", "M5 7a4 4 0 1 0 8 0a4 4 0 1 0 -8 0"],
  usuario: ["M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2", "M8 7a4 4 0 1 0 8 0a4 4 0 1 0 -8 0"],
  deshacer: ["M9 14 4 9l5-5", "M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5 5.5 5.5 0 0 1-5.5 5.5H11"],
  rehacer: ["m15 14 5-5-5-5", "M20 9H9.5A5.5 5.5 0 0 0 4 14.5 5.5 5.5 0 0 0 9.5 20H13"],
  tareas: ["M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"],
  seguridad: ["M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z", "m9 12 2 2 4-4"],
  proyecto: ["M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H19a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H6.5a1 1 0 0 1 0-5H20"],
  cpu: ["M12 20v2", "M12 2v2", "M17 20v2", "M17 2v2", "M2 12h2", "M2 17h2", "M2 7h2", "M20 12h2", "M20 17h2", "M20 7h2", "M7 20v2", "M7 2v2", "M6 4h12a2 2 0 0 1 2 2v12a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2v-12a2 2 0 0 1 2 -2z", "M9 8h6a1 1 0 0 1 1 1v6a1 1 0 0 1 -1 1h-6a1 1 0 0 1 -1 -1v-6a1 1 0 0 1 1 -1z"],
  ram: ["M12 12v-2", "M12 18v-2", "M16 12v-2", "M16 18v-2", "M2 11h1.5", "M20 18v-2", "M20.5 11H22", "M4 18v-2", "M8 12v-2", "M8 18v-2", "M4 6h16a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-16a2 2 0 0 1 -2 -2v-6a2 2 0 0 1 2 -2z"],
  temp: ["M14 4v10.54a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0"],
  disco: ["M9.6 16a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0", "M2.212 11.577a2 2 0 0 0-.212.896V18a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-5.527a2 2 0 0 0-.212-.896L18.55 5.11A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z", "M21.946 12.013H2.054", "M5.6 16a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0"],
  juego: ["M6 11L10 11", "M8 9L8 13", "M15 12L15.01 12", "M18 10L18.01 10", "M17.32 5H6.68a4 4 0 0 0-3.978 3.59l-.017.152C2.604 9.416 2 14.456 2 16a3 3 0 0 0 3 3c1 0 1.5-.5 2-1l1.414-1.414A2 2 0 0 1 9.828 16h4.344a2 2 0 0 1 1.414.586L17 18c.5.5 1 1 2 1a3 3 0 0 0 3-3c0-1.545-.604-6.584-.685-7.258q-.01-.075-.017-.151A4 4 0 0 0 17.32 5"],
  servidor: ["M4 2h16a2 2 0 0 1 2 2v4a2 2 0 0 1 -2 2h-16a2 2 0 0 1 -2 -2v-4a2 2 0 0 1 2 -2z", "M4 14h16a2 2 0 0 1 2 2v4a2 2 0 0 1 -2 2h-16a2 2 0 0 1 -2 -2v-4a2 2 0 0 1 2 -2z", "M6 6L6.01 6", "M6 18L6.01 18"],
  red: ["M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0", "M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20", "M2 12h20"],
  grafica: ["M16 7h6v6", "m22 7-8.5 8.5-5-5L2 17"],
  campana: ["M10.268 21a2 2 0 0 0 3.464 0", "M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"],
  nube: ["M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9"],
  usb: ["M9 7a1 1 0 1 0 2 0a1 1 0 1 0 -2 0", "M3 20a1 1 0 1 0 2 0a1 1 0 1 0 -2 0", "M4.7 19.3 19 5", "m21 3-3 1 2 2Z", "M9.26 7.68 5 12l2 5", "m10 14 5 2 3.5-3.5", "m18 12 1-1 1 1-1 1Z"],
  guardar: ["M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z", "M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7", "M7 3v4a1 1 0 0 0 1 1h7"],
  mensaje: ["M22 17a2 2 0 0 1-2 2H6.828a2 2 0 0 0-1.414.586l-2.202 2.202A.71.71 0 0 1 2 21.286V5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2z"],
  tp: ["M11.017 2.814a1 1 0 0 1 1.966 0l1.051 5.558a2 2 0 0 0 1.594 1.594l5.558 1.051a1 1 0 0 1 0 1.966l-5.558 1.051a2 2 0 0 0-1.594 1.594l-1.051 5.558a1 1 0 0 1-1.966 0l-1.051-5.558a2 2 0 0 0-1.594-1.594l-5.558-1.051a1 1 0 0 1 0-1.966l5.558-1.051a2 2 0 0 0 1.594-1.594z", "M20 2v4", "M22 4h-4", "M2 20a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"],
  salir: ["m16 17 5-5-5-5", "M21 12H9", "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"],
  buscar: ["m21 21-4.34-4.34", "M3 11a8 8 0 1 0 16 0a8 8 0 1 0 -16 0"],
  lista: ["M2.6 5a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0", "M2.6 12a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0", "M2.6 19a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0", "M8 5h13", "M8 12h13", "M8 19h13"],
  consola: ["m7 11 2-2-2-2", "M11 13h4", "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2z"],
  llave: ["m2 21 9.6-9.6", "m7.5 15.5 2.3 2.3a1 1 0 0 1 0 1.4l-2.1 2.1a1 1 0 0 1-1.4 0L4 19", "M10 7.5a5.5 5.5 0 1 0 11 0a5.5 5.5 0 1 0 -11 0"],
  candado: ["M5 11h14a2 2 0 0 1 2 2v7a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-7a2 2 0 0 1 2 -2z", "M7 11V7a5 5 0 0 1 10 0v4"],
  registro: ["M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z", "M14 2v5a1 1 0 0 0 1 1h5", "M10 9H8", "M16 13H8", "M16 17H8"],
  check: ["M20 6 9 17l-5-5"],
  cubo: ["M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z", "m3.3 7 8.7 5 8.7-5", "M12 22V12"],
  reloj: ["M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0", "M12 6v6l4 2"],
  copiar: ["M10 8h10a2 2 0 0 1 2 2v10a2 2 0 0 1 -2 2h-10a2 2 0 0 1 -2 -2v-10a2 2 0 0 1 2 -2z", "M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"],
  carpeta: ["M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"],
  capas: ["M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z", "M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12", "M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17"],
  energia: ["M12 2v10", "M18.4 6.6a9 9 0 1 1-12.77.04"],
  reiniciar: ["M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8", "M21 3v5h-5"],
  play: ["M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z"],
  pausa: ["M15 3h3a1 1 0 0 1 1 1v16a1 1 0 0 1 -1 1h-3a1 1 0 0 1 -1 -1v-16a1 1 0 0 1 1 -1z", "M6 3h3a1 1 0 0 1 1 1v16a1 1 0 0 1 -1 1h-3a1 1 0 0 1 -1 -1v-16a1 1 0 0 1 1 -1z"],
  stop: ["M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2z"],
  basura: ["M10 11v6", "M14 11v6", "M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6", "M3 6h18", "M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"],
  mas: ["M5 12h14", "M12 5v14"],
  lapiz: ["M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z", "m15 5 4 4"],
  luna: ["M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401"],
  sol: ["M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0", "M12 2v2", "M12 20v2", "m4.93 4.93 1.41 1.41", "m17.66 17.66 1.41 1.41", "M2 12h2", "M20 12h2", "m6.34 17.66-1.41 1.41", "m19.07 4.93-1.41 1.41"],
  varita: ["m21.64 3.64-1.28-1.28a1.21 1.21 0 0 0-1.72 0L2.36 18.64a1.21 1.21 0 0 0 0 1.72l1.28 1.28a1.2 1.2 0 0 0 1.72 0L21.64 5.36a1.2 1.2 0 0 0 0-1.72", "m14 7 3 3", "M5 6v4", "M19 14v4", "M10 2v2", "M7 8H3", "M21 16h-4", "M11 3H9"],
  alerta: ["m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3", "M12 9v4", "M11.6 17a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0"],
  info: ["M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0", "M12 11.5v5", "M11.6 7.5a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0"],
  ok: ["M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0", "m16 9-5.5 5.5L8 12"],
  enlace: ["m11 6 1.5-1.5a5 5 0 0 1 8.415 3.51A5 5 0 0 1 19.5 11.5L18 13", "m13 18-1.5 1.5a5 5 0 0 1-8.415-3.51A5 5 0 0 1 4.5 12.5L6 11", "m9 15 6-6"],
  trofeo: ["M10 14.66V17a1 1 0 0 1-1 1 2 2 0 0 0-2 2v2", "M14 14.66V17a1 1 0 0 0 1 1 2 2 0 0 1 2 2v2", "M17.916 10H19.5A2.5 2.5 0 0 0 22 7.5V5a1 1 0 0 0-1-1h-3", "M4 22h16", "M6 9a6 6 0 0 0 12 0V3a1 1 0 0 0-1-1H7a1 1 0 0 0-1 1z", "M6.084 10H4.5A2.5 2.5 0 0 1 2 7.5V5a1 1 0 0 1 1-1h3"],
  pin: ["M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0", "M9 10a3 3 0 1 0 6 0a3 3 0 1 0 -6 0"],
  monitor: ["M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1 -2 2h-16a2 2 0 0 1 -2 -2v-10a2 2 0 0 1 2 -2z", "M8 21L16 21", "M12 17L12 21"],
  flecha: ["M5 12h14", "m12 5 7 7-7 7"],
  abajo: ["m6 9 6 6 6-6"],
  arriba: ["m18 15-6-6-6 6"],
  descarga: ["M12 15V3", "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "m7 10 5 5 5-5"],
  enviar: ["M10.03 15.76a3 3 0 0 0-1.8-1.8l-5.71-2.08a1 1 0 0 1 .1-1.8l17-7a1 1 0 0 1 1.3 1.3l-7 17a1 1 0 0 1-1.86-.04z", "M20.7 3.3 9.34 14.66"],
  puerta: ["M19 21V5a2 2 0 0 0-2-2H7a2 2 0 0 0-2 2v16", "M2 21h20", "M8.6 12a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0"],
  historial: ["M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8", "M3 3v5h5", "M12 7v5l4 2"],
  engranaje: ["M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915", "M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0"],
  x: ["M18 6 6 18", "m6 6 12 12"],
  volver: ["m12 19-7-7 7-7", "M19 12H5"],
  sonido: ["M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z", "M16 9a5 5 0 0 1 0 6", "M19.364 18.364a9 9 0 0 0 0-12.728"],
  silencio: ["M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z", "M22 9l-6 6", "M16 9l6 6"],
  pincel: ["m14.622 17.897-10.68-2.913", "M18.376 2.622a1 1 0 1 1 3.002 3.002L17.36 9.643a.5.5 0 0 0 0 .707l.944.944a2.41 2.41 0 0 1 0 3.408l-.944.944a.5.5 0 0 1-.707 0L8.354 7.348a.5.5 0 0 1 0-.707l.944-.944a2.41 2.41 0 0 1 3.408 0l.944.944a.5.5 0 0 0 .707 0z", "M9 8c-1.804 2.71-3.97 3.46-6.583 3.948a.507.507 0 0 0-.302.819l7.32 8.883a1 1 0 0 0 1.185.204C12.735 20.405 16 16.792 16 15"],
  pcs: ["M4 4h9a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z", "M8.5 14v4", "M5.5 18h6", "M18 4h3a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z", "M19.1 16a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0", "M19 8h1"],
  ayuda: ["M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0", "M9 9.5a3 2.5 0 0 1 6 0c0 2-2 2-3 3.5", "M11.6 17a.4 .4 0 1 0 .8 0a.4 .4 0 1 0 -.8 0"],
};
// en "Clásicos" van rellenos; estos son solo lineas y el relleno les quedaria mal
const ICONOS_ABIERTOS = new Set(["check", "flecha", "abajo", "arriba", "volver", "x", "mas", "lista", "deshacer", "rehacer", "reiniciar", "historial", "tareas", "grafica", "energia", "salir", "descarga", "enlace", "usb"]);
// en "Minerales" cada icono lleva el color de un mineral (app.css); los demas se quedan con el de su texto
const MINERAL_DE = { inicio: "diamante", jugadores: "esmeralda", usuario: "esmeralda", red: "esmeralda", cubo: "oro", guardar: "diamante", consola: "amatista", llave: "oro", ayuda: "diamante", engranaje: "amatista",
  cpu: "diamante", ram: "esmeralda", temp: "redstone", disco: "oro", monitor: "diamante", servidor: "esmeralda", reloj: "oro", carpeta: "oro", candado: "amatista", corazon: "redstone", grafica: "esmeralda", campana: "oro", pincel: "amatista", puerta: "oro" };
// en "Fichas de color", el color de la ficha de cada icono (--ficha-... en app.css); el que no esta aqui sale de linea
const FICHA_DE = { inicio: "azul", jugadores: "verde", usuario: "verde", red: "turquesa", cubo: "naranja", guardar: "indigo", consola: "gris", llave: "oro", ayuda: "morado", engranaje: "gris", pincel: "rosa",
  servidor: "verde", juego: "rojo", ram: "turquesa", monitor: "azul", campana: "oro", info: "indigo", corazon: "rojo", estrella: "oro", seguridad: "azul", proyecto: "rojo", cpu: "verde", temp: "rojo", disco: "gris",
  grafica: "verde", nube: "azul", usb: "azul", mensaje: "indigo", candado: "oro", registro: "gris", reloj: "naranja", carpeta: "oro", capas: "turquesa", basura: "gris", luna: "indigo", sol: "naranja", varita: "morado",
  alerta: "naranja", ok: "verde", trofeo: "oro", pin: "rojo", puerta: "naranja", pcs: "azul", sonido: "turquesa", silencio: "gris", lapiz: "naranja", buscar: "azul", tareas: "verde", copiar: "azul", tp: "morado", descarga: "verde" };
function ico(nombre, clase) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "icono " + (clase || ""));
  svg.setAttribute("aria-hidden", "true");
  if (!ICONOS[nombre]) svg.setAttribute("data-falta", String(nombre));        // sale el de info; las pruebas lo notan (falso/navegador.py)
  if (ICONOS_ABIERTOS.has(nombre)) svg.classList.add("sin-relleno-ico");
  if (MINERAL_DE[nombre]) svg.dataset.mineral = MINERAL_DE[nombre];
  const trazo = (d, clase) => { const p = document.createElementNS(NS, "path"); p.setAttribute("d", d); if (clase) p.setAttribute("class", clase); svg.append(p); };
  if (FICHA_DE[nombre]) svg.dataset.ficha = FICHA_DE[nombre];
  const trazos = ICONOS[nombre] || ICONOS.info, forma = ICONOS_ABIERTOS.has(nombre) ? "" : trazos.reduce((a, b) => b.length > a.length ? b : a);          // la forma grande: la que se rellena en "Dos tonos"
  for (const d of trazos) trazo(d, d === forma ? "ico-forma" : "");
  const bloques = Object.hasOwn(ICONOS_BLOQUES, nombre) && ICONOS_BLOQUES[nombre];          // app.css ensena unos u otros
  if (bloques) { svg.classList.add("con-bloques"); trazo(trazoBloques(bloques, "#"), "ico-bloque"); trazo(trazoBloques(bloques, "+"), "ico-bloque medio"); }
  if (Object.hasOwn(ICONOS_COLOR, nombre)) { svg.classList.add("con-color"); svg.append(HojaIconos.uso(nombre)); }
  return svg;
}
// insignia de icono (cuadrado redondeado con fondo tenue)
const orbe = (nombre, color, grande) => el("span", { class: `orbe ${color || ""} ${grande ? "grande" : ""}` }, ico(nombre));
// cabecera de tarjeta: titulo a la izquierda, acciones a la derecha (icono y color se ignoran: diseno plano)
const h3 = (icono, color, titulo, ...extra) => el("div", { class: "tarjeta-cab" }, el("h2", {}, titulo), ...extra);
const tarjeta = (icono, color, titulo, ...hijos) => el("section", { class: "tarjeta" }, titulo ? h3(icono, color, titulo) : null, ...hijos);
// Si la accion de un boton tarda (devuelve una promesa), el boton muestra que esta trabajando y no se puede volver a pulsar
// hasta que termine. Detras de una ventana abierta no gira: ahi quien tiene que hacer algo es la persona.
const TRABAJANDO = new Map();     // boton -> temporizador que lo pone a girar
const ventanaAbierta = () => !$("#cubiertaModal").classList.contains("oculto");
function girar(b, si) {
  b.classList.toggle("ocupado", si);
  if (si) b.setAttribute("aria-busy", "true"); else b.removeAttribute("aria-busy");
}
function girarPronto(b) {
  clearTimeout(TRABAJANDO.get(b));
  TRABAJANDO.set(b, setTimeout(() => { if (!ventanaAbierta() || $("#modal").contains(b)) girar(b, true); }, 120));
}
function pausarGiros() { for (const [b, t] of TRABAJANDO) { clearTimeout(t); girar(b, false); } }
function seguirGiros() { for (const b of TRABAJANDO.keys()) girarPronto(b); }
function conEspera(b, fn) {
  if (fn) b.addEventListener("click", async ev => {
    if (TRABAJANDO.has(b)) return;
    const r = fn(ev);
    if (!r || typeof r.then !== "function") return;
    girarPronto(b);
    try { await r; } catch (_) { /* el aviso ya lo muestra quien llama */ }
    finally { clearTimeout(TRABAJANDO.get(b)); TRABAJANDO.delete(b); girar(b, false); }
  });
  return b;
}
// copia al portapapeles y lo dice; si el sistema no deja, pide copiarlo a mano. La promesa da true si se copio
const alPortapapeles = (texto, listo) => Promise.resolve().then(() => navigator.clipboard.writeText(texto))
  .then(() => { if (listo) aviso(listo); return true; }, () => { aviso("No se pudo copiar. Selecciónalo y cópialo a mano.", "mal"); return false; });
const botonIco = (icono, clase, titulo, onclick) => conEspera(el("button", { class: "btn btn-solo " + (clase || ""), type: "button", title: titulo, "aria-label": titulo }, ico(icono)), onclick);
const boton = (texto, icono, clase, onclick) => conEspera(el("button", { class: "btn " + (clase || ""), type: "button" }, icono ? ico(icono) : null, texto), onclick);
// interruptor plano (checkbox con rol de switch)
const interruptor = (encendido, attrs) => el("input", { type: "checkbox", role: "switch", class: "interruptor", checked: !!encendido, ...(attrs || {}) });
// control uniforme estilo "opciones": etiqueta a la izquierda, valor a la derecha, todos del mismo alto
const control = (etiqueta, ctl, tag, clase) => el(tag || "label", { class: "ctl " + (clase || "") }, el("span", { class: "ctl-etq" }, etiqueta), el("span", { class: "ctl-valor" }, ctl));
// tarjeta "Resultado": solo se ve cuando la salida tiene texto
const resultado = salida => el("section", { class: "tarjeta resultado" }, h3(null, null, "Detalles", el("span", { class: "acciones" },
  botonIco("x", "mini gris", "Ocultar resultado", () => { salida.textContent = ""; }))), salida);
const nuevaSalida = () => el("div", { class: "salida", tabindex: "0", role: "group", "aria-label": "Resultado" });
// botones al final de una tarjeta o pantalla: a la derecha y el principal de ultimo, igual que en las ventanas
const pie = (...botones) => el("div", { class: "pie-cat" }, el("span", { class: "espacio" }), ...botones);
// de un grupo de botones, el elegido: se ve (clase) y lo dice el lector de pantalla (aria-pressed)
function marcarUno(caja, elegido) {
  for (const b of caja.querySelectorAll("button")) { b.classList.toggle("activo", b === elegido); b.setAttribute("aria-pressed", String(b === elegido)); }
}
// titulo de columna que ordena la tabla; `orden`: "ascending", "descending" o null
const columna = (texto, numero, orden, alTocar) => el("th", { class: numero ? "num" : null, "aria-sort": orden },
  el("button", { type: "button", class: "th-btn", "data-foco": "columna " + texto, onclick: alTocar }, texto, orden ? ico("abajo", orden === "ascending" ? "arriba" : "") : null));
// dato pequeno (titulo, valor grande, detalle)
const dato = (icono, titulo, valor, sub, ...extra) => el("div", { class: "stat" },
  el("div", { class: "stat-cab" }, ico(icono), el("span", {}, titulo)), el("div", { class: "stat-valor" }, valor), ...extra, sub ? el("div", { class: "stat-det" }, sub) : null);
// fila de pestanas tipo pildora
function pestanas(defs, alElegir, etiqueta, panelDe) {
  const botones = {}, ids = defs.map(d => d[0]);
  const filaT = el("div", { class: "pestanas", role: "tablist", "aria-label": etiqueta }, defs.map(([v, t]) => botones[v] = el("button", {
    type: "button", role: "tab", id: "tab-" + v, class: "pestana", "aria-controls": panelDe ? panelDe(v) : null,
    onclick: () => alElegir(v),
    onkeydown: ev => {
      if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
      const otro = ids[(ids.indexOf(v) + (ev.key === "ArrowRight" ? 1 : ids.length - 1)) % ids.length];
      alElegir(otro); botones[otro].focus(); ev.preventDefault();
    } }, t)));
  filaT.marcar = v => { for (const [k, b] of Object.entries(botones)) { const si = k === v; b.classList.toggle("activo", si); b.setAttribute("aria-selected", String(si)); b.tabIndex = si ? 0 : -1; } };
  return filaT;
}

// lo que sale mientras se lee algo: aparece tarde, para que no se vea ni un instante si la respuesta llega pronto
const leyendo = texto => el("p", { class: "muted se-lee" }, texto);

// ---- tarjetas
const COLORES_AV = ["#2f86c9", "#2f9466", "#b4761c", "#7458c8", "#c2474a", "#23879a", "#a84d86", "#4f6fc4"];
// cabezas de las skins (solo Java; Bedrock empieza con "."): nombre -> data url ("" = sin cabeza) o promesa en camino
const CABEZAS = new Map();
function cabeza(nombre) {
  const k = String(nombre).toLowerCase();
  if (!CABEZAS.has(k)) CABEZAS.set(k, api("/api/cabeza", { nombre }).then(r => { const img = r.img || ""; CABEZAS.set(k, img); return img; })
    .catch(() => { CABEZAS.delete(k); return ""; }));
  return CABEZAS.get(k);
}
const avatar = (nombre, grande) => {
  const crudo = String(nombre || "?"), n = crudo.replace(/^\./, ""); let h = 0; for (const c of n) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const a = el("span", { class: "avatar" + (grande ? " grande" : ""), "aria-hidden": "true" }, n.slice(0, 1).toUpperCase());
  a.style.setProperty("--av", COLORES_AV[h % COLORES_AV.length]);
  if (crudo.startsWith(".") || !/^[A-Za-z0-9_]{1,16}$/.test(crudo)) return a;
  const poner = (img, ya) => {
    if (!img) return;
    const i = el("img", { src: img, alt: "", draggable: "false" });
    a.classList.add("con-cabeza"); if (ya) a.classList.add("lista");
    a.append(i);
    if (!ya) i.decode().catch(() => {}).then(() => requestAnimationFrame(() => a.classList.add("lista")));
  };
  const c = cabeza(crudo);
  if (typeof c === "string") poner(c, true); else c.then(img => poner(img, false));
  return a;
};
// chips que aparecen por primera vez entran con una animacion corta (los que ya estaban no se mueven al refrescar)
const VISTOS = {};
const esNuevo = (grupo, clave) => { const v = VISTOS[grupo] || (VISTOS[grupo] = new Set()); if (v.has(clave)) return false; v.add(clave); return true; };
const chip = (texto, icono, clase) => el("span", { class: "chip " + (clase || "") }, icono ? ico(icono) : null, texto);
const cartas = (lista, vacio, clase) => lista.length ? el("div", { class: "cartas " + (clase || "") }, lista) : vacioBonito(...vacio);
const medidor = (etq, v, max, clase, clave) => el("div", { class: "medidor" }, el("span", { class: "muted peq" }, etq),
  barra(Math.max(0, Math.min(100, (Number(v) || 0) / max * 100)), clase, clave), el("span", { class: "peq num" }, v === null || v === undefined ? "—" : `${num(v)}/${max}`));
function imagenRemota(url, respaldo) {     // icono de Modrinth, pedido al programa (la pagina no carga imagenes de afuera)
  const caja = el("span", { class: "img-remota" }, respaldo);
  if (url) api("/api/imagen", { url }).then(r => { if (r.img) vaciar(caja, el("img", { src: r.img, alt: "", loading: "lazy", class: "aparece" })); }).catch(() => {});
  return caja;
}
const fila = (k, v, clase) => el("div", { class: "fila" }, el("span", { class: "k" }, k), el("span", { class: "v " + (clase || "") }, v ?? "—"));
const num = (v, d = 1) => (v === null || v === undefined || isNaN(v)) ? "—" : Number(v).toFixed(d).replace(/\.0+$/, "");
const mbTxt = v => v === null || v === undefined ? "—" : (v >= 1024 ? num(v / 1024, 2) + " GB" : num(v, 0) + " MB");
function dur(s) {
  if (s === null || s === undefined) return "—";
  s = Math.floor(s); const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s % 60}s`;
}
const color = p => p >= 85 ? "rojo" : p >= 65 ? "naranja" : "";
const BARRAS = new Map();
function barra(p, clase, clave) {     // con clave, la barra anima desde su valor anterior (o desde 0 la primera vez)
  const i = el("i", { p: clave ? (BARRAS.get(clave) ?? 0) : p });
  if (clave) { BARRAS.set(clave, p); requestAnimationFrame(() => requestAnimationFrame(() => i.style.setProperty("--p", Math.max(0, Math.min(100, Number(p) || 0))))); }
  return el("div", { class: "barra-p " + (clase ?? color(p)) }, i);
}
const alerta = (nivel, titulo, detalle, ...extra) => el("div", { class: "alerta " + nivel },
  ico({ CRITICO: "alerta", AVISO: "alerta", INFO: "info", OK: "ok" }[nivel] || "info"),
  el("div", { class: "texto" }, el("div", { class: "alerta-titulo" }, titulo), detalle ? el("div", { class: "muted peq" }, detalle) : null), ...extra);

// ------------------------------------------------------------ errores: que paso y que hacer, sin nada tecnico
// lo que escribe Python o el sistema cuando algo truena; a la persona no le sirve
const TECNICO = /\b\w+(Error|Exception)\b|Traceback|\b(Errno|WinError)\b|\bHTTP \d{3}\b|\b(c[oó]digo|code|respuesta) -?\d+\b|<urlopen|getaddrinfo|Connection (refused|reset)|timed out|\bSSL:/i;
// el mensaje ya dice que hacer
const DICE_QUE_HACER = /\b(prueba|revisa|rev[ií]sal[oa]s?|espera|elige|escribe|escr[ií]bel[oa]s?|usa|toca|cierra|abre|vuelve (a|m[aá]s)|instala|inst[aá]lal[oa]s?|actualiza|actual[ií]zal[oa]|pide|p[ií]del[oa]|haz|hazlo|busca|b[uú]scal[oa]|mira|reinicia|conecta|cambia|acepta|borra|recarga|copia|c[oó]pial[oa]|crea|dale|qu[ií]tal[oa]|desactiva|desact[ií]val[oa]|pon|ponl[oa]|marca|pr[eé]ndel[oa]|agrega|agr[eé]gal[oa]s?|entra con|tiene que|debe|descarga la|anota)\b/i;
const ALGO_SALIO_MAL = "Algo salió mal.";
function sinTecnico(texto) {
  let t = String(texto || "").replace(/\s*\(([^()]*)\)/g, (todo, dentro) => TECNICO.test(dentro) ? "" : todo).trim();
  const donde = t.search(TECNICO);
  if (donde >= 0) {     // "No se pudo leer X: [Errno 5] ..." -> "No se pudo leer X"
    t = t.slice(0, donde); t = t.slice(0, Math.max(t.lastIndexOf(":"), t.lastIndexOf("("), t.lastIndexOf(". ") + 1, 0)).trim();
  }
  if (t.split(/\s+/).length < 3) return ALGO_SALIO_MAL;
  return /[.!?…]$/.test(t) ? t : t + ".";
}
// [que paso, que hacer]: el segundo falta si el mensaje ya lo dice. Se traduce antes de recortar: el diccionario conoce el mensaje entero.
function explicarError(texto) {
  const limpio = sinTecnico(texto), traducido = limpio === ALGO_SALIO_MAL ? limpio : sinTecnico(tr(String(texto)));
  if (limpio === ALGO_SALIO_MAL) return [limpio, "Prueba otra vez. Si sigue igual, arma un reporte en Ayuda."];
  if (DICE_QUE_HACER.test(limpio)) return [traducido];
  return [traducido, /^(No se p|No pud)/.test(limpio) ? "Prueba otra vez." : "Revísalo y prueba otra vez."];
}
const textoError = texto => explicarError(texto).map(tr).join(" ");
// algo de la pantalla que no cargo: que paso y el boton para volver a intentarlo
function noCargo(titulo, error, reintentar) {
  const [paso] = explicarError(error);
  return alerta("AVISO", titulo, paso === ALGO_SALIO_MAL || tr(titulo) + "." === paso ? null : paso, boton("Reintentar", "reiniciar", "mini gris", reintentar));
}

// ------------------------------------------------------------ tema claro / oscuro
const alCambiarTema = [];
function aplicarTema(t) {
  document.body.classList.toggle("oscuro", t === "oscuro");
  localStorage.setItem("tema", t);
  vaciar($("#btnTemaBv"), ico(t === "oscuro" ? "sol" : "luna"));
  alCambiarTema.forEach(f => f(t));
}
const cambiarTema = () => aplicarTema(document.body.classList.contains("oscuro") ? "claro" : "oscuro");
aplicarTema(localStorage.getItem("tema") || "oscuro");
$("#btnTemaBv").addEventListener("click", cambiarTema);

// ------------------------------------------------------------ idioma (ver idiomas.js)
function selectorIdioma() {
  const opciones = [["auto", "Automático"], ...Object.entries(IDIOMAS.nombres)];
  return el("div", { class: "segmentos varios", role: "group", "aria-label": "Idioma" }, opciones.map(([v, t]) => {
    const si = IDIOMAS.preferido === v;
    return el("button", { type: "button", class: "segmento" + (si ? " activo" : ""), "aria-pressed": String(si), lang: v === "auto" ? null : v,
      onclick: () => { if (!si) IDIOMAS.cambiar(v); } }, v === "auto" ? t : el("span", { "data-no-tr": "" }, t));
  }));
}
// en las pantallas de entrada: el idioma de ahora, y al tocarlo salen todos
vaciar($("#btnIdiomaBv"), ico("red"), el("span", { "data-no-tr": "" }, IDIOMAS.nombres[IDIOMAS.actual]));
$("#btnIdiomaBv").addEventListener("click", () => modal("Idioma / Language", selectorIdioma(), [{ texto: "Cerrar", clase: "gris", valor: null }]));

// boton "?" que muestra u oculta un texto de ayuda largo (para que las tarjetas tengan menos texto)
function ayuda(texto, abierta) {
  const p = el("p", { class: "muted peq ayuda-texto" + (abierta ? "" : " oculto") }, texto);
  const b = el("button", { class: "btn-ayuda", type: "button", title: "Ayuda", "aria-label": "Mostrar ayuda", "aria-expanded": String(!!abierta),
    onclick: () => { const ver = p.classList.toggle("oculto"); b.setAttribute("aria-expanded", String(!ver)); b.classList.toggle("activo", !ver); } }, "?");
  return { boton: b, texto: p };
}

// que se sienta como programa y no como pagina web
document.addEventListener("contextmenu", e => { if (!e.target.closest("input, .salida, .cmdbox, .vista-cmd, .mono")) e.preventDefault(); });
document.addEventListener("keydown", e => {
  if ((e.ctrlKey && /^[psufghjo]$/i.test(e.key)) || e.key === "F3" || e.key === "F7") e.preventDefault();
});

// como llaman Minecraft y el programa a los modos, dificultades y tipos de mundo -> como se le dicen a la persona
const DEL_JUEGO = { survival: "Supervivencia", creative: "Creativo", creativo: "Creativo", adventure: "Aventura", aventura: "Aventura",
  spectator: "Espectador", espectador: "Espectador", peaceful: "Pacífico", pacifico: "Pacífico", easy: "Fácil", facil: "Fácil",
  normal: "Normal", hard: "Difícil", dificil: "Difícil", plano: "Plano", grandes: "Biomas grandes", amplificado: "Amplificado" };
const delJuego = v => DEL_JUEGO[String(v).toLowerCase()] || v || "?";

// ------------------------------------------------------------ token y API
let TOKEN = sessionStorage.getItem("t");
const m = location.hash.match(/t=([\w-]+)/);
// p=: seccion al abrir (al volver de "Reiniciar para actualizar" viene en la direccion; si no, la guardada antes de reiniciar)
// h=: lo que se pidio desde el icono junto al reloj. Con PIN la pagina se recarga antes de entrar: se guardan hasta entonces
for (const [clave, forma] of [["alAbrirIr", /[#&]p=([a-z]+(?:\/[a-z]+)?)/], ["alAbrirHacer", /[#&]h=(prender|apagar)/]]) { const v = location.hash.match(forma); if (v) sessionStorage.setItem(clave, v[1]); }
const pagInicial = sessionStorage.getItem("alAbrirIr") || localStorage.getItem("seccionAlVolver") || undefined;
localStorage.removeItem("seccionAlVolver");
if (m) { TOKEN = m[1]; sessionStorage.setItem("t", TOKEN); history.replaceState(null, "", "/"); }

// barra "Aplicando cambios..." mientras el servidor hace un cambio
const Actividad = {
  n: 0, t: null, caja: null,
  empezar() {
    this.n++;
    if (this.n === 1) this.t = setTimeout(() => {
      if (!this.caja) { this.caja = el("div", { class: "actividad", "aria-hidden": "true" }, el("span", { class: "girando" }), el("span", {}, "Aplicando cambios...")); document.body.append(this.caja); }
      this.caja.classList.add("visible");
    }, 250);
  },
  terminar() {
    this.n = Math.max(0, this.n - 1);
    if (!this.n) { clearTimeout(this.t); if (this.caja) this.caja.classList.remove("visible"); }
  }
};
const RUTAS_CAMBIO = /^\/api\/(accion|proyecto\/guardar|pendientes|login|logout)/;
async function api(ruta, cuerpo) {
  const cambio = cuerpo && RUTAS_CAMBIO.test(ruta);
  if (cambio) Actividad.empezar();
  try {
    // si un agente viejo pide la contrasena con un error HTTP, igual se abre el cuadro
    const llamar = c => apiReal(ruta, c).catch(e => { if (cuerpo && e.datos && e.datos.pide_pw_root) return e.datos; throw e; });
    let r = await llamar(cuerpo);
    // La PC del servidor (Linux) pide su contrasena para esta accion: se escribe, se usa en esta sola llamada y se olvida.
    while (cuerpo && r && r.pide_pw_root) {
      const pw = await pedirPwRoot(r.error);
      if (pw === null) return { ok: false, mensaje: "", cancelado: true };
      r = await llamar({ ...cuerpo, pw_root: pw });
    }
    return r;
  } finally { if (cambio) Actividad.terminar(); }
}
async function pedirPwRoot(error) {
  const pw = el("input", { type: "password", autocomplete: "off" });
  pw.addEventListener("keydown", e => { if (e.key === "Enter" && pw.value) $("#modal").cerrar(pw.value); });
  const r = await modal("Contraseña de Linux de la PC del servidor",
    el("div", {}, el("div", { class: "campo" }, el("label", {}, "Contraseña"), pw),
      el("p", { class: "muted peq" }, "Solo se usa para esto y no se guarda."),
      error ? el("div", { class: "error", role: "alert" }, textoError(error)) : null),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Usar esta contraseña", valor: () => pw.value || null }]);
  pw.value = "";
  return r;
}
// Cuanto se espera una respuesta. Lo que se pregunta a cada rato, poco: si la PC del servidor tarda, no se juntan preguntas.
// Lo demas que solo lee, mas que lo que espera servidor.py (300 s). Lo que cambia algo o sube un archivo no se corta: seguiria haciendose sin que nadie lo sepa.
const ESPERA = { seguido: 30000, leer: 330000 };
const LEE_SEGUIDO = new Set(["/api/estado", "/api/despertador", "/api/proyecto", "/api/instalado", "/api/pendientes", "/api/avance", "/api/avisos", "/api/avisos/pc", "/api/avisos/eventos",
  "/api/servidores", "/api/sesion", "/api/ping", "/api/agente/invitacion", "/api/agente/pcs", "/api/agente/bitacora", "/api/registro", "/api/botones"]);
const TARDO = "El servidor tardó demasiado en contestar. Prueba otra vez.";
const NO_CAMBIAN_NADA = new Set(["/api/segundo_plano", "/api/color_ventana"]);          // son de esta ventana: lo que se leyo del servidor sigue valiendo
const limiteDe = (ruta, cuerpo) => LEE_SEGUIDO.has(ruta.split("?")[0]) && !(cuerpo && Object.keys(cuerpo).length) ? ESPERA.seguido : cuerpo ? 0 : ESPERA.leer;
// Una pregunta de cada rato que todavia no contestan no se manda otra vez: las dos reciben la misma respuesta. Tras un cambio si, porque la de antes ya no vale.
const enCamino = new Map();
// Lo ultimo que contesto en las preguntas que comparten varias secciones. Con la PC del servidor lejos o en WiFi cada pregunta tarda: una seccion que se abre
// por primera vez sale con esto al instante y se pone al dia sola (Vistas, en navegacion.js). Cualquier cambio lo borra.
const SOLO_LEEN = /^\/api\/(cabeza|imagen|icono|iconos_mods|roles|reglas|instalado|pendientes|loader|memoria|preparar|datapacks|para_jugar|mods\/novedades|mundos\/(lista|detalle)|tunel\/probar|segundo_plano|color_ventana)$/;
const Recientes = {
  RUTAS: new Set(["/api/jugadores", "/api/mundos", "/api/respaldos", "/api/preparar"]), VALEN_MS: 600000,
  dichas: new Map(), vuelta: 0, usadas: null,
  clave: ruta => JSON.stringify([ruta, servidorAbierto || "", claveAbierta || ""]),
  olvidar() { this.dichas.clear(); this.vuelta++; },
  sirve(ruta, cuerpo) { return this.RUTAS.has(ruta) && !(cuerpo && Object.keys(cuerpo).length); },
  // mientras `leer` no termina, cada pregunta se contesta una vez con lo reciente y se anota en `usadas`
  async prestar(usadas, leer) { this.usadas = usadas; try { return await leer(); } finally { if (this.usadas === usadas) this.usadas = null; } },
  tomar(ruta) {
    const d = this.usadas && !this.usadas.has(ruta) && this.dichas.get(this.clave(ruta));
    if (!d || Date.now() - d.hora > this.VALEN_MS) return null;
    this.usadas.add(ruta);
    return JSON.parse(d.texto);
  },
  async pedir(ruta) {
    const clave = this.clave(ruta), vuelta = this.vuelta, r = await mandarPeticion(ruta, ruta === "/api/preparar" ? {} : undefined);
    if (vuelta === this.vuelta) this.dichas.set(clave, { texto: JSON.stringify(r), hora: Date.now() });          // si algo cambio mientras, ya no vale
    return r;
  },
  // se vuelve a preguntar lo que se uso. true si algo ya no es igual
  async cambiaron(rutas) {
    const vio = [...rutas].map(r => (this.dichas.get(this.clave(r)) || {}).texto);
    const ahora = await Promise.all([...rutas].map(r => this.pedir(r)));
    return ahora.some((r, i) => JSON.stringify(r) !== vio[i]);
  }
};
let cambiosHechos = 0;
async function apiReal(ruta, cuerpo) {
  if (NO_CAMBIAN_NADA.has(ruta)) return mandarPeticion(ruta, cuerpo);
  if (Recientes.sirve(ruta, cuerpo)) return Recientes.tomar(ruta) || Recientes.pedir(ruta);
  if (cuerpo && !SOLO_LEEN.test(ruta)) { Recientes.olvidar(); try { return await preguntar(ruta, cuerpo); } finally { Recientes.olvidar(); } }
  return preguntar(ruta, cuerpo);
}
async function preguntar(ruta, cuerpo) {
  if (limiteDe(ruta, cuerpo) !== ESPERA.seguido) { if (cuerpo) cambiosHechos++; try { return await mandarPeticion(ruta, cuerpo); } finally { if (cuerpo) cambiosHechos++; } }
  const cual = JSON.stringify([ruta, cuerpo || null, servidorAbierto || "", cambiosHechos]);
  if (enCamino.has(cual)) return structuredClone(await enCamino.get(cual));
  const p = mandarPeticion(ruta, cuerpo).finally(() => enCamino.delete(cual));
  enCamino.set(cual, p);
  return p;
}
async function mandarPeticion(ruta, cuerpo) {
  const op = { method: cuerpo ? "POST" : "GET", headers: { "X-Token": TOKEN || "", ...(servidorAbierto ? { "X-Servidor": servidorAbierto } : {}) } };
  if (cuerpo instanceof Blob) { op.headers["Content-Type"] = "application/octet-stream"; op.body = cuerpo; }          // un archivo va tal cual
  else if (cuerpo) { op.headers["Content-Type"] = "application/json"; op.body = JSON.stringify(cuerpo); }
  const limite = limiteDe(ruta, cuerpo), corte = new AbortController(), t = limite ? setTimeout(() => corte.abort(), limite) : 0;
  op.signal = corte.signal;
  let r, j;
  try {
    r = await fetch(ruta, op);
    j = await r.json().catch(() => ({}));          // con el mismo limite: puede contestar y quedarse a medias
  } catch { if (!corte.signal.aborted) throw new Error("El programa se cerró. Vuelve a abrir BlockDeck."); }
  finally { clearTimeout(t); }
  if (corte.signal.aborted) throw Object.assign(new Error(TARDO), { tardo: true });
  servidorVisto = r.headers.get("X-Servidor") || servidorVisto;
  if (r.status === 409 && j.error === "otro_servidor") { otroServidor(); throw new Error("Se abrió otro servidor."); }
  if (r.status === 423) { Pin.pedir(); throw new Error("Escribe tu PIN."); }
  if (r.status === 401 && j.error === "sin_sesion") { if (sesionActiva) sesionTerminada("La sesión se cerró. Vuelve a entrar."); throw new Error("Sin sesion"); }
  if (r.status === 401 && j.error === "sin_acceso") { if (j.motivo !== "espera") sinAcceso(j.motivo); throw Object.assign(new Error("Sin sesion"), { datos: j }); }
  if (!r.ok) throw Object.assign(new Error(j.error || `No se pudo. Prueba otra vez (respuesta ${r.status}).`), { datos: j, codigo: r.status });
  return j;
}
// la PC del servidor le quito el acceso a esta PC, o lo puso en pausa: volver al inicio (con "Tus servidores")
let agenteEnCurso = null;     // la PC con codigo que se esta abriendo o esta abierta (para decir cual en "Ya no tienes acceso")
function sinAcceso(motivo) {
  if (sinAcceso.yendo) return;
  sinAcceso.yendo = true; sesionActiva = false; clearTimeout(reloj);
  const ag = agenteEnCurso;
  const cual = (ag && ag.nombre) || "esa PC";
  if (motivo === "pausa") mostrarBienvenida(`Tu acceso a ${cual} está en pausa. Pregúntale al dueño del servidor.`, { nivel: "INFO" });
  else if (motivo === "vencida") mostrarBienvenida(`Tu acceso a ${cual} se terminó. Pídele otra invitación al dueño.`, { nivel: "INFO" });
  else if (motivo === "rechazada") mostrarBienvenida(`No te aceptaron en ${cual}. Pídele otra invitación al dueño.`);
  else if (ag && ag.id) mostrarBienvenida(`Ya no tienes acceso a ${ag.nombre || "esta PC"}`, { texto: "Olvidar esta PC", id: ag.id, alClic: () => olvidarDelInicio(ag.id, ag.nombre) });
  else mostrarBienvenida("Ya no tienes acceso a esta PC");
  sinAcceso.yendo = false;
}

// Los buenos se van solos. Los malos se quedan hasta que la persona los cierra, y siempre dicen que hacer.
const AVISO_BIEN_MS = 4000;
function aviso(texto, tipo = "bien", reintentar = null) {
  if (tipo !== "mal") {
    const a = el("div", { class: `aviso ${tipo}` }, ico("ok"), el("div", { class: "aviso-txt" }, texto));
    $("#avisos").append(a);
    setTimeout(() => cerrarAviso(a), AVISO_BIEN_MS);
    return a;
  }
  for (const otro of [...$("#avisos").children]) if (otro.dataset.mensaje === String(texto)) otro.remove();     // el mismo otra vez: uno solo
  const [paso, hacer] = explicarError(texto);
  const a = el("div", { class: "aviso mal", role: "alert", "data-mensaje": String(texto) },
    ico("alerta"), el("div", { class: "aviso-txt" }, paso, hacer && !reintentar ? [" ", hacer] : null),
    reintentar ? boton("Reintentar", "reiniciar", "mini gris", () => { cerrarAviso(a); return reintentar(); }) : null,
    botonIco("x", "mini gris", "Cerrar aviso", () => cerrarAviso(a)));
  a.addEventListener("focusin", e => { if (!a.contains(e.relatedTarget)) a.antes = e.relatedTarget; });
  a.addEventListener("keydown", e => { if (e.key === "Escape") { e.stopPropagation(); cerrarAviso(a); } });
  $("#avisos").append(a);
  a.scrollIntoView({ block: "nearest" });
  return a;
}
function cerrarAviso(a) {
  if (!a.isConnected || a.classList.contains("saliendo")) return;
  if (a.contains(document.activeElement)) {     // que el foco no se pierda: a donde estaba, o al aviso que queda
    const queda = [...$("#avisos").children].find(o => o !== a && o.matches(".mal:not(.saliendo)"));
    const destino = a.antes && a.antes.isConnected ? a.antes : queda ? $("button", queda) : $("#menu .activo");
    if (destino) destino.focus();
  }
  a.classList.add("saliendo"); setTimeout(() => a.remove(), 200);
}

async function hacer(datos, exito) {
  try {
    const r = await api("/api/accion", datos);
    if (r.cancelado) return r;
    if (r.ok) aviso(exito || r.mensaje || "Listo."); else aviso(r.mensaje || "No se pudo. Prueba otra vez.", "mal");
    if (r.ok) refrescarPronto();
    return r;
  } catch (e) { aviso(e.message, "mal"); return { ok: false, mensaje: e.message }; }
}

// tras un cambio, volver a leer la pagina enseguida (sin esperar al refresco automatico)
function refrescarPronto() {
  clearTimeout(refrescarPronto.t);
  refrescarPronto.t = setTimeout(() => {
    const p = PAGINAS[actual];
    if (p && p.cargar && actual !== "ajustes") p.cargar().catch(() => {});
    if (actual !== "inicio" && PAGINAS.inicio) PAGINAS.inicio.cargar().catch(() => {});
  }, 800);
}

// ------------------------------------------------------------ ventanas propias
// Mientras hay una ventana, lo de atras no se toca ni con el teclado (los avisos si). Al cerrarla el foco vuelve a donde estaba.
const detras = quieto => { for (const e of document.querySelectorAll("#app, .pantalla-login, #entradaMarco")) e.inert = quieto; };
function volverDeVentana({ antes, foco }) {
  detras(false);
  if (antes && antes !== document.body) antes.focus({ preventScroll: true });
  if (antes === document.activeElement && antes !== document.body || devolverFoco(document, foco)) return;
  const m = $("#menu .activo");
  ponerFoco(m && m.checkVisibility() ? m : tituloVisible());
}
// une cada etiqueta con su campo, o con su grupo de botones
let nCampo = 0;
function etiquetar(raiz) {
  for (const l of raiz.querySelectorAll(".campo > label:not([for])")) {
    const de = l.nextElementSibling, id = `campo${++nCampo}`;
    if (!de) continue;
    if (de.matches("input, select, textarea")) { de.id = de.id || id; l.htmlFor = de.id; }
    else { l.id = id; de.setAttribute("role", "group"); de.setAttribute("aria-labelledby", id); }
  }
}
function enfocarVentana(caja) {
  const campo = caja.querySelector("input, select"), bs = [...caja.querySelectorAll(".botones .btn")], ultimo = bs[bs.length - 1];
  const destino = campo || (ultimo && ultimo.classList.contains("rojo") ? bs[0] : ultimo);      // un Enter de mas no borra ni apaga nada
  if (destino) destino.focus({ preventScroll: true });
  caja.scrollTop = 0;
}
// `revisar` de un boton: devuelve [campo, que esta mal] y la ventana sigue abierta con lo escrito. Si guarda ahi mismo puede ser una promesa
function modal(titulo, cuerpo, botones) {
  return new Promise(res => {
    const cub = $("#cubiertaModal"), caja = $("#modal");
    if (caja.soltar) caja.soltar();          // se abre encima de otra: la de abajo queda cancelada
    if (!ventanaAbierta()) caja.vuelve = { antes: document.activeElement, foco: recordarFoco(document) };
    const turno = caja.turno = (caja.turno || 0) + 1;
    const ocultar = () => { if (caja.turno === turno) { cub.classList.add("oculto"); cub.classList.remove("cerrando"); seguirGiros(); } };
    // cada ventana se contesta una sola vez, y solo ella: una respuesta que llega tarde no acepta la que este abierta ahora
    let viva = true;
    const contestar = v => { viva = false; caja.soltar = null; document.removeEventListener("keydown", tecla); res(v); };
    const cerrar = v => {
      if (!viva) return;
      volverDeVentana(caja.vuelve); contestar(v);
      if (menosMovimiento()) return ocultar();
      cub.classList.add("cerrando");
      setTimeout(ocultar, 130);
    };
    const tecla = e => { if (e.key === "Escape") cerrar(null); };
    document.addEventListener("keydown", tecla);
    caja.cerrar = cerrar; caja.soltar = () => contestar(null);
    vaciar(caja, el("h2", { id: "modalTitulo" }, titulo), cuerpo,
      el("div", { class: "botones" }, botones.map(b => {
        const seguir = mal => { if (!viva) return; if (mal) errorCampo(...mal); else cerrar(b.valor === undefined ? true : (typeof b.valor === "function" ? b.valor() : b.valor)); };
        return conEspera(el("button", { class: "btn " + (b.clase || ""), type: "button" }, b.icono ? ico(b.icono) : null, b.texto), () => {
          const mal = b.revisar && b.revisar();
          return mal && mal.then ? mal.then(seguir) : seguir(mal);
        });
      })));
    etiquetar(caja);
    cub.classList.remove("oculto", "cerrando"); pausarGiros(); detras(true);
    animarEntrada(caja, "entra-modal");
    enfocarVentana(caja);
  });
}
// el boton dice lo que hace: lo mismo que el titulo, o `accion` si el titulo no es una accion
const confirmar = (titulo, texto, peligro, accion = titulo) => modal([orbe(peligro ? "alerta" : "info", peligro ? "rojo" : ""), titulo], el("p", {}, texto),
  [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: accion, clase: peligro ? "rojo" : "", valor: true }]);
// un Enter en el ultimo campo es lo mismo que tocar el boton principal
const aceptarVentana = () => $("#modal .botones .btn:last-child").click();
// `malo`: de lo escrito, que esta mal ("" si nada)
async function pedir(titulo, etiqueta, valor = "", ayuda = "", accion = "Guardar", malo = () => "") {
  const inp = el("input", { type: "text", value: valor });
  inp.addEventListener("keydown", e => { if (e.key === "Enter") aceptarVentana(); });
  const r = await modal(titulo, el("div", {}, el("div", { class: "campo" }, el("label", {}, etiqueta), inp), ayuda ? el("p", { class: "muted peq" }, ayuda) : null),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: accion, valor: () => inp.value, revisar: () => { const mal = malo(inp.value.trim()); return mal && [inp, mal]; } }]);
  return r === null ? null : String(r).trim();
}

// ------------------------------------------------------------ graficas pequenas
function spark(valores, max, verde) {
  const W = 300, H = 56, svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "spark" + (verde ? " verde" : ""));
  const id = "chispa-" + (verde ? "verde" : "azul");          // siempre el mismo: con uno nuevo cada vez, repintar() nunca la veria igual
  const defs = document.createElementNS(NS, "defs"), g = document.createElementNS(NS, "linearGradient");
  g.setAttribute("id", id); g.setAttribute("x1", "0"); g.setAttribute("y1", "0"); g.setAttribute("x2", "0"); g.setAttribute("y2", "1");
  for (const [o, c] of [["0", verde ? "rgba(90,200,70,.45)" : "rgba(40,170,240,.45)"], ["1", "rgba(255,255,255,0)"]]) {
    const s = document.createElementNS(NS, "stop"); s.setAttribute("offset", o); s.setAttribute("stop-color", c); g.append(s);
  }
  defs.append(g); svg.append(defs);
  if (valores.length > 1) {
    const mx = max || Math.max(...valores, 1), paso = W / (valores.length - 1);
    const pts = valores.map((v, i) => [i * paso, H - 3 - (Math.min(v, mx) / mx) * (H - 6)]);
    const d = "M" + pts.map(p => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" L");
    const area = document.createElementNS(NS, "path"); area.setAttribute("d", d + ` L${W},${H} L0,${H} Z`); area.setAttribute("fill", `url(#${id})`);
    const lin = document.createElementNS(NS, "path"); lin.setAttribute("d", d); lin.setAttribute("class", "linea");
    svg.append(area, lin);
  }
  return svg;
}
