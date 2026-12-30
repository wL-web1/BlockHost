/* Conectar con codigo: manejar la PC del servidor desde otra PC */
"use strict";

const venceTxt = s => `El código vence en ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const aFecha = v => { if (v === null || v === undefined || v === "") return null; const d = new Date(typeof v === "number" && v < 1e12 ? v * 1000 : v); return isNaN(d) ? null : d; };
const fechaTxt = v => { const d = aFecha(v); return d ? d.toLocaleDateString(IDIOMAS.local, { day: "numeric", month: "short", year: "numeric" }) : "—"; };
const haceTxt = v => { const d = aFecha(v); if (!d) return "nunca"; const s = (Date.now() - d) / 1000; return s < 90 ? "hace un momento" : "hace " + dur(s); };
// el codigo en 6 casillas grandes, para leerlo
const casillasCodigo = codigo => el("div", { class: "codigo", role: "img", "aria-label": "Código " + String(codigo).split("").join(" ") },
  String(codigo).split("").slice(0, 6).map(d => el("span", { class: "casilla", "aria-hidden": "true" }, d)));
// 6 casillas para escribir el codigo; pegar "123 456" (o "123-456") llena todas
function entradaCodigo(alCambiar) {
  const cajas = [0, 1, 2, 3, 4, 5].map(i => el("input", { type: "text", class: "casilla", inputmode: "numeric", autocomplete: "off", spellcheck: "false", "aria-label": `Número ${i + 1} de 6` }));
  const cambio = () => { if (alCambiar) alCambiar(); };
  const llenar = (desde, texto) => {
    const d = String(texto).replace(/\D/g, "").slice(0, 6);
    if (!d) return cambio();
    if (d.length === 6) desde = 0;
    let i = desde;
    for (const c of d) { if (i > 5) break; cajas[i++].value = c; }
    cajas[Math.min(i, 5)].focus();
    cambio();
  };
  cajas.forEach((c, i) => {
    c.addEventListener("keydown", e => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (/^\d$/.test(e.key)) { e.preventDefault(); c.value = e.key; if (i < 5) cajas[i + 1].focus(); cambio(); }
      else if (e.key === "Backspace") { e.preventDefault(); if (c.value) c.value = ""; else if (i > 0) { cajas[i - 1].value = ""; cajas[i - 1].focus(); } cambio(); }
      else if (e.key === "ArrowLeft" && i > 0) { e.preventDefault(); cajas[i - 1].focus(); }
      else if (e.key === "ArrowRight" && i < 5) { e.preventDefault(); cajas[i + 1].focus(); }
      else if (e.key.length === 1) e.preventDefault();     // letras y espacios no entran
    });
    c.addEventListener("input", () => { const v = c.value; c.value = ""; llenar(i, v); });     // autocompletar, teclados del celular
    c.addEventListener("paste", e => { e.preventDefault(); llenar(i, (e.clipboardData || window.clipboardData).getData("text")); });
    c.addEventListener("focus", () => c.select());
  });
  return {
    caja: el("div", { class: "codigo", role: "group", "aria-label": "Código de 6 números", "aria-describedby": "cError" }, cajas),
    marcar: malo => cajas.forEach(c => marcarCampo(c, malo ? "cError" : null)),
    valor: () => cajas.map(c => c.value).join(""),
    enfocar: () => (cajas.find(c => !c.value) || cajas[5]).focus()
  };
}
// pantalla propia (como la bienvenida) para el codigo, escribirlo y los problemas al conectar
const Conectar = {
  turno: 0,
  mostrar(...hijos) {
    titular(); Arranque.quitar();
    $("#app").classList.add("oculto"); $("#pantallaLogin").classList.add("oculto"); $("#pantallaBienvenida").classList.add("oculto");
    $("#pantallaConectar").classList.remove("oculto");
    const caja = $("#cajaConectar");
    vaciar(caja, ...hijos);
    animarEntrada(caja, "entra-der");
    const campo = caja.querySelector("input"); if (campo) campo.focus(); else enfocarTitulo(caja);
    return ++this.turno;
  },
  vigente(t) { return t === this.turno && !$("#pantallaConectar").classList.contains("oculto"); },
  parar() { this.turno++; $("#pantallaConectar").classList.add("oculto"); }
};
const cabConectar = (titulo, linea, icono, color, paso) => el("div", { class: "login-cab" },
  icono ? orbe(icono, color, true) : el("img", { src: "/icono.png", alt: "", width: 40, height: 40 }),
  paso ? el("p", { class: "num-paso" }, paso) : null, el("h1", { tabindex: "-1" }, titulo), linea ? el("p", { class: "muted" }, linea) : null);
// ayuda corta detras de un "?"
const ayudaQ = (titulo, ...textos) => el("details", { class: "bv-necesito" },
  el("summary", {}, el("span", { class: "ayuda-q", "aria-hidden": "true" }, "?"), titulo), ...textos.map(t => el("p", {}, t)));
const esperaConectar = texto => el("p", { class: "muted centro conectar-espera", role: "status" }, el("span", { class: "girando", "aria-hidden": "true" }), texto);
const pieConectar = (...hijos) => el("div", { class: "pie-login" }, ...hijos);
const pieVolver = (volver, ...extra) => pieConectar(boton("Volver", "volver", "gris mini volver", volver), ...extra);
const volverBienvenida = () => { Conectar.parar(); mostrarBienvenida(); };
const datosError = e => e.datos && Object.keys(e.datos).length ? e.datos : { error: e.message };
function errorConectar(titulo, texto, reintentar, volver) {
  Conectar.mostrar(cabConectar(titulo), alerta("AVISO", sinTecnico(tr(texto))),
    el("div", { class: "grupo-btn centrado" }, boton("Reintentar", "reiniciar", "", reintentar)), pieVolver(volver));
}

// lo que se hace en la otra PC para escribir el codigo de esta
const PASO_OTRA_PC = "En la otra PC abre BlockDeck y toca Tengo una invitación.";
// Linux: una parte de BlockDeck en esta PC es de una version vieja; se actualiza con la contrasena (ventana sobre la app)
let ayudanteViejoVisto = false;
async function pantallaAyudanteViejo(error) {
  const pw = el("input", { type: "password", id: "avPw", autocomplete: "off" });
  pw.addEventListener("keydown", e => { if (e.key === "Enter") $("#modal").cerrar(pw.value); });
  const r = await modal("Falta actualizar una parte de BlockDeck en esta PC",
    el("div", {}, el("p", { class: "muted" }, "Se pide la contraseña de Linux una sola vez."),
      el("div", { class: "campo" }, el("label", { for: "avPw" }, "Contraseña de Linux"), pw),
      el("div", { class: "error", role: "alert" }, error || "")),
    [{ texto: "Ahora no", clase: "gris", valor: null }, { texto: "Actualizar", valor: () => pw.value }]);
  if (!r) return;
  aviso("Actualizando...");
  let res; try { res = await api("/api/agente/activar", { pw: r, solo_ayudante: true }); } catch (x) { res = datosError(x); }
  if (res.ok) { infoLogin.ayudante_viejo = false; return aviso("Listo, BlockDeck quedó actualizado en esta PC"); }
  pantallaAyudanteViejo(textoError(res.error || "No se pudo actualizar."));
}
// --- en la otra PC: escribir el codigo que muestra la PC del servidor
// donde sale el codigo en la otra PC: a la vista, no detras de un desplegable
const AYUDA_CODIGO = () => el("div", { class: "bv-donde" },
  el("p", {}, el("b", {}, "En esa PC: "), "abre BlockDeck › Ayudantes › Agregar otra PC."),
  el("p", {}, el("b", {}, "En Linux sin pantalla: "), "el código sale en la terminal."));
function pantallaControlar(volver) {
  volver = volver || volverBienvenida;
  const err = el("div", { class: "error", role: "alert", id: "cError" });
  const elegir = el("div", { class: "bv-filas oculto" });
  const btn = el("button", { class: "btn grande", type: "submit" }, "Conectar");
  // si cambia el codigo, se borra el error y vuelve el boton Conectar
  const entrada = entradaCodigo(() => { err.textContent = ""; entrada.marcar(false); elegir.classList.add("oculto"); btn.classList.remove("oculto"); });
  const ip = el("input", { type: "text", id: "cIp", spellcheck: "false", placeholder: "ej. 192.168.1.50" });
  const campoIp = el("div", { class: "campo oculto" }, el("label", { for: "cIp" }, "IP de la PC del servidor"), ip);
  // plan B solo despues de un error: escribir la IP de la PC del servidor
  const lineaIp = el("p", { class: "muted peq centro oculto" }, el("button", { type: "button", class: "enlace-btn",
    onclick: () => { err.textContent = ""; campoIp.classList.remove("oculto"); lineaIp.remove(); ip.focus(); } }, "¿No funciona? Escribe su IP"));
  const form = el("form", { class: "columna", autocomplete: "off" }, entrada.caja, campoIp, elegir, btn, err, lineaIp,
    AYUDA_CODIGO(), Privada.ayuda(), pieVolver(volver));
  const t = Conectar.mostrar(cabConectar("Escribe el código", "Son los 6 números de tu invitación."), form);
  const emparejar = async id => {
    const codigo = entrada.valor();
    if (codigo.length !== 6) { err.textContent = "El código tiene 6 números."; entrada.marcar(true); return entrada.enfocar(); }
    const datos = { codigo };
    if (id) datos.id = id;
    if (!campoIp.classList.contains("oculto") && ip.value.trim()) datos.ip = ip.value.trim();
    err.textContent = ""; btn.disabled = true; btn.classList.add("ocupado"); btn.setAttribute("aria-busy", "true");
    let r;
    try { r = await api("/api/agente/emparejar", datos); } catch (e) { r = datosError(e); }
    finally { btn.disabled = false; btn.classList.remove("ocupado"); btn.removeAttribute("aria-busy"); }
    if (!Conectar.vigente(t)) return;
    if (r.elegir && r.elegir.length) {     // varias PCs tienen un codigo abierto: tocar la que muestra este codigo
      vaciar(elegir, el("p", { class: "centro" }, "¿Cuál es la PC del servidor?"), r.elegir.map(x => el("div", { class: "bv-fila" },
        el("button", { type: "button", class: "bv-entrar", onclick: () => emparejar(x.id) },
          el("span", { class: "bv-ico" }, ico("servidor")), el("span", { class: "bv-txt" }, el("b", { "data-no-tr": "" }, x.nombre)),
          el("span", { class: "bv-entrar-etq", "aria-hidden": "true" }, "Elegir", ico("flecha"))))));
      elegir.classList.remove("oculto"); btn.classList.add("oculto");
      return;
    }
    if (r.error || !r.ok) {
      err.textContent = textoError(r.error || "No se pudo conectar.");
      elegir.classList.add("oculto"); btn.classList.remove("oculto"); lineaIp.classList.remove("oculto");
      entrada.marcar(true); return entrada.enfocar();
    }
    entrarAgente(r.id, r.nombre, volver);
  };
  form.addEventListener("submit", e => { e.preventDefault(); emparejar(); });
  entrada.enfocar();
}
async function loginAgente(id, nombre) {
  agenteEnCurso = { id, nombre };
  try { return await api("/api/login", { modo: "agente", id }); } catch (e) { return datosError(e); }
}
// si la PC contesta despues, ya no entra sola a ella
const dejarDeConectar = volver => () => { api("/api/logout", { cancelar: true }).catch(() => {}); volver(); };
async function entrarAgente(id, nombre, volver, paso) {
  volver = volver || volverBienvenida;
  const t = Conectar.mostrar(cabConectar(nombre || "PC del servidor", null, null, null, paso), esperaConectar("Conectando..."), pieVolver(dejarDeConectar(volver)));
  const r = await loginAgente(id, nombre);
  if (Conectar.vigente(t)) resultadoAgente(r, id, nombre, volver);
}
// al abrir: se entra sola a la ultima PC; si no contesta, se elige desde el inicio ("Tus servidores")
async function entrarUltimoAgente(id, nombre) {
  const volver = volverBienvenida;
  const t = Conectar.mostrar(cabConectar(nombre || "PC del servidor"), esperaConectar("Conectando..."), pieVolver(dejarDeConectar(volver)));
  const r = await loginAgente(id, nombre);
  if (!Conectar.vigente(t)) return;
  if (r.error && !r.huella && !r.dormida && r.error !== "sin_acceso") return mostrarBienvenida(`No se pudo conectar con ${nombre || "la PC del servidor"}.`);
  resultadoAgente(r, id, nombre, volver);
}
async function resultadoAgente(r, id, nombre, volver) {
  if (r.motivo === "espera") return pantallaEspera(id, nombre, volver);
  if (r.error === "sin_acceso") return;     // ya se volvio al inicio
  if (r.huella) return pantallaPeligro(id, nombre, r.error, volver);
  if (r.dormida) return pantallaDormida(id, nombre, r.puede_prender, volver);
  if (r.error) return errorConectar(nombre || "PC del servidor", r.error, () => entrarAgente(id, nombre, volver), volver);
  localStorage.setItem("bienvenidaVista", "1");
  let s = null; try { s = infoLogin = await api("/api/sesion"); } catch { /* se usa lo que ya se sabe */ }
  mostrarApp(infoDeSesion(s, { modo: "agente", agente: { id, nombre } }));
}
// el codigo fue correcto, pero solo se entra cuando el dueño toca Dejar entrar en su pantalla. Se pregunta cada 3 s
function pantallaEspera(id, nombre, volver) {
  const t = Conectar.mostrar(cabConectar("Falta que te acepten", null, "llave"), esperaConectar("Esperando al dueño del servidor..."),
    el("p", { class: "muted peq centro" }, `En ${nombre || "esa PC"} sale el nombre de tu PC con el botón Dejar entrar.`), pieVolver(dejarDeConectar(volver)));
  const otraVez = async () => {
    if (!Conectar.vigente(t)) return;
    const r = await loginAgente(id, nombre);
    if (!Conectar.vigente(t)) return;
    if (r.motivo === "espera" || r.dormida) return setTimeout(otraVez, 3000);
    resultadoAgente(r, id, nombre, volver);
  };
  setTimeout(otraVez, 3000);
}
// la PC del servidor no contesta: Prender (si se puede), Reintentar, y se reintenta solo cada 15 s
function pantallaDormida(id, nombre, puedePrender, volver) {
  const estado = el("p", { class: "muted peq centro", "aria-live": "polite" });
  const t = Conectar.mostrar(cabConectar(nombre || "PC del servidor", "Está apagada o en otra red", "luna", "morado"),
    el("p", { class: "muted peq centro" }, "Revisa que esté prendida y en la misma red."),
    el("div", { class: "grupo-btn centrado" },
      puedePrender ? boton("Prender", "energia", "", async () => {
        try { const r = await api("/api/agente/prender", { id }); estado.textContent = r.error || r.mensaje || "Le mandé la señal para prender. Puede tardar 1 o 2 minutos."; }
        catch (e) { estado.textContent = textoError(e.message); }
      }) : null,
      boton("Reintentar", "reiniciar", puedePrender ? "gris" : "", () => entrarAgente(id, nombre, volver))),
    estado, pieVolver(dejarDeConectar(volver)));
  const otraVez = async () => {
    if (!Conectar.vigente(t)) return;
    const r = await loginAgente(id, nombre);
    if (!Conectar.vigente(t)) return;
    if (r.dormida) return setTimeout(otraVez, 15000);
    resultadoAgente(r, id, nombre, volver);
  };
  setTimeout(otraVez, 15000);
}
// la huella cambio: otra maquina contesta en lugar de la PC del servidor. No hay boton para seguir.
function pantallaPeligro(id, nombre, texto, volver) {
  Conectar.mostrar(cabConectar("No te conectes", null, "alerta", "rojo"),
    alerta("CRITICO", texto || "Peligro: esta no parece tu PC del servidor",
      `Otra PC contestó en lugar de ${nombre || "tu PC del servidor"}. Puede ser alguien intentando espiar. Si reinstalaste esa PC, olvídala y conéctala de nuevo con un código.`),
    pieVolver(volver, el("span", { class: "espacio" }),
      boton("Olvidar esta PC", "basura", "rojo mini", async () => { if (await olvidarPC(id, nombre)) volver(); })));
}
// --- Ajustes -> Otras PCs (solo conectado por SSH): deja esa PC Linux lista para entrar con codigo
async function permitirConCodigo(yaDijoQueSi) {
  if (yaDijoQueSi !== true && !await confirmar("Permitir conectar con código", "Vas a poder entrar a esa PC con un código, sin contraseña y solo desde tus PCs. Tarda cerca de un minuto.", false, "Permitir")) return;
  aviso("Preparando esa PC...");
  let r;
  try { r = await api("/api/agente/activar_remoto", {}); } catch (e) { r = datosError(e); }
  if (!r.ok) return aviso(r.error || "No se pudo preparar esa PC.", "mal");
  const ya = r.emparejada && r.id, c = String(r.codigo);      // si esta PC ya lo uso, ese codigo no sirve para otra
  const entrar = await modal([orbe("check", "verde"), "Listo"], el("div", { class: "columna" }, ya ? el("p", {}, "Listo. Esta PC ya entra sin contraseña.")
    : el("p", {}, "Entra con este código: ", el("b", {}, c.slice(0, 3) + " " + c.slice(3)))),
    [{ texto: "Cerrar", clase: "gris", valor: false }].concat(ya ? [{ texto: "Entrar ahora", valor: true }] : []));
  if (entrar) entrarAgente(r.id, r.nombre);
}
// --- Ayudantes -> "Agregar otra PC": una invitacion. El codigo deja pedir entrar; entra quien el dueño acepte
const estaPCDaCodigos = () => !!(infoLogin.agente_local && infoLogin.agente_local.activo);
// la primera vez, esta PC se prepara para dar codigos (en Linux pide la contrasena una sola vez)
async function prepararEstaPC() {
  let r, pw = null;
  for (;;) {
    try { r = await api("/api/agente/activar", pw ? { pw } : {}); } catch (e) { r = datosError(e); }
    if (!r.pide_pw && !(r.error && pw)) break;
    pw = await pedirPwLinux(pw ? textoActivar(r.error) : "");
    if (pw === null) return null;
  }
  if (r.ok) { infoLogin = { ...infoLogin, agente_local: { activo: true } }; }
  return r.error ? { ...r, error: textoActivar(r.error) } : r;
}
// errores del backend al preparar esta PC -> texto corto para la persona (sin "agente")
function textoActivar(error) {
  const e = String(error || "");
  if (/agente/i.test(e) || /activar el acceso/i.test(e)) return "Esta PC no pudo prepararse. Prueba otra vez en un momento.";
  if (/Windows no dej/i.test(e)) return "Windows no dejó abrir la conexión. Acepta el permiso y prueba otra vez.";
  return e;
}
async function pedirPwLinux(error) {
  const pw = el("input", { type: "password", autocomplete: "off" });
  pw.addEventListener("keydown", e => { if (e.key === "Enter" && pw.value) $("#modal").cerrar(pw.value); });
  return modal("Contraseña de Linux", el("div", {}, el("div", { class: "campo" }, el("label", {}, "Contraseña de Linux"), pw),
    el("p", { class: "muted peq" }, "Se pide una sola vez, para dejar esta PC lista."), error ? el("div", { class: "error", role: "alert" }, textoError(error)) : null),
    [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Preparar esta PC", valor: () => pw.value || null }]);
}
// en una red nueva (un cafe, la escuela) nadie mas puede manejar esta PC hasta que la persona diga que esa red es suya
const TITULO_OTRA_RED = "Estás en otra red", TEXTO_OTRA_RED = "Por seguridad, tus otras PCs no pueden manejar esta PC desde aquí. Si estás en tu casa o confías en esta red, dilo.";
async function confiarEnRed() {
  try {
    const r = await api("/api/agente/red", {});
    if (r.ok) return true;
    aviso(r.error || "No se pudo reconocer esta red. Prueba otra vez.", "mal");
  } catch (e) { aviso(e.message, "mal"); }
  return false;
}
// antes de abrir la ventana del codigo: solo cabe una ventana a la vez
async function enMiRed() {
  const r = await api("/api/agente/red").catch(() => ({ casa: true }));       // un BlockDeck de antes no lo dice
  return r.casa || await confirmar(TITULO_OTRA_RED, TEXTO_OTRA_RED, false, "Esta también es mi red") && await confiarEnRed();
}
async function agregarOtraPC(alTerminar) {
  if (!sesionInfo.agente && !estaPCDaCodigos()) {          // la primera vez esta PC se prepara
    const r = await prepararEstaPC();
    if (!r) return;
    if (!r.ok) return aviso(r.error || "No se pudo crear la invitación.", "mal");
  }
  if (!await enMiRed()) return;
  const { caja, eleccion } = elegirPermiso("ayudante");
  if (!await modal([orbe("pcs"), "Agregar otra PC"], el("div", { class: "columna" }, el("h3", {}, "¿Qué podrá hacer?"), caja),
    [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Crear la invitación", icono: "llave", valor: true }])) return;
  const nueva = () => api("/api/agente/invitar", datosPermiso(eleccion)).catch(e => { if (e.message !== "Sin sesion") aviso(e.message, "mal"); });
  if (await nueva()) await Invitacion.ventana(nueva);
  alTerminar();
}
const DURACIONES = [["siempre", "Sin fin", 0], ["dia", "1 día", 86400], ["semana", "1 semana", 604800], ["mes", "1 mes", 2592000]];
const POR_QUE_NO = { vencido: "El código venció.", quemado: "Se equivocaron 3 veces, así que el código ya no sirve.", usado: "Esa invitación ya se usó." };
const Invitacion = {
  pintar: null,             // con su ventana abierta, quien la pinta; sin ella, el aviso de la esquina
  async mirar() {
    clearTimeout(this.reloj);
    if (!sesionActiva || !soyDueno() || porSSH() || !sesionInfo.agente && !estaPCDaCodigos()) return;
    const r = await api("/api/agente/invitacion").catch(() => null);      // un BlockDeck de antes no lo tiene
    if (r) (this.pintar || this.esquina)(r);
    if (this.pintar || r && (r.codigo || r.piden.length)) this.reloj = setTimeout(() => this.mirar(), 2000);
  },
  // quien quiere entrar y con que. El nombre lo puso la otra PC: por eso se pide que la conozca
  quien(p) {
    const dura = DURACIONES.find(d => d[2] === p.dura) || DURACIONES[0];
    return el("div", { class: "fila-item-txt" }, el("b", {}, `${p.nombre} quiere entrar`),
      el("span", { class: "peq" }, nombrePermiso(p.permiso), " · ", dura[1]), el("span", { class: "peq" }, quePuede(p.permiso, p.puede)),
      p.ya ? el("span", { class: "muted peq" }, "Ya tenía acceso: se cambia por este.") : null,
      p.desde ? el("span", { class: "muted peq" }, `Lo pide desde ${p.desde}`) : null,
      el("span", { class: "muted peq" }, "Acéptala solo si la conoces."));
  },
  botones(p) {
    return [boton("Rechazar", "x", "gris", () => this.contestar(p, false)), boton("Dejar entrar", "check", "", () => this.contestar(p, true))];
  },
  async contestar(p, si) {
    try {
      const r = await api("/api/agente/aceptar", { id: p.id, si });
      if (!r.ok) throw new Error(r.error || "Esa PC ya no está esperando. Haz otra invitación.");
      if (si) { this.entro = p.nombre; await PCNueva.visto(); }
      if (!this.pintar) aviso(si ? `Listo, ${p.nombre} ya puede entrar.` : "Rechazada: no puede entrar.");
    } catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
    await this.mirar();
    if (actual === "ayudantes") PAGINAS.ayudantes.cargar();
  },
  esquina(r) {
    const p = r.piden[0], viejo = $("#bannerPide");
    if (viejo && p && viejo.dataset.pide === p.id) return;
    if (viejo) viejo.remove();
    if (p) $("#esquina").append(el("div", { id: "bannerPide", class: "banner-act", role: "alert", "data-pide": p.id }, orbe("llave", ""), Invitacion.quien(p),
      el("div", { class: "grupo-btn" }, Invitacion.botones(p))));
  },
  // el codigo, la cuenta atras y, cuando alguien lo escribe, Dejar entrar o Rechazar
  async ventana(nueva) {
    const cuerpo = el("div", { class: "columna" }), cuenta = el("p", { class: "cuenta" });
    let visto = null, fin = 0;
    const caso = r => {
      if (r.piden.length) return [r.piden[0].id, () => [el("div", { class: "lista-filas" }, el("div", { class: "fila-item" }, orbe("monitor", ""), this.quien(r.piden[0]))),
        el("div", { class: "grupo-btn centrado" }, this.botones(r.piden[0]))]];
      if (r.codigo) return [r.codigo, () => [casillasCodigo(r.codigo), el("p", { class: "centro" }, PASO_OTRA_PC), cuenta]];
      if (this.entro) return ["entro", () => [alerta("OK", `Listo, ${this.entro} ya puede entrar.`)]];
      return ["fin", () => [el("p", { class: "centro" }, POR_QUE_NO[r.fin] || POR_QUE_NO.vencido),
        el("div", { class: "grupo-btn centrado" }, boton("Otra invitación", "reiniciar", "", async () => { if (await nueva()) this.mirar(); }))]];
    };
    const tic = setInterval(() => { cuenta.textContent = venceTxt(Math.max(0, Math.round((fin - Date.now()) / 1000))); }, 1000);
    this.entro = null;
    this.pintar = r => {
      fin = Date.now() + r.expira_s * 1000;
      const [clave, hacer] = caso(r);
      if (clave !== visto) { visto = clave; vaciar(cuerpo, hacer()); }
      cuenta.textContent = venceTxt(r.expira_s);
    };
    const viejo = $("#bannerPide"); if (viejo) viejo.remove();
    this.mirar();
    await modal([orbe("pcs"), "Invitación para otra PC"], cuerpo, [{ texto: "Cerrar", clase: "gris", valor: null }]);
    clearInterval(tic); this.pintar = null;
    this.mirar();
  }
};
