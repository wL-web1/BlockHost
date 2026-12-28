/* Recorrido de primera vez: senala cada boton de verdad y dice para que sirve. Se salta cuando se quiera y se repite desde Ayuda */
"use strict";

// lo que no se ve (sin permiso, sin servidor, ventana chica) se brinca
const PARADAS = [
  [".hero", "Tu servidor", "Aquí ves si está prendido, dormido o apagado, y desde cuándo."],
  [".hero .grupo-btn", "Prender y apagar", "Préndelo para jugar. Al apagarlo, el mundo se guarda solo."],
  ["#pag-inicio .tarjeta-entrar .lista-dirs, #pag-inicio .dir-principal, #pag-inicio .tarjeta:has(#btnInvitar) .vacio", "Cómo entrar", "Aquí está la dirección que tus amigos escriben en Minecraft."],
  ["#btnInvitar", "Invitar", "Copia la invitación y mándala. Si alguien no puede entrar, aquí ves por qué."],
  ["#menu [data-pag=jugadores]", "Jugadores", "Quién puede entrar, qué rol tiene y cómo invitar a alguien."],
  ["#menu [data-pag=mundo]", "Mundo", "Tus mundos, cuál se juega y sus datapacks."],
  ["#menu [data-pag=contenido]", "Contenido", "Aquí pones mods, plugins, modpacks y texturas."],
  ["#menu [data-pag=deshacer]", "Respaldos", "Si algo sale mal, vuelve a como estaba otro día."],
  ["#menu [data-pag=consola]", "Consola", "Escribe comandos y mira lo que pasa en el servidor, en vivo."],
  ["#menu [data-pag=ayudantes]", "Ayudantes", "Dale permiso a otra persona para que te ayude a manejarlo."],
  ["#menu [data-pag=ayuda]", "Ayuda", "Qué hacer cuando algo no funciona, y repetir este recorrido."],
  ["#menu [data-pag=ajustes]", "Ajustes", "La versión, la memoria, las reglas del juego y los avisos. Y casi todo se puede poner a tu gusto."],
];
const REC_VISTO = "recorridoVisto", REC_AIRE = 6, REC_MARGEN = 16;
const visible = selector => [...document.querySelectorAll(selector)].find(e => e.checkVisibility() && e.offsetWidth);

const Recorrido = {
  caja: null,
  primeraVez() {
    if (localStorage.getItem(REC_VISTO) || this.caja || actual !== "inicio" || ventanaAbierta() || !sesionActiva) return;
    this.abrir();
  },
  async empezar() {
    irA("inicio");
    await new Promise(r => setTimeout(r, 60));      // que Inicio ya este a la vista para poder medirlo
    this.abrir();
  },
  abrir() {
    this.paradas = PARADAS.filter(([donde]) => visible(donde));
    if (this.caja || !this.paradas.length) return;
    this.n = 0;
    this.marco = el("div", { class: "rec-marco" });
    this.texto = el("div", { "aria-live": "polite" });
    this.cuadros = el("span", { class: "rec-cuadros", "aria-hidden": "true" });
    this.atras = botonIco("volver", "gris", "Atrás", () => this.ir(this.n - 1));
    this.sigue = boton("Siguiente", null, "", () => this.ir(this.n + 1));
    this.saltar = boton("Saltar", null, "gris", () => this.cerrar());
    this.globo = el("section", { class: "rec-caja", role: "dialog", "aria-modal": "true", "aria-label": "Recorrido por BlockDeck" },
      this.texto, this.cuadros, el("div", { class: "rec-pie" }, this.saltar, el("span", { class: "espacio" }), this.atras, this.sigue));
    this.caja = el("div", { class: "recorrido", id: "recorrido", onkeydown: ev => this.tecla(ev) }, this.marco, this.globo);
    document.body.append(this.caja);
    $("#app").inert = $("#esquina").inert = true;
    // Inicio se repinta solo cada pocos segundos: el marco sigue al boton. Si se abre otra cosa (PIN, una pregunta), se quita
    this.reloj = setInterval(() => this.estorba() ? this.quitar() : this.colocar(), 300);
    this.alMover = () => this.colocar();
    this.tamano = new ResizeObserver(this.alMover);      // lo senalado crecio al llegar sus datos: el marco va con el en el mismo cuadro
    addEventListener("resize", this.alMover);
    this.ir(0);
    this.sigue.focus();
  },
  estorba() { return ventanaAbierta() || $("#app").classList.contains("oculto"); },
  ir(n) {
    if (n < 0) return;
    if (n >= this.paradas.length) return this.cerrar();
    this.n = n;
    const [donde, titulo, texto] = this.paradas[n], ultimo = n === this.paradas.length - 1, objeto = visible(donde);
    this.tamano.disconnect();
    if (objeto) { objeto.scrollIntoView({ block: "center" }); this.tamano.observe(objeto); }
    vaciar(this.texto, el("h2", {}, titulo), el("p", { class: "muted" }, texto), el("span", { class: "visualmente-oculto" }, `${n + 1} de ${this.paradas.length}`));
    vaciar(this.cuadros, this.paradas.map((_, i) => el("span", { class: i <= n ? "hecho" : "" })));
    vaciar(this.sigue, ultimo ? "Entendido" : "Siguiente");
    this.saltar.classList.toggle("oculto", ultimo);
    if (!n) this.sigue.focus();      // Atras se va a esconder: el foco no se pierde
    this.atras.classList.toggle("oculto", !n);
    this.colocar();
  },
  // el cuadro va donde quepa sin tapar lo que senala: al lado del menu, o abajo, arriba o a un lado de lo demas
  colocar() {
    const objeto = visible(this.paradas[this.n][0]);
    if (!objeto) return;
    const o = objeto.getBoundingClientRect(), w = this.globo.offsetWidth, h = this.globo.offsetHeight, sep = REC_AIRE + 12;
    const m = { left: o.left - REC_AIRE, top: o.top - REC_AIRE, width: o.width + 2 * REC_AIRE, height: o.height + 2 * REC_AIRE };
    for (const [k, v] of Object.entries(m)) this.marco.style[k] = v + "px";
    const enX = x => Math.max(REC_MARGEN, Math.min(x, innerWidth - w - REC_MARGEN)), enY = y => Math.max(REC_MARGEN, Math.min(y, innerHeight - h - REC_MARGEN));
    const lados = [[o.right + sep, enY(o.top)], [enX(o.left), o.bottom + sep], [enX(o.left), o.top - h - sep], [o.left - w - sep, enY(o.top)]];
    const cabe = ([x, y]) => x === enX(x) && y === enY(y);
    const [x, y] = lados.find(cabe) || [enX(innerWidth), enY(innerHeight)];
    this.globo.style.left = x + "px"; this.globo.style.top = y + "px";
  },
  tecla(ev) {
    if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); return this.cerrar(); }
    if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") return this.ir(this.n + (ev.key === "ArrowRight" ? 1 : -1));
    if (ev.key !== "Tab") return;
    const botones = [...this.globo.querySelectorAll("button")].filter(b => b.checkVisibility()), i = botones.indexOf(document.activeElement);
    ev.preventDefault();
    botones[(i + (ev.shiftKey ? -1 : 1) + botones.length) % botones.length].focus();
  },
  cerrar() { localStorage.setItem(REC_VISTO, "1"); this.quitar(); $("#menu [data-pag=inicio]").focus(); },
  quitar() {
    clearInterval(this.reloj); this.tamano.disconnect(); removeEventListener("resize", this.alMover);
    this.caja.remove(); this.caja = null;
    $("#esquina").inert = false;
    if (!ventanaAbierta()) $("#app").inert = false;
  },
};
