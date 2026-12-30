/* Que puede hacer cada PC con acceso: Dueño, Ayudante, Solo mirar o A medida. Quien manda es el programa (app/permisos.py); aqui solo
   se esconde lo que no se puede tocar: .solo-dueno, .no-mirar y .pide-<interruptor> (ver app.css). */
"use strict";

const PERMISOS = [
  ["dueno", "Dueño", "Puede hacer todo, también dar acceso, restaurar y borrar."],
  ["ayudante", "Ayudante", "Prende, apaga, invita jugadores y cambia mods. No borra, no restaura y no da acceso."],
  ["mirar", "Solo mirar", "Ve cómo va el servidor, sin cambiar nada."],
  ["medida", "A medida", "Tú eliges qué puede hacer."]];
// los de "A medida": (id, nombre, que deja hacer, aviso si es peligroso)
const INTERRUPTORES = [
  ["prender", "Prender y apagar", "El servidor, y pasar a otro que ya tengas."],
  ["jugadores", "Jugadores", "Mensajes, expulsar, mover y la lista blanca."],
  ["consola", "Consola", "Escribir comandos y hacer operadores.", "Con la consola puede hacer cualquier cosa en el juego."],
  ["contenido", "Mods y plugins", "Instalar, actualizar y desactivar. No borra.", "Un mod puede hacer de todo en la PC del servidor: solo para gente de confianza."],
  ["mundos", "Mundos", "Crear, traer, copiar y cambiar de mundo. No borra."],
  ["respaldos", "Respaldos", "Hacer uno ahora. No los copia ni restaura."],
  ["ajustes", "Ajustes del juego", "Reglas, dificultad, texturas, mensaje e imagen."],
  ["horarios", "Horarios y descanso", "Reiniciar, prender, apagar y dormir solo."]];
const AYUDANTE_PUEDE = ["prender", "jugadores", "contenido", "mundos", "respaldos", "ajustes", "botones", "revisar"];
// lo que hacen los botones "Arreglar", y a quien se le muestran. Lo que no esta es solo del dueño
const PIDE = { servicio: "prender", whitelist: "jugadores", rol: "consola", respaldo_ahora: "respaldos", mods_apagar: "contenido", ajustes_servidor: "ajustes",
  mod_instalar: "contenido", mods_actualizar: "contenido", mod_estado: "contenido", mundo_crear: "mundos", mundo_cambiar: "mundos", mundo_renombrar_activo: "mundos", icono_servidor: "ajustes" };

const dePermiso = v => PERMISOS.find(p => p[0] === v) || PERMISOS[2];
const nombrePermiso = v => dePermiso(v)[1];
const miPermiso = () => (sesionInfo.agente && sesionInfo.agente.permiso) || "dueno";
const soyDueno = () => miPermiso() === "dueno";
const puedo = que => {
  const p = miPermiso(), medida = (sesionInfo.agente || {}).medida || [];
  return p === "dueno" || (p === "ayudante" ? AYUDANTE_PUEDE.includes(que) : p === "medida" && medida.includes(que === "botones" ? "consola" : que));
};
const puedoHacer = accion => PIDE[accion.tipo] ? puedo(PIDE[accion.tipo]) : soyDueno();
// a donde lleva un boton "Arreglar" sirve si ahi puede cambiar algo: casi todo lo de esos grupos es solo del dueño
const IR_DUENO = ["ajustes/ram", "ajustes/energia", "ajustes/archivos", "ayudantes"];
const puedoIr = ruta => soyDueno() || !IR_DUENO.includes(ruta) && (!ruta.startsWith("contenido") || puedo("contenido"));
// que puede, en una linea. A medida: los nombres de lo que tiene prendido
function quePuede(permiso, medida) {
  if (permiso !== "medida") return dePermiso(permiso)[2];
  const suyos = INTERRUPTORES.filter(i => (medida || []).includes(i[0]));
  return suyos.length ? crudo(suyos.map(i => tr(i[1])).join(" · ")) : PERMISOS[2][2];
}

function aplicarPermiso() {
  const p = miPermiso();
  document.body.classList.toggle("no-dueno", p !== "dueno");
  document.body.classList.toggle("solo-mirar", p === "mirar");
  for (const que of [...INTERRUPTORES.map(i => i[0]), "revisar"]) document.body.classList.toggle("sin-" + que, !puedo(que));
  const viejo = $("#miPermiso"); if (viejo) viejo.remove();
  if (p !== "dueno") $("#infoConexion").after(el("span", { id: "miPermiso", class: "pill" }, nombrePermiso(p)));
}

// los interruptores de "A medida". `suyos` es un Set y se va cambiando
function cajaMedida(suyos) {
  return el("div", { class: "columna medida" }, INTERRUPTORES.map(([id, nombre, texto, ojo]) => {
    const sw = interruptor(suyos.has(id), { "aria-label": nombre, "data-puede": id });
    const nota = ojo ? el("p", { class: "etiqueta-peligro peq" + (suyos.has(id) ? "" : " oculto") }, ico("alerta"), ojo) : null;
    sw.addEventListener("change", () => { if (sw.checked) suyos.add(id); else suyos.delete(id); if (nota) nota.classList.toggle("oculto", !sw.checked); });
    return el("div", { class: "opcion-pc" }, control(el("span", {}, el("b", {}, nombre), el("span", { class: "muted peq" }, texto)), sw), nota);
  }));
}
// lo de cada permiso, para empezar "A medida" desde ahi
const medidaDe = pc => new Set(pc.permiso === "medida" ? pc.puede : pc.permiso === "mirar" ? [] : AYUDANTE_PUEDE.filter(q => INTERRUPTORES.some(i => i[0] === q)));

// al invitar: "¿Qué podrá hacer?". alCambiar(permiso, lista de interruptores)
function elegirPermiso(inicial) {
  const nota = el("p", { class: "muted peq centro" }), suyos = medidaDe({}), medida = cajaMedida(suyos), eleccion = { permiso: inicial, puede: suyos, dura: "siempre" };
  const sel = el("select", { id: "durAcceso", onchange: () => { eleccion.dura = sel.value; } }, DURACIONES.map(([v, t]) => el("option", { value: v }, t)));
  const hasta = control(el("label", { for: "durAcceso" }, "¿Hasta cuándo?"), sel);
  const botones = PERMISOS.map(([v, t]) => el("button", { type: "button", class: "segmento", "data-permiso": v, onclick: () => marcar(v) }, t));
  const marcar = v => {
    eleccion.permiso = v;
    for (const b of botones) { const si = b.dataset.permiso === v; b.classList.toggle("activo", si); b.setAttribute("aria-pressed", String(si)); }
    nota.textContent = dePermiso(v)[2];
    medida.classList.toggle("oculto", v !== "medida");
    hasta.classList.toggle("oculto", v === "dueno");      // un dueño puede dar acceso: no tendria sentido que se le acabara
  };
  marcar(inicial);
  return { eleccion, caja: el("div", { class: "columna" }, el("div", { class: "segmentos varios", role: "group", "aria-label": "Qué podrá hacer esa PC" }, botones), nota, medida, hasta) };
}
// lo que se manda: los interruptores solo van con "A medida", y un dueño no tiene fin
const datosPermiso = e => ({ permiso: e.permiso, ...(e.permiso === "medida" ? { puede: [...e.puede] } : {}), ...(e.dura && e.permiso !== "dueno" ? { dura: e.dura } : {}) });

// por SSH, quien da los codigos es la PC del servidor y no esta
const porSSH = () => sesionInfo.modo === "remoto" && !sesionInfo.agente;
const darAccesoPC = alTerminar => porSSH() ? permitirConCodigo() : agregarOtraPC(alTerminar);

// "Invitar a alguien a ayudar": dentro del juego (operador), o desde otra PC de la casa (codigo y permiso)
async function invitarAyudante() {
  const camino = (icono, titulo, texto, valor) => el("button", { type: "button", class: "opcion", "data-camino": valor, onclick: () => $("#modal").cerrar(valor) },
    orbe(icono, "", true), el("div", {}, el("b", {}, titulo), el("span", {}, texto)), ico("flecha", "opcion-flecha"));
  const cual = await modal([orbe("jugadores"), "Invitar a alguien a ayudar"], el("div", { class: "opciones" },
    camino("juego", "Dentro del juego", "Da objetos, cambia el clima y saca a quien moleste, desde el chat.", "juego"),
    camino("pcs", "Desde otra PC", "Usa BlockDeck en su PC. Tú eliges qué puede hacer.", "pc")), [{ texto: "Cancelar", clase: "gris", valor: null }]);
  if (cual === "juego") {
    const n = await pedirJugador("Dar permiso en el juego", "Seguir");
    if (n) await PAGINAS.jugadores.cambiarRol(n, "jugador", { value: "admin" });
  }
  if (cual === "pc") return darAccesoPC(() => { if (actual === "ayudantes") programar(); });
}

// Ayudantes: cambiar lo que puede hacer una PC que ya tiene acceso
function selectorPermiso(pc, alCambiar) {
  const actual = dePermiso(pc.permiso)[0], quien = pc.nombre || "Esa PC";
  const sel = el("select", { "aria-label": `Permiso de ${pc.nombre || "esa PC"}` }, PERMISOS.map(([v, t]) => el("option", { value: v, selected: v === actual }, t)));
  const cambiar = async permiso => {
    const suyos = medidaDe(pc);
    if (permiso === "dueno" && !await confirmar("Hacer dueño", `${quien} podrá hacer todo: dar y quitar acceso, restaurar y borrar.`, false, "Hacer dueño")
      || permiso === "medida" && !await modal(["Qué puede hacer ", crudo(quien)], cajaMedida(suyos), [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "check", valor: true }])) return void (sel.value = actual);
    try {
      const r = await api("/api/agente/permiso", { id: pc.id, ...datosPermiso({ permiso, puede: suyos }) });
      if (!r.ok) throw new Error(r.error || "Esa PC ya no tiene acceso.");
      aviso("Permiso cambiado.");
    } catch (e) { sel.value = actual; aviso(e.message, "mal"); }
    alCambiar();
  };
  sel.addEventListener("change", () => cambiar(sel.value));
  return [sel, actual === "medida" ? botonIco("lapiz", "mini gris", `Cambiar lo que puede hacer ${pc.nombre || "esa PC"}`, () => cambiar("medida")) : null];
}

// "Quién hizo qué": lo ultimo que se hizo desde cada PC, de todas o de una
const Bitacora = {
  de: "", caja: el("div", { class: "columna" }), selector: el("select", { "aria-label": "De quién", class: "oculto" }),
  async pintar() {
    let d;
    try { d = await api("/api/agente/bitacora?" + new URLSearchParams(this.de ? { de: this.de } : {})); }
    catch (e) { return vaciar(this.caja, noCargo("No se pudo leer quién hizo qué", e.message, () => this.pintar())); }
    this.pintarSelector(d.personas || []);
    const lineas = (d.lineas || []).slice(0, 100);
    vaciar(this.caja, lineas.length ? el("div", { class: "lista-filas", id: "bitacora" }, lineas.map(x => el("div", { class: "fila-item" },
      el("div", { class: "fila-item-txt" },
        el("span", {}, el("b", {}, x.frase), x.dato ? [" ", x.tipo === "pc_nueva" ? el("span", { class: "muted" }, x.dato) : crudo(x.dato, "muted")] : null, x.bien ? null : el("span", { class: "muted" }, " (no se pudo)")),
        el("span", { class: "muted peq" }, crudo(x.pc || "—"), " · ", haceTxt(x.hora))))))
      : el("p", { class: "muted" }, "Todavía no hay nada."));
  },
  // con una sola persona no hay nada que elegir
  pintarSelector(personas) {
    this.selector.classList.toggle("oculto", personas.length < 2 && !this.de);
    if (this.selector.dataset.hay === JSON.stringify(personas)) return;
    this.selector.dataset.hay = JSON.stringify(personas);
    vaciar(this.selector, el("option", { value: "" }, "Todos"), personas.map(p => el("option", { value: p.id, "data-no-tr": "" }, p.nombre || "—")));
    this.selector.value = this.de;
  }
};
Bitacora.selector.addEventListener("change", () => { Bitacora.de = Bitacora.selector.value; Bitacora.pintar(); });

// Ajustes > Conexión, para quien ayuda desde otra PC: que puede hacer aqui, y dejarlo cuando quiera
function miAcceso() {
  const ag = sesionInfo.agente;
  if (!ag || ag.id === "local" || soyDueno()) return null;
  return el("div", { class: "lista-filas", id: "miAcceso" }, el("div", { class: "fila-item" }, orbe("llave", ""),
    el("div", { class: "fila-item-txt" }, el("b", {}, `Tu permiso: ${nombrePermiso(miPermiso())}`), el("span", { class: "muted peq" }, quePuede(miPermiso(), ag.medida))),
    boton("Dejar de ayudar", "salir", "mini rojo", dejarDeAyudar)));
}
async function dejarDeAyudar() {
  const ag = sesionInfo.agente;
  if (!await confirmar("Dejar de ayudar", `Tu PC ya no va a poder entrar a ${ag.nombre || "ese servidor"}. Para volver vas a necesitar otra invitación del dueño.`, true)) return;
  try {
    const r = await api("/api/agente/salir", {});
    if (!r.ok) throw new Error(r.error || "No se pudo. Prueba otra vez.");
    await api("/api/agente/olvidar", { id: ag.id }).catch(() => {});
    Marca.olvidar("agente:" + ag.id);
    mostrarBienvenida("Listo, ya no ayudas en ese servidor.", { nivel: "OK" });
  } catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
}

// aviso cuando entra una PC nueva (solo a los dueños, una vez por PC)
const PCNueva = {
  empezar() { clearInterval(this.reloj); this.reloj = setInterval(() => { this.mirar(); Invitacion.mirar(); }, 60000); this.mirar(); Invitacion.mirar(); },
  // la que se acaba de aceptar no se avisa otra vez
  async visto() {
    const d = await api("/api/agente/bitacora").catch(() => ({})), ultima = (d.lineas || []).find(x => x.tipo === "pc_nueva");
    if (ultima) localStorage.setItem("pc-nueva-" + ((sesionInfo.agente || {}).id || "local"), String(ultima.hora));
  },
  async mirar() {
    if (!sesionActiva || !sesionInfo.agente || !soyDueno()) return;
    let d; try { d = await api("/api/agente/bitacora"); } catch { return; }
    const clave = "pc-nueva-" + (sesionInfo.agente.id || "local"), vista = localStorage.getItem(clave);
    const ultima = (d.lineas || []).find(x => x.tipo === "pc_nueva" && x.id !== d.yo);
    const hora = ultima ? ultima.hora : 0;
    if (vista === null) return localStorage.setItem(clave, String(hora));      // lo de antes de esta version no se avisa
    if (!ultima || hora <= Number(vista)) return;
    localStorage.setItem(clave, String(hora));
    this.avisar(ultima);
  },
  avisar(x) {
    const viejo = $("#bannerPC"); if (viejo) viejo.remove();
    const caja = el("div", { id: "bannerPC", class: "banner-act", role: "status" }, orbe("pcs", ""),
      el("div", { class: "fila-item-txt" }, el("b", {}, `Entró una PC nueva: ${x.pc || "PC sin nombre"}`),
        el("span", { class: "muted peq" }, "Si no la conoces, quítale el acceso.")),
      el("div", { class: "grupo-btn" }, boton("Ver PCs", "pcs", "mini", () => { caja.remove(); irA("ayudantes"); }),
        botonIco("x", "mini cerrar", "Cerrar", () => caja.remove())));
    $("#esquina").append(caja);
  }
};
