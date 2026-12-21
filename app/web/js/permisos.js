/* Que puede hacer cada PC con acceso: Dueño, Ayudante o Solo mirar. Quien manda es el programa (app/permisos.py); aqui solo se
   esconde lo que no se puede tocar: .solo-dueno y .no-mirar (ver app.css). */
"use strict";

const PERMISOS = [
  ["dueno", "Dueño", "Puede hacer todo, también dar acceso, restaurar y borrar."],
  ["ayudante", "Ayudante", "Prende, apaga, invita jugadores y cambia mods. No borra, no restaura y no da acceso."],
  ["mirar", "Solo mirar", "Ve cómo va el servidor, sin cambiar nada."]];
const quePuede = v => (PERMISOS.find(p => p[0] === v) || PERMISOS[0])[2];
const nombrePermiso = v => (PERMISOS.find(p => p[0] === v) || PERMISOS[0])[1];
const miPermiso = () => (sesionInfo.agente && sesionInfo.agente.permiso) || "dueno";
const soyDueno = () => miPermiso() === "dueno";

function aplicarPermiso() {
  const p = miPermiso();
  document.body.classList.toggle("no-dueno", p !== "dueno");
  document.body.classList.toggle("solo-mirar", p === "mirar");
  const viejo = $("#miPermiso"); if (viejo) viejo.remove();
  if (p !== "dueno") $("#infoConexion").after(el("span", { id: "miPermiso", class: "pill", title: PERMISOS.find(x => x[0] === p)[2] }, nombrePermiso(p)));
}

// al dar un codigo: "¿Qué podrá hacer?"
function elegirPermiso(inicial, alCambiar) {
  const nota = el("p", { class: "muted peq centro" });
  const botones = PERMISOS.map(([v, t]) => el("button", { type: "button", class: "segmento", "data-permiso": v, onclick: () => { marcar(v); alCambiar(v); } }, t));
  const marcar = v => {
    for (const b of botones) { const si = b.dataset.permiso === v; b.classList.toggle("activo", si); b.setAttribute("aria-pressed", String(si)); }
    nota.textContent = PERMISOS.find(p => p[0] === v)[2];
  };
  marcar(inicial);
  return el("div", { class: "columna apretada" }, el("div", { class: "segmentos", role: "group", "aria-label": "Qué podrá hacer esa PC" }, botones), nota);
}

// por SSH, quien da los codigos es la PC del servidor y no esta
const porSSH = () => sesionInfo.modo === "remoto" && !sesionInfo.agente;
const darAccesoPC = alTerminar => porSSH() ? permitirConCodigo() : agregarOtraPC(alTerminar);

// "Invitar a alguien a ayudar": dentro del juego (operador), o desde otra PC de la casa (codigo y permiso)
async function invitarAyudante() {
  const camino = (icono, titulo, texto, valor) => el("button", { type: "button", class: "opcion", "data-camino": valor, onclick: () => $("#modal").cerrar(valor) },
    orbe(icono, "", true), el("div", {}, el("b", {}, titulo), el("span", {}, texto)), ico("flecha", "opcion-flecha"));
  const cual = await modal([orbe("jugadores"), "Invitar a alguien a ayudar"], el("div", { class: "opciones" },
    camino("juego", "Dentro del juego", "Da objetos, cambia el clima y saca a quien moleste, desde el chat.", "juego"),
    camino("pcs", "Desde otra PC de tu casa", "Usa BlockHost en su PC. Tú eliges qué puede hacer.", "pc")), [{ texto: "Cancelar", clase: "gris", valor: null }]);
  if (cual === "juego") {
    const n = await pedirJugador("Dar permiso en el juego", "Seguir");
    if (n) await PAGINAS.jugadores.cambiarRol(n, "jugador", { value: "admin" });
  }
  if (cual === "pc") return darAccesoPC(() => { if (actual === "ayudantes") programar(); });
}

// Ayudantes: cambiar lo que puede hacer una PC que ya tiene acceso
function selectorPermiso(pc, alCambiar) {
  const sel = el("select", { "aria-label": `Permiso de ${pc.nombre || "esa PC"}` }, PERMISOS.map(([v, t]) => el("option", { value: v, selected: v === pc.permiso }, t)));
  sel.addEventListener("change", async () => {
    const v = sel.value, volver = () => { sel.value = pc.permiso; };
    if (v === "dueno" && !await confirmar("Hacer dueño", `${pc.nombre || "Esa PC"} podrá hacer todo: dar y quitar acceso, restaurar y borrar.`, false, "Hacer dueño")) return volver();
    try {
      const r = await api("/api/agente/permiso", { id: pc.id, permiso: v });
      if (!r.ok) throw new Error(r.error || "Esa PC ya no tiene acceso.");
      aviso("Permiso cambiado.");
    } catch (e) { volver(); aviso(e.message, "mal"); }
    alCambiar();
  });
  return sel;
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
    el("div", { class: "fila-item-txt" }, el("b", {}, `Tu permiso: ${nombrePermiso(miPermiso())}`), el("span", { class: "muted peq" }, quePuede(miPermiso()))),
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
  empezar() { clearInterval(this.reloj); this.reloj = setInterval(() => this.mirar(), 60000); this.mirar(); },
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
        botonIco("x", "mini gris", "Cerrar", () => caja.remove())));
    $("#esquina").append(caja);
  }
};
