/* Inicio: estado del servidor, direcciones y jugadores */
"use strict";

// ============================================================ INICIO
const histCPU = [], histRAM = [], histTemp = [], HISTORIA_MAX = 60;
const recordar = (lista, v) => { lista.push(v); if (lista.length > HISTORIA_MAX) lista.shift(); };
const botonCopiar = t => botonIco("copiar", "mini gris", "Copiar " + t, () => alPortapapeles(t, "Copiado: " + t));
const ESTADOS_SRV = { linea: ["ok", "Prendido"], lento: ["aviso", "Responde lento"], durmiendo: ["dormido", "Durmiendo"],
  despertando: ["aviso", "Despertando"], iniciando: ["aviso", "Prendiendo"], apagado: ["gris", "Apagado"], caido: ["critico", "Se cayó"] };
const LECTURAS_INICIO = ["estado", "proyecto", "servidor"];          // lo que Inicio tiene que saber antes de verse (arranque.js)
const LECTURAS_PASOS = ["servidor", "proyecto", "jugadores", "respaldos"];          // y antes de decir que pasos faltan
const ADELANTAR_MS = 1500;          // cuando ya se leyo lo de Inicio
const CAIDO_RE = /^failed|auto-restart/;          // lo que dice systemd; winsrv contesta igual
definir("inicio", {
  cada: () => 8000,
  crear(r) {
    this.iconoSrv = el("img", { alt: "", src: "/icono.png", class: "srv-img", width: 24, height: 24 });
    this.foto = el("span", { class: "foto-srv" }, el("img", { alt: "", src: "/icono.png" }));          // con una luz del color del estado
    this.mineral = el("div", { class: "hero-mineral" }); this.estadoSrv = el("h2", { class: "srv-estado" });
    this.nombreSrv = el("span", { class: "srv-nombre", "data-no-tr": "" });          // vacio hasta leerlo: "Mi servidor" pareceria uno nuevo
    this.leidas = new Set(); this.pasosHechos = true;
    this.btnNombre = botonIco("lapiz", "mini gris btn-nombre", "Cambiar el nombre", () => this.editarNombre());
    this.cajaNombre = el("div", { class: "srv-nombre-fila" }, this.iconoSrv, this.nombreSrv, this.btnNombre);
    this.datosSrv = el("div", { class: "srv-datos" });
    this.accionesSrv = el("div", { class: "grupo-btn pide-prender" });
    this.notaSrv = el("div");
    this.medidas = Object.fromEntries(["gente", "ritmo", "cpu", "ram", "temp", "disco"].map(i => [i, el("div", { class: "pieza-medida" })]));
    this.dirs = el("div"); this.forma = Gustos.todos();
    this.btnEditar = boton("Editar", "lapiz", "gris mini", () => this.editarDirs());
    this.entranCaja = el("div", { class: "entran" }); this.masDirs = el("div", { class: "mas-dirs" });
    const invitar = boton("Invitar", "jugadores", "gris mini", () => irA("invitar")); invitar.id = "btnInvitar";
    this.jug = el("div");
    this.alertas = el("div", { class: "columna" });
    this.lento = el("div"); this.fabric = el("div");
    this.estado = el("div"); this.salida = nuevaSalida();
    this.diag = el("div");
    this.sinServidor = el("section", { class: "tarjeta sin-servidor" }, vacioBonito("terreno", "Todavía no hay servidor", "Elige qué quieres jugar y BlockDeck lo prepara.",
      boton("Crear servidor", "mas", "", () => irA("instalar"))));
    this.pasos = el("div"); this.alFinal = el("div");
    this.hero = el("section", { class: "tarjeta hero" },
      el("div", { class: "hero-fila" }, this.mineral, el("div", { class: "hero-txt" }, this.cajaNombre, this.estadoSrv, this.datosSrv, this.notaSrv), el("span", { class: "espacio" }), el("div", { class: "hero-acciones" }, this.accionesSrv)));
    this.tarjetaDirs = el("section", { class: "tarjeta tarjeta-entrar" }, h3(0, 0, "Cómo entrar", el("span", { class: "acciones" }, invitar)), this.dirs, this.entranCaja, this.masDirs);
    vaciar(r,
      this.sinServidor,
      this.hero,
      this.diag,
      this.estado,
      this.lento,
      this.fabric,
      this.alertas,
      resultado(this.salida),
      Tarjetas.crear({ entrar: this.tarjetaDirs, pasos: this.pasos, ...this.medidas, botones: Botones.crear(), ...TarjetasNuevas.nodos(),
        jugando: el("section", { class: "tarjeta", id: "jugandoAhora" }, h3(0, 0, "Jugando ahora", el("span", { class: "acciones" }, boton("Ver jugadores", null, "gris mini ver-jugadores", () => irA("jugadores")))), this.jug) }),
      this.alFinal);
    this.ponerHero();
  },
  // la foto y el bloque van juntos: app.css ensena el que la persona eligio
  dibujar(st) { this.hero.dataset.luz = st; vaciar(this.mineral, this.foto, mineral(st)); },
  async cargar() {
    const estado = api("/api/estado"); estado.catch(() => {});          // de una vez, junto con lo demas; si falla se dice abajo
    // servidor dormido: se pregunta cada ~30 s, sin esperar; si falla (version vieja) se ignora
    if (!this.despHora || Date.now() - this.despHora > 30000) {
      const primera = !this.despHora; this.despHora = Date.now();
      const p = api("/api/despertador").then(d => { const antes = (this.desp || {}).estado; this.desp = d; this.despLeido = Date.now(); if (!primera && antes !== d.estado && ultimoEstado) this.pintarMc(ultimoEstado); }).catch(() => {});
      if (primera) await Promise.race([p, new Promise(r => setTimeout(r, 1500))]);
    }
    if (!this.proyHora || Date.now() - this.proyHora > 60000) {
      this.proyHora = Date.now();
      api("/api/proyecto").then(p => { this.p = p; this.pintarDirs(); this.recorrido(); })
        .catch(() => { this.nombreSrv.textContent ||= tr("Mi servidor"); }).then(() => this.leida("proyecto"));
    }
    if (!this.iconoPedido) {
      this.iconoPedido = true;
      Marca.traerImagen().then(url => { if (url) this.iconoSrv.src = this.foto.firstChild.src = url; }).catch(() => {});
    }
    this.datosGuia();
    TarjetasNuevas.cargar();
    let e;
    try { e = await estado; }
    catch (err) { if (err.message !== "Sin sesion") { Franja.fallo(); this.pintarSinConexion(); err.yaSeVe = actual === "inicio"; this.leida("estado"); } throw err; }
    if (this.sinConexion) { this.sinConexion = false; this.grave(false); TarjetasNuevas.pintar(); }
    ultimoEstado = e; Franja.leido(); Quieren.mirar(e);
    vaciar($("#infoHora"), new Date().toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" }));
    const mem = e.memoria, cpu = e.cpu.uso_pct ?? 0, temp = e.temperatura.max_c, disco = e.disco.usado_pct ?? 0;
    recordar(histCPU, cpu); recordar(histRAM, mem.usada_pct); if (temp) recordar(histTemp, temp);
    this.pintarMedidas({
      cpu: medida("Procesador", num(cpu, 0), "%", `${e.sistema.nucleos} núcleos`, conBarra(histCPU, cpu, "inicio-cpu"), Franja.color(cpu)),
      ram: medida("Memoria", num(mem.usada_pct, 0), "%", `${mbTxt(mem.usada_mb)} de ${mbTxt(mem.total_mb)}`, conBarra(histRAM, mem.usada_pct, "inicio-ram"), Franja.color(mem.usada_pct)),
      temp: medida("Temperatura", temp ? num(temp, 0) : "—", temp ? " °C" : "", !temp ? "Esta PC no la dice" : temp >= FRANJA_CALIENTE ? "Caliente" : "Normal", temp ? conBarra(histTemp, temp, "inicio-temp") : null, temp >= FRANJA_CALIENTE ? "aviso" : ""),
      disco: medida("Disco", num(disco, 0), "%", `${num(e.disco.libre_gb)} GB libres`, barra(disco, undefined, "inicio-disco"), Franja.color(disco)) });
    this.pintarMc(e);
    repintar(this.alertas, (e.alertas || []).filter(a => a.nivel !== "OK").map(a => alerta(a.nivel, a.mensaje)));
    this.leida("estado");
  },
  // contesto o fallo, pero ya no falta
  leida(cual) {
    if (this.leidas.has(cual)) return;
    this.leidas.add(cual);
    if (LECTURAS_PASOS.includes(cual)) Guia.pintar(this);
    Arranque.listo(cual);
  },
  // la de jugadores lleva a su pantalla: el boton la tapa entera y no se vuelve a crear, para que el foco no se pierda
  pintarMedidas(m) {
    this.verGente = this.verGente || el("button", { class: "stat-ir", type: "button", title: tr("Ver jugadores"), "aria-label": tr("Ver jugadores"), onclick: () => irA("jugadores") });
    for (const [id, n] of Object.entries(m)) {
      if (id !== "gente") { repintar(this.medidas[id], n); continue; }
      if (this.medidas.gente.lastChild !== this.verGente) this.medidas.gente.append(this.verGente);
      while (this.medidas.gente.firstChild !== this.verGente) this.medidas.gente.firstChild.remove();
      this.verGente.before(n);
    }
  },
  // cada cifra pasa a "—". Las direcciones se quedan: no dependen de esa PC
  pintarSinConexion() {
    if (this.sinConexion) return;
    this.sinConexion = true; this.st = this.mineralDe = "sinconexion";
    const local = sesionInfo.modo === "local", txt = local ? "Sin respuesta" : "Sin conexión";
    const hora = Franja.hora ? new Date(Franja.hora).toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" }) : "";
    this.decirEstado(txt);
    vaciar($("#estadoSrv"), el("span", { class: "pill gris" }, txt)); vaciar($("#accionSrv"));
    this.dibujar("sinconexion"); vaciar(this.estadoSrv, txt);
    vaciar(this.datosSrv);
    vaciar(this.notaSrv, el("p", { class: "nota-caida" }, local ? "No se pudo leer el servidor. Prueba otra vez en unos segundos."
      : hora ? `La PC del servidor no contesta desde las ${hora}. Puede estar apagada o sin internet.` : "La PC del servidor no contesta. Puede estar apagada o sin internet."));
    vaciar(this.accionesSrv, boton("Reintentar", "reiniciar", local ? "" : "gris", () => programar()), local ? null : boton("Prender la PC", "energia", "", () => Guia.prenderPC())); vaciar(this.lento); repintar(this.alertas); vaciar(this.diag);
    this.pintarMedidas(Object.fromEntries(Object.keys(this.medidas).map(id => [id, medida(PIEZAS[id][0], "—", "", "Sin lectura")])));
    vaciar(this.jug, vacioBonito("fogata-apagada", "No se sabe quién juega", "Sale aquí cuando la PC del servidor conteste."));
    Entran.pintar(this); this.grave(true);
    this.hero.dataset.cielo = "gris"; this.diagFirma = null; this.arreglarPrimero(); TarjetasNuevas.pintar();
  },
  // si se cayo y ya se sabe por que, como entrar y quien juega no sirven de nada: su lugar es de la causa
  arreglarPrimero() {
    $("#pag-inicio").classList.toggle("con-error", !this.sinConexion && this.st === "caido" && this.visibles().some(p => p.nivel === "mal"));
  },
  decirEstado(txt) {
    if (this.estadoDicho && this.estadoDicho !== txt) decir(`${tr("Servidor")}: ${tr(txt)}`);      // solo al cambiar, no en cada lectura
    this.estadoDicho = txt;
  },
  // lo que usa la guia ("Primeros pasos") ademas del estado: se pide de vez en cuando y sin esperar
  datosGuia() {
    const viejo = (k, ms) => { if (this[k] && Date.now() - this[k] < ms) return false; this[k] = Date.now(); return true; };
    const luego = () => Guia.pintar(this);
    const verFabric = () => { if (this.instalado && soyDueno() && viejo("fabricHora", 60000)) Cargador.enInicio(this.fabric); };
    // sin servidor se vuelve a preguntar seguido: en cuanto se crea, sale el boton Prender
    if (this.instalado !== true && viejo("instHora", this.instalado === false ? 5000 : 60000))
      api("/api/instalado", {}).then(i => { this.instalado = !!(i.instalado || i.carpeta || i.servicio); }).catch(() => { this.instalado ??= null; })
        .then(() => { if (ultimoEstado) this.pintarMc(ultimoEstado); verFabric(); this.leida("servidor"); this.adelantar(); });
    if (((this.p || {}).direcciones || []).some(d => [Paso.nota, Fijo.nota].includes(d.nota) || IP_SUELTA.test(d.direccion) && esDirInternet(d)) && viejo("pasoHora", 1800000)) Paso.revisar().catch(() => {});
    verFabric();
    if (viejo("botHora", 60000)) Botones.cargar();
    if (viejo("jugHora", 30000)) api("/api/jugadores").then(j => { ultimosJugadores = j; luego(); }).catch(() => {}).then(() => this.leida("jugadores"));
    if (viejo("respHora", 300000)) api("/api/respaldos").then(rs => { guardarInfoRespaldos(rs); luego(); TarjetasNuevas.pintar(); }).catch(() => {}).then(() => this.leida("respaldos"));
  },
  // lo de Mundo y Contenido, una vez por servidor, cuando Inicio ya termino: asi salen al instante
  adelantar() {
    if (!this.instalado || this.adelantado === claveAbierta) return;
    this.adelantado = claveAbierta;
    setTimeout(async () => { for (const r of ["/api/mundos", "/api/preparar"]) await api(r).catch(() => {}); }, ADELANTAR_MS);
  },
  // si ya se esta revisando, es la misma: quien la pide espera a que conteste
  leerDiag() {
    if (this.diagEnCurso) return this.diagEnCurso;
    this.diagHora = Date.now();
    return this.diagEnCurso = api("/api/diagnostico").then(d => { this.d = d; this.pintarDiag(); }).finally(() => { this.diagEnCurso = null; });
  },
  async revisar(manual) {
    try { await this.leerDiag(); if (manual && !this.visibles().length) aviso("No encontré problemas. Todo se ve bien."); }
    catch (e) { if (manual) aviso(e.message, "mal"); }
  },
  // el informe para pedir ayuda, o false si no se pudo leer (y ya se dijo): uno vacio parece bueno y no sirve
  async hayInforme() {
    try { if (!this.d) await this.leerDiag(); return true; }
    catch (e) { aviso(e.message, "mal"); return false; }
  },
  visibles() {
    const ocultos = JSON.parse(sessionStorage.getItem("diagOcultos") || "[]");
    // quien quiere entrar ya sale en su propio aviso, con su boton
    return ((this.d || {}).problemas || []).filter(p => !ocultos.includes(p.id + "|" + p.titulo) && !(p.id === "no_lista" && Quieren.sabe(ultimoEstado)));
  },
  pintarDiag() {
    if (Problemas.ocupado || this.sinConexion) return;          // no quitar el avance de lo que se esta arreglando
    const lista = this.visibles();
    this.arreglarPrimero();
    Guia.pintar(this);
    // lo que hay que arreglar va antes que nada y no se puede ocultar; un dato suelto no le quita el lugar a tu servidor
    const soloDatos = lista.every(p => p.nivel === "info"), lugar = this.forma.sepasLugar;
    if (!lista.length || soloDatos && lugar === "oculto") return vaciar(this.diag);
    const sitio = soloDatos && lugar === "abajo" ? this.alFinal : this.estado;
    if (this.diag.nextSibling !== sitio) sitio.before(this.diag);
    vaciar(this.diag, Problemas.tarjeta(this, lista));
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
    if (a.accion.tipo === "reparar_java") return Problemas.trabajar(() => Problemas.paso("Reparando Java...", a.accion));
    const r = await hacer(a.accion);
    if (r.ok) setTimeout(() => this.revisar(false), 1500);
  },
  textoAyuda() {
    const d = this.d || {}, s = d.servicio || {};
    return [tr("Hola, mi servidor de Minecraft tiene un problema. Esto dice BlockDeck:"), "",
      ...(d.problemas || []).map(p => `- ${tr(p.titulo)}${p.linea ? "  [" + p.linea + "]" : ""}`),
      "", `${tr("Estado:")} ${s.activo || "?"} (${s.sub || "?"}), ${s.resultado || "?"}, ${s.reinicios ?? "?"}`,
      ultimoEstado && ultimoEstado.minecraft && ultimoEstado.minecraft.estado && ultimoEstado.minecraft.estado.version ? "Minecraft: " + ultimoEstado.minecraft.estado.version : "",
      "", tr("Registro (sin IPs ni contraseñas):"), "```", d.registro || tr("(vacío)"), "```"].join("\n");
  },
  async copiarAyuda() {
    if (!await this.hayInforme()) return false;
    return alPortapapeles(this.textoAyuda(), "Copiado. Pégalo en Discord o donde pidas ayuda. Ya no tiene IPs ni contraseñas.");
  },
  async verRegistro() {
    if (!await this.hayInforme()) return;
    const d = this.d;
    modal([orbe("registro"), "Registro del servidor"], el("div", { class: "columna" },
      el("p", { class: "muted peq" }, (d.crash ? `Incluye el informe del cierre ${d.crash}. ` : "") + "Ya no tiene IPs, contraseñas ni nombres de tus carpetas."),
      el("pre", { class: "registro-diag", tabindex: "0", role: "group", "aria-label": "Registro" }, d.registro || "(vacío)")),
      [{ texto: "Copiar para pedir ayuda", clase: "gris", icono: "copiar", valor: () => this.copiarAyuda() }, { texto: "Cerrar" }]);
  },
  dormido() { const d = this.desp || {}; return d.estado === "durmiendo" || d.estado === "despertando"; },
  pintarMc(e) {
    if (this.sinConexion) return;          // algo que llego tarde: esos numeros ya no valen
    const mc = e.minecraft || {}, est = mc.estado || {}, sv = (e.servicios || {}).minecraft || {};
    const desp = (this.desp || {}).estado;
    const st = est.en_linea ? "linea" : est.lento ? "lento" : desp === "durmiendo" ? "durmiendo" : desp === "despertando" ? "despertando" : sv.activo ? "iniciando" : CAIDO_RE.test(sv.estado || "") ? "caido" : "apagado";
    const sinServidor = this.instalado === false && !sv.activo;     // null = no se pudo saber: se trata como que si hay
    const [cls, txt] = sinServidor ? ["gris", "Sin servidor"] : ESTADOS_SRV[st];
    this.st = st;
    this.decirEstado(txt);
    $("#pag-inicio").classList.toggle("nada-creado", sinServidor);
    if (["linea", "lento", "durmiendo"].includes(st)) Guia.marcarPrendido();
    const pill = () => el("span", { class: "pill " + cls, title: st === "durmiendo" ? "Se prende solo cuando alguien intenta entrar" : null }, txt);
    const prendido = !!sv.activo;
    // barra superior: estado + un boton principal
    repintar($("#estadoSrv"), pill());
    const deEncender = b => { b.dataset.foco = "prender-apagar"; return b; };      // el mismo boton aunque cambie de nombre: no pierde el foco
    const sinBotones = sinServidor || this.instalado === undefined && !prendido;     // no se ofrece prender lo que no existe
    // si se cayo, lo principal es arreglarlo: prenderlo asi casi siempre lo vuelve a tirar
    const prender = () => deEncender(boton(st === "caido" ? "Prender de todos modos" : "Prender", "play", st === "caido" ? "gris" : "verde", () => servicio("minecraft", "start")));
    repintar($("#accionSrv"), sinBotones ? null : prendido ? deEncender(boton("Apagar", "stop", "gris", () => servicio("minecraft", "stop"))) : prender());
    // tarjeta del servidor
    const partes = [est.version ? `Minecraft ${est.version}` : null,
      prendido && sv.activo_s != null ? `prendido hace ${dur(sv.activo_s)}` : null].filter(Boolean);
    const pintarFluidez = () => vaciar(this.lento, this.st === "linea" ? Fluidez.causa(this, pintarFluidez) : null);
    if (st === "linea") Fluidez.medir(120, () => { if (ultimoEstado) this.pintarMc(ultimoEstado); });
    pintarFluidez();
    if (this.mineralDe !== st || !this.mineral.firstChild || sinServidor) this.dibujar(sinServidor ? "nada" : st);
    this.mineralDe = st; this.arreglarPrimero(); this.grave(st === "caido");
    repintar(this.datosSrv, partes.map(t => el("span", { class: "muted" }, t)));
    this.cabeza = { cls, txt, prendido, sinBotones, principal: () => deEncender(prendido ? boton("Apagar", "stop", "rojo", () => servicio("minecraft", "stop")) : prender()) };
    this.pintarCabeza();
    this.pintarGente(est); Sonidos.estado(st, est.nombres || [], est.jugadores);
    Entran.pintar(this); Entran.revisar(this);
    // diagnostico: al entrar, cuando cambia el estado y cada 2 min (si hay problema, cada 30 s)
    const firma = st + "|" + (sv.estado || "") + "|" + (sv.reinicios || 0);
    const problema = /failed/.test(sv.estado || "") || st === "lento";
    if (firma !== this.diagFirma || Date.now() - (this.diagHora || 0) > (problema ? 30000 : 120000)) { this.diagFirma = firma; this.revisar(false); }
    repintar(this.notaSrv, st === "durmiendo" ? el("p", { class: "muted peq nota-dormido" }, ico("luna"), "Se apagó porque nadie jugaba. Se prende solo cuando alguien intenta entrar.")
      : st === "iniciando" || st === "despertando" ? el("p", { class: "muted peq" }, el("span", { class: "girando" }), " Espera 1 o 2 minutos.")
      : st === "caido" ? el("p", { class: "muted peq" }, /auto-restart/.test(sv.estado) ? "Se cerró solo. BlockDeck lo está prendiendo otra vez." : "Se cerró solo y no está prendido.") : null);
    this.hero.dataset.cielo = prendido && st !== "durmiendo" ? "dia" : st === "durmiendo" ? "noche" : "gris";
    const nombres = est.nombres || [];
    repintar(this.jug, nombres.length
      ? el("div", { class: "chips-jug" }, nombres.map(n => el("span", { class: "chip-jug en-linea jug-fila" + (esNuevo("inicio", n) ? " entra" : ""), title: n.startsWith(".") ? "Bedrock" : "Java" }, avatar(n), el("span", { "data-no-tr": "" }, n))))
      : est.en_linea ? vacioBonito("fogata", "Nadie está jugando", "Cuando alguien entre, sale aquí.", botonInvitar())
        : vacioBonito("fogata-apagada", "Aquí ves quién juega", "Cuando el servidor esté prendido.", boton("Ver quién puede entrar", "candado", "mini gris", () => irASub("jugadores", "lista"))));
    Guia.pintar(this);
    this.listoParaRecorrido = !sinServidor && this.instalado !== undefined;
    this.recorrido();
  },
  // ---------------------------------------------------------- las formas de Ajustes > Personalizar > Inicio
  // lo que cambia con el encabezado: "gigante" es un boton grande y Opciones; los otros dos, los botones de las versiones de antes
  pintarCabeza() {
    const c = this.cabeza; if (!c || this.sinConexion) return;
    const forma = this.forma.encabezado, chico = forma === "nombre" || this.forma.enGrande === "nombre" && !this.forma.partesOcultas.includes("nombre"), reiniciar = () => servicio("minecraft", "restart"), buscar = () => this.revisar(true), principal = c.principal();
    repintar(this.estadoSrv, chico ? el("span", { class: "pill " + c.cls }, c.txt) : c.txt);
    if (forma !== "gigante") return repintar(this.accionesSrv, c.sinBotones ? null : [botonIco("seguridad", "gris", "Buscar problemas", buscar), c.prendido ? boton("Reiniciar", "reiniciar", "gris", reiniciar) : null, principal]);
    principal.classList.add("btn-gigante");
    repintar(this.accionesSrv, c.sinBotones ? null : [botonOpciones(this.nombreSrv.textContent, [
      c.prendido ? ["reiniciar", "Reiniciar", "Se apaga y se prende solo", "", reiniciar] : null,
      ["seguridad", "Buscar problemas", "Revisa el servidor y dice qué arreglar", "", buscar],
      ["registro", "Ver registro", "Lo que Minecraft fue anotando, para pedir ayuda", "", () => this.verRegistro()],
      ["copiar", "Copiar para pedir ayuda", "El estado y el registro, sin IPs ni contraseñas", "", () => this.copiarAyuda()]]), principal]);
  },
  // con un error grave el encabezado sale aunque la persona lo haya ocultado: ahi esta lo que paso
  grave(si) { this.hero.classList.toggle("grave", si); },
  ponerHero() {
    const abajo = this.forma.encabezadoLugar === "abajo", sitio = abajo ? this.alFinal : this.sinServidor.nextSibling;
    if (abajo ? this.hero.nextSibling !== this.alFinal : this.sinServidor.nextSibling !== this.hero) sitio.before(this.hero);
  },
  colocar(d) {
    if (!this.hero) return;
    const antes = this.forma, cambio = (...claves) => claves.some(k => antes[k] !== d[k]);
    this.forma = d;
    if (cambio("encabezado", "enGrande") || antes.partesOcultas.includes("nombre") !== d.partesOcultas.includes("nombre")) this.pintarCabeza();
    if (cambio("encabezadoLugar")) this.ponerHero();
    if (cambio("comoEntrar") || antes.partesOcultas.includes("direcciones") !== d.partesOcultas.includes("direcciones")) this.pintarDirs();
    if (cambio("medidas")) Tarjetas.acomodar();
    if (cambio("sepasLugar") && this.d) this.pintarDiag();
  },
  // quien juega y como va el juego: con el servidor apagado no hay cifra que dar
  pintarGente(est) {
    const nombres = est.nombres || [], va = est.en_linea && Fluidez.hay() ? NIVELES_FLUIDEZ[Fluidez.datos.estado] : null;
    this.pintarMedidas({
      gente: medida("Jugadores", est.en_linea ? num(est.jugadores ?? 0, 0) : "—", est.en_linea && est.max_jugadores ? ` / ${est.max_jugadores}` : "",
        !est.en_linea ? "Servidor apagado" : nombres.length ? crudo(nombres.join(", ")) : "Nadie está jugando"),
      ritmo: medida("Rendimiento", va ? va[1] : "—", "", va ? { ok: "Sin tirones", aviso: "Puede haber tirones", critico: "El juego se traba" }[va[0]] : est.en_linea ? "Midiendo..." : "Servidor apagado", null, va && va[0] !== "ok" ? va[0] : "") });
  },
  // con las direcciones ya puestas: si no, el recorrido se saltaria "Cómo entrar"
  recorrido() { if (this.listoParaRecorrido && this.p && !Arranque.puesto) Recorrido.primeraVez(); },
  pintarDirs() {
    const p = this.p; if (!p) return;
    Guia.pintar(this);
    if (!this.editandoNombre) this.nombreSrv.textContent = !p.nombre || p.nombre === "Mi servidor" ? tr("Mi servidor") : p.nombre;
    const lista = p.direcciones || [];
    if (!lista.length) {
      vaciar(this.entranCaja); vaciar(this.masDirs);
      return vaciar(this.dirs, vacioBonito("letrero", "Sin direcciones", "Agrega lo que tus amigos escriben en Minecraft para entrar.",
        boton("Agregar direcciones", "mas", "mini", () => this.editarDirs(true))));
    }
    const completa = d => d.direccion + (d.puerto ? ":" + d.puerto : ""), enFila = d => el("div", { class: "fila-dir" },
      el("div", { class: "dir-txt" }, el("b", { "data-no-tr": "" }, nombreDir(d)), d.nota ? crudo(notaDir(d), "muted peq") : null),
      el("code", { class: "dir-valor" }, completa(d)), botonCopiar(completa(d)));
    const primera = Entran.principal(lista), otras = lista.filter(d => d !== primera);          // la que se comparte va primero
    if (this.forma.comoEntrar === "lista") {
      vaciar(this.masDirs); vaciar(this.dirs, el("div", { class: "lista-dirs" }, [primera, ...otras].map(enFila)), pie(this.btnEditar));
      Entran.pintar(this); Entran.revisar(this);
      return;
    }
    const abiertas = !!(this.masDirs.firstChild || {}).open;          // se vuelve a pintar sola: lo que estaba abierto sigue abierto
    const resto = masDetalles(otras.length && !this.forma.partesOcultas.includes("direcciones") ? "Más direcciones" : "Cambiar la dirección", el("div", { class: "lista-dirs" }, otras.map(enFila)), pie(this.btnEditar));
    resto.open = abiertas;
    const copiar = boton("Copiar", "copiar", "copiar-ip", () => alPortapapeles(completa(primera), "Copiado: " + completa(primera)));
    copiar.setAttribute("aria-label", `${tr("Copiar")} ${completa(primera)}`);
    vaciar(this.dirs, el("div", { class: "dir-principal" }, el("code", { class: "dir-valor", title: nombreDir(primera), "data-no-tr": "" }, completa(primera)), copiar)); vaciar(this.masDirs, resto);
    Entran.pintar(this); Entran.revisar(this);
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
        const r = await sinTocar([inp, ok, no], () => guardarNombreServidor(nuevo));
        if (!r) { listo = false; inp.focus(); return; }
      } else if (guardarlo && !nuevo) { listo = false; return errorCampo(inp, "Escribe un nombre."); }
      quitarError(inp);
      this.editandoNombre = false;
      this.nombreSrv.textContent = (this.p && this.p.nombre) || antes;
      vaciar(this.cajaNombre, this.iconoSrv, this.nombreSrv, this.btnNombre);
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
    const sugeridas = p.sugeridas.map(d => ({ ...d, para: tr(d.para), nota: tr(d.nota) }));      // se guardan ya en su idioma
    let filas = p.direcciones.length ? p.direcciones.map(d => ({ ...d })) : conSugeridas ? sugeridas.map(d => ({ ...d })) : [];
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
          botonIco("basura", "gris", "Quitar", () => { filas.splice(i, 1); pintar(); }),
          campo("nota", "Nota (opcional)", { maxlength: "80" }));
      }));
      vaciar(botonesExtra,
        filas.length < 12 ? boton("Agregar fila", "mas", "mini gris", () => { if (filas.length < 12) { filas.push({ para: "", direccion: "", puerto: "", nota: "" }); pintar(); } }) : null,
        sugeridas.length ? boton("Agregar las de casa", "inicio", "mini gris", () => { filas.push(...sugeridas.map(x => ({ ...x }))); filas = filas.filter(f => f.para || f.direccion).slice(0, 12); pintar(); }) : null);
    };
    pintar();
    const prom = modal("Cómo entrar", el("div", { class: "columna" },
      caja, botonesExtra),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar", icono: "check", valor: true, revisar: async () => {
        const mal = texto => [caja.querySelector(".editor-fila input:nth-of-type(2)") || $("#modal .botones .btn:last-child"), textoError(texto)];
        try { const r = await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones: filas }); return r.error ? mal(r.error) : null; }
        catch (e) { return mal(e.message); }
      } }]);
    $("#modal").classList.add("ancho");
    const ok = await prom;
    $("#modal").classList.remove("ancho");
    if (!ok) return;
    aviso("Direcciones guardadas", "bien");
    try { this.p = await api("/api/proyecto"); this.pintarDirs(); } catch (e) { aviso(e.message, "mal"); }
  }
});

// ============================================================ GUIA: "Primeros pasos" y la pagina Ayuda
// Todo sale del estado que Inicio ya lee: nada de esto cambia el servidor por si solo.
const DIR_DE_CASA = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|\[?::1|\[?fe80)|\.(local|lan|home)$/i;
const esDirInternet = d => !!(d && String(d.direccion || "").trim()) && !DIR_DE_CASA.test(String(d.direccion).trim());
const DIA_S = 86400;
let infoRespaldos = null;     // { n, mb del ultimo, diario: true/false (Windows) o null (Linux: lo hace la PC sola), ultimo: segundos }
function guardarInfoRespaldos(rs) {
  const lista = (rs && rs.respaldos) || [];
  if (rs) Sonidos.respaldo(lista.length ? lista[0].fecha : 0);
  infoRespaldos = { n: lista.length, diario: rs && rs.diario ? !!rs.diario.respaldo_diario : null, ultimo: lista.length ? lista[0].fecha : 0, mb: lista.length ? lista[0].mb : null };
}
const irASub = (seccion, sub) => irA(seccion + "/" + sub);
const Guia = {
  clave: base => base + ":" + (claveAbierta || "?"),
  pasosOcultos() { return localStorage.getItem(this.clave("guiaPasosOcultos")) === "1"; },
  volverPasos() { localStorage.removeItem(this.clave("guiaPasosOcultos")); this.firma = null; if (PAGINAS.inicio) this.pintar(PAGINAS.inicio); },
  mostrarPasos() { this.volverPasos(); Tarjetas.mostrar("pasos"); Tarjetas.avisar(); irA("inicio"); if (PAGINAS.inicio) this.pintar(PAGINAS.inicio); },
  marcarPrendido() { localStorage.setItem(this.clave("guiaPrendido"), "1"); },
  // lo que se sabe del servidor; null = todavia no se sabe (no se marca ni se sugiere)
  datos(ini) {
    const j = ultimosJugadores, wl = j && typeof j.whitelist_activa === "boolean" ? { activa: j.whitelist_activa, nombres: [...(j.lista_blanca || []), ...(j.en_espera || []).map(x => x.nombre)] } : null;
    const r = infoRespaldos, dirs = ini.p ? ini.p.direcciones || [] : null;
    const prendido = localStorage.getItem(this.clave("guiaPrendido")) === "1" || !!(r && r.n);
    const diario = !r ? null : r.diario !== null ? r.diario : r.ultimo > Date.now() / 1000 - 2 * DIA_S;
    return { instalado: ini.instalado, wl, diario, dirs, prendido };
  },
  pasos(s) {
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
    if (!ini || !ini.pasos || !sesionActiva || !LECTURAS_PASOS.every(l => ini.leidas.has(l))) return;          // a medio leer, todo saldria como "falta"
    const pasos = this.pasos(this.datos(ini)), ocultos = this.pasosOcultos();
    const firma = JSON.stringify([IDIOMAS.actual, pasos.map(p => [p.hecho, !!p.ir]), ocultos]);
    if (firma === this.firma) return;
    this.firma = firma;
    this.pintarPasos(ini, pasos, ocultos);
  },
  pintarPasos(ini, pasos, ocultos) {
    const hechos = pasos.filter(p => p.hecho).length;
    ini.pasosHechos = hechos === pasos.length;
    Tarjetas.repasar();
    if (ocultos || ini.pasosHechos) return vaciar(ini.pasos);
    if (!ini.pasosCaja) {
      ini.pasosCuenta = el("span", { class: "chip" });
      ini.pasosBarra = el("span", { class: "pasos-barra" });
      ini.pasosLista = el("div", { class: "pasos-lista" });
      ini.pasosCaja = el("details", { class: "mas-detalles pasos", open: true },
        el("summary", {}, ico("flecha", "flechita"), "Primeros pasos", ini.pasosCuenta, ini.pasosBarra),
        el("div", { class: "mas-cuerpo" }, ini.pasosLista,
          el("div", { class: "pasos-pie" }, el("span", { class: "muted peq" }, "Se marcan solos. Vuelve a verlos en Ayuda."),
            boton("Ocultar", "x", "mini gris", () => { localStorage.setItem(this.clave("guiaPasosOcultos"), "1"); this.firma = null; this.pintar(ini); Tarjetas.avisar(); }))));
    }
    ini.pasosCuenta.textContent = `${hechos}/${pasos.length}`;
    ini.pasosBarra.style.setProperty("--p", Math.round(hechos / pasos.length * 100));
    vaciar(ini.pasosLista, pasos.map(p => el("div", { class: "paso" + (p.hecho ? " hecho" : "") },
      el("span", { class: "paso-marca", "aria-hidden": "true" }, p.hecho ? ico("check") : null),
      el("span", { class: "paso-txt" }, p.t, el("span", { class: "visualmente-oculto" }, p.hecho ? " (listo)" : " (falta)")),
      p.hecho || !p.ir ? null : boton(p.ir[0], null, "mini gris", p.ir[1]))));
    vaciar(ini.pasos, ini.pasosCaja);
  },
  verTarjeta(e) { if (e) { e.scrollIntoView({ behavior: menosMovimiento() ? "auto" : "smooth", block: "start" }); e.classList.remove("resalta"); void e.offsetWidth; e.classList.add("resalta"); } },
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

// nombre del servidor dentro de BlockDeck (no es el MOTD); se guarda junto con las direcciones actuales
async function guardarNombreServidor(nombre) {
  const ini = PAGINAS.inicio;
  try {
    const p = ini.p || (ini.p = await api("/api/proyecto"));
    await api("/api/proyecto/guardar", { nombre, direcciones: p.direcciones || [] });
    ini.p = await api("/api/proyecto"); ini.pintarDirs();
    Servidores.avisarNombre(nombre);
    aviso("Nombre guardado.");
    return true;
  } catch (e) { aviso(e.message, "mal"); return false; }
}

/* La ultima orden de cada servicio, hasta que la pantalla diga como quedo: otro clic no la manda otra vez.
   Una distinta si pasa: el boton puede decir ya "Apagar" cuando la de prender sigue en camino. */
const ORDENES_EN_CAMINO = new Map();
async function servicio(nombre, acc) {
  if (ORDENES_EN_CAMINO.get(nombre)?.acc === acc) return;
  const orden = { acc };
  ORDENES_EN_CAMINO.set(nombre, orden);
  const soltar = () => { if (ORDENES_EN_CAMINO.get(nombre) === orden) ORDENES_EN_CAMINO.delete(nombre); };
  let hecho = false;
  try { hecho = await pedirServicio(nombre, acc, soltar); } finally { if (!hecho) soltar(); }
}
async function pedirServicio(nombre, acc, soltar) {
  const verbo = { start: "Prender", stop: "Apagar", restart: "Reiniciar" }[acc];
  const quien = { minecraft: "servidor", playit: "Playit", viaproxy: "ViaProxy" }[nombre] || nombre;
  const saldran = { minecraft: "Los que estén jugando saldrán del servidor.", playit: "Los que entraron por internet saldrán del servidor.",
    viaproxy: "Los que juegan en Bedrock saldrán del servidor." }[nombre] || "Puede dejar de funcionar algo del servidor.";
  if (acc !== "start" && (nombre !== "minecraft" || await hayGente()) && !await confirmar(`${verbo} ${quien}`, saldran, acc === "stop")) return false;
  const listo = { start: "Listo, se está prendiendo.", stop: "Listo, quedó apagado.", restart: "Listo, se está reiniciando." }[acc];
  const r = await hacer({ tipo: "servicio", nombre, accion: acc }, listo);
  setTimeout(async () => {
    try { await Promise.all([programar(), actual === "inicio" ? null : PAGINAS.inicio.cargar().catch(() => {})]); }
    finally { if (r.ok) soltar(); }
  }, 1500);
  return !!r.ok;
}
