/* Abajo, en todas las pantallas: como va la PC del servidor, quien juega y el ultimo respaldo.
   Sin conexion lo dice: nunca deja numeros viejos como si fueran de ahora. */
"use strict";

const FRANJA_LLENO = [90, 80];           // desde aqui en rojo, y desde aqui en amarillo (%)
const FRANJA_CALIENTE = 80;              // °C
const FRANJA_VIEJO_MS = 60000;           // sin una lectura buena en este rato, los numeros ya no valen
const FRANJA_AVISO_DORMIR_S = 600;       // se avisa cuando faltan 10 minutos o menos

const Franja = {
  hora: 0, caido: false,
  empezar() { this.caja = $("#franja"); setInterval(() => this.pintar(), 5000); },
  leido() { this.hora = Date.now(); this.caido = false; this.pintar(); },
  fallo() { this.caido = true; this.pintar(); },
  color: pct => pct >= FRANJA_LLENO[0] ? "critico" : pct >= FRANJA_LLENO[1] ? "aviso" : "",
  medida(icono, nombre, pct) {
    if (typeof pct !== "number") return null;
    const v = Math.round(pct), nivel = this.color(v);
    return el("span", { class: "franja-dato " + nivel, title: nombre }, ico(icono), el("span", { class: "franja-nombre" }, nombre), el("b", {}, v + "%"),
      nivel ? el("span", { class: "visualmente-oculto" }, " (casi lleno)") : null);
  },
  // "Se duerme en 6 min", contado desde que lo dijo la PC del servidor
  dormir() {
    const ini = PAGINAS.inicio, d = ini.desp || {};
    if (!d.activo || d.estado !== "despierto" || typeof d.faltan_s !== "number") return null;
    const faltan = d.faltan_s - (Date.now() - ini.despLeido) / 1000;
    if (faltan > FRANJA_AVISO_DORMIR_S) return null;
    const min = Math.max(1, Math.ceil(faltan / 60));
    return el("span", { class: "franja-dato aviso" }, ico("luna"), el("span", {}, `Se duerme en ${min} min`),
      d.seguir ? boton("Seguir despierto", null, "mini gris pide-prender", () => this.seguir()) : null);
  },
  async seguir() {
    const r = await hacer({ tipo: "seguir_despierto" });
    if (r.ok) { PAGINAS.inicio.despHora = 0; await PAGINAS.inicio.cargar().catch(() => {}); }
  },
  pintar() {
    if (!this.caja || !sesionActiva) return;
    const e = ultimoEstado, viejo = this.hora && Date.now() - this.hora > FRANJA_VIEJO_MS;
    if (this.caido || viejo) {
      return this.poner("caido", el("span", { class: "franja-dato critico" }, ico("alerta"),
        el("span", {}, sesionInfo.modo === "local" ? "No se puede leer el servidor." : "La PC del servidor no responde."),
        this.hora ? el("span", {}, `Última lectura: ${new Date(this.hora).toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" })}`) : null));
    }
    if (!e) return this.poner("leyendo", el("span", { class: "franja-dato" }, el("span", { class: "girando" }), "Leyendo la PC del servidor..."));
    const est = (e.minecraft || {}).estado || {}, rp = e.respaldos || {}, calor = (e.temperatura || {}).max_c;
    const dias = rp.dias_desde_ultimo;
    // lo que la persona eligio, en su orden (Ajustes > Personalizar > Franja de abajo); los avisos salen siempre
    const datos = {
      jugadores: est.en_linea ? el("span", { class: "franja-dato", title: "Jugadores" }, ico("jugadores"), el("span", { class: "franja-nombre" }, "Jugadores"), el("b", {}, `${est.jugadores ?? 0} / ${est.max_jugadores ?? "?"}`)) : null,
      estado: est.en_linea && Fluidez.hay() ? Fluidez.pastilla() : null,
      procesador: this.medida("cpu", "Procesador", (e.cpu || {}).uso_pct), memoria: this.medida("ram", "Memoria", (e.memoria || {}).usada_pct), disco: this.medida("disco", "Disco", (e.disco || {}).usado_pct),
      respaldo: el("span", { class: "franja-dato", title: "Último respaldo" }, ico("guardar"), el("span", { class: "franja-nombre" }, "Último respaldo"),
        el("b", {}, typeof dias === "number" ? haceTxt(Date.now() / 1000 - dias * 86400) : "ninguno")) };
    const orden = Gustos.franja(), alFinal = orden[orden.length - 1] === "respaldo";      // el respaldo, a la derecha, como siempre
    this.poner("",
      orden.filter(i => !(alFinal && i === "respaldo")).map(i => datos[i]),
      calor >= FRANJA_CALIENTE ? el("span", { class: "franja-dato aviso", title: "Temperatura" }, ico("temp"), el("b", {}, Math.round(calor) + " °C"), "Caliente") : null,
      this.dormir(),
      alFinal ? [el("span", { class: "espacio" }), datos.respaldo] : null);
  },
  // solo se repinta si algo cambio: asi no se pierde el foco del boton ni el lector de pantalla lo repite
  poner(clase, ...hijos) {
    const nueva = el("div", { class: "franja-datos" }, ...hijos);
    this.caja.classList.toggle("caido", clase === "caido");
    if (this.caja.firstChild && this.caja.firstChild.textContent === nueva.textContent && this.caja.dataset.clase === clase) return;
    const enBoton = this.caja.contains(document.activeElement);
    this.caja.dataset.clase = clase; vaciar(this.caja, nueva);
    if (enBoton) { const b = this.caja.querySelector("button"); if (b) b.focus(); }
  }
};
