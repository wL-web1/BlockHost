/* Respaldos: los que hay (Respaldos), donde se copian (Lugares) y cuando se hacen solos (Horario) */
"use strict";

// para encontrar un boton sin depender de su texto ni de su idioma
const conQue = (e, que) => { e.dataset.que = que; return e; };

const NOMBRES_LUGAR = { usb: n => `USB ${n}`, disco: n => `Disco ${n}`, red: n => `Disco de red ${n}` };
const Respaldos = {
  ICONO: { usb: "usb", nube: "nube", red: "red", disco: "disco", carpeta: "carpeta", remoto: "servidor" },
  nombre: l => (NOMBRES_LUGAR[l.tipo] || (n => n))(l.nombre),
  fecha: t => new Date(t * 1000).toLocaleString(IDIOMAS.local, { dateStyle: "medium", timeStyle: "short" }),
  hace(t) { const d = (Date.now() / 1000 - t) / 86400; return d < 1 ? "hoy" : d < 2 ? "ayer" : `hace ${Math.floor(d)} días`; },
  async leer() { const rs = await api("/api/respaldos"); guardarInfoRespaldos(rs); return rs; },
  // cada respaldo una vez, con los lugares donde esta: `aqui` si esta en la PC del servidor
  todos(rs) {
    const por = new Map(rs.respaldos.map(b => [b.archivo, { ...b, aqui: true, lugares: [] }]));
    for (const l of rs.lugares || []) for (const c of l.copias) {
      if (!por.has(c.archivo)) por.set(c.archivo, { ...c, bien: null, aqui: false, lugares: [] });
      por.get(c.archivo).lugares.push(l);
    }
    return [...por.values()].sort((a, b) => b.archivo.localeCompare(a.archivo));
  },
  // uno a la vez: con otro en marcha el programa diria que no
  async trabajar(pag, titulo, nota, datos, exito) {
    if (this.ocupado) { aviso("Ya hay un trabajo en marcha. Espera a que termine.", "mal"); return null; }
    this.ocupado = true;
    try {
      const r = await conAvance(pag.estado, titulo, nota, hacer(datos, exito));
      if (r && r.ok === false) Sonidos.tocar("fallo");
      return r;
    } finally { this.ocupado = false; }
  },
  sinLugares: () => alerta("INFO", "Actualiza BlockDeck en la PC del servidor", "La que tiene no sabe copiar en varios lugares.")
};

definir("deshacer", paginaPestanas([["copias", "Respaldos"], ["lugares", "Lugares"], ["diario", "Horario"]], "Qué ver de los respaldos"));

definir("copias", {
  cada: null,
  crear(r) {
    this.salida = nuevaSalida(); this.resp = el("div"); this.avisos = el("div", { class: "columna" }); this.estado = el("div");
    const ay = ayuda("BlockDeck comprueba cada respaldo al hacerlo y nunca borra el último bueno. También hace uno antes de crear otro servidor. Restaurar devuelve el mundo a ese día; el de ahora se guarda aparte.");
    vaciar(r, barraPag(el("p", { class: "muted" }, "Para volver atrás si algo sale mal."), el("span", { class: "espacio" }),
        ay.boton, boton("Crear respaldo ahora", "mas", "pide-respaldos", () => this.respaldoAhora())),
      ay.texto, this.estado, this.avisos, this.resp, resultado(this.salida));
  },
  pintarAvisos(rs) {
    const ver = () => boton("Ver lugares", "disco", "mini", () => irA("deshacer/lugares"));
    vaciar(this.avisos, rs.ultimo && !rs.ultimo.bien ? alerta("AVISO", "El último respaldo falló", rs.ultimo.error) : null,
      (rs.avisos || []).map(a => alerta(a.nivel, a.titulo, a.texto, ver())),
      rs.lugares && !rs.lugares.length && rs.respaldos.length ? alerta("INFO", "Tus respaldos están solo en la PC del servidor", "Agrega una USB, otro disco o tu nube. Así no pierdes todo si se daña.", ver()) : null);
  },
  async cargar() {
    const rs = await Respaldos.leer(), todos = Respaldos.todos(rs);
    this.pintarAvisos(rs);
    this.buenos = rs.respaldos.filter(b => b.bien !== false).length; this.varios = !!rs.lugares; this.fijados = new Set(rs.fijados || []);
    vaciar(this.resp, todos.length ? el("div", { class: "lista-filas" }, todos.map((b, i) => this.fila(b, i === 0)))
      : el("section", { class: "tarjeta" }, vacioBonito("cofre", "No hay respaldos todavía", "Cada día se hace uno automático. También puedes crear uno ahora.",
        boton("Crear respaldo ahora", "mas", "mini pide-respaldos", () => this.respaldoAhora()))));
  },
  fila(b, nuevo) {
    const f = new Date(b.fecha * 1000), fijo = this.fijados.has(b.archivo);
    const donde = [b.aqui ? tr("En la PC del servidor") : null, ...b.lugares.map(l => tr(Respaldos.nombre(l)))].filter(Boolean).join(" · ");
    return el("div", { class: "fila-item" },
      orbe("guardar", nuevo ? "" : "gris"),
      el("div", { class: "fila-item-txt" },
        el("b", {}, f.toLocaleDateString(IDIOMAS.local, { weekday: "long", day: "numeric", month: "long" })),
        el("span", { class: "muted peq" }, `${f.toLocaleTimeString(IDIOMAS.local, { hour: "2-digit", minute: "2-digit" })} · ${Respaldos.hace(b.fecha)}`),
        this.varios ? el("span", { class: "muted peq", "data-no-tr": "" }, donde) : null),
      b.bien === false ? el("span", { class: "pill critico" }, "Dañado") : nuevo ? el("span", { class: "pill ok" }, "El más nuevo") : null,
      fijo ? el("span", { class: "pill" }, "No se borra") : null,
      el("span", { class: "fila-item-tam muted num" }, b.mb + " MB"),
      el("div", { class: "grupo-btn" },
        boton("Restaurar", "historial", "mini gris solo-dueno", () => this.restaurar(b)),
        this.varios || b.aqui ? botonOpciones(f.toLocaleDateString(IDIOMAS.local, { weekday: "long", day: "numeric", month: "long" }), [
          this.varios ? ["candado", fijo ? "Dejar que se borre solo" : "Guardar para siempre", fijo ? "Se borra cuando le toque" : "BlockDeck no lo borra solo", "", () => this.fijar(b, !fijo)] : null,
          b.aqui ? ["descarga", "Copiar a esta PC", "Una copia más, por si acaso", "", () => this.copiar(b)] : null,
          b.aqui ? ["basura", "Borrar respaldo", "Te pregunta antes", "peligro", () => this.borrar(b)] : null], "solo-dueno") : null));
  },
  async respaldoAhora() {
    const r = await Respaldos.trabajar(this, "Creando el respaldo...", "El servidor sigue prendido.", { tipo: "respaldo_ahora" }, "Respaldo creado.");
    if (!r) return;
    this.salida.textContent = r.mensaje || ""; this.cargar();
  },
  async fijar(b, si) {
    await hacer({ tipo: "lugares_respaldos", op: "fijar", archivo: b.archivo, si }, si ? "Ese respaldo ya no se borra solo." : "Ese respaldo se borra cuando le toque.");
    await this.cargar();
  },
  async borrar(b) {
    if (this.fijados.has(b.archivo)) return aviso("Ese respaldo está guardado para siempre. Quítale eso primero.", "mal");
    if (this.buenos <= 1 && b.bien !== false) return aviso("Es el último respaldo bueno que te queda. Crea otro antes de borrarlo.", "mal");
    if (!await confirmar("Borrar respaldo", `¿Borrar para siempre el respaldo del ${new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local)} (${b.mb} MB)?`, true)) return;
    await hacer({ tipo: "borrar_respaldo", archivo: b.archivo }, "Respaldo borrado."); this.cargar();
  },
  async copiar(b) {
    const r = await Respaldos.trabajar(this, `Copiando ${b.mb} MB a esta PC...`, null, { tipo: "copiar_respaldo", archivo: b.archivo });
    if (r && r.ok) this.salida.textContent = r.mensaje;
  },
  async restaurar(b) {
    const otro = b.lugares.find(l => l.conectado), desde = b.aqui && b.bien !== false ? null : otro;
    if (!b.aqui && !desde) return aviso("Conecta el lugar donde está ese respaldo y prueba otra vez.", "mal");
    const inp = el("input", { type: "text", placeholder: "RESTAURAR" });
    const ok = await modal([orbe("alerta", "rojo"), "Restaurar el mundo"], el("div", {},
      el("p", {}, `El mundo volverá a como estaba el ${new Date(b.fecha * 1000).toLocaleString(IDIOMAS.local)}, sin lo que se construyó después.`),
      el("p", {}, "El servidor se apagará unos minutos. El mundo de ahora no se borra: se guarda aparte."),
      desde ? el("p", {}, b.aqui ? "El de la PC del servidor está dañado. Se usará la copia de otro lugar: " : "Se traerá de: ", crudo(Respaldos.nombre(desde))) : null,
      el("div", { class: "campo separado" }, el("label", {}, "Escribe RESTAURAR para confirmar"), inp)),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Restaurar", clase: "rojo", valor: true,
        revisar: () => inp.value === "RESTAURAR" ? null : [inp, "Escribe RESTAURAR para confirmar"] }]);
    if (!ok) return;
    const r = await Respaldos.trabajar(this, "Restaurando el mundo...", "No cierres el programa.", { tipo: "restaurar", archivo: b.archivo, ...(desde ? { lugar: desde.id } : {}) }, "Mundo restaurado.");
    if (r) this.salida.textContent = r.mensaje || "";
    if (desde) this.cargar();
  }
});

definir("lugares", {
  cada: null,
  crear(r) {
    this.estado = el("div"); this.lista = el("div");
    const ay = ayuda("Cada respaldo se copia a todos estos lugares y se comprueba. Si uno falla, los demás siguen. A la nube va sin las contraseñas y llaves que BlockDeck reconoce.");
    vaciar(r, barraPag(el("p", { class: "muted" }, "Si se daña la PC, el mundo sigue en otro lado."), el("span", { class: "espacio" }),
        ay.boton, this.nuevo = boton("Agregar lugar", "mas", "solo-dueno", () => this.agregar())),
      ay.texto, this.estado, this.lista);
  },
  async cargar() {
    const rs = this.rs = await Respaldos.leer();
    this.nuevo.classList.toggle("oculto", !rs.lugares);
    if (!rs.lugares) return vaciar(this.lista, Respaldos.sinLugares());
    const aqui = { nombre: tr("En la PC del servidor"), guardar: rs.opciones.guardar };
    vaciar(this.lista, el("div", { class: "lista-filas" },
        el("div", { class: "fila-item" }, orbe("monitor"),
          el("div", { class: "fila-item-txt" }, el("b", {}, "En la PC del servidor"), el("span", { class: "muted peq" }, this.cuantos(aqui.guardar))),
          el("div", { class: "grupo-btn" }, boton("Cuántos guardar", null, "mini gris solo-dueno", () => this.elegirCuantos(aqui)))),
        rs.lugares.map(l => this.fila(l))),
      rs.lugares.length ? null : el("section", { class: "tarjeta separado" }, vacioBonito("cofre", "Todavía no hay otro lugar", "Puede ser una USB, otro disco, un disco de red o la carpeta de tu nube.",
        boton("Agregar lugar", "mas", "mini solo-dueno", () => this.agregar()))));
  },
  cuantos: g => g.semanas || g.meses ? `Guarda los ${g.ultimos} últimos, ${g.semanas} de semanas y ${g.meses} de meses` : `Guarda los ${g.ultimos} últimos`,
  fila(l) {
    const e = l.estado, mal = e && !e.bien;
    return el("div", { class: "fila-item", "data-lugar": l.id },
      orbe(Respaldos.ICONO[l.tipo], l.conectado && !mal ? "" : "gris"),
      el("div", { class: "fila-item-txt" }, el("b", { class: l.tipo === "remoto" ? "tal-cual" : "" }, crudo(tr(Respaldos.nombre(l)))),
        el("span", { class: "muted peq" }, this.cuantos(l.guardar)),
        l.candado ? el("span", { class: "muted peq" }, "Con contraseña") : null,
        mal ? el("span", { class: "peq" }, e.error) : el("span", { class: "muted peq" }, e && e.copiado ? `Última copia: ${Respaldos.fecha(e.copiado)}` : "Se copia en el próximo respaldo")),
      el("span", { class: "pill " + (!l.conectado || mal ? "aviso" : "ok") }, !l.conectado ? "Sin conectar" : mal ? "Falló" : "Bien"),
      l.conectado && typeof l.libre_gb === "number" ? el("span", { class: "fila-item-tam muted num" }, `${num(l.libre_gb, 0)} GB libres`) : null,
      el("div", { class: "grupo-btn solo-dueno" },
        boton("Copiar ahora", null, "mini gris", () => this.copiar(l)),
        boton("Cuántos guardar", null, "mini gris", () => this.elegirCuantos(l)),
        ["nube", "remoto"].includes(l.tipo) && !l.candado ? conQue(botonIco("candado", "mini gris", "Ponerle contraseña", () => this.candado(l)), "candado") : null,
        botonIco("basura", "mini rojo", "Quitar lugar", () => this.quitar(l))));
  },
  async pedir(datos, exito) { const r = await hacer({ tipo: "lugares_respaldos", ...datos }, exito); if (r.ok) await this.cargar(); return r.ok; },
  async copiar(l) {
    const r = await Respaldos.trabajar(this, "Copiando el último respaldo...", null, { tipo: "lugares_respaldos", op: "copiar", id: l.id }, "Copiado y comprobado.");
    if (r) this.cargar();
  },
  async quitar(l) {
    if (await confirmar("Quitar lugar", "Ya no se copiará ahí. Los respaldos que tiene no se borran.", true)) await this.pedir({ op: "quitar", id: l.id }, "Lugar quitado.");
  },
  async agregar() {
    const puestas = new Set(this.rs.lugares.map(l => l.ruta)), hay = this.rs.opciones.lugares.filter(l => !puestas.has(l.ruta));
    const elige = v => () => $("#modal").cerrar(v);
    const v = await modal("Agregar lugar", el("div", { class: "columna" },
        hay.length ? el("p", {}, "Esto encontré en la PC del servidor:") : el("p", {}, "No encontré una USB, otro disco ni una nube. Conéctalo y abre esto otra vez, o escribe la carpeta."),
        hay.map(l => botonGrande(Respaldos.ICONO[l.tipo], crudo(tr(Respaldos.nombre(l))), crudo(l.ruta), "", elige(l.ruta))),
        botonGrande("carpeta", "Otra carpeta o disco de red", "Escribes dónde está", "", elige("otra")),
        conQue(botonGrande("servidor", "Nextcloud, SFTP o S3", "Un servidor tuyo o uno que rentas", "", elige("remoto")), "remoto"),
        el("p", { class: "muted peq" }, "¿Usas Google Drive, OneDrive o Dropbox? Instala su programa en la PC del servidor y su carpeta sale aquí sola.")),
      [{ texto: "Cancelar", clase: "gris", valor: null }]);
    if (v === "remoto") return this.agregarRemoto();
    const ruta = v === "otra" ? await pedir("Otra carpeta o disco de red", "Carpeta completa", "", "Tiene que existir en la PC del servidor.", "Agregar", t => t ? "" : "Escribe la carpeta") : v;
    if (ruta) await this.pedir({ op: "poner", lugar: { ruta } }, "Lugar agregado.");
  },
  // si no se pudo entrar, la ventana vuelve con lo escrito
  async agregarRemoto() {
    const CLASES = [["webdav", "Nextcloud o WebDAV", "https://nube.ejemplo.com/remote.php/dav/files/ana", null], ["sftp", "Servidor con SFTP", "sftp://casa.ejemplo.com:22", "Carpeta"], ["s3", "S3 o parecido", "https://s3.ejemplo.com", "Bucket"]];
    const clase = el("select", { "aria-label": "Qué tipo de lugar es" }, CLASES.map(([v, t]) => el("option", { value: v }, t)));
    const campo = (texto, tipo = "text") => { const i = el("input", { type: tipo, maxlength: 300, autocomplete: "off", spellcheck: "false" }), t = el("label", {}, texto); return { i, t, caja: el("div", { class: "campo" }, t, i) }; };
    const dir = campo("Dirección"), usuario = campo("Usuario"), clave = campo("Contraseña", "password"), carpeta = campo("Carpeta");
    const pintar = () => { const c = CLASES.find(x => x[0] === clase.value); dir.i.placeholder = c[2]; carpeta.caja.classList.toggle("oculto", !c[3]); carpeta.t.textContent = tr(c[3] || "Carpeta"); };
    clase.addEventListener("change", pintar); pintar();
    const mal = () => { const f = [dir, usuario, clave, ...(clase.value === "s3" ? [carpeta] : [])].find(x => !x.i.value.trim()); return f ? [f.i, "Escribe esto"] : null; };
    for (;;) {
      const si = await modal("Nextcloud, SFTP o S3", el("div", { class: "columna" }, control("Tipo", clase), dir.caja, usuario.caja, clave.caja, carpeta.caja,
          el("p", { class: "muted peq" }, "Se prueba antes de agregarlo. La contraseña se queda en la PC del servidor.")),
        [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Probar y agregar", valor: true, revisar: mal }]);
      if (!si) return;
      const lugar = { clase: clase.value, direccion: dir.i.value, usuario: usuario.i.value, clave: clave.i.value, carpeta: carpeta.i.value };
      const r = await Respaldos.trabajar(this, "Probando ese lugar...", "La primera vez tarda un poco más.", { tipo: "lugares_respaldos", op: "poner", lugar }, "Lugar agregado.");
      if (!r) return;
      if (r.ok) return this.cargar();
    }
  },
  async candado(l) {
    const a = el("input", { type: "password", autocomplete: "new-password", maxlength: 200 }), b = el("input", { type: "password", autocomplete: "new-password", maxlength: 200 });
    const mal = () => a.value.length < 8 ? [a, "Usa 8 letras o más"] : a.value !== b.value ? [b, "No es igual a la de arriba"] : null;
    const clave = await modal("Ponerle contraseña", el("div", { class: "columna" },
        alerta("AVISO", "Apúntala en un lugar seguro", "Sin ella nadie puede abrir esos respaldos, ni tú."),
        el("p", { class: "muted" }, "Vale para lo que se copie desde ahora. Lo que ya hay ahí se queda como está."),
        el("div", { class: "campo" }, el("label", {}, "Contraseña"), a), el("div", { class: "campo" }, el("label", {}, "Otra vez"), b)),
      [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Ponerle contraseña", valor: () => a.value, revisar: mal }]);
    if (!clave) return;
    const r = await Respaldos.trabajar(this, "Poniendo la contraseña...", "La primera vez tarda un poco más.", { tipo: "lugares_respaldos", op: "candado", id: l.id, clave }, "Contraseña puesta.");
    if (r && r.ok) await this.cargar();
  },
  // `l`: un lugar, o la PC del servidor (sin id)
  async elegirCuantos(l) {
    const campo = (texto, k, min, max) => { const i = el("input", { type: "number", min, max, step: 1, value: l.guardar[k] }); i.clave = k; return [i, el("div", { class: "campo" }, el("label", {}, texto), i)]; };
    const cs = [campo("Los últimos", "ultimos", 1, 60), campo("Uno por semana, de cuántas semanas", "semanas", 0, 52), campo("Uno por mes, de cuántos meses", "meses", 0, 24)];
    const mal = () => { const m = cs.find(([i]) => !i.value || !i.checkValidity()); return m ? [m[0], `Escribe un número de ${m[0].min} a ${m[0].max}`] : null; };
    const g = await modal("Cuántos guardar", el("div", { class: "columna" }, el("p", {}, "Los demás se borran solos. Los que guardas para siempre no se tocan."), cs.map(c => c[1])),
      [{ texto: "Cancelar", clase: "gris", valor: null }, { texto: "Guardar", revisar: mal, valor: () => Object.fromEntries(cs.map(([i]) => [i.clave, Number(i.value)])) }]);
    if (!g) return;
    if (l.id) return void await this.pedir({ op: "poner", lugar: { id: l.id, guardar: g } }, "Guardado.");
    if ((await hacer({ tipo: "opciones_respaldos", cambios: { guardar: g } }, "Guardado.")).ok) await this.cargar();
  }
});

definir("diario", {
  cada: null,
  crear(r) {
    this.caja = el("div");
    vaciar(r, barraPag(el("p", { class: "muted" }, "Cada día se hace un respaldo solo.")), this.caja);
  },
  async cargar() {
    const rs = await Respaldos.leer();
    if (this.caja.contains(document.activeElement)) return;
    if (!rs.diario) return vaciar(this.caja, Respaldos.sinLugares());
    const o = { ...rs.diario };
    const sw = interruptor(o.respaldo_diario, { "aria-label": "Respaldo diario" });
    const hora = el("input", { type: "time", value: o.hora_respaldo || "04:00", "aria-label": "Hora del respaldo diario" });
    const mostrar = () => { sw.checked = !!o.respaldo_diario; hora.value = o.hora_respaldo; sw.disabled = false; hora.disabled = !o.respaldo_diario; };
    const guardar = async cambios => {
      sw.disabled = hora.disabled = true;
      // una PC con un BlockDeck anterior solo conoce las opciones de Windows
      const r = await hacer({ tipo: rs.opciones ? "opciones_respaldos" : "opciones_windows", cambios }, "Guardado.");
      if (r.ok) Object.assign(o, cambios);
      mostrar();
    };
    sw.addEventListener("change", () => guardar(sw.checked ? { respaldo_diario: true, hora_respaldo: hora.value || "04:00" } : { respaldo_diario: false }));
    hora.addEventListener("change", () => { if (/^\d{2}:\d{2}$/.test(hora.value)) guardar({ respaldo_diario: true, hora_respaldo: hora.value }); });
    mostrar();
    const u = rs.ultimo;
    vaciar(this.caja, el("div", { class: "ajustes-rejilla solo-dueno" }, control("Respaldo diario", sw), control("Hora", hora)),
      el("p", { class: "muted peq" }, "Si la PC está apagada a esa hora, se hace en cuanto se prenda. Si nadie jugó desde el último, no se repite."),
      u && u.bien ? el("p", { class: "muted peq" }, `La última vez salió bien: ${Respaldos.fecha(u.hora)}`) : null);
  }
});
