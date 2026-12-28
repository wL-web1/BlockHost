/* Temas (Ajustes > Personalizar > Temas): todo el aspecto junto, para guardarlo, compartirlo (.blocktheme) y cambiarlo de una vez.
   Un archivo es de otra persona hasta que se demuestre lo contrario: solo valen los valores de una lista cerrada (la misma que revisa
   app/gustos.py), se ve antes de ponerlo y se puede deshacer. No lleva idioma, servidores ni jugadores; el tamaño de la letra y el
   movimiento tampoco: son de cada persona. Sus botones con comandos quedan aparte hasta que el dueño acepta cada uno. */
"use strict";

const ARCHIVO_TEMA_MAX = 4 * 1024 * 1024, TEMAS_MAX = 12, TEMA_FABRICA = "BlockDeck";
const CLAVES_TEMA_APARIENCIA = ["estilo", "acento", "espacio", "aero"];
const CLAVES_TEMA = ["blockdeck", "blockhost", "version", "nombre", "autor", "apariencia", "gustos", "piezas", "imagen", "botones"];
// los que vienen con BlockDeck: [nombre, apariencia, gustos]. Solo cambian como se ve; las piezas y el menu se quedan como los tiene cada quien
const coloresTema = (oscuro, claro) => Object.fromEntries([["oscuro", oscuro], ["claro", claro]].map(([t, [fondo, tarjetas, acento]]) => [t, { fondo, tarjetas, acento }]));
const TEMAS_LISTOS = [
  ["Cielo y pasto", { estilo: "cielo" }, {}],
  ["Nether", {}, { colores: coloresTema(["#170b0c", "#251315", "#ff8a4c"], ["#fbf0ea", "#ffffff", "#ad3d10"]), botonForma: "relieve", botonEsquinas: "rectas", iconos: "bloques" }],
  ["Océano", {}, { colores: coloresTema(["#07151e", "#0e2431", "#43d1cb"], ["#eaf5f8", "#ffffff", "#0a6b78"]), botonEsquinas: "suaves", tarjeta: "elevada" }],
  ["Bosque", {}, { colores: coloresTema(["#0c140e", "#16221a", "#86d472"], ["#f0f6ec", "#ffffff", "#2f6b22"]), botonEsquinas: "suaves", iconos: "bloques" }],
  ["El End", {}, { colores: coloresTema(["#110d1b", "#1c162d", "#c9a0ff"], ["#f5f1fb", "#ffffff", "#6d3bb0"]), botonEsquinas: "pildora", iconos: "clasico" }],
  ["Terminal", {}, { colores: coloresTema(["#050805", "#0c130d", "#63e08c"], ["#f3f6f2", "#ffffff", "#1c6a35"]), botonForma: "contorno", botonEsquinas: "rectas", tipo: "consola", fondo: "cuadricula" }]];
// como se veia BlockDeck antes: estos si traen sus piezas, porque el cambio era el acomodo. [nombre, apariencia, gustos, piezas]
const MEDIDAS_DE_ANTES = [["cpu", 1], ["ram", 1], ["temp", 1], ["disco", 1]], RESTO_DE_ANTES = [["entrar", 2], ["jugando", 2], ["respaldo", 4], ["botones", 4], ["pasos", 4]], FRANJA_LLENA = ["gente", "ritmo", "cpu", "ram", "disco", "hace"];
const TEMAS_DE_ANTES = [
  ["Como la 1.7", {}, { encabezado: "botones", enGrande: "estado", dibujo: "mineral", comoEntrar: "lista", iconos: "tecnico" }, { inicio: [...MEDIDAS_DE_ANTES, ...RESTO_DE_ANTES], abajo: FRANJA_LLENA }],
  ["Como la 1.6", {}, { encabezado: "botones", enGrande: "estado", dibujo: "mineral", comoEntrar: "lista", medidas: "juntas", iconos: "tecnico" }, { inicio: [...MEDIDAS_DE_ANTES, ...RESTO_DE_ANTES], abajo: FRANJA_LLENA }],
  ["Como la 1.5", { estilo: "cielo" }, { encabezado: "nombre", comoEntrar: "lista", medidas: "barra", iconos: "tecnico" }, { inicio: [...MEDIDAS_DE_ANTES, ...RESTO_DE_ANTES.filter(([id]) => id !== "respaldo")], abajo: FRANJA_LLENA }]];
const REGLAS_TEMA = Object.fromEntries(Object.entries(REGLAS_GUSTOS).filter(([k]) => k !== "movimiento"));
// lo que cambia un tema al ponerse, para poder dejarlo como estaba
const GUARDADO_TEMA = ["tema", "acento", "letra", "espacio", "aero", "estilo", "piezas", "gustos", "fondoImagen", "temas", "temaAntes", "botonesPorRevisar"];

// una linea que se puede leer entera: sin saltos ni letras invisibles, que esconderian parte de un comando
const UN_SOLO_MODO = ["oscuro", "claro"];
const NO_SE_VE = /[\p{C}\p{Zl}\p{Zp}\u115f\u1160\u2800\u3164\uffa0]|(?! )\p{Zs}/u;
const esLinea = (v, maximo) => typeof v === "string" && v.trim() !== "" && [...v].length <= maximo && !NO_SE_VE.test(v);
const esBotonDeTema = b => esObjeto(b) && Object.keys(b).every(k => ["nombre", "comando", "confirmar"].includes(k)) && esLinea(b.nombre, 30) && esLinea(b.comando, 300)
  && b.comando.trim().replace(/^\/+/, "").trim() !== "" && (b.confirmar === undefined || typeof b.confirmar === "boolean");

// "tema" o "personalizacion" (1.6). Los de cuando se llamaba BlockHost llevan ese nombre y siguen sirviendo
const tipoDeArchivo = d => d.blockdeck || d.blockhost;

// lo que esta mal en un tema traido de afuera. Todo o nada
function problemasTema(d) {
  if (!esObjeto(d) || tipoDeArchivo(d) !== "tema") return ["Ese archivo no es un tema de BlockDeck."];
  if (!LISTA_OPCIONES.versiones.includes(d.version)) return ["Ese tema es de otra versión de BlockDeck."];
  const mal = noConoce(Object.keys(d).filter(k => !CLAVES_TEMA.includes(k)));
  if (!esLinea(d.nombre, 40) || Object.hasOwn(d, "autor") && !esLinea(d.autor, 30)) mal.push("El nombre del tema o de quien lo hizo no se puede leer.");
  if (Object.hasOwn(d, "apariencia")) mal.push(...problemasApariencia(d.apariencia, CLAVES_TEMA_APARIENCIA));
  if (Object.hasOwn(d, "gustos")) mal.push(...Gustos.problemas(d.gustos, REGLAS_TEMA));
  if (Object.hasOwn(d, "piezas")) mal.push(...Piezas.problemas(d.piezas));
  mal.push(...problemasImagen(d));
  if (Object.hasOwn(d, "botones") && !(Array.isArray(d.botones) && d.botones.length <= 24 && d.botones.every(esBotonDeTema))) mal.push("Los botones del tema no se pueden leer.");
  return [...new Set(mal)];
}

// Comandos que pueden hacer daño. El aviso ayuda; lo que manda es que el comando se ve entero y se acepta uno por uno
const DAN_CONTROL = ["op", "deop", "lp", "luckperms", "perm", "permission", "permissions", "pex", "whitelist"];
const HACEN_DANO = ["stop", "restart", "reload", "ban", "ban-ip", "banlist", "pardon", "pardon-ip", "kick", "kill", "clear", "fill", "clone", "save-off", "function", "execute", "return", "schedule",
  "gamerule", "difficulty", "worldborder", "data", "transfer", "forceload", "datapack", "attribute"];
function riesgoComando(comando) {
  const palabras = comando.toLowerCase().trim().split(/\s+/).map(p => p.replace(/^\/+/, "").replace(/^[\w.-]+:/, ""));
  const ordenes = palabras.filter((p, i) => i === 0 || palabras[i - 1] === "run");
  if (ordenes.some(p => DAN_CONTROL.includes(p))) return "Puede dar o quitar control total del servidor. Acéptalo solo si sabes para quién es.";
  if (ordenes.some(p => HACEN_DANO.includes(p))) return "Puede sacar jugadores, borrar cosas o apagar el servidor. Pregunta siempre antes de mandarse.";
  return "";
}

const Temas = {
  leerGuardado(clave) { try { return JSON.parse(localStorage.getItem(clave)); } catch { return null; } },
  // ---------------------------------------------------------- los datos de un tema, siempre en el mismo orden para poder compararlos
  datosDe(d) {
    const a = d.apariencia || {}, g = d.gustos || {}, gustos = Gustos.distintos(Object.fromEntries(Object.keys(REGLAS_TEMA).filter(k => Object.hasOwn(g, k)).map(k => [k, g[k]])));
    return { apariencia: Object.fromEntries(CLAVES_TEMA_APARIENCIA.filter(c => a[c] && a[c] !== Apariencia.normal[c]).map(c => [c, a[c]])), gustos,
      piezas: Piezas.distintas(Piezas.leer(d.piezas || {})), ...(gustos.fondo === "imagen" && d.imagen ? { imagen: d.imagen } : {}) };
  },
  ahora() { return this.datosDe({ apariencia: Object.fromEntries(CLAVES_TEMA_APARIENCIA.map(c => [c, Apariencia.de(c)])), gustos: Gustos.todos(), piezas: Piezas.leer(), imagen: Gustos.imagen() }); },
  fabrica() { return { nombre: TEMA_FABRICA, fabrica: true, datos: this.datosDe({}) }; },
  listos() {
    const suyo = Object.fromEntries(["menuLugar", "menuOrden", "menuOcultas", "menuNombres", "versionLugar", "ancho", "sonido"].map(k => [k, Gustos.de(k)])), piezas = Piezas.leer();
    return [...TEMAS_LISTOS.map(t => [...t, piezas]), ...TEMAS_DE_ANTES.map(([nombre, apariencia, gustos, suyas]) => [nombre, apariencia, gustos, { arriba: piezas.arriba, ...suyas }])]
      .map(([nombre, apariencia, gustos, puestas]) => ({ nombre, listo: true, datos: this.datosDe({ apariencia, gustos: { ...suyo, ...gustos }, piezas: puestas }) }));
  },
  // de quien no es: los de fabrica se traducen, el nombre que puso alguien no
  nombre: t => t.listo ? tr(t.nombre) : t.nombre,
  lista() {
    const l = this.leerGuardado("temas");
    return [this.fabrica(), ...(Array.isArray(l) ? l.filter(t => esObjeto(t) && esObjeto(t.datos) && !problemasTema(this.archivo(t)).length) : []), ...this.listos()];
  },
  puesto() { const a = JSON.stringify(this.ahora()); return this.lista().find(t => JSON.stringify(this.datosDe(t.datos)) === a); },          // uno guardado con otra version trae otro orden
  // con la version mas vieja que lo entiende: asi una PC con la 1.8 puede usar los que no llevan nada nuevo
  versionDe({ gustos = {} }) {
    const pintados = Object.values(gustos.colores || {}).flatMap(c => Object.keys(c));
    const usa = ({ claves, valores, roles = [] }) => Object.entries(gustos).some(([k, v]) => claves.includes(k) || (valores[k] || []).includes(v)) || pintados.some(r => roles.includes(r));
    return LISTA_OPCIONES.versiones.findLast(n => LISTA_OPCIONES.nuevo[n] && usa(LISTA_OPCIONES.nuevo[n])) || LISTA_OPCIONES.versiones[0];
  },
  archivo(t, botones = []) { return { blockdeck: "tema", version: this.versionDe(t.datos), nombre: t.nombre, ...(t.autor ? { autor: t.autor } : {}), ...t.datos, ...(botones.length ? { botones } : {}) }; },
  // si no caben todas las imagenes de fondo se sueltan las de los temas mas viejos, nunca el tema
  anotarLista(lista) {
    let l = lista.filter(t => !t.fabrica && !t.listo).slice(-TEMAS_MAX);
    for (;;) {
      try { if (l.length) localStorage.setItem("temas", JSON.stringify(l)); else localStorage.removeItem("temas"); return; }
      catch (e) {
        const i = l.findIndex(t => t.datos.imagen);
        if (i < 0) throw e;
        l = l.map((t, k) => k === i ? { ...t, datos: this.datosDe({ ...t.datos, imagen: "", gustos: { ...t.datos.gustos, fondo: "cielo" } }) } : t);
      }
    }
  },
  sumar(t) { this.anotarLista([...this.lista().filter(x => x.fabrica || x.listo || x.nombre !== t.nombre || (x.autor || "") !== (t.autor || "")), t]); },
  // ---------------------------------------------------------- poner uno y volver
  foto: () => Object.fromEntries(GUARDADO_TEMA.map(k => [k, localStorage.getItem(k)])),
  revelar(foto) { for (const [k, v] of Object.entries(foto)) if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); },
  // `suyos`: lo que es de la persona y solo cambia un archivo suyo de la 1.6 o "como viene de fábrica" (null = como venia)
  escribir(datos, suyos = {}) {
    const poner = (k, v) => { if (v === undefined || v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); };
    const movimiento = Object.hasOwn(suyos, "movimiento") ? suyos.movimiento || "normal" : Gustos.de("movimiento");
    for (const c of CLAVES_TEMA_APARIENCIA) poner(c, datos.apariencia[c]);
    const modo = (datos.gustos || {}).modo;
    if (UN_SOLO_MODO.includes(modo)) poner("tema", modo);          // se hizo para uno solo: se ve como lo hicieron
    for (const k of ["tema", "letra", "fondoImagen"]) if (Object.hasOwn(suyos, k)) poner(k, suyos[k]);
    Piezas.escribir(Piezas.leer(datos.piezas));
    const todos = Object.fromEntries(Object.entries(REGLAS_GUSTOS).map(([k, [normal]]) => [k, normal])), gustos = Gustos.distintos({ ...todos, ...datos.gustos, movimiento });
    poner("gustos", Object.keys(gustos).length ? JSON.stringify(gustos) : null);
    if (datos.imagen) poner("fondoImagen", datos.imagen);
  },
  refrescar() { aplicarTema(localStorage.getItem("tema") || "oscuro"); Apariencia.aplicar(); Piezas.aplicar(); Gustos.aplicar(); this.alCambiar(); },
  // todo o nada: si no cabe, queda como estaba. `t`: { nombre, autor, datos }
  usar(t, { suyos, botones = [], anotarlo = true } = {}) {
    const foto = this.foto(), antes = this.puesto(), imagen = Gustos.imagen();
    try {
      const volver = { nombre: antes ? this.nombre(antes) : "", datos: { ...this.ahora(), ...(imagen ? { imagen } : {}) }, ...(UN_SOLO_MODO.includes((t.datos.gustos || {}).modo) ? { tema: foto.tema || "oscuro" } : {}) };
      this.escribir(t.datos, suyos);
      if (anotarlo) this.sumar(t);
      try { localStorage.setItem("temaAntes", JSON.stringify(volver)); } catch { localStorage.removeItem("temaAntes"); }          // no cupo: queda Deshacer
      if (botones.length && soyDueno()) this.anotarBotones([...this.porRevisar(), ...botones.map(b => ({ ...b, tema: t.nombre }))]);
    } catch (e) { this.revelar(foto); this.refrescar(); throw e; }
    this.refrescar();
    if (this.avisoPuesto) cerrarAviso(this.avisoPuesto);          // al probar varios, solo se deshace el ultimo
    const a = this.avisoPuesto = aviso(el("span", {}, "Tema puesto", ": ", crudo(this.nombre(t))));
    a.append(boton("Deshacer", "deshacer", "mini gris", () => { cerrarAviso(a); this.revelar(foto); this.refrescar(); }));
  },
  antes() {
    const a = this.leerGuardado("temaAntes");
    return esObjeto(a) && esObjeto(a.datos) && typeof a.nombre === "string" && !problemasTema({ ...this.archivo({ nombre: "a", datos: a.datos }) }).length ? a : null;
  },
  volver() { const { datos, tema } = this.antes(); this.escribir(datos, UN_SOLO_MODO.includes(tema) ? { tema } : {}); localStorage.removeItem("temaAntes"); this.refrescar(); decir(tr("Listo: como estaba.")); },
  // Para dibujarlo sin ponerlo: se pone, se copia y se quita en el mismo instante, antes de que la pantalla se pinte
  probar(datos, copiar) {
    const foto = this.foto(), foco = document.activeElement, b = document.body;
    const ver = () => { b.classList.toggle("oscuro", localStorage.getItem("tema") !== "claro"); Apariencia.aplicarCuerpo(); Gustos.aplicarCuerpo(); Gustos.aplicarMenu(); Piezas.aplicar(); };
    Previas.probando = true; b.classList.add("sin-transicion");
    try { this.escribir(datos); ver(); copiar(); }
    finally {
      this.revelar(foto); ver();
      if (foco && foco !== document.activeElement) foco.focus({ preventScroll: true });
      void b.offsetWidth; b.classList.remove("sin-transicion"); Previas.probando = false;
    }
  },
  // ---------------------------------------------------------- botones que trajo un tema: esperan aqui, el servidor no sabe de ellos
  porRevisar() { const l = this.leerGuardado("botonesPorRevisar"); return Array.isArray(l) ? l.filter(b => esObjeto(b) && esLinea(b.tema, 40) && esBotonDeTema((({ tema: _, ...x }) => x)(b))) : []; },
  anotarBotones(l) {
    const vistos = new Set(), unicos = l.filter(b => { const k = JSON.stringify([b.nombre, b.comando]); return !vistos.has(k) && vistos.add(k); });
    if (unicos.length) localStorage.setItem("botonesPorRevisar", JSON.stringify(unicos.slice(0, 48))); else localStorage.removeItem("botonesPorRevisar");
  },
  quitarBoton(b) { this.anotarBotones(this.porRevisar().filter(x => x.nombre !== b.nombre || x.comando !== b.comando)); this.alCambiar(); },
  async aceptarBoton(b) {
    const nuevo = { nombre: b.nombre, comando: b.comando, confirmar: b.confirmar === true || !!riesgoComando(b.comando), ayudante: false };
    if (await Botones.guardar(l => [...l, nuevo])) this.quitarBoton(b);
  },
  // ---------------------------------------------------------- traer uno
  async leerArchivo(f) {
    if (f.size > ARCHIVO_TEMA_MAX) throw new Error(tr("Ese archivo es muy grande para ser un tema."));
    let d;
    try { d = JSON.parse(await f.text()); } catch { throw new Error(`${tr("Ese archivo no es un tema de BlockDeck.")} ${tr("No cambié nada.")}`); }
    const deAntes = esObjeto(d) && tipoDeArchivo(d) === "personalizacion", mal = deAntes ? problemasArchivoGustos(d) : problemasTema(d);
    if (mal.length) throw new Error(`${tr("No cambié nada")}: ${mal.slice(0, 3).map(tr).join(" ")}`);
    if (!deAntes) await api("/api/gustos/revisar", { datos: d }).catch(e => { throw new Error(`${tr("No cambié nada")}: ${e.message}`); });
    if (Object.hasOwn(d, "imagen") && !await imagenSeAbre(d.imagen)) throw new Error(`${tr("No cambié nada")}: ${tr("La imagen de fondo no es una imagen.")}`);
    if (!deAntes) return { nombre: d.nombre.trim(), autor: d.autor ? d.autor.trim() : "", datos: this.datosDe(d), botones: d.botones || [], nuevas: Piezas.desconocidas(d.piezas || {}).length };
    const a = d.apariencia || {};
    return { nombre: tr("Tu personalización"), autor: "", datos: this.datosDe({ ...d, piezas: Piezas.deAntes(d.inicio, d.gustos) }), botones: [], nuevas: 0, idioma: a.idioma,
      suyos: { tema: a.tema || "oscuro", letra: a.letra === "normal" ? null : a.letra, movimiento: (d.gustos || {}).movimiento } };
  },
  async traer(f, campo) {
    try {
      const t = await this.leerArchivo(f);
      quitarError(campo);
      if (!await this.preguntar(t)) return;
      this.usar({ nombre: t.nombre, ...(t.autor ? { autor: t.autor } : {}), datos: t.datos }, { suyos: t.suyos, botones: t.botones });
      if (t.idioma && t.idioma !== IDIOMAS.preferido) IDIOMAS.cambiar(t.idioma);
    } catch (e) { errorCampo(campo, e.name === "QuotaExceededError" ? tr("No queda lugar en esta PC. No cambié nada.") : e.message); }
  },
  queTrae(t) {
    const g = t.datos.gustos, a = t.datos.apariencia, lugar = { arriba: "El menú va arriba", abajo: "El menú va abajo" }[g.menuLugar], ocultas = (g.menuOcultas || []).length;
    const partes = (g.partesOcultas || []).length + (g.encabezadoLugar === "oculto" ? 1 : 0);
    const linea = (icono, texto, clase) => el("li", { class: clase || null }, ico(icono), el("span", {}, texto));
    return el("ul", { class: "trae-tema" },
      g.colores || g.color || a.acento || a.estilo ? linea("pincel", "Sus colores") : null,
      lugar ? linea("lista", lugar) : null, ocultas ? linea("lista", ocultas === 1 ? "Quita una sección del menú" : `Quita ${ocultas} secciones del menú`) : null,
      partes ? linea("ojo", partes === 1 ? "Oculta una parte de Inicio" : `Oculta ${partes} partes de Inicio`) : null,
      linea("inicio", `Piezas en Inicio: ${Piezas.leer(t.datos.piezas).inicio.length}`),
      t.datos.imagen ? linea("ojo", "Una imagen de fondo") : null,
      t.botones.length ? linea("alerta", !soyDueno() ? "Trae botones con comandos: no se ponen, eso es del dueño" : t.botones.length === 1 ? "1 botón con un comando: llega apagado y lo revisas" : `${t.botones.length} botones con comandos: llegan apagados y los revisas uno por uno`, "ojo") : null,
      t.nuevas ? linea("info", t.nuevas === 1 ? "Una pieza es de una versión más nueva de BlockDeck y no se pone" : `${t.nuevas} piezas son de una versión más nueva de BlockDeck y no se ponen`, "ojo") : null,
      linea("guardar", "El tema que tienes se guarda para que puedas volver"));
  },
  async preguntar(t) {
    const previas = [Previas.crear(), Previas.crear(null, { tema: t.datos })], caja = $("#modal");
    const r = modal(el("span", {}, "¿Usar este tema?", " ", crudo(t.nombre)), el("div", { class: "columna" },
      el("p", { class: "muted" }, t.autor ? el("span", {}, "Lo hizo", " ", crudo(t.autor), ". ") : null, "Todavía no cambié nada."),
      el("div", { class: "dos-previas" }, ...[["Como lo tienes", previas[0]], ["Con este tema", previas[1]]].map(([n, p]) => el("div", { class: "columna" }, el("h3", {}, n), p))), this.queTrae(t)),
    [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Usar este tema", icono: "check", valor: true }]);
    caja.classList.add("ancho"); Previas.pedir();
    const si = await r;
    caja.classList.remove("ancho"); previas.forEach(p => Previas.soltar(p));
    return si;
  },
  // ---------------------------------------------------------- guardar el de ahora en un archivo
  async guardar() {
    if (soyDueno()) await Botones.cargar();
    const suyos = soyDueno() ? Botones.lista : [], p = this.puesto(), mio = p && !p.fabrica && !p.listo && !p.autor;
    const nombre = el("input", { type: "text", maxlength: "40", value: mio ? p.nombre : tr("Mi tema") }), autor = el("input", { type: "text", maxlength: "30", placeholder: "Un apodo, no tu nombre" });
    const con = interruptor(false, { "aria-label": "Incluir tus botones" });
    const comandos = el("div", { class: "columna apretada oculto" }, suyos.map(b => el("code", { class: "comando-tema", "data-no-tr": "" }, b.comando)),
      el("p", { class: "muted peq" }, "Revisa que ningún comando lleve nombres o datos que no quieras compartir."));
    con.addEventListener("change", () => comandos.classList.toggle("oculto", !con.checked));
    const ok = await modal("Guardar tu tema", el("div", { class: "columna" },
      el("div", { class: "campo" }, el("label", {}, "Nombre del tema"), nombre), el("div", { class: "campo" }, el("label", {}, "Quién lo hizo (opcional)"), autor),
      suyos.length ? el("div", { class: "ctl" }, el("span", { class: "ctl-etq" }, el("span", {}, el("b", {}, "Incluir tus botones"), el("span", { class: "muted peq" }, "Con sus comandos. A quien lo reciba le llegan apagados."))),
        el("span", { class: "ctl-valor" }, con)) : null, suyos.length ? comandos : null,
      el("p", { class: "muted peq" }, "Nunca lleva tu idioma, tus servidores, tus direcciones ni quién juega.")),
    [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "descarga", valor: true,
      revisar: () => !esLinea(nombre.value, 40) ? [nombre, "Escribe un nombre."] : autor.value.trim() && !esLinea(autor.value, 30) ? [autor, "Escríbelo en una sola línea."] : null }]);
    if (!ok) return;
    const t = { nombre: nombre.value.trim(), ...(autor.value.trim() ? { autor: autor.value.trim() } : {}), datos: this.ahora() };
    try {
      const r = await api("/api/gustos/guardar", { datos: this.archivo(t, con.checked ? suyos.map(b => ({ nombre: b.nombre, comando: b.comando, confirmar: b.confirmar === true })) : []) });
      this.sumar({ ...t, mio: true }); this.alCambiar();
      aviso(`${tr("Guardado en tu carpeta de Descargas")}: ${r.archivo}`);
    } catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
  },
  async quitar(t) {
    if (!await confirmar("Quitar el tema", "Deja de salir en la lista. Tu pantalla no cambia y el archivo que tengas tampoco.", true)) return;
    this.anotarLista(this.lista().filter(x => x.fabrica || x.listo || x.nombre !== t.nombre || x.autor !== t.autor)); this.alCambiar();
  }
};
