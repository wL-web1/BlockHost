/* Al cerrar la ventana: BlockDeck sigue junto al reloj o se cierra del todo (app/segundo_plano.py). Solo en Windows */
"use strict";

const LO_URGENTE = ["quiere", "cayo"];          // lo que se ofrece avisar mientras no hay ventana
// entrar con usuario y contrasena: no se guarda, asi que sin ventana se olvida igual que sin uso (segundo_plano.py, OLVIDAR_S)
const olvidaContrasena = () => sesionInfo.modo === "remoto" && !sesionInfo.agente;
const OLVIDA = "Entraste con contraseña. 20 minutos después de cerrar la ventana, BlockDeck la olvida. Para seguir recibiendo avisos, ábrelo otra vez.";
const AlCerrar = {
  hay: false, preparando: false, cuerpo: null,
  pedir: (op, d) => api("/api/segundo_plano", { op, idioma: IDIOMAS.actual, ...d }),          // el menu del icono habla el idioma de la pagina
  crear() { return this.caja = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando...")); },
  // `hay`: lo dice /api/sesion. En Linux, en el navegador y con un BlockDeck de antes no se ve nada de esto
  empezar(hay) {
    this.hay = !!hay;
    document.body.classList.toggle("con-reloj", this.hay);
    if (this.hay) this.pedir("ver").catch(() => {});
  },
  async cargar() {
    if (!this.hay) return;
    try { this.d = await this.pedir("ver"); }
    catch (e) { return vaciar(this.caja, noCargo("No se pudo leer qué hace la X", e.message, () => this.cargar())); }
    this.pintar();
  },
  pintar() {
    const x = this.d.x, botones = el("div", { class: "segmentos", role: "group", "aria-label": "Al cerrar la ventana" },
      [["reloj", "reloj", "Seguir junto al reloj"], ["cerrar", "x", "Cerrar del todo"]].map(([v, icono, t]) =>
        el("button", { type: "button", class: "segmento" + (v === x ? " activo" : ""), "aria-pressed": String(v === x), "data-foco": "x-" + v, onclick: () => this.poner({ x: v }) }, ico(icono), t)));
    const sw = interruptor(this.d.inicio, { "aria-label": "Abrir BlockDeck al prender la PC", "data-foco": "x-inicio" });
    sw.addEventListener("change", () => sinTocar([sw], () => this.poner({ inicio: sw.checked })));
    vaciar(this.caja,
      el("div", { class: "opcion-pc" }, control("Al cerrar la ventana", botones, "div"), el("p", { class: "muted peq" }, x === "reloj"
        ? "BlockDeck deja un icono junto al reloj y te sigue avisando. Haz clic en el icono para volver a donde estabas."
        : x ? "BlockDeck se cierra y deja de avisarte en esta PC. Tu servidor no se apaga." : "Todavía no eliges: la próxima vez que la cierres, BlockDeck te pregunta.")),
      x === "reloj" && olvidaContrasena() ? alerta("INFO", "Los avisos duran 20 minutos", OLVIDA) : null,
      el("div", { class: "opcion-pc" }, control("Abrir BlockDeck al prender la PC", sw), el("p", { class: "muted peq" }, "Cuando entras a tu usuario sale solo el icono junto al reloj, sin abrir la ventana.")),
      this.d.inicio && this.d.apagado_en_windows ? apagadoEnWindows() : null);
  },
  async poner(d) {
    try { this.d = await this.pedir("poner", d); aviso("Guardado."); } catch (e) { aviso(e.message, "mal"); }
    this.pintar();
  },
  async preguntar() {
    this.pedir("contesta", { seccion: seccionActual() }).catch(() => {});
    // la pregunta ya esta en pantalla. Si otra ventana la tapo, se vuelve a hacer: la X nunca se queda sin contestar
    if (this.preparando || this.cuerpo && this.cuerpo.isConnected && ventanaAbierta()) return;
    this.preparando = true;
    try {
      if (ventanaAbierta()) $("#modal").cerrar(null);
      const pc = await api("/api/avisos/pc").catch(() => null), faltan = pc && pc.puede ? LO_URGENTE.filter(id => !pc.cuando.includes(id)) : [];
      const avisar = el("input", { type: "checkbox", checked: true });
      this.cuerpo = el("div", { class: "columna" },
        el("p", {}, "BlockDeck puede seguir junto al reloj, gastando menos memoria. Tu servidor sigue igual con las dos opciones."),
        olvidaContrasena() ? el("p", { class: "muted" }, OLVIDA) : null,
        faltan.length ? el("label", { class: "chk" }, avisar, " Avisarme en esta PC si alguien quiere entrar o si el servidor se cae") : null,
        el("p", { class: "muted peq" }, "¿No ves el icono? Toca la flecha ^ que está junto al reloj. Esto se cambia en Ajustes, en La PC y la conexión."));
      this.preparando = false;
      const x = await modal("¿Qué hago al cerrar la ventana?", this.cuerpo,
        [{ texto: "Cerrar del todo", clase: "gris", valor: "cerrar" }, { texto: "Seguir junto al reloj", valor: "reloj" }]);
      if (!x) return;          // Escape: la ventana se queda abierta
      if (x === "reloj" && faltan.length && avisar.checked) await api("/api/avisos/pc", { cuando: [...pc.cuando, ...faltan], idioma: IDIOMAS.actual }).catch(() => {});
      await this.pedir("elegir", { x, seccion: seccionActual() });
    } catch (e) { aviso(e.message, "mal"); }
    finally { this.preparando = false; }
  }
};
// la persona lo apago en Windows: BlockDeck no se lo cambia, le dice donde se prende
const apagadoEnWindows = () => alerta("AVISO", "Windows lo tiene apagado", "Mientras siga así, no va a pasar solo. Préndelo en la Configuración de Windows: Aplicaciones, Inicio.");

// las llama BlockDeck (segundo_plano.py) al tocar la X: contestar "contesta" le dice que la pagina no esta trabada
const preguntarAlCerrar = () => { AlCerrar.preguntar(); };
const dondeEstoy = () => { AlCerrar.pedir("contesta", { seccion: seccionActual() }).catch(() => {}); };
