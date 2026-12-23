/* Ajustes > Personalizar: fondo y forma, menu, tarjetas de Inicio, franja de abajo, barra de arriba, y guardar o traer todo en un
   archivo. Lo que se guarda lo lleva personalizar.js (gustos), apariencia.js y tarjetas.js. Todo es de esta PC: al servidor no le llega nada. */
"use strict";

const FONDO_MAX_PX = 1920, FONDO_MAX_BYTES = 2 * 1024 * 1024, ARCHIVO_GUSTOS_MAX = 4 * 1024 * 1024;
const CLAVES_APARIENCIA_ARCHIVO = ["tema", "idioma", "acento", "letra", "espacio", "aero", "estilo"];
const GUARDADO_GUSTOS = ["tema", "idioma", "acento", "letra", "espacio", "aero", "estilo", "inicioTarjetas", "gustos", "fondoImagen"];

// un grupo de botones que elige UNA opcion de los gustos
function segGustos(clave, etiqueta) {
  const caja = el("div", { class: "segmentos" + (OPCIONES_GUSTOS[clave].length > 2 ? " varios" : ""), role: "group", "aria-label": etiqueta, "data-clave": clave },
    OPCIONES_GUSTOS[clave].map(([v, t]) => el("button", { type: "button", class: "segmento", "data-valor": v, onclick: () => Gustos.poner({ [clave]: v }) }, t)));
  const marcar = () => {
    marcarUno(caja, caja.querySelector(`[data-valor=${Gustos.de(clave) === "imagen" && !Gustos.imagen() ? "cielo" : Gustos.de(clave)}]`));
    const img = caja.querySelector("[data-valor=imagen]");
    if (img) { img.disabled = !Gustos.imagen(); img.title = img.disabled ? tr("Primero elige una imagen, abajo.") : ""; }
  };
  Gustos.alCambiar.push(marcar); marcar();
  return control(etiqueta, caja, "div");
}
// "Volver a como venía" de una parte: se apaga cuando ya esta como venia
function volverGustos(esNormal, volver, texto = "Volver a como venía") {
  const b = boton(texto, "deshacer", "gris", async () => { if (await volver() !== false) decir(tr("Listo: como venía.")); });
  const marcar = () => { b.disabled = esNormal(); };
  Gustos.alCambiar.push(marcar); marcar();
  return b;
}
// elegir un archivo de esta PC: un boton de la app (el del sistema sale en otro idioma). `alElegir(archivo, boton)`; los errores van junto al boton
function campoArchivo(accept, texto, icono, alElegir) {
  const entrada = el("input", { type: "file", accept, class: "oculto", tabindex: "-1", "aria-hidden": "true" });
  const b = boton(texto, icono, "gris", () => entrada.click());
  entrada.addEventListener("change", () => { const f = entrada.files[0]; entrada.value = ""; if (f) alElegir(f, b); });
  b.entrada = entrada;
  return [b, entrada];
}
// una fila de una lista que se ordena: interruptor, icono, nombre y (si se mueve) sus flechas
const filaGusto = (id, icono, nombre, ver, flechas, clase) => el("li", { class: ("fila-item " + (clase || "")).trim(), "data-id": id }, ver,
  icono ? orbe(icono, "gris") : null, el("div", { class: "fila-item-txt" }, el("span", {}, nombre)), flechas);
function interruptorGusto(si, etiqueta, alCambiar) {
  const i = interruptor(si, { "aria-label": etiqueta });
  i.addEventListener("change", () => alCambiar(i.checked));
  return i;
}

const PiezasPersonalizar = {
  piezas() {
    return {
      colores: { titulo: "Colores", nodos: panelColores(), cargar: async () => Previas.pedir() },
      formas: { titulo: "Botones, tarjetas y letra", nodos: panelFormas() },
      fondo: { titulo: "Fondo y movimiento", nodos: this.fondo() },
      menu: { titulo: "Menú", nodos: this.menu() },
      tarjetas: { titulo: "Tarjetas", nodos: this.tarjetas(), cargar: async () => Previas.pedir() },
      botones: { titulo: "Tus botones", clase: "solo-dueno", nodos: Botones.panel(), cargar: () => Botones.cargar() },
      franja: { titulo: "Franja de abajo", nodos: this.franja() },
      barra: { titulo: "Barra de arriba", nodos: this.barra() },
      copia: { titulo: "Guardar y traer", nodos: this.copia() }
    };
  },
  // ---------------------------------------------------------- fondo, esquinas, movimiento y ancho
  fondo() {
    const archivo = campoArchivo("image/png,image/jpeg,image/webp,image/gif,image/bmp", "Elegir imagen", "carpeta", (f, b) => this.ponerImagen(f, b));
    const quitar = botonIco("x", "gris mini", "Quitar la imagen", () => { Gustos.quitarImagen(); decir(tr("Imagen quitada.")); });
    const marcar = () => quitar.classList.toggle("oculto", !Gustos.imagen());
    Gustos.alCambiar.push(marcar); marcar();
    return [el("div", { class: "ajustes-rejilla" }, segGustos("fondo", "Fondo"),
        el("div", { class: "ctl" }, el("span", { class: "ctl-etq" }, el("span", {}, el("b", {}, "Imagen de fondo"), el("span", { class: "muted peq" }, "Hasta 2 MB. Se queda en esta PC."))),
          el("span", { class: "ctl-valor" }, quitar, ...archivo)),
        segGustos("movimiento", "Movimiento"), segGustos("ancho", "Ancho del contenido")),
      el("p", { class: "muted peq" }, "Menos movimiento apaga las animaciones, igual que en tu sistema."),
      pieGustos(volverGustos(() => Gustos.esNormal("fondo"), () => Gustos.volver("fondo")))];
  },
  async ponerImagen(f, campo) {
    try { Gustos.ponerImagen(await leerImagenFondo(f)); quitarError(campo); aviso("Imagen de fondo puesta."); }
    catch (e) { errorCampo(campo, e.name === "QuotaExceededError" ? tr("No queda lugar en esta PC para esa imagen. Prueba con una más chica.") : e.message); }
  },
  // ---------------------------------------------------------- menu
  menu() {
    const ayuda = interruptorGusto(true, "Ayuda en el menú", si => Gustos.poner({ menuOcultas: si ? Gustos.de("menuOcultas").filter(i => i !== "ayuda") : [...Gustos.de("menuOcultas"), "ayuda"] }));
    const filas = el("ul", { class: "lista-filas lista-orden lista-gustos" });
    const pintar = () => {
      const orden = Gustos.menuOrden(), ocultas = Gustos.de("menuOcultas");
      ayuda.checked = !ocultas.includes("ayuda");
      vaciar(filas, orden.map((id, i) => {
        const [, icono, nombre, clase] = SECCIONES.find(s => s && s[0] === id);
        const ver = interruptorGusto(!ocultas.includes(id), `${tr("Mostrar en el menú")}: ${tr(nombre)}`,
          si => Gustos.poner({ menuOcultas: si ? ocultas.filter(x => x !== id) : [...ocultas, id] }));
        return filaGusto(id, icono, nombre, ver, moverFila(orden, i, nombre, nueva => Gustos.poner({ menuOrden: nueva })), clase);
      }));
    };
    Gustos.alCambiar.push(pintar); pintar();
    return [el("div", { class: "ajustes-rejilla" }, segGustos("menuNombres", "Nombre al lado del icono"), control("Ayuda en el menú", ayuda)), filas,
      el("p", { class: "muted peq" }, "Inicio va siempre arriba, y Ayuda y Ajustes abajo. Lo que ocultes se sigue encontrando con Buscar."),
      pieGustos(volverGustos(() => Gustos.esNormal("menu"), () => Gustos.volver("menu")))];
  },
  // ---------------------------------------------------------- tarjetas de Inicio
  tarjetas() {
    const filas = editorTarjetas(() => Tarjetas.paraEditar(), d => Tarjetas.editado(d));
    Gustos.alCambiar.push(() => filas.pintar());
    return el("div", { class: "editor" }, Previas.crear("Así queda Inicio. Tu servidor va siempre arriba. Los avisos salen solos cuando hacen falta."), el("div", { class: "columna" }, filas,
      pieGustos(volverGustos(() => Tarjetas.esNormal(), () => Tarjetas.volver()), boton("Ver Inicio", "inicio", "gris", () => irA("inicio")))));
  },
  // ---------------------------------------------------------- franja de abajo
  franja() {
    const filas = el("ul", { class: "lista-filas lista-orden lista-gustos" });
    const pintar = () => {
      const orden = Gustos.franjaOrden(), ocultas = Gustos.de("franjaOcultas"), solo = orden.filter(i => !ocultas.includes(i));
      vaciar(filas, orden.map((id, i) => {
        const [, icono, nombre] = FRANJA_PIEZAS.find(p => p[0] === id);
        const ver = interruptorGusto(!ocultas.includes(id), `${tr("Mostrar abajo")}: ${tr(nombre)}`,
          si => Gustos.poner({ franjaOcultas: si ? ocultas.filter(x => x !== id) : [...ocultas, id] }));
        if (solo.length === 1 && solo[0] === id) { ver.disabled = true; ver.title = tr("Siempre queda al menos uno."); }
        return filaGusto(id, icono, nombre, ver, moverFila(orden, i, nombre, nueva => Gustos.poner({ franjaOrden: nueva })));
      }));
    };
    Gustos.alCambiar.push(pintar); pintar();
    return [filas, el("p", { class: "muted peq" }, "Siempre queda al menos uno. Los avisos (calor, se duerme, sin conexión) salen siempre."),
      pieGustos(volverGustos(() => Gustos.esNormal("franja"), () => Gustos.volver("franja")))];
  },
  // ---------------------------------------------------------- barra de arriba
  barra() {
    const filas = el("ul", { class: "lista-filas lista-gustos" });
    const pintar = () => {
      const ocultos = Gustos.de("barraOcultas");
      vaciar(filas, BARRA_PIEZAS.map(([id, , nombre]) => filaGusto(id, null, nombre, interruptorGusto(!ocultos.includes(id), `${tr("Mostrar arriba")}: ${tr(nombre)}`,
        si => Gustos.poner({ barraOcultas: si ? ocultos.filter(x => x !== id) : [...ocultos, id] })))));
    };
    Gustos.alCambiar.push(pintar); pintar();
    return [filas, el("p", { class: "muted peq" }, "El título siempre se ve. Sin Buscar, se abre igual con Ctrl+K."),
      pieGustos(volverGustos(() => Gustos.esNormal("barra"), () => Gustos.volver("barra")))];
  },
  // ---------------------------------------------------------- guardar, traer y volver todo
  copia() {
    const archivo = campoArchivo(".json,application/json", "Elegir archivo", "carpeta", (f, b) => this.traer(f, b));
    const todo = volverGustos(() => Apariencia.esNormal() && Tarjetas.esNormal() && Object.keys(PARTES_GUSTOS).every(p => Gustos.esNormal(p)), () => this.volverTodo(), "Volver todo a como venía");
    return [el("p", { class: "muted" }, "Guarda tus gustos en un archivo y tráelos en otra PC. El archivo queda en tu carpeta de Descargas."),
      el("div", { class: "ajustes-rejilla" }, el("div", { class: "ctl ancho" }, el("span", { class: "ctl-etq" }, el("span", {}, el("b", {}, "Traer de otra PC"),
        el("span", { class: "muted peq" }, "Elige el archivo que guardaste. Si algo no está bien, no cambio nada."))), el("span", { class: "ctl-valor" }, ...archivo))),
      pieGustos(todo, boton("Guardar en un archivo", "descarga", "", () => this.guardar()))];
  },
  async volverTodo() {
    if (!await confirmar("Volver todo a como venía", "Los colores, el fondo, el menú, Inicio y las barras vuelven a como venían. El tema y el idioma se quedan.", false, "Volver a como venía")) return false;
    Tarjetas.volver();
    for (const p of Object.keys(PARTES_GUSTOS)) Gustos.volver(p);
    Apariencia.volver();
    aviso("Listo: todo está como venía.");
  },
  datos() {
    const img = Gustos.imagen();
    return { blockhost: "personalizacion", version: 1,
      apariencia: { tema: document.body.classList.contains("oscuro") ? "oscuro" : "claro", idioma: IDIOMAS.preferido, ...Object.fromEntries(Object.keys(Apariencia.normal).map(c => [c, Apariencia.de(c)])) },
      inicio: Tarjetas.leer(), gustos: Gustos.distintos(Gustos.todos()), ...(img ? { imagen: img } : {}) };
  },
  async guardar() {
    try {
      const r = await api("/api/gustos/guardar", { datos: this.datos() });
      if (r.error) throw new Error(r.error);
      aviso(`${tr("Guardado en tu carpeta de Descargas")}: ${r.archivo}`);
    } catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
  },
  async traer(f, campo) {
    let d;
    try {
      if (f.size > ARCHIVO_GUSTOS_MAX) throw new Error(tr("Ese archivo es muy grande para ser una personalización."));
      try { d = JSON.parse(await f.text()); } catch { throw new Error(tr("Ese archivo no es una personalización de BlockHost.")); }
      const mal = problemasArchivoGustos(d);
      if (mal.length) throw new Error(`${tr("No cambié nada")}: ${mal.slice(0, 3).map(tr).join(" ")}`);
      if (Object.hasOwn(d, "imagen") && !await imagenSeAbre(d.imagen)) throw new Error(`${tr("No cambié nada")}: ${tr("La imagen de fondo no es una imagen.")}`);
      const idioma = ponerArchivoGustos(d);
      quitarError(campo);
      if (idioma !== IDIOMAS.preferido) { sessionStorage.setItem("avisoGustos", "1"); return IDIOMAS.cambiar(idioma); }
      aviso("Listo: trajiste tu personalización.");
    } catch (e) { errorCampo(campo, e.name === "QuotaExceededError" ? tr("No queda lugar en esta PC. No cambié nada.") : e.message); }
  }
};

// La imagen se lee aqui, en esta PC: se abre (si no es una imagen de verdad, falla), se reduce y se guarda como webp o jpeg
async function leerImagenFondo(f) {
  if (!/^image\//.test(f.type)) throw new Error(tr("Ese archivo no es una imagen. Elige una foto o un dibujo."));
  if (f.size > FONDO_MAX_BYTES) throw new Error(tr("La imagen pesa más de 2 MB. Elige una más liviana."));
  let bmp;
  try { bmp = await createImageBitmap(f); } catch { throw new Error(tr("No se pudo abrir esa imagen. Prueba con otra.")); }
  const escala = Math.min(1, FONDO_MAX_PX / Math.max(bmp.width, bmp.height)), lienzo = document.createElement("canvas");
  lienzo.width = Math.max(1, Math.round(bmp.width * escala)); lienzo.height = Math.max(1, Math.round(bmp.height * escala));
  lienzo.getContext("2d").drawImage(bmp, 0, 0, lienzo.width, lienzo.height);
  bmp.close();
  for (const [tipo, calidad] of [["image/webp", .85], ["image/jpeg", .82], ["image/jpeg", .6]]) {
    const url = lienzo.toDataURL(tipo, calidad);
    if (url.startsWith(`data:${tipo};`) && url.length <= IMAGEN_MAX) return url;
  }
  throw new Error(tr("La imagen quedó muy grande. Prueba con una más chica."));
}

// que una imagen traida en un archivo se abra de verdad (no basta con que lo parezca)
async function imagenSeAbre(url) {
  try {
    const bytes = Uint8Array.from(atob(url.slice(url.indexOf(",") + 1)), c => c.charCodeAt(0));
    const bmp = await createImageBitmap(new Blob([bytes], { type: url.slice(5, url.indexOf(";")) }));
    bmp.close();
    return true;
  } catch { return false; }
}

// lo que esta mal en un archivo traido de afuera. Todo o nada: si algo esta mal no se cambia nada
function problemasArchivoGustos(d) {
  if (!d || typeof d !== "object" || Array.isArray(d) || d.blockhost !== "personalizacion") return ["Ese archivo no es una personalización de BlockHost."];
  if (d.version !== 1) return ["Ese archivo es de otra versión de BlockHost."];
  const mal = Object.keys(d).filter(k => !["blockhost", "version", "apariencia", "inicio", "gustos", "imagen"].includes(k)).map(k => `Trae algo que BlockHost no conoce: ${k.slice(0, 40)}.`);
  const a = Object.hasOwn(d, "apariencia") ? d.apariencia : {};
  if (!a || typeof a !== "object" || Array.isArray(a)) mal.push("Lo de los colores y la letra no se puede leer.");
  else {
    mal.push(...Object.keys(a).filter(k => !CLAVES_APARIENCIA_ARCHIVO.includes(k)).map(k => `Trae algo que BlockHost no conoce: ${k.slice(0, 40)}.`));
    if (Object.hasOwn(a, "tema") && !["oscuro", "claro"].includes(a.tema)) mal.push("El tema no es Oscuro ni Claro.");
    if (Object.hasOwn(a, "idioma") && !["auto", ...Object.keys(IDIOMAS.nombres)].includes(a.idioma)) mal.push("El idioma no es ninguno de los que hay.");
    for (const c of Object.keys(OPCIONES_APARIENCIA)) if (Object.hasOwn(a, c) && !OPCIONES_APARIENCIA[c].some(([v]) => v === a[c])) mal.push("Un color, la letra, el espacio o el brillo no es ninguno de los que hay.");
  }
  if (Object.hasOwn(d, "inicio")) mal.push(...Tarjetas.problemas(d.inicio));
  if (Object.hasOwn(d, "gustos")) mal.push(...Gustos.problemas(d.gustos));
  if (Object.hasOwn(d, "imagen") && !(typeof d.imagen === "string" && d.imagen.length <= IMAGEN_MAX && IMAGEN_FONDO.test(d.imagen))) mal.push("La imagen de fondo no es una imagen.");
  if (d.gustos && d.gustos.fondo === "imagen" && !Object.hasOwn(d, "imagen")) mal.push("Pide una imagen de fondo, pero no la trae.");
  return [...new Set(mal)];
}
// pone todo lo del archivo (ya revisado); lo que no trae queda como venia. Si no cabe, deja todo como estaba. Devuelve el idioma
function ponerArchivoGustos(d) {
  const antes = Object.fromEntries(GUARDADO_GUSTOS.map(k => [k, localStorage.getItem(k)]));
  const a = d.apariencia || {}, poner = (k, v, normal) => { if (v === undefined || v === normal) localStorage.removeItem(k); else localStorage.setItem(k, v); };
  try {
    poner("tema", a.tema || "oscuro");
    for (const c of Object.keys(Apariencia.normal)) poner(c, a[c], Apariencia.normal[c]);
    poner("inicioTarjetas", d.inicio ? JSON.stringify(d.inicio) : undefined);
    const gustos = d.gustos && Gustos.distintos(d.gustos);
    poner("gustos", gustos && Object.keys(gustos).length ? JSON.stringify(gustos) : undefined);
    poner("fondoImagen", d.imagen);
  } catch (e) {
    for (const [k, v] of Object.entries(antes)) if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v);
    throw e;
  }
  aplicarTema(localStorage.getItem("tema"));
  Apariencia.aplicar(); Tarjetas.acomodar(); Gustos.aplicar();
  return a.idioma || "auto";
}
// el aviso de un archivo que cambio el idioma: se dice al volver a abrir
if (sessionStorage.getItem("avisoGustos")) { sessionStorage.removeItem("avisoGustos"); setTimeout(() => aviso("Listo: trajiste tu personalización."), 0); }
