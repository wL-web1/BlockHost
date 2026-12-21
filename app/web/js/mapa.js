/* Donde va cada cosa. De aqui salen el menu, los grupos de Ajustes y de Servidor, y los atajos a lo que cambio de lugar */
"use strict";

// (id, icono, nombre, clase). Un hueco (null) separa lo del servidor de lo de la app
const SECCIONES = [
  ["inicio", "inicio", "Inicio"],
  ["jugadores", "jugadores", "Jugadores"],
  ["mundo", "red", "Mundo"],
  ["contenido", "cubo", "Contenido"],
  ["deshacer", "guardar", "Respaldos"],
  ["servidor", "servidor", "Servidor"],
  ["ayudantes", "llave", "Ayudantes", "solo-dueno"],
  null,
  ["ayuda", "ayuda", "Ayuda"],
  ["ajustes", "engranaje", "Ajustes"]];

// seccion -> (id, icono, nombre, que hay, piezas). Cada pieza la arma su pagina (servidor.js, ajustes.js)
const GRUPOS = {
  servidor: [
    ["version", "reiniciar", "Versión y tipo", "Cambiarla, crear otro servidor o traer uno", ["version", "loader"]],
    ["memoria", "ram", "Memoria y rendimiento", "Cuánta usa Minecraft y cómo va", ["ram", "distancias", "rendimiento"]],
    ["horarios", "reloj", "Horarios y descanso", "Reiniciar, prender y apagar solo", ["horarios", "dormido"]],
    ["identidad", "varita", "Nombre, mensaje e imagen", "Cómo se ve en la lista de Minecraft", ["identidad", "chat"]],
    ["pc", "monitor", "La PC del servidor", "Cuándo prende, descansa o se apaga", ["pc", "energia", "password"]],
    ["todos", "lista", "Todos los ajustes", "Cada uno de Minecraft, con buscador", ["todos"]],
    ["archivos", "carpeta", "Archivos", "Los de configuración, para cambiarlos a mano", ["archivos"]],
    ["consola", "consola", "Consola", "Escribir comandos", []]],
  ajustes: [
    ["apariencia", "sol", "Apariencia e idioma", "Colores, letra, tarjetas e idioma", ["apariencia"]],
    ["avisos", "campana", "Avisos", "En Discord o en esta PC", ["avisos"]],
    ["seguridad", "seguridad", "Seguridad", "Revisión y bloqueo con PIN", ["seguridad"]],
    ["sesion", "enlace", "Conexión", "A qué servidor entras y actualizar BlockHost", ["sesion"]]]
};

// nombres de antes -> donde esta ahora. Los usan los botones "Arreglar", el lugar guardado y las PCs con otra version
const ATAJOS = {
  mods: "contenido/mods", texturas: "contenido/texturas", mundos: "mundo/mundos", "contenido/mundos": "mundo/mundos",
  tareas: "servidor/rendimiento", rendimiento: "servidor/rendimiento", seguridad: "ajustes/seguridad",
  proyecto: "inicio", respaldos: "deshacer", invitar: "jugadores/invitar", "invitar/pc": "jugadores/invitar/pc", "invitar/celular": "jugadores/invitar/celular",
  "ajustes/mundo": "mundo/reglas", "ajustes/bedrock": "jugadores/invitar/celular", "ajustes/otras": "ayudantes", "ajustes/crear": "servidor/version", "ajustes/recorrido": "ayuda",
  ...Object.fromEntries(["version", "ram", "loader", "rendimiento", "horarios", "dormido", "pc", "energia", "todos", "chat"].map(p => ["ajustes/" + p, "servidor/" + p])) };
const resolver = nombre => { const n = String(nombre || "inicio"); return (Object.hasOwn(ATAJOS, n) ? ATAJOS[n] : n).split("/"); };

const TITULOS = { ...Object.fromEntries(SECCIONES.filter(Boolean).map(([id, , nombre]) => [id, nombre])), consola: "Consola", instalar: "Crear servidor" };

$("#menu").append(...SECCIONES.map(s => s ? el("button", { type: "button", "data-pag": s[0], "data-ico": s[1], class: s[3] || "", "aria-label": s[2] },
  el("span", { class: "tip", "aria-hidden": "true" }, s[2])) : el("span", { class: "espacio" })));
