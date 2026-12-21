/* Ajustes */
"use strict";

// ---- metodos movidos desde Mundos y Mods (los usa la pagina Ajustes)
const AJUSTES_MOVIDOS = {
  pintarAjustes(aj) {
    this.cambios = {};
    const marcar = () => this.btnGuardar.classList.toggle("gris", !Object.keys(this.cambios).length);
    const filas = AJUSTES_INFO.filter(([k]) => k in aj).map(([k, t, tipo, unidad]) => {
      let ctl, valor = () => ctl.value;
      if (tipo === SI_NO) { ctl = interruptor(aj[k] === "true", { "aria-label": t }); valor = () => ctl.checked ? "true" : "false"; }
      else if (tipo === "texto") ctl = el("input", { type: "text", value: aj[k] || "", maxlength: 59, "aria-label": t });
      else if (typeof tipo[0] === "number") ctl = el("input", { type: "number", min: tipo[0], max: tipo[1], value: aj[k], class: "corto", "aria-label": t });
      else ctl = el("select", { "aria-label": t }, tipo.map(([v, n]) => el("option", { value: v, selected: v === aj[k] }, n)));
      ctl.addEventListener(ctl.tagName === "SELECT" || ctl.type === "checkbox" ? "change" : "input", () => {
        const v = valor();
        if (v === (aj[k] ?? "")) delete this.cambios[k]; else this.cambios[k] = v;
        marcar();
      });
      return control(t, unidad ? [ctl, el("span", { class: "ctl-unidad" }, unidad)] : ctl, "label", k === "motd" ? "ancho" : "");
    });
    marcar();
    vaciar(this.ajustes, filas.length ? filas : el("p", { class: "muted" }, "No se encontraron ajustes."));
  },
  async guardarAjustes() {
    const c = this.cambios || {}, n = Object.keys(c).length;
    if (!n) return aviso("No cambiaste ningún ajuste. Cambia alguno y guarda.", "mal");
    for (const [k, t, tipo] of AJUSTES_INFO) if (k in c && Array.isArray(tipo) && typeof tipo[0] === "number") {
      const v = Number(c[k]); if (!Number.isInteger(v) || v < tipo[0] || v > tipo[1]) return aviso(`"${t}" debe estar entre ${tipo[0]} y ${tipo[1]}.`, "mal");
    }
    const lista = AJUSTES_INFO.filter(([k]) => k in c).map(([k, t, tipo]) => `${t}: ${Array.isArray(tipo) && typeof tipo[0] !== "number" ? (tipo.find(o => o[0] === c[k]) || [0, c[k]])[1] : c[k]}`);
    // dificultad, modo de juego y tiempo de inactividad se cambian con un comando: sin reiniciar
    const VIVO = ["difficulty", "gamemode", "player-idle-timeout"];
    const vivo = Object.fromEntries(Object.entries(c).filter(([k]) => VIVO.includes(k))), resto = Object.fromEntries(Object.entries(c).filter(([k]) => !VIVO.includes(k)));
    if (Object.keys(vivo).length) {
      const r = await hacer({ tipo: "ajustes_vivo", cambios: vivo }, "Cambiado al instante, sin reiniciar.");
      if (r && r.mensaje) this.salida.textContent = r.mensaje;
      for (const k of Object.keys(vivo)) delete c[k];
    }
    if (!Object.keys(resto).length) { this.cambios = {}; return; }
    const lista2 = AJUSTES_INFO.filter(([k]) => k in resto).map(([k, t, tipo]) => `${t}: ${Array.isArray(tipo) && typeof tipo[0] !== "number" ? (tipo.find(o => o[0] === resto[k]) || [0, resto[k]])[1] : resto[k]}`);
    void lista;
    if (await cambioConReinicio(this, "Guardar ajustes", `Se cambiará: ${lista2.join(" · ")}.`, "Guardando ajustes y reiniciando...", { tipo: "ajustes_servidor", cambios: resto })) this.cambios = {};
  },
  async cargarRam() {
    let m; try { m = await api("/api/memoria", {}); } catch (e) { m = { error: e.message }; }
    if (!m.ok) return vaciar(this.ram, noCargo("No se pudo revisar la memoria", m.error, () => this.cargarRam()));
    // se muestra en GB y en MB
    const gb = v => `${(v / 1024).toFixed(2).replace(/\.?0+$/, "")} GB`;
    const ambos = v => `${gb(v)} (${v} MB)`;
    const actual = m.xmx_mb || m.recomendado_mb;
    const numero = el("input", { type: "number", class: "ram-numero", min: "0.5", step: "any", inputmode: "decimal", "aria-label": "Cantidad de RAM para Minecraft" });
    const unidad = el("select", { class: "ram-unidad", "aria-label": "Unidad" }, el("option", { value: "gb" }, "GB"), el("option", { value: "mb" }, "MB"));
    const equivale = el("span", { class: "muted" }), consejo = el("div", { class: "ram-consejo" });
    const enMb = () => { if (numero.dataset.txt === numero.value) return Number(numero.dataset.mb);   // sin tocar: valor exacto
      const n = Number(String(numero.value).replace(",", ".")); if (!Number.isFinite(n) || n <= 0) return NaN; return Math.round(unidad.value === "gb" ? n * 1024 : n); };
    const poner = mb => { numero.value = unidad.value === "gb" ? String(Math.round(mb / 1024 * 100) / 100) : String(mb);
      numero.dataset.mb = String(mb); numero.dataset.txt = numero.value; pintar(); };
    const pintar = () => {
      const v = enMb();
      if (!Number.isFinite(v) || v < 512 || v > m.maximo_mb) {
        equivale.textContent = "";
        vaciar(consejo, alerta("AVISO", "Fuera de rango", `Escribe entre ${gb(512)} y ${ambos(m.maximo_mb)}.`));
        this.btnRam.disabled = true; return;
      }
      equivale.textContent = unidad.value === "gb" ? `= ${v} MB` : `= ${gb(v)}`;
      const zona = v < 1536 ? "poca" : v <= m.recomendado_mb ? "bien" : v <= m.recomendado_mb + 512 ? "justa" : "mucha";
      vaciar(consejo, {
        poca: alerta("AVISO", "Muy poca", "Con menos de 1.5 GB el servidor se puede trabar o cerrar si tiene mods."),
        bien: el("span", { class: "pill ok" }, ico("check"), v === m.recomendado_mb ? "Lo recomendado" : "Bien"),
        justa: alerta("AVISO", "Al límite", "A la PC del servidor le quedaría poca memoria. Puede funcionar, pero si se llena se pone lenta."),
        mucha: alerta("CRITICO", "Demasiada", "La PC del servidor se quedaría sin memoria y el servidor se puede cerrar. Más RAM no lo hace más rápido.")
      }[zona]);
      this.btnRam.disabled = v === m.xmx_mb;
    };
    numero.addEventListener("input", pintar);
    numero.addEventListener("keydown", e => { if (e.key === "Enter" && !this.btnRam.disabled) this.btnRam.click(); });
    unidad.addEventListener("change", () => { const v = this.ultimoMb; if (Number.isFinite(v)) poner(v); else pintar(); });
    numero.addEventListener("input", () => { this.ultimoMb = enMb(); });
    this.btnRam = boton("Guardar", "guardar", "", () => {
      const v = enMb();
      cambioConReinicio(this, "Memoria de Minecraft", `Minecraft pasará de ${m.xmx_mb ? ambos(m.xmx_mb) : "?"} a ${ambos(v)}. Si el servidor no prende con el cambio, vuelve solo a como estaba.`,
        "Cambiando la memoria...", { tipo: "memoria_servidor", xmx: v }, v > m.recomendado_mb + 512).then(ok => ok && this.cargarRam());
    });
    const dato2 = t => el("span", { class: "ctl-dato" }, t);
    vaciar(this.ram,
      el("div", { class: "ajustes-rejilla" },
        control("RAM de la PC", dato2(ambos(m.total_mb)), "div"),
        control("Minecraft usa ahora", dato2(m.xmx_mb ? ambos(m.xmx_mb) : "?"), "div"),
        control("Recomendado", dato2(ambos(m.recomendado_mb)), "div"),
        control("Nueva cantidad", [numero, unidad], "label"),
        control("Equivale a", equivale, "div"),
        control("Máximo para esta PC", dato2(ambos(m.maximo_mb)), "div")),
      consejo,
      el("p", { class: "muted peq" }, "Para 2 a 10 amigos con pocos mods, bastan 2 a 4 GB."),
      el("div", { class: "pie-cat" }, el("span", { class: "espacio" }),
        boton("Usar lo recomendado", null, "gris", () => { this.ultimoMb = m.recomendado_mb; poner(m.recomendado_mb); }), this.btnRam));
    this.ultimoMb = actual; poner(Math.min(actual, m.maximo_mb));
  },
  async cambiarIcono() {
    const archivo = await new Promise(res => {
      const inp = el("input", { type: "file", accept: "image/png,image/jpeg,image/gif,image/webp,image/bmp" });
      inp.addEventListener("change", () => res(inp.files[0] || null)); inp.click();
    });
    if (!archivo) return;
    if (archivo.size > 15 * 1024 * 1024) return aviso("La imagen es muy grande. Elige una de menos de 15 MB.", "mal");
    let img;
    try { img = await createImageBitmap(archivo); } catch { return aviso("No se pudo abrir esa imagen. Prueba con otra.", "mal"); }
    // recorta al centro (cuadrada) y la achica a 64x64, que es lo que pide Minecraft
    const lado = Math.min(img.width, img.height), cv = el("canvas", { width: 64, height: 64 }), ctx = cv.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, (img.width - lado) / 2, (img.height - lado) / 2, lado, lado, 0, 0, 64, 64);
    const url = cv.toDataURL("image/png"), b64 = url.split(",")[1];
    const vista = el("div", { class: "icono-vista" }, el("img", { src: url, width: 64, height: 64, alt: "" }), el("img", { src: url, width: 128, height: 128, alt: "", class: "grande" }));
    const ok = await modal([orbe("pincel", "morado"), "Nueva imagen del servidor"], el("div", { class: "columna" }, vista,
      el("p", { class: "muted peq" }, "Así se verá. Se recorta al centro y se achica a 64x64, como pide Minecraft.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Usar esta imagen", icono: "check", valor: true }]);
    if (!ok) return;
    await cambioConReinicio(this, "Cambiar imagen del servidor", "La imagen nueva saldrá en la lista de servidores.", "Cambiando la imagen...", { tipo: "icono_servidor", png: b64 });
  },
  async cargarLoader() {
    let l; try { l = await api("/api/loader", {}); } catch (e) { return vaciar(this.loader, noCargo("No se pudo revisar Fabric Loader", e.message, () => this.cargarLoader())); }
    vaciar(this.loader, el("div", { class: "ajustes-rejilla" },
        control("Versión instalada", el("span", { class: "ctl-dato" }, l.actual || "no se pudo leer"), "div"),
        control("Última versión", el("span", { class: "ctl-dato" }, l.ultima || "no se pudo revisar"), "div")),
      l.desactualizado ? el("div", { class: "columna" },
        alerta("AVISO", "Hay una versión más nueva", "Algunos mods nuevos (por ejemplo VeinMiner) no funcionan con la vieja. Si el servidor no prende con la nueva, vuelve solo a la anterior."),
        el("div", { class: "pie-cat" }, el("span", { class: "espacio" }), boton(`Actualizar a ${l.ultima}`, "descarga", "", () =>
          cambioConReinicio(this, "Actualizar Fabric Loader", `Fabric Loader pasará de ${l.actual} a ${l.ultima}. Tus mods y mundos no se tocan.`,
            "Actualizando Fabric Loader...", { tipo: "loader_actualizar", version: l.ultima }))))
      : el("p", { class: "muted peq" }, l.actual && l.ultima ? "Está al día." : ""));
  }
};

const MINUTOS_DORMIR = [5, 10, 15, 30, 60];
const ESTADOS_DORMIDO = { despierto: ["ok", "Despierto"], durmiendo: ["dormido", "Durmiendo"],
  despertando: ["aviso", "Despertando..."], apagado: ["gris", "Apagado"], desconocido: ["gris", "No se sabe"] };
const CATEGORIAS = [
  ["apariencia", "sol", "Apariencia", "Tema e idioma"],
  ["chat", "mensaje", "Chat", "Tu nombre en los mensajes"],
  ["sesion", "enlace", "Sesión y conexión", "PC, usuario y cerrar sesión"],
  ["energia", "energia", "Energía de la PC", "Reiniciar o apagar la PC del servidor"],
  ["dormido", "luna", "Servidor dormido", "Se apaga solo si nadie juega"],
  ["ram", "ram", "Memoria RAM", "Cuánta memoria usa Minecraft"],
  ["mundo", "varita", "Mundo y reglas del servidor", "Dificultad, PVP, jugadores, imagen"],
  ["loader", "engranaje", "Fabric Loader", "El programa que carga los mods"],
  ["rendimiento", "tareas", "Rendimiento", "Memoria, red y programas de la PC"],
  ["seguridad", "seguridad", "Seguridad", "Revisión y bloqueo con PIN"],
  ["pc", "monitor", "Esta PC", "Prender con Windows, no dormir, abrir el puerto"],
  ["otras", "pcs", "Otras PCs", "Quién puede manejar este servidor"],
  ["crear", "mas", "Crear otro servidor", "Paper, Fabric, Forge... en la versión que quieras"]];     // abre el asistente "instalar"
definir("ajustes", {
  ...AJUSTES_MOVIDOS,
  cada() { return this.cat === "rendimiento" ? PAGINAS.rendimiento.cada() : null; },
  crear(r) {
    this.estado = el("div");
    this.salida = nuevaSalida();
    // apariencia
    this.temaBtns = {};
    const tema = el("div", { class: "segmentos", role: "group", "aria-label": "Tema de colores" },
      [["oscuro", "luna", "Oscuro"], ["claro", "sol", "Claro"]].map(([v, i, t]) =>
        this.temaBtns[v] = el("button", { type: "button", class: "segmento", onclick: () => aplicarTema(v) }, ico(i), t)));
    const marcarTema = t => { for (const [k, b] of Object.entries(this.temaBtns)) { b.classList.toggle("activo", k === t); b.setAttribute("aria-pressed", String(k === t)); } };
    alCambiarTema.push(marcarTema); marcarTema(document.body.classList.contains("oscuro") ? "oscuro" : "claro");
    this.nombreMsg = el("input", { type: "text", maxlength: "24", "aria-label": "Nombre en los mensajes del chat" });
    this.nombreMsg.addEventListener("keydown", e => { if (e.key === "Enter") this.guardarNombre(); });
    this.sesion = el("div", { class: "columna" });
    this.cajaDormido = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.ram = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.loader = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.cajaPc = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.cajaOtras = el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando..."));
    this.ajustes = el("div", { class: "ajustes-rejilla" }, el("p", { class: "muted" }, "Cargando..."));
    this.btnGuardar = boton("Guardar cambios", "guardar", "gris", () => this.guardarAjustes());
    this.iconoImg = el("img", { alt: "", width: 48, height: 48 });
    this.nombreSrv = el("input", { type: "text", maxlength: "40", "aria-label": "Nombre del servidor en BlockHost", spellcheck: "false" });
    this.nombreSrv.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); this.guardarNombreSrv(); } });
    const ayProps = ayuda("Dificultad, modo de juego y expulsar inactivos cambian al instante. Lo demás reinicia el servidor (1 a 3 minutos): tú eliges cuándo.");
    const pie = (...b) => el("div", { class: "pie-cat" }, el("span", { class: "espacio" }), ...b);
    const nota = t => el("p", { class: "muted peq" }, t);
    const reinicia = () => alerta("INFO", "Este cambio reinicia el servidor", "Tú eliges: ahora, cuando no haya nadie o más tarde.");
    const grande = (icono, t, d, clase, fn) => el("button", { type: "button", class: "ctl ctl-boton " + (clase || ""), onclick: fn },
      el("span", { class: "ctl-etq" }, ico(icono), el("span", {}, el("b", {}, t), el("span", { class: "muted peq" }, d))), ico("flecha", "categoria-flecha"));
    this.paneles = {
      apariencia: [el("div", { class: "ajustes-rejilla" }, control("Tema", tema, "div"), control("Idioma / Language", selectorIdioma(), "div")),
        nota(`Automático usa el idioma de esta PC (${NOMBRES_IDIOMA[IDIOMAS.delDispositivo()]}).`)],
      chat: [el("div", { class: "ajustes-rejilla" }, control("Nombre en el chat", this.nombreMsg)),
        nota("Así sales en el chat cuando mandas mensajes desde aquí."), pie(boton("Guardar", "check", "", () => this.guardarNombre()))],
      sesion: [this.sesion],
      energia: [el("div", { class: "ajustes-rejilla" },
          grande("reiniciar", "Reiniciar la PC", "Unos 2 minutos sin servidor", "", () => energiaPC("reboot")),
          grande("energia", "Apagar la PC", "El servidor deja de funcionar", "peligro", () => energiaPC("poweroff"))),
        nota("Antes se avisa en el chat y el mundo se guarda solo.")],
      dormido: [this.cajaDormido],
      ram: [reinicia(), this.ram],
      mundo: [el("div", { class: "columna apretada" }, el("h3", { class: "sub-seccion" }, "Nombre del servidor"),
          el("p", { class: "muted peq" }, "El nombre en BlockHost solo lo ves tú. El mensaje en la lista es lo que ven tus amigos en Minecraft.")),
        el("div", { class: "ajustes-rejilla" },
          control("Nombre del servidor (en BlockHost)", [this.nombreSrv, botonIco("check", "mini", "Guardar nombre", () => this.guardarNombreSrv())], "label", "ancho")),
        el("h3", { class: "sub-seccion" }, "Lo que ven los jugadores"),
        el("div", { class: "fila-icono" }, el("span", { class: "icono-servidor" }, this.iconoImg),
          el("div", { class: "fila-item-txt" }, el("b", {}, "Imagen del servidor"), el("span", { class: "muted peq" }, "Sale junto al nombre en la lista de servidores.")),
          el("span", { class: "espacio" }), boton("Cambiar imagen", "pincel", "mini gris", () => this.cambiarIcono()), ayProps.boton),
        ayProps.texto, this.ajustes, pie(boton("Reglas de juego", "cubo", "gris", () => irA("mundos")), this.btnGuardar)],
      loader: [this.loader],
      pc: [this.cajaPc],
      otras: [this.cajaOtras, pie(this.btnCodigo = boton("Permitir conectar con código", "enlace", "gris oculto", permitirConCodigo),
        boton("Agregar otra PC", "mas", "solo-dueno", () => { agregarOtraPC(() => this.cargarOtras()); }))],
      rendimiento: [$("#pag-rendimiento")],
      seguridad: [$("#pag-seguridad")]
    };
    for (const k of Object.keys(this.paneles)) this.paneles[k] = el("div", { class: "cat-panel oculto", "data-cat": k }, this.paneles[k]);
    this.rejilla = el("div", { class: "categorias" }, CATEGORIAS.map(([v, i, t, d]) => el("button", { type: "button", class: "categoria", "data-cat": v, onclick: () => this.abrir(v) },
      el("span", { class: "categoria-ico" }, ico(i)), el("span", { class: "categoria-txt" }, el("b", {}, t), el("span", {}, d)), ico("flecha", "categoria-flecha"))));
    this.titulo = el("h2", { class: "sub-titulo" });
    this.vistaCat = el("div", { class: "vista-cat oculto" },
      el("div", { class: "sub-cab" }, boton("Volver", "volver", "gris", () => this.abrir(null)), this.titulo),
      this.estado, Object.values(this.paneles), resultado(this.salida));
    vaciar(r, this.rejilla, this.vistaCat);
    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape" && actual === "ajustes" && this.cat && $("#cubiertaModal").classList.contains("oculto")) { this.abrir(null); ev.preventDefault(); }
    });
    this.abrir(sessionStorage.getItem("catAjustes"), true);
  },
  abrir(v, sinCargar) {
    if (v === "crear") { if (!sinCargar) return irA("instalar"); v = null; }     // no es un panel: lleva al asistente
    if (v && !this.paneles[v]) v = null;
    const antes = this.cat; this.cat = v || null;
    if (v) sessionStorage.setItem("catAjustes", v); else sessionStorage.removeItem("catAjustes");
    this.rejilla.classList.toggle("oculto", !!v); this.vistaCat.classList.toggle("oculto", !v);
    if (antes !== this.cat && !sinCargar) animarEntrada(v ? this.vistaCat : this.rejilla, v ? "entra-der" : "entra-izq");
    for (const [k, p] of Object.entries(this.paneles)) p.classList.toggle("oculto", k !== v);
    const c = CATEGORIAS.find(x => x[0] === v); this.titulo.textContent = c ? c[2] : "";
    if (antes !== this.cat) $(".contenido").scrollTop = 0;
    if (!sinCargar && actual === "ajustes") {
      programar();
      if (v) this.vistaCat.querySelector(".sub-cab .btn").focus();
      else if (antes) { const b = [...this.rejilla.children][CATEGORIAS.findIndex(x => x[0] === antes)]; if (b) b.focus(); }
    }
  },
  async guardarNombreSrv() {
    const v = this.nombreSrv.value.trim();
    if (!v) return aviso("Escribe un nombre.", "mal");
    await guardarNombreServidor(v);
  },
  async guardarNombre() {
    const v = this.nombreMsg.value.trim();
    if (!v) return aviso("Escribe un nombre.", "mal");
    await hacer({ tipo: "nombre_mensajes", valor: v }, "Nombre guardado.");
  },
  pintarSesion() {
    const s = sesionInfo || {}, local = s.modo === "local";
    vaciar(this.sesion,
      el("div", { class: "ajustes-rejilla" },
        control("Servidor abierto", el("span", { class: "ctl-dato" }, local ? "Esta PC" : (s.host || "—")), "div"),
        s.windows || s.agente ? null : control("Usuario de Linux", el("span", { class: "ctl-dato" }, s.usuario || "—"), "div"),
        s.windows || s.agente ? null : control("Cierre automático", el("span", { class: "ctl-dato" }, "20 min sin uso"), "div"),
        control("Versión de BlockHost", el("span", { class: "ctl-dato" }, Actualizacion && Actualizacion.info ? Actualizacion.info.actual : "—",
          botonIco("reiniciar", "mini gris", "Buscar actualizaciones", () => Actualizacion.revisar(true))), "div"),
        control("Actualizar BlockHost solo", Actualizacion.interruptor())),
      el("div", { class: "pie-cat" }, boton("Cambiar de servidor", "servidor", "gris", cambiarServidor), el("span", { class: "espacio" }),
        boton("Cerrar sesión", "salir", "rojo", cerrarSesion)),
      el("p", { class: "muted peq aviso-mojang" }, "BlockHost no es un producto oficial de Minecraft. No está aprobado ni asociado con Mojang ni Microsoft."));
  },
  async cargarPc() {
    let d;
    try { d = await api("/api/windows"); }
    catch (e) { return vaciar(this.cajaPc, noCargo("No se pudo revisar esta PC", e.message, () => this.cargarPc())); }
    if (this.cajaPc.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return;
    const o = d.opciones || {}, fw = d.firewall || {};
    const opcion = (clave, titulo, texto) => {
      const sw = interruptor(o[clave], { "aria-label": titulo });
      sw.addEventListener("change", async () => {
        sw.disabled = true;
        const r = await hacer({ tipo: "opciones_windows", cambios: { [clave]: sw.checked } }, "Guardado.");
        if (!r.ok) sw.checked = !!o[clave];
        sw.disabled = false;
      });
      return el("div", { class: "opcion-pc" }, control(titulo, sw), el("p", { class: "muted peq" }, texto));
    };
    vaciar(this.cajaPc,
      opcion("inicio", "Prender junto con Windows", "Cuando prendes la PC y entras a tu usuario, el servidor se prende solo, sin abrir BlockHost."),
      opcion("no_dormir", "No dormir con jugadores", "Mientras alguien juega, Windows no duerme la PC. Cuando no hay nadie, vuelve a lo normal."),
      opcion("nunca_dormir", "No dormir nunca", "La PC nunca se duerme sola. Sirve si la manejas desde otra."),
      el("div", { class: "opcion-pc" },
        control("Puerto del servidor", fw.abierto ? el("span", { class: "pill ok" }, "Abierto") :
          sesionInfo.agente && sesionInfo.agente.id !== "local" ? el("span", { class: "ctl-dato" }, "Hazlo en la PC del servidor") :
          boton("Abrir puerto", "candado", "mini", async () => {
            aviso("Windows te va a pedir permiso: toca \"Sí\".");
            const r = await hacer({ tipo: "firewall_windows" });
            if (r.ok) this.cargarPc();
          }), "div"),
        el("p", { class: "muted peq" }, fw.abierto
          ? `El puerto ${(fw.puertos || []).join(", ")} ya está abierto: tus amigos pueden entrar.`
          : `Abre el puerto ${(fw.puertos || []).join(", ") || "del servidor"} para que tus amigos puedan entrar. Windows pide permiso una vez.`)),
      el("p", { class: "muted peq" }, d.vigilante
        ? "El vigilante de BlockHost está activo: si el servidor se cae, lo vuelve a prender aunque cierres esta ventana."
        : "El vigilante de BlockHost se activa en cuanto haya un servidor creado."));
  },
  async cargarOtras() {
    if (!soyDueno()) return vaciar(this.cajaOtras, alerta("INFO", `Tu PC tiene permiso de ${nombrePermiso(miPermiso())}`, "Solo el dueño ve y cambia quién tiene acceso."));
    this.btnCodigo.classList.toggle("oculto", !(sesionInfo.modo === "remoto" && !sesionInfo.agente));
    if (!sesionInfo.agente && !estaPCDaCodigos())     // esta PC todavia no da codigos: nadie mas tiene acceso
      return vaciar(this.cajaOtras, vacioBonito("pcs", "Ninguna otra PC tiene acceso", "Toca Agregar otra PC para darle acceso a una."));
    let d;
    let casa = true;
    try { d = await api("/api/agente/pcs"); casa = (await api("/api/agente/red").catch(() => ({ casa: true }))).casa; }
    catch (e) { if (e.message !== "Sin sesion") vaciar(this.cajaOtras, noCargo("No se pudo ver la lista de PCs", e.message, () => this.cargarOtras())); return; }
    const pcs = d.pcs || [];
    const otraRed = casa ? null : el("div", { class: "columna" }, alerta("AVISO", TITULO_OTRA_RED, TEXTO_OTRA_RED),
      el("div", { class: "grupo-btn" }, boton("Esta también es mi red", "red", "mini", async () => { if (await confiarEnRed()) this.cargarOtras(); })));
    vaciar(this.cajaOtras, otraRed, el("p", { class: "muted peq" }, "Estas PCs pueden manejar el servidor desde la red de tu casa."),
      pcs.length ? el("div", { class: "cartas lista-filas" }, pcs.map(p => {
        const yo = p.id === d.yo;
        return el("div", { class: "fila-item" }, orbe("monitor", yo ? "" : "gris"),
          el("div", { class: "fila-item-txt" }, el("span", { class: "pc-nombre" }, p.nombre ? el("b", { "data-no-tr": "" }, p.nombre) : el("b", {}, "PC sin nombre"), yo ? el("span", { class: "pill ok" }, "Esta PC") : null),
            el("span", { class: "muted peq" }, `Tiene acceso desde el ${fechaTxt(p.desde)} · Última vez: ${haceTxt(p.visto)}`)),
          yo ? el("span", { class: "muted peq" }, nombrePermiso(p.permiso)) : selectorPermiso(p, () => this.cargarOtras()),
          boton("Quitar acceso", "basura", "mini rojo", () => this.quitarPC(p, yo)));
      })) : vacioBonito("pcs", "Ninguna otra PC tiene acceso", "Toca Agregar otra PC para darle acceso a una."),
      masDetalles("Quién hizo qué", this.bitacora = el("div", { class: "columna" })));
    pintarBitacora(this.bitacora);
  },
  async quitarPC(p, yo) {
    const txt = yo ? "Esta PC dejará de manejar el servidor. Para volver a entrar vas a necesitar un código nuevo."
      : `${p.nombre || "Esa PC"} ya no podrá manejar el servidor. Si la quieres de vuelta, dale un código nuevo.`;
    if (!await confirmar("Quitar acceso", txt, true)) return;
    try { await api("/api/agente/quitar", { id: p.id }); aviso("Acceso quitado."); }
    catch (e) { if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
    this.cargarOtras();
  },
  async cargarDormido() {
    let d;
    try { d = await api("/api/despertador"); }
    catch (e) { return vaciar(this.cajaDormido, noCargo("No se pudo revisar el servidor dormido", e.message, () => this.cargarDormido())); }
    const min = Number(d.minutos) || 10;
    const sw = interruptor(d.activo, { id: "swDormido", "aria-label": "Servidor dormido" });
    const sel = el("select", { "aria-label": "Minutos sin jugadores antes de dormir" },
      [...new Set([...MINUTOS_DORMIR, min])].sort((a, b) => a - b).map(m => el("option", { value: String(m), selected: m === min }, `${m} minutos`)));
    const explicar = el("p", { class: "muted peq" });
    const texto = () => { explicar.textContent = `Si nadie juega durante ${sel.value} minutos, el servidor se apaga para no gastar. Tus amigos lo ven como "Servidor dormido". Al tocar Unirse se prende, y en 1 minuto ya pueden entrar.`; };
    const enviar = async () => {
      sw.disabled = sel.disabled = true;
      const r = await hacer({ tipo: "despertador", activo: sw.checked, minutos: Number(sel.value) },
        sw.checked ? `Servidor dormido activado (${sel.value} minutos).` : "Servidor dormido desactivado.");
      if (!r.ok) sw.checked = !!d.activo;
      if (PAGINAS.inicio) PAGINAS.inicio.despHora = 0;
      this.cargarDormido();
    };
    sw.addEventListener("change", enviar);
    sel.addEventListener("change", () => { texto(); if (sw.checked) enviar(); });
    texto();
    const [cls, txt] = ESTADOS_DORMIDO[d.estado] || ESTADOS_DORMIDO.desconocido;
    const ahora = Date.now() / 1000;
    let detalle = null;
    if (d.activo && d.estado === "despierto") {
      if (d.jugadores > 0) detalle = `${d.jugadores} jugando ahora: no se dormirá.`;
      else if (d.vacio_desde) {
        const pasan = Math.max(0, Math.floor((ahora - d.vacio_desde) / 60)), faltan = Math.max(0, min - pasan);
        detalle = `Nadie juega desde hace ${pasan} min. Se dormirá en unos ${faltan} min si nadie entra.`;
      }
    } else if (d.estado === "durmiendo" && d.desde) detalle = `Dormido desde hace ${dur(ahora - d.desde)}.`;
    vaciar(this.cajaDormido,
      el("div", { class: "ajustes-rejilla fila-dormido" },
        control(d.activo ? "Servidor dormido: activado" : "Servidor dormido: desactivado", sw),
        control("Dormir después de", sel),
        control("Estado ahora", el("span", { class: "pill " + cls }, txt), "div")),
      explicar,
      detalle ? el("p", { class: "peq" }, detalle) : null,
      d.instalado === false && !d.activo ? el("p", { class: "muted peq" }, "Al activarlo se instala un pequeño programa en la PC del servidor. Tarda unos segundos.") : null);
  },
  async cargar() {
    const c = this.cat;
    if (!c) return;
    if (c === "rendimiento") { const p = PAGINAS.rendimiento; if (!p.pausado) await p.cargar(); return; }
    if (c === "seguridad") return PAGINAS.seguridad.cargar();
    if (c === "sesion") this.pintarSesion();
    if (c === "chat") api("/api/sesion").then(s => { if (document.activeElement !== this.nombreMsg) this.nombreMsg.value = s.nombre_mensajes || ""; }).catch(() => {});
    if (c === "dormido") this.cargarDormido();
    if (c === "ram") this.cargarRam();
    if (c === "loader") this.cargarLoader();
    if (c === "pc") this.cargarPc();
    if (c === "otras") this.cargarOtras();
    if (c === "mundo") {
      api("/api/proyecto").then(p => { if (document.activeElement !== this.nombreSrv) this.nombreSrv.value = p.nombre || ""; }).catch(() => {});
      api("/api/icono", {}).then(r => { if (r.png) this.iconoImg.src = "data:image/png;base64," + r.png; else this.iconoImg.removeAttribute("src"); }).catch(() => {});
      let d; try { d = await api("/api/mundos"); } catch (e) { return vaciar(this.ajustes, noCargo("No se pudieron leer los ajustes", e.message, () => this.cargar())); }
      this.pintarAjustes(d.ajustes || {});
    }
  }
});

// ------------------------------------------------------------ energia de la PC del servidor
const NOTA_PRENDER = "A distancia solo prende si está conectada por cable y tiene \"Wake on LAN\" activado en la BIOS. Por WiFi casi nunca funciona.";
async function menuEnergia() {
  const r = await modal([orbe("energia", "rojo"), "Energía de la PC del servidor"], el("div", { class: "opciones" },
    el("button", { class: "opcion", type: "button", onclick: () => $("#modal").cerrar("reboot") }, orbe("reiniciar", "", true),
      el("div", {}, el("b", {}, "Reiniciar"), el("span", {}, "Se apaga y se vuelve a prender sola. Unos 2 minutos sin servidor."))),
    el("button", { class: "opcion", type: "button", onclick: () => $("#modal").cerrar("poweroff") }, orbe("energia", "rojo", true),
      el("div", {}, el("b", {}, "Apagar"), el("span", {}, "Se apaga por completo. El servidor deja de funcionar."))),
    el("p", { class: "muted peq" }, "Antes de apagar se avisa en el chat y el mundo se guarda solo.")),
    [{ texto: "Cancelar", clase: "gris", valor: null }]);
  if (r) await energiaPC(r);
}
async function energiaPC(r) {
  if (r === "poweroff" && !await confirmar("Apagar la PC del servidor", "Para prenderla otra vez, casi siempre hay que presionar su botón. " + NOTA_PRENDER, true, "Apagar la PC")) return;
  if (r === "reboot" && !await confirmar("Reiniciar la PC del servidor", "Los que estén jugando saldrán. La PC vuelve a prender sola en unos 2 minutos.", true, "Reiniciar la PC")) return;
  aviso(r === "reboot" ? "Reiniciando... avisando a los jugadores (10 s)." : "Apagando... avisando a los jugadores (10 s).");
  const res = await hacer({ tipo: "energia", modo: r });
  if (res.ok) setTimeout(() => sesionTerminada(res.mensaje), 2500);
}
async function prenderPC() {
  let r;
  try { r = await api("/api/prender", {}); } catch (e) { r = { ok: false, mensaje: e.message }; }
  await modal([orbe("energia", "verde"), "Prender la PC del servidor"], el("div", {}, el("p", {}, r.mensaje), el("p", { class: "muted peq" }, NOTA_PRENDER)),
    [{ texto: "Entendido", valor: true }]);
}
