/* Entrada: ¿Donde esta tu servidor de Minecraft? */
"use strict";

// Pasos de #pantallaBienvenida: "lista" (tus servidores, si hay), "pregunta" (dos tarjetas), "otra" (¿esa PC ya tiene BlockDeck?)
// e "instalar" (como instalarlo alla). Al abrir sin guardados sale la pregunta; con guardados, la lista.
var bvPasoActual = "pregunta";     // var: se puede leer aunque algo llame antes de esta linea
// el foco va al titulo (sin anillo): ningun boton sale "elegido" al abrir, y Tab empieza desde arriba
const enfocarTitulo = caja => { const h = caja && [...caja.querySelectorAll("h1")].find(x => x.getClientRects().length); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); } };
function mostrarBienvenida(msg, accion) {
  if (typeof msg !== "string") msg = "";     // tambien se usa como manejador de clic (llega el evento)
  sesionActiva = false; clearTimeout(reloj); Conectar.parar(); Arranque.quitar(); sessionStorage.removeItem("alAbrirHacer"); sessionStorage.removeItem("alAbrirPermitir");
  titular();
  $("#app").classList.add("oculto"); $("#pantallaLogin").classList.add("oculto");
  $("#pantallaBienvenida").classList.remove("oculto");
  bvAviso(msg, accion);
  bvPaso(serversGuardados(infoLogin).length ? "lista" : "pregunta");
  refrescarGuardados();
}
// aviso corto arriba de la lista; accion = { texto, alClic, id, nivel } (todo opcional)
function bvAviso(msg, accion) {
  accion = accion || {};
  const nivel = accion.nivel || "AVISO";
  // el boton del aviso (ej. Olvidar) no se repite si esa PC ya tiene su papelera en la lista
  const repetido = accion.id && (infoLogin.agentes || []).some(a => a.id === accion.id);
  const btn = accion.texto && !repetido ? boton(accion.texto, "basura", "mini gris", accion.alClic) : null;
  vaciar($("#bvAviso"), msg ? alerta(nivel, msg, null, btn) : null);
  $("#bvAviso").dataset.id = accion.id || "";
}
function refrescarGuardados() {     // la lista puede haber cambiado (PC nueva, olvidada)
  return api("/api/sesion").then(s => {
    infoLogin = s;
    if ($("#pantallaBienvenida").classList.contains("oculto")) return;
    const hay = serversGuardados(s).length;
    if (bvPasoActual === "lista" && !hay) bvPaso("pregunta");
    else if (bvPasoActual === "lista") pintarGuardados();
    else $("#bvPiePregunta").classList.toggle("oculto", !hay);
  }).catch(() => {});
}
// Olvidar desde el inicio (papelera o aviso "Ya no tienes acceso"): se quita de la lista y el aviso
async function olvidarDelInicio(id, nombre) {
  if (!await olvidarPC(id, nombre)) return;
  vaciar($("#bvAviso"));
  infoLogin = { ...infoLogin, agentes: (infoLogin.agentes || []).filter(a => a.id !== id) };
  if (serversGuardados(infoLogin).length) pintarGuardados(); else bvPaso("pregunta");
  refrescarGuardados();
}
// los servidores que ya usaste: esta PC, las PCs con codigo y la PC por IP
function serversGuardados(s) {
  const l = [];
  if ((s.puede_windows || s.puede_local) && (["windows", "local"].includes(s.ultimo_modo) || (s.agente_local && s.agente_local.activo)))
    l.push({ clave: s.puede_windows ? "windows" : "local", ico: "monitor", t: "Esta PC", d: "En esta PC", entrar: () => bvCrearAqui() });
  for (const a of s.agentes || []) if (a.id !== "local")
    l.push({ clave: "agente:" + a.id, ico: "servidor", t: a.nombre || "PC del servidor", d: "Con código", entrar: () => entrarAgente(a.id, a.nombre), olvidar: () => olvidarDelInicio(a.id, a.nombre) });
  if (s.host) l.push({ clave: "ip:" + s.host, ico: "red", t: s.host, d: "Con IP" + (s.usuario ? " · " + s.usuario : ""), entrar: () => entrarPorIP(s) });
  return l;
}
// cada fila: un boton grande (toda la fila entra) y, despues, la papelera
function pintarGuardados() {
  vaciar($("#bvFilas"), serversGuardados(infoLogin).map(x => el("div", { class: "bv-fila" },
    el("button", { type: "button", class: "bv-entrar", onclick: x.entrar },
      Marca.caja(x.clave, x.ico), el("span", { class: "bv-txt" }, el("b", {}, x.t), el("span", {}, x.d)),
      el("span", { class: "bv-entrar-etq" }, "Entrar", ico("flecha"))),
    x.olvidar ? botonIco("basura", "gris bv-olvidar", "Olvidar " + x.t, x.olvidar) : null)));
}
function bvPaso(n) {
  bvPasoActual = n;
  document.querySelectorAll("#pantallaBienvenida .bv-paso").forEach(p => p.classList.toggle("oculto", p.dataset.paso !== n));
  const puede = !!(infoLogin.puede_local || infoLogin.puede_windows), sis = { mac: "Mac" }[infoLogin.sistema];
  $("#bvEstaPC").disabled = !puede;
  $("#bvEstaPCTxt").textContent = puede ? "Créalo o ábrelo aquí" : `Aún no funciona en ${sis || "esta PC"}`;
  $("#bvPiePregunta").classList.toggle("oculto", !serversGuardados(infoLogin).length);
  if (n === "lista") pintarGuardados();
  const caja = $(`#pantallaBienvenida .bv-paso[data-paso="${n}"]`);
  if (n === "lista" || n === "pregunta") caja.querySelector(".login-cab").after($("#bvAviso"));      // sin servidores guardados el aviso tambien se ve
  animarEntrada(caja, "entra-modal");
  enfocarTitulo(caja);
}
// pantalla de entrar: modo "local" (esta PC con Linux) o "remoto" (IP y contrasena)
function bvIrALogin(modo, msg, paso) {
  localStorage.setItem("bienvenidaVista", "1");
  delete $("#loginMsg").dataset.aviso;
  elegirModoLogin(modo); localStorage.setItem("modoLogin", modoLogin);
  mostrarLogin();
  if (msg) $("#loginMsg").textContent = msg;
  $("#loginPaso").textContent = paso || ""; $("#loginPaso").classList.toggle("oculto", !paso);
  if (modo === "remoto" && !$("#lHost").value) $("#lHost").focus(); else $("#lPw").focus();
}
function entrarPorIP(s) {
  $("#lHost").value = s.host || ""; $("#lUser").value = s.usuario || "";
  bvIrALogin("remoto", `Escribe la contraseña de ${s.host}.`);
}
// volver a un paso del inicio (desde el codigo o el login)
const volverAPaso = n => () => { mostrarBienvenida(); bvPaso(n); };
document.querySelectorAll("#pantallaBienvenida [data-ico]").forEach(b => b.prepend(el("span", { class: "bv-ico" }, ico(b.dataset.ico))));
document.querySelectorAll("#pantallaBienvenida [data-ico-btn]").forEach(b => b.prepend(ico(b.dataset.icoBtn)));
// usar el servidor de esta PC: en Windows se entra directo (sin servidor abre "Crear servidor"); en Linux se pide la contrasena
const bvCrearAqui = paso => infoLogin.puede_windows ? entrarWindows() : bvIrALogin("local", null, typeof paso === "string" ? paso : "");
let loginVuelveA = null;     // a que paso del inicio vuelve el Volver del login
$("#bvEstaPC").addEventListener("click", () => { loginVuelveA = "pregunta"; bvCrearAqui(); });
$("#bvOtraPC").addEventListener("click", () => bvPaso("otra"));
$("#bvInvitacion").addEventListener("click", () => pantallaControlar(volverAPaso("pregunta")));
$("#bvSi").addEventListener("click", () => pantallaControlar(volverAPaso("otra")));
$("#bvNo").addEventListener("click", () => bvPaso("instalar"));
$("#bvInstalado").addEventListener("click", () => pantallaControlar(volverAPaso("instalar")));
$("#bvIP").addEventListener("click", () => { loginVuelveA = "otra"; $("#lHost").value = ""; $("#lUser").value = ""; bvIrALogin("remoto"); });
$("#bvAgregar").addEventListener("click", () => { vaciar($("#bvAviso")); bvPaso("pregunta"); });
$("#bvDescargas").addEventListener("click", () => api("/api/abrir_descargas", {}).then(() => aviso("Abriendo la página de descargas...")).catch(e => aviso(e.message, "mal")));
const copiarDe = (sel, listo) => alPortapapeles($(sel).textContent.trim(), listo);
$("#bvCopiar").addEventListener("click", () => copiarDe("#bvComando", "Comando copiado"));
$("#bvCopiarDir").addEventListener("click", () => copiarDe("#bvDireccion", "Dirección copiada"));
document.querySelectorAll("#pantallaBienvenida [data-volver]").forEach(b => b.addEventListener("click", () => bvPaso(b.dataset.volver)));
// Volver del login: al paso del inicio desde donde se llego (si no se sabe, al inicio de siempre)
$("#btnBienvenida").addEventListener("click", () => { Entrando.dejar(); const destino = loginVuelveA; loginVuelveA = null; mostrarBienvenida(); if (destino) bvPaso(destino); });
document.querySelectorAll("#pantallaBienvenida .volver, #btnBienvenida").forEach(b => vaciar(b, ico("volver"), "Volver"));
// Esc = Volver en las pantallas de la entrada (si no hay una ventana abierta)
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || !$("#cubiertaModal").classList.contains("oculto")) return;
  const p = [...document.querySelectorAll(".pantalla-login")].find(x => !x.classList.contains("oculto"));
  const v = p && [...p.querySelectorAll(".volver")].find(x => x.getClientRects().length);
  if (v) { e.preventDefault(); v.click(); }
});

vaciar($("#btnPrender"), ico("energia"), "Prender PC");
$("#btnPrender").addEventListener("click", prenderPC);
document.querySelectorAll("#menu button[data-pag]").forEach(b => {
  b.prepend(ico(b.dataset.ico));
  b.addEventListener("click", () => {
    const p = PAGINAS[b.dataset.pag];
    if (p.grupos) p.abrir(null, true);      // desde el menu se llega al principio de la seccion, no a lo ultimo que se abrio
    irA(b.dataset.pag);
  });
});
["mousemove", "keydown", "click", "wheel"].forEach(t => document.addEventListener(t, () => { ultimaActividad = Date.now(); }, { passive: true }));
