/* BlockHost - interfaz. Todo el texto se inserta con textContent (nunca innerHTML con datos). */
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
const vaciar = (e, ...hijos) => { e.replaceChildren(...hijos.flat(Infinity).filter(h => h !== null && h !== undefined && h !== false)); return e; };

// ------------------------------------------------------------ iconos (SVG propios, sin emojis)
const ICONOS = {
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
const h3 = (icono, color, titulo, ...extra) => el("div", { class: "tarjeta-cab" }, el("h3", {}, titulo), ...extra);
const tarjeta = (icono, color, titulo, ...hijos) => el("section", { class: "tarjeta" }, titulo ? h3(icono, color, titulo) : null, ...hijos);
// Si la accion de un boton tarda (devuelve una promesa), el boton muestra que esta trabajando
// y no se puede volver a pulsar hasta que termine.
function conEspera(b, fn) {
  if (fn) b.addEventListener("click", async ev => {
    if (b.classList.contains("ocupado")) return;
    const r = fn(ev);
    if (!r || typeof r.then !== "function") return;
    const t = setTimeout(() => { b.classList.add("ocupado"); b.setAttribute("aria-busy", "true"); }, 120);
    try { await r; } catch (_) { /* el aviso ya lo muestra quien llama */ }
    finally { clearTimeout(t); b.classList.remove("ocupado"); b.removeAttribute("aria-busy"); }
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
const resultado = salida => el("section", { class: "tarjeta resultado" }, h3(null, null, "Resultado", el("span", { class: "acciones" },
  botonIco("x", "mini gris", "Ocultar resultado", () => { salida.textContent = ""; }))), salida);
const nuevaSalida = () => el("div", { class: "salida" });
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
const vacioBonito = (icono, titulo, texto, ...extra) => el("div", { class: "vacio" }, orbe(icono, "gris", true), el("b", {}, titulo), texto ? el("span", { class: "muted peq" }, texto) : null, ...extra);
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
// cada idioma se nombra en su propio idioma, asi quien no entiende el actual reconoce el suyo
const NOMBRES_IDIOMA = { es: "Español", en: "English" };
(() => {     // en las pantallas de entrada: un boton para pasar al otro idioma
  const otro = IDIOMAS.actual === "es" ? "en" : "es";
  const b = $("#btnIdiomaBv");
  b.setAttribute("lang", otro);
  vaciar(b, ico("red"), el("span", { "data-no-tr": "" }, NOMBRES_IDIOMA[otro]));
  b.addEventListener("click", () => IDIOMAS.cambiar(otro));
})();
function selectorIdioma() {
  const opciones = [["auto", "Automático"], ["es", NOMBRES_IDIOMA.es], ["en", NOMBRES_IDIOMA.en]];
  return el("div", { class: "segmentos", role: "group", "aria-label": "Idioma" }, opciones.map(([v, t]) => {
    const si = IDIOMAS.preferido === v;
    return el("button", { type: "button", class: "segmento" + (si ? " activo" : ""), "aria-pressed": String(si), lang: v === "auto" ? null : v,
      onclick: () => { if (!si) IDIOMAS.cambiar(v); } }, v === "auto" ? t : el("span", { "data-no-tr": "" }, t));
  }));
}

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

// ------------------------------------------------------------ token y API
let TOKEN = sessionStorage.getItem("t");
const m = location.hash.match(/t=([\w-]+)/);
// p=: seccion al abrir (al volver de "Reiniciar para actualizar" viene en la direccion; si no, la guardada antes de reiniciar)
const pagInicial = (location.hash.match(/p=([a-z]+(?:\/[a-z]+)?)/) || [])[1] || localStorage.getItem("seccionAlVolver") || undefined;
localStorage.removeItem("seccionAlVolver");
if (m) { TOKEN = m[1]; sessionStorage.setItem("t", TOKEN); history.replaceState(null, "", "/"); }

// barra "Trabajando..." mientras el servidor hace un cambio
const Actividad = {
  n: 0, t: null, caja: null,
  empezar() {
    this.n++;
    if (this.n === 1) this.t = setTimeout(() => {
      if (!this.caja) { this.caja = el("div", { class: "actividad", role: "status", "aria-live": "polite" }, el("span", { class: "girando" }), el("span", {}, "Aplicando cambios...")); document.body.append(this.caja); }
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
      error ? el("div", { class: "error", role: "alert" }, error) : null),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Seguir", valor: () => pw.value || null }]);
  pw.value = "";
  return r;
}
async function apiReal(ruta, cuerpo) {
  const op = { method: cuerpo ? "POST" : "GET", headers: { "X-Token": TOKEN || "" } };
  if (cuerpo) { op.headers["Content-Type"] = "application/json"; op.body = JSON.stringify(cuerpo); }
  let r;
  try { r = await fetch(ruta, op); } catch { throw new Error("El programa se cerró. Vuelve a abrir BlockHost."); }
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && j.error === "sin_sesion") { if (sesionActiva) sesionTerminada("La sesión se cerró. Vuelve a entrar."); throw new Error("Sin sesion"); }
  if (r.status === 401 && j.error === "sin_acceso") { sinAcceso(); throw Object.assign(new Error("Sin sesion"), { datos: j }); }
  if (!r.ok) throw Object.assign(new Error(j.error || `Error ${r.status}`), { datos: j });
  return j;
}
// la PC del servidor le quito el acceso a esta PC: volver al inicio (con "Tus servidores")
let agenteEnCurso = null;     // la PC con codigo que se esta abriendo o esta abierta (para decir cual en "Ya no tienes acceso")
function sinAcceso() {
  if (sinAcceso.yendo) return;
  sinAcceso.yendo = true; sesionActiva = false; clearTimeout(reloj);
  const ag = agenteEnCurso;
  if (ag && ag.id) mostrarBienvenida(`Ya no tienes acceso a ${ag.nombre || "esta PC"}`, { texto: "Olvidar esta PC", id: ag.id, alClic: () => olvidarDelInicio(ag.id, ag.nombre) });
  else mostrarBienvenida("Ya no tienes acceso a esta PC");
  sinAcceso.yendo = false;
}

function aviso(texto, tipo = "bien") {
  const a = el("div", { class: `aviso ${tipo}` }, texto);
  $("#avisos").append(a);
  setTimeout(() => { a.classList.add("saliendo"); setTimeout(() => a.remove(), 200); }, tipo === "mal" ? 7000 : 4000);
}

async function hacer(datos, exito) {
  try {
    const r = await api("/api/accion", datos);
    if (r.cancelado) return r;
    if (r.ok) aviso(exito || r.mensaje || "Hecho."); else aviso(r.mensaje || "No se pudo.", "mal");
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
function modal(titulo, cuerpo, botones) {
  return new Promise(res => {
    const cub = $("#cubiertaModal"), caja = $("#modal");
    const turno = caja.turno = (caja.turno || 0) + 1;
    const cerrar = v => {
      document.removeEventListener("keydown", tecla); res(v);
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) return cub.classList.add("oculto");
      cub.classList.add("cerrando");
      setTimeout(() => { if (caja.turno === turno) { cub.classList.add("oculto"); cub.classList.remove("cerrando"); } }, 130);
    };
    const tecla = e => { if (e.key === "Escape") cerrar(null); };
    document.addEventListener("keydown", tecla);
    caja.cerrar = cerrar;
    vaciar(caja, el("h3", {}, titulo), cuerpo,
      el("div", { class: "botones" }, botones.map(b => el("button", { class: "btn " + (b.clase || ""), type: "button",
        onclick: () => cerrar(b.valor === undefined ? true : (typeof b.valor === "function" ? b.valor() : b.valor)) }, b.icono ? ico(b.icono) : null, b.texto))));
    cub.classList.remove("oculto", "cerrando");
    animarEntrada(caja, "entra-modal");
    const primero = caja.querySelector("input,select"); if (primero) primero.focus();
  });
}
const confirmar = (titulo, texto, peligro) => modal([orbe(peligro ? "alerta" : "info", peligro ? "rojo" : ""), titulo], el("p", {}, texto),
  [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Sí, continuar", clase: peligro ? "rojo" : "", valor: true }]);
async function pedir(titulo, etiqueta, valor = "", ayuda) {
  const inp = el("input", { type: "text", value: valor });
  inp.addEventListener("keydown", e => { if (e.key === "Enter") $("#modal").cerrar(inp.value); });
  const r = await modal(titulo, el("div", {}, el("div", { class: "campo" }, el("label", {}, etiqueta), inp), ayuda ? el("p", { class: "muted peq" }, ayuda) : null),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Aceptar", valor: () => inp.value }]);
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

// ------------------------------------------------------------ navegacion y refresco
const PAGINAS = {};
let actual = "inicio", reloj = null, ultimoEstado = null, ultimosJugadores = null;
const TITULOS = { inicio: "Inicio", jugadores: "Jugadores", contenido: "Contenido", deshacer: "Respaldos", consola: "Consola", ajustes: "Ajustes", instalar: "Crear servidor", ayuda: "Ayuda" };
// nombres viejos de paginas -> [seccion, pestana o categoria]
const ALIAS = { mods: ["contenido", "mods"], texturas: ["contenido", "texturas"], mundos: ["contenido", "mundos"],
  tareas: ["ajustes", "rendimiento"], rendimiento: ["ajustes", "rendimiento"], seguridad: ["ajustes", "seguridad"],
  proyecto: ["inicio"], respaldos: ["deshacer"] };
const resolver = nombre => ALIAS[nombre] || String(nombre || "inicio").split("/");
function irA(nombre) {
  let [sec, sub] = resolver(nombre);
  if (!PAGINAS[sec]) sec = "inicio";
  const cambio = sec !== actual;
  actual = sec;
  if (sub && PAGINAS[sec].abrir) PAGINAS[sec].abrir(sub, true);
  document.querySelectorAll("#menu button[data-pag]").forEach(b => { const si = b.dataset.pag === sec; b.classList.toggle("activo", si); if (si) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  $("#tituloPag").textContent = TITULOS[sec] || "";
  document.querySelectorAll(".pagina").forEach(p => p.classList.toggle("visible", p.id === "pag-" + sec));
  if (cambio) $(".contenido").scrollTop = 0;
  programar();
}
function programar() {
  clearTimeout(reloj);
  const p = PAGINAS[actual];
  if (!p || !p.cargar || !sesionActiva) return;
  const ciclo = async () => {
    if (!p.pausado) { try { await p.cargar(); } catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); } }
    const t = typeof p.cada === "function" ? p.cada() : p.cada;
    if (t && actual === p.nombre && sesionActiva) reloj = setTimeout(ciclo, t);
  };
  ciclo();
}
function definir(nombre, def) { def.nombre = nombre; PAGINAS[nombre] = def; def.raiz = $("#pag-" + nombre); def.crear(def.raiz); }
// reinicia una animacion de entrada (clase css) sobre un elemento
function animarEntrada(e, clase) {
  e.classList.remove("entra-der", "entra-izq", "entra-modal");
  void e.offsetWidth;
  e.classList.add(clase);
  e.addEventListener("animationend", () => e.classList.remove(clase), { once: true });
}
// fila de acciones arriba de una pagina (el titulo grande ya esta en la barra superior)
const barraPag = (...hijos) => el("div", { class: "barra-pag" }, ...hijos);
const subEncabezado = (sub, ...extra) => extra.length ? barraPag(el("span", { class: "espacio" }), ...extra) : null;
const encabezado = (titulo, sub, ...extra) => extra.length ? barraPag(el("span", { class: "espacio" }), ...extra) : null;
// agrupa lo secundario en un desplegable para que la pagina no se vea cargada
const masDetalles = (titulo, ...hijos) => el("details", { class: "mas-detalles" }, el("summary", {}, ico("flecha", "flechita"), titulo), el("div", { class: "mas-cuerpo" }, ...hijos));
async function jugadoresConocidos() {
  if (!ultimosJugadores) ultimosJugadores = await api("/api/jugadores");
  const j = ultimosJugadores;
  return { online: (j.conectados || []).map(c => c.nombre),
    todos: [...new Set([...(j.conectados || []).map(c => c.nombre), ...(j.estadisticas || []).map(s => s.nombre), ...(j.lista_blanca || [])])].sort((a, b) => a.localeCompare(b)) };
}
// ============================================================ INICIO
const histCPU = [], histRAM = [];
const botonCopiar = t => botonIco("copiar", "mini gris", "Copiar " + t, () => navigator.clipboard.writeText(t).then(() => aviso("Copiado: " + t)));
const ESTADOS_SRV = { linea: ["ok", "En linea"], lento: ["aviso", "Responde lento"], durmiendo: ["dormido", "Durmiendo"],
  despertando: ["aviso", "Despertando"], iniciando: ["aviso", "Iniciando"], apagado: ["critico", "Apagado"] };
definir("inicio", {
  cada: () => 8000,
  crear(r) {
    this.iconoSrv = el("img", { alt: "", src: "/icono.png", class: "srv-img", width: 72, height: 72 });
    this.nombreSrv = el("h2", { class: "srv-nombre", "data-no-tr": "" }, tr("Mi servidor"));
    this.btnNombre = botonIco("lapiz", "mini gris btn-nombre", "Cambiar el nombre", () => this.editarNombre());
    this.cajaNombre = el("div", { class: "srv-nombre-fila" }, this.nombreSrv, this.btnNombre);
    this.datosSrv = el("div", { class: "srv-datos" });
    this.accionesSrv = el("div", { class: "grupo-btn" });
    this.notaSrv = el("div");
    this.stats = el("div", { class: "stats" });
    this.dirs = el("div");
    this.btnEditar = boton("Editar", "lapiz", "gris mini", () => this.editarDirs());
    this.jug = el("div");
    this.alertas = el("div", { class: "columna" });
    this.diag = el("div");
    this.queSigue = el("div");
    this.pasos = el("div");
    this.tarjetaDirs = el("section", { class: "tarjeta" }, h3(0, 0, "Como entrar", el("span", { class: "acciones" }, this.btnEditar)), this.dirs);
    vaciar(r,
      el("section", { class: "tarjeta hero" },
        el("div", { class: "hero-fila" }, this.iconoSrv, el("div", { class: "hero-txt" }, this.cajaNombre, this.datosSrv), el("span", { class: "espacio" }), this.accionesSrv),
        this.notaSrv),
      this.queSigue,
      this.diag,
      this.alertas,
      this.pasos,
      this.stats,
      el("div", { class: "rejilla dos" },
        this.tarjetaDirs,
        el("section", { class: "tarjeta" }, h3(0, 0, "Jugadores conectados", el("span", { class: "acciones" }, boton("Ver jugadores", null, "gris mini", () => irA("jugadores")))), this.jug)));
  },
  async cargar() {
    // servidor dormido: se pregunta cada ~30 s, sin esperar; si falla (version vieja) se ignora
    if (!this.despHora || Date.now() - this.despHora > 30000) {
      const primera = !this.despHora; this.despHora = Date.now();
      const p = api("/api/despertador").then(d => { const antes = (this.desp || {}).estado; this.desp = d; if (!primera && antes !== d.estado && ultimoEstado) this.pintarMc(ultimoEstado); }).catch(() => {});
      if (primera) await Promise.race([p, new Promise(r => setTimeout(r, 1500))]);
    }
    if (!this.proyHora || Date.now() - this.proyHora > 60000) {
      this.proyHora = Date.now();
      api("/api/proyecto").then(p => { this.p = p; this.pintarDirs(); }).catch(() => {});
    }
    if (!this.iconoPedido) {
      this.iconoPedido = true;
      api("/api/icono", {}).then(r => { if (r.png) this.iconoSrv.src = "data:image/png;base64," + r.png; }).catch(() => {});
    }
    this.datosGuia();
    let e;
    try { e = await api("/api/estado"); this.sinRespuesta = false; }
    catch (err) { if (err.message !== "Sin sesion") { this.sinRespuesta = true; Guia.pintar(this); } throw err; }
    ultimoEstado = e;
    vaciar($("#infoHora"), new Date().toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" }));
    const mem = e.memoria, cpu = e.cpu.uso_pct ?? 0, temp = e.temperatura.max_c, disco = e.disco.usado_pct ?? 0;
    histCPU.push(cpu); histRAM.push(mem.usada_pct); if (histCPU.length > 60) { histCPU.shift(); histRAM.shift(); }
    const stat = (icono, nom, pct, texto, det, c) => dato(icono, nom, texto, det, barra(pct, c, "inicio-" + icono));
    vaciar(this.stats,
      stat("cpu", "Procesador", cpu, num(cpu, 0) + "%", `${e.sistema.nucleos} nucleos`),
      stat("ram", "Memoria", mem.usada_pct, num(mem.usada_pct, 0) + "%", `${mbTxt(mem.usada_mb)} de ${mbTxt(mem.total_mb)}`),
      stat("temp", "Temperatura", temp || 0, temp ? num(temp, 0) + " °C" : "—", temp >= 80 ? "Caliente" : "Normal", temp >= 80 ? "rojo" : temp >= 70 ? "naranja" : "verde"),
      stat("disco", "Disco", disco, num(disco, 0) + "%", `${num(e.disco.libre_gb)} GB libres`));
    vaciar(this.alertas, (e.alertas || []).filter(a => a.nivel !== "OK").map(a => alerta(a.nivel, a.mensaje)));
    this.pintarMc(e);
  },
  // lo que usa la guia ("¿Que sigue?" y "Primeros pasos") ademas del estado: se pide de vez en cuando y sin esperar
  datosGuia() {
    const viejo = (k, ms) => { if (this[k] && Date.now() - this[k] < ms) return false; this[k] = Date.now(); return true; };
    const luego = () => Guia.pintar(this);
    if (this.instalado === undefined && viejo("instHora", 60000))
      api("/api/instalado", {}).then(i => { this.instalado = !!(i.instalado || i.carpeta || i.servicio); luego(); }).catch(() => {});
    if (viejo("jugHora", 30000)) api("/api/jugadores").then(j => { ultimosJugadores = j; luego(); }).catch(() => {});
    if (viejo("respHora", 300000)) api("/api/respaldos").then(rs => { guardarInfoRespaldos(rs); luego(); }).catch(() => {});
  },
  async revisar(manual) {
    if (this.diagCargando) return;
    this.diagCargando = true; this.diagHora = Date.now();
    try { this.d = await api("/api/diagnostico"); this.pintarDiag(); if (manual && !this.visibles().length) aviso("No encontre problemas. Todo se ve bien."); }
    catch (e) { if (manual) aviso(e.message, "mal"); }
    finally { this.diagCargando = false; }
  },
  visibles() {
    const ocultos = JSON.parse(sessionStorage.getItem("diagOcultos") || "[]");
    return ((this.d || {}).problemas || []).filter(p => !ocultos.includes(p.id + "|" + p.titulo));
  },
  pintarDiag() {
    const lista = this.visibles();
    Guia.pintar(this);
    if (!lista.length) return vaciar(this.diag);
    const NIVEL = { mal: "CRITICO", aviso: "AVISO", info: "INFO" };
    const grave = lista.some(p => p.nivel === "mal");
    vaciar(this.diag, el("section", { class: "tarjeta diag" + (grave ? " grave" : "") },
      h3(0, 0, grave ? "Que paso" : "Para que sepas", el("span", { class: "acciones" },
        boton("Copiar para pedir ayuda", "copiar", "gris mini", () => this.copiarAyuda()),
        boton("Ver registro", "registro", "gris mini", () => this.verRegistro()))),
      el("div", { class: "columna" }, lista.map(p => alerta(NIVEL[p.nivel] || "INFO", p.titulo, p.texto,
        p.arreglo ? boton(p.arreglo.texto || "Arreglar", p.arreglo.accion ? "varita" : "flecha", "mini", () => this.arreglar(p)) : null,
        p.nivel !== "mal" ? botonIco("x", "mini gris", "Ocultar", () => this.ocultar(p)) : null)))));
  },
  ocultar(p) {
    const o = JSON.parse(sessionStorage.getItem("diagOcultos") || "[]"); o.push(p.id + "|" + p.titulo);
    sessionStorage.setItem("diagOcultos", JSON.stringify(o)); this.pintarDiag();
  },
  async arreglar(p) {
    const a = p.arreglo;
    if (a.ir) return irA(a.ir);
    if (a.accion.tipo === "aceptar_eula") {
      const r = await modal([orbe("info"), "Licencia de Minecraft (EULA)"], el("div", { class: "columna" },
        el("p", {}, "Para prender un servidor, Mojang pide aceptar su licencia. Puedes leerla completa antes de decidir."),
        el("div", {}, boton("Leer la EULA", "enlace", "gris mini", () => api("/api/instalar/eula", {}).catch(e => aviso(e.message, "mal"))))),
        [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "La lei y la acepto", valor: true }]);
      if (!r) return;
      return hacer({ ...a.accion, acepto: true }).then(() => this.revisar(false));
    }
    if (a.confirmar && !await confirmar(p.titulo, a.confirmar)) return;
    const r = await hacer(a.accion);
    if (r.ok) setTimeout(() => this.revisar(false), 1500);
  },
  textoAyuda() {
    const d = this.d || {}, s = d.servicio || {};
    return ["Hola, mi servidor de Minecraft tiene un problema. Esto dice BlockHost:", "",
      ...(d.problemas || []).map(p => `- ${p.titulo}${p.linea ? "  [" + p.linea + "]" : ""}`),
      "", `Estado: ${s.activo || "?"} (${s.sub || "?"}), resultado: ${s.resultado || "?"}, reinicios: ${s.reinicios ?? "?"}`,
      ultimoEstado && ultimoEstado.minecraft && ultimoEstado.minecraft.estado && ultimoEstado.minecraft.estado.version ? "Minecraft: " + ultimoEstado.minecraft.estado.version : "",
      "", "Registro (sin IPs ni contrasenas):", "```", d.registro || "(vacio)", "```"].join("\n");
  },
  copiarAyuda() {
    navigator.clipboard.writeText(this.textoAyuda()).then(() => aviso("Copiado. Pegalo en Discord o donde pidas ayuda (ya no tiene IPs ni contrasenas)."));
  },
  verRegistro() {
    const d = this.d || {};
    modal([orbe("registro"), "Registro del servidor"], el("div", { class: "columna" },
      el("p", { class: "muted peq" }, (d.crash ? `Incluye el informe de fallo ${d.crash}. ` : "") + "Se quitaron IPs, contrasenas y nombres de carpetas personales."),
      el("pre", { class: "registro-diag" }, d.registro || "(vacio)")),
      [{ texto: "Copiar para pedir ayuda", clase: "gris", icono: "copiar", valor: () => this.copiarAyuda() }, { texto: "Cerrar" }]);
  },
  dormido() { const d = this.desp || {}; return d.estado === "durmiendo" || d.estado === "despertando"; },
  pintarMc(e) {
    const mc = e.minecraft || {}, est = mc.estado || {}, sv = (e.servicios || {}).minecraft || {};
    const desp = (this.desp || {}).estado;
    const st = est.en_linea ? "linea" : est.lento ? "lento" : desp === "durmiendo" ? "durmiendo" : desp === "despertando" ? "despertando" : sv.activo ? "iniciando" : "apagado";
    const [cls, txt] = ESTADOS_SRV[st];
    this.st = st;
    if (["linea", "lento", "durmiendo"].includes(st)) Guia.marcarPrendido();
    const pill = () => el("span", { class: "pill " + cls, title: st === "durmiendo" ? "Se prende solo cuando alguien intenta entrar" : null }, txt);
    const prendido = !!sv.activo;
    // barra superior: estado + un boton principal
    vaciar($("#estadoSrv"), pill());
    vaciar($("#accionSrv"), prendido ? boton("Detener", "stop", "gris", () => servicio("minecraft", "stop"))
      : boton("Prender", "play", "verde", () => servicio("minecraft", "start")));
    // tarjeta del servidor
    const partes = [est.version ? `Minecraft ${est.version}` : null,
      est.en_linea ? `${est.jugadores} / ${est.max_jugadores} jugadores` : null,
      prendido && sv.activo_s != null ? `encendido hace ${dur(sv.activo_s)}` : null].filter(Boolean);
    vaciar(this.datosSrv, pill(), partes.map(t => el("span", { class: "muted" }, t)));
    const revisarBtn = botonIco("seguridad", "gris", "Buscar problemas", () => this.revisar(true));
    vaciar(this.accionesSrv, prendido
      ? [revisarBtn, boton("Reiniciar", "reiniciar", "gris", () => servicio("minecraft", "restart")), boton("Detener", "stop", "rojo", () => servicio("minecraft", "stop"))]
      : [revisarBtn, boton("Prender", "play", "verde", () => servicio("minecraft", "start"))]);
    // diagnostico: al entrar, cuando cambia el estado y cada 2 min (si hay problema, cada 30 s)
    const firma = st + "|" + (sv.estado || "") + "|" + (sv.reinicios || 0);
    const problema = /failed/.test(sv.estado || "") || st === "lento";
    if (firma !== this.diagFirma || Date.now() - (this.diagHora || 0) > (problema ? 30000 : 120000)) { this.diagFirma = firma; this.revisar(false); }
    vaciar(this.notaSrv, st === "durmiendo" ? el("p", { class: "muted peq nota-dormido" }, ico("luna"), "Se apago porque nadie jugaba. Se prende solo cuando alguien intenta entrar.") : null);
    const nombres = est.nombres || [];
    vaciar(this.jug, nombres.length
      ? el("div", { class: "chips-jug" }, nombres.map(n => el("span", { class: "chip-jug en-linea" + (esNuevo("inicio", n) ? " entra" : ""), title: n.startsWith(".") ? "Bedrock" : "Java" }, avatar(n), el("span", {}, n))))
      : el("p", { class: "muted" }, est.en_linea ? "Nadie conectado ahora." : "El servidor no esta en linea."));
    Guia.pintar(this);
  },
  pintarDirs() {
    const p = this.p; if (!p) return;
    Guia.pintar(this);
    if (!this.editandoNombre) this.nombreSrv.textContent = !p.nombre || p.nombre === "Mi servidor" ? tr("Mi servidor") : p.nombre;
    const lista = p.direcciones || [];
    if (!lista.length) return vaciar(this.dirs, vacioBonito("enlace", "Sin direcciones", "Agrega lo que tus amigos escriben en Minecraft para entrar.",
      boton("Agregar direcciones", "mas", "mini", () => this.editarDirs(true))));
    vaciar(this.dirs, el("div", { class: "lista-dirs" }, lista.map(d => {
      const completa = d.direccion + (d.puerto ? ":" + d.puerto : "");
      return el("div", { class: "fila-dir" },
        el("div", { class: "dir-txt" }, el("b", { "data-no-tr": "" }, d.para), d.nota ? crudo(d.nota, "muted peq") : null),
        el("code", { class: "dir-valor" }, completa), botonCopiar(completa));
    })));
  },
  // cambiar el nombre en la misma tarjeta: Enter guarda, Escape cancela
  editarNombre() {
    if (this.editandoNombre) return;
    this.editandoNombre = true;
    const antes = (this.p && this.p.nombre) || this.nombreSrv.textContent;
    const inp = el("input", { type: "text", class: "srv-nombre-campo", value: antes, maxlength: "40", "aria-label": "Nombre del servidor", spellcheck: "false" });
    const ok = botonIco("check", "mini", "Guardar nombre", () => terminar(true));
    const no = botonIco("x", "mini gris", "Cancelar", () => terminar(false));
    let listo = false;
    const terminar = async guardarlo => {
      if (listo) return; listo = true;
      const nuevo = inp.value.trim();
      if (guardarlo && nuevo && nuevo !== antes) {
        inp.disabled = ok.disabled = no.disabled = true;
        const r = await guardarNombreServidor(nuevo);
        if (!r) { listo = false; inp.disabled = ok.disabled = no.disabled = false; inp.focus(); return; }
      } else if (guardarlo && !nuevo) { listo = false; aviso("Escribe un nombre.", "mal"); inp.focus(); return; }
      this.editandoNombre = false;
      this.nombreSrv.textContent = (this.p && this.p.nombre) || antes;
      vaciar(this.cajaNombre, this.nombreSrv, this.btnNombre);
      this.btnNombre.focus();
    };
    inp.addEventListener("keydown", e => {
      if (e.key === "Enter") { e.preventDefault(); terminar(true); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); terminar(false); }
    });
    vaciar(this.cajaNombre, inp, ok, no);
    inp.focus(); inp.select();
  },
  async editarDirs(conSugeridas) {
    let p = this.p;
    if (!p) { try { p = this.p = await api("/api/proyecto"); } catch (e) { return aviso(e.message, "mal"); } }
    let filas = (p.direcciones.length ? p.direcciones : (conSugeridas ? p.sugeridas : [])).map(d => ({ ...d }));
    if (!filas.length) filas = [{ para: "", direccion: "", puerto: "", nota: "" }];
    const nombre = el("input", { type: "text", value: p.nombre, maxlength: "40" });
    const caja = el("div", { class: "editor-dirs" });
    const botonesExtra = el("div", { class: "grupo-btn" });
    const pintar = () => {
      vaciar(caja, filas.map((d, i) => {
        const campo = (k, ph, extra) => { const c = el("input", { type: "text", value: d[k] || "", placeholder: ph, "aria-label": ph, ...extra });
          c.addEventListener("input", () => { d[k] = c.value; }); return c; };
        return el("div", { class: "editor-fila" },
          campo("para", "Para (ej. Java por internet)", { maxlength: "40" }),
          campo("direccion", "Direccion (ej. algo.ply.gg)", { maxlength: "100", spellcheck: "false" }),
          campo("puerto", "Puerto", { maxlength: "5", inputmode: "numeric", class: "corto" }),
          campo("nota", "Nota (opcional)", { maxlength: "80" }),
          botonIco("basura", "gris", "Quitar", () => { filas.splice(i, 1); pintar(); }));
      }));
      vaciar(botonesExtra,
        filas.length < 12 ? boton("Agregar fila", "mas", "mini gris", () => { if (filas.length < 12) { filas.push({ para: "", direccion: "", puerto: "", nota: "" }); pintar(); } }) : null,
        p.sugeridas.length ? boton("Agregar las de casa", "inicio", "mini gris", () => { filas.push(...p.sugeridas.map(x => ({ ...x }))); filas = filas.filter(f => f.para || f.direccion).slice(0, 12); pintar(); }) : null);
    };
    pintar();
    const prom = modal("Como entrar", el("div", { class: "columna" },
      el("label", { class: "campo" }, el("span", {}, "Nombre del servidor"), nombre),
      el("div", { class: "campo" }, el("span", {}, "Direcciones"), caja), botonesExtra),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "check", valor: true }]);
    $("#modal").classList.add("ancho");
    const ok = await prom;
    $("#modal").classList.remove("ancho");
    if (!ok) return;
    try {
      const r = await api("/api/proyecto/guardar", { nombre: nombre.value, direcciones: filas });
      if (r.error) return aviso(r.error, "mal");
      aviso("Direcciones guardadas", "bien");
      this.p = await api("/api/proyecto"); this.pintarDirs();
    } catch (e) { aviso(e.message, "mal"); }
  }
});

// ============================================================ GUIA: "¿Que sigue?", "Primeros pasos" y la pagina Ayuda
// Todo sale del estado que Inicio ya lee: nada de esto cambia el servidor por si solo.
const DIR_DE_CASA = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|\[?::1|\[?fe80)|\.(local|lan|home)$/i;
const esDirInternet = d => !!(d && String(d.direccion || "").trim()) && !DIR_DE_CASA.test(String(d.direccion).trim());
const DIA_S = 86400;
let infoRespaldos = null;     // { n, diario: true/false (Windows) o null (Linux: lo hace la PC sola), ultimo: segundos }
function guardarInfoRespaldos(rs) {
  const lista = (rs && rs.respaldos) || [];
  infoRespaldos = { n: lista.length, diario: rs && rs.diario ? !!rs.diario.respaldo_diario : null, ultimo: lista.length ? lista[0].fecha : 0 };
}
const irASub = (seccion, sub) => irA(seccion + "/" + sub);
const Guia = {
  clave: base => base + ":" + (claveAbierta || "?"),
  pasosOcultos() { return localStorage.getItem(this.clave("guiaPasosOcultos")) === "1"; },
  mostrarPasos() { localStorage.removeItem(this.clave("guiaPasosOcultos")); this.firma = null; irA("inicio"); if (PAGINAS.inicio) this.pintar(PAGINAS.inicio); },
  marcarPrendido() { localStorage.setItem(this.clave("guiaPrendido"), "1"); },
  // lo que se sabe del servidor; null = todavia no se sabe (no se marca ni se sugiere)
  datos(ini) {
    const j = ultimosJugadores, wl = j && typeof j.whitelist_activa === "boolean" ? { activa: j.whitelist_activa, nombres: j.lista_blanca || [] } : null;
    const r = infoRespaldos, dirs = ini.p ? ini.p.direcciones || [] : null;
    const prendido = localStorage.getItem(this.clave("guiaPrendido")) === "1" || !!(r && r.n);
    const diario = !r ? null : r.diario !== null ? r.diario : r.ultimo > Date.now() / 1000 - 2 * DIA_S;
    const grave = ((ini.d || {}).problemas || []).some(p => p.nivel === "mal");
    return { sinRespuesta: !!ini.sinRespuesta, instalado: ini.instalado, st: ini.st, grave, wl, respaldos: r, diario, dirs, prendido };
  },
  // la UNA cosa que conviene hacer ahora (en orden de importancia)
  siguiente(s, ini) {
    const remoto = sesionInfo.modo !== "local";
    if (s.sinRespuesta) return remoto
      ? { icono: "energia", color: "rojo", titulo: "La PC del servidor no responde", texto: "Puede estar apagada o sin internet.", boton: ["Prender la PC", "energia", () => this.prenderPC()] }
      : { icono: "alerta", color: "rojo", titulo: "No pude leer el servidor", texto: "Prueba otra vez en unos segundos.", boton: ["Reintentar", "reiniciar", () => ini.cargar().catch(e => aviso(e.message, "mal"))] };
    if (s.instalado === false) return { icono: "descarga", titulo: "Todavía no hay servidor", texto: "Créalo en unos pocos pasos.", boton: ["Crear servidor", "mas", () => irA("instalar")] };
    if (s.grave) return { icono: "alerta", color: "rojo", titulo: "El servidor tuvo un problema", texto: "Abajo dice qué pasó y cómo arreglarlo.", boton: ["Ver qué pasó", "flecha", () => this.verTarjeta(ini.diag)] };
    if (!s.st) return null;
    if (s.st === "iniciando" || s.st === "despertando") return { icono: "reloj", espera: true, titulo: "El servidor está prendiendo", texto: "Espera 1 o 2 minutos." };
    if (s.st === "apagado") return { icono: "play", titulo: "El servidor está apagado", texto: "Préndelo para poder jugar.", boton: ["Prender", "play", () => servicio("minecraft", "start"), "verde"] };
    if (s.wl && !s.wl.activa && !s.wl.nombres.length) return { icono: "candado", color: "naranja", titulo: "Ahora entra cualquiera", texto: "Primero agrégate a la lista blanca. Después la activas.", boton: ["Agregarme a la lista", "mas", () => this.agregarALista()] };
    if (s.wl && !s.wl.activa) return { icono: "candado", color: "naranja", titulo: "Activa la lista blanca", texto: "Así solo entran los de la lista.", boton: ["Activar la lista", "candado", () => this.activarLista()] };
    if (s.wl && s.wl.nombres.length < 2) return { icono: "jugadores", titulo: "Agrega a tus amigos", texto: "Solo entran los que están en la lista blanca.", boton: ["Agregar amigos", "mas", () => this.agregarALista()] };
    if (s.respaldos && s.diario === false) return { icono: "guardar", color: "naranja", titulo: s.respaldos.diario === false ? "Activa el respaldo diario" : "No hay respaldo reciente",
      texto: "Así puedes volver atrás si algo sale mal.", boton: ["Ir a Respaldos", "guardar", () => irA("deshacer")] };
    if (s.dirs && !s.dirs.length) return { icono: "enlace", titulo: "Anota cómo entrar", texto: "La dirección que tus amigos escriben en Minecraft.", boton: ["Agregar direcciones", "mas", () => ini.editarDirs(true)] };
    const dir = s.dirs && (s.dirs.find(esDirInternet) || s.dirs[0]);
    const completa = dir ? dir.direccion + (dir.puerto ? ":" + dir.puerto : "") : "";
    return { icono: "ok", color: "verde", titulo: "Todo listo", texto: completa ? "Comparte la dirección con tus amigos." : "Tus amigos ya pueden entrar.", dir: completa,
      boton: completa ? ["Copiar dirección", "copiar", () => navigator.clipboard.writeText(completa).then(() => aviso("Copiado: " + completa))] : null };
  },
  pasos(s, ini) {
    const wl = s.wl || { activa: false, nombres: [] };
    return [
      { hecho: s.instalado !== false && (s.instalado === true || s.prendido), t: "Crear el servidor", ir: ["Crear", () => irA("instalar")] },
      { hecho: s.prendido, t: "Prenderlo por primera vez", ir: ["Prender", () => servicio("minecraft", "start")] },
      { hecho: wl.nombres.length > 0, t: "Agregarte a la lista blanca", ir: ["Agregar", () => this.agregarALista()] },
      { hecho: wl.activa, t: "Activar la lista blanca", ir: ["Activar", () => this.activarLista()] },
      { hecho: s.diario === true, t: "Respaldo diario", ir: ["Ver", () => irA("deshacer")] },
      { hecho: !!(s.dirs && s.dirs.some(esDirInternet)), t: "Dirección para amigos de internet", ir: ["Ver cómo", () => this.irAyuda("ayuda-internet")] },
    ];
  },
  pintar(ini) {
    if (!ini || !ini.queSigue || !sesionActiva) return;
    const s = this.datos(ini), sig = this.siguiente(s, ini), pasos = this.pasos(s, ini), ocultos = this.pasosOcultos();
    const firma = JSON.stringify([IDIOMAS.actual, sig && [sig.titulo, sig.texto, sig.dir], pasos.map(p => p.hecho), ocultos]);
    if (firma === this.firma) return;
    this.firma = firma;
    this.pintarSiguiente(ini, sig);
    this.pintarPasos(ini, pasos, ocultos);
  },
  pintarSiguiente(ini, sig) {
    if (!sig) return vaciar(ini.queSigue);
    const [texto, icono, fn, clase] = sig.boton || [];
    vaciar(ini.queSigue, el("section", { class: "tarjeta que-sigue " + (sig.color || "") },
      orbe(sig.icono, sig.color, true),
      el("div", { class: "qs-txt" }, el("span", { class: "qs-etq" }, "¿Qué sigue?"), el("b", { class: "qs-titulo" }, sig.titulo),
        el("span", { class: "muted" }, sig.texto), sig.dir ? el("code", { class: "qs-dir", "data-no-tr": "" }, sig.dir) : null),
      sig.espera ? el("span", { class: "girando qs-girando", role: "status", "aria-label": "Prendiendo" }) : null,
      sig.boton ? boton(texto, icono, "grande " + (clase || ""), fn) : null));
  },
  pintarPasos(ini, pasos, ocultos) {
    const hechos = pasos.filter(p => p.hecho).length;
    if (ocultos || hechos === pasos.length) return vaciar(ini.pasos);
    if (!ini.pasosCaja) {
      ini.pasosCuenta = el("span", { class: "chip" });
      ini.pasosBarra = el("span", { class: "pasos-barra" });
      ini.pasosLista = el("div", { class: "pasos-lista" });
      ini.pasosCaja = el("details", { class: "mas-detalles pasos", open: true },
        el("summary", {}, ico("flecha", "flechita"), "Primeros pasos", ini.pasosCuenta, ini.pasosBarra),
        el("div", { class: "mas-cuerpo" }, ini.pasosLista,
          el("div", { class: "pasos-pie" }, el("span", { class: "muted peq" }, "Se marcan solos. Vuelve a verlos en Ayuda."),
            boton("Ocultar", "x", "mini gris", () => { localStorage.setItem(this.clave("guiaPasosOcultos"), "1"); this.firma = null; this.pintar(ini); }))));
    }
    ini.pasosCuenta.textContent = `${hechos}/${pasos.length}`;
    ini.pasosBarra.style.setProperty("--p", Math.round(hechos / pasos.length * 100));
    vaciar(ini.pasosLista, pasos.map(p => el("div", { class: "paso" + (p.hecho ? " hecho" : "") },
      el("span", { class: "paso-marca", "aria-hidden": "true" }, p.hecho ? ico("check") : null),
      el("span", { class: "paso-txt" }, p.t, el("span", { class: "visualmente-oculto" }, p.hecho ? " (listo)" : " (falta)")),
      p.hecho ? null : boton(p.ir[0], null, "mini gris", p.ir[1]))));
    vaciar(ini.pasos, ini.pasosCaja);
  },
  verTarjeta(e) { if (e) { e.scrollIntoView({ behavior: "smooth", block: "start" }); e.classList.remove("resalta"); void e.offsetWidth; e.classList.add("resalta"); } },
  irAyuda(id) { irA("ayuda"); setTimeout(() => this.verTarjeta(document.getElementById(id)), 60); },
  async prenderPC() {
    const ag = sesionInfo.agente;
    if (!ag || !ag.id || ag.id === "local") return prenderPC();
    try { const r = await api("/api/agente/prender", { id: ag.id }); aviso(r.error || r.mensaje || "Le mandé la señal para prender. Puede tardar 1 o 2 minutos.", r.error ? "mal" : "bien"); }
    catch (e) { aviso(e.message, "mal"); }
  },
  async agregarALista() {
    irASub("jugadores", "lista");
    const jug = PAGINAS.jugadores;
    await jug.wlAgregar();
    if (PAGINAS.inicio) this.pintar(PAGINAS.inicio);
  },
  // activar la lista blanca saca a quien no este en ella: se muestra quien queda y se ofrece agregarse antes
  async activarLista() {
    let j = ultimosJugadores;
    try { j = ultimosJugadores = await api("/api/jugadores"); } catch (_) { /* se usa lo que ya habia */ }
    const nombres = ((j && j.lista_blanca) || []).slice().sort((a, b) => a.localeCompare(b));
    if (!nombres.length) return this.agregarALista();
    const r = await modal([orbe("candado", "naranja"), "Activar la lista blanca"], el("div", { class: "columna" },
      el("p", {}, "Solo podrán entrar estos jugadores. A los demás el servidor los saca."),
      el("div", { class: "chips-jug" }, nombres.map(n => el("span", { class: "chip-jug" }, avatar(n), el("span", { "data-no-tr": "" }, n)))),
      el("p", { class: "muted peq" }, "¿No está tu nombre? Agrégate primero.")),
      [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Agregarme primero", clase: "gris", icono: "mas", valor: "agregar" }, { texto: "Activar", icono: "candado", valor: "activar" }]);
    if (r === "agregar") return this.agregarALista();
    if (r !== "activar") return;
    await hacer({ tipo: "whitelist", op: "on" }, "Lista blanca activada.");
    api("/api/jugadores").then(x => { ultimosJugadores = x; if (PAGINAS.inicio) this.pintar(PAGINAS.inicio); if (actual === "jugadores") PAGINAS.jugadores.cargar().catch(() => {}); }).catch(() => {});
  },
};

// ============================================================ AYUDA (que hacer en cada caso)
definir("ayuda", {
  cada: null,
  crear(r) {
    const ini = () => PAGINAS.inicio;
    const verDirs = () => { irA("inicio"); setTimeout(() => Guia.verTarjeta(ini().tarjetaDirs), 60); };
    const pasosNum = (...t) => el("ol", { class: "ayuda-pasos" }, t.map(x => el("li", {}, x)));
    const revisar = (...t) => el("ul", { class: "ayuda-revisar" }, t.map(x => el("li", {}, ico("check"), el("span", {}, x))));
    const caso = (id, icono, color, titulo, extra, cuerpo, ...botones) => {
      const ay = extra ? ayuda(extra) : null;
      return el("section", { class: "tarjeta ayuda-caso", id },
        h3(0, 0, [orbe(icono, color), titulo], ay ? el("span", { class: "acciones" }, ay.boton) : null),
        ay ? ay.texto : null, cuerpo, botones.length ? el("div", { class: "grupo-btn" }, botones) : null);
    };
    const opcionEmpezar = (icono, titulo, texto, fn) => el("button", { type: "button", class: "opcion", onclick: fn },
      orbe(icono, "", true), el("div", {}, el("b", {}, titulo), el("span", {}, texto)), ico("flecha", "opcion-flecha"));
    vaciar(r,
      barraPag(el("p", { class: "muted" }, "Elige lo que te pasa y sigue los pasos."), el("span", { class: "espacio" }),
        boton("Mostrar primeros pasos", "lista", "gris mini", () => Guia.mostrarPasos())),
      el("div", { class: "rejilla dos ayuda-rejilla" },
        caso("ayuda-empezar", "play", "verde", "Empezar", null,
          el("div", { class: "opciones" },
            opcionEmpezar("monitor", "Crear un servidor en esta PC", "Windows o Linux. Te guía paso a paso.", () => irA("instalar")),
            opcionEmpezar("pcs", "El servidor está en otra PC", "Abre BlockHost allá y escribe aquí su código.", () => cambiarServidor()),
            opcionEmpezar("red", "Ya tengo un servidor Linux", "Entra con su IP, usuario y contraseña.", () => cambiarServidor()))),
        caso("ayuda-no-prende", "energia", "rojo", "El servidor no prende",
          "BlockHost lee el registro del servidor y te dice el problema en palabras simples. Muchas veces trae un botón que lo arregla solo.",
          pasosNum("Toca Buscar problemas.", "Sigue el botón de la tarjeta Qué pasó.", "¿No se arregla? Copia el informe y pide ayuda."),
          boton("Buscar problemas", "seguridad", "", () => { irA("inicio"); ini().revisar(true).then(() => Guia.verTarjeta(ini().diag)); }),
          boton("Copiar para pedir ayuda", "copiar", "gris", async () => { await ini().revisar(false); ini().copiarAyuda(); })),
        caso("ayuda-amigo", "usuario", "naranja", "Mi amigo no puede entrar",
          "Java y Bedrock usan direcciones distintas. La dirección de casa solo sirve en tu misma red; desde otra casa hace falta la de internet. \"No se pudo verificar la cuenta\" viene de Microsoft: suele arreglarse solo en unos minutos.",
          revisar("El servidor está prendido.", "Su nombre está en la lista blanca, escrito igual.", "Usa la dirección correcta (Java o Bedrock, casa o internet).",
            "Tiene la misma versión de Minecraft.", "Si dice \"No se pudo verificar la cuenta\", que espere y reintente."),
          boton("Lista blanca", "lista", "", () => irASub("jugadores", "lista")),
          boton("Ver direcciones", "enlace", "gris", verDirs)),
        caso("ayuda-internet", "red", "", "Amigos desde internet",
          "playit.gg es gratis. Instálalo en la PC del servidor, crea un túnel Minecraft Java al puerto 25565 y copia la dirección que te da (algo como nombre.ply.gg). Bedrock necesita otro túnel al puerto 19132.",
          pasosNum("Instala un túnel como playit.gg en la PC del servidor.", "Copia la dirección que te da.", "Agrégala en Como entrar para no perderla."),
          boton("Editar Como entrar", "lapiz", "", () => { irA("inicio"); ini().editarDirs(); })),
        caso("ayuda-ip", "pin", "", "Cambió la IP de la PC del servidor",
          "En el router busca \"Reserva DHCP\" o \"IP fija\" y elige la PC del servidor. Así siempre tiene la misma dirección. Después corrige la dirección de casa en Como entrar.",
          el("p", { class: "muted" }, "BlockHost la vuelve a encontrar solo. Para que no cambie, reserva la IP en tu router."),
          boton("Editar Como entrar", "lapiz", "gris", () => { irA("inicio"); ini().editarDirs(); })),
        caso("ayuda-mod", "cubo", "", "Un mod rompió el servidor", null,
          el("p", { class: "muted" }, "Si el servidor no prende después de un cambio de mods, BlockHost lo deshace solo. También puedes desactivar el mod tú."),
          boton("Ir a Mods", "cubo", "gris", () => irASub("contenido", "mods"))),
        caso("ayuda-volver", "historial", "", "Quiero volver atrás", null,
          pasosNum("Abre Respaldos.", "Elige el día y toca Restaurar.", "El mundo actual se guarda aparte, por si acaso."),
          boton("Ir a Respaldos", "guardar", "gris", () => irA("deshacer")))));
  }
});

// nombre del servidor dentro de BlockHost (no es el MOTD); se guarda junto con las direcciones actuales
async function guardarNombreServidor(nombre) {
  const ini = PAGINAS.inicio;
  try {
    const p = ini.p || (ini.p = await api("/api/proyecto"));
    await api("/api/proyecto/guardar", { nombre, direcciones: p.direcciones || [] });
    ini.p = await api("/api/proyecto"); ini.pintarDirs();
    if (PAGINAS.ajustes && PAGINAS.ajustes.nombreSrv && document.activeElement !== PAGINAS.ajustes.nombreSrv) PAGINAS.ajustes.nombreSrv.value = ini.p.nombre;
    aviso("Nombre guardado.");
    return true;
  } catch (e) { aviso(e.message, "mal"); return false; }
}

async function servicio(nombre, acc) {
  const txt = { start: "iniciar", stop: "detener", restart: "reiniciar" }[acc];
  const extra = nombre === "minecraft" && acc !== "start" ? " Los jugadores conectados seran desconectados." : "";
  if (acc !== "start" && !await confirmar("Confirmar", `¿Quieres ${txt} el servicio ${nombre}?${extra}`, acc === "stop")) return;
  await hacer({ tipo: "servicio", nombre, accion: acc }, `Servicio ${nombre}: listo.`);
  setTimeout(() => { programar(); if (actual !== "inicio") PAGINAS.inicio.cargar().catch(() => {}); }, 1500);
}
// ============================================================ JUGADORES
definir("jugadores", {
  cada: () => 6000,
  crear(r) {
    this.res = el("div", { class: "stats" });
    this.conect = el("div"); this.sel = null;
    this.wl = el("div"); this.wlEstado = el("div", { class: "wl-estado" }); this.act = el("div", { class: "lista" });
    this.rk = el("tbody"); this.orden = "horas_jugadas";
    this.roles = el("div", {}, el("p", { class: "muted" }, "Cargando..."));
    const cab = (...c) => el("thead", {}, el("tr", {}, c.map(([k, t, n]) => el("th", { class: n ? "num" : "", onclick: k ? () => { this.orden = k; this.pintarRanking(); } : null }, t))));
    const ay = ayuda("Administrador: puede usar comandos y construir en el spawn. Jugador: juega normal. Bloqueado: no puede entrar al servidor. El modo de juego solo se puede cambiar a quien esta conectado.");
    const ayWl = ayuda("Con la lista activada solo entran los jugadores de la lista. Es la lista del mundo activo. Bedrock: pon un punto antes del nombre (ej: .Steve123).");
    this.wlBoton = boton("…", "candado", "mini gris", () => this.wlCambiar());
    this.paneles = {
      conectados: el("div", { class: "panel", id: "jp-conectados", role: "tabpanel" }, this.res,
        el("section", { class: "tarjeta" }, h3(0, 0, "Conectados ahora", el("span", { class: "acciones" },
          boton("Mensaje a todos", "mensaje", "mini gris", () => this.mensaje(true)), boton("Comandos", "consola", "mini gris", () => irA("consola")))), this.conect),
        el("section", { class: "tarjeta" }, h3(0, 0, "Entradas y salidas de hoy"), this.act)),
      lista: el("div", { class: "panel", id: "jp-lista", role: "tabpanel" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Lista blanca", el("span", { class: "acciones" }, ayWl.boton, this.wlBoton, boton("Agregar", "mas", "mini", () => this.wlAgregar()))),
          ayWl.texto, this.wlEstado, this.wl)),
      roles: el("div", { class: "panel", id: "jp-roles", role: "tabpanel" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Roles y permisos", el("span", { class: "acciones" }, ay.boton, boton("Actualizar", "reiniciar", "mini gris", () => this.cargarRoles()))),
          ay.texto, this.roles)),
      estadisticas: el("div", { class: "panel", id: "jp-estadisticas", role: "tabpanel" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Ranking", el("span", { class: "muted peq" }, "Toca una columna para ordenar")),
          el("div", { class: "tabla-caja" }, el("table", {}, cab(["nombre", "Jugador"], ["horas_jugadas", "Horas", 1], ["muertes", "Muertes", 1], ["mobs_matados", "Mobs", 1],
            ["jugadores_matados", "PvP", 1], ["bloques_minados", "Bloques", 1], ["km_caminados", "Km", 1], ["ultima_vez", "Ultima vez"]), this.rk))))
    };
    this.tabs = pestanas([["conectados", "Conectados"], ["lista", "Lista blanca"], ["roles", "Roles"], ["estadisticas", "Estadisticas"]],
      v => this.abrir(v), "Secciones de jugadores", v => "jp-" + v);
    vaciar(r, barraPag(this.tabs), Object.values(this.paneles));
    this.abrir(sessionStorage.getItem("tabJug") || "conectados");
  },
  abrir(v) {
    if (!this.paneles[v]) v = "conectados";
    this.tab = v; sessionStorage.setItem("tabJug", v); this.tabs.marcar(v);
    for (const [k, p] of Object.entries(this.paneles)) p.classList.toggle("oculto", k !== v);
  },
  async cargarRoles() {
    let r; try { r = await api("/api/roles", {}); } catch (e) { return vaciar(this.roles, alerta("AVISO", "No se pudieron leer los roles", e.message)); }
    const admins = new Set(r.admins.map(a => a.nombre.toLowerCase())), ban = new Map(r.baneados.map(b => [b.nombre.toLowerCase(), b]));
    const online = new Set(((this.datos || {}).conectados || []).map(c => c.nombre.toLowerCase()));
    const nombres = [...new Map([...r.lista_blanca, ...r.admins.map(a => a.nombre), ...r.baneados.map(b => b.nombre), ...r.conocidos,
      ...((this.datos || {}).conectados || []).map(c => c.nombre)].map(n => [n.toLowerCase(), n])).values()].sort((a, b) => a.localeCompare(b));
    const rolDe = n => ban.has(n.toLowerCase()) ? "baneado" : admins.has(n.toLowerCase()) ? "admin" : "jugador";
    const PILL = { admin: ["aviso", "Administrador"], jugador: ["ok", "Jugador"], baneado: ["critico", "Bloqueado"] };
    const ROLES = [["jugador", "Jugador", "usuario"], ["admin", "Admin", "llave"], ["baneado", "Bloqueado", "candado"]];
    vaciar(this.roles, cartas(nombres.map(n => {
      const rol = rolDe(n), conectado = online.has(n.toLowerCase());
      const modo = el("select", { disabled: !conectado, "aria-label": `Modo de juego de ${n}` }, [["", conectado ? "Modo de juego..." : "Desconectado"], ["survival", "Supervivencia"], ["creative", "Creativo"], ["adventure", "Aventura"], ["spectator", "Espectador"]].map(([v, t]) => el("option", { value: v }, t)));
      modo.addEventListener("change", async () => { if (modo.value) { await hacer({ tipo: "modo_jugador", nombre: n, modo: modo.value }, `Modo de ${n} cambiado.`); modo.value = ""; } });
      return el("div", { class: "carta carta-rol rol-" + rol },
        el("div", { class: "carta-cab" }, avatar(n), el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo" }, n),
          el("span", { class: "grupo-chips" }, el("span", { class: "pill " + PILL[rol][0] }, PILL[rol][1]), conectado ? chip("en linea", null, "verde") : null,
            !r.lista_blanca.some(w => w.toLowerCase() === n.toLowerCase()) ? chip("fuera de la lista", null, "gris") : null))),
        el("div", { class: "segmentos", role: "group", "aria-label": `Rol de ${n}` }, ROLES.map(([v, t, i]) => el("button", { type: "button", class: "segmento" + (v === rol ? " activo" : ""), "aria-pressed": String(v === rol),
          onclick: () => v !== rol && this.cambiarRol(n, rol, { value: v }) }, ico(i), t))),
        modo);
    }), ["usuario", "Todavia no hay jugadores", "Aparecen cuando alguien entra o lo agregas a la lista blanca."], "c-rol"));
  },
  async cambiarRol(n, antes, sel) {
    const nuevo = sel.value;
    const textos = { admin: `${n} sera Administrador: podra usar TODOS los comandos (dar objetos, cambiar el mundo, expulsar...). Dalo solo a gente de mucha confianza.`,
      jugador: `${n} sera un jugador normal (sin comandos).`, baneado: `${n} quedara bloqueado y no podra entrar al servidor hasta que le cambies el rol.` };
    if (!await confirmar("Cambiar rol", textos[nuevo], nuevo !== "jugador")) return;
    await hacer({ tipo: "rol", nombre: n, rol: nuevo }, `Rol de ${n} cambiado.`);
    this.cargarRoles();
  },
  async cargar() {
    const j = await api("/api/jugadores"); ultimosJugadores = j; this.datos = j;
    if (!this.rolesCargados) { this.rolesCargados = true; this.cargarRoles(); }
    const rd = j.rendimiento || {}, tps = rd.tps;
    vaciar(this.res,
      dato("jugadores", "En linea", `${j.en_linea ?? "?"} / ${j.maximo ?? "?"}`, j.rcon_error ? "RCON: " + j.rcon_error : "jugadores"),
      dato("grafica", "Fluidez (TPS)", tps !== undefined ? `${tps} / 20` : "?", `${rd.mspt ?? "?"} ms por tick`),
      dato("sol", "Dia del juego", j.dia_juego ?? "?", j.hora_juego || ""),
      dato("seguridad", "Dificultad", j.dificultad || "?", `Semilla: ${j.semilla || "?"}`));
    this.online = (j.conectados || []).map(c => c.nombre);
    const con = (fn, c) => () => { this.sel = c.nombre; Promise.resolve(fn()).finally(() => { this.sel = null; }); };
    vaciar(this.conect, cartas((j.conectados || []).map(c => el("div", { class: "carta carta-jugador" },
      el("div", { class: "carta-cab" }, avatar(c.nombre, true), el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo" }, c.nombre),
        el("span", { class: "grupo-chips" }, chip(c.bedrock ? "Bedrock" : "Java"), c.modo ? chip(c.modo) : null))),
      medidor("Vida", c.vida, 20, "rojo", "vida-" + c.nombre), medidor("Comida", c.comida, 20, "naranja", "comida-" + c.nombre),
      el("div", { class: "grupo-chips" }, chip(`Nivel ${num(c.nivel)}`, "trofeo"), chip(c.dimension || "?", "red"), chip((c.pos || []).join(" "), "pin")),
      el("div", { class: "carta-acciones" },
        botonIco("mensaje", "mini gris", `Mensaje privado a ${c.nombre}`, con(() => this.mensaje(false), c)),
        botonIco("tp", "mini gris", `Teletransportar a ${c.nombre}`, con(() => this.teletransportar(), c)),
        botonIco("puerta", "mini rojo", `Expulsar a ${c.nombre}`, con(() => this.expulsar(), c))))),
      ["jugadores", "Nadie conectado", "Cuando alguien entre aparece aqui."], "c-jug"));
    const activa = j.whitelist_activa;
    vaciar(this.wlEstado, el("span", { class: "pill " + (activa ? "ok" : "aviso") }, activa ? "Activada: solo entran los de la lista" : "Apagada: entra cualquiera"));
    vaciar(this.wlBoton, ico("candado"), activa ? "Apagar lista" : "Activar lista");
    vaciar(this.wl, (j.lista_blanca || []).length ? el("div", { class: "chips-jug" }, (j.lista_blanca || []).sort((a, b) => a.localeCompare(b)).map(n =>
      el("span", { class: "chip-jug" + ((this.online || []).includes(n) ? " en-linea" : "") + (esNuevo("lista", n) ? " entra" : ""), title: n.startsWith(".") ? "Bedrock" : "Java" }, avatar(n), el("span", {}, n),
        botonIco("x", "quitar", `Quitar a ${n} de la lista blanca`, () => this.wlQuitar(n)))))
      : vacioBonito("lista", "La lista esta vacia", "Agrega a tus amigos para que puedan entrar."));
    this.pintarRanking();
    vaciar(this.act, (j.actividad_hoy || []).slice().reverse().map(a => el("div", { class: "item" },
      el("span", { class: "punto " + (a.evento === "entro" ? "ok" : "gris") }), el("span", { class: "muted num" }, a.hora), el("b", {}, a.nombre), el("span", { class: "der muted peq" }, a.evento))),
      (j.actividad_hoy || []).length ? null : el("p", { class: "muted" }, "Nadie ha entrado hoy."));
  },
  pintarRanking() {
    const k = this.orden, lista = ((this.datos || {}).estadisticas || []).slice();
    lista.sort((a, b) => k === "nombre" ? a.nombre.localeCompare(b.nombre) : (b[k] ?? -1) > (a[k] ?? -1) ? 1 : -1);
    vaciar(this.rk, lista.map(s => el("tr", { class: (this.online || []).includes(s.nombre) ? "online" : "" },
      el("td", {}, el("span", { class: "td-jug" }, avatar(s.nombre), s.nombre)), el("td", { class: "num" }, num(s.horas_jugadas)), el("td", { class: "num" }, s.muertes), el("td", { class: "num" }, s.mobs_matados),
      el("td", { class: "num" }, s.jugadores_matados), el("td", { class: "num" }, s.bloques_minados), el("td", { class: "num" }, num(s.km_caminados)),
      el("td", {}, (s.ultima_vez || "—").replace("T", " ")))));
  },
  async elegir(titulo) {
    if (this.sel) return this.sel;
    if (!(this.online || []).length) { aviso("No hay jugadores conectados.", "mal"); return null; }
    const s = el("select", {}, this.online.map(n => el("option", { value: n }, n)));
    return await modal(titulo, el("div", { class: "campo" }, el("label", {}, "Jugador"), s), [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Aceptar", valor: () => s.value }]);
  },
  async mensaje(todos) {
    const destino = todos ? "@a" : await this.elegir("Mensaje privado");
    if (!destino) return;
    const t = await pedir([orbe("mensaje"), todos ? "Mensaje a todos" : `Mensaje para ${destino}`], "Mensaje");
    if (t) hacer({ tipo: "mensaje", destino, texto: t }, "Mensaje enviado.");
  },
  async teletransportar() {
    const j = await this.elegir("Teletransportar"); if (!j) return;
    const yo = (this.datos.conectados || []).find(c => c.nombre === j) || {};
    const otros = this.online.filter(n => n !== j);
    const modo = el("select", {}, el("option", { value: "jugador" }, "Junto a otro jugador"), el("option", { value: "coords" }, "A unas coordenadas"));
    const destJ = el("select", {}, otros.length ? otros.map(n => el("option", { value: n }, n)) : el("option", { value: "" }, "(no hay otros jugadores)"));
    const [x, y, z] = (yo.pos || [0, 80, 0]).map(v => el("input", { type: "number", value: String(v) }));
    const dim = el("select", {}, el("option", { value: "overworld" }, "Mundo normal"), el("option", { value: "nether" }, "Nether"), el("option", { value: "end" }, "End"));
    const bloqueJ = el("div", { class: "campo" }, el("label", {}, "Llevar junto a"), destJ);
    const bloqueC = el("div", { class: "oculto" }, el("div", { class: "fila-campos" }, ["X", "Y", "Z"].map((t, i) => el("div", { class: "campo" }, el("label", {}, t), [x, y, z][i]))),
      el("div", { class: "campo" }, el("label", {}, "Dimension"), dim));
    if (!otros.length) modo.value = "coords";
    const cambiar = () => { bloqueJ.classList.toggle("oculto", modo.value !== "jugador"); bloqueC.classList.toggle("oculto", modo.value !== "coords"); };
    modo.addEventListener("change", cambiar); cambiar();
    const ok = await modal([orbe("tp", "verde"), `Teletransportar a ${j}`], el("div", {}, el("div", { class: "campo" }, el("label", {}, "Destino"), modo), bloqueJ, bloqueC,
      el("p", { class: "muted peq" }, `Posicion actual: ${(yo.pos || []).join(" ")} (${yo.dimension || "?"})`)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Teletransportar", icono: "tp", clase: "verde", valor: true }]);
    if (!ok) return;
    const destino = modo.value === "jugador" ? { tipo: "jugador", jugador: destJ.value }
      : { tipo: "coords", x: Number(x.value), y: Number(y.value), z: Number(z.value), dim: dim.value };
    hacer({ tipo: "teleport", jugador: j, destino }, `${j} fue teletransportado.`);
  },
  async expulsar() {
    const j = await this.elegir("Expulsar"); if (!j) return;
    const razon = await pedir([orbe("puerta", "naranja"), `Expulsar a ${j}`], "Razon (opcional)", "", "Podra volver a entrar si esta en la lista blanca.");
    if (razon === null) return;
    hacer({ tipo: "expulsar", nombre: j, razon }, `${j} fue expulsado.`);
  },
  async wlAgregar() {
    const n = await pedir([orbe("mas", "verde"), "Agregar a la lista blanca"], "Nombre exacto del jugador", "",
      "Bedrock: pon un punto antes del nombre (ej: .Steve123). Si nunca ha entrado, apaga la lista un momento, deja que entre y luego agregalo.");
    if (n) { await hacer({ tipo: "whitelist", op: "add", nombre: n }); this.cargar(); }
  },
  async wlQuitar(n) {
    if (await confirmar("Quitar de la lista", `¿Quitar a ${n}? Ya no podra entrar.`, true)) { await hacer({ tipo: "whitelist", op: "remove", nombre: n }); this.cargar(); }
  },
  async wlCambiar() {
    const activa = this.datos && this.datos.whitelist_activa;
    if (activa && !await confirmar("Apagar la lista blanca", "Cualquier persona con la direccion del servidor podra entrar.", true)) return;
    await hacer({ tipo: "whitelist", op: activa ? "off" : "on" }); this.cargar();
  }
});

// ============================================================ CONSOLA Y ASISTENTE DE COMANDOS
const OPC = {
  modo: [["survival", "Supervivencia"], ["creative", "Creativo"], ["adventure", "Aventura"], ["spectator", "Espectador"]],
  dif: [["peaceful", "Pacifico"], ["easy", "Facil"], ["normal", "Normal"], ["hard", "Dificil"]],
  valor: [["true", "Activado"], ["false", "Desactivado"]],
  efecto: [["speed", "Velocidad"], ["haste", "Prisa minera"], ["strength", "Fuerza"], ["jump_boost", "Super salto"], ["regeneration", "Regeneracion"],
    ["resistance", "Resistencia"], ["fire_resistance", "Resistencia al fuego"], ["water_breathing", "Respirar bajo el agua"], ["night_vision", "Vision nocturna"],
    ["invisibility", "Invisibilidad"], ["slow_falling", "Caida lenta"], ["glowing", "Brillar (se ve a traves de paredes)"]],
  estructura: [["#minecraft:village", "Aldea"], ["minecraft:stronghold", "Fortaleza (portal al End)"], ["minecraft:ancient_city", "Ciudad antigua"],
    ["minecraft:trial_chambers", "Camaras de desafio"], ["minecraft:mansion", "Mansion del bosque"], ["minecraft:monument", "Monumento oceanico"],
    ["#minecraft:ruined_portal", "Portal en ruinas"], ["minecraft:fortress", "Fortaleza del Nether"], ["minecraft:bastion_remnant", "Bastion del Nether"]],
};
const OBJETOS = ["diamond", "iron_ingot", "gold_ingot", "emerald", "netherite_ingot", "coal", "cooked_beef", "bread", "golden_apple", "golden_carrot",
  "torch", "oak_log", "oak_planks", "cobblestone", "stone_bricks", "glass", "white_bed", "chest", "crafting_table", "furnace",
  "diamond_pickaxe", "diamond_sword", "diamond_axe", "bow", "arrow", "shield", "elytra", "firework_rocket", "ender_pearl", "totem_of_undying",
  "experience_bottle", "name_tag", "saddle", "lead", "bucket", "water_bucket", "shulker_box", "spyglass"];
const J = { tipo: "jugador" }, N = (min, max, def, etiqueta) => ({ tipo: "numero", min, max, def, etiqueta });
const COMANDOS = [
  { grupo: "Tiempo y clima", icono: "sol", lista: [
    { n: "Hacer de dia", d: "Pone la hora en la manana.", c: "time set day" },
    { n: "Hacer de noche", d: "Pone la hora en la noche.", c: "time set night" },
    { n: "Mediodia", d: "El sol en lo mas alto.", c: "time set noon" },
    { n: "Quitar la lluvia", d: "Cielo despejado.", c: "weather clear" },
    { n: "Hacer llover", d: "Empieza a llover.", c: "weather rain" },
    { n: "Tormenta", d: "Lluvia con rayos.", c: "weather thunder" }] },
  { grupo: "Jugadores", icono: "usuario", lista: [
    { n: "Cambiar modo de juego", d: "Supervivencia, creativo, aventura o espectador.", c: "gamemode {modo} {jugador}", campos: { modo: { tipo: "opcion", etiqueta: "Modo" }, jugador: J } },
    { n: "Curar", d: "Le llena la vida al momento.", c: "effect give {jugador} minecraft:instant_health 1 10", campos: { jugador: J } },
    { n: "Quitar el hambre", d: "Le llena la comida.", c: "effect give {jugador} minecraft:saturation 1 20", campos: { jugador: J } },
    { n: "Dar experiencia", d: "Le suma niveles de experiencia.", c: "xp add {jugador} {niveles} levels", campos: { jugador: J, niveles: N(1, 100, 5, "Niveles") } },
    { n: "Fijar su punto de aparicion", d: "Reaparecera donde esta parado ahora.", c: "spawnpoint {jugador}", campos: { jugador: J } },
    { n: "Quitar efectos", d: "Le quita todas las pociones y efectos.", c: "effect clear {jugador}", campos: { jugador: J } },
    { n: "Vaciar inventario", d: "Borra TODO lo que lleva encima.", c: "clear {jugador}", campos: { jugador: J }, peligro: true }] },
  { grupo: "Objetos y efectos", icono: "cubo", lista: [
    { n: "Dar objeto", d: "Le da un objeto al jugador.", c: "give {jugador} minecraft:{objeto} {cantidad}", campos: { jugador: J, objeto: { tipo: "objeto", etiqueta: "Objeto (en ingles, ej: diamond)" }, cantidad: N(1, 64, 1, "Cantidad") } },
    { n: "Dar efecto", d: "Como una pocion: velocidad, fuerza, vision nocturna...", c: "effect give {jugador} minecraft:{efecto} {segundos} {nivel}", campos: { jugador: J, efecto: { tipo: "opcion", etiqueta: "Efecto" }, segundos: N(1, 3600, 60, "Segundos"), nivel: N(0, 4, 0, "Fuerza (0 = nivel I)") } }] },
  { grupo: "Mundo", icono: "red", lista: [
    { n: "Dificultad", d: "Que tan peligrosos son los mobs.", c: "difficulty {dif}", campos: { dif: { tipo: "opcion", etiqueta: "Dificultad" } } },
    { n: "Guardar inventario al morir", d: "Si esta activado, nadie pierde sus cosas al morir.", c: "gamerule keepInventory {valor}", alt: "gamerule keep_inventory {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Ciclo de dia y noche", d: "Desactivado = la hora se queda fija.", c: "gamerule doDaylightCycle {valor}", alt: "gamerule advance_time {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Ciclo del clima", d: "Desactivado = el clima no cambia solo.", c: "gamerule doWeatherCycle {valor}", alt: "gamerule advance_weather {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Los mobs rompen bloques", d: "Creepers que destruyen, endermans que roban bloques...", c: "gamerule mobGriefing {valor}", alt: "gamerule mob_griefing {valor}", campos: { valor: { tipo: "opcion", etiqueta: "Estado" } } },
    { n: "Buscar estructura", d: "Dice donde esta la mas cercana a un jugador.", c: "execute as {jugador} at {jugador} run locate structure {estructura}", campos: { jugador: J, estructura: { tipo: "opcion", etiqueta: "Estructura" } } },
    { n: "Guardar el mundo ahora", d: "Escribe el mundo al disco.", c: "save-all" },
    { n: "Borrar objetos tirados", d: "Elimina los objetos sueltos en el suelo (ayuda al lag).", c: "kill @e[type=item]", peligro: true },
    { n: "Tamano del borde del mundo", d: "Limita hasta donde se puede caminar (en bloques de lado).", c: "worldborder set {tamano}", campos: { tamano: N(100, 59999968, 20000, "Tamano") }, peligro: true }] },
  { grupo: "Moderacion", icono: "seguridad", lista: [
    { n: "Decir algo en el chat", d: "Aparece como [Server] en el chat.", c: "say {texto}", campos: { texto: { tipo: "texto", etiqueta: "Mensaje" } } },
    { n: "Expulsar", d: "Lo saca del servidor (puede volver).", c: "kick {jugador} {razon}", campos: { jugador: J, razon: { tipo: "texto", etiqueta: "Razon (opcional)", opcional: true } } },
    { n: "Banear", d: "Le prohibe entrar para siempre.", c: "ban {jugador} {razon}", campos: { jugador: J, razon: { tipo: "texto", etiqueta: "Razon (opcional)", opcional: true } }, peligro: true },
    { n: "Quitar baneo", d: "Le permite volver a entrar.", c: "pardon {jugador}", campos: { jugador: J } },
    { n: "Hacer operador (admin)", d: "Podra usar todos los comandos.", c: "op {jugador}", campos: { jugador: J }, peligro: true },
    { n: "Quitar operador", d: "Ya no podra usar comandos.", c: "deop {jugador}", campos: { jugador: J }, peligro: true }] },
  { grupo: "Informacion", icono: "info", lista: [
    { n: "Jugadores conectados", d: "Lista de quien esta jugando.", c: "list" },
    { n: "Semilla del mundo", d: "El codigo con el que se creo el mundo.", c: "seed" },
    { n: "Ver la lista blanca", d: "Quien tiene permiso de entrar.", c: "whitelist list" },
    { n: "Ver baneados", d: "Quien tiene prohibida la entrada.", c: "banlist" },
    { n: "Fluidez del servidor", d: "TPS y milisegundos por tick.", c: "tick query" }] },
];
const BASICOS = ["list", "say ", "tp ", "give ", "gamemode ", "time set ", "weather ", "difficulty ", "effect give ", "effect clear ", "xp add ", "kick ", "ban ",
  "pardon ", "whitelist add ", "whitelist remove ", "whitelist list", "op ", "deop ", "gamerule ", "save-all", "seed", "tick query", "kill @e[type=item]",
  "clear ", "spawnpoint ", "setworldspawn", "worldborder set ", "locate structure ", "banlist", "tellraw @a "];

definir("consola", {
  cada: null,
  crear(r) {
    this.buscar = el("input", { type: "search", placeholder: "Buscar comando...", "aria-label": "Buscar comando" });
    this.buscar.addEventListener("input", () => this.pintarLista());
    this.lista = el("div", { class: "cmds" });
    this.form = el("div", { class: "columna" });
    this.salida = el("div", { class: "salida consola-salida", "aria-live": "polite" }, "Aqui aparece la respuesta del servidor.\n\n");
    this.libre = el("input", { type: "text", placeholder: "Escribe un comando sin la /", list: "sugerencias", spellcheck: "false", "aria-label": "Comando" });
    this.historial = []; this.pos = 0;
    this.libre.addEventListener("keydown", ev => {
      if (ev.key === "Enter") this.libreEjecutar();
      else if (ev.key === "ArrowUp" && this.historial.length) { this.pos = Math.max(0, this.pos - 1); this.libre.value = this.historial[this.pos]; ev.preventDefault(); }
      else if (ev.key === "ArrowDown" && this.historial.length) { this.pos = Math.min(this.historial.length, this.pos + 1); this.libre.value = this.historial[this.pos] || ""; ev.preventDefault(); }
    });
    vaciar(r,
      el("datalist", { id: "sugerencias" }, BASICOS.map(b => el("option", { value: b }))),
      el("datalist", { id: "objetos" }, OBJETOS.map(o => el("option", { value: o }))),
      el("section", { class: "tarjeta consola" },
        h3(0, 0, "Consola del servidor", el("span", { class: "acciones" }, el("span", { class: "muted peq" }, "Flechas: comandos anteriores"),
          boton("Limpiar", "basura", "mini gris", () => { this.salida.textContent = ""; }))),
        this.salida,
        el("div", { class: "consola-entrada" }, el("span", { class: "prompt", "aria-hidden": "true" }, "/"), this.libre, boton("Ejecutar", "enviar", "", () => this.libreEjecutar()))),
      el("div", { class: "asistente" },
        el("section", { class: "tarjeta" }, h3(0, 0, "Comandos rapidos"), this.buscar, this.lista),
        el("section", { class: "tarjeta" }, h3(0, 0, "Asistente"), this.form)));
    this.pintarLista(); this.elegir(COMANDOS[0].lista[0]);
  },
  async cargar() { try { this.nombres = await jugadoresConocidos(); } catch { this.nombres = { online: [], todos: [] }; } if (this.actual) this.elegir(this.actual); },
  pintarLista() {
    const q = this.buscar.value.trim().toLowerCase();
    vaciar(this.lista, COMANDOS.map(g => {
      const items = g.lista.filter(c => !q || (c.n + " " + c.d + " " + c.c).toLowerCase().includes(q));
      if (!items.length) return null;
      return [el("div", { class: "grupo" }, ico(g.icono), g.grupo), items.map(c => {
        const it = el("div", { class: "item" + (c === this.actual ? " sel" : ""), onclick: () => this.elegir(c) }, el("b", {}, c.n), el("span", {}, c.d));
        c._el = it; return it;
      })];
    }));
  },
  elegir(c) {
    this.actual = c;
    this.lista.querySelectorAll(".item").forEach(i => i.classList.toggle("sel", i === c._el));
    const nombres = this.nombres || { online: [], todos: [] };
    const campos = {};
    const cuerpo = Object.entries(c.campos || {}).map(([k, f]) => {
      let inp;
      if (f.tipo === "jugador") {
        inp = el("input", { type: "text", list: "jug-" + k, placeholder: "Elige o escribe un nombre", value: nombres.online[0] || "", spellcheck: "false" });
        const dl = el("datalist", { id: "jug-" + k }, el("option", { value: "@a" }, "Todos los conectados"),
          nombres.online.map(n => el("option", { value: n }, "conectado")), nombres.todos.filter(n => !nombres.online.includes(n)).map(n => el("option", { value: n })));
        campos[k] = inp; return el("div", { class: "campo" }, el("label", {}, "Jugador"), inp, dl);
      }
      if (f.tipo === "opcion") inp = el("select", {}, (OPC[k] || []).map(([v, t]) => el("option", { value: v }, t)));
      else if (f.tipo === "numero") inp = el("input", { type: "number", min: f.min, max: f.max, value: f.def });
      else if (f.tipo === "objeto") inp = el("input", { type: "text", list: "objetos", value: "diamond", spellcheck: "false" });
      else inp = el("input", { type: "text", maxlength: "200" });
      campos[k] = inp; return el("div", { class: "campo" }, el("label", {}, f.etiqueta || k), inp);
    });
    const vista = el("div", { class: "vista-cmd" });
    const actualizar = () => { const r = this.armar(c, campos); vista.textContent = r.error ? "Falta completar: " + r.error : "/" + r.cmd; };
    Object.values(campos).forEach(i => { i.addEventListener("input", actualizar); i.addEventListener("change", actualizar); });
    vaciar(this.form, el("div", {}, el("div", { class: "cifra" }, c.n), el("p", { class: "muted" }, c.d)),
      c.peligro ? el("div", { class: "etiqueta-peligro separado" }, ico("alerta"), "Comando delicado: te pedira confirmacion") : null,
      cuerpo.length ? el("div", { class: "fila-campos separado" }, cuerpo) : el("p", { class: "muted separado" }, "Este comando no necesita datos."),
      el("div", { class: "campo" }, el("label", {}, "Se enviara:"), vista),
      el("div", { class: "grupo-btn" }, boton("Ejecutar", "enviar", c.peligro ? "naranja" : "verde", () => this.ejecutarAsistente(c, campos))));
    actualizar();
  },
  armar(c, campos) {
    let cmd = c.c;
    for (const [k, f] of Object.entries(c.campos || {})) {
      const v = String(campos[k].value || "").trim();
      if (!v && !f.opcional) return { error: f.etiqueta || "Jugador" };
      if (f.tipo === "jugador" && v !== "@a" && !/^\.?[A-Za-z0-9_]{1,16}$/.test(v)) return { error: "nombre de jugador valido" };
      if (f.tipo === "numero" && (isNaN(Number(v)) || Number(v) < f.min || Number(v) > f.max)) return { error: `${f.etiqueta} entre ${f.min} y ${f.max}` };
      if (f.tipo === "objeto" && !/^[a-z0-9_]{2,40}$/.test(v)) return { error: "objeto en ingles (ej: diamond)" };
      if (/[\r\n]/.test(v)) return { error: "texto valido" };
      cmd = cmd.split("{" + k + "}").join(v);
    }
    return { cmd: cmd.replace(/\s+/g, " ").trim(), alt: c.alt ? c.alt.replace("{valor}", (campos.valor || {}).value || "") : null };
  },
  escribir(cmd, resp) {
    this.salida.textContent += `> ${cmd}\n${resp || "(sin respuesta)"}\n\n`;
    this.salida.scrollTop = this.salida.scrollHeight;
  },
  async enviar(cmd) {
    try { const r = await api("/api/accion", { tipo: "rcon", comando: cmd }); return r.mensaje || ""; }
    catch (e) { return "Error: " + e.message; }
  },
  async ejecutarAsistente(c, campos) {
    const r = this.armar(c, campos);
    if (r.error) return aviso("Falta completar: " + r.error, "mal");
    if (c.peligro && !await confirmar("Comando delicado", `Se ejecutara: /${r.cmd}  ¿Continuar?`, true)) return;
    const resp = await this.enviar(r.cmd);
    this.escribir(r.cmd, resp);
    if (r.alt && /unknown|incorrect|invalid|expected|desconocid/i.test(resp)) this.escribir(r.alt, await this.enviar(r.alt));
    aviso("Comando enviado.");
  },
  async libreEjecutar() {
    const c = this.libre.value.trim().replace(/^\//, ""); if (!c) return;
    if (/^(stop|ban |op |deop|kill @|whitelist off|save-off|clear )/i.test(c) && !await confirmar("Comando delicado", `"${c}" puede afectar a los jugadores o al servidor. ¿Ejecutarlo?`, true)) return;
    this.historial.push(c); this.pos = this.historial.length; this.libre.value = "";
    this.escribir(c, await this.enviar(c));
  }
});

// ============================================================ RESPALDOS
definir("deshacer", {
  cada: null,
  crear(r) {
    this.salida = nuevaSalida();
    this.resp = el("div");
    this.diario = el("div");
    const ay = ayuda("Se hace uno solo cada dia y se guardan los ultimos 7. Antes de crear otro servidor (otra version o tipo) se hace uno siempre. Restaurar devuelve el mundo a ese momento (el mundo actual se guarda aparte por si acaso).");
    vaciar(r, barraPag(el("p", { class: "muted" }, "Copias del mundo para volver atras si algo sale mal."), el("span", { class: "espacio" }),
        ay.boton, boton("Crear respaldo ahora", "mas", "", () => this.respaldoAhora())),
      ay.texto, this.diario, this.resp, resultado(this.salida));
  },
  pintarDiario(o) {          // solo en Windows: el respaldo diario lo hace el vigilante de BlockHost
    if (!o) return vaciar(this.diario);
    if (this.diario.contains(document.activeElement)) return;
    const sw = interruptor(o.respaldo_diario, { "aria-label": "Respaldo diario" });
    const hora = el("input", { type: "time", value: o.hora_respaldo || "04:00", "aria-label": "Hora del respaldo diario", disabled: !o.respaldo_diario });
    const guardar = async cambios => {
      sw.disabled = hora.disabled = true;
      const r = await hacer({ tipo: "opciones_windows", cambios }, "Guardado.");
      if (!r.ok) sw.checked = !!o.respaldo_diario;
      sw.disabled = false; hora.disabled = !sw.checked;
    };
    sw.addEventListener("change", () => guardar({ respaldo_diario: sw.checked }));
    hora.addEventListener("change", () => { if (/^\d{2}:\d{2}$/.test(hora.value)) guardar({ hora_respaldo: hora.value }); });
    vaciar(this.diario, el("div", { class: "ajustes-rejilla fila-diario" }, control("Respaldo diario", sw), control("Hora", hora)),
      el("p", { class: "muted peq" }, "Si la computadora esta apagada a esa hora, se hace en cuanto se prenda."));
  },
  async cargar() {
    const rs = await api("/api/respaldos");
    guardarInfoRespaldos(rs);
    this.pintarDiario(rs.diario);
    this.cantidad = rs.respaldos.length;
    const hace = t => { const d = (Date.now() / 1000 - t) / 86400; return d < 1 ? "hoy" : d < 2 ? "ayer" : `hace ${Math.floor(d)} dias`; };
    vaciar(this.resp, rs.respaldos.length ? el("div", { class: "lista-filas" }, rs.respaldos.map((b, i) => { const f = new Date(b.fecha * 1000);
      return el("div", { class: "fila-item" },
        orbe("guardar", i === 0 ? "" : "gris"),
        el("div", { class: "fila-item-txt" },
          el("b", {}, f.toLocaleDateString(IDIOMAS.local, { weekday: "long", day: "numeric", month: "long" })),
          el("span", { class: "muted peq" }, `${f.toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" })} · ${hace(b.fecha)}`)),
        i === 0 ? el("span", { class: "pill ok" }, "El mas nuevo") : null,
        el("span", { class: "fila-item-tam muted num" }, b.mb + " MB"),
        el("div", { class: "grupo-btn" },
          boton("Restaurar", "historial", "mini gris", () => this.restaurar(b)),
          botonIco("descarga", "mini gris", "Copiar a esta PC", () => this.copiar(b)),
          botonIco("basura", "mini rojo", "Borrar respaldo", () => this.borrar(b)))); }))
      : el("section", { class: "tarjeta" }, vacioBonito("guardar", "No hay respaldos todavia", "Se crea uno solo cada dia, o puedes crear uno ahora.",
        boton("Crear respaldo ahora", "mas", "mini", () => this.respaldoAhora()))));
  },
  async respaldoAhora() {
    if (!await confirmar("Crear respaldo", "Se guarda una copia del mundo ahora mismo (tarda 1 o 2 minutos, el servidor sigue funcionando). Si ya hay 7, se borra el mas viejo.")) return;
    aviso("Creando respaldo... puede tardar 1 o 2 minutos.");
    const r = await hacer({ tipo: "respaldo_ahora" }, "Respaldo creado.");
    this.salida.textContent = r.mensaje || ""; this.cargar();
  },
  async borrar(b) {
    const fecha = new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local);
    const extra = this.cantidad <= 1 ? " ¡Es el UNICO respaldo que tienes! Si lo borras no podras recuperar el mundo si algo pasa." : "";
    if (!await confirmar("Borrar respaldo", `¿Borrar para siempre el respaldo del ${fecha} (${b.mb} MB)?${extra}`, true)) return;
    await hacer({ tipo: "borrar_respaldo", archivo: b.archivo }, "Respaldo borrado."); this.cargar();
  },
  async copiar(b) {
    aviso(`Copiando ${b.mb} MB a esta computadora... puede tardar unos minutos.`);
    const r = await hacer({ tipo: "copiar_respaldo", archivo: b.archivo });
    if (r.ok) this.salida.textContent = r.mensaje;
  },
  async restaurar(b) {
    const inp = el("input", { type: "text", placeholder: "RESTAURAR" });
    const fecha = new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local);
    const ok = await modal([orbe("alerta", "rojo"), "Restaurar el mundo"], el("div", {},
      el("p", {}, `El mundo volvera a como estaba el ${fecha}. Todo lo construido despues se perdera del mundo activo.`),
      el("p", {}, "El servidor se apagara unos minutos. El mundo actual NO se borra: se guarda como copia aparte."),
      el("div", { class: "campo separado" }, el("label", {}, "Escribe RESTAURAR para confirmar"), inp)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Restaurar", clase: "rojo", valor: () => inp.value === "RESTAURAR" }]);
    if (!ok) return;
    aviso("Restaurando el mundo... no cierres el programa.");
    const r = await hacer({ tipo: "restaurar", archivo: b.archivo }, "Mundo restaurado.");
    this.salida.textContent = r.mensaje || "";
  }
});

// ============================================================ MUNDOS
const fechaCorta = s => s ? new Date(s * 1000).toLocaleString(IDIOMAS.local, { dateStyle: "medium", timeStyle: "short" }) : "—";
const TIPOS_MUNDO = [["normal", "Normal", "El mundo de siempre."], ["plano", "Plano", "Todo plano, ideal para construir."],
  ["grandes", "Biomas grandes", "Como el normal, pero cada bioma es mucho mas grande."],
  ["amplificado", "Amplificado", "Montanas gigantes. MUY pesado para la PC del servidor."]];
const NOMBRE_MUNDO_RE = /^[A-Za-z0-9_-]{1,40}$/;
const SI_NO = [["true", "Si"], ["false", "No"]];
const AJUSTES_INFO = [
  ["motd", "Mensaje en la lista", "texto"],
  ["difficulty", "Dificultad", [["peaceful", "Pacifico"], ["easy", "Facil"], ["normal", "Normal"], ["hard", "Dificil"]]],
  ["gamemode", "Modo de juego (nuevos)", [["survival", "Supervivencia"], ["creative", "Creativo"], ["adventure", "Aventura"], ["spectator", "Espectador"]]],
  ["force-gamemode", "Forzar ese modo al entrar", SI_NO],
  ["pvp", "PVP (pelear entre jugadores)", SI_NO],
  ["hardcore", "Hardcore (una sola vida)", SI_NO],
  ["allow-flight", "Permitir volar", SI_NO],
  ["allow-nether", "Permitir el Nether", SI_NO],
  ["spawn-monsters", "Aparecen monstruos", SI_NO], ["spawn-animals", "Aparecen animales", SI_NO], ["spawn-npcs", "Aparecen aldeanos", SI_NO],
  ["enable-command-block", "Bloques de comandos", SI_NO],
  ["max-players", "Maximo de jugadores", [1, 100], "jugadores"],
  ["spawn-protection", "Proteccion del spawn (0 = no)", [0, 64], "bloques"],
  ["view-distance", "Distancia de vision", [3, 16], "chunks"],
  ["simulation-distance", "Distancia de simulacion", [3, 16], "chunks"],
  ["player-idle-timeout", "Expulsar inactivos (0 = nunca)", [0, 240], "min"]];
const REGLAS_INFO = { keep_inventory: "Conservar el inventario al morir", mob_griefing: "Creepers y mobs rompen bloques",
  advance_time: "Ciclo de dia y noche", advance_weather: "Cambios de clima", spawn_mobs: "Aparecen mobs", pvp: "PVP (pelear entre jugadores)",
  fire_damage: "Dano por fuego", fall_damage: "Dano por caida", immediate_respawn: "Reaparecer sin pantalla de muerte",
  players_sleeping_percentage: "% de jugadores que deben dormir para pasar la noche" };
const sino = v => v === true || v === "true" || v === "1" ? "Si" : v === false || v === "false" || v === "0" ? "No" : v;
// Cambios grandes (mundos y mods): bloquea la pagina mientras trabaja, muestra el resultado y recarga.
async function operacionLarga(pag, texto, datos, exito) {
  if (pag.ocupado) return aviso("Ya hay un cambio en curso, espera.", "mal");
  pag.ocupado = true; pag.raiz.classList.add("ocupado");
  vaciar(pag.estado, alerta("INFO", texto, "No cierres el programa. Si el servidor se reinicia, tarda de 1 a 3 minutos."));
  pag.salida.textContent = "Trabajando...";
  try {
    const r = await hacer(datos, exito);
    pag.salida.textContent = r.mensaje || (r.ok ? "Hecho." : "No se pudo.");
    vaciar(pag.estado, r.ok ? null : alerta("CRITICO", "Algo no se aplico", "Mira el resultado abajo: dice que se aplico y que no, y por que."));
  } finally {
    pag.ocupado = false; pag.raiz.classList.remove("ocupado");
    pag.cargar().catch(e => aviso(e.message, "mal"));
  }
}

// Cambios que reinician el servidor: ahora, cuando no haya nadie, o pendiente hasta pulsar "Aplicar ahora".
async function preguntarCuando(titulo, texto, peligro) {
  let elegido = "ahora";
  const OPS = [["ahora", "play", "verde", "Ahora", "El servidor se reinicia ya (1 a 3 minutos). Los que esten jugando saldran."],
    ["vacio", "jugadores", "aqua", "Cuando no haya nadie conectado", "Se aplica solo en cuanto el ultimo jugador salga. Deja el programa abierto."],
    ["manual", "reloj", "naranja", "Dejarlo pendiente", "Se guarda en la lista de cambios pendientes y lo aplicas tu con el boton \"Aplicar ahora\"."]];
  const ops = el("div", { class: "opciones" }, OPS.map(([v, i, c, t, d]) => el("button", { class: "opcion" + (v === "ahora" ? " activo" : ""), type: "button",
    onclick: ev => { elegido = v; ops.querySelectorAll(".opcion").forEach(o => o.classList.toggle("activo", o === ev.currentTarget)); } },
    orbe(i, c), el("div", {}, el("b", {}, t), el("span", {}, d)))));
  const ok = await modal([orbe(peligro ? "alerta" : "reiniciar", peligro ? "rojo" : ""), titulo], el("div", { class: "columna" },
    el("p", {}, texto), el("div", { class: "campo" }, el("label", {}, "Este cambio necesita reiniciar el servidor. ¿Cuando lo aplico?"), ops)),
    [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Continuar", clase: peligro ? "rojo" : "", valor: true }]);
  return ok ? elegido : null;
}
async function cambioConReinicio(pag, titulo, texto, trabajando, datos, peligro) {
  const cuando = await preguntarCuando(titulo, texto, peligro);
  if (!cuando) return false;
  if (cuando === "ahora") await operacionLarga(pag, trabajando, { ...datos, cuando });
  else { const r = await hacer({ ...datos, cuando }); if (r.mensaje) pag.salida.textContent = r.mensaje; }
  await Pendientes.cargar();
  return true;
}

// Barra de cambios pendientes (arriba de todas las paginas)
const Pendientes = {
  caja: null, datos: { lista: [] }, aplicando: false,
  async cargar() {
    if (!sesionActiva) return;
    try { this.datos = await api("/api/pendientes", {}); } catch { return; }
    const d = this.datos, firma = JSON.stringify([(d.lista || []).map(p => p.id), !!d.aplicando, d.ultimo && d.ultimo.hora]);
    if (this.firma !== undefined && firma !== this.firma && actual === "contenido" && PAGINAS.contenido) PAGINAS.contenido.cargar().catch(() => {});
    this.firma = firma;
    this.pintar();
  },
  de(tipo) { return (this.datos.lista || []).filter(p => p.tipo === tipo); },
  textoCuando(p) { return p.cuando === "vacio" ? "Se aplica cuando no haya nadie conectado" : "Se aplica al pulsar \"Aplicar ahora\" arriba"; },
  hayEsperaVacio() { return (this.datos.lista || []).some(p => p.cuando === "vacio"); },
  pintar() {
    if (!this.caja) { this.caja = el("div", { class: "pendientes" }); $(".contenido").prepend(this.caja); }
    const d = this.datos, lista = d.lista || [];
    const partes = [];
    if (d.aplicando) partes.push(alerta("INFO", "Aplicando cambios al servidor ahora mismo...", d.aplicando.join(" · ") + " — tarda de 1 a 3 minutos, no cierres el programa."));
    if (d.ultimo && d.ultimo.hora * 1000 > (Number(localStorage.getItem("pendVisto")) || 0))
      partes.push(alerta(d.ultimo.ok ? "OK" : "CRITICO", d.ultimo.ok ? "Se aplicaron los cambios pendientes" : "Los cambios pendientes no funcionaron (se deshicieron)",
        d.ultimo.mensaje, boton("Entendido", "check", "mini gris", () => { localStorage.setItem("pendVisto", String(Date.now())); this.pintar(); })));
    if (lista.length && !d.aplicando) partes.push(el("div", { class: "tarjeta pend-caja" },
      h3("reloj", "naranja", `Cambios pendientes (${lista.length})`, el("span", { class: "acciones" },
        boton("Aplicar ahora", "play", "mini verde", () => this.aplicar()),
        boton("Descartar todos", "basura", "mini gris", () => this.quitar("todos")))),
      el("div", { class: "lista" }, lista.map(p => el("div", { class: "item" },
        ico(p.cuando === "vacio" ? "jugadores" : "reloj"), el("span", {}, p.desc),
        el("span", { class: "der grupo-btn" }, el("span", { class: "muted peq" }, p.cuando === "vacio" ? "cuando no haya nadie" : "esperando el boton"),
          botonIco("basura", "mini gris", "Quitar este cambio", () => this.quitar(p.id)))))),
      this.hayEsperaVacio() ? el("p", { class: "muted peq" }, "Deja el programa abierto: la sesion no se cerrara sola mientras espera a que no haya nadie.") : null));
    vaciar(this.caja, partes);
  },
  async aplicar() {
    const n = (this.datos.lista || []).length;
    if (!await confirmar("Aplicar cambios pendientes", `Se aplicaran ${n} cambio(s) con un solo reinicio del servidor (1 a 3 minutos). Los que esten jugando saldran.`)) return;
    aviso("Aplicando cambios... no cierres el programa.");
    this.datos.aplicando = (this.datos.lista || []).map(p => p.desc); this.pintar();
    await hacer({ tipo: "pendientes_aplicar" });
    await this.cargar();
    for (const p of ["mundos", "contenido", "ajustes"]) if (actual === p) PAGINAS[p].cargar().catch(() => {});
  },
  async quitar(id) {
    if (id === "todos" && !await confirmar("Descartar cambios", "¿Descartar todos los cambios pendientes? No se aplicara ninguno.")) return;
    await hacer({ tipo: "pendientes_quitar", id }); this.cargar();
  }
};

definir("mundos", {
  cada: null,
  crear(r) {
    this.estado = el("div"); this.resumen = el("div", { class: "resumen-linea" }); this.tabla = el("div");
    this.salida = nuevaSalida();
    const ay = ayuda("Solo se juega un mundo a la vez. Los demas quedan guardados y puedes volver a ellos cuando quieras. Cada mundo tiene su propia lista blanca, inventarios y casas; los administradores y los mods son los mismos en todos.");
    this.reglas = el("div", { class: "ajustes-rejilla" }, el("p", { class: "muted" }, "Cargando..."));
    vaciar(r, barraPag(this.resumen, el("span", { class: "espacio" }), ay.boton,
        botonIco("reiniciar", "gris", "Actualizar", () => this.cargar().catch(e => aviso(e.message, "mal"))),
        boton("Crear mundo", "mas", "", () => this.nuevo())),
      ay.texto, this.estado, this.tabla,
      el("section", { class: "tarjeta" }, h3(0, 0, "Reglas del mundo activo", el("span", { class: "muted peq" }, "Se aplican al instante"),
          el("span", { class: "acciones" }, boton("Ajustes del servidor", "engranaje", "mini gris", () => irA("ajustes/mundo")),
            botonIco("reiniciar", "mini gris", "Volver a leer las reglas", () => this.cargarReglas()))),
        this.reglas),
      resultado(this.salida));
  },
  async cargarReglas() {
    vaciar(this.reglas, el("p", { class: "muted" }, "Cargando..."));
    let r; try { r = await api("/api/reglas", {}); } catch (e) { return vaciar(this.reglas, alerta("AVISO", "No se pudieron leer las reglas", e.message)); }
    const filas = Object.entries(REGLAS_INFO).filter(([k]) => r.reglas[k]).map(([k, t]) => {
      const g = r.reglas[k];
      if (g.tipo === "bool") {
        const chk = interruptor(g.valor === "true");
        chk.addEventListener("change", async () => {
          const res = await hacer({ tipo: "regla", nombre: g.nombre, valor: chk.checked ? "true" : "false" }, `${t}: ${chk.checked ? "Si" : "No"}`);
          if (!res.ok) chk.checked = !chk.checked;
        });
        return control(t, chk);
      }
      const inp = el("input", { type: "number", min: 0, max: 100, value: g.valor, class: "corto", "aria-label": t });
      return control(t, [inp, botonIco("check", "mini gris", "Aplicar", () => hacer({ tipo: "regla", nombre: g.nombre, valor: String(Math.max(0, Math.min(100, parseInt(inp.value) || 0))) }, "Regla cambiada."))], "div");
    });
    vaciar(this.reglas, filas.length ? filas : el("p", { class: "muted" }, "El servidor no respondio con las reglas (¿esta apagado?)."));
  },
  async detalles(m) {
    let d; try { d = await api("/api/mundos/detalle", { nombre: m.nombre }); } catch (e) { return aviso(e.message, "mal"); }
    const tabla = (pares) => el("div", {}, pares.filter(p => p[1] !== undefined && p[1] !== null && p[1] !== "").map(([k, v]) => fila(k, String(v))));
    const reglas = Object.entries(d.reglas || {});
    await modal([orbe("red", "verde"), `Mundo "${m.nombre}"`], el("div", { class: "columna detalle-mundo" },
      d.error ? alerta("AVISO", d.error) : null,
      el("div", { class: "detalle-grid" }, tabla([["Version de Minecraft", d.version + (d.version_snapshot ? " (snapshot)" : "")], ["Version de datos", d.version_datos],
        ["Semilla", d.semilla], ["Tipo de mundo", d.tipo], ["Modo de juego", d.modo], ["Dificultad", d.dificultad + (d.dificultad_bloqueada ? " (bloqueada)" : "")],
        ["Hardcore", sino(d.hardcore)], ["Trucos (comandos)", sino(d.trucos)], ["Estructuras (aldeas, templos)", sino(d.estructuras)],
        ["Punto de aparicion (spawn)", d.spawn], ["Dia del juego", d.dia], ["Clima", d.tormenta ? "tormenta" : d.lluvia ? "lluvia" : "despejado"],
        ["Nether / End explorados", `${sino(d.dimensiones?.nether)} / ${sino(d.dimensiones?.end)}`],
        ["Jugadores que han entrado", d.jugadores_guardados], ["Tamano", mbTxt(d.mb)], ["Ultima vez jugado", fechaCorta(d.ultima_vez)],
        ["Cargado con", (d.mods_detectados || []).join(", ")], ["Nombre interno", d.nombre_interno]])),
      reglas.length ? [el("h3", {}, orbe("cubo", "aqua"), `Reglas guardadas (${reglas.length})`),
        el("div", { class: "lista reglas-lista" }, reglas.map(([k, v]) => fila(k, sino(v))))] : null),
      [{ texto: "Cerrar", valor: true }]);
  },
  async listaBlanca(m) {
    let d; try { d = await api("/api/mundos/lista", { nombre: m.nombre }); } catch (e) { return aviso(e.message, "mal"); }
    const elegidos = new Set(d.jugadores.map(j => j.toLowerCase()));
    const todos = [...new Map([...d.conocidos, ...d.jugadores].map(n => [n.toLowerCase(), n])).values()].sort((a, b) => a.localeCompare(b));
    const caja = el("div", { class: "casillas-lista" });
    const fila = n => { const c = el("input", { type: "checkbox", checked: elegidos.has(n.toLowerCase()), value: n }); return el("label", { class: "item" }, c, n); };
    vaciar(caja, todos.map(fila));
    const nuevo = el("input", { type: "text", placeholder: "Nombre exacto del jugador", maxlength: 17 });
    const agregar = () => { const n = nuevo.value.trim(); if (!/^\.?[A-Za-z0-9_]{1,16}$/.test(n)) return aviso("Nombre no valido.", "mal");
      if (![...caja.querySelectorAll("input")].some(i => i.value.toLowerCase() === n.toLowerCase())) caja.append(fila(n));
      caja.querySelectorAll("input").forEach(i => { if (i.value.toLowerCase() === n.toLowerCase()) i.checked = true; }); nuevo.value = ""; };
    nuevo.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); agregar(); } });
    const ok = await modal([orbe("lista", ""), `Lista blanca de "${m.nombre}"`], el("div", { class: "columna" },
      el("p", { class: "muted peq" }, m.activo ? "Es el mundo activo: los cambios se aplican al instante." :
        (d.propia ? "Se usara cuando cambies a este mundo." : "Este mundo todavia no tiene lista propia: si la guardas aqui, se usara al cambiar a el (si no, usara la lista actual).")),
      el("p", { class: "muted peq" }, "Los administradores pueden entrar aunque no esten en la lista."),
      caja, el("div", { class: "grupo-btn" }, nuevo, boton("Agregar", "mas", "mini", agregar)),
      m.activo ? null : el("p", { class: "muted peq" }, "Solo se pueden agregar jugadores que ya hayan entrado alguna vez al servidor; a los nuevos agregalos cuando este mundo este activo.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar lista", clase: "verde", icono: "guardar", valor: true }]);
    if (!ok) return;
    const jugadores = [...caja.querySelectorAll("input:checked")].map(i => i.value);
    const r = await hacer({ tipo: "lista_mundo", nombre: m.nombre, jugadores });
    if (r.mensaje) this.salida.textContent = r.mensaje;
  },
  async renombrar(m) {
    const nuevo = await pedir("Cambiar nombre del mundo", "Nombre nuevo", m.nombre,
      m.activo ? "Es el mundo que se esta jugando: hay que reiniciar el servidor (te preguntare cuando)." : "El servidor sigue funcionando normal.");
    if (nuevo === null || nuevo === m.nombre) return;
    if (!NOMBRE_MUNDO_RE.test(nuevo)) return aviso("Nombre no valido: usa letras, numeros, - o _ (sin espacios ni acentos).", "mal");
    const datos = { tipo: "mundo_renombrar", nombre: m.nombre, nuevo };
    if (m.activo) await cambioConReinicio(this, "Cambiar nombre del mundo", `"${m.nombre}" pasara a llamarse "${nuevo}".`, `Cambiando el nombre de "${m.nombre}"...`, datos);
    else await operacionLarga(this, `Cambiando el nombre de "${m.nombre}"...`, datos);
  },
  async cargar() {
    const d = await api("/api/mundos"); this.datos = d;
    if (!this.reglasCargadas) { this.reglasCargadas = true; this.cargarReglas(); }
    const libreGB = d.disco_libre_mb / 1024;
    vaciar(this.resumen, el("span", { class: "muted" }, "Jugando: "), el("b", {}, d.mundo_activo),
      el("span", { class: "muted" }, ` · ${d.mundos.length} mundos guardados · `),
      el("span", { class: libreGB < 3 ? "txt-peligro" : "muted" }, `${mbTxt(d.disco_libre_mb)} libres en disco`));
    const orden = d.mundos.slice().sort((a, b) => (b.activo - a.activo) || (a.copia - b.copia) || String(b.jugado || "").localeCompare(String(a.jugado || "")));
    vaciar(this.tabla, cartas(orden.map(m => el("div", { class: "carta carta-mundo" + (m.activo ? " activa" : "") + (m.copia ? " copia" : "") },
      el("div", { class: "carta-cab" }, orbe(m.copia ? "historial" : "red", m.activo ? "" : "gris", true),
        el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, m.nombre),
          el("span", { class: "muted peq" }, `${m.version || "?"} · ${m.tipo || "?"} · ${mbTxt(m.mb)}`)),
        el("span", { class: "espacio" }),
        m.activo ? el("span", { class: "pill ok" }, "Jugando") : m.copia ? el("span", { class: "pill gris" }, "Copia") : null),
      el("span", { class: "muted peq" }, m.copia ? "Se guardo sola al restaurar un respaldo." : "Jugado: " + fechaCorta(m.jugado)),
      el("div", { class: "carta-acciones" },
        m.activo ? null : boton("Jugar", "play", "mini", () => this.cambiar(m)),
        el("span", { class: "espacio" }),
        botonIco("info", "mini gris", "Ver todos los datos del mundo", () => this.detalles(m)),
        botonIco("lista", "mini gris", "Lista blanca de este mundo", () => this.listaBlanca(m)),
        botonIco("lapiz", "mini gris", "Cambiar nombre", () => this.renombrar(m)),
        botonIco("copiar", "mini gris", "Hacer una copia", () => this.duplicar(m)),
        m.activo ? null : botonIco("basura", "mini rojo", "Borrar mundo", () => this.borrar(m))))),
      ["red", "No se encontro ningun mundo", "Crea uno nuevo con el boton de arriba."], "c-mundo"));
  },
  async nuevo() {
    const nombre = el("input", { type: "text", placeholder: "ej: survival2", maxlength: 40 });
    const semilla = el("input", { type: "text", placeholder: "vacio = al azar", maxlength: 40 });
    let tipo = "normal";
    const lista = el("select", {}, el("option", { value: "copiar" }, "Copiar la lista blanca actual"), el("option", { value: "vacia" }, "Empezar vacia (solo entran los administradores)"));
    const ops = el("div", { class: "opciones" }, TIPOS_MUNDO.map(([v, t, desc]) => el("button", { class: "opcion" + (v === "normal" ? " activo" : ""), type: "button",
      onclick: ev => { tipo = v; ops.querySelectorAll(".opcion").forEach(o => o.classList.toggle("activo", o === ev.currentTarget)); } },
      orbe(v === "amplificado" ? "alerta" : "red", v === "amplificado" ? "naranja" : "verde"), el("div", {}, el("b", {}, t), el("span", {}, desc)))));
    const ok = await modal([orbe("red", "verde"), "Crear mundo nuevo"], el("div", { class: "columna" },
      el("div", { class: "campo" }, el("label", {}, "Nombre del mundo (letras, numeros, - o _ ; sin espacios)"), nombre),
      el("div", { class: "campo" }, el("label", {}, "Tipo de mundo"), ops),
      el("div", { class: "campo" }, el("label", {}, "Semilla (opcional)"), semilla),
      el("div", { class: "campo" }, el("label", {}, "Lista blanca del mundo nuevo"), lista),
      el("p", { class: "muted peq" }, "Se pasa a jugar el mundo nuevo. El mundo actual NO se borra: queda guardado en la lista, con su propia lista blanca.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Siguiente", clase: "verde", icono: "flecha", valor: true }]);
    if (!ok) return;
    const n = nombre.value.trim(), s = semilla.value.trim();
    if (!NOMBRE_MUNDO_RE.test(n)) return aviso("Nombre no valido: usa letras, numeros, - o _ (sin espacios ni acentos).", "mal");
    if (this.datos && this.datos.mundos.some(m => m.nombre.toLowerCase() === n.toLowerCase())) return aviso(`Ya existe un mundo llamado "${n}".`, "mal");
    if (!/^-?[A-Za-z0-9_ ]{0,40}$/.test(s)) return aviso("La semilla solo puede tener letras, numeros, espacios o _.", "mal");
    await cambioConReinicio(this, "Crear mundo nuevo", `Se creara el mundo "${n}" (${tipo}) y se pasara a jugar en el. Generarlo tarda de 1 a 3 minutos.`,
      `Creando el mundo "${n}"...`, { tipo: "mundo_crear", nombre: n, tipo_mundo: tipo, semilla: s, lista: lista.value });
  },
  async cambiar(m) {
    await cambioConReinicio(this, "Cambiar de mundo", `Se pasara a jugar "${m.nombre}", con su propia lista blanca. El mundo actual queda guardado.`,
      `Cambiando al mundo "${m.nombre}"...`, { tipo: "mundo_cambiar", nombre: m.nombre });
  },
  async duplicar(m) {
    const destino = await pedir("Hacer copia del mundo", "Nombre de la copia", m.nombre + "-copia",
      "Sirve para probar cosas sin arriesgar el mundo original. El servidor sigue funcionando mientras se copia.");
    if (destino === null) return;
    if (!NOMBRE_MUNDO_RE.test(destino)) return aviso("Nombre no valido: usa letras, numeros, - o _ (sin espacios ni acentos).", "mal");
    await operacionLarga(this, `Copiando "${m.nombre}" (${mbTxt(m.mb)})...`, { tipo: "mundo_duplicar", origen: m.nombre, destino });
  },
  async borrar(m) {
    const inp = el("input", { type: "text", placeholder: m.nombre });
    const ok = await modal([orbe("alerta", "rojo"), "Borrar mundo"], el("div", {},
      el("p", {}, `Se borrara para siempre el mundo "${m.nombre}" (${mbTxt(m.mb)}) con todo lo construido en el.`),
      el("p", { class: "muted peq" }, "Si fue jugado en los ultimos 7 dias, todavia esta dentro de los respaldos diarios."),
      el("div", { class: "campo separado" }, el("label", {}, `Escribe ${m.nombre} para confirmar`), inp)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Borrar para siempre", clase: "rojo", icono: "basura", valor: () => inp.value.trim() === m.nombre }]);
    if (!ok) return;
    await operacionLarga(this, `Borrando "${m.nombre}"...`, { tipo: "mundo_borrar", nombre: m.nombre });
  }
});

// ============================================================ MODS
const CATEGORIAS_MODS = [["", "Populares"], ["optimization", "Rendimiento"], ["utility", "Utilidades"], ["management", "Administracion"],
  ["game-mechanics", "Mecanicas"], ["adventure", "Aventura"], ["worldgen", "Generacion de mundo"], ["storage", "Almacenamiento"],
  ["technology", "Tecnologia"], ["mobs", "Criaturas"]];
const miles = n => n >= 1e6 ? num(n / 1e6, 1) + " M" : n >= 1e3 ? num(n / 1e3, 0) + " mil" : String(n);
definir("mods", {
  cada: null,
  crear(r) {
    this.estado = el("div"); this.instalados = el("div"); this.copias = el("div");
    this.cuenta = el("span", { class: "muted" });
    this.resultados = el("div", { class: "columna" });
    this.salida = nuevaSalida();
    this.categoria = "";
    this.q = el("input", { type: "search", placeholder: "Buscar mods en Modrinth: chunky, spark, backpacks...", "aria-label": "Buscar mods en Modrinth" });
    this.q.addEventListener("keydown", e => { if (e.key === "Enter") this.verResultados(); });
    const chips = el("div", { class: "chips" }, CATEGORIAS_MODS.map(([v, t]) => el("button", { type: "button", class: "chip filtro" + (v === "" ? " activo" : ""),
      onclick: ev => { this.categoria = v; chips.querySelectorAll(".chip").forEach(c => c.classList.toggle("activo", c === ev.currentTarget)); this.verResultados(); } }, t)));
    const ayAgregar = ayuda("Solo aparecen mods para Fabric y esta version del servidor. Se descargan de Modrinth y se revisa su firma antes de instalarlos. Instalar, activar o desactivar un mod reinicia el servidor (ahora, cuando no haya nadie, o cuando tu digas). Si no prende, se deshace solo.");
    const ayCopias = ayuda("Antes de instalar un mod se guarda una copia de todos los mods. Si algo quedo raro, vuelve a una de ellas.", true);
    this.cajaRes = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Resultados", el("span", { class: "acciones" },
      botonIco("x", "mini gris", "Cerrar resultados", () => this.cajaRes.classList.add("oculto")))), this.resultados);
    vaciar(r,
      el("section", { class: "buscador" },
        el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q),
          boton("Buscar", null, "", () => this.verResultados()), ayAgregar.boton),
        chips, ayAgregar.texto),
      this.cajaRes,
      this.estado,
      el("div", { class: "seccion-cab" }, el("h2", {}, "Instalados"), this.cuenta, el("span", { class: "espacio" }),
        boton("Fabric Loader", "engranaje", "mini gris", () => irA("ajustes/loader")),
        botonIco("reiniciar", "mini gris", "Actualizar", () => this.cargar().catch(e => aviso(e.message, "mal")))),
      this.instalados,
      masDetalles("Copias de la carpeta de mods", ayCopias.texto, this.copias),
      resultado(this.salida));
  },
  verResultados() { this.cajaRes.classList.remove("oculto"); this.buscar(); },
  // icono de Modrinth de cada mod instalado (si no esta en Modrinth se queda el cubo)
  iconoMod(m, respaldo) {
    const caja = el("span", { class: "img-remota", "data-archivo": m.archivo }, respaldo);
    const img = (this.iconos || {})[m.archivo];
    if (img) vaciar(caja, el("img", { src: img, alt: "", draggable: "false" }));
    return caja;
  },
  pedirIconos(archivos) {
    const clave = archivos.slice().sort().join("|");
    if (!archivos.length || clave === this.iconosClave) return;
    this.iconosClave = clave;
    api("/api/iconos_mods", {}).then(r => {
      this.iconos = { ...(this.iconos || {}), ...(r.iconos || {}) };
      for (const caja of this.instalados.querySelectorAll(".img-remota[data-archivo]")) {
        const src = this.iconos[caja.dataset.archivo];
        if (!src || caja.querySelector("img")) continue;
        const i = el("img", { src, alt: "", draggable: "false", class: "aparece" });
        vaciar(caja, i);
      }
    }).catch(() => { this.iconosClave = null; });
  },
  async cargar() {
    const d = await api("/api/mundos"); this.datos = d;
    const faltan = d.mods.filter(m => m.falta.length);
    vaciar(this.estado, faltan.length ? alerta("AVISO", "Hay mods a los que les falta otro mod",
      faltan.map(m => `${m.nombre} necesita: ${m.falta.join(", ")}`).join(" · ")) : null);
    const carta = (m, activo) => {
      const sw = interruptor(activo, { "aria-label": (activo ? "Desactivar " : "Activar ") + m.nombre, title: activo ? "Activo" : "Desactivado" });
      sw.addEventListener("change", () => { sw.checked = activo; this.estadoMod(m, activo ? "desactivar" : "activar"); });
      const tam = m.kb >= 1024 ? num(m.kb / 1024, 1) + " MB" : m.kb + " KB";
      return el("div", { class: "carta carta-mod" + (activo ? "" : " apagado") },
        el("div", { class: "carta-cab" }, this.iconoMod(m, orbe("cubo", activo ? ((m.falta || []).length ? "naranja" : "") : "gris", true)),
          el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, m.nombre), el("span", { class: "muted peq" }, `${m.version || "—"} · ${tam}`)),
          el("span", { class: "espacio" }), sw),
        m.descripcion ? el("span", { class: "muted peq recorte" }, m.descripcion) : null,
        activo && (m.lo_usan || []).length ? el("span", { class: "muted peq" }, "Lo necesitan: " + (m.lo_usan || []).join(", ")) : null,
        (m.falta || []).length ? el("div", { class: "etiqueta-peligro peq" }, ico("alerta"), "Le falta: " + (m.falta || []).join(", ")) : null,
        m.entorno === "client" ? el("div", { class: "etiqueta-peligro peq" }, ico("alerta"), "Solo es para el juego, no para servidores") : null,
        activo ? null : el("div", { class: "carta-acciones" }, el("span", { class: "muted peq" }, "Desactivado"), el("span", { class: "espacio" }),
          botonIco("basura", "mini rojo", `Borrar ${m.nombre}`, () => this.borrar(m))));
    };
    // cambios que esperan reinicio: se ven ya en la lista
    const pendEstado = Object.fromEntries(Pendientes.de("mod_estado").map(p => [p.datos.archivo, p]));
    const marcar = (nodo, m) => { const p = pendEstado[m.archivo]; if (p) nodo.append(el("div", { class: "pendiente-nota peq" }, ico("reloj"),
      (p.datos.accion === "activar" ? "Se activara. " : "Se desactivara. ") + Pendientes.textoCuando(p))); return nodo; };
    const pendInst = Pendientes.de("mod_instalar").map(p => {
      if (!this.metaSlug) { try { this.metaSlug = JSON.parse(localStorage.getItem("modsMeta") || "{}"); } catch { this.metaSlug = {}; } }
      const meta = this.metaSlug[p.datos.slug] || {};
      return el("div", { class: "carta carta-mod pendiente" },
        el("div", { class: "carta-cab" }, imagenRemota(meta.icono, orbe("cubo", "", true)),
          el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo" }, meta.titulo || p.desc.replace(/^Instalar el mod /, "")),
            el("span", { class: "muted peq" }, meta.autor ? `por ${meta.autor}` : p.datos.slug)),
          el("span", { class: "espacio" }), el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente")),
        el("div", { class: "pendiente-nota peq" }, ico("reloj"), "Se instalara. " + Pendientes.textoCuando(p)));
    });
    this.cuenta.textContent = `${d.mods.length} activos` + (d.desactivados.length ? ` · ${d.desactivados.length} desactivados` : "") + (pendInst.length ? ` · ${pendInst.length} por instalar` : "");
    vaciar(this.instalados, cartas([...pendInst, ...d.mods.map(m => marcar(carta(m, true), m)), ...d.desactivados.map(m => marcar(carta(m, false), m))],
      ["cubo", "No hay mods", "Busca mods arriba para agregar."], "c-mod"));
    this.pedirIconos([...d.mods, ...d.desactivados].map(m => m.archivo));
    vaciar(this.copias, cartas(d.respaldos_mods.map(c => {
      const f = c.match(/(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/);
      return el("div", { class: "fila-item" }, orbe("carpeta", "gris"),
        el("div", { class: "fila-item-txt" }, el("b", {}, f ? `${f[3]}/${f[2]}/${f[1]} ${f[4]}:${f[5]}` : c)),
        boton("Volver a esta copia", "historial", "mini gris", () => this.restaurar(c)));
    }), ["carpeta", "Todavia no hay copias", "Se guarda una sola antes de instalar un mod."], "lista-filas"));
  },
  async buscar() {
    vaciar(this.resultados, el("p", { class: "muted" }, "Buscando..."));
    let r;
    try { r = await api("/api/mods/buscar", { q: this.q.value.trim().slice(0, 60), categoria: this.categoria }); }
    catch (e) { return vaciar(this.resultados, alerta("AVISO", "No se pudo buscar", e.message)); }
    this.metaSlug = this.metaSlug || (() => { try { return JSON.parse(localStorage.getItem("modsMeta") || "{}"); } catch { return {}; } })();
    for (const m of r.resultados) this.metaSlug[m.slug] = { titulo: m.titulo, icono: m.icono, autor: m.autor };
    const claves = Object.keys(this.metaSlug); for (const k of claves.slice(0, Math.max(0, claves.length - 200))) delete this.metaSlug[k];
    localStorage.setItem("modsMeta", JSON.stringify(this.metaSlug));
    const pend = new Set(Pendientes.de("mod_instalar").map(p => p.datos.slug));
    vaciar(this.resultados, cartas(r.resultados.map(m => el("div", { class: "carta carta-tienda" + (m.instalado ? " instalado" : "") },
      el("div", { class: "carta-cab" }, imagenRemota(m.icono, orbe("cubo", "verde", true)), el("div", { class: "columna apretada" },
        el("b", { class: "carta-titulo" }, m.titulo), el("span", { class: "muted peq" }, `por ${m.autor || "?"}`))),
      el("span", { class: "peq recorte" }, m.descripcion),
      el("div", { class: "grupo-chips" }, chip(miles(m.descargas), "descarga")),
      m.cliente === "required" ? el("div", { class: "etiqueta-peligro peq" }, ico("alerta"), "Los jugadores tambien tendrian que instalarlo (Bedrock no podria entrar)") : null,
      el("div", { class: "carta-acciones" }, m.instalado ? el("span", { class: "pill ok" }, ico("check"), "Instalado")
        : pend.has(m.slug) ? el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente") : boton("Instalar", "descarga", "mini verde", () => this.instalar(m))))),
      ["buscar", "No se encontraron mods", "Prueba con otra palabra (en ingles funciona mejor)."], "c-tienda"));
  },
  async instalar(m) {
    const extra = m.cliente === "required" ? " ATENCION: este mod tambien lo necesitan los jugadores en su juego; los de Bedrock no podrian entrar." : "";
    if (await cambioConReinicio(this, "Instalar mod", `Se instalara "${m.titulo}" (y los mods que necesite). Si el servidor no prende con el mod, se quita solo.${extra}`,
      `Instalando "${m.titulo}"...`, { tipo: "mod_instalar", slug: m.slug, titulo: m.titulo }, !!extra)) {
      await this.cargar().catch(() => {});
      if (!this.cajaRes.classList.contains("oculto")) this.buscar();
    }
  },
  async estadoMod(m, acc) {
    let texto = acc === "activar" ? `Se activara "${m.nombre}".` : `Se desactivara "${m.nombre}" (queda guardado).`;
    if (acc === "desactivar" && m.lo_usan.length) texto += ` CUIDADO: lo necesitan ${m.lo_usan.join(", ")}. Sin el, el servidor probablemente no prenda (si pasa, se vuelve a activar solo).`;
    await cambioConReinicio(this, acc === "activar" ? "Activar mod" : "Desactivar mod", texto,
      `${acc === "activar" ? "Activando" : "Desactivando"} "${m.nombre}"...`, { tipo: "mod_estado", archivo: m.archivo, accion: acc }, acc === "desactivar" && m.lo_usan.length > 0)
      && this.cargar().catch(() => {});
  },
  async borrar(m) {
    if (!await confirmar("Borrar mod", `¿Borrar para siempre "${m.nombre}"? Si lo necesitas despues, lo puedes volver a instalar desde la busqueda.`, true)) return;
    await operacionLarga(this, `Borrando "${m.nombre}"...`, { tipo: "mod_borrar", archivo: m.archivo });
  },
  async restaurar(c) {
    await cambioConReinicio(this, "Volver a una copia de mods", "Los mods volveran a como estaban en esa copia. Los mods actuales se guardan aparte por si acaso.",
      "Devolviendo los mods a la copia...", { tipo: "mods_restaurar", carpeta: c }, true);
  }
});

// ============================================================ TEXTURAS (resource pack del servidor)
const nombreDeEnlace = url => { try { return decodeURIComponent(url.split("/").pop().split("?")[0]) || url; } catch { return url; } };
// datos (titulo, icono, autor) de los paquetes elegidos desde Modrinth, para mostrarlos como "Instalado"
const metaTexturas = {
  todo() { try { return JSON.parse(localStorage.getItem("texturasMeta") || "{}"); } catch { return {}; } },
  de(url) { return this.todo()[url] || null; },
  poner(url, m) { const t = this.todo(); t[url] = m; const k = Object.keys(t); if (k.length > 30) delete t[k[0]]; localStorage.setItem("texturasMeta", JSON.stringify(t)); }
};
definir("texturas", {
  cada: null,
  crear(r) {
    this.salida = nuevaSalida();
    this.estado = el("div");
    this.actual = el("div"); this.resultados = el("div", { class: "columna" });
    this.q = el("input", { type: "search", placeholder: "Buscar paquetes de texturas en Modrinth: faithful, vanilla tweaks...", "aria-label": "Buscar paquetes de texturas" });
    this.q.addEventListener("keydown", e => { if (e.key === "Enter") this.verResultados(); });
    this.url = el("input", { type: "text", placeholder: "https://.../mi-paquete.zip" });
    this.sha = el("input", { type: "text", placeholder: "40 letras y numeros", maxlength: 40 });
    const ayInfo = ayuda("Es el paquete de texturas que el servidor manda a cada jugador al entrar. Solo funciona en Minecraft Java: los jugadores de Bedrock no lo ven. Algunos paquetes (como Fresh Animations) ademas necesitan mods en el juego de cada jugador.");
    this.cajaRes = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Resultados", el("span", { class: "acciones" },
      botonIco("x", "mini gris", "Cerrar resultados", () => this.cajaRes.classList.add("oculto")))), this.resultados);
    vaciar(r,
      el("section", { class: "buscador" },
        el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q),
          boton("Buscar", null, "", () => this.verResultados()), ayInfo.boton),
        el("div", { class: "chips" }, el("button", { type: "button", class: "chip filtro", onclick: () => { this.q.value = ""; this.verResultados(); } }, "Populares")),
        ayInfo.texto),
      this.cajaRes,
      this.estado,
      el("div", { class: "seccion-cab" }, el("h2", {}, "Instalado"), el("span", { class: "espacio" }),
        botonIco("reiniciar", "mini gris", "Actualizar", () => this.cargar().catch(e => aviso(e.message, "mal")))),
      this.actual,
      masDetalles("Usar un enlace propio",
        el("p", { class: "muted peq" }, "El enlace tiene que descargar el .zip directamente. Dropbox funciona cambiando el final a ?dl=1. Google Drive y MediaFire no funcionan."),
        el("label", { class: "campo" }, el("span", {}, "Enlace de descarga directa"), this.url),
        el("label", { class: "campo" }, el("span", {}, "Firma SHA-1 (opcional)"), this.sha),
        el("div", { class: "grupo-btn" }, boton("Usar este enlace", "check", "", () => this.usarEnlace()))),
      resultado(this.salida));
  },
  verResultados() { this.cajaRes.classList.remove("oculto"); return this.buscar(); },
  cartaPaquete(url, extra) {
    const meta = metaTexturas.de(url) || {};
    return el("div", { class: "carta carta-mod" + (extra.pendiente ? " pendiente" : "") },
      el("div", { class: "carta-cab" }, imagenRemota(meta.icono, orbe("pincel", "morado", true)),
        el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo" }, meta.titulo || nombreDeEnlace(url)),
          el("span", { class: "muted peq" }, meta.autor ? `por ${meta.autor}` : "Enlace propio")),
        el("span", { class: "espacio" }), extra.pill),
      ...(extra.cuerpo || []));
  },
  async cargar() {
    const d = await api("/api/mundos"); const aj = d.ajustes || {};
    this.aj = aj;
    const url = aj["resource-pack"] || "", obligatorio = aj["require-resource-pack"] === "true";
    const lista = [];
    const pend = Pendientes.de("ajustes_servidor").filter(p => "resource-pack" in ((p.datos || {}).cambios || {}));
    for (const p of pend) {
      const nuevo = p.datos.cambios["resource-pack"];
      lista.push(nuevo ? this.cartaPaquete(nuevo, { pendiente: true, pill: el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente"),
          cuerpo: [el("div", { class: "pendiente-nota peq" }, ico("reloj"), "Se pondra este paquete. " + Pendientes.textoCuando(p))] })
        : el("div", { class: "pendiente-nota peq" }, ico("reloj"), "Se quitara el paquete actual. " + Pendientes.textoCuando(p)));
    }
    if (url) {
      const sw = interruptor(obligatorio, { "aria-label": "Obligatorio", title: "Obligatorio" });
      sw.addEventListener("change", () => { sw.checked = obligatorio; this.cambiar({ "require-resource-pack": obligatorio ? "false" : "true" },
        obligatorio ? "Cada jugador podra elegir si usa el paquete." : "Quien rechace el paquete no podra entrar al servidor."); });
      lista.push(this.cartaPaquete(url, { pill: el("span", { class: "pill ok" }, ico("check"), "En uso"), cuerpo: [
        el("label", { class: "fila-interruptor peq" }, el("span", {}, "Obligatorio para entrar"), el("span", { class: "espacio" }), sw),
        el("span", { class: "muted peq" }, aj["resource-pack-sha1"] ? "Con firma: el juego lo descarga una sola vez." : "Sin firma: el juego lo puede descargar cada vez."),
        el("div", { class: "carta-acciones" }, el("span", { class: "espacio" }),
          boton("Quitar", "basura", "mini rojo", () => this.cambiar({ "resource-pack": "", "resource-pack-sha1": "", "require-resource-pack": "false" }, "El servidor dejara de mandar el paquete de texturas.", true)))] }));
    }
    vaciar(this.actual, cartas(lista, ["pincel", "Sin paquete de texturas", "Busca uno arriba para que tus amigos lo vean al entrar."], "c-mod"));
  },
  async buscar() {
    vaciar(this.resultados, el("p", { class: "muted" }, "Buscando..."));
    let r; try { r = await api("/api/texturas/buscar", { q: this.q.value.trim().slice(0, 60) }); }
    catch (e) { return vaciar(this.resultados, alerta("AVISO", "No se pudo buscar", e.message)); }
    const actual = (this.aj || {})["resource-pack"] || "";
    const pendientes = Pendientes.de("ajustes_servidor").map(p => ((p.datos || {}).cambios || {})["resource-pack"] || "").filter(Boolean);
    for (const m of r.resultados) if (m.id && actual.includes(`/data/${m.id}/`) && !metaTexturas.de(actual)) metaTexturas.poner(actual, { titulo: m.titulo, icono: m.icono, autor: m.autor });
    vaciar(this.resultados, !r.version_exacta && r.resultados.length ? el("p", { class: "muted peq" }, "No hay resultados hechos para esta version; estos son de otras versiones (pueden verse raros).") : null,
      cartas(r.resultados.map(m => { const enUso = m.id && actual.includes(`/data/${m.id}/`), pend = m.id && pendientes.some(u => u.includes(`/data/${m.id}/`));
        return el("div", { class: "carta carta-tienda" + (enUso ? " instalado" : "") },
          el("div", { class: "carta-cab" }, imagenRemota(m.icono, orbe("pincel", "morado", true)), el("div", { class: "columna apretada" },
            el("b", { class: "carta-titulo" }, m.titulo), el("span", { class: "muted peq" }, `por ${m.autor || "?"}`))),
          el("span", { class: "peq recorte" }, m.descripcion),
          el("div", { class: "grupo-chips" }, chip(miles(m.descargas), "descarga"), (m.versiones || []).length ? chip((m.versiones || []).slice(-1)[0], "cubo") : null),
          el("div", { class: "carta-acciones" }, enUso ? el("span", { class: "pill ok" }, ico("check"), "Instalado")
            : pend ? el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente") : boton("Usar", "check", "mini verde", () => this.usarModrinth(m)))); }),
        ["buscar", "No se encontraron paquetes", "Prueba con otra palabra."], "c-tienda"));
  },
  async preguntarObligatorio(titulo, extra) {
    const chk = el("input", { type: "checkbox" });
    const ok = await modal([orbe("pincel", "morado"), titulo], el("div", { class: "columna" }, extra,
      el("label", { class: "fila" }, el("span", { class: "k" }, "Obligatorio: quien lo rechace no puede entrar"), el("span", { class: "v" }, chk)),
      el("p", { class: "muted peq" }, "Si no es obligatorio, al entrar a cada jugador le sale la pregunta de si quiere usarlo.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Siguiente", icono: "flecha", valor: true }]);
    return ok ? (chk.checked ? "true" : "false") : null;
  },
  async usarModrinth(m) {
    let t; try { t = await api("/api/texturas/elegir", { slug: m.slug }); } catch (e) { return aviso(e.message, "mal"); }
    const obl = await this.preguntarObligatorio(`Usar "${t.titulo}"`, el("div", {},
      fila("Version", t.version), fila("Hecho para", (t.para || []).join(", ")), fila("Tamano", `${t.mb} MB (cada jugador lo descarga una vez)`),
      t.exacta ? null : el("p", { class: "etiqueta-peligro peq" }, ico("alerta"), "No esta hecho para la version del servidor; puede verse raro.")));
    if (obl === null) return;
    metaTexturas.poner(t.url, { titulo: m.titulo, icono: m.icono, autor: m.autor });
    await this.cambiar({ "resource-pack": t.url, "resource-pack-sha1": t.sha1, "require-resource-pack": obl }, `Se pondra "${t.titulo}" como paquete de texturas del servidor.`, false, t.titulo);
  },
  async usarEnlace() {
    const url = this.url.value.trim(), sha = this.sha.value.trim().toLowerCase();
    if (!/^https?:\/\/[^\s"'<>\\]{5,490}$/.test(url)) return aviso("El enlace no es valido: debe empezar con https://", "mal");
    if (/drive\.google\.com|mediafire\.com/i.test(url)) return aviso("Google Drive y MediaFire no sirven: el juego necesita un enlace que descargue el .zip directo.", "mal");
    if (sha && !/^[0-9a-f]{40}$/.test(sha)) return aviso("La firma SHA-1 debe tener 40 letras (a-f) y numeros.", "mal");
    const obl = await this.preguntarObligatorio("Usar un enlace propio", el("p", {}, nombreDeEnlace(url)));
    if (obl === null) return;
    await this.cambiar({ "resource-pack": url, "resource-pack-sha1": sha, "require-resource-pack": obl }, `Se pondra el paquete ${nombreDeEnlace(url)}.`, false, nombreDeEnlace(url).slice(0, 80));
  },
  async cambiar(cambios, texto, peligro, titulo) {
    const datos = { tipo: "ajustes_servidor", cambios }; if (titulo) datos.titulo = titulo;
    if (await cambioConReinicio(this, "Paquete de texturas", texto, "Cambiando el paquete de texturas...", datos, peligro)) {
      await this.cargar().catch(() => {});
      if (!this.cajaRes.classList.contains("oculto")) this.buscar();
    }
  }
});

// ============================================================ CREAR UN SERVIDOR (asistente de 4 pasos)
Object.assign(ICONOS, {      // iconos de los tipos de servidor (solo los usa esta pagina)
  rayo: ["M13 2L4 14h7l-1 8 9-12h-7z"],
  enchufe: ["M9 2v6M15 2v6", "M6 8h12v4a6 6 0 0 1-12 0z", "M12 18v4"],
  pluma: ["M20 4C12 4 6 10 6 18v2", "M6 18c5 0 11-3 13-9", "M10 14h6"],
  parche: ["M4 4h16v16H4z", "M4 12h16M12 4v16", "M7 7h.01M17 17h.01"],
  yunque: ["M3 6h13a4 4 0 0 1-4 4h-1v3h2v3H8v-3h2v-3H8A5 5 0 0 1 3 6z", "M5 20h14", "M8 16l-1 4M16 16l1 4"],
  martillo: ["M13 3l7 7-3 3-7-7z", "M11.5 8.5L3 17l3 3 8.5-8.5"]
});
const TIPOS_SRV = [
  ["vanilla", "cubo", "Vanilla", "Minecraft tal cual, el oficial"],
  ["paper", "rayo", "Paper", "Rapido y con plugins"],
  ["purpur", "enchufe", "Purpur", "Como Paper, con mas opciones"],
  ["fabric", "pluma", "Fabric", "Mods ligeros"],
  ["quilt", "parche", "Quilt", "Mods ligeros, compatible con Fabric"],
  ["forge", "yunque", "Forge", "Mods grandes y modpacks"],
  ["neoforge", "martillo", "NeoForge", "Mods grandes, la version nueva de Forge"]];
const NOMBRE_TIPO = Object.fromEntries(TIPOS_SRV.map(t => [t[0], t[2]]));
const CON_LOADER = new Set(["fabric", "quilt", "forge", "neoforge"]);
const PASOS_ASIST = ["Tipo", "Version", "Opciones", "Crear"];
const MODOS_TXT = { survival: "Supervivencia", creative: "Creativo", adventure: "Aventura" };
const DIFICULTAD_TXT = { peaceful: "Pacifico", easy: "Facil", normal: "Normal", hard: "Dificil" };
const gbTxt = mb => `${(mb / 1024).toFixed(2).replace(/\.?0+$/, "")} GB`;
definir("instalar", {
  cada() { return this.est && (this.est.instalando || (this.est.progreso && !this.est.progreso.fin)) ? 3000 : null; },
  crear(r) {
    this.cuerpo = el("div", { class: "inst" });
    vaciar(r, this.cuerpo);
    const m = $("#menuInstalar"); m.setAttribute("aria-label", "Crear servidor"); const tip = $(".tip", m); if (tip) tip.textContent = "Crear servidor";
    this.sel = { tipo: null, version: null, loader: null, snapshots: false, motd: "Servidor de mis amigos", ram: null,
      modo: "survival", dificultad: "easy", max: 10, jugador: "", eula: false, reemplazar: false };
    this.paso = 1; this.listas = {}; this.detalles = {};
  },
  async cargar() {
    const e = await api("/api/instalado", {}); this.est = e;
    if (!e.instalando && !e.progreso) this.mirando = false;      // no hay nada creandose: no quedarse en la pantalla de progreso
    $("#menuInstalar").classList.toggle("oculto", !!e.instalado && !e.instalando && !(e.progreso && !e.progreso.fin) && !this.mirando);
    if (e.instalando || (e.progreso && (!e.progreso.fin || this.mirando))) {
      this.mirando = true; this.vista = "progreso";
      return this.progreso(e.progreso || { paso: 0, total: 8, pasos: [], texto: "Empezando..." }, e.instalando);
    }
    if (this.vista !== "asistente") { this.vista = "asistente"; this.pintar(); }
  },
  hayServidor() { return !!(this.est && (this.est.carpeta || this.est.servicio)); },
  // ---- armazon: cabecera, pasos, contenido y botones Atras / Siguiente
  pintar() {
    const s = this.sel, nuevo = !this.hayServidor();
    const marcas = el("ol", { class: "inst-pasos", "aria-label": "Pasos" }, PASOS_ASIST.map((t, i) => {
      const n = i + 1, hecho = n < this.paso, ahora = n === this.paso;
      return el("li", {}, el("button", { type: "button", class: "inst-marca" + (hecho ? " hecho" : "") + (ahora ? " ahora" : ""),
        disabled: !hecho, "aria-current": ahora ? "step" : null, onclick: () => this.ir(n) },
        el("span", { class: "inst-marca-num" }, hecho ? ico("check") : String(n)), el("span", {}, t)));
    }));
    this.contenido = el("div", { class: "inst-contenido" });
    this.btnSig = boton(this.paso === 4 ? "Crear servidor" : "Siguiente", this.paso === 4 ? "check" : "flecha", this.paso === 4 ? "grande" : "", () => this.siguiente());
    const elegido = [s.tipo && NOMBRE_TIPO[s.tipo], this.paso > 2 && s.version].filter(Boolean).join(" ");
    const pie = el("div", { class: "inst-pie" },
      this.paso > 1 ? boton("Atras", "volver", "gris", () => this.ir(this.paso - 1)) : null,
      el("span", { class: "espacio" }), elegido ? el("span", { class: "inst-elegido" }, elegido) : null, this.btnSig);
    vaciar(this.cuerpo,
      el("div", { class: "inst-cab" },
        el("h2", {}, nuevo ? "Bienvenido: crea tu servidor" : "Crear otro servidor"),
        el("p", { class: "muted" }, nuevo ? "Cuatro pasos y listo. Todo se descarga de las paginas oficiales." : "El servidor que ya tienes se guarda aparte, no se borra.")),
      this.est && !this.est.apt ? alerta("CRITICO", "Este sistema no es compatible", "El asistente funciona en Linux con apt: Linux Mint, Ubuntu o Debian.") : null,
      marcas, this.contenido, pie);
    [null, () => this.pasoTipo(), () => this.pasoVersion(), () => this.pasoOpciones(), () => this.pasoResumen()][this.paso]();
  },
  ir(n) { this.paso = n; this.pintar(); animarEntrada(this.contenido, "entra-der"); $(".contenido").scrollTop = 0; },
  listo() {     // se puede pasar al siguiente paso?
    const s = this.sel, d = this.detalles[`${s.tipo}|${s.version}`];
    if (this.paso === 1) return !!s.tipo;
    if (this.paso === 2) return !!(s.version && d && !d.error && (!CON_LOADER.has(s.tipo) || s.loader) && (!["paper", "purpur"].includes(s.tipo) || d.build));
    if (this.paso === 3) { const err = this.errorOpciones(); return !err && s.eula && Number.isFinite(s.ram) && s.ram >= 512 && (!this.mem || s.ram <= this.mem.maximo_mb) && (!this.hayServidor() || s.reemplazar); }
    return !!(this.est && this.est.apt);
  },
  revisar() { if (this.btnSig) this.btnSig.disabled = !this.listo(); },
  siguiente() { if (!this.listo()) return; if (this.paso < 4) return this.ir(this.paso + 1); return this.crearServidor(); },
  // ---- paso 1: tipo
  pasoTipo() {
    const s = this.sel;
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, "Que tipo de servidor quieres?"),
      el("div", { class: "inst-tipos", role: "radiogroup", "aria-label": "Tipo de servidor" }, TIPOS_SRV.map(([v, i, t, d]) =>
        el("button", { type: "button", role: "radio", "aria-checked": String(s.tipo === v), class: "inst-tipo" + (s.tipo === v ? " elegido" : ""),
          onclick: () => { if (s.tipo !== v) { s.tipo = v; s.version = s.loader = null; } this.ir(2); } },
          el("span", { class: "inst-tipo-ico" }, ico(i)), el("span", { class: "inst-tipo-txt" }, el("b", {}, t), el("span", {}, d)),
          s.tipo === v ? el("span", { class: "inst-tipo-check" }, ico("check")) : null))),
      el("p", { class: "muted peq" }, "Si no sabes cual, elige Paper: es el mas rapido y aguanta plugins. Para jugar con mods, Fabric o Forge."));
    this.revisar();
  },
  // ---- paso 2: version exacta
  pasoVersion() {
    const s = this.sel;
    this.buscar = el("input", { type: "search", placeholder: "Buscar version, por ejemplo 1.20.1", "aria-label": "Buscar version", spellcheck: "false" });
    this.buscar.addEventListener("input", () => this.pintarLista());
    const sw = interruptor(s.snapshots, { "aria-label": "Mostrar snapshots" });
    sw.addEventListener("change", () => { s.snapshots = sw.checked; this.cargarVersiones(); });
    this.lista = el("div", { class: "inst-lista", role: "listbox", "aria-label": "Versiones de Minecraft" }, el("p", { class: "muted inst-cargando" }, el("span", { class: "girando" }), "Buscando versiones..."));
    this.detalle = el("div", { class: "columna" }, el("p", { class: "muted" }, "Elige una version de la lista."));
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, `Que version de ${NOMBRE_TIPO[s.tipo]}?`),
      el("div", { class: "inst-dos" },
        el("section", { class: "tarjeta" }, el("div", { class: "inst-herr" }, this.buscar,
          el("label", { class: "fila-interruptor peq" }, sw, el("span", {}, "Mostrar snapshots"))), this.lista),
        el("section", { class: "tarjeta" }, this.detalle)));
    this.revisar();
    this.cargarVersiones();
  },
  async cargarVersiones() {
    const s = this.sel, clave = `${s.tipo}|${s.snapshots}`;
    if (!this.listas[clave]) {
      try { this.listas[clave] = await api("/api/instalar/versiones", { tipo: s.tipo, snapshots: s.snapshots }); }
      catch (e) { return vaciar(this.lista, alerta("AVISO", "No se pudo traer la lista de versiones", e.message), boton("Reintentar", "reiniciar", "mini gris", () => this.cargarVersiones())); }
    }
    if (this.paso !== 2 || `${s.tipo}|${s.snapshots}` !== clave) return;
    const r = this.listas[clave];
    if (!s.version || !r.versiones.some(v => v.id === s.version)) s.version = r.recomendada;
    this.pintarLista(true);
    if (s.version) this.elegirVersion(s.version);
  },
  pintarLista(enfocar) {
    const s = this.sel, r = this.listas[`${s.tipo}|${s.snapshots}`];
    if (!r) return;
    const q = this.buscar.value.trim().toLowerCase();
    const vs = r.versiones.filter(v => !q || v.id.toLowerCase().includes(q));
    if (!vs.length) return vaciar(this.lista, el("p", { class: "muted inst-cargando" }, q ? `Ninguna version tiene "${q}".` : "No hay versiones."));
    vaciar(this.lista, vs.map(v => el("button", { type: "button", role: "option", "aria-selected": String(v.id === s.version),
      class: "inst-ver" + (v.id === s.version ? " elegido" : ""), "data-v": v.id, onclick: () => this.elegirVersion(v.id) },
      el("span", { class: "inst-ver-id" }, v.id), el("span", { class: "espacio" }),
      v.recomendada ? el("span", { class: "pill ok" }, "Recomendada") : v.snapshot ? el("span", { class: "pill aviso" }, "Snapshot") : null)));
    if (enfocar) { const b = this.lista.querySelector(".elegido"); if (b) b.scrollIntoView({ block: "nearest" }); }
  },
  async elegirVersion(v) {
    const s = this.sel;
    if (s.version !== v) s.loader = null;
    s.version = v;
    this.lista.querySelectorAll(".inst-ver").forEach(b => { const si = b.dataset.v === v; b.classList.toggle("elegido", si); b.setAttribute("aria-selected", String(si)); });
    this.revisar();
    const clave = `${s.tipo}|${v}`;
    if (!this.detalles[clave]) {
      vaciar(this.detalle, el("h3", { class: "inst-sub" }, `Minecraft ${v}`), el("p", { class: "muted inst-cargando" }, el("span", { class: "girando" }), "Revisando..."));
      try { this.detalles[clave] = await api("/api/instalar/detalle", { tipo: s.tipo, version: v }); }
      catch (e) { this.detalles[clave] = { error: e.message }; }
    }
    if (this.paso !== 2 || s.version !== v) return;
    const d = this.detalles[clave];
    if (d.error) { this.revisar(); return vaciar(this.detalle, el("h3", { class: "inst-sub" }, `Minecraft ${v}`), alerta("AVISO", "No se pudo revisar esta version", d.error)); }
    if (CON_LOADER.has(s.tipo) && !s.loader) s.loader = d.loader;
    if (["paper", "purpur"].includes(s.tipo)) s.loader = d.build ? d.build.id : null;
    const filas = [fila("Java que necesita", `Java ${d.java}`), el("p", { class: "muted peq" }, "Se instala solo si la computadora no lo tiene.")];
    if (CON_LOADER.has(s.tipo) && d.loaders.length) {
      const sel = el("select", { "aria-label": `Version de ${NOMBRE_TIPO[s.tipo]}` }, d.loaders.map(x => el("option", { value: x.version, selected: x.version === s.loader },
        x.version + (x.version === d.loader ? " (recomendada)" : x.estable ? "" : " (beta)"))));
      sel.addEventListener("change", () => { s.loader = sel.value; });
      filas.unshift(el("div", { class: "campo" }, el("label", {}, `Version de ${NOMBRE_TIPO[s.tipo]}`), sel));
    }
    if (d.build) filas.unshift(fila("Build", `${d.build.id}${d.build.estable ? "" : " (experimental)"}`));
    vaciar(this.detalle, el("h3", { class: "inst-sub" }, `Minecraft ${v}`), filas,
      d.aviso ? alerta("AVISO", d.aviso, null) : null,
      (this.listas[`${s.tipo}|${s.snapshots}`].versiones.find(x => x.id === v) || {}).snapshot
        ? alerta("AVISO", "Es una snapshot", "Version de prueba de Mojang: puede romper el mundo. Mejor no la uses para jugar en serio.") : null);
    this.revisar();
  },
  // ---- paso 3: opciones basicas
  async pasoOpciones() {
    const s = this.sel;
    if (!this.mem) { try { this.mem = await api("/api/memoria", {}); } catch { this.mem = {}; } if (!this.mem.ok) this.mem = { recomendado_mb: 2048, maximo_mb: 16384, total_mb: null }; }
    if (this.paso !== 3) return;
    const m = this.mem;
    if (!Number.isFinite(s.ram)) s.ram = m.recomendado_mb;
    const motd = el("input", { type: "text", maxlength: "59", value: s.motd, "aria-label": "Nombre del servidor" });
    motd.addEventListener("input", () => { s.motd = motd.value; this.revisar(); });
    const numero = el("input", { type: "number", class: "ram-numero", min: "0.5", step: "any", inputmode: "decimal", value: String(Math.round(s.ram / 1024 * 100) / 100), "aria-label": "Memoria RAM para Minecraft" });
    const unidad = el("select", { class: "ram-unidad", "aria-label": "Unidad" }, el("option", { value: "gb" }, "GB"), el("option", { value: "mb" }, "MB"));
    const consejo = el("span", { class: "peq" });
    const leerRam = () => { const n = Number(String(numero.value).replace(",", ".")); s.ram = Number.isFinite(n) && n > 0 ? Math.round(unidad.value === "gb" ? n * 1024 : n) : NaN; pintarRam(); this.revisar(); };
    const pintarRam = () => {
      const v = s.ram;
      if (!Number.isFinite(v) || v < 512 || v > m.maximo_mb) return vaciar(consejo, el("span", { class: "pill critico" }, `Entre 0.5 y ${gbTxt(m.maximo_mb)}`));
      vaciar(consejo, v === m.recomendado_mb ? el("span", { class: "pill ok" }, ico("check"), "Lo recomendado")
        : v > m.recomendado_mb + 512 ? el("span", { class: "pill aviso" }, "Mucha para esta PC") : v < 1536 ? el("span", { class: "pill aviso" }, "Muy poca") : el("span", { class: "pill ok" }, "Bien"));
    };
    numero.addEventListener("input", leerRam);
    unidad.addEventListener("change", () => { const v = s.ram; numero.value = Number.isFinite(v) ? (unidad.value === "gb" ? String(Math.round(v / 1024 * 100) / 100) : String(v)) : ""; leerRam(); });
    const sel = (pares, val, etq, k) => { const x = el("select", { "aria-label": etq }, Object.entries(pares).map(([a, b]) => el("option", { value: a, selected: a === val }, b))); x.addEventListener("change", () => { s[k] = x.value; }); return x; };
    const max = el("input", { type: "number", min: "1", max: "100", value: String(s.max), class: "corto", "aria-label": "Maximo de jugadores" });
    max.addEventListener("input", () => { s.max = Number(max.value); this.revisar(); });
    const jugador = el("input", { type: "text", maxlength: "16", value: s.jugador, placeholder: "Opcional", spellcheck: "false", "aria-label": "Tu nombre en Minecraft Java" });
    jugador.addEventListener("input", () => { s.jugador = jugador.value.trim(); this.revisar(); });
    const eula = el("input", { type: "checkbox", checked: s.eula, id: "instEula" });
    eula.addEventListener("change", () => { s.eula = eula.checked; this.revisar(); });
    const leerEula = el("a", { href: "https://aka.ms/MinecraftEULA", class: "inst-enlace", onclick: ev => { ev.preventDefault(); api("/api/instalar/eula", {}).catch(e => aviso(e.message, "mal")); } }, "Leer la EULA");
    let guardar = null;
    if (this.hayServidor()) {
      const chk = el("input", { type: "checkbox", checked: s.reemplazar });
      chk.addEventListener("change", () => { s.reemplazar = chk.checked; this.revisar(); });
      guardar = el("div", { class: "alerta AVISO" }, ico("alerta"), el("div", { class: "texto" },
        el("div", { class: "alerta-titulo" }, "Ya tienes un servidor en esta computadora"),
        el("label", { class: "fila-chk peq" }, chk, el("span", {}, "Guardarlo aparte (carpeta minecraft-server-anterior) y crear este en su lugar"))));
    }
    this.avisoOpc = el("p", { class: "peq inst-error", role: "alert" });
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, "Lo basico"),
      el("div", { class: "ajustes-rejilla" },
        control("Nombre del servidor", motd, "label", "ancho"),
        control(el("span", {}, el("b", {}, "Memoria RAM"), el("span", { class: "muted peq" }, m.total_mb ? `La PC tiene ${gbTxt(m.total_mb)}. Recomendado: ${gbTxt(m.recomendado_mb)}` : `Recomendado: ${gbTxt(m.recomendado_mb)}`)), [numero, unidad, consejo], "div"),
        control("Maximo de jugadores", max),
        control("Modo de juego", sel(MODOS_TXT, s.modo, "Modo de juego", "modo")),
        control("Dificultad", sel(DIFICULTAD_TXT, s.dificultad, "Dificultad", "dificultad")),
        control(el("span", {}, el("b", {}, "Tu nombre en Minecraft"), el("span", { class: "muted peq" }, "Te hace administrador. Solo Java.")), jugador, "label", "ancho")),
      this.avisoOpc, guardar,
      el("div", { class: "inst-eula" }, el("label", { class: "fila-chk", for: "instEula" }, eula, el("span", {}, "Acepto la licencia de Minecraft (EULA) de Mojang")), leerEula));
    pintarRam(); this.revisar();
  },
  errorOpciones() {
    const s = this.sel, n = Number(s.max);
    const err = !s.motd.trim() ? "Escribe un nombre para el servidor." : !(Number.isInteger(n) && n >= 1 && n <= 100) ? "Maximo de jugadores: de 1 a 100."
      : s.jugador && !/^[A-Za-z0-9_]{3,16}$/.test(s.jugador) ? "Tu nombre en Minecraft debe tener de 3 a 16 letras, numeros o _." : "";
    if (this.avisoOpc) this.avisoOpc.textContent = err;
    return err;
  },
  // ---- paso 4: resumen
  pasoResumen() {
    const s = this.sel, d = this.detalles[`${s.tipo}|${s.version}`] || {};
    vaciar(this.contenido, el("h3", { class: "inst-titulo" }, "Revisa y crea"),
      el("div", { class: "inst-dos" },
        el("section", { class: "tarjeta" },
          fila("Tipo", NOMBRE_TIPO[s.tipo]), fila("Minecraft", s.version),
          CON_LOADER.has(s.tipo) ? fila(`Version de ${NOMBRE_TIPO[s.tipo]}`, s.loader) : s.loader ? fila("Build", s.loader) : null,
          fila("Java", `Java ${d.java || "?"}`), fila("Memoria RAM", gbTxt(s.ram))),
        el("section", { class: "tarjeta" },
          fila("Nombre", crudo(s.motd.trim())), fila("Modo de juego", MODOS_TXT[s.modo]), fila("Dificultad", DIFICULTAD_TXT[s.dificultad]),
          fila("Jugadores", String(s.max)), fila("Administrador", s.jugador || "Nadie por ahora"))),
      s.reemplazar ? alerta("AVISO", "El servidor actual se guarda aparte", "Se apaga y su carpeta pasa a llamarse minecraft-server-anterior con la fecha, con su mundo adentro. El nuevo empieza con un mundo nuevo. No se borra nada.") : null,
      el("p", { class: "muted peq" }, document.body.classList.contains("modo-windows") ? "Tarda de 5 a 15 minutos."
        : "Tarda de 5 a 15 minutos. Se pedira permiso de administrador (sudo) con tu contrasena de inicio de sesion."));
    this.revisar();
  },
  async crearServidor() {
    const s = this.sel;
    let r;
    try {
      r = await api("/api/accion", { tipo: "instalar_servidor", servidor: s.tipo, version: s.version, loader: s.loader || "", motd: s.motd.trim(), jugador: s.jugador,
        dificultad: s.dificultad, modo: s.modo, max_jugadores: Number(s.max), ram_mb: s.ram, eula: s.eula, reemplazar: s.reemplazar });
    } catch (e) { return aviso(e.message, "mal"); }
    if (r && r.cancelado) return;
    if (r && r.ok === false) return aviso(r.mensaje || "No se pudo empezar.", "mal");
    this.mirando = true; this.vista = null; programar();
  },
  // ---- progreso
  progreso(p, corriendo) {
    const pasos = p.pasos && p.pasos.length ? p.pasos : ["Preparando"];
    const lista = el("div", { class: "pasos" }, pasos.map((t, i) => {
      const n = i + 1, hecho = p.fin && p.ok ? true : n < p.paso, ahora = n === p.paso && !p.fin, malo = p.fin && !p.ok && n === p.paso;
      return el("div", { class: "paso" + (hecho ? " hecho" : "") + (ahora ? " ahora" : "") + (malo ? " malo" : "") },
        el("span", { class: "paso-num" }, hecho ? ico("check") : malo ? ico("x") : String(n)), el("span", {}, t));
    }));
    const pct = p.fin && p.ok ? 100 : Math.round(Math.max(0, (p.paso - 1)) / (p.total || 8) * 100);
    const nombre = [NOMBRE_TIPO[p.tipo] || "", p.version ? `Minecraft ${p.version}` : ""].filter(Boolean).join(" · ");
    let final = null;
    if (p.fin && p.ok) final = el("div", { class: "columna" },
      alerta("OK", "Tu servidor esta listo y prendido", `${nombre}${p.loader ? ` (${p.loader})` : ""}, Java ${p.java || "?"}, ${gbTxt(p.ram_mb || 0)} de RAM.`),
      tarjeta("enlace", "aqua", "Como entrar",
        fila("Desde tu casa (Java)", p.ip ? `${p.ip}` : "la IP de esta computadora"),
        fila("Lista blanca", p.jugador_agregado ? "Ya estas agregado como administrador" : "Agrega a tus amigos en Jugadores > Lista blanca"),
        p.anterior ? fila("Servidor anterior", p.anterior.split(/[\\/]/).pop()) : null,
        document.body.classList.contains("modo-windows") ? el("p", { class: "muted peq" }, "Si Windows pregunta por el Firewall, toca \"Permitir acceso\" para que tus amigos puedan entrar.") : null,
        p.mods_fallidos && p.mods_fallidos.length ? fila("Mods que no se instalaron", p.mods_fallidos.join(", ")) : null,
        el("p", { class: "muted peq" }, "Para que tus amigos entren por internet sin abrir puertos, instala Playit (playit.gg) en esta computadora y crea un tunel Minecraft Java al puerto 25565."),
        el("div", { class: "grupo-btn" }, boton("Ir al inicio", "inicio", "", () => this.terminar(true)))));
    else if (p.fin) final = el("div", { class: "columna" }, alerta("CRITICO", "La instalacion se detuvo", p.error || p.texto),
      el("p", { class: "muted peq" }, "Lo que ya se descargo se queda en la carpeta minecraft-server. Corrige el problema y vuelve a intentar."),
      el("div", { class: "grupo-btn" }, boton("Volver al asistente", "volver", "gris", () => this.terminar(false))));
    vaciar(this.cuerpo, el("div", { class: "inst-cab" }, el("h2", {}, p.fin ? (p.ok ? "Servidor creado" : "No se pudo crear el servidor") : "Creando tu servidor..."),
        nombre ? el("p", { class: "muted" }, nombre) : null),
      el("section", { class: "tarjeta" },
        el("div", { class: "barra-instalar" }, barra(pct, p.fin && !p.ok ? "rojo" : "verde"), el("b", {}, pct + "%")),
        el("p", { class: "inst-progreso-txt" }, p.texto || ""), !p.fin && !corriendo ? el("p", { class: "muted peq" }, "Esperando a que el instalador responda...") : null, lista), final);
  },
  terminar(aInicio) {
    this.mirando = false; this.vista = null; this.paso = 1;
    Object.assign(this.sel, { tipo: null, version: null, loader: null, eula: false, reemplazar: false });
    if (aInicio) { $("#menuInstalar").classList.add("oculto"); irA("inicio"); } else this.cargar().catch(e => aviso(e.message, "mal"));
  }
});

// ============================================================ RENDIMIENTO (Ajustes): servicios, red, memoria y administrador de tareas
const COLS = [["nombre", "Nombre"], ["pid", "PID", 1], ["usuario", "Usuario"], ["cpu_pct", "CPU %", 1], ["ram_mb", "RAM", 1], ["pss_mb", "RAM real", 1],
  ["lectura_kbs", "Disco L", 1], ["escritura_kbs", "Disco E", 1], ["hilos", "Hilos", 1], ["estado_txt", "Estado"], ["nice", "Prior.", 1], ["activo_s", "Activo", 1], ["cmd", "Comando"]];
const SERVIDOR_RE = /java|playit|python|ssh|minecraft|discord/i;
definir("rendimiento", {
  cada() { return this.intervalo; },
  crear(r) {
    this.intervalo = 3000; this.orden = "cpu_pct"; this.desc = true; this.filtro = "todos"; this.sel = new Set(); this.hist = {};
    this.datos = { procesos: [] };
    this.srv = el("div"); this.red = el("div"); this.mem = el("div", { class: "columna" }); this.pc = el("div");
    this.resumen = el("div", { class: "rejilla cuatro" });
    this.buscar = el("input", { type: "search", placeholder: "Buscar: nombre, PID...  Filtros: cpu>5  ram>100  usuario:root", "aria-label": "Buscar procesos" });
    this.buscar.addEventListener("input", () => this.pintar());
    this.kernel = el("input", { type: "checkbox" }); this.kernel.addEventListener("change", () => this.pintar());
    const chips = el("div", { class: "chips" }, [["todos", "Todos"], ["servidor", "Servidor"], ["mios", "Mios"], ["sistema", "Sistema (root)"]]
      .map(([v, t]) => el("button", { type: "button", class: "chip filtro" + (v === "todos" ? " activo" : ""), onclick: ev => { this.filtro = v; chips.querySelectorAll(".chip").forEach(c => c.classList.toggle("activo", c === ev.currentTarget)); this.pintar(); } }, t)));
    const vel = el("select", { "aria-label": "Cada cuanto se actualiza" }, [[2000, "Cada 2 s"], [3000, "Cada 3 s"], [5000, "Cada 5 s"], [10000, "Cada 10 s"]].map(([v, t]) => el("option", { value: v, selected: v === 3000 }, t)));
    vel.addEventListener("change", () => { this.intervalo = Number(vel.value); });
    this.btnPausa = boton("Pausar", "pausa", "gris mini", () => { this.pausado = !this.pausado; vaciar(this.btnPausa, ico(this.pausado ? "play" : "pausa"), this.pausado ? "Reanudar" : "Pausar"); });
    this.thead = el("tr"); this.tbody = el("tbody"); this.cuenta = el("span", { class: "muted peq" });
    this.det = el("div", { class: "detalle" }, el("div", { class: "vacio" }, "Haz clic en un proceso para ver todos sus datos."));
    document.addEventListener("keydown", ev => { if (actual === "ajustes" && PAGINAS.ajustes.cat === "rendimiento" && ev.key === "Delete" && this.sel.size && $("#cubiertaModal").classList.contains("oculto") && ev.target.tagName !== "INPUT") this.matar(15); });
    vaciar(r,
      el("div", { class: "rejilla dos" }, tarjeta(0, 0, "Servicios", this.srv), tarjeta(0, 0, "Tu servidor", this.pc), tarjeta(0, 0, "Memoria", this.mem), tarjeta(0, 0, "Red", this.red)),
      el("div", { class: "seccion-cab" }, el("h2", {}, "Administrador de tareas"), el("span", { class: "muted peq" }, "En tiempo real")),
      this.resumen,
      el("div", { class: "herramientas" }, el("label", { class: "buscador-caja chica" }, ico("buscar"), this.buscar), chips,
        el("label", { class: "peq chk" }, this.kernel, " Kernel"), vel, this.btnPausa, this.cuenta),
      el("div", { class: "tareas" },
        el("div", { class: "tabla-caja tarjeta sin-relleno" }, el("table", {}, el("thead", {}, this.thead), this.tbody)),
        this.det));
  },
  pintarEstado(e) {
    const s = e.sistema || {}, mem = e.memoria || {}, p = e.procesos || {}, est = (e.minecraft || {}).estado || {};
    const nombresSrv = { minecraft: ["Minecraft", "el servidor"], playit: ["Playit", "entrada por Internet"], viaproxy: ["ViaProxy", "puente para Bedrock"] };
    const dormido = PAGINAS.inicio && PAGINAS.inicio.dormido();
    vaciar(this.srv, el("div", { class: "lista" }, Object.entries(e.servicios || {}).map(([n, sv]) => el("div", { class: "item" },
      el("span", { class: "punto " + (sv.activo ? "ok" : sv.arranque_auto === false || (n === "minecraft" && dormido) ? "gris" : "mal") }),
      el("div", { class: "fila-item-txt" }, el("b", {}, (nombresSrv[n] || [n])[0]),
        el("span", { class: "muted peq" }, (nombresSrv[n] || [n, ""])[1] + (sv.activo && sv.activo_s != null ? ` · hace ${dur(sv.activo_s)}` : "")
          + (n === "minecraft" && !sv.activo && dormido ? " · dormido" : ""))),
      el("span", { class: "der grupo-btn" },
        sv.activo ? botonIco("reiniciar", "mini gris", `Reiniciar ${n}`, () => servicio(n, "restart")) : null,
        sv.activo ? boton("Detener", "stop", "rojo mini", () => servicio(n, "stop"))
                  : boton("Iniciar", "play", "mini", () => servicio(n, "start")))))));
    const ips = ((e.red || {}).ips || []).filter(i => !i.includes(":"));
    vaciar(this.red, fila("IP en casa", ips.join(", ")),
      Object.entries((e.red || {}).puertos || {}).map(([k, ok]) => fila(k, el("span", { class: "con-punto" }, el("span", { class: "punto " + (ok ? "ok" : "mal") }), ok ? "abierto" : "cerrado"))),
      fila("Latencia local", est.latencia_ms ? est.latencia_ms + " ms" : "—"));
    const tot = mem.total_mb || 1, vp = (p.java || []).find(j => j.es === "viaproxy"), mcj = (p.java || []).find(j => j.es === "minecraft");
    const linea = (nom, val, clase) => el("div", { class: "linea-mem" }, fila(nom, mbTxt(val)), barra(100 * val / tot, clase));
    vaciar(this.mem, linea("Minecraft", mcj ? mcj.rss_mb : 0, "verde"), linea("Bedrock (ViaProxy)", vp ? vp.rss_mb : 0, ""),
      linea("Linux y otros", p.sistema_rss_mb || 0, "naranja"),
      fila("Disponible", mbTxt(mem.disponible_mb)), fila("Swap usada", mbTxt(mem.swap_usada_mb)),
      mcj ? el("p", { class: "muted peq" }, `Java de Minecraft: Xms ${mcj.xms} · Xmx ${mcj.xmx} · ${mcj.hilos} hilos`) : null);
    const mc = e.minecraft || {};
    vaciar(this.pc,
      fila("Computadora", s.hostname || null), fila("Sistema", s.os || null),
      fila("Procesador", s.cpu_modelo ? `${s.cpu_modelo} (${s.nucleos} nucleos)` : null),
      fila("Memoria RAM", mem.total_mb ? mbTxt(mem.total_mb) : null),
      fila("Disco libre", e.disco && e.disco.libre_gb != null ? `${e.disco.libre_gb} GB de ${e.disco.total_gb} GB` : null),
      fila("Encendida", s.uptime ? `${s.uptime} · ${s.modo_arranque === "multi-user.target" ? "sin escritorio" : "con escritorio"}` : null),
      mc.carpeta ? fila("Carpeta del servidor", mc.carpeta) : null);
  },
  async cargar() {
    if (this.ocupado) return; this.ocupado = true;
    if (!this.estHora || Date.now() - this.estHora > 10000) {
      this.estHora = Date.now();
      if (ultimoEstado && !this.pintado) { this.pintado = true; this.pintarEstado(ultimoEstado); }
      api("/api/estado").then(e => { ultimoEstado = e; this.pintarEstado(e); }).catch(() => {});
    }
    try { this.datos = await api("/api/procesos"); } finally { this.ocupado = false; }
    const d = this.datos, mem = d.memoria;
    for (const p of d.procesos) { const h = this.hist[p.pid] ||= { cpu: [], ram: [] }; h.cpu.push(p.cpu_pct); h.ram.push(p.ram_mb); if (h.cpu.length > 40) { h.cpu.shift(); h.ram.shift(); } }
    const vivos = new Set(d.procesos.map(p => p.pid)); for (const k of Object.keys(this.hist)) if (!vivos.has(Number(k))) delete this.hist[k];
    for (const pid of [...this.sel]) if (!vivos.has(pid)) this.sel.delete(pid);
    vaciar(this.resumen,
      dato("cpu", "Procesador", num(d.cpu_total_pct, 0) + "%", `Carga: ${(d.carga || []).join(" / ")}`,
        el("div", { class: "nucleos" }, (d.nucleos || []).map((v, i) => el("div", { class: "n", title: `Nucleo ${i + 1}: ${num(v, 0)}%` }, el("i", { p: v }))))),
      dato("ram", "Memoria", num(mem.usada_pct, 0) + "%", `${mbTxt(mem.usada_mb)} usada · cache ${mbTxt(mem.cache_mb)}`, barra(mem.usada_pct, undefined, "rend-ram")),
      dato("reiniciar", "Swap", num(mem.swap_pct, 0) + "%", `${mbTxt(mem.swap_usada_mb)} de ${mbTxt(mem.swap_total_mb)}`, barra(mem.swap_pct, undefined, "rend-swap")),
      dato("cubo", "Procesos", String(d.procesos.length), `${d.total_hilos} hilos`));
    this.pintar(); this.pintarDetalle();
  },
  coincide(p) {
    if (!this.kernel.checked && p.kernel) return false;
    if (this.filtro === "servidor" && !SERVIDOR_RE.test(p.nombre + " " + p.cmd)) return false;
    if (this.filtro === "mios" && p.usuario !== usuarioActual) return false;
    if (this.filtro === "sistema" && p.usuario !== "root") return false;
    for (const t of this.buscar.value.toLowerCase().split(/\s+/).filter(Boolean)) {
      let mm;
      if ((mm = t.match(/^(cpu|ram|hilos|pid)([<>=])(\d+(\.\d+)?)$/))) {
        const v = { cpu: p.cpu_pct, ram: p.ram_mb, hilos: p.hilos, pid: p.pid }[mm[1]], n = Number(mm[3]);
        if (!(mm[2] === ">" ? v > n : mm[2] === "<" ? v < n : v === n)) return false;
      } else if ((mm = t.match(/^(usuario|user|estado|pid):(.+)$/))) {
        const v = { usuario: p.usuario, user: p.usuario, estado: p.estado, pid: String(p.pid) }[mm[1]];
        if (String(v).toLowerCase() !== mm[2]) return false;
      } else if (!(p.nombre.toLowerCase().includes(t) || p.cmd.toLowerCase().includes(t) || String(p.pid) === t || p.usuario.toLowerCase() === t)) return false;
    }
    return true;
  },
  pintar() {
    vaciar(this.thead, COLS.map(([k, t, n]) => el("th", { class: n ? "num" : "", onclick: () => { this.desc = this.orden === k ? !this.desc : !!n; this.orden = k; this.pintar(); } },
      t + (this.orden === k ? (this.desc ? " ▼" : " ▲") : ""))));
    const k = this.orden, s = this.desc ? -1 : 1;
    const lista = this.datos.procesos.filter(p => this.coincide(p)).sort((a, b) => {
      const x = a[k] ?? -1, y = b[k] ?? -1; return (typeof x === "string" ? x.localeCompare(y) : x - y) * s;
    });
    this.cuenta.textContent = `${lista.length} de ${this.datos.procesos.length}`;
    const f = v => v === null || v === undefined ? "—" : v;
    vaciar(this.tbody, lista.map(p => el("tr", { class: (this.sel.has(p.pid) ? "sel " : "") + (p.cpu_pct >= 50 || p.ram_pct >= 25 ? "alto" : p.cpu_pct >= 10 || p.ram_pct >= 10 ? "medio" : ""),
        onclick: ev => { if (!ev.ctrlKey) this.sel.clear(); this.sel.has(p.pid) && ev.ctrlKey ? this.sel.delete(p.pid) : this.sel.add(p.pid); this.foco = p.pid; this.pintar(); this.pintarDetalle(); } },
      el("td", {}, p.nombre), el("td", { class: "num" }, p.pid), el("td", {}, p.usuario), el("td", { class: "num calor" }, num(p.cpu_pct, 1)),
      el("td", { class: "num calor" }, mbTxt(p.ram_mb)), el("td", { class: "num" }, p.pss_mb === null ? "—" : mbTxt(p.pss_mb)),
      el("td", { class: "num" }, p.lectura_kbs === null ? "—" : num(p.lectura_kbs) + " KB/s"), el("td", { class: "num" }, p.escritura_kbs === null ? "—" : num(p.escritura_kbs) + " KB/s"),
      el("td", { class: "num" }, f(p.hilos)), el("td", {}, p.estado_txt), el("td", { class: "num" }, p.nice), el("td", { class: "num" }, dur(p.activo_s)),
      el("td", { class: "cmd", title: p.cmd }, p.cmd))));
  },
  pintarDetalle() {
    const p = this.datos.procesos.find(x => x.pid === this.foco);
    if (!p) return vaciar(this.det, el("div", { class: "vacio" }, this.foco ? "El proceso ya termino." : "Haz clic en un proceso para ver todos sus datos. Ctrl+clic para elegir varios. Tecla Supr para finalizar."));
    const h = this.hist[p.pid] || { cpu: [], ram: [] };
    const hijos = this.datos.procesos.filter(x => x.ppid === p.pid);
    const padre = this.datos.procesos.find(x => x.pid === p.ppid);
    const n = this.sel.size > 1 ? ` (${this.sel.size} seleccionados)` : "";
    vaciar(this.det, h3("tareas", "aqua", p.nombre, el("span", { class: "muted peq" }, `PID ${p.pid}`)),
      el("div", { class: "muted peq" }, `CPU ${num(p.cpu_pct, 1)}%`), spark(h.cpu, Math.max(5, ...h.cpu)),
      el("div", { class: "muted peq" }, `RAM ${mbTxt(p.ram_mb)}`), spark(h.ram, null, true),
      el("div", {},
        fila("Usuario", p.usuario), fila("Estado", p.estado_txt), fila("RAM (residente)", mbTxt(p.ram_mb) + ` · ${num(p.ram_pct, 1)}%`),
        fila("RAM real (PSS)", p.pss_mb === null ? "solo visible con permisos" : mbTxt(p.pss_mb)), fila("Swap", mbTxt(p.swap_mb)), fila("Memoria virtual", mbTxt(p.virtual_mb)),
        fila("Tiempo de CPU total", dur(p.cpu_tiempo_s)), fila("Activo desde hace", dur(p.activo_s)), fila("Hilos", p.hilos),
        fila("Prioridad (nice)", `${p.nice} ${p.nice > 0 ? "(baja)" : p.nice < 0 ? "(alta)" : "(normal)"}`),
        fila("Disco", p.lectura_kbs === null ? "solo visible con permisos" : `lee ${num(p.lectura_kbs)} KB/s · escribe ${num(p.escritura_kbs)} KB/s`),
        fila("Archivos abiertos", p.archivos_abiertos ?? "solo visible con permisos"),
        fila("Proceso padre", padre ? `${padre.nombre} (${padre.pid})` : p.ppid),
        fila("Procesos hijos", hijos.length ? hijos.map(x => `${x.nombre} (${x.pid})`).join(", ") : "ninguno")),
      el("div", { class: "cmdbox" }, p.cmd),
      el("div", { class: "grupo-btn" }, boton("Copiar comando", "copiar", "gris mini", () => navigator.clipboard.writeText(p.cmd).then(() => aviso("Comando copiado.")))),
      el("div", { class: "muted peq separado" }, "Acciones" + n),
      el("div", { class: "grupo-btn" },
        boton("Finalizar", "stop", "naranja mini", () => this.matar(15)),
        boton("Forzar cierre", "alerta", "rojo mini", () => this.matar(9)),
        boton("Pausar", "pausa", "gris mini", () => this.matar(19)),
        boton("Reanudar", "play", "gris mini", () => this.matar(18))),
      el("div", { class: "grupo-btn" }, el("span", { class: "muted peq" }, "Prioridad:"),
        boton("Baja", null, "mini gris", () => this.prioridad(10)),
        boton("Normal", null, "mini gris", () => this.prioridad(0)),
        boton("Alta", null, "mini", () => this.prioridad(-5))));
  },
  elegidos() { return this.datos.procesos.filter(p => this.sel.has(p.pid)); },
  async matar(senal) {
    const ps = this.elegidos(); if (!ps.length) return aviso("Selecciona un proceso.", "mal");
    const nombre = { 15: "Finalizar", 9: "Forzar el cierre de", 19: "Pausar", 18: "Reanudar" }[senal];
    const avisos = [];
    for (const p of ps) {
      if (["sshd", "systemd", "init", "dbus-daemon", "systemd-journal", "systemd-logind", "NetworkManager"].includes(p.nombre)) avisos.push(`${p.nombre} es parte del sistema: cerrarlo puede dejarte sin conexion.`);
      if (p.nombre === "java" && /fabric|server\.jar/.test(p.cmd)) avisos.push("Es el SERVIDOR DE MINECRAFT: mejor usa el boton Detener de arriba.");
      if (p.nombre === "java" && /ViaProxy/.test(p.cmd)) avisos.push("Es ViaProxy: los jugadores de Bedrock se desconectaran.");
      if (/playit/.test(p.nombre)) avisos.push("Es Playit: nadie podra entrar desde Internet.");
    }
    const texto = `${nombre}: ${ps.map(p => `${p.nombre} (${p.pid})`).join(", ")}.` + (avisos.length ? "\n\n" + avisos.join("\n") : "");
    if (senal !== 18 && !await confirmar("Confirmar", texto, senal === 9 || avisos.length > 0)) return;
    await hacer({ tipo: "matar", pids: ps.map(p => p.pid), senal }, "Hecho.");
    setTimeout(() => this.cargar(), 800);
  },
  async prioridad(valor) {
    const ps = this.elegidos(); if (!ps.length) return aviso("Selecciona un proceso.", "mal");
    await hacer({ tipo: "prioridad", pids: ps.map(p => p.pid), valor }, "Prioridad cambiada.");
    setTimeout(() => this.cargar(), 800);
  }
});

// ============================================================ SEGURIDAD (Ajustes)
definir("seguridad", {
  cada: null,
  crear(r) {
    this.lista = el("div", { class: "columna" }); this.reg = el("div", { class: "lista registro" });
    this.pw1 = el("input", { type: "password", autocomplete: "off" }); this.pw2 = el("input", { type: "password", autocomplete: "off" });
    this.puntaje = el("span", { class: "pill gris" }, "…");
    const proteccion = t => el("div", { class: "item" }, ico("check", "txt-ok"), el("span", {}, t));
    vaciar(r,
      el("section", { class: "tarjeta" }, h3(0, 0, "Revision", this.puntaje, el("span", { class: "acciones" }, boton("Revisar de nuevo", "reiniciar", "mini gris", () => this.cargar()))), this.lista),
      el("div", { class: "rejilla dos" },
        tarjeta(0, 0, "Contrasena de la PC del servidor",
          el("label", { class: "campo" }, el("span", {}, "Contrasena nueva (minimo 10 caracteres)"), this.pw1),
          el("label", { class: "campo" }, el("span", {}, "Repitela"), this.pw2),
          el("p", { class: "muted peq" }, "Una frase de 4 palabras es facil de recordar y dificil de adivinar."),
          el("div", { class: "grupo-btn" }, boton("Cambiar contrasena", "candado", "", () => this.cambiarPw()))),
        tarjeta(0, 0, "Protecciones de este programa", el("div", { class: "lista" },
          proteccion("Solo funciona en esta computadora, con un codigo secreto por sesion"),
          proteccion("La contrasena solo vive en memoria; nunca se guarda"),
          proteccion("Verifica la identidad de la PC del servidor (llave SSH)"),
          proteccion("Se cierra la sesion sola tras 20 minutos sin uso"),
          proteccion("Cada accion queda anotada en el registro")))),
      masDetalles("Registro de acciones", this.reg));
  },
  async cargar() {
    vaciar(this.lista, el("p", { class: "muted" }, "Revisando..."));
    const [s, reg] = await Promise.all([api("/api/seguridad"), api("/api/registro")]);
    const rv = s.revisiones, buenos = rv.filter(c => c.ok).length;
    this.puntaje.className = "pill " + (buenos === rv.length ? "ok" : buenos >= rv.length - 2 ? "aviso" : "critico");
    this.puntaje.textContent = `${buenos} de ${rv.length} en orden`;
    vaciar(this.lista, rv.map(c => alerta(c.ok ? "OK" : c.ok === null ? "INFO" : "AVISO", c.titulo, c.detalle,
      c.arreglo && !c.ok ? boton("Arreglar", "varita", "mini verde", () => this.arreglar(c)) : null)));
    vaciar(this.reg, reg.lineas.length ? reg.lineas.map(l => el("div", { class: "item peq" }, l)) : el("p", { class: "muted" }, "Todavia no hay acciones."));
  },
  async arreglar(c) {
    if (!await confirmar("Arreglar", `¿Aplicar: ${c.titulo}?`)) return;
    await hacer({ tipo: "arreglar", id: c.arreglo }, `${c.titulo}: aplicado.`); this.cargar();
  },
  async cambiarPw() {
    if (this.pw1.value.length < 10) return aviso("Debe tener al menos 10 caracteres.", "mal");
    if (this.pw1.value !== this.pw2.value) return aviso("Las dos contrasenas no coinciden.", "mal");
    if (!await confirmar("Cambiar contrasena", "La proxima vez tendras que entrar con la contrasena nueva. ¿Continuar?")) return;
    const r = await hacer({ tipo: "password", nueva: this.pw1.value }, "Contrasena cambiada. Guardala en un lugar seguro.");
    if (r.ok) { this.pw1.value = this.pw2.value = ""; }
  }
});

// ---- metodos movidos desde Mundos y Mods (los usa la pagina Ajustes)
const AJUSTES_MOVIDOS = {
  pintarAjustes(aj) {
    this.cambios = {};
    const marcar = () => this.btnGuardar.classList.toggle("gris", !Object.keys(this.cambios).length);
    const filas = AJUSTES_INFO.filter(([k]) => k in aj).map(([k, t, tipo, unidad]) => {
      let ctl, valor = () => ctl.value;
      if (tipo === SI_NO) { ctl = interruptor(aj[k] === "true", { "aria-label": t }); valor = () => ctl.checked ? "true" : "false"; }
      else if (tipo === "texto") ctl = el("input", { type: "text", value: aj[k] || "", maxlength: 59, "aria-label": t });
      else if (typeof tipo[0] === "number") ctl = el("input", { type: "number", min: tipo[0], max: tipo[1], value: aj[k], class: "corto", "aria-label": t });
      else ctl = el("select", { "aria-label": t }, tipo.map(([v, n]) => el("option", { value: v, selected: v === aj[k] }, n)));
      ctl.addEventListener(ctl.tagName === "SELECT" || ctl.type === "checkbox" ? "change" : "input", () => {
        const v = valor();
        if (v === (aj[k] ?? "")) delete this.cambios[k]; else this.cambios[k] = v;
        marcar();
      });
      return control(t, unidad ? [ctl, el("span", { class: "ctl-unidad" }, unidad)] : ctl, "label", k === "motd" ? "ancho" : "");
    });
    marcar();
    vaciar(this.ajustes, filas.length ? filas : el("p", { class: "muted" }, "No se encontraron ajustes."));
  },
  async guardarAjustes() {
    const c = this.cambios || {}, n = Object.keys(c).length;
    if (!n) return aviso("No cambiaste ningun ajuste.", "mal");
    for (const [k, t, tipo] of AJUSTES_INFO) if (k in c && Array.isArray(tipo) && typeof tipo[0] === "number") {
      const v = Number(c[k]); if (!Number.isInteger(v) || v < tipo[0] || v > tipo[1]) return aviso(`"${t}" debe estar entre ${tipo[0]} y ${tipo[1]}.`, "mal");
    }
    const lista = AJUSTES_INFO.filter(([k]) => k in c).map(([k, t, tipo]) => `${t}: ${Array.isArray(tipo) && typeof tipo[0] !== "number" ? (tipo.find(o => o[0] === c[k]) || [0, c[k]])[1] : c[k]}`);
    // dificultad, modo de juego y tiempo de inactividad se cambian con un comando: sin reiniciar
    const VIVO = ["difficulty", "gamemode", "player-idle-timeout"];
    const vivo = Object.fromEntries(Object.entries(c).filter(([k]) => VIVO.includes(k))), resto = Object.fromEntries(Object.entries(c).filter(([k]) => !VIVO.includes(k)));
    if (Object.keys(vivo).length) {
      const r = await hacer({ tipo: "ajustes_vivo", cambios: vivo }, "Cambiado al instante, sin reiniciar.");
      if (r && r.mensaje) this.salida.textContent = r.mensaje;
      for (const k of Object.keys(vivo)) delete c[k];
    }
    if (!Object.keys(resto).length) { this.cambios = {}; return; }
    const lista2 = AJUSTES_INFO.filter(([k]) => k in resto).map(([k, t, tipo]) => `${t}: ${Array.isArray(tipo) && typeof tipo[0] !== "number" ? (tipo.find(o => o[0] === resto[k]) || [0, resto[k]])[1] : resto[k]}`);
    void lista;
    if (await cambioConReinicio(this, "Guardar ajustes", `Se cambiara: ${lista2.join(" · ")}.`, "Guardando ajustes y reiniciando...", { tipo: "ajustes_servidor", cambios: resto })) this.cambios = {};
  },
  async cargarRam() {
    let m; try { m = await api("/api/memoria", {}); } catch (e) { return vaciar(this.ram, alerta("AVISO", "No se pudo revisar la memoria", e.message)); }
    if (!m.ok) return vaciar(this.ram, alerta("AVISO", "No se pudo revisar la memoria", m.error || ""));
    // se muestra en GB y en MB
    const gb = v => `${(v / 1024).toFixed(2).replace(/\.?0+$/, "")} GB`;
    const ambos = v => `${gb(v)} (${v} MB)`;
    const actual = m.xmx_mb || m.recomendado_mb;
    const numero = el("input", { type: "number", class: "ram-numero", min: "0.5", step: "any", inputmode: "decimal", "aria-label": "Cantidad de RAM para Minecraft" });
    const unidad = el("select", { class: "ram-unidad", "aria-label": "Unidad" }, el("option", { value: "gb" }, "GB"), el("option", { value: "mb" }, "MB"));
    const equivale = el("span", { class: "muted" }), consejo = el("div", { class: "ram-consejo" });
    const enMb = () => { if (numero.dataset.txt === numero.value) return Number(numero.dataset.mb);   // sin tocar: valor exacto
      const n = Number(String(numero.value).replace(",", ".")); if (!Number.isFinite(n) || n <= 0) return NaN; return Math.round(unidad.value === "gb" ? n * 1024 : n); };
    const poner = mb => { numero.value = unidad.value === "gb" ? String(Math.round(mb / 1024 * 100) / 100) : String(mb);
      numero.dataset.mb = String(mb); numero.dataset.txt = numero.value; pintar(); };
    const pintar = () => {
      const v = enMb();
      if (!Number.isFinite(v) || v < 512 || v > m.maximo_mb) {
        equivale.textContent = "";
        vaciar(consejo, alerta("AVISO", "Fuera de rango", `Escribe entre ${gb(512)} y ${ambos(m.maximo_mb)}.`));
        this.btnRam.disabled = true; return;
      }
      equivale.textContent = unidad.value === "gb" ? `= ${v} MB` : `= ${gb(v)}`;
      const zona = v < 1536 ? "poca" : v <= m.recomendado_mb ? "bien" : v <= m.recomendado_mb + 512 ? "justa" : "mucha";
      vaciar(consejo, {
        poca: alerta("AVISO", "Muy poca", "Con menos de 1.5 GB el servidor puede trabarse o cerrarse con mods."),
        bien: el("span", { class: "pill ok" }, ico("check"), v === m.recomendado_mb ? "Lo recomendado" : "Bien"),
        justa: alerta("AVISO", "Al limite", "Le quedaria poca memoria a la PC del servidor. Puede funcionar, pero si se llena se pone lenta."),
        mucha: alerta("CRITICO", "Demasiada", "La PC del servidor se quedaria sin memoria y el servidor podria cerrarse. Mas RAM no es mas rapido.")
      }[zona]);
      this.btnRam.disabled = v === m.xmx_mb;
    };
    numero.addEventListener("input", pintar);
    numero.addEventListener("keydown", e => { if (e.key === "Enter" && !this.btnRam.disabled) this.btnRam.click(); });
    unidad.addEventListener("change", () => { const v = this.ultimoMb; if (Number.isFinite(v)) poner(v); else pintar(); });
    numero.addEventListener("input", () => { this.ultimoMb = enMb(); });
    this.btnRam = boton("Guardar", "guardar", "", () => {
      const v = enMb();
      cambioConReinicio(this, "Memoria de Minecraft", `Minecraft pasara de ${m.xmx_mb ? ambos(m.xmx_mb) : "?"} a ${ambos(v)}. Si el servidor no prende con el cambio, se vuelve al valor anterior solo.`,
        "Cambiando la memoria...", { tipo: "memoria_servidor", xmx: v }, v > m.recomendado_mb + 512).then(ok => ok && this.cargarRam());
    });
    const dato2 = t => el("span", { class: "ctl-dato" }, t);
    vaciar(this.ram,
      el("div", { class: "ajustes-rejilla" },
        control("RAM de la computadora", dato2(ambos(m.total_mb)), "div"),
        control("Minecraft usa ahora", dato2(m.xmx_mb ? ambos(m.xmx_mb) : "?"), "div"),
        control("Recomendado", dato2(ambos(m.recomendado_mb)), "div"),
        control("Nueva cantidad", [numero, unidad], "label"),
        control("Equivale a", equivale, "div"),
        control("Maximo para esta PC", dato2(ambos(m.maximo_mb)), "div")),
      consejo,
      el("p", { class: "muted peq" }, "Para 2 a 10 amigos con pocos mods, 2 a 4 GB es suficiente."),
      el("div", { class: "pie-cat" }, el("span", { class: "espacio" }),
        boton("Usar lo recomendado", null, "gris", () => { this.ultimoMb = m.recomendado_mb; poner(m.recomendado_mb); }), this.btnRam));
    this.ultimoMb = actual; poner(Math.min(actual, m.maximo_mb));
  },
  async cambiarIcono() {
    const archivo = await new Promise(res => {
      const inp = el("input", { type: "file", accept: "image/png,image/jpeg,image/gif,image/webp,image/bmp" });
      inp.addEventListener("change", () => res(inp.files[0] || null)); inp.click();
    });
    if (!archivo) return;
    if (archivo.size > 15 * 1024 * 1024) return aviso("La imagen es muy grande (maximo 15 MB).", "mal");
    let img;
    try { img = await createImageBitmap(archivo); } catch { return aviso("No se pudo abrir esa imagen.", "mal"); }
    // recorta al centro (cuadrada) y la achica a 64x64, que es lo que pide Minecraft
    const lado = Math.min(img.width, img.height), cv = el("canvas", { width: 64, height: 64 }), ctx = cv.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, (img.width - lado) / 2, (img.height - lado) / 2, lado, lado, 0, 0, 64, 64);
    const url = cv.toDataURL("image/png"), b64 = url.split(",")[1];
    const vista = el("div", { class: "icono-vista" }, el("img", { src: url, width: 64, height: 64, alt: "" }), el("img", { src: url, width: 128, height: 128, alt: "", class: "grande" }));
    const ok = await modal([orbe("pincel", "morado"), "Nueva imagen del servidor"], el("div", { class: "columna" }, vista,
      el("p", { class: "muted peq" }, "Asi se vera (se recorta al centro y se achica a 64x64, como pide Minecraft).")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Siguiente", icono: "flecha", valor: true }]);
    if (!ok) return;
    await cambioConReinicio(this, "Cambiar imagen del servidor", "Se pondra la imagen nueva en la lista de servidores.", "Cambiando la imagen...", { tipo: "icono_servidor", png: b64 });
  },
  async cargarLoader() {
    let l; try { l = await api("/api/loader", {}); } catch (e) { return vaciar(this.loader, alerta("AVISO", "No se pudo revisar Fabric Loader", e.message)); }
    vaciar(this.loader, el("div", { class: "ajustes-rejilla" },
        control("Version instalada", el("span", { class: "ctl-dato" }, l.actual || "no se pudo leer"), "div"),
        control("Ultima version estable", el("span", { class: "ctl-dato" }, l.ultima || "no se pudo consultar"), "div")),
      l.desactualizado ? el("div", { class: "columna" },
        alerta("AVISO", "Hay una version mas nueva", "Algunos mods nuevos (por ejemplo VeinMiner) necesitan la version nueva y no prenden con la vieja. Antes de actualizar se guarda una copia; si el servidor no prende, se vuelve a la anterior solo."),
        el("div", { class: "pie-cat" }, el("span", { class: "espacio" }), boton(`Actualizar a ${l.ultima}`, "descarga", "", () =>
          cambioConReinicio(this, "Actualizar Fabric Loader", `Fabric Loader pasara de ${l.actual} a ${l.ultima}. Tus mods y mundos no se tocan.`,
            "Actualizando Fabric Loader...", { tipo: "loader_actualizar", version: l.ultima }))))
      : el("p", { class: "muted peq" }, l.actual && l.ultima ? "Esta al dia." : ""));
  }
};

// ============================================================ CONTENIDO (Mods, Texturas y Mundos en pestanas)
const TABS_CONTENIDO = ["mods", "texturas", "mundos"];
definir("contenido", {
  cada: null, tab: "mods",
  crear(r) {
    this.tabs = pestanas([["mods", "Mods"], ["texturas", "Texturas"], ["mundos", "Mundos"]], v => this.abrir(v), "Tipo de contenido", v => "pag-" + v);
    r.prepend(barraPag(this.tabs));
    this.abrir(sessionStorage.getItem("pestanaContenido") || "mods", true);
  },
  abrir(v, sinCargar) {
    if (!TABS_CONTENIDO.includes(v)) v = "mods";
    const cambio = this.tab !== v; this.tab = v;
    sessionStorage.setItem("pestanaContenido", v);
    this.tabs.marcar(v);
    for (const k of TABS_CONTENIDO) $("#pag-" + k).classList.toggle("visible", k === v);
    if (!sinCargar && cambio && actual === "contenido") programar();
  },
  cargar() { return PAGINAS[this.tab].cargar(); }
});

// ============================================================ AJUSTES (organizado como el menu de Opciones de Minecraft)
const MINUTOS_DORMIR = [5, 10, 15, 30, 60];
const ESTADOS_DORMIDO = { despierto: ["ok", "Despierto"], durmiendo: ["dormido", "Durmiendo"],
  despertando: ["aviso", "Despertando..."], apagado: ["gris", "Apagado"], desconocido: ["gris", "No se sabe"] };
const CATEGORIAS = [
  ["apariencia", "sol", "Apariencia", "Tema e idioma"],
  ["chat", "mensaje", "Chat", "Tu nombre en los mensajes"],
  ["sesion", "enlace", "Sesion y conexion", "Equipo, usuario y cerrar sesion"],
  ["energia", "energia", "Energia de la PC", "Reiniciar o apagar la PC del servidor"],
  ["dormido", "luna", "Servidor dormido", "Se apaga solo si nadie juega"],
  ["ram", "ram", "Memoria RAM", "Cuanta memoria usa Minecraft"],
  ["mundo", "varita", "Mundo y reglas del servidor", "Dificultad, PVP, jugadores, imagen"],
  ["loader", "engranaje", "Fabric Loader", "El programa que carga los mods"],
  ["rendimiento", "tareas", "Rendimiento", "Servicios, red, memoria y procesos"],
  ["seguridad", "seguridad", "Seguridad", "Revision y contrasena"],
  ["pc", "monitor", "Esta computadora", "Prender con Windows, no dormir, firewall"],
  ["otras", "pcs", "Otras PCs", "Quién puede manejar este servidor"],
  ["crear", "mas", "Crear otro servidor", "Paper, Fabric, Forge... en la version que quieras"]];     // abre el asistente "instalar"
definir("ajustes", {
  ...AJUSTES_MOVIDOS,
  cada() { return this.cat === "rendimiento" ? PAGINAS.rendimiento.cada() : null; },
  crear(r) {
    this.estado = el("div");
    this.salida = nuevaSalida();
    // apariencia
    this.temaBtns = {};
    const tema = el("div", { class: "segmentos", role: "group", "aria-label": "Tema de colores" },
      [["oscuro", "luna", "Oscuro"], ["claro", "sol", "Claro"]].map(([v, i, t]) =>
        this.temaBtns[v] = el("button", { type: "button", class: "segmento", onclick: () => aplicarTema(v) }, ico(i), t)));
    const marcarTema = t => { for (const [k, b] of Object.entries(this.temaBtns)) { b.classList.toggle("activo", k === t); b.setAttribute("aria-pressed", String(k === t)); } };
    alCambiarTema.push(marcarTema); marcarTema(document.body.classList.contains("oscuro") ? "oscuro" : "claro");
    this.nombreMsg = el("input", { type: "text", maxlength: "24", "aria-label": "Nombre en los mensajes del chat" });
    this.nombreMsg.addEventListener("keydown", e => { if (e.key === "Enter") this.guardarNombre(); });
    this.sesion = el("div", { class: "columna" });
    this.cajaDormido = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.ram = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.loader = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.cajaPc = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.cajaOtras = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.ajustes = el("div", { class: "ajustes-rejilla" }, el("p", { class: "muted" }, "Cargando..."));
    this.btnGuardar = boton("Guardar cambios", "guardar", "gris", () => this.guardarAjustes());
    this.iconoImg = el("img", { alt: "", width: 48, height: 48 });
    this.nombreSrv = el("input", { type: "text", maxlength: "40", "aria-label": "Nombre del servidor en BlockHost", spellcheck: "false" });
    this.nombreSrv.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); this.guardarNombreSrv(); } });
    const ayProps = ayuda("Dificultad, modo de juego y expulsar inactivos se cambian al instante. Los demas necesitan reiniciar el servidor (1 a 3 minutos): puedes hacerlo ahora, cuando no haya nadie, o dejarlo pendiente.");
    const pie = (...b) => el("div", { class: "pie-cat" }, el("span", { class: "espacio" }), ...b);
    const nota = t => el("p", { class: "muted peq" }, t);
    const reinicia = () => alerta("INFO", "Este cambio reinicia el servidor", "Te pregunto si aplicarlo ahora, cuando no haya nadie, o dejarlo pendiente.");
    const grande = (icono, t, d, clase, fn) => el("button", { type: "button", class: "ctl ctl-boton " + (clase || ""), onclick: fn },
      el("span", { class: "ctl-etq" }, ico(icono), el("span", {}, el("b", {}, t), el("span", { class: "muted peq" }, d))), ico("flecha", "categoria-flecha"));
    this.paneles = {
      apariencia: [el("div", { class: "ajustes-rejilla" }, control("Tema", tema, "div"), control("Idioma / Language", selectorIdioma(), "div")),
        nota(`Automático usa el idioma de este dispositivo (${NOMBRES_IDIOMA[IDIOMAS.delDispositivo()]}).`)],
      chat: [el("div", { class: "ajustes-rejilla" }, control("Nombre en el chat", this.nombreMsg)),
        nota("Asi apareces en el chat cuando mandas mensajes desde aqui."), pie(boton("Guardar", "check", "", () => this.guardarNombre()))],
      sesion: [this.sesion],
      energia: [el("div", { class: "ajustes-rejilla" },
          grande("reiniciar", "Reiniciar la PC", "Unos 2 minutos sin servidor", "", () => energiaPC("reboot")),
          grande("energia", "Apagar la PC", "El servidor deja de funcionar", "peligro", () => energiaPC("poweroff"))),
        nota("Antes se avisa a los jugadores en el chat y el mundo se guarda solo.")],
      dormido: [this.cajaDormido],
      ram: [reinicia(), this.ram],
      mundo: [el("div", { class: "columna apretada" }, el("h3", { class: "sub-seccion" }, "Nombre del servidor"),
          el("p", { class: "muted peq" }, "El nombre en BlockHost solo lo ves tu en este programa. El mensaje en la lista es lo que ven tus amigos en Minecraft al buscar el servidor.")),
        el("div", { class: "ajustes-rejilla" },
          control("Nombre del servidor (en BlockHost)", [this.nombreSrv, botonIco("check", "mini", "Guardar nombre", () => this.guardarNombreSrv())], "label", "ancho")),
        el("h3", { class: "sub-seccion" }, "Lo que ven los jugadores"),
        el("div", { class: "fila-icono" }, el("span", { class: "icono-servidor" }, this.iconoImg),
          el("div", { class: "fila-item-txt" }, el("b", {}, "Imagen del servidor"), el("span", { class: "muted peq" }, "Sale junto al nombre en la lista de servidores.")),
          el("span", { class: "espacio" }), boton("Cambiar imagen", "pincel", "mini gris", () => this.cambiarIcono()), ayProps.boton),
        ayProps.texto, this.ajustes, pie(boton("Reglas de juego", "cubo", "gris", () => irA("mundos")), this.btnGuardar)],
      loader: [this.loader],
      pc: [this.cajaPc],
      otras: [this.cajaOtras, pie(this.btnCodigo = boton("Permitir conectar con código", "enlace", "gris oculto", permitirConCodigo),
        boton("Agregar otra PC", "mas", "", () => { agregarOtraPC(() => this.cargarOtras()); }))],
      rendimiento: [$("#pag-rendimiento")],
      seguridad: [$("#pag-seguridad")]
    };
    for (const k of Object.keys(this.paneles)) this.paneles[k] = el("div", { class: "cat-panel oculto", "data-cat": k }, this.paneles[k]);
    this.rejilla = el("div", { class: "categorias" }, CATEGORIAS.map(([v, i, t, d]) => el("button", { type: "button", class: "categoria", "data-cat": v, onclick: () => this.abrir(v) },
      el("span", { class: "categoria-ico" }, ico(i)), el("span", { class: "categoria-txt" }, el("b", {}, t), el("span", {}, d)), ico("flecha", "categoria-flecha"))));
    this.titulo = el("h2", { class: "sub-titulo" });
    this.vistaCat = el("div", { class: "vista-cat oculto" },
      el("div", { class: "sub-cab" }, boton("Volver", "volver", "gris", () => this.abrir(null)), this.titulo),
      this.estado, Object.values(this.paneles), resultado(this.salida));
    vaciar(r, this.rejilla, this.vistaCat);
    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape" && actual === "ajustes" && this.cat && $("#cubiertaModal").classList.contains("oculto")) { this.abrir(null); ev.preventDefault(); }
    });
    this.abrir(sessionStorage.getItem("catAjustes"), true);
  },
  abrir(v, sinCargar) {
    if (v === "crear") { if (!sinCargar) return irA("instalar"); v = null; }     // no es un panel: lleva al asistente
    if (v && !this.paneles[v]) v = null;
    const antes = this.cat; this.cat = v || null;
    if (v) sessionStorage.setItem("catAjustes", v); else sessionStorage.removeItem("catAjustes");
    this.rejilla.classList.toggle("oculto", !!v); this.vistaCat.classList.toggle("oculto", !v);
    if (antes !== this.cat && !sinCargar) animarEntrada(v ? this.vistaCat : this.rejilla, v ? "entra-der" : "entra-izq");
    for (const [k, p] of Object.entries(this.paneles)) p.classList.toggle("oculto", k !== v);
    const c = CATEGORIAS.find(x => x[0] === v); this.titulo.textContent = c ? c[2] : "";
    if (antes !== this.cat) $(".contenido").scrollTop = 0;
    if (!sinCargar && actual === "ajustes") {
      programar();
      if (v) this.vistaCat.querySelector(".sub-cab .btn").focus();
      else if (antes) { const b = [...this.rejilla.children][CATEGORIAS.findIndex(x => x[0] === antes)]; if (b) b.focus(); }
    }
  },
  async guardarNombreSrv() {
    const v = this.nombreSrv.value.trim();
    if (!v) return aviso("Escribe un nombre.", "mal");
    await guardarNombreServidor(v);
  },
  async guardarNombre() {
    const v = this.nombreMsg.value.trim();
    if (!v) return aviso("Escribe un nombre.", "mal");
    await hacer({ tipo: "nombre_mensajes", valor: v }, "Nombre guardado.");
  },
  pintarSesion() {
    const s = sesionInfo || {}, local = s.modo === "local";
    vaciar(this.sesion,
      el("div", { class: "ajustes-rejilla" },
        control("Servidor abierto", el("span", { class: "ctl-dato" }, local ? "Esta computadora" : (s.host || "—")), "div"),
        s.windows || s.agente ? null : control("Usuario de Linux", el("span", { class: "ctl-dato" }, s.usuario || "—"), "div"),
        s.windows || s.agente ? null : control("Cierre automatico", el("span", { class: "ctl-dato" }, "20 min sin uso"), "div"),
        control("Version de BlockHost", el("span", { class: "ctl-dato" }, Actualizacion && Actualizacion.info ? Actualizacion.info.actual : "—",
          botonIco("reiniciar", "mini gris", "Buscar actualizaciones", () => Actualizacion.revisar(true))), "div")),
      el("div", { class: "pie-cat" }, boton("Cambiar de servidor", "servidor", "gris", cambiarServidor), el("span", { class: "espacio" }),
        boton("Cerrar sesion", "salir", "rojo", cerrarSesion)),
      el("p", { class: "muted peq aviso-mojang" }, "BlockHost no es un producto oficial de Minecraft. No esta aprobado ni asociado con Mojang ni Microsoft."));
  },
  async cargarPc() {
    let d;
    try { d = await api("/api/windows"); }
    catch (e) { return vaciar(this.cajaPc, alerta("AVISO", "No se pudo revisar esta computadora", e.message)); }
    if (this.cajaPc.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return;
    const o = d.opciones || {}, fw = d.firewall || {};
    const opcion = (clave, titulo, texto) => {
      const sw = interruptor(o[clave], { "aria-label": titulo });
      sw.addEventListener("change", async () => {
        sw.disabled = true;
        const r = await hacer({ tipo: "opciones_windows", cambios: { [clave]: sw.checked } }, "Guardado.");
        if (!r.ok) sw.checked = !!o[clave];
        sw.disabled = false;
      });
      return el("div", { class: "opcion-pc" }, control(titulo, sw), el("p", { class: "muted peq" }, texto));
    };
    vaciar(this.cajaPc,
      opcion("inicio", "Prender al iniciar Windows", "Cuando prendes la computadora y entras a tu usuario, el servidor se prende solo, sin abrir BlockHost."),
      opcion("no_dormir", "No dormir con jugadores", "Mientras alguien esta jugando, Windows no pone la computadora a dormir. Cuando no hay nadie, vuelve a lo normal."),
      opcion("nunca_dormir", "No dormir nunca", "La computadora no se duerme sola nunca. Sirve si la manejas desde otra PC."),
      el("div", { class: "opcion-pc" },
        control("Puerto en el Firewall", fw.abierto ? el("span", { class: "pill ok" }, "Abierto") :
          sesionInfo.agente && sesionInfo.agente.id !== "local" ? el("span", { class: "ctl-dato" }, "Hazlo en la PC del servidor") :
          boton("Abrir puerto", "candado", "mini", async () => {
            aviso("Windows te va a pedir permiso: toca \"Si\".");
            const r = await hacer({ tipo: "firewall_windows" });
            if (r.ok) this.cargarPc();
          }), "div"),
        el("p", { class: "muted peq" }, fw.abierto
          ? `El puerto ${(fw.puertos || []).join(", ")} ya esta abierto para que tus amigos puedan entrar.`
          : `Abre el puerto ${(fw.puertos || []).join(", ") || "del servidor"} para que tus amigos de la casa (o por un tunel) puedan entrar. Windows pide permiso una vez.`)),
      el("p", { class: "muted peq" }, d.vigilante
        ? "El vigilante de BlockHost esta activo: si el servidor se cae lo vuelve a prender, aunque cierres esta ventana."
        : "El vigilante de BlockHost se activa en cuanto haya un servidor creado."));
  },
  async cargarOtras() {
    this.btnCodigo.classList.toggle("oculto", !(sesionInfo.modo === "remoto" && !sesionInfo.agente));
    if (!sesionInfo.agente && !estaPCDaCodigos())     // esta PC todavia no da codigos: nadie mas tiene acceso
      return vaciar(this.cajaOtras, vacioBonito("pcs", "Ninguna otra PC tiene acceso", "Toca Agregar otra PC para darle acceso a una."));
    let d;
    try { d = await api("/api/agente/pcs"); }
    catch (e) { if (e.message !== "Sin sesion") vaciar(this.cajaOtras, alerta("AVISO", "No se pudo ver la lista de PCs", e.message)); return; }
    const pcs = d.pcs || [];
    vaciar(this.cajaOtras, el("p", { class: "muted peq" }, "Estas PCs pueden manejar el servidor desde la red de tu casa."),
      pcs.length ? el("div", { class: "cartas lista-filas" }, pcs.map(p => {
        const yo = p.id === d.yo;
        return el("div", { class: "fila-item" }, orbe("monitor", yo ? "" : "gris"),
          el("div", { class: "fila-item-txt" }, el("span", { class: "pc-nombre" }, p.nombre ? el("b", { "data-no-tr": "" }, p.nombre) : el("b", {}, "PC sin nombre"), yo ? el("span", { class: "pill ok" }, "Esta PC") : null),
            el("span", { class: "muted peq" }, `Tiene acceso desde el ${fechaTxt(p.desde)} · Última vez: ${haceTxt(p.visto)}`)),
          boton("Quitar acceso", "basura", "mini rojo", () => this.quitarPC(p, yo)));
      })) : vacioBonito("pcs", "Ninguna otra PC tiene acceso", "Toca Agregar otra PC para darle acceso a una."));
  },
  async quitarPC(p, yo) {
    const txt = yo ? "Esta PC dejará de manejar el servidor. Para volver a entrar vas a necesitar un código nuevo."
      : `${p.nombre || "Esa PC"} ya no podrá manejar el servidor. Si la quieres de vuelta, dale un código nuevo.`;
    if (!await confirmar("Quitar acceso", txt, true)) return;
    try { await api("/api/agente/quitar", { id: p.id }); aviso("Acceso quitado."); }
    catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
    this.cargarOtras();
  },
  async cargarDormido() {
    let d;
    try { d = await api("/api/despertador"); }
    catch (e) { return vaciar(this.cajaDormido, alerta("AVISO", "No se pudo revisar el servidor dormido", e.message)); }
    const min = Number(d.minutos) || 10;
    const sw = interruptor(d.activo, { id: "swDormido", "aria-label": "Servidor dormido" });
    const sel = el("select", { "aria-label": "Minutos sin jugadores antes de dormir" },
      [...new Set([...MINUTOS_DORMIR, min])].sort((a, b) => a - b).map(m => el("option", { value: String(m), selected: m === min }, `${m} minutos`)));
    const explicar = el("p", { class: "muted peq" });
    const texto = () => { explicar.textContent = `Si nadie juega durante ${sel.value} minutos el servidor se apaga para ahorrar recursos. Cuando un amigo intenta entrar ve "Servidor dormido"; al tocar Unirse se prende y en ~1 minuto puede entrar.`; };
    const enviar = async () => {
      sw.disabled = sel.disabled = true;
      const r = await hacer({ tipo: "despertador", activo: sw.checked, minutos: Number(sel.value) },
        sw.checked ? `Servidor dormido activado (${sel.value} minutos).` : "Servidor dormido desactivado.");
      if (!r.ok) sw.checked = !!d.activo;
      if (PAGINAS.inicio) PAGINAS.inicio.despHora = 0;
      this.cargarDormido();
    };
    sw.addEventListener("change", enviar);
    sel.addEventListener("change", () => { texto(); if (sw.checked) enviar(); });
    texto();
    const [cls, txt] = ESTADOS_DORMIDO[d.estado] || ESTADOS_DORMIDO.desconocido;
    const ahora = Date.now() / 1000;
    let detalle = null;
    if (d.activo && d.estado === "despierto") {
      if (d.jugadores > 0) detalle = `${d.jugadores} jugando ahora: no se dormira.`;
      else if (d.vacio_desde) {
        const pasan = Math.max(0, Math.floor((ahora - d.vacio_desde) / 60)), faltan = Math.max(0, min - pasan);
        detalle = `Nadie conectado desde hace ${pasan} min. Se dormira en unos ${faltan} min si nadie entra.`;
      }
    } else if (d.estado === "durmiendo" && d.desde) detalle = `Dormido desde hace ${dur(ahora - d.desde)}.`;
    vaciar(this.cajaDormido,
      el("div", { class: "ajustes-rejilla fila-dormido" },
        control(d.activo ? "Servidor dormido: activado" : "Servidor dormido: desactivado", sw),
        control("Dormir tras", sel),
        control("Estado ahora", el("span", { class: "pill " + cls }, txt), "div")),
      explicar,
      detalle ? el("p", { class: "peq" }, detalle) : null,
      d.instalado === false && !d.activo ? el("p", { class: "muted peq" }, "Al activarlo se instala un pequeno servicio en la PC del servidor (tarda unos segundos).") : null);
  },
  async cargar() {
    const c = this.cat;
    if (!c) return;
    if (c === "rendimiento") { const p = PAGINAS.rendimiento; if (!p.pausado) await p.cargar(); return; }
    if (c === "seguridad") return PAGINAS.seguridad.cargar();
    if (c === "sesion") this.pintarSesion();
    if (c === "chat") api("/api/sesion").then(s => { if (document.activeElement !== this.nombreMsg) this.nombreMsg.value = s.nombre_mensajes || ""; }).catch(() => {});
    if (c === "dormido") this.cargarDormido();
    if (c === "ram") this.cargarRam();
    if (c === "loader") this.cargarLoader();
    if (c === "pc") this.cargarPc();
    if (c === "otras") this.cargarOtras();
    if (c === "mundo") {
      api("/api/proyecto").then(p => { if (document.activeElement !== this.nombreSrv) this.nombreSrv.value = p.nombre || ""; }).catch(() => {});
      api("/api/icono", {}).then(r => { if (r.png) this.iconoImg.src = "data:image/png;base64," + r.png; else this.iconoImg.removeAttribute("src"); }).catch(() => {});
      const d = await api("/api/mundos");
      this.pintarAjustes(d.ajustes || {});
    }
  }
});

// ------------------------------------------------------------ energia de la PC del servidor
const NOTA_PRENDER = "Para prenderla a distancia, la PC del servidor necesita estar conectada por cable de red y tener activado " +
  "\"Wake on LAN\" en la BIOS. Por WiFi casi nunca funciona. Otra opcion facil: activar en la BIOS \"Restore on AC Power Loss = Power On\" " +
  "y conectarla a un enchufe inteligente: apagas y prendes el enchufe y la PC del servidor arranca sola.";
async function menuEnergia() {
  const r = await modal([orbe("energia", "rojo"), "Energia de la PC del servidor"], el("div", { class: "opciones" },
    el("button", { class: "opcion", type: "button", onclick: () => $("#modal").cerrar("reboot") }, orbe("reiniciar", "", true),
      el("div", {}, el("b", {}, "Reiniciar"), el("span", {}, "Se apaga y vuelve a prender sola. Unos 2 minutos sin servidor."))),
    el("button", { class: "opcion", type: "button", onclick: () => $("#modal").cerrar("poweroff") }, orbe("energia", "rojo", true),
      el("div", {}, el("b", {}, "Apagar"), el("span", {}, "Se apaga por completo. El servidor deja de funcionar."))),
    el("p", { class: "muted peq" }, "Antes de apagar se avisa a los jugadores en el chat y el mundo se guarda solo.")),
    [{ texto: "Cancelar", clase: "gris", valor: null }]);
  if (r) await energiaPC(r);
}
async function energiaPC(r) {
  if (r === "poweroff" && !await confirmar("Apagar la PC del servidor", "Despues de apagarla, para prenderla de nuevo probablemente tendras que presionar su boton de encendido. " + NOTA_PRENDER, true)) return;
  if (r === "reboot" && !await confirmar("Reiniciar la PC del servidor", "Los jugadores se desconectaran unos 2 minutos. ¿Continuar?", true)) return;
  aviso(r === "reboot" ? "Reiniciando... avisando a los jugadores (10 s)." : "Apagando... avisando a los jugadores (10 s).");
  const res = await hacer({ tipo: "energia", modo: r });
  if (res.ok) setTimeout(() => sesionTerminada(res.mensaje), 2500);
}
async function prenderPC() {
  let r;
  try { r = await api("/api/prender", {}); } catch (e) { r = { ok: false, mensaje: e.message }; }
  await modal([orbe("energia", "verde"), "Prender la PC del servidor"], el("div", {}, el("p", {}, r.mensaje), el("p", { class: "muted peq" }, NOTA_PRENDER)),
    [{ texto: "Entendido", valor: true }]);
}

// ------------------------------------------------------------ sesion, inactividad, latido
let sesionActiva = false, ultimaActividad = Date.now();
let sesionInfo = { modo: "remoto", host: "", usuario: "" };            // con que equipo estamos conectados
let infoLogin = { puede_local: false, usuario_local: "" }, modoLogin = "remoto";
// se termino la sesion: con IP y contrasena se vuelve a pedir la contrasena; con codigo o en esta PC, al inicio
// (quien entro con codigo no tiene IP ni contrasena que escribir)
function sesionTerminada(msg) {
  if (sesionInfo.agente || sesionInfo.windows || sesionInfo.modo === "local" && infoLogin.puede_windows) return mostrarBienvenida(msg, { nivel: "INFO" });
  mostrarLogin(msg);
}
function mostrarLogin(msg) {
  sesionActiva = false; clearTimeout(reloj); Conectar.parar();
  $("#app").classList.add("oculto"); $("#pantallaBienvenida").classList.add("oculto"); $("#pantallaLogin").classList.remove("oculto");
  $("#loginPaso").classList.add("oculto");
  if (msg) { $("#loginMsg").textContent = msg; $("#loginMsg").dataset.aviso = "1"; }
  $("#lPw").value = ""; enfocarTitulo($("#formLogin"));
}
let usuarioActual = "", claveAbierta = null;
const claveDe = info => info.modo === "agente" ? (info.agente.id === "local" ? (infoLogin.puede_windows ? "windows" : "local") : "agente:" + info.agente.id)
  : info.modo === "windows" ? "windows" : info.modo === "local" ? "local" : "ip:" + (info.host || "");
// lo que responde /api/sesion -> lo que necesita mostrarApp
const infoDeSesion = (s, otro) => s && s.modo === "agente" && s.agente ? { modo: "agente", agente: s.agente } : otro;
// ------------------------------------------------------------ actualizaciones de BlockHost
var Actualizacion = {     // var: pintarSesion la puede leer aunque se llame antes de esta linea
  info: null, mostrada: false, sondeo: null, reiniciando: false, errorAvisado: null,
  async revisar(aMano) {
    let i;
    try { i = await api("/api/actualizacion" + (aMano ? "?forzar=1" : "")); }
    catch (e) { if (aMano) aviso(e.message, "mal"); return; }
    this.info = i;
    if (PAGINAS.ajustes && PAGINAS.ajustes.cat === "sesion") PAGINAS.ajustes.pintarSesion();
    if (i.hay && i.puede_instalar) {          // se baja sola: indicador / "Reiniciar para actualizar" arriba
      this.pintarBarra();
      if (aMano && !i.error) aviso(i.lista ? "La actualización está lista." : "Descargando actualización…");
    } else if (i.hay) this.mostrar(aMano);     // no se puede instalar sola (carpeta protegida...): "Descargar" abre la pagina
    else if (aMano) aviso(i.error || `Ya tienes la version mas nueva (${i.actual}).`, i.error ? "mal" : "bien");
    clearTimeout(this.sondeo);
    if (i.descargando) this.sondeo = setTimeout(() => this.revisar(false), 3000);
    // otro proceso tenia la actualizacion ocupada: se vuelve a probar en un rato
    else if (i.hay && i.puede_instalar && !i.lista && !i.error) this.sondeo = setTimeout(() => this.revisar(false), 60000);
  },
  // arriba, junto al nombre del servidor: discreto mientras baja; boton cuando esta lista
  pintarBarra() {
    const i = this.info, barra = $(".barra-sup");
    if (!barra) return;
    let caja = $("#actBarra");
    if (!caja) { caja = el("span", { id: "actBarra", class: "act-barra", role: "status", "aria-live": "polite" }); barra.insertBefore(caja, $("#infoConexion")); }
    if (i.descargando) vaciar(caja, el("span", { class: "act-bajando" }, el("span", { class: "girando", "aria-hidden": "true" }), "Descargando actualización…"));
    else if (i.lista) vaciar(caja, boton("Reiniciar para actualizar", "reiniciar", "mini act-reiniciar", () => this.reiniciar()));
    else if (i.error) {
      vaciar(caja, el("span", { class: "act-error", title: i.error }, ico("alerta"), "Falló la actualización"),
        boton("Reintentar", null, "mini gris", () => this.revisar(true)));
      if (this.errorAvisado !== i.error) { this.errorAvisado = i.error; aviso(i.error, "mal"); }     // el detalle, una vez
    }
    else caja.remove();
  },
  mostrar(aMano) {
    if (this.mostrada && !aMano) return;
    this.mostrada = true;
    const i = this.info, viejo = $("#bannerActualizacion");
    if (viejo) viejo.remove();
    const caja = el("div", { id: "bannerActualizacion", class: "banner-act", role: "status" },
      orbe("descarga", ""),
      el("div", { class: "fila-item-txt" }, el("b", {}, `Hay una version nueva de BlockHost: ${i.nueva}`),
        el("span", { class: "muted peq" }, `Tienes la ${i.actual}. Tus servidores y mundos no se tocan.`)),
      el("div", { class: "grupo-btn" },
        i.notas ? boton("Novedades", "lista", "mini gris", () => modal([orbe("info", ""), "Novedades de la " + i.nueva],
          el("pre", { class: "notas-version" }, i.notas), [{ texto: "Cerrar", valor: null }])) : null,
        boton("Descargar", "descarga", "mini", () => hacer({ tipo: "abrir_pagina_blockhost" }, "Abriendo la pagina de descarga...")),
        botonIco("x", "mini gris", "Mas tarde", () => caja.remove())));
    document.body.append(caja);
  },
  // sin preguntar: pantalla "Actualizando…", BlockHost se cierra y se vuelve a abrir en la misma seccion
  async reiniciar() {
    if (this.reiniciando) return;
    this.reiniciando = true;
    const seccion = seccionActual();
    localStorage.setItem("seccionAlVolver", seccion);
    const pantalla = el("div", { class: "pantalla-actualizando", role: "alert", "aria-live": "assertive" },
      el("div", { class: "pa-caja" }, el("span", { class: "girando pa-girando", "aria-hidden": "true" }),
        el("h2", {}, "Actualizando…"), el("p", { class: "muted" }, "BlockHost se vuelve a abrir en unos segundos.")));
    document.body.append(pantalla);
    try {
      const r = await api("/api/accion", { tipo: "reiniciar_actualizacion", seccion });
      if (!r.ok) throw new Error(r.mensaje || "No se pudo actualizar.");
    } catch (e) {
      this.reiniciando = false; pantalla.remove(); localStorage.removeItem("seccionAlVolver");
      return aviso(e.message || "No se pudo actualizar.", "mal");
    }
    // la version nueva abre su propia ventana: esta se cierra cuando el programa viejo deja de contestar
    const esperar = () => setTimeout(() => apiReal("/api/ping").then(esperar, () => window.close()), 1500);
    esperar();
  }
};
// "contenido/mods", "ajustes/sesion"... para volver al mismo lugar tras actualizar
function seccionActual() {
  const p = PAGINAS[actual], sub = p && (p.tab || p.cat);
  return actual + (typeof sub === "string" && /^[a-z]{1,20}$/.test(sub) ? "/" + sub : "");
}

function mostrarApp(info) {
  if (info.modo === "agente") info.agente = info.agente || {};
  // otro servidor que el que ya estaba en pantalla: se recarga para no mostrar datos del anterior
  const clave = claveDe(info);
  if (claveAbierta && claveAbierta !== clave) return location.reload();
  claveAbierta = clave;
  // con la PC del servidor por codigo, se oculta lo mismo que si estuvieras sentado en ella (modo_real)
  const ag = info.modo === "agente" ? info.agente : null, real = ag ? ag.modo_real : info.modo;
  const local = info.modo === "local" || info.modo === "windows" || (!!ag && ag.id === "local");
  document.body.classList.toggle("modo-windows", real === "windows");
  // Ajustes > Otras PCs: con codigo, o si esta PC puede ser servidor (alli se da el codigo para otra PC)
  document.body.classList.toggle("con-otras-pcs", !!ag || estaPCDaCodigos() || (local && puedeDarCodigos()));
  sesionInfo = { modo: local ? "local" : "remoto", windows: real === "windows", agente: ag,
                 host: local ? "este equipo" : ag ? (ag.nombre || "PC del servidor") : (info.host || ""),
                 usuario: ag ? "" : (local ? info.usuario_local : info.usuario) || info.usuario || "" };
  sesionActiva = true; usuarioActual = sesionInfo.usuario;
  agenteEnCurso = ag && ag.id && ag.id !== "local" ? { id: ag.id, nombre: ag.nombre } : null;
  if (ag && ag.protocolo_ok === false) aviso("Actualiza BlockHost en la PC del servidor", "mal");
  if (infoLogin.ayudante_viejo && !ayudanteViejoVisto) { ayudanteViejoVisto = true; pantallaAyudanteViejo(); }
  localStorage.setItem("bienvenidaVista", "1");
  Conectar.parar();
  $("#pantallaBienvenida").classList.add("oculto"); $("#pantallaLogin").classList.add("oculto"); $("#app").classList.remove("oculto");
  vaciar($("#infoConexion"), ico(sesionInfo.modo === "local" ? "monitor" : "enlace"),
    sesionInfo.modo === "local" ? "Esta computadora" : sesionInfo.host || "conectado", ico("abajo"));
  if (PAGINAS.ajustes) PAGINAS.ajustes.pintarSesion();
  irA(actual);
  Pendientes.cargar();
  if (!Actualizacion.info) Actualizacion.revisar(false);
  if (actual !== "inicio") PAGINAS.inicio.cargar().catch(() => {});
  api("/api/instalado", {}).then(e => {     // computadora sin servidor (o creando uno): abrir el asistente "Crear servidor"
    const creando = e.instalando || (e.progreso && !e.progreso.fin), nada = !e.carpeta && !e.servicio;
    $("#menuInstalar").classList.toggle("oculto", !(creando || !e.instalado));
    if (creando || nada) irA("instalar");
  }).catch(() => {});
}
async function cerrarSesion() { sesionActiva = false; await api("/api/logout", {}).catch(() => {}); mostrarBienvenida("Sesión cerrada.", { nivel: "INFO" }); }
// cambiar entre tus servidores: esta computadora, la PC a la que te conectas y las PCs emparejadas con codigo
// olvidar una PC con codigo (pide confirmar); true si se olvido
async function olvidarPC(id, nombre) {
  nombre = nombre || "esta PC";
  if (!await confirmar("Olvidar " + nombre, "Ya no va a salir en tu lista. Para volver a usarla vas a necesitar un código nuevo de esa PC.", true)) return false;
  try { await api("/api/agente/olvidar", { id }); aviso(`Listo, se olvidó ${nombre}.`); return true; }
  catch (e) { aviso(e.message, "mal"); return false; }
}
async function cambiarServidor(msg) {
  if (typeof msg !== "string") msg = "";     // tambien se usa como manejador de clic (llega el evento)
  let s = infoLogin;
  try { s = infoLogin = await api("/api/sesion"); } catch { /* se usan los datos que ya habia */ }
  const abierto = sesionActiva ? claveAbierta : null, lista = [];
  if (s.puede_windows || s.puede_local) lista.push({ clave: s.puede_windows ? "windows" : "local", ico: "monitor", t: "Esta computadora", d: "Está en esta PC" });
  if (s.host) lista.push({ clave: "ip:" + s.host, ico: "red", t: s.host, d: `Por IP${s.usuario ? " · " + s.usuario : ""}` });
  const extras = [{ clave: "codigo", ico: "pcs", t: "Controlar un servidor con código", d: "Escribe el código que te muestra la otra PC." },
    { clave: "nuevo", ico: "mas", t: "Conectar por IP y contraseña", d: "Para servidores Linux sin pantalla." }];
  const opcion = x => {
    const es = x.clave === abierto;
    return el("button", { type: "button", class: "bv-opcion" + (es ? " abierto" : ""), disabled: es ? "" : null, onclick: () => $("#modal").cerrar(x.clave) },
      el("span", { class: "bv-ico" }, ico(x.ico)), el("span", { class: "bv-txt" }, el("b", {}, x.t), el("span", {}, es ? "Abierto ahora" : x.d)));
  };
  // PCs emparejadas (clave agente:<id>); cada una con su boton "Olvidar"
  const agentes = new Map();
  for (const a of [...(s.agentes || []), ...(s.agente ? [s.agente] : [])]) if (a.id !== "local") agentes.set(a.id, a.nombre || "PC del servidor");
  const filaAgente = (id, nombre) => el("div", { class: "sel-fila" }, opcion({ clave: "agente:" + id, ico: "servidor", t: nombre, d: "Con código" }),
    "agente:" + id === abierto ? null : botonIco("basura", "gris", "Olvidar " + nombre, () => $("#modal").cerrar({ olvidar: id, nombre })));
  const cajaAgentes = el("div", { class: "bv-opciones" }, [...agentes].map(([id, n]) => filaAgente(id, n)));
  if (!s.agentes) api("/api/agente/buscar", {}).then(r => {     // sin la lista guardada: las que contestan en la red
    for (const a of r.agentes || []) if (a.emparejado && !agentes.has(a.id)) { agentes.set(a.id, a.nombre); cajaAgentes.append(filaAgente(a.id, a.nombre)); }
  }).catch(() => {});
  const elegido = await modal("Tus servidores", el("div", { class: "bv-opciones" }, msg ? alerta("AVISO", msg) : null,
    lista.map(opcion), cajaAgentes, extras.map(opcion)), [{ texto: "Cerrar", clase: "gris", valor: null }]);
  if (elegido && elegido.olvidar) { await olvidarPC(elegido.olvidar, elegido.nombre); return cambiarServidor(msg); }
  if (!elegido || elegido === abierto) return;
  sesionActiva = false;
  await api("/api/logout", {}).catch(() => {});
  if (elegido.startsWith("agente:")) return entrarAgente(elegido.slice(7), agentes.get(elegido.slice(7)));
  if (elegido === "codigo") return pantallaControlar();
  if (elegido === "windows") return entrarWindows();
  if (elegido === "local") return bvIrALogin("local");
  if (elegido === "nuevo") { $("#lHost").value = ""; $("#lUser").value = ""; return bvIrALogin("remoto"); }
  entrarPorIP(s);
}
$("#infoConexion").addEventListener("click", cambiarServidor);

// login: "este equipo es el servidor" (local) o "conectarme a otro equipo" (remoto)
function elegirModoLogin(m) {
  if (m !== "local" || !(infoLogin.puede_local || infoLogin.puede_windows)) m = "remoto";
  modoLogin = m;
  const local = m === "local", win = local && infoLogin.puede_windows;
  $("#lPw").closest(".campo").classList.toggle("oculto", win); $("#lPw").disabled = win;
  document.querySelectorAll("#modoLogin .segmento").forEach(b => {
    const si = b.dataset.modo === m; b.classList.toggle("activo", si); b.setAttribute("aria-selected", String(si)); b.tabIndex = si ? 0 : -1;
  });
  $("#bloqueLocal").classList.toggle("oculto", !local); $("#bloqueRemoto").classList.toggle("oculto", local);
  $("#lHost").disabled = $("#lUser").disabled = local;     // deshabilitados = no se validan
  $("#lPwEtq").textContent = local ? "Contraseña de Linux" : "Contraseña";
  $("#notaLocal").textContent = win ? "El servidor corre en esta PC con Windows." : `Usuario: ${infoLogin.usuario_local || "—"}`;
  $("#lError").textContent = "";
  $("#loginTitulo").textContent = local ? "En esta PC" : "Entrar con IP y contraseña";
  $("#loginAyuda").classList.toggle("oculto", local); $("#btnPrender").classList.toggle("oculto", local);
  const msg = $("#loginMsg");      // el subtitulo cambia con el modo, salvo que muestre un aviso (ej. "Se cerro la sesion")
  if (!msg.dataset.aviso) msg.textContent = win ? "El servidor corre en esta PC." : local ? "Escribe tu contraseña de Linux." : "Escribe los datos de la PC del servidor.";
}
document.querySelectorAll("#modoLogin .segmento").forEach(b => {
  b.addEventListener("click", () => { elegirModoLogin(b.dataset.modo); localStorage.setItem("modoLogin", modoLogin); $("#lPw").focus(); });
  b.addEventListener("keydown", ev => {
    if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
    elegirModoLogin(modoLogin === "local" ? "remoto" : "local"); localStorage.setItem("modoLogin", modoLogin);
    $(`#modoLogin .segmento[data-modo="${modoLogin}"]`).focus(); ev.preventDefault();
  });
});
async function buscarEnRed() {
  const caja = $("#resBuscar"), btn = $("#btnBuscar");
  btn.disabled = true;
  vaciar(caja, el("span", { class: "muted peq buscando" }, el("span", { class: "girando", "aria-hidden": "true" }), "Buscando en tu red... (unos segundos)"));
  let r;
  try { r = await api("/api/buscar", {}); }
  catch (e) { return vaciar(caja, el("span", { class: "muted peq" }, "No se pudo buscar (" + e.message + "). Escribe la IP.")); }
  finally { btn.disabled = false; }
  const lista = r.encontrados || [];
  if (!lista.length) return vaciar(caja, el("span", { class: "muted peq" }, "No se encontró nada. Escribe la IP."));
  const chips = el("div", { class: "chips" }, lista.map(x => el("button", {
    type: "button", class: "chip chip-pc" + (x.propia ? " propia" : "") + (x.ip === $("#lHost").value.trim() ? " activo" : ""),
    title: x.propia ? "Es esta misma computadora" : "Usar esta IP",
    onclick: ev => {
      $("#lHost").value = x.ip;
      chips.querySelectorAll(".chip").forEach(c => c.classList.toggle("activo", c === ev.currentTarget));
      ($("#lUser").value ? $("#lPw") : $("#lUser")).focus();
    } }, ico(x.propia ? "monitor" : "servidor"), `${x.nombre || "Sin nombre"} · ${x.ip}`, x.propia ? el("span", { class: "etq-propia" }, "este equipo") : null)));
  vaciar(caja, el("span", { class: "muted peq" }, lista.length === 1 ? "Encontré 1 equipo, tócalo para usarlo:" : `Encontré ${lista.length} equipos, toca uno para usarlo:`), chips);
}
$("#btnBuscar").addEventListener("click", buscarEnRed);
vaciar($("#btnBuscar"), ico("buscar"), "Buscar");

$("#formLogin").addEventListener("submit", async ev => {
  ev.preventDefault();
  if (modoLogin === "local" && infoLogin.puede_windows) return entrarWindows();
  const local = modoLogin === "local", pw = $("#lPw").value;
  // "pw" es el nombre del contrato v3; "password" se manda tambien por compatibilidad con la version anterior
  const datos = local ? { modo: "local", pw, password: pw }
    : { modo: "remoto", host: $("#lHost").value.trim(), usuario: $("#lUser").value.trim(), pw, password: pw };
  $("#lError").textContent = ""; $("#lBtn").disabled = true; $("#lBtn").textContent = "Conectando...";
  try {
    let r = await api("/api/login", datos);
    if (r.huella_nueva && !local) {
      const ok = await modal([orbe("llave", "naranja"), "Equipo nuevo"], el("div", {}, el("p", {}, `Es la primera vez que este programa se conecta a ${datos.host}. Esta es su huella digital:`),
        el("div", { class: "mono" }, r.huella_nueva), el("p", { class: "muted peq" }, "Si es la PC de tu servidor, puedes confiar.")),
        [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Confiar", valor: true }]);
      if (!ok) throw new Error("Conexión cancelada.");
      r = await api("/api/login", { ...datos, huella: r.huella_nueva });
    }
    if (r.error || r.ok === false) throw new Error(r.error || "No se pudo entrar.");
    $("#lPw").value = "";
    localStorage.setItem("modoLogin", modoLogin);
    if (r.sincronizados && r.sincronizados.length) aviso("PC del servidor actualizada: " + r.sincronizados.join(", "));
    let s = null; try { s = await api("/api/sesion"); } catch { /* se usan los datos del formulario */ }
    mostrarApp(infoDeSesion(s, local ? { modo: "local", host: "", usuario: (s && (s.usuario_local || s.usuario)) || infoLogin.usuario_local }
      : { modo: "remoto", host: datos.host, usuario: datos.usuario }));
  } catch (e) { $("#lError").textContent = e.message; }
  finally { $("#lBtn").disabled = false; $("#lBtn").textContent = "Entrar"; }
});
// el servidor corre en esta misma PC con Windows: no hay contrasena
async function entrarWindows() {
  $("#lError").textContent = "";
  try {
    await api("/api/login", { modo: "windows" });
    localStorage.setItem("modoLogin", "local"); localStorage.setItem("bienvenidaVista", "1");
    let s = null; try { s = infoLogin = await api("/api/sesion"); } catch { /* se usan los datos que ya habia */ }
    mostrarApp(infoDeSesion(s, { modo: "windows", host: "", usuario: infoLogin.usuario_local }));
  } catch (e) { mostrarBienvenida(e.message); }
}
// ------------------------------------------------------------ conectar con codigo (manejar la PC del servidor desde otra PC)
const venceTxt = s => `El código vence en ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const aFecha = v => { if (v === null || v === undefined || v === "") return null; const d = new Date(typeof v === "number" && v < 1e12 ? v * 1000 : v); return isNaN(d) ? null : d; };
const fechaTxt = v => { const d = aFecha(v); return d ? d.toLocaleDateString(IDIOMAS.local, { day: "numeric", month: "short", year: "numeric" }) : "—"; };
const haceTxt = v => { const d = aFecha(v); if (!d) return "nunca"; const s = (Date.now() - d) / 1000; return s < 90 ? "hace un momento" : "hace " + dur(s); };
// el codigo en 6 casillas grandes, para leerlo
const casillasCodigo = codigo => el("div", { class: "codigo", role: "img", "aria-label": "Código " + String(codigo).split("").join(" ") },
  String(codigo).split("").slice(0, 6).map(d => el("span", { class: "casilla", "aria-hidden": "true" }, d)));
// 6 casillas para escribir el codigo; pegar "123 456" (o "123-456") llena todas
function entradaCodigo(alCambiar) {
  const cajas = [0, 1, 2, 3, 4, 5].map(i => el("input", { type: "text", class: "casilla", inputmode: "numeric", autocomplete: "off", spellcheck: "false", "aria-label": `Número ${i + 1} de 6` }));
  const cambio = () => { if (alCambiar) alCambiar(); };
  const llenar = (desde, texto) => {
    const d = String(texto).replace(/\D/g, "").slice(0, 6);
    if (!d) return cambio();
    if (d.length === 6) desde = 0;
    let i = desde;
    for (const c of d) { if (i > 5) break; cajas[i++].value = c; }
    cajas[Math.min(i, 5)].focus();
    cambio();
  };
  cajas.forEach((c, i) => {
    c.addEventListener("keydown", e => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (/^\d$/.test(e.key)) { e.preventDefault(); c.value = e.key; if (i < 5) cajas[i + 1].focus(); cambio(); }
      else if (e.key === "Backspace") { e.preventDefault(); if (c.value) c.value = ""; else if (i > 0) { cajas[i - 1].value = ""; cajas[i - 1].focus(); } cambio(); }
      else if (e.key === "ArrowLeft" && i > 0) { e.preventDefault(); cajas[i - 1].focus(); }
      else if (e.key === "ArrowRight" && i < 5) { e.preventDefault(); cajas[i + 1].focus(); }
      else if (e.key.length === 1) e.preventDefault();     // letras y espacios no entran
    });
    c.addEventListener("input", () => { const v = c.value; c.value = ""; llenar(i, v); });     // autocompletar, teclados del celular
    c.addEventListener("paste", e => { e.preventDefault(); llenar(i, (e.clipboardData || window.clipboardData).getData("text")); });
    c.addEventListener("focus", () => c.select());
  });
  return {
    caja: el("div", { class: "codigo", role: "group", "aria-label": "Código de 6 números" }, cajas),
    valor: () => cajas.map(c => c.value).join(""),
    enfocar: () => (cajas.find(c => !c.value) || cajas[5]).focus()
  };
}
// sigue un codigo abierto: cuenta atras cada segundo y pregunta al agente cada 2 s si ya se conecto otra PC
function vigilarCodigo(segundos, { cuenta, vivo, alConectar, alVencer }) {
  let fin = Date.now() + segundos * 1000, ultima = 0, esperando = false, terminado = false;
  const parar = () => { terminado = true; clearInterval(t); };
  const preguntar = () => {
    esperando = true; ultima = Date.now();
    api("/api/agente/codigo_estado").then(r => {
      if (terminado || !vivo()) return;
      if (r.codigo) { if (r.expira_s) fin = Date.now() + r.expira_s * 1000; }
      else if (r.conectada) { parar(); alConectar(r.conectada); }     // el agente borra "conectada" al crear un codigo nuevo
      else if (!r.codigo) { parar(); alVencer(); }
    }).catch(() => { /* se vuelve a preguntar */ }).finally(() => { esperando = false; });
  };
  const tic = () => {
    if (terminado) return;
    if (!vivo()) return parar();
    const resta = Math.max(0, Math.round((fin - Date.now()) / 1000));
    cuenta.textContent = venceTxt(resta);
    if (resta <= 0) { parar(); return alVencer(); }
    if (!esperando && Date.now() - ultima >= 2000) preguntar();
  };
  const t = setInterval(tic, 1000); tic();
  return parar;
}
// pantalla propia (como la bienvenida) para el codigo, escribirlo y los problemas al conectar
const Conectar = {
  turno: 0,
  mostrar(...hijos) {
    $("#app").classList.add("oculto"); $("#pantallaLogin").classList.add("oculto"); $("#pantallaBienvenida").classList.add("oculto");
    $("#pantallaConectar").classList.remove("oculto");
    const caja = $("#cajaConectar");
    vaciar(caja, ...hijos);
    animarEntrada(caja, "entra-der");
    const campo = caja.querySelector("input"); if (campo) campo.focus(); else enfocarTitulo(caja);
    return ++this.turno;
  },
  vigente(t) { return t === this.turno && !$("#pantallaConectar").classList.contains("oculto"); },
  parar() { this.turno++; $("#pantallaConectar").classList.add("oculto"); }
};
const cabConectar = (titulo, linea, icono, color, paso) => el("div", { class: "login-cab" },
  icono ? orbe(icono, color, true) : el("img", { src: "/icono.png", alt: "", width: 40, height: 40 }),
  paso ? el("p", { class: "num-paso" }, paso) : null, el("h1", { tabindex: "-1" }, titulo), linea ? el("p", { class: "muted" }, linea) : null);
// ayuda corta detras de un "?"
const ayudaQ = (titulo, ...textos) => el("details", { class: "bv-necesito" },
  el("summary", {}, el("span", { class: "ayuda-q", "aria-hidden": "true" }, "?"), titulo), ...textos.map(t => el("p", {}, t)));
const esperaConectar = texto => el("p", { class: "muted centro conectar-espera", role: "status" }, el("span", { class: "girando", "aria-hidden": "true" }), texto);
const pieConectar = (...hijos) => el("div", { class: "pie-login" }, ...hijos);
const pieVolver = (volver, ...extra) => pieConectar(boton("Volver", "volver", "gris mini volver", volver), ...extra);
const volverBienvenida = () => { Conectar.parar(); mostrarBienvenida(); };
const datosError = e => e.datos && Object.keys(e.datos).length ? e.datos : { error: e.message };
function errorConectar(titulo, texto, reintentar, volver) {
  Conectar.mostrar(cabConectar(titulo), alerta("AVISO", texto),
    el("div", { class: "grupo-btn centrado" }, boton("Reintentar", "reiniciar", "", reintentar)), pieVolver(volver));
}

// lo que se hace en la otra PC para escribir el codigo de esta
const PASO_OTRA_PC = "En la otra PC abre BlockHost, toca En otra PC y luego Sí.";
// Linux: una parte de BlockHost en esta PC es de una version vieja; se actualiza con la contrasena (ventana sobre la app)
let ayudanteViejoVisto = false;
async function pantallaAyudanteViejo(error) {
  const pw = el("input", { type: "password", id: "avPw", autocomplete: "off" });
  pw.addEventListener("keydown", e => { if (e.key === "Enter") $("#modal").cerrar(pw.value); });
  const r = await modal("Hay que actualizar una parte de BlockHost en esta PC",
    el("div", {}, el("p", { class: "muted" }, "Se pide la contraseña de Linux una sola vez."),
      el("div", { class: "campo" }, el("label", { for: "avPw" }, "Contraseña de Linux"), pw),
      el("div", { class: "error", role: "alert" }, error || "")),
    [{ texto: "Ahora no", clase: "gris", valor: null }, { texto: "Actualizar", valor: () => pw.value }]);
  if (!r) return;
  aviso("Actualizando...");
  let res; try { res = await api("/api/agente/activar", { pw: r, solo_ayudante: true }); } catch (x) { res = datosError(x); }
  if (res.ok) { infoLogin.ayudante_viejo = false; return aviso("Listo, BlockHost quedó actualizado en esta PC"); }
  pantallaAyudanteViejo(res.error || "No se pudo actualizar.");
}
// --- en la otra PC: escribir el codigo que muestra la PC del servidor
// donde sale el codigo en la otra PC: a la vista, no detras de un desplegable
const AYUDA_CODIGO = () => el("div", { class: "bv-donde" },
  el("p", {}, el("b", {}, "En esa PC: "), "abre BlockHost › Ajustes › Otras PCs › Agregar otra PC."),
  el("p", {}, el("b", {}, "En Linux sin pantalla: "), "el código sale en la terminal."));
function pantallaControlar(volver) {
  volver = volver || volverBienvenida;
  const err = el("div", { class: "error", role: "alert" });
  const elegir = el("div", { class: "bv-filas oculto" });
  const btn = el("button", { class: "btn grande", type: "submit" }, "Conectar");
  // si cambia el codigo, se borra el error y vuelve el boton Conectar
  const entrada = entradaCodigo(() => { err.textContent = ""; elegir.classList.add("oculto"); btn.classList.remove("oculto"); });
  const ip = el("input", { type: "text", id: "cIp", spellcheck: "false", placeholder: "ej. 192.168.1.50" });
  const campoIp = el("div", { class: "campo oculto" }, el("label", { for: "cIp" }, "IP de la PC del servidor"), ip);
  // plan B solo despues de un error: escribir la IP de la PC del servidor
  const lineaIp = el("p", { class: "muted peq centro oculto" }, el("button", { type: "button", class: "enlace-btn",
    onclick: () => { err.textContent = ""; campoIp.classList.remove("oculto"); lineaIp.remove(); ip.focus(); } }, "¿No funciona? Escribe su IP"));
  const form = el("form", { class: "columna", autocomplete: "off" }, entrada.caja, campoIp, elegir, btn, err, lineaIp,
    AYUDA_CODIGO(), pieVolver(volver));
  const t = Conectar.mostrar(cabConectar("Escribe el código", "Son 6 números."), form);
  const emparejar = async id => {
    const codigo = entrada.valor();
    if (codigo.length !== 6) { err.textContent = "El código tiene 6 números."; return entrada.enfocar(); }
    const datos = { codigo };
    if (id) datos.id = id;
    if (!campoIp.classList.contains("oculto") && ip.value.trim()) datos.ip = ip.value.trim();
    err.textContent = ""; btn.disabled = true; btn.classList.add("ocupado"); btn.setAttribute("aria-busy", "true");
    let r;
    try { r = await api("/api/agente/emparejar", datos); } catch (e) { r = datosError(e); }
    finally { btn.disabled = false; btn.classList.remove("ocupado"); btn.removeAttribute("aria-busy"); }
    if (!Conectar.vigente(t)) return;
    if (r.elegir && r.elegir.length) {     // varias PCs tienen un codigo abierto: tocar la que muestra este codigo
      vaciar(elegir, el("p", { class: "centro" }, "¿Cuál es la PC del servidor?"), r.elegir.map(x => el("div", { class: "bv-fila" },
        el("button", { type: "button", class: "bv-entrar", onclick: () => emparejar(x.id) },
          el("span", { class: "bv-ico" }, ico("servidor")), el("span", { class: "bv-txt" }, el("b", {}, x.nombre)),
          el("span", { class: "bv-entrar-etq", "aria-hidden": "true" }, "Elegir", ico("flecha"))))));
      elegir.classList.remove("oculto"); btn.classList.add("oculto");
      return;
    }
    if (r.error || !r.ok) {
      err.textContent = r.error === "El código son 6 números" ? "El código tiene 6 números." : (r.error || "No se pudo conectar.");
      elegir.classList.add("oculto"); btn.classList.remove("oculto"); lineaIp.classList.remove("oculto"); return;
    }
    entrarAgente(r.id, r.nombre, volver);
  };
  form.addEventListener("submit", e => { e.preventDefault(); emparejar(); });
  entrada.enfocar();
}
async function loginAgente(id, nombre) {
  agenteEnCurso = { id, nombre };
  try { return await api("/api/login", { modo: "agente", id }); } catch (e) { return datosError(e); }
}
async function entrarAgente(id, nombre, volver, paso) {
  volver = volver || volverBienvenida;
  const t = Conectar.mostrar(cabConectar(nombre || "PC del servidor", null, null, null, paso), esperaConectar("Conectando..."));
  const r = await loginAgente(id, nombre);
  if (Conectar.vigente(t)) resultadoAgente(r, id, nombre, volver);
}
// al abrir: se entra sola a la ultima PC; si no contesta, se elige desde el inicio ("Tus servidores")
async function entrarUltimoAgente(id, nombre) {
  const volver = volverBienvenida;
  const t = Conectar.mostrar(cabConectar(nombre || "PC del servidor"), esperaConectar("Conectando..."));
  const r = await loginAgente(id, nombre);
  if (!Conectar.vigente(t)) return;
  if (r.error && !r.huella && !r.dormida && r.error !== "sin_acceso") return mostrarBienvenida(`No pude conectar con ${nombre || "la PC del servidor"}.`);
  resultadoAgente(r, id, nombre, volver);
}
async function resultadoAgente(r, id, nombre, volver) {
  if (r.error === "sin_acceso") return;     // ya se volvio al inicio
  if (r.huella) return pantallaPeligro(id, nombre, r.error, volver);
  if (r.dormida) return pantallaDormida(id, nombre, r.puede_prender, volver);
  if (r.error) return errorConectar(nombre || "PC del servidor", r.error, () => entrarAgente(id, nombre, volver), volver);
  localStorage.setItem("bienvenidaVista", "1");
  let s = null; try { s = infoLogin = await api("/api/sesion"); } catch { /* se usa lo que ya se sabe */ }
  mostrarApp(infoDeSesion(s, { modo: "agente", agente: { id, nombre } }));
}
// la PC del servidor no contesta: Prender (si se puede), Reintentar, y se reintenta solo cada 15 s
function pantallaDormida(id, nombre, puedePrender, volver) {
  const estado = el("p", { class: "muted peq centro", "aria-live": "polite" });
  const t = Conectar.mostrar(cabConectar(nombre || "PC del servidor", "Está apagada o en otra red", "luna", "morado"),
    el("p", { class: "muted peq centro" }, "Revisa que esté prendida y en la misma red."),
    el("div", { class: "grupo-btn centrado" },
      puedePrender ? boton("Prender", "energia", "", async () => {
        try { const r = await api("/api/agente/prender", { id }); estado.textContent = r.error || r.mensaje || "Le mandé la señal para prender. Puede tardar 1 o 2 minutos."; }
        catch (e) { estado.textContent = e.message; }
      }) : null,
      boton("Reintentar", "reiniciar", puedePrender ? "gris" : "", () => entrarAgente(id, nombre, volver))),
    estado, pieVolver(volver));
  const otraVez = async () => {
    if (!Conectar.vigente(t)) return;
    const r = await loginAgente(id, nombre);
    if (!Conectar.vigente(t)) return;
    if (r.dormida) return setTimeout(otraVez, 15000);
    resultadoAgente(r, id, nombre, volver);
  };
  setTimeout(otraVez, 15000);
}
// la huella cambio: otra maquina contesta en lugar de la PC del servidor. No hay boton para seguir.
function pantallaPeligro(id, nombre, texto, volver) {
  Conectar.mostrar(cabConectar("No te conectes", null, "alerta", "rojo"),
    alerta("CRITICO", texto || "PELIGRO: esta no parece tu PC del servidor",
      `Otra computadora contestó en lugar de ${nombre || "tu PC del servidor"}. Puede ser alguien intentando espiar. Si reinstalaste esa PC, olvídala y conéctala de nuevo con un código.`),
    pieVolver(volver, el("span", { class: "espacio" }),
      boton("Olvidar esta PC", "basura", "rojo mini", async () => { if (await olvidarPC(id, nombre)) volver(); })));
}
// --- Ajustes -> Otras PCs (solo conectado por SSH): deja esa PC Linux lista para entrar con codigo
async function permitirConCodigo() {
  if (!await confirmar("Permitir conectar con código", "Se va a dejar lista esta PC para entrar sin contraseña, solo desde tus PCs. Puede tardar un minuto.")) return;
  aviso("Preparando esa PC...");
  let r;
  try { r = await api("/api/agente/activar_remoto", {}); } catch (e) { r = datosError(e); }
  if (!r.ok) return aviso(r.error || "No se pudo preparar esa PC.", "mal");
  const c = String(r.codigo);
  const entrar = await modal([orbe("check", "verde"), "Listo"], el("div", { class: "columna" },
    el("p", {}, "Listo. Esta PC ya entra sin contraseña."),
    el("p", {}, "Código para otras PCs: ", el("b", {}, c.slice(0, 3) + " " + c.slice(3)))),
    [{ texto: "Cerrar", clase: "gris", valor: false }].concat(r.emparejada && r.id ? [{ texto: "Entrar con código ahora", valor: true }] : []));
  if (entrar) entrarAgente(r.id, r.nombre);
}
// --- Ajustes -> Otras PCs -> "Agregar otra PC": el agente da un codigo nuevo (mismo diseno de 6 casillas)
const estaPCDaCodigos = () => !!(infoLogin.agente_local && infoLogin.agente_local.activo);
const puedeDarCodigos = () => !!(infoLogin.puede_windows || infoLogin.puede_local) && ["windows", "linux"].includes(infoLogin.sistema);
// la primera vez, esta PC se prepara para dar codigos (en Linux pide la contrasena una sola vez)
async function prepararEstaPC() {
  let r, pw = null;
  for (;;) {
    try { r = await api("/api/agente/activar", pw ? { pw } : {}); } catch (e) { r = datosError(e); }
    if (!r.pide_pw && !(r.error && pw)) break;
    pw = await pedirPwLinux(pw ? textoActivar(r.error) : "");
    if (pw === null) return null;
  }
  if (r.ok && r.codigo) { infoLogin = { ...infoLogin, agente_local: { activo: true } }; document.body.classList.add("con-otras-pcs"); }
  return r.error ? { ...r, error: textoActivar(r.error) } : r;
}
// errores del backend al preparar esta PC -> texto corto para la persona (sin "agente")
function textoActivar(error) {
  const e = String(error || "");
  if (/agente/i.test(e) || /activar el acceso/i.test(e)) return "Esta PC no pudo prepararse. Prueba otra vez en un momento.";
  if (/Windows no dej/i.test(e)) return "Windows no dejó abrir la conexión. Acepta el permiso y prueba otra vez.";
  return e;
}
async function pedirPwLinux(error) {
  const pw = el("input", { type: "password", autocomplete: "off" });
  pw.addEventListener("keydown", e => { if (e.key === "Enter" && pw.value) $("#modal").cerrar(pw.value); });
  return modal("Contraseña de Linux", el("div", {}, el("div", { class: "campo" }, el("label", {}, "Contraseña de Linux"), pw),
    el("p", { class: "muted peq" }, "Se pide una sola vez, para dejar esta PC lista."), error ? el("div", { class: "error", role: "alert" }, error) : null),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Seguir", valor: () => pw.value || null }]);
}
async function agregarOtraPC(alTerminar) {
  let r;
  try { r = sesionInfo.agente || estaPCDaCodigos() ? await api("/api/agente/codigo", {}) : await prepararEstaPC(); }
  catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); return; }
  if (!r) return;
  if (!r.codigo) return aviso(r.error || "No se pudo crear el código.", "mal");
  const cuerpo = el("div", { class: "columna" });
  let parar = null;
  const pintar = r => {
    const cuenta = el("p", { class: "cuenta" }), codigo = casillasCodigo(r.codigo), pie = el("div", { class: "grupo-btn centrado" });
    vaciar(cuerpo, codigo, el("p", { class: "centro" }, PASO_OTRA_PC), cuenta, pie);
    parar = vigilarCodigo(r.expira_s || 300, { cuenta, vivo: () => cuerpo.isConnected && !$("#cubiertaModal").classList.contains("oculto"),
      alConectar: nombre => { vaciar(cuerpo, alerta("OK", `Listo, ${nombre} ya puede manejar este servidor.`)); alTerminar(); },
      alVencer: () => {
        codigo.classList.add("vencido"); cuenta.textContent = "El código venció.";
        vaciar(pie, boton("Nuevo código", "reiniciar", "mini", async () => {
          try { const n = await api("/api/agente/codigo", {}); if (n.codigo) pintar(n); else aviso(n.error || "No se pudo crear el código.", "mal"); }
          catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
        }));
      } });
  };
  const abierto = modal([orbe("pcs"), "Agregar otra PC"], cuerpo, [{ texto: "Cerrar", clase: "gris", valor: null }]);
  pintar(r);     // despues de abrir: la vigilancia se para sola cuando la ventana ya no esta
  await abierto;
  if (parar) parar();
  alTerminar();
}

// ------------------------------------------------------------ inicio: "¿Donde esta tu servidor de Minecraft?"
// Pasos de #pantallaBienvenida: "lista" (tus servidores, si hay), "pregunta" (dos tarjetas), "otra" (¿esa PC ya tiene BlockHost?)
// e "instalar" (como instalarlo alla). Al abrir sin guardados sale la pregunta; con guardados, la lista.
var bvPasoActual = "pregunta";     // var: se puede leer aunque algo llame antes de esta linea
// el foco va al titulo (sin anillo): ningun boton sale "elegido" al abrir, y Tab empieza desde arriba
const enfocarTitulo = caja => { const h = caja && [...caja.querySelectorAll("h1")].find(x => x.getClientRects().length); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); } };
function mostrarBienvenida(msg, accion) {
  if (typeof msg !== "string") msg = "";     // tambien se usa como manejador de clic (llega el evento)
  sesionActiva = false; clearTimeout(reloj); Conectar.parar();
  $("#app").classList.add("oculto"); $("#pantallaLogin").classList.add("oculto");
  $("#pantallaBienvenida").classList.remove("oculto");
  bvAviso(msg, accion);
  bvPaso(serversGuardados(infoLogin).length ? "lista" : "pregunta");
  refrescarGuardados();
}
// aviso corto arriba de la lista; accion = { texto, alClic, id, nivel } (todo opcional)
function bvAviso(msg, accion) {
  accion = accion || {};
  const nivel = accion.nivel || "AVISO";
  // el boton del aviso (ej. Olvidar) no se repite si esa PC ya tiene su papelera en la lista
  const repetido = accion.id && (infoLogin.agentes || []).some(a => a.id === accion.id);
  const btn = accion.texto && !repetido ? boton(accion.texto, "basura", "mini gris", accion.alClic) : null;
  vaciar($("#bvAviso"), msg ? alerta(nivel, msg, null, btn) : null);
  $("#bvAviso").dataset.id = accion.id || "";
}
function refrescarGuardados() {     // la lista puede haber cambiado (PC nueva, olvidada)
  return api("/api/sesion").then(s => {
    infoLogin = s;
    if ($("#pantallaBienvenida").classList.contains("oculto")) return;
    const hay = serversGuardados(s).length;
    if (bvPasoActual === "lista" && !hay) bvPaso("pregunta");
    else if (bvPasoActual === "lista") pintarGuardados();
    else $("#bvPiePregunta").classList.toggle("oculto", !hay);
  }).catch(() => {});
}
// Olvidar desde el inicio (papelera o aviso "Ya no tienes acceso"): se quita de la lista y el aviso
async function olvidarDelInicio(id, nombre) {
  if (!await olvidarPC(id, nombre)) return;
  vaciar($("#bvAviso"));
  infoLogin = { ...infoLogin, agentes: (infoLogin.agentes || []).filter(a => a.id !== id) };
  if (serversGuardados(infoLogin).length) pintarGuardados(); else bvPaso("pregunta");
  refrescarGuardados();
}
// los servidores que ya usaste: esta PC, las PCs con codigo y la PC por IP
function serversGuardados(s) {
  const l = [];
  if ((s.puede_windows || s.puede_local) && (["windows", "local"].includes(s.ultimo_modo) || (s.agente_local && s.agente_local.activo)))
    l.push({ ico: "monitor", t: "Esta PC", d: "En esta PC", entrar: () => bvCrearAqui() });
  for (const a of s.agentes || []) if (a.id !== "local")
    l.push({ ico: "servidor", t: a.nombre || "PC del servidor", d: "Con código", entrar: () => entrarAgente(a.id, a.nombre), olvidar: () => olvidarDelInicio(a.id, a.nombre) });
  if (s.host) l.push({ ico: "red", t: s.host, d: "Con IP" + (s.usuario ? " · " + s.usuario : ""), entrar: () => entrarPorIP(s) });
  return l;
}
// cada fila: un boton grande (toda la fila entra) y, despues, la papelera
function pintarGuardados() {
  vaciar($("#bvFilas"), serversGuardados(infoLogin).map(x => el("div", { class: "bv-fila" },
    el("button", { type: "button", class: "bv-entrar", "aria-label": "Entrar a " + x.t, onclick: x.entrar },
      el("span", { class: "bv-ico" }, ico(x.ico)), el("span", { class: "bv-txt" }, el("b", {}, x.t), el("span", {}, x.d)),
      el("span", { class: "bv-entrar-etq", "aria-hidden": "true" }, "Entrar", ico("flecha"))),
    x.olvidar ? botonIco("basura", "gris bv-olvidar", "Olvidar " + x.t, x.olvidar) : null)));
}
function bvPaso(n) {
  bvPasoActual = n;
  document.querySelectorAll("#pantallaBienvenida .bv-paso").forEach(p => p.classList.toggle("oculto", p.dataset.paso !== n));
  const puede = !!(infoLogin.puede_local || infoLogin.puede_windows), sis = { mac: "Mac" }[infoLogin.sistema];
  $("#bvEstaPC").disabled = !puede;
  $("#bvEstaPCTxt").textContent = puede ? "Créalo o ábrelo aquí" : `Aún no funciona en ${sis || "esta PC"}`;
  $("#bvPiePregunta").classList.toggle("oculto", !serversGuardados(infoLogin).length);
  if (n === "lista") pintarGuardados();
  const caja = $(`#pantallaBienvenida .bv-paso[data-paso="${n}"]`);
  animarEntrada(caja, "entra-modal");
  enfocarTitulo(caja);
}
// pantalla de entrar: modo "local" (esta PC con Linux) o "remoto" (IP y contrasena)
function bvIrALogin(modo, msg, paso) {
  localStorage.setItem("bienvenidaVista", "1");
  delete $("#loginMsg").dataset.aviso;
  elegirModoLogin(modo); localStorage.setItem("modoLogin", modoLogin);
  mostrarLogin();
  if (msg) $("#loginMsg").textContent = msg;
  $("#loginPaso").textContent = paso || ""; $("#loginPaso").classList.toggle("oculto", !paso);
  if (modo === "remoto" && !$("#lHost").value) $("#lHost").focus(); else $("#lPw").focus();
}
function entrarPorIP(s) {
  $("#lHost").value = s.host || ""; $("#lUser").value = s.usuario || "";
  bvIrALogin("remoto", `Escribe la contraseña de ${s.host}.`);
}
// volver a un paso del inicio (desde el codigo o el login)
const volverAPaso = n => () => { mostrarBienvenida(); bvPaso(n); };
document.querySelectorAll("#pantallaBienvenida [data-ico]").forEach(b => b.prepend(el("span", { class: "bv-ico" }, ico(b.dataset.ico))));
document.querySelectorAll("#pantallaBienvenida [data-ico-btn]").forEach(b => b.prepend(ico(b.dataset.icoBtn)));
// usar el servidor de esta PC: en Windows se entra directo (sin servidor abre "Crear servidor"); en Linux se pide la contrasena
const bvCrearAqui = paso => infoLogin.puede_windows ? entrarWindows() : bvIrALogin("local", null, typeof paso === "string" ? paso : "");
let loginVuelveA = null;     // a que paso del inicio vuelve el Volver del login
$("#bvEstaPC").addEventListener("click", () => { loginVuelveA = "pregunta"; bvCrearAqui(); });
$("#bvOtraPC").addEventListener("click", () => bvPaso("otra"));
$("#bvSi").addEventListener("click", () => pantallaControlar(volverAPaso("otra")));
$("#bvNo").addEventListener("click", () => bvPaso("instalar"));
$("#bvInstalado").addEventListener("click", () => pantallaControlar(volverAPaso("instalar")));
$("#bvIP").addEventListener("click", () => { loginVuelveA = "otra"; $("#lHost").value = ""; $("#lUser").value = ""; bvIrALogin("remoto"); });
$("#bvAgregar").addEventListener("click", () => { vaciar($("#bvAviso")); bvPaso("pregunta"); });
$("#bvDescargas").addEventListener("click", () => api("/api/abrir_descargas", {}).then(() => aviso("Abriendo la página de descargas...")).catch(e => aviso(e.message, "mal")));
const copiarDe = (sel, listo) => navigator.clipboard.writeText($(sel).textContent.trim())
  .then(() => aviso(listo)).catch(() => aviso("No se pudo copiar. Selecciónalo y cópialo a mano.", "mal"));
$("#bvCopiar").addEventListener("click", () => copiarDe("#bvComando", "Comando copiado"));
$("#bvCopiarDir").addEventListener("click", () => copiarDe("#bvDireccion", "Dirección copiada"));
document.querySelectorAll("#pantallaBienvenida [data-volver]").forEach(b => b.addEventListener("click", () => bvPaso(b.dataset.volver)));
// Volver del login: al paso del inicio desde donde se llego (si no se sabe, al inicio de siempre)
$("#btnBienvenida").addEventListener("click", () => { const destino = loginVuelveA; loginVuelveA = null; mostrarBienvenida(); if (destino) bvPaso(destino); });
document.querySelectorAll("#pantallaBienvenida .volver, #btnBienvenida").forEach(b => vaciar(b, ico("volver"), "Volver"));
// Esc = Volver en las pantallas de la entrada (si no hay una ventana abierta)
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || !$("#cubiertaModal").classList.contains("oculto")) return;
  const p = [...document.querySelectorAll(".pantalla-login")].find(x => !x.classList.contains("oculto"));
  const v = p && [...p.querySelectorAll(".volver")].find(x => x.getClientRects().length);
  if (v) { e.preventDefault(); v.click(); }
});

vaciar($("#btnPrender"), ico("energia"), "Prender PC");
$("#btnPrender").addEventListener("click", prenderPC);
document.querySelectorAll("#menu button[data-pag]").forEach(b => {
  b.prepend(ico(b.dataset.ico));
  b.addEventListener("click", () => irA(b.dataset.pag));
});
["mousemove", "keydown", "click", "wheel"].forEach(t => document.addEventListener(t, () => { ultimaActividad = Date.now(); }, { passive: true }));
setInterval(() => { if (sesionActiva && actual !== "inicio") PAGINAS.inicio.cargar().catch(() => {}); }, 60000);
setInterval(() => Pendientes.cargar(), 20000);
setInterval(async () => {
  api("/api/ping").catch(() => {});
  if (sesionActiva && !sesionInfo.windows && !sesionInfo.agente && Date.now() - ultimaActividad > 20 * 60 * 1000 && !Pendientes.hayEsperaVacio()) {
    await api("/api/logout", { inactividad: true }).catch(() => {});
    sesionTerminada("Se cerró la sesión por inactividad.");
  }
}, 15000);

// arranque
(async () => {
  try {
    const s = await api("/api/sesion");
    $("#lHost").value = s.host || ""; $("#lUser").value = s.usuario || "";
    infoLogin = s;
    elegirModoLogin(localStorage.getItem("modoLogin") || (s.ultimo_modo === "windows" ? "local" : s.ultimo_modo) || (s.puede_local ? "local" : "remoto"));
    if (pagInicial) {
      const [sec, sub] = resolver(pagInicial);
      if (PAGINAS[sec] && TITULOS[sec]) { actual = sec; if (sub && PAGINAS[sec].abrir) PAGINAS[sec].abrir(sub, true); }
    }
    if (!s.conectado && s.puede_windows && s.ultimo_modo === "windows") return entrarWindows();
    if (!s.conectado && s.ultimo_agente) return entrarUltimoAgente(s.ultimo_agente.id, s.ultimo_agente.nombre);
    if (s.conectado && s.modo === "agente") mostrarApp(infoDeSesion(s, { modo: "agente", agente: { id: "" } }));
    else if (s.conectado && s.modo === "windows") mostrarApp({ modo: "windows", host: "", usuario: s.usuario_local });
    else if (s.conectado) mostrarApp(s.modo === "local" ? { modo: "local", host: "", usuario: s.usuario_local || s.usuario } : { modo: "remoto", host: s.host, usuario: s.usuario });
    else mostrarBienvenida();     // inicio: tus servidores y las formas de empezar
  } catch (e) { $("#pantallaLogin").classList.remove("oculto"); $("#loginMsg").textContent = e.message; }
})();
