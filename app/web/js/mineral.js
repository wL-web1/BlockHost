/* El mineral de Inicio: un bloque de 12 x 12 que dice el estado de la conexion con el servidor. Solo se usa para eso; la
   identidad de BlockDeck es su logo. Tambien van aqui las barritas de cada medida. Los colores salen de app.css (--veta, --piedra-N). */
"use strict";

// l y d: el borde con luz y con sombra; b y m: piedra; o y H: la veta y su brillo; g: la grieta
const BLOQUES = {
  vetas: ["llllllllllll", "lbbbmbbbbbmd", "lbHoobbbbbbd", "lbooobbHobbd", "lbbobbboobbd", "lmbbbbbbbbbd", "lbbbbmbbbbmd", "lbHobbbbHobd", "lboobbbooobd", "lbbbbmbboobd", "lbmbbbbbbbbd", "dddddddddddd"],
  roto: ["llllllllllll", "lbbbmbgbbbmd", "lbHoobgbbbbd", "lbooogbHobbd", "lbboggboobbd", "lmbbgbbbbbbd", "lbbgbgbbbbmd", "lbHobbggHobd", "lboobbbgogbd", "lbbbbmbgoobd", "lbmbbbbbgbbd", "dddddddddddd"],
  piedra: ["llllllllllll", "lbbbmbbbbbmd", "lbbbmbbbbbbd", "lbbmbbbbbbbd", "lbbbbbbbmbbd", "lmbbbbbbbbbd", "lbbbbmbbbbmd", "lbmbbbbbmbbd", "lbbbbbbmbbbd", "lbbbbmbbbmbd", "lbmbbbbbbbbd", "dddddddddddd"],
};
const BLOQUE_DE = { linea: "vetas", lento: "vetas", iniciando: "vetas", despertando: "vetas", durmiendo: "vetas", caido: "roto", apagado: "piedra" };      // lo demas: solo el contorno
const nodoSVG = (nombre, datos) => { const n = document.createElementNS(NS, nombre); for (const [k, v] of Object.entries(datos)) n.setAttribute(k, v); return n; };

function mineral(estado) {
  const svg = nodoSVG("svg", { viewBox: "0 0 12 12", class: "mineral", "data-estado": estado, "aria-hidden": "true" }), filas = BLOQUES[BLOQUE_DE[estado]], tiras = {};
  if (!filas) { for (const [i, n] of [[.5, 11], [3.5, 5]]) svg.append(nodoSVG("rect", { class: "min-hueco", x: i, y: i, width: n, height: n })); return svg; }
  filas.forEach((fila, y) => [...fila].forEach((c, x) => { tiras[c] = (tiras[c] || "") + `M${x} ${y}h1v1h-1z`; }));
  for (const [c, d] of Object.entries(tiras)) svg.append(nodoSVG("path", { class: "min-" + c, d }));
  return svg;
}

// las ultimas lecturas de una medida (0 a 100); la de ahora, en color
const GRAFICA_BARRAS = 24, GRAFICA_ALTO = 34;
function barritas(valores) {
  const svg = nodoSVG("svg", { viewBox: `0 0 ${GRAFICA_BARRAS * 10} ${GRAFICA_ALTO}`, preserveAspectRatio: "none", class: "barritas", "aria-hidden": "true" }), v = valores.slice(-GRAFICA_BARRAS);
  v.forEach((n, i) => {
    const alto = Math.max(1, Math.min(100, n) / 100 * GRAFICA_ALTO);
    svg.append(nodoSVG("rect", { class: i === v.length - 1 ? "ya" : "", x: (GRAFICA_BARRAS - v.length + i) * 10, y: GRAFICA_ALTO - alto, width: 8, height: alto }));
  });
  return svg;
}
// las dos formas de ver una medida: sus ultimas lecturas o una barra. app.css ensena la que la persona eligio
const conBarra = (historia, ahora, id) => [barritas(historia), barra(ahora, undefined, id)];
const medida = (nombre, valor, unidad, detalle, grafica, nivel) => el("div", { class: "stat " + (nivel || "") }, el("div", { class: "stat-cab" }, nombre),
  el("div", { class: "stat-valor" }, el("span", {}, valor), unidad ? el("i", {}, unidad) : null), el("div", { class: "stat-det" }, detalle), grafica);
