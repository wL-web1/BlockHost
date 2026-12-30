/* Texturas (resource pack del servidor) */
"use strict";

const nombreDeEnlace = url => { try { return decodeURIComponent(url.split("/").pop().split("?")[0]) || url; } catch { return url; } };
// datos (titulo, icono, autor) de los paquetes elegidos desde Modrinth, para mostrarlos como "Instalado"
const metaTexturas = {
  todo() { try { return JSON.parse(localStorage.getItem("texturasMeta") || "{}"); } catch { return {}; } },
  de(url) { return this.todo()[url] || null; },
  poner(url, m) { const t = this.todo(); t[url] = m; const k = Object.keys(t); if (k.length > 30) delete t[k[0]]; localStorage.setItem("texturasMeta", JSON.stringify(t)); }
};
definir("texturas", {
  cada: null,
  crear(r) {
    this.salida = nuevaSalida();
    this.estado = el("div");
    this.actual = el("div"); this.resultados = el("div", { class: "columna" });
    this.q = el("input", { type: "search", placeholder: "Buscar paquetes de texturas en Modrinth: faithful, vanilla tweaks...", "aria-label": "Buscar paquetes de texturas" });
    this.q.addEventListener("keydown", e => { if (e.key === "Enter") this.verResultados(); });
    this.url = el("input", { type: "text", placeholder: "https://.../mi-paquete.zip" });
    this.sha = el("input", { type: "text", placeholder: "40 letras y números", maxlength: 40 });
    const ayInfo = ayuda("El servidor se lo manda a cada jugador al entrar. Solo se ve en Java, no en Bedrock. Algunos paquetes (como Fresh Animations) también piden mods en el juego de cada jugador.");
    this.cajaRes = el("section", { class: "tarjeta oculto" }, h3(0, 0, "Resultados", el("span", { class: "acciones" },
      botonIco("x", "mini gris", "Cerrar resultados", () => this.cajaRes.classList.add("oculto")))), this.resultados);
    vaciar(r,
      el("section", { class: "buscador pide-ajustes" },
        el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q),
          boton("Buscar", null, "", () => this.verResultados()), ayInfo.boton),
        el("div", { class: "chips" }, el("button", { type: "button", class: "chip filtro", onclick: () => { this.q.value = ""; this.verResultados(); } }, "Populares")),
        ayInfo.texto),
      this.cajaRes,
      this.estado,
      el("div", { class: "seccion-cab" }, el("h2", {}, "Instalado"), el("span", { class: "espacio" }),
        botonIco("reiniciar", "mini gris", "Actualizar", () => programar())),
      this.actual,
      el("div", { class: "pide-ajustes" }, masDetalles("Usar un enlace propio",
        el("p", { class: "muted peq" }, "El enlace tiene que descargar el .zip directamente. Dropbox funciona cambiando el final a ?dl=1. Google Drive y MediaFire no funcionan."),
        el("label", { class: "campo" }, el("span", {}, "Enlace de descarga directa"), this.url),
        el("label", { class: "campo" }, el("span", {}, "Huella del archivo (opcional)"), this.sha),
        pie(boton("Usar este enlace", "check", "", () => this.usarEnlace())))),
      resultado(this.salida));
  },
  verResultados() { this.cajaRes.classList.remove("oculto"); return this.buscar(); },
  cartaPaquete(url, extra) {
    const meta = metaTexturas.de(url) || {};
    return el("div", { class: "carta carta-mod" + (extra.pendiente ? " pendiente" : "") },
      el("div", { class: "carta-cab" }, imagenRemota(meta.icono, orbe("pincel", "morado", true)),
        el("div", { class: "columna apretada" }, el("b", { class: "carta-titulo", "data-no-tr": "" }, meta.titulo || nombreDeEnlace(url)),
          el("span", { class: "muted peq" }, meta.autor ? `por ${meta.autor}` : "Enlace propio")),
        el("span", { class: "espacio" }), extra.pill),
      ...(extra.cuerpo || []));
  },
  async cargar() {
    const d = await api("/api/mundos"); const aj = d.ajustes || {};
    this.aj = aj;
    const url = aj["resource-pack"] || "", obligatorio = aj["require-resource-pack"] === "true";
    const lista = [];
    const pend = Pendientes.de("ajustes_servidor").filter(p => "resource-pack" in ((p.datos || {}).cambios || {}));
    for (const p of pend) {
      const nuevo = p.datos.cambios["resource-pack"];
      lista.push(nuevo ? this.cartaPaquete(nuevo, { pendiente: true, pill: el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente"),
          cuerpo: [el("div", { class: "pendiente-nota peq" }, ico("reloj"), "Se pondrá este paquete. " + Pendientes.textoCuando(p))] })
        : el("div", { class: "pendiente-nota peq" }, ico("reloj"), "Se quitará el paquete actual. " + Pendientes.textoCuando(p)));
    }
    if (url) {
      const sw = interruptor(obligatorio, { disabled: !puedo("ajustes"), "aria-label": "Obligatorio", title: "Obligatorio" });
      sw.addEventListener("change", () => { sw.checked = obligatorio; this.cambiar({ "require-resource-pack": obligatorio ? "false" : "true" },
        obligatorio ? "Cada jugador podrá elegir si usa el paquete." : "Quien rechace el paquete no podrá entrar al servidor."); });
      lista.push(this.cartaPaquete(url, { pill: el("span", { class: "pill ok" }, ico("check"), "En uso"), cuerpo: [
        el("label", { class: "fila-interruptor peq" }, el("span", {}, "Obligatorio para entrar"), el("span", { class: "espacio" }), sw),
        el("span", { class: "muted peq" }, aj["resource-pack-sha1"] ? "Con firma: el juego lo descarga una sola vez." : "Sin firma: el juego lo puede descargar cada vez."),
        el("div", { class: "carta-acciones" }, el("span", { class: "espacio" }),
          boton("Quitar", "basura", "mini rojo pide-ajustes", () => this.cambiar({ "resource-pack": "", "resource-pack-sha1": "", "require-resource-pack": "false" }, "El servidor dejará de mandar el paquete de texturas.")))] }));
    }
    vaciar(this.actual, cartas(lista, ["cuadro", "Sin paquete de texturas", "Elige uno y tus amigos lo ven al entrar.", verPopulares()], "c-mod"));
  },
  async buscar() {
    vaciar(this.resultados, el("p", { class: "muted" }, "Buscando..."));
    const turno = this.turnoBuscar = (this.turnoBuscar || 0) + 1;
    let r; try { r = await api("/api/texturas/buscar", { q: this.q.value.trim().slice(0, 60) }); }
    catch (e) { return turno === this.turnoBuscar && vaciar(this.resultados, noCargo("No se pudo buscar", e.message, () => this.buscar())); }
    if (turno !== this.turnoBuscar) return;          // ya se busco otra cosa
    const actual = (this.aj || {})["resource-pack"] || "";
    const pendientes = Pendientes.de("ajustes_servidor").map(p => ((p.datos || {}).cambios || {})["resource-pack"] || "").filter(Boolean);
    for (const m of r.resultados) if (m.id && actual.includes(`/data/${m.id}/`) && !metaTexturas.de(actual)) metaTexturas.poner(actual, { titulo: m.titulo, icono: m.icono, autor: m.autor });
    vaciar(this.resultados, !r.version_exacta && r.resultados.length ? el("p", { class: "muted peq" }, "No hay paquetes para esta versión. Estos son de otras y pueden verse raros.") : null,
      cartas(r.resultados.map(m => { const enUso = m.id && actual.includes(`/data/${m.id}/`), pend = m.id && pendientes.some(u => u.includes(`/data/${m.id}/`));
        return el("div", { class: "carta carta-tienda" + (enUso ? " instalado" : "") },
          el("div", { class: "carta-cab" }, imagenRemota(m.icono, orbe("pincel", "morado", true)), el("div", { class: "columna apretada" },
            el("b", { class: "carta-titulo", "data-no-tr": "" }, m.titulo), el("span", { class: "muted peq" }, `por ${m.autor || "?"}`))),
          crudo(m.descripcion, "peq recorte"),
          el("div", { class: "grupo-chips" }, chip(miles(m.descargas), "descarga"), (m.versiones || []).length ? chip((m.versiones || []).slice(-1)[0], "cubo") : null),
          el("div", { class: "carta-acciones" }, enUso ? el("span", { class: "pill ok" }, ico("check"), "Instalado")
            : pend ? el("span", { class: "pill aviso" }, ico("reloj"), "Pendiente") : boton("Usar", "check", "mini", () => this.usarModrinth(m)))); }),
        ["buscar", "No se encontraron paquetes", "Prueba con otra palabra."], "c-tienda"));
  },
  async preguntarObligatorio(titulo, extra) {
    const chk = el("input", { type: "checkbox" });
    const ok = await modal([orbe("pincel", "morado"), titulo], el("div", { class: "columna" }, extra,
      el("label", { class: "fila" }, el("span", { class: "k" }, "Obligatorio: quien lo rechace no puede entrar"), el("span", { class: "v" }, chk)),
      el("p", { class: "muted peq" }, "Si no es obligatorio, cada jugador elige al entrar si lo quiere usar.")),
      [{ texto: "Cancelar", clase: "gris", valor: false }, { texto: "Usar este paquete", icono: "check", valor: true }]);
    return ok ? (chk.checked ? "true" : "false") : null;
  },
  async usarModrinth(m) {
    let t; try { t = await api("/api/texturas/elegir", { slug: m.slug }); } catch (e) { return aviso(e.message, "mal"); }
    const obl = await this.preguntarObligatorio(`Usar "${t.titulo}"`, el("div", {},
      fila("Versión", t.version), fila("Hecho para", (t.para || []).join(", ")), fila("Tamaño", `${t.mb} MB (cada jugador lo descarga una vez)`),
      t.exacta ? null : el("p", { class: "etiqueta-peligro peq" }, ico("alerta"), "No está hecho para la versión del servidor. Puede verse raro.")));
    if (obl === null) return;
    metaTexturas.poner(t.url, { titulo: m.titulo, icono: m.icono, autor: m.autor });
    await this.cambiar({ "resource-pack": t.url, "resource-pack-sha1": t.sha1, "require-resource-pack": obl }, `Se pondrá "${t.titulo}" como paquete de texturas del servidor.`, t.titulo);
  },
  async usarEnlace() {
    const url = this.url.value.trim(), sha = this.sha.value.trim().toLowerCase();
    if (!/^https?:\/\/[^\s"'<>\\]{5,490}$/.test(url)) return errorCampo(this.url, "El enlace no es válido: debe empezar con https://");
    if (/drive\.google\.com|mediafire\.com/i.test(url)) return errorCampo(this.url, "Google Drive y MediaFire no sirven. Usa un enlace que descargue el .zip directo.");
    if (sha && !/^[0-9a-f]{40}$/.test(sha)) return errorCampo(this.sha, "La firma SHA-1 debe tener 40 letras (a-f) y números.");
    const obl = await this.preguntarObligatorio("Usar un enlace propio", el("p", {}, nombreDeEnlace(url)));
    if (obl === null) return;
    await this.cambiar({ "resource-pack": url, "resource-pack-sha1": sha, "require-resource-pack": obl }, `Se pondrá el paquete ${nombreDeEnlace(url)}.`, nombreDeEnlace(url).slice(0, 80));
  },
  async cambiar(cambios, texto, titulo) {
    const datos = { tipo: "ajustes_servidor", cambios }; if (titulo) datos.titulo = titulo;
    if (await cambioConReinicio(this, "Paquete de texturas", texto, "Cambiando el paquete de texturas...", datos)) {
      await this.cargar().catch(() => {});
      if (!this.cajaRes.classList.contains("oculto")) this.buscar();
    }
  }
});
