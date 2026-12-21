/* Fabric al dia: avisa en Inicio cuando hay uno mas nuevo y pone el boton en "Cambiar la version". La version de Minecraft no cambia. */
"use strict";

const Cargador = {
  CADA: 6 * 3600 * 1000, REINTENTO: 600 * 1000, OCULTO: "fabricOculto",
  d: null, toca: 0,
  async leer() {
    if (Date.now() < this.toca) return this.d;
    this.toca = Date.now() + this.CADA;
    try { this.d = await api("/api/loader", {}); } catch { this.toca = Date.now() + this.REINTENTO; }      // sin internet se queda lo ultimo que se supo
    return this.d;
  },
  hay() { return !!(this.d && this.d.desactualizado && soyDueno()); },
  async enInicio(caja) {
    await this.leer();
    if (!this.hay() || localStorage.getItem(this.OCULTO) === this.d.ultima) return vaciar(caja);
    if (caja.dataset.version === this.d.ultima && caja.hasChildNodes()) return;      // ya se ve: no se pinta bajo el dedo de quien va a tocarlo
    caja.dataset.version = this.d.ultima;
    vaciar(caja, alerta("INFO", "Hay un Fabric más nuevo", "Algunos mods nuevos lo piden. Tus mods y tus mundos se quedan igual.",
      boton("Actualizar Fabric", "descarga", "mini", () => this.actualizar()),
      botonIco("x", "mini gris", "Ocultar", () => { localStorage.setItem(this.OCULTO, this.d.ultima); vaciar(caja); })));
  },
  async enVersion(caja) {
    await this.leer();
    if (!this.hay()) return vaciar(caja);
    vaciar(caja, boton("Actualizar Fabric", "descarga", "gris", () => { irA("inicio"); this.actualizar(); }));
  },
  async actualizar() {
    const { actual, ultima } = this.d;
    const ini = PAGINAS.inicio;
    await cambioConReinicio(ini, "Actualizar Fabric", `Fabric pasa de la ${actual} a la ${ultima}. Si el servidor no prende con la nueva, vuelve solo a la de antes.`, "Actualizando Fabric...", { tipo: "loader_actualizar", version: ultima });
    this.toca = 0; this.enInicio(ini.fabric);
  }
};
