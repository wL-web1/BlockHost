/* Paginas del menu: definir(), irA() y el refresco */
"use strict";

// ------------------------------------------------------------ navegacion y refresco
const PAGINAS = {};
// el puerto del servidor que se maneja; el de siempre si todavia no se sabe
const puertoJuego = () => ((((ultimoEstado || {}).minecraft || {}).propiedades || {})["server-port"]) || "25565";
let actual = "inicio", reloj = null, ultimoEstado = null, ultimosJugadores = null;
// Cambiar de seccion o de pestana sin ensenar nada a medias: primero se lee y despues se ensena. Mientras, se queda lo que habia.
// Lo que ya se leyo una vez sale al instante y se pone al dia ahi mismo. Cada pagina con partes dice cual toca con parte(), y mostrarParte() la pone.
const ESPERA_VISTA_MS = 350;          // si tarda mas, sale como vaya: quedarse en la de antes parece que el boton no sirvio
const espera = ms => new Promise(r => setTimeout(r, ms));
const enPantalla = p => p.raiz.classList.contains("visible");
const Vistas = {
  leidas: new Set(), turno: 0,
  clave() { const p = PAGINAS[actual]; return p.parte ? `${actual}/${p.parte()}` : actual; },
  olvidar(clave) { this.leidas.delete(clave); },
  // `alMostrar`: lo que necesita que ya se vea (el foco, bajar hasta algo). La promesa termina cuando ya se leyo y ya se ve
  async cambiar(alMostrar) {
    const turno = ++this.turno, p = PAGINAS[actual], clave = this.clave(), parte = p.parte ? p.parte() : "";
    const mostrar = () => { if (turno !== this.turno) return; mostrarVista(); if (alMostrar) alMostrar(); };          // ya se fue a otra: esa se ensena sola
    const sabida = !p.cargar || !sesionActiva || Arranque.puesto || this.leidas.has(clave);
    if (sabida) mostrar();
    const usadas = sabida || actual === "ajustes" ? null : new Set();          // en Ajustes se escribe: leer dos veces borraria lo escrito
    const lectura = Recientes.prestar(usadas, programar).then(bien => { if (bien && (p.parte ? p.parte() : "") === parte) this.leidas.add(clave); });          // si ya se fue a otra pestana, esta no se pinto
    if (!sabida) { await Promise.race([lectura, espera(ESPERA_VISTA_MS)]); mostrar(); }
    await lectura;
    if (usadas && usadas.size) this.alDia(usadas, turno);
  },
  // salio con lo reciente: si el servidor ya dice otra cosa, se pinta otra vez
  async alDia(usadas, turno) {
    const cambio = await Recientes.cambiaron(usadas).catch(() => null);
    if (cambio === false || turno !== this.turno) return;
    if (cambio) Recientes.prestar(new Set(), programar); else programar();          // no contesto: se pregunta sin lo reciente, y ahi sale el aviso
  }
};
// pone a la vista la seccion de ahora y la parte de ella que toca
function mostrarVista() {
  const p = PAGINAS[actual], cambio = !enPantalla(p);
  if (p.mostrarParte) p.mostrarParte();
  titular(TITULOS[actual]);          // tambien al abrir: Inicio ya esta a la vista
  if (cambio) {
    document.querySelectorAll(".pagina").forEach(x => x.classList.toggle("visible", x === p.raiz));
    $(".contenido").scrollTop = 0;
    if (sesionActiva) BarraSup.mirar();
  }
  if (document.activeElement !== document.body && !document.activeElement.checkVisibility()) ponerFoco($("#tituloPag"));      // el boton que trajo aqui ya no se ve
}
// `alMostrar`: lo que necesita que la seccion ya se vea, como poner el foco en ella
function irA(nombre, alMostrar) {
  let [sec, ...resto] = resolver(nombre);
  const sub = resto.join("/");
  if (!Object.hasOwn(PAGINAS, sec)) sec = "inicio";
  const cambio = sec !== actual;
  actual = sec;
  if (sub && PAGINAS[sec].abrir) PAGINAS[sec].abrir(sub, true);
  document.querySelectorAll("#menu button[data-pag]").forEach(b => { const si = b.dataset.pag === sec;
     b.classList.toggle("activo", si); if (si) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  if (cambio && PAGINAS[sec].alEntrar) PAGINAS[sec].alEntrar();
  if (cambio) CargaMala.quitar();
  const p = PAGINAS[sec];
  Vistas.cambiar(alMostrar).then(() => { if (p.llegar && actual === sec) p.llegar(); });
}
// La pagina no cargo: un solo aviso con Reintentar aunque se siga intentando, y se quita solo cuando vuelve a cargar.
const CargaMala = {
  aviso: null, mensaje: null,
  avisar(e) {
    if (e.message === "Sin sesion" || e.yaSeVe || e.message === this.mensaje) return;
    this.quitar();
    this.mensaje = e.message;
    this.aviso = aviso(e.message, "mal", () => { this.mensaje = null; return programar(); });
  },
  quitar() { this.mensaje = null; if (this.aviso) cerrarAviso(this.aviso); this.aviso = null; }
};
// lee la pagina de ahora (y otra vez cada tanto); la promesa termina con la primera lectura y dice si salio bien
async function programar() {
  clearTimeout(reloj);
  const p = PAGINAS[actual];
  if (!p || !p.cargar || !sesionActiva) return true;
  const ciclo = async () => {
    let error = null;
    if (!p.pausado) {
      try { await p.cargar(); } catch (e) { error = e; }
      if (actual !== p.nombre) return !error;       // ya se fue a otra pagina
      if (error) CargaMala.avisar(error); else CargaMala.quitar();
    }
    const t = typeof p.cada === "function" ? p.cada() : p.cada;
    if (t && sesionActiva) { clearTimeout(reloj); reloj = setTimeout(ciclo, t); }
    return !error;
  };
  return ciclo();
}
function definir(nombre, def) { def.nombre = nombre; PAGINAS[nombre] = def; def.raiz = $("#pag-" + nombre); }
// las crea app.js cuando ya cargaron todos los archivos: asi una pantalla puede usar funciones de cualquier otro
function crearPaginas() { for (const p of Object.values(PAGINAS)) p.crear(p.raiz); }
// reinicia una animacion de entrada (clase css) sobre un elemento
function animarEntrada(e, clase) {
  e.classList.remove("entra-der", "entra-izq", "entra-modal");
  void e.offsetWidth;
  e.classList.add(clase);
  e.addEventListener("animationend", () => e.classList.remove(clase), { once: true });
}
// fila de acciones arriba de una pagina (el titulo grande ya esta en la barra superior)
const barraPag = (...hijos) => el("div", { class: "barra-pag" }, ...hijos);
const botonInvitar = () => boton("Invitar amigos", "jugadores", "mini", () => irA("invitar"));
// agrupa lo secundario en un desplegable para que la pagina no se vea cargada
const masDetalles = (titulo, ...hijos) => el("details", { class: "mas-detalles" }, el("summary", {}, ico("flecha", "flechita"), titulo), el("div", { class: "mas-cuerpo" }, ...hijos));
// lo que se usa poco, plegado al final de su grupo: ya no hay modo experto que lo esconda
const masOpciones = (...hijos) => { const d = masDetalles("Más opciones", ...hijos); d.classList.add("mas-opciones"); return d; };
async function jugadoresConocidos() {
  if (!ultimosJugadores) ultimosJugadores = await api("/api/jugadores");
  const j = ultimosJugadores;
  return { online: (j.conectados || []).map(c => c.nombre),
    todos: [...new Set([...(j.conectados || []).map(c => c.nombre), ...(j.estadisticas || []).map(s => s.nombre), ...(j.lista_blanca || [])])].sort((a, b) => a.localeCompare(b)) };
}
