/* Tu servidor, tu marca: mensaje con los colores del juego, color e imagen de cada servidor y plantillas (Ajustes > Mundo y reglas) */
"use strict";

// ---------------------------------------------------------------- color e imagen de cada servidor
// El color y una copia de la imagen se guardan en esta PC, por servidor: sirven para reconocerlo en Inicio y en las listas.
const Marca = {
  clave: (base, servidor) => `${base}:${servidor || claveAbierta || "?"}`,
  color(servidor) {
    const v = localStorage.getItem(this.clave("color", servidor));
    return OPCIONES_APARIENCIA.acento.some(([c]) => c === v) ? v : null;
  },
  poner(color) {
    if (color) localStorage.setItem(this.clave("color"), color); else localStorage.removeItem(this.clave("color"));
    this.pintar();
  },
  olvidar(servidor) { for (const base of ["color", "imagen"]) localStorage.removeItem(this.clave(base, servidor)); },
  marcar(e, color) { if (color) e.dataset.acento = color; else delete e.dataset.acento; return e; },
  pintar() { for (const e of document.querySelectorAll(".srv-img, #infoConexion, .icono-servidor")) this.marcar(e, this.color()); },
  async traerImagen() {
    const servidor = claveAbierta, r = await api("/api/icono", {}), clave = this.clave("imagen", servidor);
    this.pintar();
    if (!r.png) { localStorage.removeItem(clave); return null; }
    localStorage.setItem(clave, r.png);
    return "data:image/png;base64," + r.png;
  },
  // el cuadrito de un servidor en las listas: su imagen si ya se vio, o un dibujo; con su color
  caja(servidor, icono) {
    const png = localStorage.getItem(this.clave("imagen", servidor)), conImagen = servidor && /^[A-Za-z0-9+/=]+$/.test(png || "");
    return this.marcar(el("span", { class: "bv-ico" }, conImagen ? el("img", { src: "data:image/png;base64," + png, alt: "" }) : ico(icono)), servidor && this.color(servidor));
  },
  selector() {
    const quitar = boton("Quitar color", null, "mini gris quitar", () => { this.poner(null); marcar(); });
    const caja = el("div", { class: "muestras", role: "group", "aria-label": "Color del servidor" },
      OPCIONES_APARIENCIA.acento.map(([v, t]) => muestraColor(v, t, () => { this.poner(v); marcar(); })));
    const marcar = () => { marcarUno(caja, [...caja.children].find(b => b.dataset.valor === this.color())); quitar.classList.toggle("oculto", !this.color()); };
    marcar();
    return control("Color para reconocerlo en BlockHost", [quitar, caja], "div", "ancho");
  }
};

// ---------------------------------------------------------------- imagen: dibujos ya hechos, en el color del servidor
const IMAGENES_LISTAS = [["cubo", "Bloque"], ["corazon", "Corazón"], ["estrella", "Estrella"], ["trofeo", "Trofeo"], ["sol", "Sol"], ["luna", "Luna"]];
async function pintarDibujo(nombre, fondo, trazo) {
  const svg = ico(nombre);
  for (const [k, v] of Object.entries({ xmlns: NS, width: 64, height: 64, fill: "none", stroke: trazo, "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round" })) svg.setAttribute(k, v);
  const img = new Image();
  img.src = "data:image/svg+xml," + encodeURIComponent(new XMLSerializer().serializeToString(svg));
  await img.decode();
  const lienzo = el("canvas", { width: 64, height: 64 }), ctx = lienzo.getContext("2d");
  ctx.fillStyle = fondo; ctx.fillRect(0, 0, 64, 64);
  ctx.drawImage(img, 11, 11, 42, 42);
  return lienzo.toDataURL("image/png").split(",")[1];
}
// que imagen poner: el png de un dibujo, "archivo" (una foto de esta PC) o null si se cancela
async function elegirImagen() {
  const caja = Marca.marcar(el("div", { class: "dibujos", role: "group", "aria-label": "Dibujos" },
    IMAGENES_LISTAS.map(([d, t]) => el("button", { type: "button", class: "imagen-lista", "data-imagen": d, title: t, "aria-label": t, onclick: () => $("#modal").cerrar(d) }, ico(d)))), Marca.color() || Apariencia.de("acento"));
  const elegido = await modal([orbe("pincel"), "Cambiar imagen"], el("div", { class: "columna" }, el("p", { class: "muted" }, "Toca un dibujo o usa una foto tuya."), caja),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Usar una foto", icono: "carpeta", valor: "archivo" }]);
  if (!elegido || elegido === "archivo") return elegido;
  const { backgroundColor: fondo, color: trazo } = getComputedStyle(caja.querySelector("button:not(:hover)"));
  return pintarDibujo(elegido, fondo, trazo);
}

// ---------------------------------------------------------------- mensaje con colores
// Los 16 colores de Minecraft: codigo, color exacto y nombre. En el mensaje van como §6; no cuentan como letras.
const COLORES_JUEGO = [["0", "#000000", "Negro"], ["1", "#0000AA", "Azul oscuro"], ["2", "#00AA00", "Verde oscuro"], ["3", "#00AAAA", "Turquesa oscuro"],
  ["4", "#AA0000", "Rojo oscuro"], ["5", "#AA00AA", "Morado"], ["6", "#FFAA00", "Dorado"], ["7", "#AAAAAA", "Gris"],
  ["8", "#555555", "Gris oscuro"], ["9", "#5555FF", "Azul"], ["a", "#55FF55", "Verde"], ["b", "#55FFFF", "Celeste"],
  ["c", "#FF5555", "Rojo"], ["d", "#FF55FF", "Rosa"], ["e", "#FFFF55", "Amarillo"], ["f", "#FFFFFF", "Blanco"]];
const GRIS_JUEGO = "7", MENSAJE_MAX = 59;       // sin color, la lista de servidores lo pone gris
const Mensaje = {
  // "§6Hola" -> una entrada por letra: { c, color, estilo }
  leer(texto) {
    const letras = [];
    let color = "", estilo = "";
    for (const [, codigo, c] of String(texto || "").matchAll(/§(.)|([^§\r\n])/gsu)) {
      if (c) { for (const u of c.split("")) letras.push({ c: u, color, estilo }); continue; }
      const k = codigo.toLowerCase();
      if (/[0-9a-f]/.test(k)) { color = k; estilo = ""; } else if (k === "r") color = estilo = "";
      else if (/[k-o]/.test(k) && !estilo.includes(k)) estilo += k;
    }
    return letras;
  },
  trozos(letras) {
    const res = [];
    for (const x of letras) {
      const u = res[res.length - 1];
      if (u && u.color === x.color && u.estilo === x.estilo) u.texto += x.c; else res.push({ texto: x.c, color: x.color, estilo: x.estilo });
    }
    return res;
  },
  // un color quita el estilo de antes, como en el juego; para volver a "sin color" hace falta §r
  escribir(letras) {
    return this.trozos(letras).map((t, i) => (t.color ? "§" + t.color : i ? "§r" : "") + [...t.estilo].map(k => "§" + k).join("") + t.texto).join("");
  },
  sinColores: texto => String(texto || "").replace(/§[0-9a-fk-or]/gi, ""),
  // lo que se escribio en medio toma el color de la letra de antes; lo demas no cambia
  conTexto(letras, texto) {
    const n = letras.length, m = texto.length;
    let a = 0, z = 0;
    while (a < n && a < m && letras[a].c === texto[a]) a++;
    while (z < n - a && z < m - a && letras[n - 1 - z].c === texto[m - 1 - z]) z++;
    const igual = letras[a ? a - 1 : 0] || { color: "", estilo: "" };
    return [...letras.slice(0, a), ...texto.slice(a, m - z).split("").map(c => ({ ...igual, c })), ...letras.slice(n - z)];
  },
  vista(letras) {
    return this.trozos(letras).map(t => {
      const s = el("span", { class: [...t.estilo].map(k => "juego-" + k).join(" ") }, crudo(t.texto));
      s.style.color = COLORES_JUEGO.find(([c]) => c === (t.color || GRIS_JUEGO))[1];
      return s;
    });
  }
};
// el mensaje, los botones de color y como se vera en la lista de servidores del juego
function editorMensaje(etiqueta, inicial, imagen, alCambiar) {
  let letras = Mensaje.leer(inicial);
  const alAbrir = Mensaje.escribir(letras);
  const campo = el("input", { type: "text", maxlength: MENSAJE_MAX, "aria-label": etiqueta, value: letras.map(x => x.c).join("") });
  const vista = el("span", { class: "juego-mensaje", "data-no-tr": "" });
  const pintar = () => { vaciar(vista, Mensaje.vista(letras)); const v = Mensaje.escribir(letras); alCambiar(v === alAbrir ? null : v); };
  // a lo marcado, o a todo si no hay nada marcado
  const cambiar = fn => {
    const a = campo.selectionStart, z = campo.selectionEnd, todo = a === z;
    letras = letras.map((x, i) => todo || i >= a && i < z ? { ...x, ...fn(x) } : x);
    campo.focus(); campo.setSelectionRange(a, z);
    pintar();
  };
  const muestra = ([v, color, nombre]) => {
    const b = el("button", { type: "button", class: "muestra-juego", "data-valor": v, title: nombre, "aria-label": nombre, onclick: () => cambiar(() => ({ color: v })) });
    b.style.backgroundColor = color;
    return b;
  };
  const negrita = () => { const quitar = letras.every((x, i) => x.estilo.includes("l") || campo.selectionStart !== campo.selectionEnd && (i < campo.selectionStart || i >= campo.selectionEnd));
    cambiar(x => ({ estilo: quitar ? x.estilo.replace("l", "") : x.estilo.includes("l") ? x.estilo : x.estilo + "l" })); };
  campo.addEventListener("input", () => { letras = Mensaje.conTexto(letras, campo.value); pintar(); });
  vaciar(vista, Mensaje.vista(letras));
  return el("div", { class: "ctl ancho mensaje" },
    el("label", { class: "mensaje-fila" }, el("span", { class: "ctl-etq" }, etiqueta), campo),
    el("div", { class: "mensaje-fila" }, el("div", { class: "muestras", role: "group", "aria-label": "Color de la letra" }, COLORES_JUEGO.map(muestra)),
      el("span", { class: "espacio" }), boton("Negrita", null, "mini gris", negrita), boton("Quitar colores", null, "mini gris", () => cambiar(() => ({ color: "", estilo: "" })))),
    el("div", { class: "juego" }, imagen, el("div", { class: "juego-txt" }, el("b", {}, "Así lo ven tus amigos"), vista)),
    el("p", { class: "muted peq" }, "Marca una palabra para pintar solo esa. Si no marcas nada, se pinta todo."));
}

// ---------------------------------------------------------------- plantillas: varios ajustes de una vez, con un solo reinicio
const TODOS_IGUAL = { hardcore: "false", "force-gamemode": "true" };      // si no, quien ya entro antes se queda en su modo
const PLANTILLAS = [
  ["amigos", "jugadores", "Con amigos", "Supervivencia normal, con monstruos.",
    { gamemode: "survival", difficulty: "normal", pvp: "true", "spawn-monsters": "true", ...TODOS_IGUAL }],
  ["creativo", "cubo", "Creativo", "Todos construyen sin límites. Sin monstruos.",
    { gamemode: "creative", difficulty: "peaceful", pvp: "false", "spawn-monsters": "false", ...TODOS_IGUAL }],
  ["peques", "corazon", "Para peques", "Supervivencia tranquila: sin monstruos y sin hambre.",
    { gamemode: "survival", difficulty: "peaceful", pvp: "false", "spawn-monsters": "false", ...TODOS_IGUAL }]];
// `poner(nombre, cambios)`: solo lo que cambia y este Minecraft conoce (en las versiones nuevas las peleas
// son una regla del mundo: ahi la plantilla no las promete)
function cajaPlantillas(ajustes, poner) {
  return el("div", { class: "plantillas", role: "group", "aria-label": "Plantillas" }, PLANTILLAS.map(([id, icono, nombre, texto, quiere]) => {
    const cambios = Object.fromEntries(Object.entries(quiere).filter(([k, v]) => k in ajustes && ajustes[k] !== v)), puesta = !Object.keys(cambios).length;
    return el("button", { type: "button", class: "opcion", "data-plantilla": id, onclick: () => puesta ? aviso("Tu servidor ya está así.") : poner(nombre, cambios) },
      orbe(icono, "", true), el("div", {}, el("b", {}, nombre), el("span", {}, texto), "pvp" in ajustes ? el("span", { class: "muted peq" }, quiere.pvp === "true" ? "Con peleas entre jugadores." : "Sin peleas entre jugadores.") : null), puesta ? el("span", { class: "pill ok" }, "En uso") : null);
  }));
}
