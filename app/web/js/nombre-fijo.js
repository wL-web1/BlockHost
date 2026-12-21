/* La direccion de internet de la casa cambio: el aviso con la nueva lista para copiar, y el nombre fijo gratis para que no vuelva a pasar
   (DuckDNS o Dynu, app/nombre_fijo.py). El codigo de ese servicio se manda una vez y no vuelve a la pantalla. */
"use strict";

const Cambio = {
  leer() { try { return JSON.parse(localStorage.getItem(Marca.clave("casa"))) || {}; } catch { return {}; } },
  guardar(c) { localStorage.setItem(Marca.clave("casa"), JSON.stringify(c)); },
  // r: lo que dijo el router; antes y ahora: las direcciones guardadas. Solo se avisa si los amigos usaban la que cambio
  mirar(r, antes, ahora) {
    const casa = r.casa || r.ip, g = this.leer();
    if (casa) {
      const vieja = (antes.find(d => d.nota === Paso.nota && IP_SUELTA.test(d.direccion)) || {}).direccion || g.casa;
      const usaban = vieja && vieja !== casa ? antes.filter(d => d.direccion === vieja) : [];
      // la que cuida BlockHost ya esta cambiada, o ahora es un nombre fijo; la escrita a mano sigue igual
      const aMano = usaban.some(d => ahora.some(x => x.direccion === vieja && x.para === d.para)), fijo = r.fijo && r.fijo.listo ? r.fijo.nombre : "";
      const nuevas = usaban.map(d => ({ para: d.para, nota: d.nota, direccion: fijo || casa, puerto: d.puerto }));
      this.guardar({ casa, aviso: nuevas.length ? { nuevas, aMano } : g.casa && g.casa !== casa ? null : g.aviso });
    }
    this.pintar();
  },
  pintar() {
    const dicho = this.leer().aviso, viejo = $("#bannerCambio"), firma = JSON.stringify([dicho, Marca.clave("casa")]);
    if (viejo && this.firma === firma) return;
    this.firma = firma;
    if (viejo) viejo.remove();
    if (!dicho) return;
    const completa = d => d.direccion + (!esBedrock(d) && d.puerto && d.puerto !== "25565" ? ":" + d.puerto : "");
    $("#esquina").append(el("div", { id: "bannerCambio", class: "banner-act quieren", role: "status" }, orbe("red", ""), el("div", { class: "columna apretada" },
      el("div", { class: "fila-item-txt" }, el("b", {}, "Tu dirección de internet cambió"), el("span", { class: "muted peq" }, "Mándales la nueva a tus amigos. La de antes ya no sirve.")),
      dicho.nuevas.map(d => el("div", { class: "quieren-fila" }, el("span", { class: "muted peq", "data-no-tr": "" }, nombreDir(d)), el("code", { class: "dir-valor" }, completa(d)),
        el("span", { class: "grupo-btn" }, boton("Copiar", "copiar", "mini", () => navigator.clipboard.writeText(completa(d)).then(() => aviso("Copiado: " + completa(d))))))),
      dicho.aMano ? el("span", { class: "muted peq" }, "La que escribiste a mano no se tocó. Cámbiala en Inicio.") : null,
      el("div", { class: "grupo-btn" }, soyDueno() ? boton("Usar un nombre fijo gratis", "enlace", "mini", () => Fijo.verPasos()) : null,
        boton("Cerrar", "x", "mini gris", () => this.cerrar())))));
  },
  cerrar() { this.guardar({ ...this.leer(), aviso: null }); this.pintar(); }
};

const IP_SUELTA = /^\d{1,3}(\.\d{1,3}){3}$/;
const Fijo = {
  nota: "Tu nombre fijo", servicio: "duckdns",
  // sirve si se entra directo a la casa. Con un tunel o un nombre propio no hace falta
  sirve: (r, p) => "fijo" in r && soyDueno() && (!!r.fijo || r.estado === "abierto" || r.estado !== "proveedor" && (p.direcciones || []).some(d => IP_SUELTA.test(d.direccion) && esDirInternet(d))),
  pintar(r, p) {
    if (!this.sirve(r, p)) return null;
    if (!r.fijo) return this.detalles = masDetalles("Usar un nombre fijo gratis", this.guia());
    const quitar = boton("Quitar", null, "mini gris", () => this.quitar());
    if (r.fijo.problema) return el("div", { class: "columna" }, alerta("AVISO", "Tu nombre fijo no está al día", r.fijo.problema, quitar), masDetalles("Poner otra vez el nombre y el código", this.guia()));
    return alerta("OK", ["Tu nombre fijo es ", crudo(r.fijo.nombre)], sesionInfo.modo === "agente" ? "Si tu dirección de internet cambia, el nombre la sigue solo." : "Si tu dirección de internet cambia, el nombre la sigue mientras BlockHost esté abierto.", quitar);
  },
  async verPasos() {
    await irA("jugadores/invitar/pc");
    for (let i = 0; i < 40 && !(this.detalles && this.detalles.isConnected); i++) await new Promise(ok => setTimeout(ok, 250));          // primero se revisa el router
    if (this.detalles && this.detalles.isConnected) { this.detalles.open = true; this.detalles.scrollIntoView({ block: "start" }); }
  },
  guia() {
    const caja = el("div", { class: "columna" }), pinta = v => {
      this.servicio = v; tabs.marcar(v);
      vaciar(lista, this.pasos(v).map(([titulo, texto, accion], i) => el("li", { class: "paso-tunel" }, el("span", { class: "paso-num", "aria-hidden": "true" }, String(i + 1)),
        el("div", { class: "columna" }, el("b", {}, titulo), el("p", { class: "muted peq" }, texto), accion ? el("div", {}, accion) : null))));
    };
    const tabs = pestanas([["duckdns", "DuckDNS"], ["dynu", "Dynu"]], pinta, "Página para tu nombre fijo", () => "pasosFijo"), lista = el("ol", { class: "pasos-tunel" });
    caja.append(el("p", {}, "Tus amigos escriben siempre el mismo nombre, aunque tu dirección cambie."), tabs, el("div", { id: "pasosFijo", role: "tabpanel" }, lista));
    pinta(this.servicio);
    return caja;
  },
  pasos(servicio) {
    const duck = servicio === "duckdns", abrir = (texto, pagina) => boton(texto, "enlace", "mini gris", () => hacer({ tipo: "abrir_nombre_fijo", pagina }));
    const nombre = el("input", { type: "text", maxlength: "100", placeholder: duck ? "primos.duckdns.org" : "primos.mywire.org", "aria-label": "Tu nombre fijo", spellcheck: "false", autocapitalize: "off" });
    const codigo = el("input", { type: "password", maxlength: "100", placeholder: duck ? "Código largo" : "Contraseña", "aria-label": duck ? "Código largo" : "Contraseña", autocomplete: "off", spellcheck: "false" });
    const guardar = boton("Guardar", "check", "", () => this.guardar(servicio, nombre, codigo, guardar)), pegar = el("div", { class: "fila-tunel" }, nombre, codigo, guardar);
    if (duck) return [
      ["Entra a DuckDNS", "Es gratis. Usa tu cuenta de Google o de GitHub.", abrir("Abrir DuckDNS", "duckdns")],
      ["Crea tu nombre", "Escribe el nombre que quieras y toca add domain."],
      ["Pega aquí tu nombre y el código", "El código largo sale arriba en su página. No se lo enseñes a nadie.", pegar]];
    return [
      ["Crea tu cuenta en Dynu", "Es gratis, con tu correo.", abrir("Abrir Dynu", "dynu")],
      ["Crea tu nombre", "Escribe el nombre que quieras y toca Add.", abrir("Crear el nombre", "dynu_nombre")],
      ["Pon una contraseña solo para esto", "En su página es la que dice IP Update.", abrir("Poner la contraseña", "dynu_clave")],
      ["Pega aquí tu nombre y esa contraseña", "No se la enseñes a nadie.", pegar]];
  },
  async guardar(servicio, nombre, codigo, btn) {
    if (!nombre.value.trim()) return errorCampo(nombre, "Escribe el nombre que creaste.");
    if (!codigo.value.trim()) return errorCampo(codigo, servicio === "duckdns" ? "Pega el código largo." : "Escribe la contraseña.");
    const r = await sinTocar([btn], () => hacer({ tipo: "nombre_fijo", servicio, nombre: nombre.value.trim(), codigo: codigo.value.trim() }));
    if (!r.ok) return;
    codigo.value = "";
    await this.compartir((await Paso.revisar()).fijo); Cambio.cerrar();
    await PAGINAS.invitar.cargar();
  },
  // la entrada la abrio la persona en su router: su direccion no se toca, el nombre se agrega aparte
  async compartir(fijo) {
    const p = await api("/api/proyecto"), dirs = (p.direcciones || []).filter(d => d.nota !== this.nota);
    if (!fijo || dirs.some(d => d.direccion === fijo.nombre) || dirs.length >= 12) return;
    await this.poner(p, [{ para: "Java (por internet)", direccion: fijo.nombre, puerto: puertoJuego() === "25565" ? "" : String(puertoJuego()), nota: this.nota }, ...dirs]);
  },
  async poner(p, direcciones) {
    await api("/api/proyecto/guardar", { nombre: p.nombre, direcciones });
    PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs();
  },
  async quitar() {
    if (!await confirmar("Quitar el nombre fijo", "Tus amigos tendrán que usar otra vez tu dirección de internet.", true)) return;
    if (!(await hacer({ tipo: "nombre_fijo", quitar: true })).ok) return;
    const p = await api("/api/proyecto"), sin = (p.direcciones || []).filter(d => d.nota !== this.nota);
    if (sin.length !== (p.direcciones || []).length) await this.poner(p, sin);
    await PAGINAS.invitar.cargar();
  }
};
