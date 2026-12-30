/* Bloqueo con PIN: la pantalla que lo pide y los cuadros para ponerlo o quitarlo. Quien manda es el programa, no esta pagina */
"use strict";

const PIN_SIN_USO_MS = 10 * 60 * 1000;
const campoPin = etiqueta => el("input", { type: "password", inputmode: "numeric", maxlength: "8", autocomplete: "off", "aria-label": etiqueta, class: "campo-pin" });
const Pin = {
  hay: false,
  // la pagina quedo tapada: se quita todo de la vista hasta que el programa acepte el PIN
  pedir() {
    if (!$("#pantallaPin").classList.contains("oculto")) return;
    if (ventanaAbierta()) $("#modal").cerrar(null);
    this.hay = true; sesionActiva = false; Arranque.quitar(); clearTimeout(reloj); titular();
    for (const id of ["#app", "#pantallaBienvenida", "#pantallaLogin", "#cubiertaModal"]) $(id).classList.add("oculto");
    $("#pantallaPin").classList.remove("oculto"); $("#pinCampo").value = ""; $("#pinCampo").focus();
  },
  async abrir() {
    $("#pinError").textContent = "";
    try { await api("/api/pin", { op: "abrir", pin: $("#pinCampo").value }); location.reload(); }
    catch (e) { $("#pinError").textContent = textoError(e.message); $("#pinCampo").setAttribute("aria-invalid", "true"); $("#pinCampo").value = ""; $("#pinCampo").focus(); }
  },
  async bloquear() { if ((await api("/api/pin", { op: "bloquear" })).bloqueada) this.pedir(); },
  // null si se guardo; si no, el campo y que paso: la ventana sigue abierta con lo escrito
  async cambiar(datos, listo, campo) {
    try { this.hay = (await api("/api/pin", datos)).hay; aviso(listo); return null; }
    catch (e) { return [campo, textoError(e.message)]; }
  },
  async poner(habia) {
    const viejo = habia ? campoPin("PIN de ahora") : null, uno = campoPin("PIN nuevo"), dos = campoPin("Repite el PIN nuevo");
    const fila = (t, c) => c && el("label", { class: "campo" }, el("span", {}, t), c);
    await modal(habia ? "Cambiar PIN" : "Poner PIN", el("div", { class: "columna" }, fila("PIN de ahora", viejo), fila("PIN nuevo (de 4 a 8 números)", uno), fila("Repite el PIN nuevo", dos),
      el("p", { class: "muted peq" }, "Apúntalo en un lugar seguro: BlockDeck no puede decírtelo después.")), [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Guardar PIN", valor: true,
        revisar: () => uno.value === dos.value ? this.cambiar({ op: "poner", nuevo: uno.value, pin: viejo ? viejo.value : "" }, "PIN guardado.", viejo || uno)
          : [dos, "Los dos PIN no son iguales. Escríbelos otra vez."] }]);
  },
  async quitar() {
    const campo = campoPin("PIN de ahora");
    await modal("Quitar PIN", el("label", { class: "campo" }, el("span", {}, "PIN de ahora"), campo), [{ texto: "Cancelar", clase: "gris", valor: false },
      { texto: "Quitar PIN", valor: true, revisar: () => this.cambiar({ op: "quitar", pin: campo.value }, "PIN quitado.", campo) }]);
  }
};
$("#formPin").addEventListener("submit", ev => { ev.preventDefault(); Pin.abrir(); });
$("#pinOlvido").addEventListener("click", () => $("#pinAyuda").classList.toggle("oculto"));
api("/api/pin", { op: "ver" }).then(p => { Pin.hay = p.hay; }).catch(() => {});
setInterval(() => { if (Pin.hay && sesionActiva && Date.now() - ultimaActividad > PIN_SIN_USO_MS) Pin.bloquear().catch(() => {}); }, 15000);
