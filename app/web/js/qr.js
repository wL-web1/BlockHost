/* Codigo QR de un texto corto (hasta 106 letras), dibujado aqui mismo: la direccion no se manda a ninguna pagina */
"use strict";

// [datos, correccion] por version, nivel L: las cinco primeras llevan un solo bloque
const QR_TAMANOS = [[19, 7], [34, 10], [55, 15], [80, 20], [108, 26]];
const QR_FORMATO = 0b111011111000100;        // nivel L con mascara 0, ya con su correccion

function qrCorreccion(datos, cuantos) {
  const exp = [], log = [];
  for (let i = 0, x = 1; i < 255; i++) { exp[i] = x; log[x] = i; x <<= 1; if (x > 255) x ^= 0x11d; }
  const por = (a, b) => a && b ? exp[(log[a] + log[b]) % 255] : 0;
  let gen = [1];
  for (let i = 0; i < cuantos; i++) gen = [...gen, 0].map((c, k) => c ^ (k ? por(gen[k - 1], exp[i]) : 0));
  const resto = [...datos, ...Array(cuantos).fill(0)];
  for (let i = 0; i < datos.length; i++) { const f = resto[i]; if (f) gen.forEach((g, k) => { resto[i + k] ^= por(g, f); }); }
  return resto.slice(datos.length);
}

// matriz de true/false, o null si el texto no cabe
function qrMatriz(texto) {
  const letras = [...new TextEncoder().encode(texto)], v = QR_TAMANOS.findIndex(([d]) => letras.length + 2 <= d);
  if (v < 0) return null;
  const [nDatos, nCorr] = QR_TAMANOS[v], n = 21 + 4 * v;
  let bits = "0100" + [letras.length, ...letras].map(b => b.toString(2).padStart(8, "0")).join("") + "0000";
  bits = bits.padEnd(Math.ceil(bits.length / 8) * 8, "0").slice(0, nDatos * 8);
  const datos = bits.match(/.{8}/g).map(b => parseInt(b, 2));
  for (let i = 0; datos.length < nDatos; i++) datos.push(i % 2 ? 0x11 : 0xec);
  const flujo = [...datos, ...qrCorreccion(datos, nCorr)].map(b => b.toString(2).padStart(8, "0")).join("");
  const m = Array.from({ length: n }, () => Array(n).fill(null)), poner = (f, c, x) => { if (f >= 0 && c >= 0 && f < n && c < n) m[f][c] = !!x; };
  for (const [f0, c0] of [[0, 0], [0, n - 7], [n - 7, 0]])
    for (let f = -1; f < 8; f++) for (let c = -1; c < 8; c++) { const d = Math.max(Math.abs(f - 3), Math.abs(c - 3)); poner(f0 + f, c0 + c, d !== 2 && d < 4); }
  if (v) for (let f = -2; f < 3; f++) for (let c = -2; c < 3; c++) poner(n - 7 + f, n - 7 + c, Math.max(Math.abs(f), Math.abs(c)) !== 1);
  for (let i = 8; i < n - 8; i++) { poner(6, i, i % 2 === 0); poner(i, 6, i % 2 === 0); }
  for (let i = 0; i < 15; i++) {
    const x = QR_FORMATO >> i & 1;
    poner(i < 6 ? i : i < 8 ? i + 1 : n - 15 + i, 8, x);
    poner(8, i < 8 ? n - 1 - i : i < 9 ? 7 : 14 - i, x);
  }
  poner(n - 8, 8, 1);
  let k = 0;
  for (let c = n - 1, sube = true; c > 0; c -= 2, sube = !sube) {
    if (c === 6) c--;
    for (let i = 0; i < n; i++) for (const cc of [c, c - 1]) {
      const f = sube ? n - 1 - i : i;
      if (m[f][cc] === null) m[f][cc] = (flujo[k++] === "1") !== ((f + cc) % 2 === 0);
    }
  }
  return m;
}

function dibujoQR(texto, etiqueta) {
  const m = qrMatriz(texto);
  if (!m) return null;
  const n = m.length + 8, svg = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");       // 4 cuadros de margen: sin eso no se lee
  svg.setAttribute("viewBox", `0 0 ${n} ${n}`); svg.setAttribute("class", "qr"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", tr(etiqueta));
  p.setAttribute("d", m.flatMap((fila, f) => fila.map((x, c) => x ? `M${c + 4} ${f + 4}h1v1h-1z` : "")).join(""));
  svg.append(p);
  return svg;
}
