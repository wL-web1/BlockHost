/* Los colores por funcion (fondo, tarjetas, texto...): de los que elige la persona salen todos los tokens de app.css, corregidos para
   que siempre se lea (WCAG: 4.5:1 el texto, 3:1 los bordes). Aqui solo se calcula; lo pone personalizar.js. */
"use strict";

const COLOR_MINIMO = 4.5, COLOR_ICONO = 3, COLOR_PASO = .02, COLOR_LETRA_ARRIBA = .35, COLOR_SOBRE_OSCURO = "#0b1016";
const BLANCO = [255, 255, 255], NEGRO = [0, 0, 0];
// (id, nombre, para que es, token de donde sale lo de fabrica)
const ROLES_COLOR = [["fondo", "Fondo", "Detrás de todo", "--fondo"], ["tarjetas", "Tarjetas", "Tarjetas, menú y barras", "--sup"], ["menu", "Menú", "Solo el menú, si lo quieres de otro color", "--riel"],
  ["consola", "Consola", "Detrás de lo que dice el servidor", "--consola-fondo"], ["borde", "Bordes", "La línea de las tarjetas", "--borde"], ["texto", "Texto", "Títulos y letra", "--texto"],
  ["suave", "Texto suave", "Explicaciones y datos chicos", "--suave"],
  ["acento", "Color principal", "Botones y lo que está elegido", "--acento"], ["ok", "Bien", "Prendido y conectado", "--ok"], ["aviso", "Cuidado", "Algo que conviene mirar", "--aviso"],
  ["peligro", "Peligro", "Apagar, borrar y fallos", "--peligro"], ["info", "Información", "Avisos que solo informan", "--info"], ["dormido", "Dormido", "Tu servidor cuando duerme", "--dormido"]];
// cuanto contraste le tiene que quedar al blanco (oscuro) o al negro (claro) sobre un fondo: deja lugar para que los demas colores se distingan
const FONDO_MINIMO = { oscuro: 9, claro: 12 };
const VELO_FOTO = .12;               // lo que deja pasar el velo de la imagen de fondo (app.css)
const TOKENS_PALETA = ["--fondo", "--consola-fondo", "--cielo-fondo", "--cielo-entrada", "--sup", "--sup2", "--sup3", "--sup-alta", "--riel", "--riel-activo", "--piedra-1", "--piedra-2", "--piedra-3", "--piedra-4", "--grieta", "--gris-tenue", "--velo", "--vidrio", "--vidrio-fuerte", "--vidrio-barra",
  "--linea-barra", "--seg-activo", "--borde", "--borde-fuerte", "--ctl-borde", "--borde-capa", "--pista", "--texto", "--suave", "--tenue", "--deshabilitado", "--acento", "--acento-hover", "--acento-presionado",
  "--sobre-acento", "--perilla-activa", "--acento-tenue", "--acento-linea", ...["ok", "aviso", "peligro", "info", "dormido"].flatMap(k => [`--${k}`, `--${k}-tenue`])];

// "#rrggbb" o "rgb(a)(...)" -> [r, g, b]
function colorDe(t) {
  const s = String(t).trim();
  if (/^#[0-9a-f]{6}$/i.test(s)) return [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16));
  const n = (s.match(/[\d.]+/g) || []).map(Number);
  return n.length >= 3 ? n.slice(0, 3) : [0, 0, 0];
}
const hexDe = c => "#" + c.map(x => Math.round(Math.max(0, Math.min(255, x))).toString(16).padStart(2, "0")).join("");
const rgbaDe = (c, a) => `rgba(${c.map(Math.round).join(", ")}, ${a})`;
const mezclarColor = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
function luzColor(c) {
  const [r, g, b] = c.map(x => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
  return .2126 * r + .7152 * g + .0722 * b;
}
const contrasteColor = (a, b) => { const [x, y] = [luzColor(a), luzColor(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
const seLee = (c, fondos, minimo = COLOR_MINIMO) => fondos.every(f => contrasteColor(c, f) >= minimo);
// `c` movido hacia `hacia` lo justo para que `sirve`. Devuelve [color, si hubo que moverlo]
function moverColor(c, hacia, sirve) {
  for (let t = 0; t < 1; t += COLOR_PASO) { const v = mezclarColor(c, hacia, t).map(Math.round); if (sirve(v)) return [v, t > 0]; }
  return [hacia, true];
}

/* `base`: { rol o token: color } de fabrica en este tema; `mios`: { rol: "#rrggbb" } elegidos. En oscuro el texto es claro y en claro es
   oscuro: un fondo que no lo deja leer se mueve hacia su lado. Devuelve { tokens, ajustados: { rol: true } } */
function paletaDe(base, mios, oscuro) {
  const polo = oscuro ? BLANCO : NEGRO, contra = oscuro ? NEGRO : BLANCO, velo = oscuro ? .14 : .12, minimoFondo = FONDO_MINIMO[oscuro ? "oscuro" : "claro"];
  const ajustados = {}, quiere = k => colorDe(mios[k] || base[k]);
  const elegir = (k, hacia, sirve) => { const [c, movido] = moverColor(quiere(k), hacia, sirve); if (movido && mios[k]) ajustados[k] = true; return c; };
  // lo que va detras
  const capas = c => mios.tarjetas ? (oscuro ? [.04, .09, .14] : [.05, .1, .03]).map(t => mezclarColor(c, polo, t).map(Math.round)) : ["--sup2", "--sup3", "--sup-alta"].map(t => colorDe(base[t]));
  const fondo = elegir("fondo", contra, c => seLee(polo, [c], minimoFondo));
  const sup = mios.tarjetas ? elegir("tarjetas", contra, c => seLee(polo, [c, ...capas(c)], minimoFondo)) : quiere("tarjetas"), [sup2, sup3, alta] = capas(sup);
  const consola = mios.consola ? elegir("consola", contra, c => seLee(polo, [c], minimoFondo)) : mezclarColor(fondo, contra, oscuro ? .25 : .4).map(Math.round);
  const elegido = c => mezclarColor(c, polo, oscuro ? .09 : .05).map(Math.round);          // la seccion abierta, dentro del menu
  const riel = mios.menu ? elegir("menu", contra, c => seLee(polo, [c, elegido(c)], minimoFondo)) : sup, rielActivo = mios.menu ? elegido(riel) : sup2;
  const foto = mezclarColor(fondo, polo, VELO_FOTO), planos = [fondo, sup, sup2, sup3, consola, riel, rielActivo];
  // colores que dicen algo: se leen sobre todo y sobre su propio tinte
  const tintes = c => [sup, sup2].map(f => mezclarColor(f, c, velo)), senal = c => seLee(c, [...planos, ...tintes(c)]);
  const [ok, aviso, peligro, info, dormido] = ["ok", "aviso", "peligro", "info", "dormido"].map(k => elegir(k, polo, senal));
  const sobre = oscuro ? colorDe(COLOR_SOBRE_OSCURO) : BLANCO;
  const encimaDe = c => mezclarColor(c, oscuro ? BLANCO : NEGRO, oscuro ? .2 : .13), apretado = c => mezclarColor(c, NEGRO, oscuro ? .12 : .25);
  const acento = elegir("acento", polo, c => senal(c) && seLee(encimaDe(c), [sup]) && seLee(sobre, [c, encimaDe(c), apretado(c)]));
  // la letra, al final: tambien va sobre los tintes
  const conTinte = [ok, aviso, peligro, info, dormido, acento].flatMap(tintes);
  const texto = elegir("texto", polo, c => seLee(c, [...planos, alta, foto, ...conTinte]));
  const apagar = (t, fondos) => { for (; t > 0; t -= COLOR_PASO) { const c = mezclarColor(texto, sup, t).map(Math.round); if (seLee(c, fondos)) return c; } return texto; };
  // la linea de las tarjetas es adorno y va tal cual; la de los botones y casillas tiene que verse
  const borde = mios.borde ? colorDe(mios.borde) : mezclarColor(sup, polo, oscuro ? .1 : .16), linea = moverColor(mios.borde ? borde : mezclarColor(sup, polo, .42), polo, c => seLee(c, [fondo, sup, sup2], COLOR_ICONO))[0];
  const fondosSuaves = [...planos, foto, ...conTinte], suave = mios.suave ? elegir("suave", polo, c => seLee(c, fondosSuaves)) : apagar(.32, fondosSuaves);
  const piedra = t => mezclarColor(sup, polo, t);
  const colores = { "--fondo": fondo, "--consola-fondo": consola, "--borde": borde, "--borde-fuerte": linea, "--ctl-borde": linea, "--borde-capa": linea, "--pista": linea,
    "--texto": texto, "--suave": suave, "--tenue": mios.suave ? suave : apagar(.38, [...planos, foto]), "--deshabilitado": mezclarColor(texto, sup, .55),
    "--acento": acento, "--acento-hover": encimaDe(acento), "--acento-presionado": apretado(acento), "--sobre-acento": sobre,
    "--ok": ok, "--aviso": aviso, "--peligro": peligro, "--info": info, "--dormido": dormido,
    ...(mios.fondo ? { "--cielo-fondo": fondo, "--cielo-entrada": fondo } : {}),
    ...(mios.tarjetas ? { "--sup": sup, "--sup2": sup2, "--sup3": sup3, "--sup-alta": alta, "--seg-activo": oscuro ? alta : sup,
      "--piedra-1": piedra(oscuro ? .21 : .3), "--piedra-2": piedra(oscuro ? .15 : .42), "--piedra-3": piedra(oscuro ? .31 : .18), "--piedra-4": piedra(oscuro ? .08 : .54), "--grieta": mezclarColor(sup, NEGRO, oscuro ? .3 : .9) } : {}),
    ...(mios.tarjetas || mios.menu ? { "--riel": riel, "--riel-activo": rielActivo, "--vidrio": riel, "--vidrio-fuerte": riel, "--vidrio-barra": riel, "--linea-barra": borde } : {}),
    ...(oscuro ? { "--perilla-activa": sobre } : {}) };
  const tokens = Object.fromEntries(Object.entries(colores).map(([k, c]) => [k, hexDe(c)]));
  for (const [k, c] of Object.entries({ acento, ok, aviso, peligro, info, dormido })) tokens[`--${k}-tenue`] = rgbaDe(c, velo);
  tokens["--gris-tenue"] = rgbaDe(polo, .07);
  if (mios.fondo) tokens["--velo"] = rgbaDe(mezclarColor(fondo, NEGRO, .7), oscuro ? .62 : .45);
  tokens["--acento-linea"] = rgbaDe(acento, oscuro ? .4 : .34);
  return { tokens, ajustados };
}
