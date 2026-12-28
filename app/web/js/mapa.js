/* Donde va cada cosa. De aqui salen el menu, los grupos de Ajustes y los atajos a lo que cambio de lugar (ya no hay seccion Servidor) */
"use strict";

// (id, icono, nombre, clase). Un hueco (null) separa lo del servidor de lo de la app
const SECCIONES = [
  ["inicio", "inicio", "Inicio"],
  ["jugadores", "jugadores", "Jugadores"],
  ["mundo", "red", "Mundo"],
  ["contenido", "cubo", "Contenido"],
  ["deshacer", "guardar", "Respaldos"],
  ["consola", "consola", "Consola", "pide-consola"],
  ["ayudantes", "llave", "Ayudantes", "solo-dueno"],
  null,
  ["ayuda", "ayuda", "Ayuda"],
  ["ajustes", "engranaje", "Ajustes"]];

// seccion -> (id, icono, nombre, que hay, piezas). Cada pieza la arma ajustes.js; las del servidor de Minecraft vienen de servidor.js,
// que ya no es una seccion: solo arma esas piezas. Todo lo que se ajusta esta en Ajustes, de 4 a 9 cosas por grupo
const GRUPOS = {
  ajustes: [
    ["apariencia", "pincel", "Personalizar", "Temas, colores, formas, Inicio, menú y sonidos", ["letra", "colores", "formas", "fondo", "tarjetas", "botones", "barras", "sonidos", "temas"]],
    ["version", "servidor", "Servidor de Minecraft", "Versión, nombre e imagen", ["version", "identidad", "chat"]],
    ["juego", "juego", "Juego y mundo", "Dificultad, modo de juego y reglas", ["reglas"]],
    ["memoria", "ram", "Rendimiento y horarios", "Memoria y cuándo se reinicia o duerme", ["ram", "horarios", "dormido"]],
    ["pc", "monitor", "La PC y la conexión", "Cuándo prende, energía y a qué servidor entras", ["pc", "cerrar", "energia", "password", "sesion"]],
    ["avisos", "campana", "Avisos y seguridad", "En Discord o en esta PC, revisión y PIN", ["avisos", "seguridad"]],
    // lo tecnico: aqui y en ningun otro lado. Como se ve BlockDeck va entero en Personalizar, nunca aqui
    ["avanzado", "engranaje", "Avanzado", "Lo técnico del servidor y de la PC", ["loader", "distancias", "todos", "archivos", "rendimiento"]],
    ["acerca", "info", "Acerca de BlockDeck", "Versión, actualizaciones y novedades", ["acerca"]]]
};

// un grupo con mucho dentro se parte en pestanas: grupo -> (id, nombre, piezas)
const PESTANAS_GRUPO = {
  apariencia: [["gusto-temas", "Temas", ["temas"]], ["gusto-colores", "Colores y letra", ["letra", "colores"]], ["gusto-formas", "Formas y fondo", ["formas", "fondo"]],
    ["gusto-inicio", "Inicio", ["tarjetas", "botones"]], ["gusto-barras", "Menú y barras", ["barras"]], ["gusto-sonidos", "Sonidos", ["sonidos"]]],
  avanzado: [["avz-servidor", "Servidor", ["loader", "distancias", "todos"]], ["avz-archivos", "Archivos", ["archivos"]], ["avz-pc", "La PC", ["rendimiento"]]]
};

// nombres de antes -> donde esta ahora. Los usan los botones "Arreglar", el lugar guardado y las PCs con otra version
const ATAJOS = {
  mods: "contenido/mods", texturas: "contenido/texturas", mundos: "mundo/mundos", "contenido/mundos": "mundo/mundos",
  tareas: "ajustes/rendimiento", rendimiento: "ajustes/rendimiento", seguridad: "ajustes/seguridad", servidor: "ajustes", "mundo/reglas": "ajustes/reglas",
  "servidor/consola": "consola", "servidor/identidad": "ajustes/identidad", "servidor/distancias": "ajustes/distancias", "servidor/password": "ajustes/password", "servidor/archivos": "ajustes/archivos",
  "servidor/memoria": "ajustes/memoria", "servidor/horarios": "ajustes/horarios", "servidor/version": "ajustes/version", "servidor/pc": "ajustes/pc",
  proyecto: "inicio", respaldos: "deshacer", invitar: "jugadores/invitar", "invitar/pc": "jugadores/invitar/pc", "invitar/celular": "jugadores/invitar/celular",
  "ajustes/menu": "ajustes/barras", "ajustes/barra": "ajustes/barras", "ajustes/franja": "ajustes/barras", "ajustes/copia": "ajustes/temas",
  "ajustes/mundo": "ajustes/reglas", "ajustes/bedrock": "jugadores/invitar/celular", "ajustes/otras": "ayudantes", "ajustes/crear": "ajustes/version", "ajustes/recorrido": "ayuda",
  ...Object.fromEntries(["ram", "loader", "rendimiento", "dormido", "energia", "todos", "chat"].map(p => ["servidor/" + p, "ajustes/" + p])) };
const resolver = nombre => { const n = String(nombre || "inicio"); return (Object.hasOwn(ATAJOS, n) ? ATAJOS[n] : n).split("/"); };

const TITULOS = { ...Object.fromEntries(SECCIONES.filter(Boolean).map(([id, , nombre]) => [id, nombre])), instalar: "Crear servidor" };

$("#menu").append(...SECCIONES.map(s => s ? el("button", { type: "button", "data-pag": s[0], "data-ico": s[1], class: s[3] || "", "aria-label": s[2] },
  el("span", { class: "tip", "aria-hidden": "true" }, s[2])) : el("span", { class: "espacio" })));
// el orden y lo oculto de cada PC (js/personalizar.js)
Gustos.aplicarCuerpo();
Piezas.migrar();
Piezas.aplicarBarra();
Gustos.aplicarMenu();
Gustos.recordar();
