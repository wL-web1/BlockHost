/* Entrar, salir y cambiar de servidor */
"use strict";

let sesionActiva = false, ultimaActividad = Date.now();
let sesionInfo = { modo: "remoto", host: "", usuario: "" };            // con que equipo estamos conectados
let infoLogin = { puede_local: false, usuario_local: "" }, modoLogin = "remoto";
// se termino la sesion: con IP y contrasena se vuelve a pedir la contrasena; con codigo o en esta PC, al inicio
// (quien entro con codigo no tiene IP ni contrasena que escribir)
function sesionTerminada(msg) {
  if (sesionInfo.agente || sesionInfo.windows || sesionInfo.modo === "local" && infoLogin.puede_windows) return mostrarBienvenida(msg, { nivel: "INFO" });
  mostrarLogin(msg);
}
function mostrarLogin(msg) {
  sessionStorage.removeItem("alAbrirHacer"); sessionStorage.removeItem("alAbrirPermitir");          // era para el servidor que no abrio, no para el que se elija ahora
  sesionActiva = false; servidorAbierto = null; clearTimeout(reloj); Conectar.parar(); Arranque.quitar();
  titular();
  $("#app").classList.add("oculto"); $("#pantallaBienvenida").classList.add("oculto"); $("#pantallaLogin").classList.remove("oculto");
  $("#loginPaso").classList.add("oculto");
  if (msg) { $("#loginMsg").textContent = msg; $("#loginMsg").dataset.aviso = "1"; }
  $("#lPw").value = ""; enfocarTitulo($("#formLogin"));
}
let usuarioActual = "", claveAbierta = null;
const claveDe = info => conServidor(info.modo === "agente" ? (info.agente.id === "local" ? (infoLogin.puede_windows ? "windows" : "local") : "agente:" + info.agente.id)
  : info.modo === "windows" ? "windows" : info.modo === "local" ? "local" : "ip:" + (info.host || ""));
// lo que responde /api/sesion -> lo que necesita mostrarApp
const infoDeSesion = (s, otro) => s && s.modo === "agente" && s.agente ? { modo: "agente", agente: s.agente } : otro;

// "contenido/mods", "ajustes/sesion"... para volver al mismo lugar tras actualizar
function seccionActual() {
  const p = PAGINAS[actual], sub = p && (p.tab || p.cat);
  return actual + (typeof sub === "string" && /^[a-z]{1,20}$/.test(sub) ? "/" + sub : "");
}

function mostrarApp(info) {
  if (info.modo === "agente") info.agente = info.agente || {};
  // otro servidor que el que ya estaba en pantalla: se recarga para no mostrar datos del anterior
  const clave = claveDe(info);
  if (claveAbierta && claveAbierta !== clave) return location.reload();
  claveAbierta = clave; servidorAbierto = servidorVisto;
  // con la PC del servidor por codigo, se oculta lo mismo que si estuvieras sentado en ella (modo_real)
  const ag = info.modo === "agente" ? info.agente : null, real = ag ? ag.modo_real : info.modo;
  const local = info.modo === "local" || info.modo === "windows" || (!!ag && ag.id === "local");
  document.body.classList.toggle("modo-windows", real === "windows");
  document.body.classList.toggle("modo-agente", !!ag);
  sesionInfo = { modo: local ? "local" : "remoto", windows: real === "windows", agente: ag,
                 host: local ? "esta PC" : ag ? (ag.nombre || "PC del servidor") : (info.host || ""),
                 usuario: ag ? "" : (local ? info.usuario_local : info.usuario) || info.usuario || "" };
  sesionActiva = true; usuarioActual = sesionInfo.usuario;
  agenteEnCurso = ag && ag.id && ag.id !== "local" ? { id: ag.id, nombre: ag.nombre } : null;
  if (ag && ag.protocolo_ok === false) aviso("Actualiza BlockDeck en la PC del servidor", "mal");
  if (infoLogin.ayudante_viejo && !ayudanteViejoVisto) { ayudanteViejoVisto = true; pantallaAyudanteViejo(); }
  localStorage.setItem("bienvenidaVista", "1");
  Conectar.parar();
  // hasta que Inicio se haya leido y se sepa si hay servidor, se ve el logo: asi nunca parece que empiezas de cero
  const falta = LECTURAS_INICIO.filter(l => !PAGINAS.inicio.leidas.has(l));          // al volver a entrar ya se sabe: no se espera otra vez
  Arranque.esperar(actual === "inicio" ? ["instalado", ...falta] : ["instalado"]);
  $("#pantallaBienvenida").classList.add("oculto"); $("#pantallaLogin").classList.add("oculto"); $("#app").classList.remove("oculto");
  vaciar($("#infoConexion"), ico(sesionInfo.modo === "local" ? "monitor" : "enlace"),
    sesionInfo.modo === "local" ? "Esta PC" : sesionInfo.host || "conectado", ico("abajo"));
  Marca.pintar(); aplicarPermiso(); PCNueva.empezar();
  if (PAGINAS.ajustes) PAGINAS.ajustes.pintarSesion();
  repasarGrupos();
  irA(actual);
  Servidores.alEntrar();
  Pendientes.cargar();
  if (!Actualizacion.info) Actualizacion.revisar(false);
  if (actual !== "inicio") PAGINAS.inicio.cargar().catch(() => {});
  api("/api/instalado", {}).then(e => {     // computadora sin servidor (o creando uno): abrir el asistente "Crear servidor"
    const creando = e.instalando || (e.progreso && !e.progreso.fin), nada = !e.carpeta && !e.servicio;
    $("#menuInstalar").classList.toggle("oculto", !(creando || !e.instalado));
    if (creando || nada) { irA("instalar"); Arranque.quitar(); }
  }).catch(() => {}).then(() => Arranque.listo("instalado"));
  const hacerYa = sessionStorage.getItem("alAbrirHacer"), permitir = sessionStorage.getItem("alAbrirPermitir");
  for (const k of ["alAbrirIr", "alAbrirHacer", "alAbrirPermitir"]) sessionStorage.removeItem(k);
  if (permitir && porSSH()) permitirConCodigo(true);
  if (hacerYa && puedo("prender")) servicio("minecraft", hacerYa === "prender" ? "start" : "stop");          // si alguien juega, pregunta antes
}
async function cerrarSesion() { sesionActiva = false; servidorAbierto = null; await api("/api/logout", {}).catch(() => {}); mostrarBienvenida("Sesión cerrada.", { nivel: "INFO" }); }
// cambiar entre tus servidores: esta computadora, la PC a la que te conectas y las PCs emparejadas con codigo
// olvidar una PC con codigo (pide confirmar); true si se olvido
async function olvidarPC(id, nombre) {
  nombre = nombre || "esta PC";
  if (!await confirmar("Olvidar " + nombre, "Ya no va a salir en tu lista. Para volver a usarla vas a necesitar un código nuevo de esa PC.", true, "Olvidar")) return false;
  try { await api("/api/agente/olvidar", { id }); Marca.olvidar("agente:" + id); aviso(`Listo, se olvidó ${nombre}.`); return true; }
  catch (e) { aviso(e.message, "mal"); return false; }
}
async function cambiarServidor(msg) {
  if (typeof msg !== "string") msg = "";     // tambien se usa como manejador de clic (llega el evento)
  let s = infoLogin;
  try { s = infoLogin = await api("/api/sesion"); } catch { /* se usan los datos que ya habia */ }
  const abierto = sesionActiva ? claveAbierta.split("/")[0] : null, varios = !!abierto && await Servidores.cargar(), lista = [];
  if (s.puede_windows || s.puede_local) lista.push({ clave: s.puede_windows ? "windows" : "local", ico: "monitor", t: "Esta PC", d: "Está en esta PC" });
  if (s.host) lista.push({ clave: "ip:" + s.host, ico: "red", t: s.host, d: `Por IP${s.usuario ? " · " + s.usuario : ""}` });
  const extras = [{ clave: "codigo", ico: "pcs", t: "Controlar un servidor con código", d: "Escribe el código que te muestra la otra PC." },
    { clave: "nuevo", ico: "mas", t: "Conectar por IP y contraseña", d: "Para servidores Linux sin pantalla." }];
  const mostrar = x => varios && x.clave === abierto ? null : opcion(x);      // de la PC abierta salen sus servidores
  const opcion = x => {
    const es = x.clave === abierto;
    return el("button", { type: "button", class: "bv-opcion" + (es ? " abierto" : ""), disabled: es ? "" : null, onclick: () => $("#modal").cerrar(x.clave) },
      Marca.caja(x.clave, x.ico), el("span", { class: "bv-txt" }, el("b", {}, x.t), el("span", {}, es ? "Abierto ahora" : x.d)));
  };
  // PCs emparejadas (clave agente:<id>); cada una con su boton "Olvidar"
  const agentes = new Map();
  for (const a of [...(s.agentes || []), ...(s.agente ? [s.agente] : [])]) if (a.id !== "local") agentes.set(a.id, a.nombre || "PC del servidor");
  const filaAgente = (id, nombre) => varios && "agente:" + id === abierto ? null : el("div", { class: "sel-fila" }, opcion({ clave: "agente:" + id, ico: "servidor", t: nombre, d: "Con código" }),
    "agente:" + id === abierto ? null : botonIco("basura", "gris", "Olvidar " + nombre, () => $("#modal").cerrar({ olvidar: id, nombre })));
  const cajaAgentes = el("div", { class: "bv-opciones" }, [...agentes].map(([id, n]) => filaAgente(id, n)));
  if (!s.agentes) api("/api/agente/buscar", {}).then(r => {     // sin la lista guardada: las que contestan en la red
    for (const a of r.agentes || []) if (a.emparejado && !agentes.has(a.id)) { agentes.set(a.id, a.nombre); cajaAgentes.append(filaAgente(a.id, a.nombre)); }
  }).catch(() => {});
  const elegido = await modal("Tus servidores", el("div", { class: "bv-opciones" }, msg ? alerta("AVISO", msg) : null,
    varios ? Servidores.grupo() : null, varios ? el("h3", { class: "sel-titulo" }, "En otras PCs") : null, lista.map(mostrar), cajaAgentes, extras.map(opcion)), [{ texto: "Cerrar", clase: "gris", valor: null }]);
  if (elegido && (elegido.abrir || elegido.crear || elegido.borrar)) return Servidores.elegir(elegido);
  if (elegido && elegido.olvidar) { await olvidarPC(elegido.olvidar, elegido.nombre); return cambiarServidor(msg); }
  if (!elegido || elegido === abierto) return;
  sesionActiva = false; servidorAbierto = null; servidorVisto = SERVIDOR_PRIMERO;
  await api("/api/logout", {}).catch(() => {});
  if (elegido.startsWith("agente:")) return entrarAgente(elegido.slice(7), agentes.get(elegido.slice(7)));
  if (elegido === "codigo") return pantallaControlar();
  if (elegido === "windows") return entrarWindows();
  if (elegido === "local") return bvIrALogin("local");
  if (elegido === "nuevo") { $("#lHost").value = ""; $("#lUser").value = ""; return bvIrALogin("remoto"); }
  entrarPorIP(s);
}
$("#infoConexion").addEventListener("click", cambiarServidor);

// login: "este equipo es el servidor" (local) o "conectarme a otro equipo" (remoto)
function elegirModoLogin(m) {
  if (m !== "local" || !(infoLogin.puede_local || infoLogin.puede_windows)) m = "remoto";
  modoLogin = m;
  const local = m === "local", win = local && infoLogin.puede_windows;
  $("#lPw").closest(".campo").classList.toggle("oculto", win); $("#lPw").disabled = win;
  document.querySelectorAll("#modoLogin .segmento").forEach(b => {
    const si = b.dataset.modo === m; b.classList.toggle("activo", si); b.setAttribute("aria-pressed", String(si));
  });
  $("#bloqueLocal").classList.toggle("oculto", !local); $("#bloqueRemoto").classList.toggle("oculto", local);
  $("#lHost").disabled = $("#lUser").disabled = local;     // deshabilitados = no se validan
  $("#lPwEtq").textContent = local ? "Contraseña de Linux" : "Contraseña";
  $("#notaLocal").textContent = win ? "El servidor está en esta PC con Windows." : `Usuario: ${infoLogin.usuario_local || "—"}`;
  $("#lError").textContent = ""; $("#lPw").removeAttribute("aria-invalid");
  $("#loginTitulo").textContent = local ? "En esta PC" : "Entrar con IP y contraseña";
  $("#loginAyuda").classList.toggle("oculto", local); $("#btnPrender").classList.toggle("oculto", local); $("#lSinClave").classList.toggle("oculto", local);
  const msg = $("#loginMsg");      // el subtitulo cambia con el modo, salvo que muestre un aviso (ej. "Se cerro la sesion")
  if (!msg.dataset.aviso) msg.textContent = win ? "El servidor está en esta PC." : local ? "Escribe tu contraseña de Linux." : "Escribe los datos de la PC del servidor.";
}
document.querySelectorAll("#modoLogin .segmento").forEach(b => {
  b.addEventListener("click", () => { elegirModoLogin(b.dataset.modo); localStorage.setItem("modoLogin", modoLogin); $("#lPw").focus(); });
  b.addEventListener("keydown", ev => {
    if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
    elegirModoLogin(modoLogin === "local" ? "remoto" : "local"); localStorage.setItem("modoLogin", modoLogin);
    $(`#modoLogin .segmento[data-modo="${modoLogin}"]`).focus(); ev.preventDefault();
  });
});
async function buscarEnRed() {
  const caja = $("#resBuscar"), btn = $("#btnBuscar");
  btn.disabled = true;
  vaciar(caja, el("span", { class: "muted peq buscando" }, el("span", { class: "girando", "aria-hidden": "true" }), "Buscando en tu red... (unos segundos)"));
  let r;
  try { r = await api("/api/buscar", {}); }
  catch { return vaciar(caja, el("span", { class: "muted peq" }, "No se pudo buscar. Escribe la IP.")); }
  finally { btn.disabled = false; }
  const lista = r.encontrados || [];
  if (!lista.length) return vaciar(caja, el("span", { class: "muted peq" }, "No se encontró nada. Escribe la IP."));
  const chips = el("div", { class: "chips" }, lista.map(x => el("button", {
    type: "button", class: "chip chip-pc" + (x.propia ? " propia" : "") + (x.ip === $("#lHost").value.trim() ? " activo" : ""), "aria-pressed": String(x.ip === $("#lHost").value.trim()),
    title: x.propia ? "Es esta misma PC" : "Usar esta IP",
    onclick: ev => {
      $("#lHost").value = x.ip;
      marcarUno(chips, ev.currentTarget);
      ($("#lUser").value ? $("#lPw") : $("#lUser")).focus();
    } }, ico(x.propia ? "monitor" : "servidor"), `${x.nombre || "Sin nombre"} · ${x.ip}`, x.propia ? el("span", { class: "etq-propia" }, "esta PC") : null)));
  vaciar(caja, el("span", { class: "muted peq" }, lista.length === 1 ? "Encontré 1 PC, tócala para usarla:" : `Encontré ${lista.length} PCs, toca una para usarla:`), chips);
}
$("#btnBuscar").addEventListener("click", buscarEnRed);
vaciar($("#btnBuscar"), ico("buscar"), "Buscar");

// entrar por IP o en esta PC. Quien toca Volver ya no entra, aunque la PC conteste despues
const Entrando = {
  turno: 0, hay: false,
  empezar() { this.hay = true; return ++this.turno; },
  sigue(turno) { return turno === this.turno; },
  acabar(turno) { if (this.sigue(turno)) this.quieto(); },
  dejar() { this.turno++; if (this.hay) api("/api/logout", { cancelar: true }).catch(() => {}); this.quieto(); },
  quieto() { this.hay = false; $("#lBtn").disabled = false; $("#lBtn").textContent = "Entrar"; }
};
$("#formLogin").addEventListener("submit", async ev => {
  ev.preventDefault();
  if (modoLogin === "local" && infoLogin.puede_windows) return entrarWindows();
  const local = modoLogin === "local", pw = $("#lPw").value;
  // "pw" es el nombre del contrato v3; "password" se manda tambien por compatibilidad con la version anterior
  const datos = local ? { modo: "local", pw, password: pw }
    : { modo: "remoto", host: $("#lHost").value.trim(), usuario: $("#lUser").value.trim(), pw, password: pw };
  sessionStorage.removeItem("alAbrirPermitir");          // lo que se marco en un intento anterior no cuenta para este
  $("#lError").textContent = ""; $("#lPw").removeAttribute("aria-invalid"); $("#lBtn").disabled = true; $("#lBtn").textContent = "Conectando...";
  const turno = Entrando.empezar();
  try {
    let r = await api("/api/login", datos);
    if (!Entrando.sigue(turno)) return;
    if (r.huella_nueva && !local) {
      const ok = await modal([orbe("llave", "naranja"), "PC nueva"], el("div", {}, el("p", {}, `Es la primera vez que este programa se conecta a ${datos.host}. Esta es su huella digital:`),
        el("div", { class: "mono" }, r.huella_nueva), el("p", { class: "muted peq" }, "Si es la PC de tu servidor, puedes confiar.")),
        [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Confiar", valor: true }]);
      if (!ok) throw new Error("Conexión cancelada.");
      r = await api("/api/login", { ...datos, huella: r.huella_nueva });
      if (!Entrando.sigue(turno)) return;
    }
    if (r.error || r.ok === false) throw new Error(r.error || "No se pudo entrar.");
    $("#lPw").value = "";
    localStorage.setItem("modoLogin", modoLogin);
    if (r.sincronizados && r.sincronizados.length) aviso("PC del servidor actualizada: " + r.sincronizados.join(", "));
    let s = null; try { s = await api("/api/sesion"); } catch { /* se usan los datos del formulario */ }
    // no guarda la contrasena: esta PC recibe su propia llave. Lo hace mostrarApp, porque al venir de otro servidor la pagina se recarga
    if (!local && $("#lNoPedir").checked) { $("#lNoPedir").checked = false; sessionStorage.setItem("alAbrirPermitir", "1"); }
    mostrarApp(infoDeSesion(s, local ? { modo: "local", host: "", usuario: (s && (s.usuario_local || s.usuario)) || infoLogin.usuario_local }
      : { modo: "remoto", host: datos.host, usuario: datos.usuario }));
  } catch (e) { if (!Entrando.sigue(turno)) return; $("#lError").textContent = textoError(e.message); $("#lPw").setAttribute("aria-invalid", "true"); $("#lPw").focus(); }
  finally { Entrando.acabar(turno); }
});
// el servidor corre en esta misma PC con Windows: no hay contrasena
async function entrarWindows() {
  $("#lError").textContent = "";
  const turno = Entrando.empezar();
  try {
    await api("/api/login", { modo: "windows" });
    if (!Entrando.sigue(turno)) return;
    localStorage.setItem("modoLogin", "local"); localStorage.setItem("bienvenidaVista", "1");
    let s = null; try { s = infoLogin = await api("/api/sesion"); } catch { /* se usan los datos que ya habia */ }
    mostrarApp(infoDeSesion(s, { modo: "windows", host: "", usuario: infoLogin.usuario_local }));
  } catch (e) { if (Entrando.sigue(turno)) mostrarBienvenida(textoError(e.message)); }
  finally { Entrando.acabar(turno); }
}
