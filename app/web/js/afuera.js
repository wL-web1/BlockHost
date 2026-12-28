/* Invitar > ¿Se puede entrar desde afuera?: lo prueba un servicio de internet, solo si el dueno dijo que si (app/afuera.py) */
"use strict";

const Afuera = {
  // null: todavia no se sabe, o esa PC tiene un BlockDeck anterior
  permiso: null, dir: null, resultado: null,
  crear() { this.cuerpo = el("div", { class: "columna" }); this.caja = tarjeta(0, 0, "¿Se puede entrar desde afuera?", this.cuerpo); this.caja.id = "desdeAfuera"; this.caja.classList.add("oculto"); return this.caja; },
  // solo se pregunta si hay una direccion de internet que probar
  leer: async dirs => soyDueno() && dirs.some(esDirInternet) ? api("/api/afuera").then(r => r.permiso).catch(() => null) : null,
  // d: la direccion que se comparte en esta pestana
  mostrar(d, bedrock) {
    const antes = this.clave;
    this.dir = d && esDirInternet(d) ? { direccion: d.direccion, puerto: String(d.puerto || ""), bedrock } : null;
    this.clave = JSON.stringify([Marca.clave("afuera"), this.dir]);
    if (this.clave !== antes) this.resultado = null;          // lo que se probo era otra direccion
    this.pintar();
  },
  pintar() {
    const hay = !!this.dir && soyDueno() && this.permiso !== null, r = this.resultado;
    this.caja.classList.toggle("oculto", !hay);
    if (!hay) return;
    const NIVEL = { si: ["OK", "Sí se puede entrar"], no: ["AVISO", "No se puede entrar desde afuera"], duda: ["INFO", "No se pudo comprobar"], apagado: ["AVISO", "Primero prende el servidor"] };
    vaciar(this.cuerpo, r ? alerta(...NIVEL[r.estado], r.texto) : el("p", { class: "muted" }, "Se prueba desde internet, como si fuera un amigo en su casa."),
      pie(this.permiso ? boton("Quitar permiso", null, "gris", () => this.quitar()) : null,
        this.btn = boton(r ? "Comprobar otra vez" : "Comprobar", "red", "", () => this.comprobar())));
  },
  async comprobar() {
    if (!this.permiso) {
      if (!await confirmar("¿Comprobar desde internet?", "Lo hace mcsrvstat.us, una página gratis: verá la dirección de tu servidor y la de tu internet. Puedes quitar el permiso cuando quieras.", false, "Sí, comprobar")) return;
      if (!(await hacer({ tipo: "afuera_permiso", si: true })).ok) return;
      this.permiso = true; this.pintar();
    }
    const clave = this.clave;
    const r = await sinTocar([this.btn], () => api("/api/afuera", this.dir)).catch(e => aviso(e.message, "mal"));
    if (!r || clave !== this.clave) return;
    this.resultado = r; this.pintar(); decir(r.texto);
  },
  async quitar() {
    if (!(await hacer({ tipo: "afuera_permiso", si: false }, "Permiso quitado. Ya no se pregunta a esa página.")).ok) return;
    this.permiso = false; this.resultado = null; this.pintar();
  }
};
