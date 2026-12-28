/* Inicio a tu gusto: dibuja las piezas que elegiste (piezas.js), en su orden y con su tamaño */
"use strict";

const Tarjetas = {
  // `nodos`: { pieza: elemento }. Los accesos rapidos ("ir-...") se crean al ponerlos
  crear(nodos) {
    this.nodos = nodos;
    this.caja = el("div", { class: "inicio-tarjetas" });
    this.vacio = el("div", { class: "inicio-solo oculto" }, el("span", { class: "muted" }, "Aquí van las tarjetas que elijas."), boton("Elegir tarjetas", null, "gris mini", () => irA("ajustes/tarjetas")));
    this.acomodar();
    return [this.caja, this.vacio];
  },
  nodo(id, tam) {
    const n = this.nodos[id] ??= Piezas.acceso("inicio", id);
    n.dataset.tam = tam; n.dataset.pieza = "inicio/" + id;
    return n;
  },
  // "Juntas en una tarjeta": las medidas seguidas comparten una sola tarjeta, como en la 1.6
  juntas(nodos) {
    if (Gustos.de("medidas") !== "juntas") return nodos;
    return nodos.reduce((filas, n) => {
      const ultima = filas[filas.length - 1];
      if (!n.classList.contains("pieza-medida")) return [...filas, n];
      if (ultima && ultima.classList.contains("medidas-juntas")) { ultima.append(n); return filas; }
      return [...filas, el("div", { class: "medidas-juntas" }, n)];
    }, []);
  },
  acomodar() {
    if (!this.caja) return;
    vaciar(this.caja, this.juntas(Piezas.leer().inicio.map(([id, tam]) => this.nodo(id, tam))));
    this.repasar();
    TarjetasNuevas.pintar();
  },
  // una que no tendria nada que mostrar no se ofrece
  hayAlgo(i) {
    const ini = PAGINAS.inicio || {};
    return { botones: Botones.lista.length > 0, pasos: !ini.pasosHechos, ayudantes: TarjetasNuevas.hayAyudantes() }[i] !== false;
  },
  // en la lista: las puestas, menos Primeros pasos cuando ya se hicieron o se ocultaron en este servidor
  seEdita(i) { return i !== "pasos" || this.hayAlgo(i) && !Guia.pasosOcultos(); },
  // las que estan puestas y tienen algo que mostrar
  vistas() { return Piezas.ids("inicio").filter(i => this.hayAlgo(i) && this.seEdita(i)); },
  repasar() { if (this.vacio) this.vacio.classList.toggle("oculto", this.vistas().length > 0); Previas.pedir(); },
  avisar() { Gustos.alCambiar.forEach(f => f()); },
  mostrar(id) { Piezas.agregar("inicio", id); }
};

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
    this.rapido = el("span", { class: "muted peq" });
    this.rapidoBtn = conEspera(el("button", { type: "button", class: "ctl ctl-boton pide-respaldos" }, el("span", { class: "ctl-etq" }, ico("guardar"), el("span", {}, el("b", {}, "Respaldar ahora"), this.rapido))), () => this.respaldar(PAGINAS.inicio.estado));
    return {
      respaldar: this.rapidoBtn,
      respaldo: el("section", { class: "tarjeta tira-respaldo" }, el("h2", { class: "visualmente-oculto" }, "Último respaldo"),
        el("div", { class: "tira-fila" }, ico("guardar"), this.resp, el("div", { class: "grupo-btn" }, boton("Ver respaldos", null, "gris mini ver-respaldos", () => irA("deshacer")), this.respBtn)), this.respEstado),
      mundo: el("section", { class: "tarjeta" }, h3(0, 0, "Mundo"), this.mundo,
        pie(boton("Ver mundos", "red", "gris mini ver-mundos", () => irA("mundo")))),
      ayudantes: el("section", { class: "tarjeta solo-dueno" }, h3(0, 0, "Ayudantes conectados"), this.ayud,
        pie(boton("Ver ayudantes", "llave", "gris mini ver-ayudantes", () => irA("ayudantes"))))
    };
  },
  visible: id => Piezas.ids("inicio").includes(id),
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
    this.respBtn.disabled = this.rapidoBtn.disabled = sin;
    repintar(this.rapido, sin ? "No se puede respaldar sin conexión." : !r ? "Leyendo..." : r.n ? `El último: ${haceTxt(r.ultimo)}` : "Todavía no hay ningún respaldo.");
    repintar(this.resp, sin ? "No se puede respaldar sin conexión." : !r ? "Leyendo..." : !r.n ? "Todavía no hay ningún respaldo."
      : [el("b", {}, "Último respaldo"), el("span", { class: "tira-dato" }, Respaldos.fecha(r.ultimo)), r.mb ? el("span", { class: "tira-dato muted" }, mbTxt(r.mb)) : null,
        r.diario ? el("span", { class: "muted" }, "Se hace solo cada día.") : null]);
    const m = this.mundos;
    repintar(this.mundo, !m ? el("p", { class: "muted" }, "Leyendo...") : !m.mundos.length ? el("p", { class: "muted" }, "Todavía no hay mundos.")
      : [el("b", { class: "dato-grande", "data-no-tr": "" }, m.mundo_activo), el("span", { class: "muted peq" }, `${tr("Se está jugando")} · ${tr("Mundos guardados")}: ${m.mundos.length}`)]);
    const pcs = this.hayAyudantes() ? this.pcs : [];
    repintar(this.ayud, pcs.length ? el("div", { class: "lista-filas" }, pcs.map(p => {
      const ahora = Date.now() / 1000 - p.visto < AYUDANTE_EN_LINEA_S;
      return el("div", { class: "fila-item" }, orbe("monitor", ahora ? "" : "gris"),
        el("div", { class: "fila-item-txt" }, p.nombre ? el("b", { "data-no-tr": "" }, p.nombre) : el("b", {}, "PC sin nombre"),
          el("span", { class: "muted peq" }, ahora ? "Conectada ahora" : `Última vez: ${haceTxt(p.visto)}`)),
        p.pausada ? el("span", { class: "pill aviso" }, "En pausa") : ahora ? el("span", { class: "pill ok" }, "Ahora") : null);
    })) : null);
    // sin datos la tarjeta queda vacia y no se ve
    this.ayud.closest(".tarjeta").classList.toggle("oculto", !pcs.length);
  },
  async respaldar(estado = this.respEstado) {
    const r = await Respaldos.trabajar({ estado }, "Creando el respaldo...", "El servidor sigue prendido.", { tipo: "respaldo_ahora" }, "Respaldo creado.");
    if (r && r.ok) await Respaldos.leer().then(() => this.pintar()).catch(() => {});
  }
};
