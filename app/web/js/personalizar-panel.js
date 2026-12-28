/* Ajustes > Personalizar: fondo y forma, menu, piezas de Inicio y de las barras. Lo que se guarda lo lleva personalizar.js (gustos), apariencia.js
   y piezas.js; los temas, temas.js. Todo es de esta PC: al servidor no le llega nada. Aqui tambien se revisan los archivos de la 1.6. */
"use strict";

const FONDO_MAX_PX = 1920, FONDO_MAX_BYTES = 2 * 1024 * 1024;
const CLAVES_APARIENCIA_ARCHIVO = ["tema", "idioma", "acento", "letra", "espacio", "aero", "estilo"];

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
// un boton que se apaga al tocarlo se llevaria el foco del teclado: pasa a Deshacer, que esta siempre arriba
function apagarSinPerderFoco(b, apagar) {
  const tenia = document.activeElement === b;
  b.disabled = apagar;
  if (tenia && apagar && CambiosGusto.barra) { CambiosGusto.pintar(); [CambiosGusto.btnAtras, CambiosGusto.btnAdelante].find(x => !x.disabled)?.focus(); }
}
// "Volver a como venía" de una parte: se apaga cuando ya esta como venia
function volverGustos(esNormal, volver, texto = "Volver a como venía") {
  const b = boton(texto, "deshacer", "gris", async () => { if (await volver() !== false) decir(tr("Listo: como venía.")); });
  const marcar = () => apagarSinPerderFoco(b, esNormal());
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
function interruptorGusto(si, etiqueta, alCambiar) {
  const i = interruptor(si, { "aria-label": etiqueta });
  i.addEventListener("change", () => alCambiar(i.checked));
  return i;
}

const PiezasPersonalizar = {
  piezas() {
    return {
      colores: { titulo: "Colores", nodos: panelColores(), cargar: async () => Previas.pedir() },
      formas: { titulo: "Botones, tarjetas e iconos", nodos: panelFormas(), cargar: async () => Previas.pedir() },
      fondo: { titulo: "Fondo y movimiento", nodos: this.fondo() },
      tarjetas: { nodos: this.tarjetas(), cargar: async () => Previas.pedir() },
      botones: { titulo: "Tus botones", clase: "solo-dueno", nodos: [Temas.cajaRevisar(), ...Botones.panel()], cargar: () => Botones.cargar() },
      barras: { nodos: this.barras(), cargar: async () => Previas.pedir() },
      sonidos: { nodos: PanelSonidos.crear() },
      temas: { nodos: Temas.panel(), cargar: async () => Temas.pintar() }
    };
  },
  // ---------------------------------------------------------- fondo, esquinas, movimiento y ancho
  fondo() {
    const archivo = campoArchivo("image/png,image/jpeg,image/webp,image/gif,image/bmp", "Elegir imagen", "carpeta", (f, b) => this.ponerImagen(f, b));
    const quitar = botonIco("x", "gris mini", "Quitar la imagen", () => { Gustos.quitarImagen(); archivo[0].focus(); decir(tr("Imagen quitada.")); });
    const marcar = () => quitar.classList.toggle("oculto", !Gustos.imagen());
    Gustos.alCambiar.push(marcar); marcar();
    return [el("div", { class: "ajustes-rejilla" }, segGustos("fondo", "Fondo"),
        el("div", { class: "ctl" }, el("span", { class: "ctl-etq" }, el("span", {}, el("b", {}, "Imagen de fondo"), el("span", { class: "muted peq" }, "Hasta 2 MB. Se queda en esta PC. Con una puesta puedes usar Tu imagen."))),
          el("span", { class: "ctl-valor" }, quitar, ...archivo)),
        segGustos("imagenModo", "Cómo se pone la imagen"), deslizador("velo"),
        segGustos("movimiento", "Movimiento"), segGustos("ancho", "Ancho del contenido")),
      el("p", { class: "muted peq" }, "Menos movimiento apaga las animaciones, igual que en tu sistema."),
      pieGustos(volverGustos(() => Gustos.esNormal("fondo"), () => Gustos.volver("fondo")))];
  },
  async ponerImagen(f, campo) {
    try { Gustos.ponerImagen(await leerImagenFondo(f)); quitarError(campo); aviso("Imagen de fondo puesta."); }
    catch (e) { errorCampo(campo, e.name === "QuotaExceededError" ? tr("No queda lugar en esta PC para esa imagen. Prueba con una más chica.") : e.message); }
  },
  // ---------------------------------------------------------- Inicio
  tarjetas() {
    return el("div", { class: "editor" }, Previas.crear("Toca una pieza para cambiarla.", { zonas: ["inicio"] }),
      el("div", { class: "columna" }, h3(0, 0, "Piezas de Inicio", el("span", { class: "acciones" }, EditorPiezas.botonAgregar("inicio"))), EditorPiezas.lista("inicio"),
        h3(0, 0, "Forma de Inicio"), el("div", { class: "columna apretada" }, segGustos("encabezado", "Cómo se ve tu servidor"), segGustos("enGrande", "Qué va en grande"), segGustos("dibujo", "Cómo se ve si está prendido"), segGustos("fotoTamano", "Tamaño de la foto"), segGustos("encabezadoLugar", "Dónde va tu servidor"),
          segGustos("comoEntrar", "Direcciones"), segGustos("medidas", "Procesador, memoria y disco"), segGustos("sepasLugar", "Avisos que solo informan")),
        masDetalles("Qué se ve en Inicio", this.partes()),
        pieGustos(volverGustos(() => Piezas.esNormal("inicio") && Gustos.esNormal("inicio"), () => { Piezas.volver("inicio"); Gustos.volver("inicio"); }), boton("Ver Inicio", "inicio", "gris", () => irA("inicio")))));
  },
  // un interruptor por cada parte de Inicio que se puede ocultar (opciones.js)
  partes() {
    const filas = LISTA_OPCIONES.partes.map(([id, nombre]) => {
      const i = interruptorGusto(true, nombre, si => { const o = Gustos.de("partesOcultas"); Gustos.poner({ partesOcultas: si ? o.filter(x => x !== id) : [...o, id] }); });
      i.dataset.parte = id;
      return [id, i, control(nombre, i)];
    });
    const marcar = () => { const o = Gustos.de("partesOcultas"); filas.forEach(([id, i]) => { i.checked = !o.includes(id); }); };
    Gustos.alCambiar.push(marcar); marcar();
    return el("div", { class: "columna apretada" }, filas.map(f => f[2]));
  },
  // ---------------------------------------------------------- menu, barra de arriba y franja de abajo
  barras() {
    const parte = (zona, titulo, ...extra) => el("section", { class: "tarjeta" }, h3(0, 0, titulo, zona === "menu" ? null : el("span", { class: "acciones" }, EditorPiezas.botonAgregar(zona))), ...extra, EditorPiezas.lista(zona));
    return el("div", { class: "editor" }, Previas.crear("Lo que ocultes se sigue encontrando con Buscar (Ctrl+K).", { zonas: ["menu", "arriba", "abajo"] }),
      el("div", { class: "columna" },
        parte("menu", "Menú", segGustos("menuLugar", "Dónde va"), segGustos("menuNombres", "Nombre junto al icono"), segGustos("versionLugar", "Número de versión")),
        parte("arriba", "Barra de arriba", el("p", { class: "muted peq" }, "Si no cabe todo, se esconde lo último.")), parte("abajo", "Franja de abajo"),
        pieGustos(volverGustos(() => Gustos.esNormal("menu") && Piezas.esNormal("arriba", "abajo"), () => { Gustos.volver("menu"); Piezas.volver("arriba", "abajo"); }))));
  },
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
const noConoce = claves => claves.map(k => `Trae algo que BlockDeck no conoce: ${k.slice(0, 40)}.`);
function problemasApariencia(a, claves) {
  if (!esObjeto(a)) return ["Lo de los colores y la letra no se puede leer."];
  const mal = noConoce(Object.keys(a).filter(k => !claves.includes(k)));
  for (const c of Object.keys(OPCIONES_APARIENCIA)) if (Object.hasOwn(a, c) && !OPCIONES_APARIENCIA[c].some(([v]) => v === a[c])) mal.push("Un color, la letra, el espacio o el brillo no es ninguno de los que hay.");
  return mal;
}
function problemasImagen(d) {
  const trae = Object.hasOwn(d, "imagen"), sirve = trae && typeof d.imagen === "string" && d.imagen.length <= IMAGEN_MAX && IMAGEN_FONDO.test(d.imagen);
  return [...(trae && !sirve ? ["La imagen de fondo no es una imagen."] : []), ...(d.gustos && d.gustos.fondo === "imagen" && !trae ? ["Pide una imagen de fondo, pero no la trae."] : [])];
}

// las tarjetas de Inicio de un archivo de la 1.6 o anterior (hoy son piezas)
function problemasTarjetasDeAntes(d) {
  const ids = ["pc", "entrar", "jugando", "respaldo", "botones", "pasos", "mundo", "ayudantes"];
  if (!esObjeto(d)) return ["Lo de las tarjetas de Inicio no se puede leer."];
  const mal = Object.keys(d).filter(k => !["orden", "ocultas", "anchos"].includes(k)).map(k => `Trae algo que BlockDeck no conoce: ${k.slice(0, 40)}.`);
  if (Object.hasOwn(d, "orden") && !listaDe(d.orden, ids)) mal.push("El orden de Inicio trae tarjetas que no existen.");
  if (Object.hasOwn(d, "ocultas") && !listaDe(d.ocultas, ids)) mal.push("Las tarjetas ocultas de Inicio no existen.");
  if (Object.hasOwn(d, "anchos") && !(esObjeto(d.anchos) && Object.entries(d.anchos).every(([k, v]) => ids.includes(k) && ["entera", "media"].includes(v)))) mal.push("El ancho de una tarjeta de Inicio no es Entera ni Mitad.");
  return mal;
}
// lo que esta mal en un archivo de la 1.6 ("personalizacion"). Todo o nada: si algo esta mal no se cambia nada
function problemasArchivoGustos(d) {
  if (d.version !== 1) return ["Ese archivo es de otra versión de BlockDeck."];
  const mal = noConoce(Object.keys(d).filter(k => !["blockdeck", "blockhost", "version", "apariencia", "inicio", "gustos", "imagen"].includes(k)));
  if (Object.hasOwn(d, "apariencia")) {
    const a = d.apariencia;
    mal.push(...problemasApariencia(a, CLAVES_APARIENCIA_ARCHIVO));
    if (esObjeto(a) && Object.hasOwn(a, "tema") && !["oscuro", "claro"].includes(a.tema)) mal.push("El tema no es Oscuro ni Claro.");
    if (esObjeto(a) && Object.hasOwn(a, "idioma") && !["auto", ...Object.keys(IDIOMAS.nombres)].includes(a.idioma)) mal.push("El idioma no es ninguno de los que hay.");
  }
  if (Object.hasOwn(d, "inicio")) mal.push(...problemasTarjetasDeAntes(d.inicio));
  if (Object.hasOwn(d, "gustos")) mal.push(...Gustos.problemas(d.gustos, { ...REGLAS_GUSTOS, ...REGLAS_DE_ANTES }));
  return [...new Set([...mal, ...problemasImagen(d)])];
}
