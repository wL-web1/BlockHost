/* Mundo: los mundos guardados (mundos.js) y los datapacks (datapacks.js). Las reglas del juego, aqui abajo, van en Ajustes > Juego y mundo */
"use strict";

definir("mundo", paginaPestanas([["mundos", "Mundos"], ["datapacks", "Datapacks"]], "Qué ver del mundo"));

const EN_SERVIDOR = ["motd", ...DISTANCIAS];      // esas van en otros grupos de Ajustes
definir("reglas", {
  cada: null,
  crear(r) {
    this.estado = el("div"); this.salida = nuevaSalida(); this.plantillas = el("div");
    this.editor = new EditorAjustes(this, k => !EN_SERVIDOR.includes(k));
    this.reglas = el("div", { class: "ajustes-rejilla" }, el("p", { class: "muted" }, "Cargando..."));
    const ay = ayuda("Dificultad, modo de juego y expulsar inactivos cambian al instante. Lo demás reinicia el servidor (1 a 3 minutos). Si hay gente jugando, te pregunta cuándo.");
    vaciar(r, this.estado,
      el("section", { class: "tarjeta pide-ajustes" }, h3(0, 0, "Plantillas"), this.plantillas),
      el("section", { class: "tarjeta pide-ajustes" }, h3(0, 0, "Cómo se juega", el("span", { class: "acciones" }, ay.boton)), ay.texto, this.editor.caja),
      el("section", { class: "tarjeta" }, h3(0, 0, "Reglas del mundo activo", el("span", { class: "muted peq" }, "Se aplican al instante"),
          el("span", { class: "acciones" }, botonIco("reiniciar", "mini gris", "Volver a leer las reglas", () => this.cargarReglas()))),
        this.reglas),
      resultado(this.salida));
  },
  async cargar() {
    const [aj] = await Promise.all([this.editor.cargar(), this.cargarReglas()]);
    if (!aj) return void vaciar(this.plantillas);
    vaciar(this.plantillas, cajaPlantillas(aj, (nombre, cambios) => cambiarAjustes(this, `Plantilla: ${nombre}`, cambios)));
    this.sinRepetir();
  },
  async cargarReglas() {
    vaciar(this.reglas, el("p", { class: "muted" }, "Cargando..."));
    let r; try { r = await api("/api/reglas", {}); } catch (e) { return vaciar(this.reglas, noCargo("No se pudieron leer las reglas", e.message, () => this.cargarReglas())); }
    const filas = Object.entries(REGLAS_INFO).filter(([k]) => r.reglas[k]).map(([k, t]) => {
      const g = r.reglas[k];
      if (g.tipo === "bool") {
        const chk = interruptor(g.valor === "true", { disabled: !puedo("ajustes") });
        chk.addEventListener("change", async () => {
          const res = await hacer({ tipo: "regla", nombre: g.nombre, valor: chk.checked ? "true" : "false" }, `${tr(t)}: ${tr(chk.checked ? "Sí" : "No")}`);
          if (!res.ok) chk.checked = !chk.checked;
        });
        return control(t, chk);
      }
      const inp = el("input", { type: "number", min: 0, max: 100, value: g.valor, class: "corto", "aria-label": t, disabled: !puedo("ajustes") });
      return control(t, [inp, botonIco("check", "mini gris pide-ajustes", "Aplicar", () => hacer({ tipo: "regla", nombre: g.nombre, valor: String(Math.max(0, Math.min(100, parseInt(inp.value) || 0))) }, "Regla cambiada."))], "div");
    });
    this.leidas = r.reglas; this.sinRepetir();
    filas.forEach(f => { f.dataset.regla = ""; });
    vaciar(this.reglas, filas.length ? filas : el("p", { class: "muted" }, "No se pudieron leer las reglas. Revisa que el servidor esté prendido."));
  },
  // en las versiones nuevas "PVP" es una regla del mundo: no se muestra dos veces
  sinRepetir() { for (const f of this.editor.rejilla.querySelectorAll("[data-clave]")) f.classList.toggle("oculto", !!(this.leidas || {})[f.dataset.clave]); }
});
