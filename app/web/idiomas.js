/* BlockHost - idiomas. El texto del programa esta escrito en espanol; en otro idioma cada texto se busca en
   idiomas/<idioma>.js (la interfaz) e idiomas/<idioma>-servidor.js (mensajes del programa). Lo que no tenga traduccion queda igual.
   Para agregar un idioma: su linea en LISTA y sus archivos. Ver docs/TRADUCIR.md.
   Idioma: localStorage "idioma" = "auto" (el del dispositivo) | uno de LISTA. */
"use strict";
const IDIOMAS = (() => {
  // cada uno en su propio idioma, asi quien no entiende el actual reconoce el suyo
  const LISTA = {
    es: "Español",
    en: "English",
    pt: "Português (Brasil)",
  };
  const ORIGINAL = "es", SI_NO_ESTA = "en";      // en el que esta escrito todo, y el de quien no habla ninguno de la lista
  const conocido = v => Object.hasOwn(LISTA, v);
  const ATRIBUTOS = ["title", "placeholder", "aria-label", "alt"];
  const SALTAR = new Set(["SCRIPT", "STYLE", "CODE", "TEXTAREA", "PRE"]);
  const dic = {}, patrones = {};
  const LIMITE_CACHE = 4000;
  let cache = new Map();             // texto normalizado -> traduccion (o null si no hay)
  const salidas = new Set();         // textos ya traducidos: no se vuelven a buscar

  const elegido = () => { try { const v = localStorage.getItem("idioma"); return conocido(v) ? v : "auto"; } catch (_) { return "auto"; } };
  const delDispositivo = () => {
    const lista = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || ""];
    return lista.map(v => String(v).toLowerCase().split("-")[0]).find(conocido) || SI_NO_ESTA;
  };
  const pref = elegido();
  const actual = pref === "auto" ? delDispositivo() : pref;
  // formato de fechas y numeros: el del dispositivo si es del mismo idioma (en-GB, es-MX...), si no el idioma solo
  const local = (() => {
    const n = String(navigator.language || "");
    return n.toLowerCase().startsWith(actual) ? n : actual;
  })();

  // solo se cargan los textos del idioma en uso; van aqui, antes que los demas guiones de index.html
  if (actual !== ORIGINAL) for (const f of [actual, actual + "-servidor"]) document.write(`<script src="/idiomas/${f}.js"></script>`);

  const normalizar = s => s.replace(/\s+/g, " ").trim();
  const TIENE_LETRAS = /[A-Za-zÀ-ÿ]/;

  function agregar(idioma, exactos, pats) {
    if (!dic[idioma]) { dic[idioma] = new Map(); patrones[idioma] = []; }
    for (const [k, v] of Object.entries(exactos || {})) { dic[idioma].set(normalizar(k), v); salidas.add(normalizar(v)); }
    for (const p of pats || []) patrones[idioma].push(p);
    cache = new Map();
  }

  function aplicarPatron(re, rep, texto) {
    const m = texto.match(re);
    if (!m) return null;
    if (typeof rep === "function") return rep(...m);
    // $1 = el grupo tal cual, $t1 = el grupo traducido
    return rep.replace(/\$(t?)(\d)/g, (_, t, i) => { const g = m[Number(i)] ?? ""; return t ? buscar(normalizar(g)) ?? g : g; });
  }

  function buscar(clave) {
    if (actual === ORIGINAL || !clave || !TIENE_LETRAS.test(clave)) return null;
    const d = dic[actual];
    if (!d) return null;
    if (d.has(clave)) return d.get(clave);
    if (cache.has(clave)) return cache.get(clave);
    if (salidas.has(clave)) return null;
    let r = null;
    for (const [re, rep] of patrones[actual]) { r = aplicarPatron(re, rep, clave); if (r !== null) break; }
    if (cache.size > LIMITE_CACHE) cache = new Map();
    cache.set(clave, r);
    if (r !== null) salidas.add(normalizar(r));
    return r;
  }

  // traduce un texto conservando los espacios de las puntas (para trozos como "Hola " + nombre)
  function tr(texto) {
    if (actual === ORIGINAL || typeof texto !== "string" || !texto) return texto;
    const m = texto.match(/^(\s*)([\s\S]*?)(\s*)$/);
    // varias lineas (mensajes largos del programa): si el texto entero no esta tal cual, linea por linea
    if (m[2].includes("\n") && !(dic[actual] && dic[actual].has(normalizar(m[2])))) {
      const lineas = m[2].split("\n"), nuevas = lineas.map(l => l.trim() ? tr(l) : l);
      if (nuevas.some((l, i) => l !== lineas[i])) return m[1] + nuevas.join("\n") + m[3];
    }
    const r = buscar(normalizar(m[2]));
    return r === null ? texto : m[1] + r + m[3];
  }

  // ---- la pagina: textos fijos del html y todo lo que se agrega despues
  const puestos = new WeakMap();      // nodo -> ultimo texto que puso la traduccion (para no repetir)
  const saltar = nodo => { for (let p = nodo.parentNode; p && p.nodeType === 1; p = p.parentNode) { if (SALTAR.has(p.nodeName) || p.hasAttribute("data-no-tr")) return true; } return false; };
  function traducirTexto(nodo) {
    const v = nodo.nodeValue;
    if (!v || puestos.get(nodo) === v || saltar(nodo)) return;
    const r = tr(v);
    if (r !== v) { puestos.set(nodo, r); nodo.nodeValue = r; }
  }
  const atributosPuestos = new WeakMap();      // elemento -> { atributo: lo que puso la traduccion }: "Rojo" es "Red", pero "Red" es "Network"
  function traducirAtributo(e, a) {
    const v = e.getAttribute(a), ya = atributosPuestos.get(e);
    if (!v || (ya && ya[a] === v)) return;
    const r = tr(v);
    if (r === v) return;
    atributosPuestos.set(e, { ...ya, [a]: r });
    e.setAttribute(a, r);
  }
  function traducirAtributos(e) {
    for (const a of ATRIBUTOS) traducirAtributo(e, a);
  }
  function traducirArbol(raiz) {
    if (raiz.nodeType === 3) return traducirTexto(raiz);
    if (raiz.nodeType !== 1 || SALTAR.has(raiz.nodeName) || raiz.hasAttribute("data-no-tr")) return;
    if (saltar(raiz)) return;
    traducirAtributos(raiz);
    const w = document.createTreeWalker(raiz, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: n => n.nodeType === 1 && (SALTAR.has(n.nodeName) || n.hasAttribute("data-no-tr")) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (n.nodeType === 3) { const v = n.nodeValue; if (v && puestos.get(n) !== v) { const r = tr(v); if (r !== v) { puestos.set(n, r); n.nodeValue = r; } } }
      else traducirAtributos(n);
    }
  }
  function vigilar() {
    document.documentElement.lang = actual;
    document.title = tr(document.title);
    if (actual === ORIGINAL) return;
    traducirArbol(document.body);
    new MutationObserver(cambios => {
      for (const c of cambios) {
        if (c.type === "childList") c.addedNodes.forEach(traducirArbol);
        else if (c.type === "characterData") traducirTexto(c.target);
        else if (c.type === "attributes" && !saltar(c.target)) traducirAtributo(c.target, c.attributeName);
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATRIBUTOS });
  }

  // cambiar de idioma: se guarda y se recarga la pagina (la sesion sigue en sessionStorage)
  function cambiar(v) {
    try { if (v === "auto") localStorage.removeItem("idioma"); else localStorage.setItem("idioma", v); } catch (_) { /* sin almacenamiento: queda el del dispositivo */ }
    location.reload();
  }

  // para las pruebas: si el texto tiene traduccion (exacta o por patron)
  const cubre = texto => buscar(normalizar(String(texto))) !== null;
  return { actual, preferido: pref, local, nombres: LISTA, delDispositivo, agregar, tr, cubre, traducirArbol, vigilar, cambiar };
})();
const tr = IDIOMAS.tr;
