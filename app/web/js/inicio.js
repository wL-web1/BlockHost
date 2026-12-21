/* Inicio: estado del servidor, direcciones y jugadores */
"use strict";

// ============================================================ INICIO
const histCPU = [], histRAM = [];
const botonCopiar = t => botonIco("copiar", "mini gris", "Copiar " + t, () => navigator.clipboard.writeText(t).then(() => aviso("Copiado: " + t)));
const ESTADOS_SRV = { linea: ["ok", "Prendido"], lento: ["aviso", "Responde lento"], durmiendo: ["dormido", "Durmiendo"],
  despertando: ["aviso", "Despertando"], iniciando: ["aviso", "Prendiendo"], apagado: ["critico", "Apagado"] };
definir("inicio", {
  cada: () => 8000,
  crear(r) {
    this.iconoSrv = el("img", { alt: "", src: "/icono.png", class: "srv-img", width: 72, height: 72 });
    this.nombreSrv = el("h2", { class: "srv-nombre", "data-no-tr": "" }, tr("Mi servidor"));
    this.btnNombre = botonIco("lapiz", "mini gris btn-nombre", "Cambiar el nombre", () => this.editarNombre());
    this.cajaNombre = el("div", { class: "srv-nombre-fila" }, this.nombreSrv, this.btnNombre);
    this.datosSrv = el("div", { class: "srv-datos" });
    this.accionesSrv = el("div", { class: "grupo-btn no-mirar" });
    this.notaSrv = el("div");
    this.stats = el("div", { class: "stats" });
    this.dirs = el("div");
    this.btnEditar = boton("Editar", "lapiz", "gris mini", () => this.editarDirs());
    const invitar = boton("Invitar", "jugadores", "mini", () => irA("invitar")); invitar.id = "btnInvitar";
    this.jug = el("div");
    this.alertas = el("div", { class: "columna" });
    this.lento = el("div");
    this.estado = el("div"); this.salida = nuevaSalida();
    this.diag = el("div");
    this.queSigue = el("div");
    this.pasos = el("div");
    this.tecnico = masDetalles("Cómo va la PC", this.stats); this.tecnico.classList.add("como-va");
    this.hero = el("section", { class: "tarjeta hero" },
      el("div", { class: "hero-fila" }, this.iconoSrv, el("div", { class: "hero-txt" }, this.cajaNombre, this.datosSrv), el("span", { class: "espacio" }), this.accionesSrv),
      this.notaSrv);
    this.tarjetaDirs = el("section", { class: "tarjeta" }, h3(0, 0, "Cómo entrar", el("span", { class: "acciones" }, this.btnEditar, invitar)), this.dirs);
    vaciar(r,
      this.hero,
      this.queSigue,
      this.diag,
      this.estado,
      this.lento,
      this.alertas,
      resultado(this.salida),
      this.pasos,
      el("div", { class: "rejilla dos" },
        this.tarjetaDirs,
        el("section", { class: "tarjeta", id: "jugandoAhora" }, h3(0, 0, "Jugando ahora", el("span", { class: "acciones" }, boton("Ver jugadores", null, "gris mini", () => irA("jugadores")))), this.jug)),
      this.tecnico);
  },
  async cargar() {
    // servidor dormido: se pregunta cada ~30 s, sin esperar; si falla (version vieja) se ignora
    if (!this.despHora || Date.now() - this.despHora > 30000) {
      const primera = !this.despHora; this.despHora = Date.now();
      const p = api("/api/despertador").then(d => { const antes = (this.desp || {}).estado; this.desp = d; if (!primera && antes !== d.estado && ultimoEstado) this.pintarMc(ultimoEstado); }).catch(() => {});
      if (primera) await Promise.race([p, new Promise(r => setTimeout(r, 1500))]);
    }
    if (!this.proyHora || Date.now() - this.proyHora > 60000) {
      this.proyHora = Date.now();
      api("/api/proyecto").then(p => { this.p = p; this.pintarDirs(); }).catch(() => {});
    }
    if (!this.iconoPedido) {
      this.iconoPedido = true;
      api("/api/icono", {}).then(r => { if (r.png) this.iconoSrv.src = "data:image/png;base64," + r.png; }).catch(() => {});
    }
    this.datosGuia();
    let e;
    try { e = await api("/api/estado"); this.sinRespuesta = false; }
    catch (err) { if (err.message !== "Sin sesion") { this.sinRespuesta = true; Guia.pintar(this); err.yaSeVe = actual === "inicio"; } throw err; }
    ultimoEstado = e;
    vaciar($("#infoHora"), new Date().toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" }));
    const mem = e.memoria, cpu = e.cpu.uso_pct ?? 0, temp = e.temperatura.max_c, disco = e.disco.usado_pct ?? 0;
    histCPU.push(cpu); histRAM.push(mem.usada_pct); if (histCPU.length > 60) { histCPU.shift(); histRAM.shift(); }
    const stat = (icono, nom, pct, texto, det, c) => dato(icono, nom, texto, det, barra(pct, c, "inicio-" + icono));
    vaciar(this.stats,
      stat("cpu", "Procesador", cpu, num(cpu, 0) + "%", `${e.sistema.nucleos} núcleos`),
      stat("ram", "Memoria", mem.usada_pct, num(mem.usada_pct, 0) + "%", `${mbTxt(mem.usada_mb)} de ${mbTxt(mem.total_mb)}`),
      stat("temp", "Temperatura", temp || 0, temp ? num(temp, 0) + " °C" : "—", temp >= 80 ? "Caliente" : "Normal", temp >= 80 ? "rojo" : temp >= 70 ? "naranja" : "verde"),
      stat("disco", "Disco", disco, num(disco, 0) + "%", `${num(e.disco.libre_gb)} GB libres`));
    vaciar(this.alertas, (e.alertas || []).filter(a => a.nivel !== "OK").map(a => alerta(a.nivel, a.mensaje)));
    this.pintarMc(e);
  },
  // lo que usa la guia ("¿Que sigue?" y "Primeros pasos") ademas del estado: se pide de vez en cuando y sin esperar
  datosGuia() {
    const viejo = (k, ms) => { if (this[k] && Date.now() - this[k] < ms) return false; this[k] = Date.now(); return true; };
    const luego = () => Guia.pintar(this);
    // sin servidor se vuelve a preguntar seguido: en cuanto se crea, sale el boton Prender
    if (this.instalado !== true && viejo("instHora", this.instalado === false ? 5000 : 60000))
      api("/api/instalado", {}).then(i => { this.instalado = !!(i.instalado || i.carpeta || i.servicio); }).catch(() => { this.instalado ??= null; })
        .then(() => { if (ultimoEstado) this.pintarMc(ultimoEstado); });
    if (((this.p || {}).direcciones || []).some(d => d.nota === Paso.nota) && viejo("pasoHora", 1800000)) Paso.revisar().catch(() => {});
    if (viejo("jugHora", 30000)) api("/api/jugadores").then(j => { ultimosJugadores = j; luego(); }).catch(() => {});
    if (viejo("respHora", 300000)) api("/api/respaldos").then(rs => { guardarInfoRespaldos(rs); luego(); }).catch(() => {});
  },
  async revisar(manual) {
    if (this.diagCargando) return;
    this.diagCargando = true; this.diagHora = Date.now();
    try { this.d = await api("/api/diagnostico"); this.pintarDiag(); if (manual && !this.visibles().length) aviso("No encontré problemas. Todo se ve bien."); }
    catch (e) { if (manual) aviso(e.message, "mal"); }
    finally { this.diagCargando = false; }
  },
  visibles() {
    const ocultos = JSON.parse(sessionStorage.getItem("diagOcultos") || "[]");
    return ((this.d || {}).problemas || []).filter(p => !ocultos.includes(p.id + "|" + p.titulo));
  },
  pintarDiag() {
    const lista = this.visibles();
    Guia.pintar(this);
    if (!lista.length) return vaciar(this.diag);
    const NIVEL = { mal: "CRITICO", aviso: "AVISO", info: "INFO" };
    const grave = lista.some(p => p.nivel === "mal");
    // lo que hay que arreglar va antes que nada; un dato suelto no le quita el lugar a tu servidor
    const sitio = lista.every(p => p.nivel === "info") ? this.tecnico : this.estado;
    if (this.diag.nextSibling !== sitio) sitio.before(this.diag);
    vaciar(this.diag, el("section", { class: "tarjeta diag" + (grave ? " grave" : "") },
      h3(0, 0, grave ? "Qué pasó" : "Para que sepas", el("span", { class: "acciones" },
        boton("Copiar para pedir ayuda", "copiar", "gris mini", () => this.copiarAyuda()),
        boton("Ver registro", "registro", "gris mini", () => this.verRegistro()))),
      el("div", { class: "columna" }, lista.map(p => alerta(NIVEL[p.nivel] || "INFO", p.titulo, p.texto,
        p.arreglo ? boton(p.arreglo.texto || "Arreglar", p.arreglo.accion ? "varita" : "flecha", "mini", () => this.arreglar(p)) : null,
        p.nivel !== "mal" ? botonIco("x", "mini gris", "Ocultar", () => this.ocultar(p)) : null)))));
  },
  ocultar(p) {
    const o = JSON.parse(sessionStorage.getItem("diagOcultos") || "[]"); o.push(p.id + "|" + p.titulo);
    sessionStorage.setItem("diagOcultos", JSON.stringify(o)); this.pintarDiag();
  },
  async arreglar(p) {
    const a = p.arreglo;
    if (a.ir) return irA(a.ir);
    if (a.accion.tipo === "aceptar_eula") {
      const r = await modal([orbe("info"), "Licencia de Minecraft (EULA)"], el("div", { class: "columna" },
        el("p", {}, "Mojang pide aceptar su licencia para prender el servidor. Puedes leerla completa antes de decidir."),
        el("div", {}, boton("Leer la EULA", "enlace", "gris mini", () => api("/api/instalar/eula", {}).catch(e => aviso(e.message, "mal"))))),
        [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "La leí y la acepto", valor: true }]);
      if (!r) return;
      return hacer({ ...a.accion, acepto: true }).then(() => this.revisar(false));
    }
    if (a.confirmar && !await confirmar(p.titulo, a.confirmar, false, a.texto || "Arreglar")) return;
    const r = await hacer(a.accion);
    if (r.ok) setTimeout(() => this.revisar(false), 1500);
  },
  textoAyuda() {
    const d = this.d || {}, s = d.servicio || {};
    return ["Hola, mi servidor de Minecraft tiene un problema. Esto dice BlockHost:", "",
      ...(d.problemas || []).map(p => `- ${p.titulo}${p.linea ? "  [" + p.linea + "]" : ""}`),
      "", `Estado: ${s.activo || "?"} (${s.sub || "?"}), resultado: ${s.resultado || "?"}, reinicios: ${s.reinicios ?? "?"}`,
      ultimoEstado && ultimoEstado.minecraft && ultimoEstado.minecraft.estado && ultimoEstado.minecraft.estado.version ? "Minecraft: " + ultimoEstado.minecraft.estado.version : "",
      "", "Registro (sin IPs ni contraseñas):", "```", d.registro || "(vacío)", "```"].join("\n");
  },
  copiarAyuda() {
    navigator.clipboard.writeText(this.textoAyuda()).then(() => aviso("Copiado. Pégalo en Discord o donde pidas ayuda. Ya no tiene IPs ni contraseñas."));
  },
  verRegistro() {
    const d = this.d || {};
    modal([orbe("registro"), "Registro del servidor"], el("div", { class: "columna" },
      el("p", { class: "muted peq" }, (d.crash ? `Incluye el informe del cierre ${d.crash}. ` : "") + "Ya no tiene IPs, contraseñas ni nombres de tus carpetas."),
      el("pre", { class: "registro-diag", tabindex: "0", role: "group", "aria-label": "Registro" }, d.registro || "(vacío)")),
      [{ texto: "Copiar para pedir ayuda", clase: "gris", icono: "copiar", valor: () => this.copiarAyuda() }, { texto: "Cerrar" }]);
  },
  dormido() { const d = this.desp || {}; return d.estado === "durmiendo" || d.estado === "despertando"; },
  pintarMc(e) {
    const mc = e.minecraft || {}, est = mc.estado || {}, sv = (e.servicios || {}).minecraft || {};
    const desp = (this.desp || {}).estado;
    const st = est.en_linea ? "linea" : est.lento ? "lento" : desp === "durmiendo" ? "durmiendo" : desp === "despertando" ? "despertando" : sv.activo ? "iniciando" : "apagado";
    const sinServidor = this.instalado === false && !sv.activo;     // null = no se pudo saber: se trata como que si hay
    const [cls, txt] = sinServidor ? ["gris", "Sin servidor"] : ESTADOS_SRV[st];
    this.st = st;
    if (["linea", "lento", "durmiendo"].includes(st)) Guia.marcarPrendido();
    const pill = () => el("span", { class: "pill " + cls, title: st === "durmiendo" ? "Se prende solo cuando alguien intenta entrar" : null }, txt);
    const prendido = !!sv.activo;
    // barra superior: estado + un boton principal
    vaciar($("#estadoSrv"), pill());
    const sinBotones = sinServidor || this.instalado === undefined && !prendido;     // no se ofrece prender lo que no existe
    vaciar($("#accionSrv"), sinBotones ? null : prendido ? boton("Apagar", "stop", "gris", () => servicio("minecraft", "stop"))
      : boton("Prender", "play", "verde", () => servicio("minecraft", "start")));
    // tarjeta del servidor
    const partes = [est.version ? `Minecraft ${est.version}` : null,
      est.en_linea ? `${est.jugadores} / ${est.max_jugadores} jugadores` : null,
      prendido && sv.activo_s != null ? `prendido hace ${dur(sv.activo_s)}` : null].filter(Boolean);
    const pintarFluidez = () => vaciar(this.lento, this.st === "linea" ? Fluidez.causa(this, pintarFluidez) : null);
    if (st === "linea") Fluidez.medir(120, () => { if (ultimoEstado) this.pintarMc(ultimoEstado); });
    pintarFluidez();
    vaciar(this.datosSrv, pill(), st === "linea" && Fluidez.hay() ? Fluidez.pastilla() : null, partes.map(t => el("span", { class: "muted" }, t)));
    const revisarBtn = botonIco("seguridad", "gris", "Buscar problemas", () => this.revisar(true));
    vaciar(this.accionesSrv, sinBotones ? null : prendido
      ? [revisarBtn, boton("Reiniciar", "reiniciar", "gris", () => servicio("minecraft", "restart")), boton("Apagar", "stop", "rojo", () => servicio("minecraft", "stop"))]
      : [revisarBtn, boton("Prender", "play", "verde", () => servicio("minecraft", "start"))]);
    // diagnostico: al entrar, cuando cambia el estado y cada 2 min (si hay problema, cada 30 s)
    const firma = st + "|" + (sv.estado || "") + "|" + (sv.reinicios || 0);
    const problema = /failed/.test(sv.estado || "") || st === "lento";
    if (firma !== this.diagFirma || Date.now() - (this.diagHora || 0) > (problema ? 30000 : 120000)) { this.diagFirma = firma; this.revisar(false); }
    vaciar(this.notaSrv, st === "durmiendo" ? el("p", { class: "muted peq nota-dormido" }, ico("luna"), "Se apagó porque nadie jugaba. Se prende solo cuando alguien intenta entrar.") : null);
    this.hero.dataset.cielo = prendido && st !== "durmiendo" ? "dia" : st === "durmiendo" ? "noche" : "gris";
    const nombres = est.nombres || [];
    vaciar(this.jug, nombres.length
      ? el("div", { class: "chips-jug" }, nombres.map(n => el("span", { class: "chip-jug en-linea" + (esNuevo("inicio", n) ? " entra" : ""), title: n.startsWith(".") ? "Bedrock" : "Java" }, avatar(n), el("span", {}, n))))
      : est.en_linea ? vacioBonito("fogata", "Nadie está jugando", "Cuando alguien entre, sale aquí.", botonInvitar())
        : vacioBonito("fogata-apagada", "Aquí ves quién juega", "Cuando el servidor esté prendido.", boton("Ver quién puede entrar", "candado", "mini gris", () => irASub("jugadores", "lista"))));
    Guia.pintar(this);
  },
  pintarDirs() {
    const p = this.p; if (!p) return;
    Guia.pintar(this);
    if (!this.editandoNombre) this.nombreSrv.textContent = !p.nombre || p.nombre === "Mi servidor" ? tr("Mi servidor") : p.nombre;
    const lista = p.direcciones || [];
    if (!lista.length) return vaciar(this.dirs, vacioBonito("letrero", "Sin direcciones", "Agrega lo que tus amigos escriben en Minecraft para entrar.",
      boton("Agregar direcciones", "mas", "mini", () => this.editarDirs(true))));
    vaciar(this.dirs, el("div", { class: "lista-dirs" }, lista.map(d => {
      const completa = d.direccion + (d.puerto ? ":" + d.puerto : "");
      return el("div", { class: "fila-dir" },
        el("div", { class: "dir-txt" }, el("b", { "data-no-tr": "" }, d.para), d.nota ? crudo(d.nota, "muted peq") : null),
        el("code", { class: "dir-valor" }, completa), botonCopiar(completa));
    })));
  },
  // cambiar el nombre en la misma tarjeta: Enter guarda, Escape cancela
  editarNombre() {
    if (this.editandoNombre) return;
    this.editandoNombre = true;
    const antes = (this.p && this.p.nombre) || this.nombreSrv.textContent;
    const inp = el("input", { type: "text", class: "srv-nombre-campo", value: antes, maxlength: "40", "aria-label": "Nombre del servidor", spellcheck: "false" });
    const ok = botonIco("check", "mini", "Guardar nombre", () => terminar(true));
    const no = botonIco("x", "mini gris", "Cancelar", () => terminar(false));
    let listo = false;
    const terminar = async guardarlo => {
      if (listo) return; listo = true;
      const nuevo = inp.value.trim();
      if (guardarlo && nuevo && nuevo !== antes) {
        inp.disabled = ok.disabled = no.disabled = true;
        const r = await guardarNombreServidor(nuevo);
        if (!r) { listo = false; inp.disabled = ok.disabled = no.disabled = false; inp.focus(); return; }
      } else if (guardarlo && !nuevo) { listo = false; aviso("Escribe un nombre.", "mal"); inp.focus(); return; }
      this.editandoNombre = false;
      this.nombreSrv.textContent = (this.p && this.p.nombre) || antes;
      vaciar(this.cajaNombre, this.nombreSrv, this.btnNombre);
      this.btnNombre.focus();
    };
    inp.addEventListener("keydown", e => {
      if (e.key === "Enter") { e.preventDefault(); terminar(true); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); terminar(false); }
    });
    vaciar(this.cajaNombre, inp, ok, no);
    inp.focus(); inp.select();
  },
  async editarDirs(conSugeridas) {
    let p = this.p;
    if (!p) { try { p = this.p = await api("/api/proyecto"); } catch (e) { return aviso(e.message, "mal"); } }
    let filas = (p.direcciones.length ? p.direcciones : (conSugeridas ? p.sugeridas : [])).map(d => ({ ...d }));
    if (!filas.length) filas = [{ para: "", direccion: "", puerto: "", nota: "" }];
    const caja = el("div", { class: "editor-dirs" });
    const botonesExtra = el("div", { class: "grupo-btn" });
    const pintar = () => {
      vaciar(caja, filas.map((d, i) => {
        const campo = (k, ph, extra) => { const c = el("input", { type: "text", value: d[k] || "", placeholder: ph, "aria-label": ph, ...extra });
          c.addEventListener("input", () => { d[k] = c.value; }); return c; };
        return el("div", { class: "editor-fila" },
          campo("para", "Para (ej. Java por internet)", { maxlength: "40" }),
          campo("direccion", "Dirección (ej. algo.ply.gg)", { maxlength: "100", spellcheck: "false" }),
          campo("puerto", "Puerto", { maxlength: "5", inputmode: "numeric", class: "corto" }),
          campo("nota", "Nota (opcional)", { maxlength: "80" }),
          botonIco("basura", "gris", "Quitar", () => { filas.splice(i, 1); pintar(); }));
      }));
      vaciar(botonesExtra,
        filas.length < 12 ? boton("Agregar fila", "mas", "mini gris", () => { if (filas.length < 12) { filas.push({ para: "", direccion: "", puerto: "", nota: "" }); pintar(); } }) : null,
        p.sugeridas.length ? boton("Agregar las de casa", "inicio", "mini gris", () => { filas.push(...p.sugeridas.map(x => ({ ...x }))); filas = filas.filter(f => f.para || f.direccion).slice(0, 12); pintar(); }) : null);
    };
    pintar();
    const prom = modal("Cómo entrar", el("div", { class: "columna" },
      caja, botonesExtra),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "check", valor: true }]);
    $("#modal").classList.add("ancho");
    const ok = await prom;
    $("#modal").classList.remove("ancho");
    if (!ok) return;
    try {
      const r = await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: filas });
      if (r.error) return aviso(r.error, "mal");
      aviso("Direcciones guardadas", "bien");
      this.p = await api("/api/proyecto"); this.pintarDirs();
    } catch (e) { aviso(e.message, "mal"); }
  }
});

// ============================================================ GUIA: "¿Que sigue?", "Primeros pasos" y la pagina Ayuda
// Todo sale del estado que Inicio ya lee: nada de esto cambia el servidor por si solo.
const DIR_DE_CASA = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|\[?::1|\[?fe80)|\.(local|lan|home)$/i;
const esDirInternet = d => !!(d && String(d.direccion || "").trim()) && !DIR_DE_CASA.test(String(d.direccion).trim());
const DIA_S = 86400;
let infoRespaldos = null;     // { n, diario: true/false (Windows) o null (Linux: lo hace la PC sola), ultimo: segundos }
function guardarInfoRespaldos(rs) {
  const lista = (rs && rs.respaldos) || [];
  infoRespaldos = { n: lista.length, diario: rs && rs.diario ? !!rs.diario.respaldo_diario : null, ultimo: lista.length ? lista[0].fecha : 0 };
}
const irASub = (seccion, sub) => irA(seccion + "/" + sub);
const Guia = {
  clave: base => base + ":" + (claveAbierta || "?"),
  pasosOcultos() { return localStorage.getItem(this.clave("guiaPasosOcultos")) === "1"; },
  mostrarPasos() { localStorage.removeItem(this.clave("guiaPasosOcultos")); this.firma = null; irA("inicio"); if (PAGINAS.inicio) this.pintar(PAGINAS.inicio); },
  marcarPrendido() { localStorage.setItem(this.clave("guiaPrendido"), "1"); },
  // lo que se sabe del servidor; null = todavia no se sabe (no se marca ni se sugiere)
  datos(ini) {
    const j = ultimosJugadores, wl = j && typeof j.whitelist_activa === "boolean" ? { activa: j.whitelist_activa, nombres: j.lista_blanca || [] } : null;
    const r = infoRespaldos, dirs = ini.p ? ini.p.direcciones || [] : null;
    const prendido = localStorage.getItem(this.clave("guiaPrendido")) === "1" || !!(r && r.n);
    const diario = !r ? null : r.diario !== null ? r.diario : r.ultimo > Date.now() / 1000 - 2 * DIA_S;
    const grave = ((ini.d || {}).problemas || []).some(p => p.nivel === "mal");
    return { sinRespuesta: !!ini.sinRespuesta, instalado: ini.instalado, st: ini.st, grave, wl, respaldos: r, diario, dirs, prendido };
  },
  // la UNA cosa que conviene hacer ahora (en orden de importancia)
  siguiente(s, ini) {
    const remoto = sesionInfo.modo !== "local";
    if (s.sinRespuesta) return remoto
      ? { icono: "energia", color: "rojo", titulo: "La PC del servidor no responde", texto: "Puede estar apagada o sin internet.", boton: ["Prender la PC", "energia", () => this.prenderPC()] }
      : { icono: "alerta", color: "rojo", titulo: "No se pudo leer el servidor", texto: "Prueba otra vez en unos segundos.", boton: ["Reintentar", "reiniciar", () => programar()] };
    if (s.instalado === false) return { icono: "descarga", titulo: "Todavía no hay servidor", texto: "Créalo en unos pocos pasos.", boton: ["Crear servidor", "mas", () => irA("instalar")] };
    if (s.grave) return { icono: "alerta", color: "rojo", titulo: "El servidor tuvo un problema", texto: "Abajo dice qué pasó y cómo arreglarlo.", boton: ["Ver qué pasó", "flecha", () => this.verTarjeta(ini.diag)] };
    if (!s.st) return null;
    if (s.st === "iniciando" || s.st === "despertando") return { icono: "reloj", espera: true, titulo: "El servidor está prendiendo", texto: "Espera 1 o 2 minutos." };
    if (s.st === "apagado") return { icono: "play", titulo: "El servidor está apagado", texto: "Préndelo para poder jugar.", boton: ["Prender", "play", () => servicio("minecraft", "start"), "verde"] };
    if (s.wl && !s.wl.activa && !s.wl.nombres.length) return { icono: "candado", color: "naranja", titulo: "Ahora entra cualquiera", texto: "Primero agrégate a la lista blanca. Después la activas.", boton: ["Agregarme a la lista", "mas", () => this.agregarALista()] };
    if (s.wl && !s.wl.activa) return { icono: "candado", color: "naranja", titulo: "Activa la lista blanca", texto: "Así solo entran los de la lista.", boton: ["Activar la lista", "candado", () => this.activarLista()] };
    if (s.wl && s.wl.nombres.length < 2) return { icono: "jugadores", titulo: "Agrega a tus amigos", texto: "Solo entran los que están en la lista blanca.", boton: ["Agregar amigos", "mas", () => this.agregarALista()] };
    if (s.respaldos && s.diario === false) return { icono: "guardar", color: "naranja", titulo: s.respaldos.diario === false ? "Activa el respaldo diario" : "No hay respaldo reciente",
      texto: "Así puedes volver atrás si algo sale mal.", boton: ["Ir a Respaldos", "guardar", () => irA("deshacer")] };
    if (s.dirs && !s.dirs.length) return { icono: "enlace", titulo: "Anota cómo entrar", texto: "La dirección que tus amigos escriben en Minecraft.", boton: ["Agregar direcciones", "mas", () => ini.editarDirs(true)] };
    const dir = s.dirs && (s.dirs.find(esDirInternet) || s.dirs[0]);
    const completa = dir ? dir.direccion + (dir.puerto ? ":" + dir.puerto : "") : "";
    return { icono: "ok", color: "verde", titulo: "Todo listo", texto: completa ? "Comparte la dirección con tus amigos." : "Tus amigos ya pueden entrar.", dir: completa,
      boton: completa ? ["Copiar dirección", "copiar", () => navigator.clipboard.writeText(completa).then(() => aviso("Copiado: " + completa))] : null };
  },
  pasos(s, ini) {
    const wl = s.wl || { activa: false, nombres: [] };
    return [
      { hecho: s.instalado !== false && (s.instalado === true || s.prendido), t: "Crear el servidor", ir: ["Crear", () => irA("instalar")] },
      { hecho: s.prendido, t: "Prenderlo por primera vez", ir: s.instalado === false ? null : ["Prender", () => servicio("minecraft", "start")] },
      { hecho: wl.nombres.length > 0, t: "Agregarte a la lista blanca", ir: ["Agregar", () => this.agregarALista()] },
      { hecho: wl.activa, t: "Activar la lista blanca", ir: ["Activar", () => this.activarLista()] },
      { hecho: s.diario === true, t: "Respaldo diario", ir: ["Ver", () => irA("deshacer")] },
      { hecho: !!(s.dirs && s.dirs.some(esDirInternet)), t: "Dirección para amigos de internet", ir: ["Invitar", () => irA("invitar")] },
    ];
  },
  pintar(ini) {
    if (!ini || !ini.queSigue || !sesionActiva) return;
    const s = this.datos(ini), sig = this.siguiente(s, ini), pasos = this.pasos(s, ini), ocultos = this.pasosOcultos();
    const firma = JSON.stringify([IDIOMAS.actual, sig && [sig.titulo, sig.texto, sig.dir], pasos.map(p => [p.hecho, !!p.ir]), ocultos]);
    if (firma === this.firma) return;
    this.firma = firma;
    this.pintarSiguiente(ini, sig);
    this.pintarPasos(ini, pasos, ocultos);
  },
  pintarSiguiente(ini, sig) {
    if (!sig) return vaciar(ini.queSigue);
    const [texto, icono, fn, clase] = sig.boton || [];
    vaciar(ini.queSigue, el("section", { class: "tarjeta que-sigue " + (sig.color || "") },
      orbe(sig.icono, sig.color, true),
      el("div", { class: "qs-txt" }, el("span", { class: "qs-etq" }, "¿Qué sigue?"), el("b", { class: "qs-titulo" }, sig.titulo),
        el("span", { class: "muted" }, sig.texto), sig.dir ? el("code", { class: "qs-dir", "data-no-tr": "" }, sig.dir) : null),
      sig.espera ? el("span", { class: "girando qs-girando", role: "status", "aria-label": "Prendiendo" }) : null,
      sig.boton ? boton(texto, icono, "grande " + (clase || ""), fn) : null));
  },
  pintarPasos(ini, pasos, ocultos) {
    const hechos = pasos.filter(p => p.hecho).length;
    if (ocultos || hechos === pasos.length) return vaciar(ini.pasos);
    if (!ini.pasosCaja) {
      ini.pasosCuenta = el("span", { class: "chip" });
      ini.pasosBarra = el("span", { class: "pasos-barra" });
      ini.pasosLista = el("div", { class: "pasos-lista" });
      ini.pasosCaja = el("details", { class: "mas-detalles pasos", open: true },
        el("summary", {}, ico("flecha", "flechita"), "Primeros pasos", ini.pasosCuenta, ini.pasosBarra),
        el("div", { class: "mas-cuerpo" }, ini.pasosLista,
          el("div", { class: "pasos-pie" }, el("span", { class: "muted peq" }, "Se marcan solos. Vuelve a verlos en Ayuda."),
            boton("Ocultar", "x", "mini gris", () => { localStorage.setItem(this.clave("guiaPasosOcultos"), "1"); this.firma = null; this.pintar(ini); }))));
    }
    ini.pasosCuenta.textContent = `${hechos}/${pasos.length}`;
    ini.pasosBarra.style.setProperty("--p", Math.round(hechos / pasos.length * 100));
    vaciar(ini.pasosLista, pasos.map(p => el("div", { class: "paso" + (p.hecho ? " hecho" : "") },
      el("span", { class: "paso-marca", "aria-hidden": "true" }, p.hecho ? ico("check") : null),
      el("span", { class: "paso-txt" }, p.t, el("span", { class: "visualmente-oculto" }, p.hecho ? " (listo)" : " (falta)")),
      p.hecho || !p.ir ? null : boton(p.ir[0], null, "mini gris", p.ir[1]))));
    vaciar(ini.pasos, ini.pasosCaja);
  },
  verTarjeta(e) { if (e) { e.scrollIntoView({ behavior: "smooth", block: "start" }); e.classList.remove("resalta"); void e.offsetWidth; e.classList.add("resalta"); } },
  irAyuda(id) { irA("ayuda"); setTimeout(() => this.verTarjeta(document.getElementById(id)), 60); },
  async prenderPC() {
    const ag = sesionInfo.agente;
    if (!ag || !ag.id || ag.id === "local") return prenderPC();
    try { const r = await api("/api/agente/prender", { id: ag.id }); aviso(r.error || r.mensaje || "Le mandé la señal para prender. Puede tardar 1 o 2 minutos.", r.error ? "mal" : "bien"); }
    catch (e) { aviso(e.message, "mal"); }
  },
  async agregarALista() {
    irASub("jugadores", "lista");
    const jug = PAGINAS.jugadores;
    await jug.wlAgregar();
    if (PAGINAS.inicio) this.pintar(PAGINAS.inicio);
  },
  // activar la lista blanca saca a quien no este en ella: se muestra quien queda y se ofrece agregarse antes
  async activarLista() {
    let j = ultimosJugadores;
    try { j = ultimosJugadores = await api("/api/jugadores"); } catch (_) { /* se usa lo que ya habia */ }
    const nombres = ((j && j.lista_blanca) || []).slice().sort((a, b) => a.localeCompare(b));
    if (!nombres.length) return this.agregarALista();
    const r = await modal([orbe("candado", "naranja"), "Activar la lista blanca"], el("div", { class: "columna" },
      el("p", {}, "Solo podrán entrar estos jugadores. A los demás el servidor los saca."),
      el("div", { class: "chips-jug" }, nombres.map(n => el("span", { class: "chip-jug" }, avatar(n), el("span", { "data-no-tr": "" }, n)))),
      el("p", { class: "muted peq" }, "¿No está tu nombre? Agrégate primero.")),
      [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Agregarme primero", clase: "gris", icono: "mas", valor: "agregar" }, { texto: "Activar", icono: "candado", valor: "activar" }]);
    if (r === "agregar") return this.agregarALista();
    if (r !== "activar") return;
    await hacer({ tipo: "whitelist", op: "on" }, "Lista blanca activada.");
    api("/api/jugadores").then(x => { ultimosJugadores = x; if (PAGINAS.inicio) this.pintar(PAGINAS.inicio); if (actual === "jugadores") PAGINAS.jugadores.cargar().catch(() => {}); }).catch(() => {});
  },
};

// nombre del servidor dentro de BlockHost (no es el MOTD); se guarda junto con las direcciones actuales
async function guardarNombreServidor(nombre) {
  const ini = PAGINAS.inicio;
  try {
    const p = ini.p || (ini.p = await api("/api/proyecto"));
    await api("/api/proyecto/guardar", { nombre, direcciones: p.direcciones || [] });
    ini.p = await api("/api/proyecto"); ini.pintarDirs();
    aviso("Nombre guardado.");
    return true;
  } catch (e) { aviso(e.message, "mal"); return false; }
}

async function servicio(nombre, acc) {
  const verbo = { start: "Prender", stop: "Apagar", restart: "Reiniciar" }[acc];
  const quien = { minecraft: "servidor", playit: "Playit", viaproxy: "ViaProxy" }[nombre] || nombre;
  const saldran = { minecraft: "Los que estén jugando saldrán del servidor.", playit: "Los que entraron por internet saldrán del servidor.",
    viaproxy: "Los que juegan en Bedrock saldrán del servidor." }[nombre] || "Puede dejar de funcionar algo del servidor.";
  if (acc !== "start" && !await confirmar(`${verbo} ${quien}`, saldran, acc === "stop")) return;
  const listo = { start: "Listo, se está prendiendo.", stop: "Listo, quedó apagado.", restart: "Listo, se está reiniciando." }[acc];
  await hacer({ tipo: "servicio", nombre, accion: acc }, listo);
  setTimeout(() => { programar(); if (actual !== "inicio") PAGINAS.inicio.cargar().catch(() => {}); }, 1500);
}
