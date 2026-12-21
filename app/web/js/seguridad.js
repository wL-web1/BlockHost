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
      el("section", { class: "tarjeta" }, h3(0, 0, "Revision", this.puntaje, el("span", { class: "acciones" }, boton("Revisar de nuevo", "reiniciar", "mini gris", () => this.cargar()))), this.lista),
      el("div", { class: "rejilla dos" },
        tarjeta(0, 0, "Contrasena de la PC del servidor",
          el("label", { class: "campo" }, el("span", {}, "Contrasena nueva (minimo 10 caracteres)"), this.pw1),
          el("label", { class: "campo" }, el("span", {}, "Repitela"), this.pw2),
          el("p", { class: "muted peq" }, "Una frase de 4 palabras es facil de recordar y dificil de adivinar."),
          el("div", { class: "grupo-btn" }, boton("Cambiar contrasena", "candado", "", () => this.cambiarPw()))),
        tarjeta(0, 0, "Protecciones de este programa", el("div", { class: "lista" },
          proteccion("Solo funciona en esta computadora, con un codigo secreto por sesion"),
          proteccion("La contrasena solo vive en memoria; nunca se guarda"),
          proteccion("Verifica la identidad de la PC del servidor (llave SSH)"),
          proteccion("Se cierra la sesion sola tras 20 minutos sin uso"),
          proteccion("Cada accion queda anotada en el registro")))),
      masDetalles("Registro de acciones", this.reg));
  },
  async cargar() {
    vaciar(this.lista, el("p", { class: "muted" }, "Revisando..."));
    const [s, reg] = await Promise.all([api("/api/seguridad"), api("/api/registro")]);
    const rv = s.revisiones, buenos = rv.filter(c => c.ok).length;
    this.puntaje.className = "pill " + (buenos === rv.length ? "ok" : buenos >= rv.length - 2 ? "aviso" : "critico");
    this.puntaje.textContent = `${buenos} de ${rv.length} en orden`;
    vaciar(this.lista, rv.map(c => alerta(c.ok ? "OK" : c.ok === null ? "INFO" : "AVISO", c.titulo, c.detalle,
      c.arreglo && !c.ok ? boton("Arreglar", "varita", "mini verde", () => this.arreglar(c)) : null)));
    vaciar(this.reg, reg.lineas.length ? reg.lineas.map(l => el("div", { class: "item peq" }, l)) : el("p", { class: "muted" }, "Todavia no hay acciones."));
  },
  async arreglar(c) {
    if (!await confirmar("Arreglar", `¿Aplicar: ${c.titulo}?`)) return;
    await hacer({ tipo: "arreglar", id: c.arreglo }, `${c.titulo}: aplicado.`); this.cargar();
  },
  async cambiarPw() {
    if (this.pw1.value.length < 10) return aviso("Debe tener al menos 10 caracteres.", "mal");
    if (this.pw1.value !== this.pw2.value) return aviso("Las dos contrasenas no coinciden.", "mal");
    if (!await confirmar("Cambiar contrasena", "La proxima vez tendras que entrar con la contrasena nueva. ¿Continuar?")) return;
    const r = await hacer({ tipo: "password", nueva: this.pw1.value }, "Contrasena cambiada. Guardala en un lugar seguro.");
    if (r.ok) { this.pw1.value = this.pw2.value = ""; }
  }
});
