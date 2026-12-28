/* Personalizar casi todo: el menu, la barra de arriba, la franja de abajo, el fondo, la forma y un color propio.
   Se guarda en esta PC (localStorage "gustos"), como la apariencia: cada ayudante tiene la suya. Lo que se lee de ahi o de un
   archivo se revisa clave por clave: un dato raro nunca rompe la pantalla. Lo que no se puede quitar, para que siempre se sepa
   que es BlockDeck: el logo y el nombre, Inicio y Ajustes en el menu, los avisos de error y las preguntas antes de borrar. */
"use strict";

const MENU_FIJAS = ["inicio", "ajustes"];          // ni se ocultan ni se mueven
const MENU_ABAJO = ["ayuda", "ajustes"];           // siempre al final; Ayuda si se puede ocultar
// el movimiento es de cada persona: no va en los temas, por eso no esta en opciones.js
const OPCIONES_GUSTOS = { ...LISTA_OPCIONES.gustos, movimiento: [["normal", "Normal"], ["menos", "Menos"]] };
const DESLIZADORES_FORMAS = Object.keys(LISTA_OPCIONES.deslizadores).filter(k => k !== "velo");          // el velo va con la imagen de fondo
const PARTES_INICIO = LISTA_OPCIONES.partes.map(p => p[0]);
const COLOR_PROPIO = /^#[0-9a-f]{6}$/;
// la imagen ya reducida (personalizar-panel.js): solo estos formatos y solo base64, asi no puede llevar nada mas dentro del CSS
const IMAGEN_FONDO = /^data:image\/(webp|jpeg|png);base64,[A-Za-z0-9+/]+=*$/;
const IMAGEN_MAX = 3200000;           // letras de la data URL: ~2.3 MB de imagen

const menuMovibles = () => SECCIONES.filter(Boolean).map(s => s[0]).filter(i => !MENU_FIJAS.includes(i) && !MENU_ABAJO.includes(i));
const menuOcultables = () => [...menuMovibles(), "ayuda"];
const sinRepetir = l => new Set(l).size === l.length;
const listaDe = (v, validos) => Array.isArray(v) && v.length <= 40 && v.every(x => typeof x === "string" && validos.includes(x)) && sinRepetir(v);
const esObjeto = v => !!v && typeof v === "object" && !Array.isArray(v);
// { tema: { rol: "#rrggbb" } }, solo temas y roles que existen
const sonColores = v => esObjeto(v) && Object.entries(v).every(([tema, c]) => ["oscuro", "claro"].includes(tema) && esObjeto(c)
  && Object.entries(c).every(([rol, x]) => ROLES_COLOR.some(r => r[0] === rol) && typeof x === "string" && COLOR_PROPIO.test(x)));
const enRango = clave => v => v === "" || Number.isInteger(v) && v >= LISTA_OPCIONES.deslizadores[clave][1] && v <= LISTA_OPCIONES.deslizadores[clave][2];
const deOpciones = clave => v => OPCIONES_GUSTOS[clave].some(([x]) => x === v);

// clave -> [lo de fabrica, si un valor sirve, que decir si no]
const MAL_GUSTOS = { menuNombres: "La forma del menú no es ninguna de las que hay.", menuLugar: "El lugar del menú no es ninguno de los que hay.", fondo: "El fondo no es ninguno de los que hay.",
  esquinas: "Las esquinas no son ninguna de las que hay.", movimiento: "El movimiento no es ninguno de los que hay.", ancho: "El ancho no es ninguno de los que hay.",
  botonForma: "La forma de los botones no es ninguna de las que hay.", botonEsquinas: "Las esquinas de los botones no son ninguna de las que hay.", tarjeta: "El estilo de las tarjetas no es ninguno de los que hay.",
  iconos: "Los iconos no son ninguno de los que hay.", tipo: "La letra no es ninguna de las que hay." };
const REGLAS_GUSTOS = {
  menuOrden: [[], v => listaDe(v, menuMovibles()), "El orden del menú trae secciones que no existen."],
  menuOcultas: [[], v => listaDe(v, menuOcultables()), "Inicio y Ajustes siempre están en el menú."],
  partesOcultas: [[], v => listaDe(v, PARTES_INICIO), "Oculta una parte de Inicio que no existe o que siempre se ve."],
  color: ["", v => v === "" || typeof v === "string" && COLOR_PROPIO.test(v), "El color propio no es un color."],
  colores: [{}, sonColores, "Los colores traen algo que no es un color."],
  ...Object.fromEntries(Object.entries(OPCIONES_GUSTOS).map(([k, lista]) => [k, [lista[0][0], deOpciones(k), MAL_GUSTOS[k] || "Trae una opción que no es ninguna de las que hay."]])),
  ...Object.fromEntries(Object.keys(LISTA_OPCIONES.deslizadores).map(k => [k, ["", enRango(k), "Una medida de las formas se sale de lo que se puede."]]))
};
// lo que se guardaba hasta la 1.6 (hoy son piezas, piezas.js). Se sigue leyendo de los archivos de esas versiones
const BARRA_DE_ANTES = ["buscar", "conexion", "hora", "estado", "prender"], FRANJA_DE_ANTES = ["jugadores", "estado", "procesador", "memoria", "disco", "respaldo"];
const REGLAS_DE_ANTES = {
  barraOcultas: [[], v => listaDe(v, BARRA_DE_ANTES), "La barra de arriba trae algo que no existe."],
  franjaOrden: [[], v => listaDe(v, FRANJA_DE_ANTES), "El orden de la franja de abajo trae datos que no existen."],
  franjaOcultas: [[], v => listaDe(v, FRANJA_DE_ANTES) && v.length < FRANJA_DE_ANTES.length, "La franja de abajo necesita al menos un dato."]
};
// lo de cada parte de la pantalla, para su boton "Volver a como venía"
const PARTES_GUSTOS = { apariencia: ["color", "esquinas", "tipo", "tipoNumeros", "cieloColores", "modo"], colores: ["colores"], formas: ["botonForma", "botonEsquinas", "tarjeta", "iconos", "cursor", "dibujosVacios", "avatares", ...DESLIZADORES_FORMAS],
  inicio: ["encabezado", "enGrande", "dibujo", "fotoTamano", "encabezadoLugar", "comoEntrar", "medidas", "sepasLugar", "partesOcultas"], sonido: ["sonido"], fondo: ["fondo", "imagenModo", "velo", "movimiento", "ancho"], menu: ["menuLugar", "menuOrden", "menuOcultas", "menuNombres", "versionLugar"] };

// los que van tal cual en un data-... de <body>
const EN_EL_CUERPO = ["esquinas", "movimiento", "ancho", "botonForma", "botonEsquinas", "tarjeta", "iconos", "tipo", "cursor", "encabezado", "enGrande", "dibujo", "fotoTamano", "encabezadoLugar", "comoEntrar", "medidas", "sepasLugar", "versionLugar", "tipoNumeros", "imagenModo", "dibujosVacios", "avatares", "cieloColores"];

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
  problemas(d, reglas = REGLAS_GUSTOS) {
    if (!d || typeof d !== "object" || Array.isArray(d)) return ["Lo de la personalización no se puede leer."];
    const mal = Object.keys(d).filter(k => !Object.hasOwn(reglas, k)).map(k => `Trae algo que BlockDeck no conoce: ${k.slice(0, 40)}.`);
    for (const [k, [, sirve, texto]] of Object.entries(reglas)) if (Object.hasOwn(d, k) && !sirve(d[k])) mal.push(texto);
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
    this.alCambiar.forEach(f => f());
    this.recordar();
  },
  // con que colores se abre la proxima vez, antes de leer nada mas (arranque.js), y de que color nace la ventana (ventanas.py)
  recordar() {
    const cs = getComputedStyle(document.body), color = t => hexDe(colorDe(cs.getPropertyValue(t))), nuevo = JSON.stringify({ fondo: color("--fondo"), texto: color("--texto") });
    const anotar = (k, v) => { try { localStorage.setItem(k, v); } catch { /* no cabe: se abre con los de siempre */ } };
    if (nuevo !== localStorage.getItem("primerCuadro")) anotar("primerCuadro", nuevo);
    const fondo = color("--fondo");
    if (fondo === (this.colorMandado || localStorage.getItem("colorVentana"))) return;
    this.colorMandado = fondo;
    api("/api/color_ventana", { color: fondo }).then(() => anotar("colorVentana", fondo)).catch(() => { this.colorMandado = null; });          // si no se pudo, la proxima vez
  },
  // un data-... en <body> que solo cambia tokens de app.css; lo de fabrica no pone nada
  aplicarCuerpo() {
    const d = this.todos(), b = document.body, imagen = d.fondo === "imagen" ? this.imagen() : "";
    const datos = { fondo: imagen || d.fondo !== "imagen" ? d.fondo : "cielo", nombres: d.menuNombres, menu: d.menuLugar,
      ...Object.fromEntries(EN_EL_CUERPO.map(k => [k, d[k]])) };
    for (const [k, v] of Object.entries(datos)) if (v === REGLAS_GUSTOS[{ nombres: "menuNombres", menu: "menuLugar" }[k] || k][0]) delete b.dataset[k]; else b.dataset[k] = v;
    if (d.partesOcultas.length) b.dataset.sin = d.partesOcultas.join(" "); else delete b.dataset.sin;
    this.aplicarFormas(d);
    if (typeof PAGINAS !== "undefined" && PAGINAS.inicio) PAGINAS.inicio.colocar(d);
    if (imagen) b.style.setProperty("--fondo-imagen", `url("${imagen}")`); else b.style.removeProperty("--fondo-imagen");
    this.aplicarColor();
  },
  // lo de los deslizadores: cada uno cambia sus tokens, y un data-... dice cuales se movieron
  aplicarFormas(d) {
    const b = document.body, px = n => `${Math.round(n)}px`, tokens = {
      redondeo: n => ({ "--r-chico": px(n * .4), "--r-ctl": px(n * .6), "--r-item": px(n * .75), "--r-tarjeta": px(n), "--r-modal": px(n * 1.2), "--r-pildora": px(n * 1.2) }),
      borde: n => ({ "--ancho-borde": px(n) }),
      sombra: n => ({ "--sombra-propia": `0 ${px(n * .08)} ${px(n * .3)} rgba(0, 0, 0, ${(n * .005).toFixed(3)})` }),
      transparencia: n => ({ "--opaco": `${100 - n}%` }),
      aire: n => ({ "--aire": px(n) }),
      velo: n => ({ "--velo-mio": `${n}%` }) };
    for (const [k, hacer] of Object.entries(tokens)) {
      const puesto = d[k] !== "";
      for (const [t, v] of Object.entries(hacer(puesto ? d[k] : 0))) if (puesto) b.style.setProperty(t, v); else b.style.removeProperty(t);
      if (puesto) b.dataset["mi" + k] = ""; else delete b.dataset["mi" + k];
    }
  },
  aplicarMenu() {
    const menu = $("#menu"), boton = id => menu.querySelector(`button[data-pag=${id}]`), ocultas = this.de("menuOcultas");
    const version = $("#verApp"), abajo = MENU_ABAJO.map(boton);
    menu.append(boton("inicio"), ...this.menuOrden().map(boton), menu.querySelector(".espacio"), ...(this.de("versionLugar") === "ayuda" ? [version, ...abajo] : [...abajo, version]));
    for (const id of [...MENU_FIJAS, ...menuOcultables()]) boton(id).dataset.pieza = "menu/" + id;
    for (const id of menuOcultables()) boton(id).classList.toggle("por-gusto", ocultas.includes(id));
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
  // los de cada tema (`colores`) mandan sobre el color propio (`color`), y ese sobre los de siempre (`acento`)
  temaDeAhora: () => document.body.classList.contains("oscuro") ? "oscuro" : "claro",
  misColores() { return this.de("colores")[this.temaDeAhora()] || {}; },
  ponerColor(rol, hex) { const t = this.temaDeAhora(), c = this.de("colores"); this.poner({ colores: { ...c, [t]: { ...c[t], [rol]: hex } } }); },
  // al elegir un color principal de la lista, el de cada tema sobra
  sinPrincipal() {
    const c = Object.entries(this.de("colores")).map(([t, { acento: _, ...demas }]) => [t, demas]).filter(([, demas]) => Object.keys(demas).length);
    return Object.fromEntries(c);
  },
  aplicarColor() {
    const b = document.body, hex = this.de("color"), mios = this.misColores(), oscuro = b.classList.contains("oscuro"), deSiempre = Apariencia.de("acento");
    for (const t of TOKENS_PALETA) b.style.removeProperty(t);
    if (deSiempre === Apariencia.normal.acento) delete b.dataset.acento; else b.dataset.acento = deSiempre;
    this.ajustados = {}; this.colorAjustado = false;
    const cs = getComputedStyle(b), tok = t => cs.getPropertyValue(t);
    this.coloresBase = { ...Object.fromEntries(ROLES_COLOR.map(([rol, , , t]) => [rol, hexDe(colorDe(tok(t)))])), ...(hex ? { acento: hex } : {}) };
    let tokens = {};
    if (Object.keys(mios).length) {
      const p = paletaDe({ ...this.coloresBase, ...Object.fromEntries(["--sup2", "--sup3", "--sup-alta"].map(t => [t, tok(t)])) }, mios, oscuro);
      tokens = p.tokens; this.ajustados = p.ajustados;
      if (this.de("cieloColores") === "tema") { delete tokens["--cielo-fondo"]; delete tokens["--cielo-entrada"]; }          // el cielo sale de estos mismos colores (app.css)
    } else if (hex) {
      const v = this.ajustarColor(hex, oscuro), sup = colorDe(tok("--sup"));
      tokens = { "--acento": hexDe(v.c), "--acento-hover": hexDe(v.hover), "--acento-presionado": hexDe(v.presionado), "--sobre-acento": hexDe(v.sobre),
        "--acento-tenue": oscuro ? rgbaDe(v.c, .14) : hexDe(v.tinte(sup)), "--acento-linea": rgbaDe(v.c, oscuro ? .4 : .34) };
      this.colorAjustado = v.ajustado;
    } else return;
    b.dataset.acento = "propio";
    for (const [t, v] of Object.entries(tokens)) b.style.setProperty(t, v);
  }
};
// lo guardado se pone al final de mapa.js: el orden del menu necesita SECCIONES
for (const lista of [alCambiarTema, Apariencia.alCambiar]) lista.push(() => { Gustos.aplicarColor(); Gustos.recordar(); });
// el menos movimiento de aqui vale igual que el del sistema
const menosMovimiento = () => document.body.dataset.movimiento === "menos" || matchMedia("(prefers-reduced-motion: reduce)").matches;
