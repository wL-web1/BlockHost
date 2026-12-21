/* Ajustes > Seguridad */
"use strict";

definir("seguridad", {
  cada: null,
  crear(r) {
    this.lista = el("div", { class: "columna" }); this.reg = el("div", { class: "lista registro" });
    this.pw1 = el("input", { type: "password", autocomplete: "off" }); this.pw2 = el("input", { type: "password", autocomplete: "off" });
    this.puntaje = el("span", { class: "pill gris" }, "…");
    const proteccion = t => el("div", { class: "item" }, ico("check", "txt-ok"), el("span", {}, t));
    vaciar(r,
      el("section", { class: "tarjeta" }, h3(0, 0, "Revisión", this.puntaje, el("span", { class: "acciones" }, boton("Revisar de nuevo", "reiniciar", "mini gris", () => this.cargar()))), this.lista),
      el("div", { class: "rejilla dos" },
        tarjeta(0, 0, "Contraseña de la PC del servidor",
          el("label", { class: "campo" }, el("span", {}, "Contraseña nueva (mínimo 10 caracteres)"), this.pw1),
          el("label", { class: "campo" }, el("span", {}, "Repítela"), this.pw2),
          el("p", { class: "muted peq" }, "Una frase de 4 palabras es fácil de recordar y difícil de adivinar."),
          el("div", { class: "grupo-btn" }, boton("Cambiar contraseña", "candado", "", () => this.cambiarPw()))),
        tarjeta(0, 0, "Protecciones de este programa", el("div", { class: "lista" },
          proteccion("Solo funciona en esta PC, con un código secreto nuevo cada vez que se abre"),
          proteccion("Tu contraseña nunca se guarda en el disco"),
          proteccion("Comprueba que la PC del servidor sea la tuya y no otra"),
          proteccion("Se cierra la sesión sola tras 20 minutos sin uso"),
          proteccion("Cada acción queda anotada en el registro")))),
      masDetalles("Registro de acciones", this.reg));
  },
  async cargar() {
    vaciar(this.lista, el("p", { class: "muted" }, "Revisando..."));
    let s, reg;
    try { [s, reg] = await Promise.all([api("/api/seguridad"), api("/api/registro")]); }
    catch (e) { this.puntaje.textContent = "—"; return vaciar(this.lista, noCargo("No se pudo revisar la seguridad", e.message, () => this.cargar())); }
    const rv = s.revisiones, buenos = rv.filter(c => c.ok).length;
    this.puntaje.className = "pill " + (buenos === rv.length ? "ok" : buenos >= rv.length - 2 ? "aviso" : "critico");
    this.puntaje.textContent = `${buenos} de ${rv.length} en orden`;
    vaciar(this.lista, rv.map(c => alerta(c.ok ? "OK" : c.ok === null ? "INFO" : "AVISO", c.titulo, c.detalle,
      c.arreglo && !c.ok ? boton("Arreglar", "varita", "mini verde", () => this.arreglar(c)) : null)));
    vaciar(this.reg, reg.lineas.length ? reg.lineas.map(l => el("div", { class: "item peq" }, l)) : el("p", { class: "muted" }, "Todavía no hay acciones."));
  },
  async arreglar(c) {
    if (!await confirmar("Arreglar", `Se arreglará: ${c.titulo}.`)) return;
    await hacer({ tipo: "arreglar", id: c.arreglo }, `${c.titulo}: aplicado.`); this.cargar();
  },
  async cambiarPw() {
    if (this.pw1.value.length < 10) return aviso("Escribe una contraseña de 10 caracteres o más.", "mal");
    if (this.pw1.value !== this.pw2.value) return aviso("Las dos contraseñas no coinciden. Escríbelas otra vez.", "mal");
    if (!await confirmar("Cambiar contraseña", "La próxima vez entras con la contraseña nueva.")) return;
    const r = await hacer({ tipo: "password", nueva: this.pw1.value }, "Contraseña cambiada. Guárdala en un lugar seguro.");
    if (r.ok) { this.pw1.value = this.pw2.value = ""; }
  }
});
