/* Respaldos */
"use strict";

definir("deshacer", {
  cada: null,
  crear(r) {
    this.salida = nuevaSalida();
    this.resp = el("div");
    this.diario = el("div");
    const ay = ayuda("Se hace uno solo cada dia y se guardan los ultimos 7. Antes de crear otro servidor (otra version o tipo) se hace uno siempre. Restaurar devuelve el mundo a ese momento (el mundo actual se guarda aparte por si acaso).");
    vaciar(r, barraPag(el("p", { class: "muted" }, "Copias del mundo para volver atras si algo sale mal."), el("span", { class: "espacio" }),
        ay.boton, boton("Crear respaldo ahora", "mas", "", () => this.respaldoAhora())),
      ay.texto, this.diario, this.resp, resultado(this.salida));
  },
  pintarDiario(o) {          // solo en Windows: el respaldo diario lo hace el vigilante de BlockHost
    if (!o) return vaciar(this.diario);
    if (this.diario.contains(document.activeElement)) return;
    const sw = interruptor(o.respaldo_diario, { "aria-label": "Respaldo diario" });
    const hora = el("input", { type: "time", value: o.hora_respaldo || "04:00", "aria-label": "Hora del respaldo diario", disabled: !o.respaldo_diario });
    const guardar = async cambios => {
      sw.disabled = hora.disabled = true;
      const r = await hacer({ tipo: "opciones_windows", cambios }, "Guardado.");
      if (!r.ok) sw.checked = !!o.respaldo_diario;
      sw.disabled = false; hora.disabled = !sw.checked;
    };
    sw.addEventListener("change", () => guardar({ respaldo_diario: sw.checked }));
    hora.addEventListener("change", () => { if (/^\d{2}:\d{2}$/.test(hora.value)) guardar({ hora_respaldo: hora.value }); });
    vaciar(this.diario, el("div", { class: "ajustes-rejilla fila-diario" }, control("Respaldo diario", sw), control("Hora", hora)),
      el("p", { class: "muted peq" }, "Si la computadora esta apagada a esa hora, se hace en cuanto se prenda."));
  },
  async cargar() {
    const rs = await api("/api/respaldos");
    guardarInfoRespaldos(rs);
    this.pintarDiario(rs.diario);
    this.cantidad = rs.respaldos.length;
    const hace = t => { const d = (Date.now() / 1000 - t) / 86400; return d < 1 ? "hoy" : d < 2 ? "ayer" : `hace ${Math.floor(d)} dias`; };
    vaciar(this.resp, rs.respaldos.length ? el("div", { class: "lista-filas" }, rs.respaldos.map((b, i) => { const f = new Date(b.fecha * 1000);
      return el("div", { class: "fila-item" },
        orbe("guardar", i === 0 ? "" : "gris"),
        el("div", { class: "fila-item-txt" },
          el("b", {}, f.toLocaleDateString(IDIOMAS.local, { weekday: "long", day: "numeric", month: "long" })),
          el("span", { class: "muted peq" }, `${f.toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" })} · ${hace(b.fecha)}`)),
        i === 0 ? el("span", { class: "pill ok" }, "El mas nuevo") : null,
        el("span", { class: "fila-item-tam muted num" }, b.mb + " MB"),
        el("div", { class: "grupo-btn" },
          boton("Restaurar", "historial", "mini gris", () => this.restaurar(b)),
          botonIco("descarga", "mini gris", "Copiar a esta PC", () => this.copiar(b)),
          botonIco("basura", "mini rojo", "Borrar respaldo", () => this.borrar(b)))); }))
      : el("section", { class: "tarjeta" }, vacioBonito("guardar", "No hay respaldos todavia", "Se crea uno solo cada dia, o puedes crear uno ahora.",
        boton("Crear respaldo ahora", "mas", "mini", () => this.respaldoAhora()))));
  },
  async respaldoAhora() {
    if (!await confirmar("Crear respaldo", "Se guarda una copia del mundo ahora mismo (tarda 1 o 2 minutos, el servidor sigue funcionando). Si ya hay 7, se borra el mas viejo.")) return;
    aviso("Creando respaldo... puede tardar 1 o 2 minutos.");
    const r = await hacer({ tipo: "respaldo_ahora" }, "Respaldo creado.");
    this.salida.textContent = r.mensaje || ""; this.cargar();
  },
  async borrar(b) {
    const fecha = new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local);
    const extra = this.cantidad <= 1 ? " ¡Es el UNICO respaldo que tienes! Si lo borras no podras recuperar el mundo si algo pasa." : "";
    if (!await confirmar("Borrar respaldo", `¿Borrar para siempre el respaldo del ${fecha} (${b.mb} MB)?${extra}`, true)) return;
    await hacer({ tipo: "borrar_respaldo", archivo: b.archivo }, "Respaldo borrado."); this.cargar();
  },
  async copiar(b) {
    aviso(`Copiando ${b.mb} MB a esta computadora... puede tardar unos minutos.`);
    const r = await hacer({ tipo: "copiar_respaldo", archivo: b.archivo });
    if (r.ok) this.salida.textContent = r.mensaje;
  },
  async restaurar(b) {
    const inp = el("input", { type: "text", placeholder: "RESTAURAR" });
    const fecha = new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local);
    const ok = await modal([orbe("alerta", "rojo"), "Restaurar el mundo"], el("div", {},
      el("p", {}, `El mundo volvera a como estaba el ${fecha}. Todo lo construido despues se perdera del mundo activo.`),
      el("p", {}, "El servidor se apagara unos minutos. El mundo actual NO se borra: se guarda como copia aparte."),
      el("div", { class: "campo separado" }, el("label", {}, "Escribe RESTAURAR para confirmar"), inp)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Restaurar", clase: "rojo", valor: () => inp.value === "RESTAURAR" }]);
    if (!ok) return;
    aviso("Restaurando el mundo... no cierres el programa.");
    const r = await hacer({ tipo: "restaurar", archivo: b.archivo }, "Mundo restaurado.");
    this.salida.textContent = r.mensaje || "";
  }
});
