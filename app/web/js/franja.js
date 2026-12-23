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
  medida(id, pct) {
    if (typeof pct !== "number") return null;
    const v = Math.round(pct), nivel = this.color(v), [nombre, icono] = PIEZAS[id];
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
  simple: (id, valor, nivel) => el("span", { class: ("franja-dato " + (nivel || "")).trim(), title: PIEZAS[id][0] }, ico(PIEZAS[id][1]), el("span", { class: "franja-nombre" }, PIEZAS[id][0]), el("b", {}, valor)),
  // un dato de la ultima lectura, para la franja o para la barra de arriba. null: ahora no hay nada que decir
  dato(id) {
    const e = ultimoEstado || {}, est = (e.minecraft || {}).estado || {}, calor = (e.temperatura || {}).max_c, dias = (e.respaldos || {}).dias_desde_ultimo;
    if (id === "gente") return est.en_linea ? this.simple(id, `${est.jugadores ?? 0} / ${est.max_jugadores ?? "?"}`) : null;
    if (id === "ritmo") return est.en_linea && Fluidez.hay() ? Fluidez.pastilla() : null;
    if (id === "temp") return typeof calor === "number" ? this.simple(id, Math.round(calor) + " °C", calor >= FRANJA_CALIENTE ? "aviso" : "") : null;
    if (id === "hace") return this.simple(id, typeof dias === "number" ? haceTxt(Date.now() / 1000 - dias * 86400) : "ninguno");
    if (id === "hora") return this.simple(id, new Date().toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" }));
    return this.medida(id, { cpu: (e.cpu || {}).uso_pct, ram: (e.memoria || {}).usada_pct, disco: (e.disco || {}).usado_pct }[id]);
  },
  pieza(id) { const n = this.dato(id); if (n) n.dataset.pieza = "abajo/" + id; return n; },
  pintar() {
    if (!this.caja || !sesionActiva) return;
    const e = ultimoEstado, viejo = this.hora && Date.now() - this.hora > FRANJA_VIEJO_MS;
    BarraSup.datos(e && !this.caido && !viejo);
    if (this.caido || viejo) {
      return this.poner("caido", el("span", { class: "franja-dato critico" }, ico("alerta"),
        el("span", {}, sesionInfo.modo === "local" ? "No se puede leer el servidor." : "La PC del servidor no responde."),
        this.hora ? el("span", {}, `Última lectura: ${new Date(this.hora).toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" })}`) : null));
    }
    const orden = Piezas.ids("abajo"), alFinal = orden[orden.length - 1] === "hace";      // el respaldo, a la derecha, como siempre
    if (!e) return this.poner("leyendo", orden.length ? el("span", { class: "franja-dato" }, el("span", { class: "girando" }), "Leyendo la PC del servidor...") : null);
    // lo que la persona eligio, en su orden (Ajustes > Personalizar > Menu y barras). Los avisos salen siempre, aunque no haya elegido nada
    const calor = (e.temperatura || {}).max_c;
    this.poner("",
      orden.filter(i => !(alFinal && i === "hace")).map(i => this.pieza(i)),
      calor >= FRANJA_CALIENTE && !orden.includes("temp") ? el("span", { class: "franja-dato aviso", title: "Temperatura" }, ico("temp"), el("b", {}, Math.round(calor) + " °C"), "Caliente") : null,
      this.dormir(),
      alFinal ? [el("span", { class: "espacio" }), this.pieza("hace")] : null);
  },
  // solo se repinta si algo cambio: asi no se pierde el foco del boton ni el lector de pantalla lo repite
  poner(clase, ...hijos) {
    const nueva = el("div", { class: "franja-datos" }, ...hijos);
    this.caja.classList.toggle("caido", clase === "caido");
    this.caja.classList.toggle("oculto", !nueva.childElementCount);          // sin piezas ni avisos no ocupa nada
    if (this.caja.firstChild && this.caja.firstChild.textContent === nueva.textContent && this.caja.dataset.clase === clase) return;
    const enBoton = this.caja.contains(document.activeElement);
    this.caja.dataset.clase = clase; vaciar(this.caja, nueva);
    if (enBoton) { const b = this.caja.querySelector("button"); if (b) b.focus(); }
  }
};
