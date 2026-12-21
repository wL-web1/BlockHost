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
function vaciar(e, ...hijos) {
  const foco = recordarFoco(e);
  e.replaceChildren(...hijos.flat(Infinity).filter(h => h !== null && h !== undefined && h !== false));
  if (foco && !e.contains(document.activeElement) && !devolverFoco(e, foco)) dejarFocoCerca(e, foco.lugar);
  return e;
}

// ------------------------------------------------------------ iconos (SVG propios, sin emojis)
const ICONOS = {
  corazon: ["M12 20.5S3.5 15.3 3.5 9.2A4.6 4.6 0 0 1 12 6.6a4.6 4.6 0 0 1 8.5 2.6c0 6.1-8.5 11.3-8.5 11.3z"],
  estrella: ["M12 3.2l2.7 5.6 6.1.8-4.5 4.3 1.1 6.1-5.4-3-5.4 3 1.1-6.1L3.2 9.6l6.1-.8z"],
  inicio: ["M3 11l9-8 9 8", "M5 10v10h14V10", "M10 20v-6h4v6"],
  jugadores: ["M9 4.5a3.5 3.5 0 1 1 0 7a3.5 3.5 0 1 1 0-7z", "M2 20c0-3.5 3-6 7-6s7 2.5 7 6", "M16 4.6a3.5 3.5 0 0 1 0 6.8", "M18 14.3c2.3.7 4 2.8 4 5.7"],
  usuario: ["M12 4a4 4 0 1 1 0 8a4 4 0 1 1 0-8z", "M4 21c0-4 3.6-7 8-7s8 3 8 7"],
  deshacer: ["M9 14L4 9l5-5", "M4 9h11a5 5 0 0 1 0 10h-3"],
  rehacer: ["M15 14l5-5-5-5", "M20 9H9a5 5 0 0 0 0 10h3"],
  tareas: ["M3 12h4l3-8 4 16 3-8h4"],
  seguridad: ["M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z", "M9 12l2 2 4-4"],
  proyecto: ["M4 19.5A2.5 2.5 0 0 1 6.5 17H20V2H6.5A2.5 2.5 0 0 0 4 4.5z", "M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"],
  cpu: ["M7 7h10v10H7z", "M10 10h4v4h-4z", "M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"],
  ram: ["M3 7h18v10H3z", "M7 17v3M12 17v3M17 17v3", "M7 10v4M11 10v4M15 10v4"],
  temp: ["M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0z", "M12 10v6"],
  disco: ["M3 13h18v7H3z", "M5 13l3-8h8l3 8", "M7 16.5h.01M11 16.5h.01"],
  juego: ["M6 8h12a4 4 0 0 1 4 4v1a4 4 0 0 1-7 2.6L14 15h-4l-1 .6A4 4 0 0 1 2 13v-1a4 4 0 0 1 4-4z", "M7 10.5v3.5M5.25 12.25h3.5", "M16 11.5h.01M18 13.5h.01"],
  servidor: ["M3 4h18v7H3z", "M3 13h18v7H3z", "M7 7.5h.01M7 16.5h.01"],
  red: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M3 12h18", "M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9z"],
  grafica: ["M3 17l6-6 4 4 8-8", "M15 7h6v6"],
  campana: ["M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z", "M10 21h4"],
  nube: ["M7 18a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18 9.5a4.3 4.3 0 0 1-.5 8.5z"],
  usb: ["M8 9h8v9a3 3 0 0 1-3 3h-2a3 3 0 0 1-3-3z", "M9.5 9V3h5v6", "M11.5 5.5h1"],
  guardar: ["M5 3h11l3 3v15H5z", "M8 3v5h7V3", "M8 21v-7h8v7"],
  mensaje: ["M4 5h16v11H9l-5 4z"],
  tp: ["M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z", "M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"],
  salir: ["M9 4H5v16h4", "M15 8l4 4-4 4", "M19 12H9"],
  buscar: ["M11 4a7 7 0 1 1 0 14a7 7 0 1 1 0-14z", "M16 16l5 5"],
  lista: ["M8 6h13M8 12h13M8 18h13", "M3.5 6h.01M3.5 12h.01M3.5 18h.01"],
  consola: ["M3 4h18v16H3z", "M7 9l3 3-3 3", "M12 15h5"],
  llave: ["M7 12a4 4 0 1 1 0 8a4 4 0 1 1 0-8z", "M10 15L20 5", "M16 9l3 3", "M14 11l2 2"],
  candado: ["M5 11h14v10H5z", "M8 11V7a4 4 0 0 1 8 0v4"],
  registro: ["M6 2h9l5 5v15H6z", "M14 2v6h6", "M9 13h7M9 17h7"],
  check: ["M5 12l5 5L20 7"],
  cubo: ["M12 2l9 5v10l-9 5-9-5V7z", "M3 7l9 5 9-5", "M12 12v10"],
  reloj: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M12 7v5l3 2"],
  copiar: ["M8 8h12v12H8z", "M4 16V4h12"],
  carpeta: ["M3 6h6l2 2h10v11H3z"],
  capas: ["M12 3l9 5-9 5-9-5z", "M3 13l9 5 9-5"],
  energia: ["M12 3v9", "M6.3 6.3a8 8 0 1 0 11.4 0"],
  reiniciar: ["M20 11a8 8 0 1 0-2.3 5.7", "M20 4v7h-7"],
  play: ["M7 4l13 8-13 8z"],
  pausa: ["M7 4h4v16H7z", "M13 4h4v16h-4z"],
  stop: ["M6 6h12v12H6z"],
  basura: ["M4 7h16", "M9 7V4h6v3", "M6 7l1 14h10l1-14", "M10 11v6M14 11v6"],
  mas: ["M12 5v14M5 12h14"],
  lapiz: ["M4 20h4L19 9l-4-4L4 16z", "M13.5 6.5l4 4"],
  luna: ["M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"],
  sol: ["M12 8a4 4 0 1 1 0 8a4 4 0 1 1 0-8z", "M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"],
  varita: ["M4 20L15 9", "M13 7l4 4", "M18 3v3M16.5 4.5h3M20 9v2M19 10h2M10 3v2M9 4h2"],
  alerta: ["M12 3l10 18H2z", "M12 10v4", "M12 17.5h.01"],
  info: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M12 11v5", "M12 8h.01"],
  ok: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M8 12l3 3 5-6"],
  enlace: ["M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1", "M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"],
  trofeo: ["M8 4h8v5a4 4 0 0 1-8 0z", "M8 6H4a3 3 0 0 0 4 4", "M16 6h4a3 3 0 0 1-4 4", "M12 13v4", "M8 21h8M9 17h6"],
  pin: ["M12 21s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12z", "M12 7a2 2 0 1 1 0 4a2 2 0 1 1 0-4z"],
  monitor: ["M3 4h18v12H3z", "M8 21h8M12 16v5"],
  flecha: ["M5 12h14", "M13 6l6 6-6 6"],
  abajo: ["M6 9l6 6 6-6"],
  arriba: ["M6 15l6-6 6 6"],
  descarga: ["M12 3v12", "M7 10l5 5 5-5", "M4 21h16"],
  enviar: ["M4 12l16-8-6 16-2-7z"],
  puerta: ["M5 21V3h11v18", "M16 21h3", "M12 12h.01"],
  historial: ["M3 12a9 9 0 1 0 3-6.7", "M3 4v5h5", "M12 8v4l3 2"],
  engranaje: ["M12 9a3 3 0 1 1 0 6a3 3 0 1 1 0-6z", "M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"],
  x: ["M6 6l12 12M18 6L6 18"],
  volver: ["M19 12H5", "M11 18l-6-6 6-6"],
  pincel: ["M14.5 4.5l5 5L10 19l-5 1 1-5z", "M12.5 6.5l5 5", "M4 21c1.5-1.5 3-1.2 3-3"],
  pcs: ["M2 5h13v9H2z", "M6 18h5M8.5 14v4", "M18 8h4v12h-4z", "M20 16.5h.01"],
  ayuda: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M9.6 9.3a2.5 2.5 0 1 1 3.6 2.3c-.7.4-1.2.9-1.2 1.7v.4", "M12 17h.01"],
};
function ico(nombre, clase) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "icono " + (clase || ""));
  svg.setAttribute("aria-hidden", "true");
  for (const d of ICONOS[nombre] || ICONOS.info) { const p = document.createElementNS(NS, "path"); p.setAttribute("d", d); svg.append(p); }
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
const pagInicial = (location.hash.match(/p=([a-z]+(?:\/[a-z]+)?)/) || [])[1] || localStorage.getItem("seccionAlVolver") || undefined;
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
async function apiReal(ruta, cuerpo) {
  const op = { method: cuerpo ? "POST" : "GET", headers: { "X-Token": TOKEN || "", ...(servidorAbierto ? { "X-Servidor": servidorAbierto } : {}) } };
  if (cuerpo instanceof Blob) { op.headers["Content-Type"] = "application/octet-stream"; op.body = cuerpo; }          // un archivo va tal cual
  else if (cuerpo) { op.headers["Content-Type"] = "application/json"; op.body = JSON.stringify(cuerpo); }
  let r;
  try { r = await fetch(ruta, op); } catch { throw new Error("El programa se cerró. Vuelve a abrir BlockHost."); }
  servidorVisto = r.headers.get("X-Servidor") || servidorVisto;
  const j = await r.json().catch(() => ({}));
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
// `revisar` de un boton: devuelve [campo, que esta mal] y la ventana sigue abierta con lo escrito
function modal(titulo, cuerpo, botones) {
  return new Promise(res => {
    const cub = $("#cubiertaModal"), caja = $("#modal");
    if (!ventanaAbierta()) caja.vuelve = { antes: document.activeElement, foco: recordarFoco(document) };
    const turno = caja.turno = (caja.turno || 0) + 1;
    const ocultar = () => { if (caja.turno === turno) { cub.classList.add("oculto"); cub.classList.remove("cerrando"); seguirGiros(); } };
    const cerrar = v => {
      document.removeEventListener("keydown", tecla); volverDeVentana(caja.vuelve); res(v);
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) return ocultar();
      cub.classList.add("cerrando");
      setTimeout(ocultar, 130);
    };
    const tecla = e => { if (e.key === "Escape") cerrar(null); };
    document.addEventListener("keydown", tecla);
    caja.cerrar = cerrar;
    vaciar(caja, el("h2", { id: "modalTitulo" }, titulo), cuerpo,
      el("div", { class: "botones" }, botones.map(b => el("button", { class: "btn " + (b.clase || ""), type: "button",
        onclick: () => { const mal = b.revisar && b.revisar(); if (mal) errorCampo(...mal); else cerrar(b.valor === undefined ? true : (typeof b.valor === "function" ? b.valor() : b.valor)); } }, b.icono ? ico(b.icono) : null, b.texto))));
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
  const id = "g" + Math.random().toString(36).slice(2);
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
