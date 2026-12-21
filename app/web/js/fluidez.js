/* ¿Va bien, justo o lento? Lo mide y lo decide la PC del servidor (minipc/fluidez.py) */
"use strict";

const NIVELES_FLUIDEZ = { bien: ["ok", "Va bien"], justo: ["aviso", "Va justo"], lento: ["critico", "Va lento"] };
const Fluidez = {
  datos: null, hora: 0,
  // mide si lo ultimo tiene mas de `vieja` segundos; mientras, se sigue viendo lo anterior
  async medir(vieja, alTerminar) {
    if (this.midiendo || Date.now() - this.hora < vieja * 1000) return;
    this.midiendo = true; this.hora = Date.now();
    try { this.datos = await api("/api/fluidez"); }
    catch { this.datos = null; }               // un BlockHost de antes en la otra PC no lo sabe: no se muestra nada
    finally { this.midiendo = false; }
    alTerminar();
  },
  hay() { return !!(this.datos && NIVELES_FLUIDEZ[this.datos.estado]); },
  pastilla() { const [clase, texto] = NIVELES_FLUIDEZ[this.datos.estado]; return el("span", { class: "pill " + clase }, texto); },
  // por que va lento y el boton que lo arregla (nada si va bien)
  causa(pagina, otraVez) {
    const d = this.datos;
    if (!this.hay() || d.estado === "bien") return null;
    const puede = d.arreglo && !(sesionInfo.windows && /rendimiento$/.test(d.arreglo.ir));      // esa pagina todavia no existe en Windows
    return alerta("AVISO", d.titulo, d.texto,
      puede ? boton(d.arreglo.texto, d.arreglo.ir ? "flecha" : "varita", "mini no-mirar", () => this.arreglar(pagina, d, otraVez)) : null);
  },
  async arreglar(pagina, d, otraVez) {
    const a = d.arreglo;
    if (a.ir) return irA(a.ir);
    if (a.accion) return servicio(a.accion.nombre, a.accion.accion);
    if (await cambioConReinicio(pagina, a.texto, "Hay que reiniciar el servidor. Lo puedes cambiar después en Ajustes.", "Cambiando la distancia...", a.cambio)) { this.hora = 0; otraVez(); }
  },
};
