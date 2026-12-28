/* BlockDeck - interfaz: lo ultimo que se carga. Las pantallas estan en js/ (el orden, en index.html).
   Todo el texto se inserta con textContent (nunca innerHTML con datos). */
"use strict";

crearPaginas();
BarraSup.empezar();
Franja.empezar();
Sonidos.empezar();
CambiosGusto.empezar();
Buscador.empezar();
Arranque.alQuitar.push(() => { if (PAGINAS.inicio.leidas) PAGINAS.inicio.recorrido(); });          // el recorrido espera a que Inicio se vea
// fuera de Inicio tambien se lee el estado: la franja de abajo siempre dice como va la PC (minimizada, no hace falta)
setInterval(() => { if (sesionActiva && actual !== "inicio" && !document.hidden) PAGINAS.inicio.cargar().catch(() => {}); }, 15000);
document.addEventListener("visibilitychange", () => { if (sesionActiva && !document.hidden) PAGINAS.inicio.cargar().catch(() => {}); });
setInterval(() => Pendientes.cargar(), 20000);
setInterval(async () => {
  api("/api/ping").catch(() => {});
  if (sesionActiva && !sesionInfo.windows && !sesionInfo.agente && Date.now() - ultimaActividad > 20 * 60 * 1000 && !Pendientes.hayEsperaVacio()) {
    await api("/api/logout", { inactividad: true }).catch(() => {});
    sesionTerminada("Se cerró la sesión porque llevaba un rato sin uso.");
  }
}, 15000);

// arranque
Gustos.recordar();          // ya estan todos los archivos: antes no se puede pedir nada
(async () => {
  try {
    const s = await api("/api/sesion");
    $("#lHost").value = s.host || ""; $("#lUser").value = s.usuario || "";
    infoLogin = s; AlCerrar.empezar(s.junto_al_reloj);
    Actualizacion.version = s.version || ""; Actualizacion.pintar();          // se sabe desde el principio, con o sin internet
    elegirModoLogin(localStorage.getItem("modoLogin") || (s.ultimo_modo === "windows" ? "local" : s.ultimo_modo) || (s.puede_local ? "local" : "remoto"));
    if (pagInicial) {
      const [sec, ...resto] = resolver(pagInicial), sub = resto.join("/");
      if (PAGINAS[sec] && TITULOS[sec]) { actual = sec; if (sub && PAGINAS[sec].abrir) PAGINAS[sec].abrir(sub, true); }
    }
    if (!s.conectado && s.puede_windows && s.ultimo_modo === "windows") return entrarWindows();
    if (!s.conectado && s.ultimo_agente) return entrarUltimoAgente(s.ultimo_agente.id, s.ultimo_agente.nombre);
    if (s.conectado && s.modo === "agente") mostrarApp(infoDeSesion(s, { modo: "agente", agente: { id: "" } }));
    else if (s.conectado && s.modo === "windows") mostrarApp({ modo: "windows", host: "", usuario: s.usuario_local });
    else if (s.conectado) mostrarApp(s.modo === "local" ? { modo: "local", host: "", usuario: s.usuario_local || s.usuario } : { modo: "remoto", host: s.host, usuario: s.usuario });
    else mostrarBienvenida();     // inicio: tus servidores y las formas de empezar
  } catch (e) { Arranque.quitar(); if (!$("#pantallaPin").classList.contains("oculto")) return; $("#pantallaLogin").classList.remove("oculto"); $("#loginMsg").textContent = e.message; }
})();
