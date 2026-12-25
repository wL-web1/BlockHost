/* Ajustes > Personalizar > Sonidos */
"use strict";

const PanelSonidos = {
  crear() {
    const si = interruptor(false, { "aria-label": "Sonidos" }), volumen = el("input", { type: "range", min: 0, max: 100, step: 5, "aria-label": "Volumen" }), dice = el("output", { class: "deslizador-dice" });
    si.addEventListener("change", () => { Sonidos.poner({ si: si.checked }); if (si.checked) { this.ponerBoton(); Sonidos.sonar("entra").catch(() => {}); } });
    volumen.addEventListener("input", () => { dice.textContent = volumen.value + "%"; });
    volumen.addEventListener("change", () => { Sonidos.poner({ volumen: Number(volumen.value) }); Sonidos.sonar("entra").catch(() => {}); });
    const filas = EVENTOS_SONIDO.map(e => this.fila(e));
    const marcar = () => {
      const d = Sonidos.todo();
      si.checked = d.si; volumen.value = d.volumen; dice.textContent = d.volumen + "%"; volumen.setAttribute("aria-valuetext", dice.textContent);
      filas.forEach(f => f.pintar(d));
    };
    Sonidos.alCambiar.push(marcar); marcar();
    const paquete = segGustos("sonido", "Cómo suenan");
    paquete.addEventListener("click", ev => { if (ev.target.closest(".segmento")) Sonidos.sonar("prender").catch(() => {}); });
    return [el("div", { class: "ajustes-rejilla" },
        el("label", { class: "ctl" }, el("span", { class: "ctl-etq" }, el("span", {}, el("b", {}, "Sonidos"), el("span", { class: "muted peq" }, "Suenan en esta PC mientras BlockDeck está abierto."))), el("span", { class: "ctl-valor" }, si)),
        control("Volumen", el("span", { class: "deslizador" }, volumen, dice), "div"), paquete),
      el("section", { class: "tarjeta" }, h3(0, 0, "Cuándo suenan"), el("div", { class: "lista-filas" }, filas.map(f => f.nodo)),
        el("p", { class: "muted peq" }, "Tus sonidos: WAV, OGG o MP3 de hasta 5 segundos y 500 KB. Se quedan en esta PC y no van en los temas.")),
      pieGustos(this.volver())];
  },
  // el boton de callar se pone solo la primera vez; si la persona lo quita, no vuelve
  ponerBoton() {
    if (localStorage.getItem("sonidoEnBarra")) return;
    localStorage.setItem("sonidoEnBarra", "1");
    CambiosGusto.sinAnotar(() => Piezas.agregar("arriba", "sonido"));          // deshacerlo dejaria los sonidos puestos y sin su boton
  },
  fila([evento, nombre, icono]) {
    const si = interruptor(true, { "aria-label": nombre }), cual = el("span", { class: "muted peq" });
    si.addEventListener("change", () => { const no = Sonidos.todo().no; Sonidos.poner({ no: si.checked ? no.filter(e => e !== evento) : [...no, evento] }); });
    const [elegir, entrada] = campoArchivo("audio/wav,audio/ogg,audio/mpeg,.wav,.ogg,.mp3", "Usar el mío", "carpeta", async (f, b) => {
      try { await Sonidos.ponerPropio(evento, f); quitarError(b); Sonidos.sonar(evento).catch(() => {}); } catch (e) { errorCampo(b, e.message); }
    });
    elegir.classList.add("mini"); elegir.setAttribute("aria-label", `${tr("Usar el mío")}: ${tr(nombre)}`);
    const quitar = botonIco("x", "mini gris", `${tr("Quitar mi sonido")}: ${tr(nombre)}`, () => Sonidos.quitarPropio(evento).then(() => elegir.focus()).catch(() => aviso("No se pudo quitar el sonido.", "mal")));
    const oir = boton("Escuchar", "play", "mini gris", () => { Sonidos.sonar(evento).catch(() => aviso("Ese sonido no se pudo abrir.", "mal")); });
    oir.setAttribute("aria-label", `${tr("Escuchar")}: ${tr(nombre)}`);
    return {
      nodo: el("div", { class: "fila-item", "data-evento": evento }, orbe(icono), el("div", { class: "fila-item-txt" }, el("b", {}, nombre), cual), el("div", { class: "grupo-btn" }, quitar, elegir, entrada, oir), si),
      pintar(d) {
        const mio = Sonidos.propios[evento];
        si.checked = !d.no.includes(evento); quitar.classList.toggle("oculto", !mio);
        vaciar(cual, mio ? crudo(mio.nombre) : "El que viene con BlockDeck");
      }
    };
  },
  volver() {
    const b = boton("Volver a como venía", "deshacer", "gris", async () => {
      for (const [e] of EVENTOS_SONIDO) if (Sonidos.propios[e]) await Sonidos.quitarPropio(e);
      localStorage.removeItem("sonidos"); Gustos.volver("sonido"); Sonidos.avisar(); decir(tr("Listo: como venía."));
    });
    const marcar = () => apagarSinPerderFoco(b, JSON.stringify(Sonidos.todo()) === JSON.stringify(SONIDO_NORMAL) && !Object.keys(Sonidos.propios).length && Gustos.esNormal("sonido"));
    Sonidos.alCambiar.push(marcar); Gustos.alCambiar.push(marcar); marcar();
    return b;
  }
};
