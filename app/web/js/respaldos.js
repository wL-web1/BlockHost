/* Respaldos */
"use strict";

const OTRA = "otra";          // en el selector de carpeta: escribirla a mano

definir("deshacer", {
  cada: null,
  crear(r) {
    this.salida = nuevaSalida();
    this.resp = el("div");
    this.avisos = el("div", { class: "columna" });
    this.estado = el("div");
    this.opciones = el("div", { class: "solo-dueno" });
    const ay = ayuda("BlockHost comprueba cada respaldo al hacerlo y nunca borra el último bueno. También hace uno antes de crear otro servidor. Restaurar devuelve el mundo a ese día; el de ahora se guarda aparte.");
    vaciar(r, barraPag(el("p", { class: "muted" }, "Para volver atrás si algo sale mal."), el("span", { class: "espacio" }),
        ay.boton, boton("Crear respaldo ahora", "mas", "no-mirar", () => this.respaldoAhora())),
      ay.texto, this.estado, this.avisos, this.opciones, this.resp, resultado(this.salida));
  },
  pintarAvisos(rs) {
    const { ultimo, copia } = rs;
    vaciar(this.avisos, ultimo && !ultimo.bien ? alerta("AVISO", "El último respaldo falló", ultimo.error) : null,
      copia && !copia.bien ? alerta("AVISO", "La segunda copia falló", copia.error) : null);
  },
  pintarOpciones(rs) {
    if (!rs.diario) return vaciar(this.opciones);
    if (this.opciones.contains(document.activeElement)) return;
    const o = { ...rs.diario, ...rs.opciones };
    this.conservar = o.conservar || 7;
    const sw = interruptor(o.respaldo_diario, { "aria-label": "Respaldo diario" });
    const hora = el("input", { type: "time", value: o.hora_respaldo || "04:00", "aria-label": "Hora del respaldo diario" });
    const cuantos = el("input", { type: "number", min: 1, max: 60, step: 1, value: this.conservar, "aria-label": "Cuántos respaldos guardar" });
    const carpeta = this.selectorCarpeta(o);
    const mostrar = () => { sw.checked = !!o.respaldo_diario; hora.value = o.hora_respaldo; cuantos.value = this.conservar = o.conservar || 7; carpeta.value = o.carpeta || ""; };
    const activar = si => { for (const c of [sw, hora, cuantos, carpeta]) c.disabled = !si; if (si) hora.disabled = !o.respaldo_diario; };
    const guardar = async cambios => {
      activar(false);
      // una PC con un BlockHost anterior solo conoce las opciones de Windows
      const r = await hacer({ tipo: rs.opciones ? "opciones_respaldos" : "opciones_windows", cambios }, "Guardado.");
      if (r.ok) Object.assign(o, cambios);
      mostrar(); activar(true);
      return r.ok;
    };
    activar(true);
    sw.addEventListener("change", () => guardar(sw.checked ? { respaldo_diario: true, hora_respaldo: hora.value || "04:00" } : { respaldo_diario: false }));
    hora.addEventListener("change", () => { if (/^\d{2}:\d{2}$/.test(hora.value)) guardar({ respaldo_diario: true, hora_respaldo: hora.value }); });
    cuantos.addEventListener("change", () => guardar({ conservar: Number(cuantos.value) }));
    carpeta.addEventListener("change", async () => {
      const ruta = carpeta.value === OTRA ? await this.pedirCarpeta(o.carpeta) : carpeta.value;
      if (ruta === null || ruta === undefined || ruta === false) return mostrar();
      if (await guardar({ carpeta: ruta })) { carpeta.blur(); this.cargar(); }
    });
    vaciar(this.opciones, el("div", { class: "ajustes-rejilla fila-diario" }, control("Respaldo diario", sw), control("Hora", hora),
        ...(rs.opciones ? [control("Cuántos guardar", cuantos), control("Segunda copia", carpeta)] : [])),
      el("p", { class: "muted peq" }, "Si la PC está apagada a esa hora, se hace en cuanto se prenda."),
      rs.opciones ? el("p", { class: "muted peq" }, "La segunda copia va a una USB, otro disco o una carpeta de la nube de la PC del servidor. Así no pierdes todo si se daña el disco.") : null);
  },
  selectorCarpeta(o) {
    const lugares = o.lugares || [], de = { usb: n => `USB ${n}`, disco: n => `Disco ${n}`, nube: n => n };
    const opciones = [["", "Ninguna"], ...lugares.map(l => [l.ruta, de[l.tipo](l.nombre)])];
    if (o.carpeta && !lugares.some(l => l.ruta === o.carpeta)) opciones.push([o.carpeta, o.carpeta]);
    return el("select", { "aria-label": "Carpeta de la segunda copia" }, [...opciones, [OTRA, "Otra carpeta..."]].map(([v, t]) =>
      el("option", { value: v, selected: v === (o.carpeta || "") }, t)));
  },
  pedirCarpeta(actual) {
    const inp = el("input", { type: "text", value: actual || "", maxlength: 400, "aria-label": "Carpeta de la segunda copia" });
    return modal("Segunda copia", el("div", {}, el("p", {}, "Escribe la carpeta completa. Tiene que existir en la PC del servidor."), el("div", { class: "campo separado" }, inp)),
      [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Guardar", valor: () => inp.value.trim() || false }]);
  },
  async cargar() {
    const rs = await api("/api/respaldos");
    guardarInfoRespaldos(rs);
    this.pintarAvisos(rs); this.pintarOpciones(rs);
    this.cantidad = rs.respaldos.length;
    const hace = t => { const d = (Date.now() / 1000 - t) / 86400; return d < 1 ? "hoy" : d < 2 ? "ayer" : `hace ${Math.floor(d)} días`; };
    vaciar(this.resp, rs.respaldos.length ? el("div", { class: "lista-filas" }, rs.respaldos.map((b, i) => { const f = new Date(b.fecha * 1000);
      return el("div", { class: "fila-item" },
        orbe("guardar", i === 0 ? "" : "gris"),
        el("div", { class: "fila-item-txt" },
          el("b", {}, f.toLocaleDateString(IDIOMAS.local, { weekday: "long", day: "numeric", month: "long" })),
          el("span", { class: "muted peq" }, `${f.toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" })} · ${hace(b.fecha)}`)),
        b.bien === false ? el("span", { class: "pill critico" }, "Dañado") : i === 0 ? el("span", { class: "pill ok" }, "El más nuevo") : null,
        el("span", { class: "fila-item-tam muted num" }, b.mb + " MB"),
        el("div", { class: "grupo-btn" },
          boton("Restaurar", "historial", "mini gris solo-dueno", () => this.restaurar(b)),
          botonIco("descarga", "mini gris no-mirar", "Copiar a esta PC", () => this.copiar(b)),
          botonIco("basura", "mini rojo solo-dueno", "Borrar respaldo", () => this.borrar(b)))); }))
      : el("section", { class: "tarjeta" }, vacioBonito("cofre", "No hay respaldos todavía", "Cada día se hace uno automático. También puedes crear uno ahora.",
        boton("Crear respaldo ahora", "mas", "mini no-mirar", () => this.respaldoAhora()))));
  },
  // uno a la vez: con otro en marcha el programa diria que no
  async trabajar(titulo, nota, datos, exito) {
    if (this.ocupado) { aviso("Ya hay un trabajo en marcha. Espera a que termine.", "mal"); return null; }
    this.ocupado = true;
    try { return await conAvance(this.estado, titulo, nota, hacer(datos, exito)); } finally { this.ocupado = false; }
  },
  async respaldoAhora() {
    const r = await this.trabajar("Creando el respaldo...", "El servidor sigue prendido.", { tipo: "respaldo_ahora" }, "Respaldo creado.");
    if (!r) return;
    this.salida.textContent = r.mensaje || ""; this.cargar();
  },
  async borrar(b) {
    if (this.cantidad <= 1 && b.bien !== false) return aviso("Es el último respaldo bueno que te queda. Crea otro antes de borrarlo.", "mal");
    const fecha = new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local);
    if (!await confirmar("Borrar respaldo", `¿Borrar para siempre el respaldo del ${fecha} (${b.mb} MB)?`, true)) return;
    await hacer({ tipo: "borrar_respaldo", archivo: b.archivo }, "Respaldo borrado."); this.cargar();
  },
  async copiar(b) {
    const r = await this.trabajar(`Copiando ${b.mb} MB a esta PC...`, null, { tipo: "copiar_respaldo", archivo: b.archivo });
    if (r && r.ok) this.salida.textContent = r.mensaje;
  },
  async restaurar(b) {
    const inp = el("input", { type: "text", placeholder: "RESTAURAR" });
    const fecha = new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local);
    const ok = await modal([orbe("alerta", "rojo"), "Restaurar el mundo"], el("div", {},
      el("p", {}, `El mundo volverá a como estaba el ${fecha}, sin lo que se construyó después.`),
      el("p", {}, "El servidor se apagará unos minutos. El mundo de ahora no se borra: se guarda aparte."),
      el("div", { class: "campo separado" }, el("label", {}, "Escribe RESTAURAR para confirmar"), inp)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Restaurar", clase: "rojo", valor: true,
        revisar: () => inp.value === "RESTAURAR" ? null : [inp, "Escribe RESTAURAR para confirmar"] }]);
    if (!ok) return;
    const r = await this.trabajar("Restaurando el mundo...", "No cierres el programa.", { tipo: "restaurar", archivo: b.archivo }, "Mundo restaurado.");
    if (r) this.salida.textContent = r.mensaje || "";
  }
});
