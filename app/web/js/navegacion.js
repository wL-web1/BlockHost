/* Paginas del menu: definir(), irA() y el refresco */
"use strict";

// ------------------------------------------------------------ navegacion y refresco
const PAGINAS = {};
// el puerto del servidor que se maneja; el de siempre si todavia no se sabe
const puertoJuego = () => ((((ultimoEstado || {}).minecraft || {}).propiedades || {})["server-port"]) || "25565";
let actual = "inicio", reloj = null, ultimoEstado = null, ultimosJugadores = null;
const TITULOS = { inicio: "Inicio", jugadores: "Jugadores", contenido: "Contenido", deshacer: "Respaldos", consola: "Consola", ajustes: "Ajustes", instalar: "Crear servidor", ayuda: "Ayuda", invitar: "Invitar amigos" };
// nombres viejos de paginas -> [seccion, pestana o categoria]
const ALIAS = { mods: ["contenido", "mods"], texturas: ["contenido", "texturas"], mundos: ["contenido", "mundos"],
  tareas: ["ajustes", "rendimiento"], rendimiento: ["ajustes", "rendimiento"], seguridad: ["ajustes", "seguridad"],
  proyecto: ["inicio"], respaldos: ["deshacer"] };
const resolver = nombre => ALIAS[nombre] || String(nombre || "inicio").split("/");
function irA(nombre) {
  let [sec, sub] = resolver(nombre);
  if (!PAGINAS[sec]) sec = "inicio";
  const cambio = sec !== actual;
  actual = sec;
  if (sub && PAGINAS[sec].abrir) PAGINAS[sec].abrir(sub, true);
  document.querySelectorAll("#menu button[data-pag]").forEach(b => { const si = b.dataset.pag === sec; b.classList.toggle("activo", si); if (si) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  titular(TITULOS[sec]);
  document.querySelectorAll(".pagina").forEach(p => p.classList.toggle("visible", p.id === "pag-" + sec));
  if (cambio) { $(".contenido").scrollTop = 0; CargaMala.quitar(); }
  if (document.activeElement !== document.body && !document.activeElement.checkVisibility()) ponerFoco($("#tituloPag"));      // el boton que trajo aqui ya no se ve
  programar();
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
// lee la pagina de ahora (y otra vez cada tanto); la promesa termina con la primera lectura
async function programar() {
  clearTimeout(reloj);
  const p = PAGINAS[actual];
  if (!p || !p.cargar || !sesionActiva) return;
  const ciclo = async () => {
    if (!p.pausado) {
      let error = null;
      try { await p.cargar(); } catch (e) { error = e; }
      if (actual !== p.nombre) return;       // ya se fue a otra pagina
      if (error) CargaMala.avisar(error); else CargaMala.quitar();
    }
    const t = typeof p.cada === "function" ? p.cada() : p.cada;
    if (t && sesionActiva) { clearTimeout(reloj); reloj = setTimeout(ciclo, t); }
  };
  await ciclo();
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
const subEncabezado = (sub, ...extra) => extra.length ? barraPag(el("span", { class: "espacio" }), ...extra) : null;
const encabezado = (titulo, sub, ...extra) => extra.length ? barraPag(el("span", { class: "espacio" }), ...extra) : null;
const botonInvitar = () => boton("Invitar amigos", "jugadores", "mini", () => irA("invitar"));
// agrupa lo secundario en un desplegable para que la pagina no se vea cargada
const masDetalles = (titulo, ...hijos) => el("details", { class: "mas-detalles" }, el("summary", {}, ico("flecha", "flechita"), titulo), el("div", { class: "mas-cuerpo" }, ...hijos));
async function jugadoresConocidos() {
  if (!ultimosJugadores) ultimosJugadores = await api("/api/jugadores");
  const j = ultimosJugadores;
  return { online: (j.conectados || []).map(c => c.nombre),
    todos: [...new Set([...(j.conectados || []).map(c => c.nombre), ...(j.estadisticas || []).map(s => s.nombre), ...(j.lista_blanca || [])])].sort((a, b) => a.localeCompare(b)) };
}
