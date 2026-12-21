/* Ajustes > Seguridad: como esta tu servidor, en palabras simples, con un boton para arreglar cada punto */
"use strict";

definir("seguridad", {
  cada: null,
  crear(r) {
    this.estado = el("div"); this.salida = nuevaSalida();
    this.lista = el("div", { class: "columna" }); this.reg = el("div", { class: "lista registro" });
    this.pin = el("div", { class: "columna" });
    this.pw1 = el("input", { type: "password", autocomplete: "off" }); this.pw2 = el("input", { type: "password", autocomplete: "off" });
    this.puntaje = el("span", { class: "pill gris" }, "…");
    this.cajaPw = tarjeta(0, 0, "Contraseña de la PC del servidor",
      el("label", { class: "campo" }, el("span", {}, "Contraseña nueva (mínimo 10 caracteres)"), this.pw1),
      el("label", { class: "campo" }, el("span", {}, "Repítela"), this.pw2),
      el("p", { class: "muted peq" }, "Una frase de 4 palabras es fácil de recordar y difícil de adivinar."),
      el("div", { class: "grupo-btn" }, boton("Cambiar contraseña", "candado", "", () => this.cambiarPw())));
    this.cajaPw.classList.add("solo-linux");
    vaciar(r, this.estado,
      el("section", { class: "tarjeta" }, h3(0, 0, "Tu servidor", this.puntaje, el("span", { class: "acciones" }, boton("Revisar de nuevo", "reiniciar", "mini gris", () => this.cargar()))), this.lista),
      el("section", { class: "tarjeta", id: "cajaPin" }, h3(0, 0, "Bloqueo con PIN"), this.pin),
      this.cajaPw,
      masDetalles("Registro de acciones", this.reg), resultado(this.salida));
  },
  async cargar() {
    vaciar(this.lista, el("p", { class: "muted" }, "Revisando..."));
    this.cargarPin();
    let s, reg;
    try { [s, reg] = await Promise.all([api("/api/seguridad"), api("/api/registro")]); }
    catch (e) { this.puntaje.textContent = "—"; return vaciar(this.lista, noCargo("No se pudo revisar la seguridad", e.message, () => this.cargar())); }
    const orden = c => c.ok === false ? 0 : c.ok === null ? 1 : 2, rv = s.revisiones.slice().sort((a, b) => orden(a) - orden(b));
    const malos = rv.filter(c => c.ok === false).length;
    this.puntaje.className = "pill " + (malos ? "aviso" : "ok");
    this.puntaje.textContent = malos ? tr(malos === 1 ? "1 cosa por arreglar" : `${malos} cosas por arreglar`) : tr("Todo en orden");
    const fila = c => alerta(c.ok ? "OK" : c.ok === null ? "INFO" : "AVISO", c.titulo, c.detalle, c.arreglo && !c.ok ? boton(c.arreglo.texto, c.arreglo.ir ? "flecha" : "varita", "mini", () => this.arreglar(c)) : null);
    vaciar(this.lista, rv.filter(c => !c.ok).map(fila), malos < rv.length ? masDetalles("Lo que ya está bien", el("div", { class: "columna" }, rv.filter(c => c.ok).map(fila))) : null);
    vaciar(this.reg, reg.lineas.length ? reg.lineas.map(l => el("div", { class: "item peq" }, l)) : el("p", { class: "muted" }, "Todavía no hay acciones."));
  },
  async arreglar(c) {
    const a = c.arreglo;
    if (a.ir) return irA(a.ir);
    if (a.reinicio) { if (!await cambioConReinicio(this, c.titulo, a.aviso, "Aplicando el cambio y reiniciando...", a.accion)) return; }
    else {
      if (a.aviso && !await confirmar(c.titulo, a.aviso)) return;
      await hacer(a.accion);
    }
    this.cargar();
  },
  async cargarPin() {
    let p;
    try { p = await api("/api/pin", { op: "ver" }); }
    catch (e) { return vaciar(this.pin, noCargo("No se pudo revisar el PIN", e.message, () => this.cargarPin())); }
    vaciar(this.pin,
      el("p", { class: "muted" }, p.hay ? "Se pide al abrir BlockHost y tras 10 minutos sin uso." : "Para que nadie más maneje tu servidor desde esta PC."),
      el("div", { class: "grupo-btn" }, p.hay
        ? [boton("Bloquear ahora", "candado", "", () => Pin.bloquear()), boton("Cambiar PIN", "lapiz", "gris", () => Pin.poner(true).then(() => this.cargarPin())),
          boton("Quitar PIN", "x", "gris", () => Pin.quitar().then(() => this.cargarPin()))]
        : boton("Poner PIN", "candado", "", () => Pin.poner(false).then(() => this.cargarPin()))));
  },
  async cambiarPw() {
    if (this.pw1.value.length < 10) return aviso("Escribe una contraseña de 10 caracteres o más.", "mal");
    if (this.pw1.value !== this.pw2.value) return aviso("Las dos contraseñas no coinciden. Escríbelas otra vez.", "mal");
    if (!await confirmar("Cambiar contraseña", "La próxima vez entras con la contraseña nueva.")) return;
    const r = await hacer({ tipo: "password", nueva: this.pw1.value }, "Contraseña cambiada. Guárdala en un lugar seguro.");
    if (r.ok) { this.pw1.value = this.pw2.value = ""; }
  }
});
