/* Personalizar casi todo: el menu, la barra de arriba, la franja de abajo, el fondo, la forma y un color propio.
   Se guarda en esta PC (localStorage "gustos"), como la apariencia: cada ayudante tiene la suya. Lo que se lee de ahi o de un
   archivo se revisa clave por clave: un dato raro nunca rompe la pantalla. Lo que no se puede quitar, para que siempre se sepa
   que es BlockHost: el logo y el nombre, Inicio y Ajustes en el menu, los avisos de error y las preguntas antes de borrar. */
"use strict";

const MENU_FIJAS = ["inicio", "ajustes"];          // ni se ocultan ni se mueven
const MENU_ABAJO = ["ayuda", "ajustes"];           // siempre al final; Ayuda si se puede ocultar
// (id, donde esta, nombre)
const BARRA_PIEZAS = [["buscar", "#buscarTodo", "Buscar"], ["conexion", "#infoConexion", "Servidor abierto"], ["hora", "#infoHora", "Hora"],
  ["estado", "#estadoSrv", "Estado del servidor"], ["prender", "#accionSrv", "Prender y apagar"]];
const FRANJA_PIEZAS = [["jugadores", "jugadores", "Jugadores"], ["estado", "grafica", "Cómo va el juego"], ["procesador", "cpu", "Procesador"],
  ["memoria", "ram", "Memoria"], ["disco", "disco", "Disco"], ["respaldo", "guardar", "Último respaldo"]];
const OPCIONES_GUSTOS = {
  menuNombres: [["auto", "Automático"], ["siempre", "Siempre"], ["nunca", "Nunca"]],
  fondo: [["cielo", "El del estilo"], ["liso", "Liso"], ["degradado", "Degradado"], ["imagen", "Tu imagen"]],
  esquinas: [["redondas", "Redondas"], ["rectas", "Rectas"]],
  movimiento: [["normal", "Normal"], ["menos", "Menos"]],
  ancho: [["normal", "Normal"], ["amplio", "Amplio"]]
};
const COLOR_PROPIO = /^#[0-9a-f]{6}$/;
// la imagen ya reducida (personalizar-panel.js): solo estos formatos y solo base64, asi no puede llevar nada mas dentro del CSS
const IMAGEN_FONDO = /^data:image\/(webp|jpeg|png);base64,[A-Za-z0-9+/]+=*$/;
const IMAGEN_MAX = 3200000;           // letras de la data URL: ~2.3 MB de imagen

const menuMovibles = () => SECCIONES.filter(Boolean).map(s => s[0]).filter(i => !MENU_FIJAS.includes(i) && !MENU_ABAJO.includes(i));
const menuOcultables = () => [...menuMovibles(), "ayuda"];
const sinRepetir = l => new Set(l).size === l.length;
const listaDe = (v, validos) => Array.isArray(v) && v.length <= 40 && v.every(x => typeof x === "string" && validos.includes(x)) && sinRepetir(v);
const deOpciones = clave => v => OPCIONES_GUSTOS[clave].some(([x]) => x === v);

// clave -> [lo de fabrica, si un valor sirve, que decir si no]
const REGLAS_GUSTOS = {
  menuOrden: [[], v => listaDe(v, menuMovibles()), "El orden del menú trae secciones que no existen."],
  menuOcultas: [[], v => listaDe(v, menuOcultables()), "Inicio y Ajustes siempre están en el menú."],
  menuNombres: ["auto", deOpciones("menuNombres"), "La forma del menú no es ninguna de las que hay."],
  barraOcultas: [[], v => listaDe(v, BARRA_PIEZAS.map(p => p[0])), "La barra de arriba trae algo que no existe."],
  franjaOrden: [[], v => listaDe(v, FRANJA_PIEZAS.map(p => p[0])), "El orden de la franja de abajo trae datos que no existen."],
  franjaOcultas: [[], v => listaDe(v, FRANJA_PIEZAS.map(p => p[0])) && v.length < FRANJA_PIEZAS.length, "La franja de abajo necesita al menos un dato."],
  fondo: ["cielo", deOpciones("fondo"), "El fondo no es ninguno de los que hay."],
  esquinas: ["redondas", deOpciones("esquinas"), "Las esquinas no son ninguna de las que hay."],
  movimiento: ["normal", deOpciones("movimiento"), "El movimiento no es ninguno de los que hay."],
  ancho: ["normal", deOpciones("ancho"), "El ancho no es ninguno de los que hay."],
  color: ["", v => v === "" || typeof v === "string" && COLOR_PROPIO.test(v), "El color propio no es un color."]
};
// lo de cada parte de la pantalla, para su boton "Volver a como venía"
const PARTES_GUSTOS = { apariencia: ["color", "esquinas"], fondo: ["fondo", "movimiento", "ancho"], menu: ["menuOrden", "menuOcultas", "menuNombres"],
  franja: ["franjaOrden", "franjaOcultas"], barra: ["barraOcultas"] };

const Gustos = {
  alCambiar: [],
  // lo guardado, con lo de fabrica en lo que falte o este mal
  todos() {
    let d = {};
    try { d = JSON.parse(localStorage.getItem("gustos")) || {}; } catch { /* dañado: lo de fabrica */ }
    if (typeof d !== "object" || Array.isArray(d)) d = {};
    return Object.fromEntries(Object.entries(REGLAS_GUSTOS).map(([k, [fabrica, sirve]]) => [k, Object.hasOwn(d, k) && sirve(d[k]) ? d[k] : fabrica]));
  },
  de(clave) { return this.todos()[clave]; },
  // que esta mal en `d` (de un archivo): todo o nada, asi que se dice todo
  problemas(d) {
    if (!d || typeof d !== "object" || Array.isArray(d)) return ["Lo de la personalización no se puede leer."];
    const mal = Object.keys(d).filter(k => !Object.hasOwn(REGLAS_GUSTOS, k)).map(k => `Trae algo que BlockHost no conoce: ${k}.`);
    for (const [k, [, sirve, texto]] of Object.entries(REGLAS_GUSTOS)) if (Object.hasOwn(d, k) && !sirve(d[k])) mal.push(texto);
    return mal;
  },
  // `cambios`: { clave: valor }. Lo que queda igual que de fabrica no se guarda
  // solo lo que no es de fabrica: es lo que se guarda y lo que va al archivo
  distintos(d) { return Object.fromEntries(Object.entries(d).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(REGLAS_GUSTOS[k][0]))); },
  poner(cambios) {
    const guardar = this.distintos({ ...this.todos(), ...cambios });
    if (Object.keys(guardar).length) localStorage.setItem("gustos", JSON.stringify(guardar)); else localStorage.removeItem("gustos");
    this.aplicar();
  },
  volver(parte) { this.poner(Object.fromEntries(PARTES_GUSTOS[parte].map(k => [k, REGLAS_GUSTOS[k][0]]))); if (parte === "fondo") this.quitarImagen(); },
  esNormal(parte) { const d = this.todos(); return PARTES_GUSTOS[parte].every(k => JSON.stringify(d[k]) === JSON.stringify(REGLAS_GUSTOS[k][0])) && (parte !== "fondo" || !this.imagen()); },
  menuOrden() { const o = this.de("menuOrden"); return [...o, ...menuMovibles().filter(i => !o.includes(i))]; },
  franja() { const d = this.todos(), o = [...d.franjaOrden, ...FRANJA_PIEZAS.map(p => p[0]).filter(i => !d.franjaOrden.includes(i))]; return o.filter(i => !d.franjaOcultas.includes(i)); },
  franjaOrden() { const o = this.de("franjaOrden"); return [...o, ...FRANJA_PIEZAS.map(p => p[0]).filter(i => !o.includes(i))]; },
  imagen() { const v = localStorage.getItem("fondoImagen"); return v && v.length <= IMAGEN_MAX && IMAGEN_FONDO.test(v) ? v : ""; },
  ponerImagen(v) {
    if (!IMAGEN_FONDO.test(v) || v.length > IMAGEN_MAX) throw new Error("mala");
    localStorage.setItem("fondoImagen", v);           // sin lugar lanza QuotaExceededError: quien llama lo dice
    this.poner({ fondo: "imagen" });
  },
  quitarImagen() {
    localStorage.removeItem("fondoImagen");
    this.poner(this.de("fondo") === "imagen" ? { fondo: "cielo" } : {});
  },
  // ---------------------------------------------------------- se ve
  aplicar() {
    this.aplicarCuerpo();
    if ($("#menu [data-pag=inicio]")) this.aplicarMenu();
    this.aplicarBarra();
    if (typeof Franja !== "undefined") Franja.pintar();
    this.alCambiar.forEach(f => f());
  },
  // un data-... en <body> que solo cambia tokens de app.css; lo de fabrica no pone nada
  aplicarCuerpo() {
    const d = this.todos(), b = document.body, imagen = d.fondo === "imagen" ? this.imagen() : "";
    const datos = { fondo: imagen || d.fondo !== "imagen" ? d.fondo : "cielo", esquinas: d.esquinas, movimiento: d.movimiento, ancho: d.ancho, nombres: d.menuNombres };
    for (const [k, v] of Object.entries(datos)) if (v === REGLAS_GUSTOS[k === "nombres" ? "menuNombres" : k][0]) delete b.dataset[k]; else b.dataset[k] = v;
    if (imagen) b.style.setProperty("--fondo-imagen", `url("${imagen}")`); else b.style.removeProperty("--fondo-imagen");
    this.aplicarColor();
  },
  aplicarMenu() {
    const menu = $("#menu"), boton = id => menu.querySelector(`button[data-pag=${id}]`), ocultas = this.de("menuOcultas");
    menu.append(boton("inicio"), ...this.menuOrden().map(boton), menu.querySelector(".espacio"), ...MENU_ABAJO.map(boton));
    for (const id of menuOcultables()) boton(id).classList.toggle("por-gusto", ocultas.includes(id));
  },
  aplicarBarra() {
    const ocultos = this.de("barraOcultas");
    for (const [id, donde] of BARRA_PIEZAS) { const e = $(donde); if (e) e.classList.toggle("por-gusto", ocultos.includes(id)); }
  },
  // ---------------------------------------------------------- color propio
  // el color elegido, ajustado a este tema hasta que todo se lea (WCAG 4.5:1). `ajustado`: si hubo que cambiarlo
  ajustarColor(hex, oscuro) {
    const cs = getComputedStyle(document.body), tok = t => colorDe(cs.getPropertyValue(t));
    const sup = tok("--sup"), fondos = ["--fondo", "--sup", "--sup2", "--sup3", "--consola-fondo"].map(tok), riel = tok("--riel");
    const brillo = /rgba\(255, 255, 255, ([\d.]+)\), rgba\(255, 255, 255, 0\) (\d+)%/.exec(cs.getPropertyValue("--brillo-btn"));
    const luzArriba = brillo ? Number(brillo[1]) * Math.max(0, 1 - COLOR_LETRA_ARRIBA / (Number(brillo[2]) / 100)) : 0;
    const sobre = oscuro ? colorDe(COLOR_SOBRE_OSCURO) : [255, 255, 255], letras = [tok("--texto"), tok("--suave")];
    const variantes = c => ({ c, hover: mezclarColor(c, oscuro ? [255, 255, 255] : [0, 0, 0], oscuro ? .2 : .13), presionado: mezclarColor(c, [0, 0, 0], oscuro ? .12 : .25),
      tinte: f => mezclarColor(f, c, oscuro ? .14 : .12) });
    const lee = v => {
      const { c, hover, presionado, tinte } = v, minimo = (a, l) => l.every(b => contrasteColor(a, b) >= COLOR_MINIMO);
      return minimo(c, fondos) && [sup, tok("--sup2")].every(f => minimo(tinte(f), [c, ...letras])) && minimo(c, [mezclarColor(sup, c, .09)])
        && minimo(hover, [sup]) && [c, hover, presionado].every(x => minimo(sobre, [x, mezclarColor(x, [255, 255, 255], luzArriba)]))
        && contrasteColor(c, mezclarColor(riel, c, .26)) >= COLOR_ICONO;
    };
    const base = colorDe(hex), hacia = oscuro ? [255, 255, 255] : [0, 0, 0];
    for (let t = 0; t <= 1.0001; t += COLOR_PASO) {
      const v = variantes(mezclarColor(base, hacia, t));
      if (lee(v)) return { ...v, sobre, ajustado: t > 0 };
    }
    return { ...variantes(hacia), sobre, ajustado: true };        // blanco o negro siempre se leen
  },
  aplicarColor() {
    const hex = this.de("color"), b = document.body, tokens = ["--acento", "--acento-hover", "--acento-presionado", "--sobre-acento", "--acento-tenue", "--acento-linea"];
    for (const t of tokens) b.style.removeProperty(t);
    this.colorAjustado = false;
    if (!hex) { if (b.dataset.acento === "propio") delete b.dataset.acento; return; }
    b.dataset.acento = "propio";
    const oscuro = b.classList.contains("oscuro"), v = this.ajustarColor(hex, oscuro), sup = colorDe(getComputedStyle(b).getPropertyValue("--sup"));
    const tenue = oscuro ? `rgba(${v.c.map(Math.round).join(", ")}, .14)` : hexDe(v.tinte(sup));
    const valores = [hexDe(v.c), hexDe(v.hover), hexDe(v.presionado), hexDe(v.sobre), tenue, `rgba(${v.c.map(Math.round).join(", ")}, ${oscuro ? .4 : .34})`];
    tokens.forEach((t, i) => b.style.setProperty(t, valores[i]));
    this.colorAjustado = v.ajustado;
  }
};
const COLOR_MINIMO = 4.5, COLOR_ICONO = 3, COLOR_PASO = .02, COLOR_LETRA_ARRIBA = .35, COLOR_SOBRE_OSCURO = "#0b1016";
// "#rrggbb" o "rgb(a)(...)" -> [r, g, b]
function colorDe(t) {
  const s = String(t).trim();
  if (/^#[0-9a-f]{6}$/i.test(s)) return [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16));
  const n = (s.match(/[\d.]+/g) || []).map(Number);
  return n.length >= 3 ? n.slice(0, 3) : [0, 0, 0];
}
const hexDe = c => "#" + c.map(x => Math.round(Math.max(0, Math.min(255, x))).toString(16).padStart(2, "0")).join("");
const mezclarColor = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
function luzColor(c) {
  const [r, g, b] = c.map(x => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
  return .2126 * r + .7152 * g + .0722 * b;
}
const contrasteColor = (a, b) => { const [x, y] = [luzColor(a), luzColor(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };

// lo guardado se pone al final de mapa.js: el orden del menu necesita SECCIONES
alCambiarTema.push(() => Gustos.aplicarColor());
Apariencia.alCambiar.push(() => Gustos.aplicarColor());
// el menos movimiento de aqui vale igual que el del sistema
const menosMovimiento = () => document.body.dataset.movimiento === "menos" || matchMedia("(prefers-reduced-motion: reduce)").matches;
