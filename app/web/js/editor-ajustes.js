/* Un grupo de ajustes del servidor con su boton Guardar. Lo usan Reglas de juego (mundo.js) y Servidor (servidor.js) */
"use strict";

const DISTANCIAS = ["view-distance", "simulation-distance"];
// se cambian con un comando: sin reiniciar
const AJUSTES_VIVOS = ["difficulty", "gamemode", "player-idle-timeout"];

class EditorAjustes {
  // `cuales`: que claves de AJUSTES_INFO lleva. `pag` es la pagina donde se ve el avance (pag.estado y pag.salida)
  constructor(pag, cuales) {
    this.pag = pag; this.info = AJUSTES_INFO.filter(([k]) => cuales(k)); this.cambios = {};
    this.imagen = el("img", { alt: "", width: 64, height: 64 });
    this.rejilla = el("div", { class: "ajustes-rejilla" }, leyendo("Cargando..."));
    this.guardarBtn = boton("Guardar cambios", "guardar", "gris", () => this.guardar());
    this.caja = el("div", { class: "columna" }, this.rejilla, pie(this.guardarBtn));
  }
  async cargar() {
    let d;
    try { d = await api("/api/mundos"); } catch (e) { return void (Object.keys(this.cambios).length || vaciar(this.rejilla, noCargo("No se pudieron leer los ajustes", e.message, () => this.cargar()))); }
    if (!Object.keys(this.cambios).length) this.pintar(d.ajustes || {});          // si hay algo escrito sin guardar, se queda
    return d.ajustes || {};
  }
  marcar() { this.guardarBtn.classList.toggle("gris", !Object.keys(this.cambios).length); }
  poner(k, v, antes) { if (v === null || v === antes) delete this.cambios[k]; else this.cambios[k] = v; this.marcar(); }
  pintar(aj) {
    this.cambios = {}; this.guardado = aj;
    const filas = this.info.filter(([k]) => k in aj).map(([k, t, tipo, unidad]) => {
      if (tipo === "texto") return editorMensaje(t, aj[k], this.imagen, v => this.poner(k, v));
      let ctl, valor = () => ctl.value;
      if (tipo === SI_NO) { ctl = interruptor(aj[k] === "true", { "aria-label": t }); valor = () => ctl.checked ? "true" : "false"; }
      else if (typeof tipo[0] === "number") ctl = el("input", { type: "number", min: tipo[0], max: tipo[1], value: aj[k], class: "corto", "aria-label": t, "data-ajuste": k });
      else ctl = el("select", { "aria-label": t }, tipo.map(([v, n]) => el("option", { value: v, selected: v === aj[k] }, n)));
      ctl.addEventListener(ctl.tagName === "SELECT" || ctl.type === "checkbox" ? "change" : "input", () => this.poner(k, valor(), this.guardado[k] ?? ""));
      const fila = control(t, unidad ? [ctl, el("span", { class: "ctl-unidad" }, unidad)] : ctl);
      fila.dataset.clave = k;
      return fila;
    });
    this.marcar();
    const raras = filas.filter(f => AJUSTES_EXPERTOS.includes(f.dataset.clave)), pocoUso = raras.length < filas.length ? raras : [];          // si todas lo son, ya estan en "Más opciones"
    vaciar(this.rejilla, filas.length ? filas.filter(f => !pocoUso.includes(f)) : el("p", { class: "muted" }, "No se encontraron ajustes."),
      pocoUso.length ? masOpciones(el("div", { class: "ajustes-rejilla" }, pocoUso)) : null);
  }
  async guardar() {
    const c = this.cambios;
    if (!Object.keys(c).length) return aviso("No cambiaste ningún ajuste. Cambia alguno y guarda.", "mal");
    for (const [k, t, tipo] of this.info) if (k in c && Array.isArray(tipo) && typeof tipo[0] === "number") {
      const v = Number(c[k]); if (!Number.isInteger(v) || v < tipo[0] || v > tipo[1]) return errorCampo(this.rejilla.querySelector(`[data-ajuste="${k}"]`), `"${t}" debe estar entre ${tipo[0]} y ${tipo[1]}.`);
    }
    const parte = si => Object.fromEntries(Object.entries(c).filter(([k]) => AJUSTES_VIVOS.includes(k) === si)), vivo = parte(true), resto = parte(false);
    if (Object.keys(vivo).length) {
      const r = await hacer({ tipo: "ajustes_vivo", cambios: vivo }, "Cambiado al instante, sin reiniciar.");
      if (r && r.mensaje) this.pag.salida.textContent = r.mensaje;
      if (!r.ok) return;
      this.guardado = { ...this.guardado, ...vivo };          // si el resto se cancela, lo de ahora se compara con esto
      for (const k of Object.keys(vivo)) delete c[k];
    }
    if (Object.keys(resto).length && !await cambiarAjustes(this.pag, "Guardar ajustes", resto)) return;
    this.cambios = {};
    await this.cargar();
  }
}

function cambiarAjustes(pag, titulo, cambios) {
  const lista = AJUSTES_INFO.filter(([k]) => k in cambios).map(([k, t, tipo]) => `${tr(t)}: ${tr(Array.isArray(tipo) && typeof tipo[0] !== "number" ? (tipo.find(o => o[0] === cambios[k]) || [0, cambios[k]])[1] : sino(Mensaje.sinColores(cambios[k])))}`);
  return cambioConReinicio(pag, titulo, `Se cambiará: ${lista.join(" · ")}.`, "Guardando ajustes y reiniciando...", { tipo: "ajustes_servidor", cambios });
}
