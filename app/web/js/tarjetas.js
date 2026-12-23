/* Inicio a tu gusto: que tarjetas salen, en que orden y de que ancho. Se guarda en esta PC, como la apariencia */
"use strict";

// (id, nombre, de fabrica a media fila, de fabrica guardada hasta que la pongas). Tu servidor va siempre arriba
const TARJETAS = [["pc", "Cómo va la PC"], ["entrar", "Cómo entrar", true], ["jugando", "Jugando ahora", true], ["respaldo", "Último respaldo"], ["botones", "Tus botones"],
  ["pasos", "Primeros pasos"], ["mundo", "Mundo", true, true], ["ayudantes", "Ayudantes conectados", true, true]];
const ANCHOS_TARJETA = [["entera", "Entera"], ["media", "Mitad"]];
const nombreTarjeta = id => TARJETAS.find(t => t[0] === id)[1];
const idsTarjetas = () => TARJETAS.map(t => t[0]);
const listaTarjetas = v => Array.isArray(v) && v.every(i => typeof i === "string" && idsTarjetas().includes(i)) && new Set(v).size === v.length;

const Tarjetas = {
  // lo guardado, revisado: lo que falte o este mal queda como venia
  leer(d) {
    if (d === undefined) { try { d = JSON.parse(localStorage.getItem("inicioTarjetas")) || {}; } catch { d = {}; } }
    if (!d || typeof d !== "object") d = {};
    const ids = idsTarjetas(), guardado = Array.isArray(d.orden) ? [...new Set(d.orden)].filter(i => ids.includes(i)) : [];
    const anchos = d.anchos && typeof d.anchos === "object" ? d.anchos : {};
    return { orden: [...guardado, ...ids.filter(i => !guardado.includes(i))],
      // una tarjeta nueva (de una version nueva) que no estaba guardada sale escondida si asi viene de fabrica
      ocultas: ids.filter(i => Array.isArray(d.ocultas) && d.ocultas.includes(i) || TARJETAS.find(t => t[0] === i)[3] && !guardado.includes(i)),
      anchos: Object.fromEntries(TARJETAS.map(([i, , media]) => [i, ANCHOS_TARJETA.some(([a]) => a === anchos[i]) ? anchos[i] : media ? "media" : "entera"])) };
  },
  // de un archivo (personalizar-panel.js): que esta mal. Todo o nada
  problemas(d) {
    if (!d || typeof d !== "object" || Array.isArray(d)) return ["Lo de las tarjetas de Inicio no se puede leer."];
    const mal = Object.keys(d).filter(k => !["orden", "ocultas", "anchos"].includes(k)).map(k => `Trae algo que BlockHost no conoce: ${k}.`);
    if (Object.hasOwn(d, "orden") && !listaTarjetas(d.orden)) mal.push("El orden de Inicio trae tarjetas que no existen.");
    if (Object.hasOwn(d, "ocultas") && !listaTarjetas(d.ocultas)) mal.push("Las tarjetas ocultas de Inicio no existen.");
    if (Object.hasOwn(d, "anchos") && (!d.anchos || typeof d.anchos !== "object" || Array.isArray(d.anchos)
      || !Object.entries(d.anchos).every(([k, v]) => idsTarjetas().includes(k) && ANCHOS_TARJETA.some(([a]) => a === v)))) mal.push("El ancho de una tarjeta de Inicio no es Entera ni Mitad.");
    return mal;
  },
  esNormal() { return !localStorage.getItem("inicioTarjetas"); },
  guardar(d) { localStorage.setItem("inicioTarjetas", JSON.stringify(d)); this.acomodar(); Gustos.alCambiar.forEach(f => f()); },
  volver() { localStorage.removeItem("inicioTarjetas"); this.acomodar(); Gustos.alCambiar.forEach(f => f()); },
  // `nodos`: { id: elemento }
  crear(nodos) {
    this.nodos = nodos;
    this.caja = el("div", { class: "inicio-tarjetas" });
    this.agregarBtn = boton("Agregar tarjeta", "mas", "gris mini", () => this.agregar());
    this.acomodar();
    return this.caja;
  },
  acomodar() {
    if (!this.caja) return;
    const d = this.leer();
    for (const [id, ancho] of Object.entries(d.anchos)) this.nodos[id].classList.toggle("media", ancho === "media");
    vaciar(this.caja, d.orden.filter(i => !d.ocultas.includes(i)).map(i => this.nodos[i]));
    this.repasar();
    TarjetasNuevas.pintar();
  },
  // una que no tendria nada que mostrar no se ofrece
  hayAlgo(i) {
    const ini = PAGINAS.inicio || {};
    return { botones: Botones.lista.length > 0, pasos: !ini.pasosHechos, ayudantes: TarjetasNuevas.hayAyudantes() }[i] !== false;
  },
  // las que se pueden volver a poner
  guardadas() { return idsTarjetas().filter(i => (this.leer().ocultas.includes(i) || (i === "pasos" && Guia.pasosOcultos())) && this.hayAlgo(i)); },
  repasar() { if (this.agregarBtn) this.agregarBtn.classList.toggle("oculto", !this.guardadas().length); },
  // el boton de la esquina de cada tarjeta
  quitar(id) {
    const b = botonIco("x", "mini gris", `${tr("Ocultar")}: ${tr(nombreTarjeta(id))}`, () => this.ocultar(id));
    b.dataset.ocultar = id;
    return b;
  },
  ocultar(id) {
    const d = this.leer();
    this.guardar({ ...d, ocultas: [...d.ocultas, id] });
    aviso("Tarjeta oculta. Vuelve con Agregar tarjeta, abajo.");
    this.agregarBtn.focus({ preventScroll: true });
  },
  mostrar(id) {
    const d = this.leer();
    if (d.ocultas.includes(id)) this.guardar({ ...d, ocultas: d.ocultas.filter(i => i !== id) });
    if (id === "pasos") { localStorage.removeItem(Guia.clave("guiaPasosOcultos")); Guia.firma = null; if (PAGINAS.inicio) Guia.pintar(PAGINAS.inicio); }
  },
  async agregar() {
    const id = await modal("Agregar tarjeta", el("div", { class: "columna" }, this.guardadas().map(i => {
      const b = boton(nombreTarjeta(i), "mas", "gris", () => $("#modal").cerrar(i));
      b.dataset.id = i;
      return b;
    })), [{ texto: "Cancelar", clase: "gris", valor: null }]);
    if (!id) return;
    if (id === "pasos") Guia.mostrarPasos(); else this.mostrar(id);
    this.repasar();
    Guia.verTarjeta(this.nodos[id]);
  },
  async cambiar() {
    let d = this.leer();
    const filas = editorTarjetas(() => d, nuevo => { d = nuevo; });
    const r = await modal("Ordenar Inicio", el("div", { class: "columna" }, el("p", { class: "muted" }, "Tu servidor va siempre arriba."), filas),
      [{ texto: "Volver a como venía", clase: "gris a-la-izq", valor: "fabrica" }, { texto: "Cancelar", clase: "gris", valor: null }, { texto: "Guardar", icono: "check", valor: "guardar" }]);
    if (r === "guardar") { this.guardar(d); if (!d.ocultas.includes("pasos") && Guia.pasosOcultos()) this.mostrar("pasos"); }
    else if (r === "fabrica") this.volver();
  }
};

// Una fila por tarjeta: si se ve, su ancho y sus flechas. `leer()` da como esta; `poner(nuevo)` lo cambia. Sirve en la ventana y en Ajustes
function editorTarjetas(leer, poner) {
  const filas = el("ul", { class: "lista-filas lista-orden lista-gustos" });
  const pintar = () => {
    const d = leer(), lista = d.orden.filter(i => Tarjetas.hayAlgo(i) || !d.ocultas.includes(i));
    const cambiar = n => { poner(n); pintar(); };
    vaciar(filas, lista.map((id, i) => {
      const nombre = nombreTarjeta(id), si = !d.ocultas.includes(id);
      const ver = interruptor(si, { "aria-label": `${tr("Mostrar en Inicio")}: ${tr(nombre)}` });
      ver.addEventListener("change", () => cambiar({ ...d, ocultas: ver.checked ? d.ocultas.filter(x => x !== id) : [...d.ocultas, id] }));
      const anchos = el("div", { class: "segmentos", role: "group", "aria-label": `${tr("Ancho")}: ${tr(nombre)}` }, ANCHOS_TARJETA.map(([v, t]) =>
        el("button", { type: "button", class: "segmento", "data-valor": v, onclick: () => cambiar({ ...d, anchos: { ...d.anchos, [id]: v } }) }, t)));
      marcarUno(anchos, anchos.querySelector(`[data-valor=${d.anchos[id]}]`));
      return el("li", { class: "fila-item", "data-id": id }, ver, el("div", { class: "fila-item-txt" }, el("span", {}, nombre)), anchos,
        moverFila(lista, i, nombre, orden => cambiar({ ...d, orden: [...orden, ...d.orden.filter(x => !orden.includes(x))] })));
    }));
  };
  pintar();
  filas.pintar = pintar;
  return filas;
}

// Subir y bajar una fila. `poner` recibe la lista ya cambiada y vuelve a pintar; el foco sigue en la misma fila
function moverFila(lista, i, nombre, poner) {
  const mover = (a, clase) => ev => {
    const caja = ev.currentTarget.closest(".lista-orden"), nueva = [...lista];
    nueva.splice(a, 0, ...nueva.splice(i, 1));
    poner(nueva);
    const fila = caja.children[a], b = fila.querySelector(clase);
    (b.disabled ? fila.querySelector(".mover:not(:disabled)") : b).focus();
  };
  const flecha = (a, icono, texto) => {
    const b = botonIco(icono, "mini gris", `${texto}: ${tr(nombre)}`, mover(a, "." + icono));
    b.classList.add("mover", icono);
    b.disabled = a < 0 || a >= lista.length;
    return b;
  };
  return el("div", { class: "grupo-btn" }, flecha(i - 1, "arriba", tr("Subir")), flecha(i + 1, "abajo", tr("Bajar")));
}

// ---------------------------------------------------------------- las tres tarjetas nuevas: ultimo respaldo, mundo y ayudantes
const TARJETAS_LEER_MS = 60000;
const AYUDANTE_EN_LINEA_S = 180;           // visto hace menos que esto = conectado ahora
const TarjetasNuevas = {
  mundos: null, pcs: null, leidas: {},
  nodos() {
    this.resp = el("p", { class: "tira-txt" }); this.respBtn = boton("Respaldar ahora", null, "gris mini pide-respaldos", () => this.respaldar()); this.respEstado = el("div");
    this.mundo = el("div", { class: "columna" }); this.ayud = el("div", { class: "columna" });
    return {
      respaldo: el("section", { class: "tarjeta tira-respaldo" }, el("h2", { class: "visualmente-oculto" }, "Último respaldo"),
        el("div", { class: "tira-fila" }, ico("guardar"), this.resp, el("div", { class: "grupo-btn" }, boton("Ver respaldos", null, "gris mini", () => irA("deshacer")), this.respBtn, Tarjetas.quitar("respaldo"))), this.respEstado),
      mundo: el("section", { class: "tarjeta" }, h3(0, 0, "Mundo", el("span", { class: "acciones" }, Tarjetas.quitar("mundo"))), this.mundo,
        pie(boton("Ver mundos", "red", "gris mini", () => irA("mundo")))),
      ayudantes: el("section", { class: "tarjeta solo-dueno" }, h3(0, 0, "Ayudantes conectados", el("span", { class: "acciones" }, Tarjetas.quitar("ayudantes"))), this.ayud,
        pie(boton("Ver ayudantes", "llave", "gris mini", () => irA("ayudantes"))))
    };
  },
  visible: id => !Tarjetas.leer().ocultas.includes(id),
  // las otras PCs con acceso: solo el dueño las ve, y solo si esta PC da codigos o entro por uno
  puedeAyudantes: () => soyDueno() && !porSSH() && (!!sesionInfo.agente || estaPCDaCodigos()),
  hayAyudantes() { return this.puedeAyudantes() && !!this.pcs && this.pcs.length > 0; },
  toca(k) { if (this.leidas[k] && Date.now() - this.leidas[k] < TARJETAS_LEER_MS) return false; this.leidas[k] = Date.now(); return true; },
  // lo pide Inicio en cada lectura; cada cosa se pide de vez en cuando y sin esperar
  cargar() {
    if (this.visible("mundo") && this.toca("mundo")) api("/api/mundos").then(d => { this.mundos = d; this.pintar(); }).catch(() => {});
    if (this.puedeAyudantes() && this.toca("pcs")) api("/api/agente/pcs").then(d => { this.pcs = (d.pcs || []).filter(p => p.id !== d.yo); this.pintar(); Tarjetas.repasar(); }).catch(() => {});
    this.pintar();
  },
  pintar() {
    if (!this.resp) return;
    const r = infoRespaldos, sin = !!(PAGINAS.inicio || {}).sinConexion;
    this.respBtn.disabled = sin;
    vaciar(this.resp, sin ? "No se puede respaldar sin conexión." : !r ? "Leyendo..." : !r.n ? "Todavía no hay ningún respaldo."
      : [el("b", {}, "Último respaldo"), el("span", { class: "tira-dato" }, Respaldos.fecha(r.ultimo)), r.mb ? el("span", { class: "tira-dato muted" }, mbTxt(r.mb)) : null,
        r.diario ? el("span", { class: "muted" }, "Se hace solo cada día.") : null]);
    const m = this.mundos;
    vaciar(this.mundo, !m ? el("p", { class: "muted" }, "Leyendo...") : !m.mundos.length ? el("p", { class: "muted" }, "Todavía no hay mundos.")
      : [el("b", { class: "dato-grande", "data-no-tr": "" }, m.mundo_activo), el("span", { class: "muted peq" }, `${tr("Se está jugando")} · ${tr("Mundos guardados")}: ${m.mundos.length}`)]);
    const pcs = this.hayAyudantes() ? this.pcs : [];
    vaciar(this.ayud, pcs.length ? el("div", { class: "lista-filas" }, pcs.map(p => {
      const ahora = Date.now() / 1000 - p.visto < AYUDANTE_EN_LINEA_S;
      return el("div", { class: "fila-item" }, orbe("monitor", ahora ? "" : "gris"),
        el("div", { class: "fila-item-txt" }, p.nombre ? el("b", { "data-no-tr": "" }, p.nombre) : el("b", {}, "PC sin nombre"),
          el("span", { class: "muted peq" }, ahora ? "Conectada ahora" : `Última vez: ${haceTxt(p.visto)}`)),
        p.pausada ? el("span", { class: "pill aviso" }, "En pausa") : ahora ? el("span", { class: "pill ok" }, "Ahora") : null);
    })) : null);
    // sin datos la tarjeta queda vacia y no se ve
    this.ayud.closest(".tarjeta").classList.toggle("oculto", !pcs.length);
  },
  async respaldar() {
    const r = await Respaldos.trabajar({ estado: this.respEstado }, "Creando el respaldo...", "El servidor sigue prendido.", { tipo: "respaldo_ahora" }, "Respaldo creado.");
    if (r && r.ok) await Respaldos.leer().then(() => this.pintar()).catch(() => {});
  }
};
