/* Lo del servidor dentro de Ajustes: su version, su memoria, sus horarios, como se ve y su PC. En que grupo va cada cosa: mapa.js */
"use strict";

const MINUTOS_DORMIR = [5, 10, 15, 30, 60];
const ESTADOS_DORMIDO = { despierto: ["ok", "Despierto"], durmiendo: ["dormido", "Durmiendo"],
  despertando: ["aviso", "Despertando..."], apagado: ["gris", "Apagado"], desconocido: ["gris", "No se sabe"] };
const PiezasServidor = {
  piezasServidor() {
    const caja = () => el("div", { class: "columna" }, el("p", { class: "muted" }, "Revisando...")), nota = t => el("p", { class: "muted peq" }, t);
    this.ram = caja(); this.loader = caja(); this.cajaPc = caja(); this.cajaDormido = caja();
    this.nombreMsg = el("input", { type: "text", maxlength: "24", "aria-label": "Nombre en los mensajes del chat" });
    this.nombreMsg.addEventListener("keydown", e => { if (e.key === "Enter") this.guardarNombre(); });
    this.iconoImg = el("img", { alt: "", width: 48, height: 48 }); this.colorServidor = el("div", { class: "ajustes-rejilla" });
    this.mensaje = new EditorAjustes(this, k => k === "motd"); this.distancias = new EditorAjustes(this, k => DISTANCIAS.includes(k));
    return {
      version: { clase: "solo-dueno", nodos: [this.ahora = el("p", { class: "muted" }), el("div", { class: "ajustes-rejilla" },
          botonGrande("reiniciar", "Cambiar la versión", "Otra versión de Minecraft u otro tipo", "", () => CambioVersion.abrir(PAGINAS.instalar)),
          botonGrande("mas", "Crear otro servidor", "Normal, con plugins o con mods", "", () => this.crearOtro(1)),
          botonGrande("cubo", "Crear uno con un modpack", "Muchos mods ya juntos", "", () => this.crearOtro(3)),
          botonGrande("carpeta", "Traer uno que ya tengo", "Una carpeta de servidor o un mundo en zip", "solo-aqui", () => this.crearOtro(4))),
        nota("El que ya tienes no se borra.")], cargar: () => this.pintarVersion() },
      loader: { titulo: "Fabric Loader", clase: "solo-dueno", avanzada: true, nodos: this.loader, cargar: () => this.cargarLoader() },
      ram: { titulo: "Memoria RAM", clase: "solo-dueno", nodos: [alerta("INFO", "Este cambio reinicia el servidor", "Tú eliges: ahora, cuando no haya nadie o más tarde."), this.ram], cargar: () => this.cargarRam() },
      distancias: { titulo: "Hasta dónde se ve", clase: "pide-ajustes", avanzada: true, nodos: [this.distancias.caja, nota("Menos distancia es menos trabajo para la PC.")], cargar: () => this.distancias.cargar() },
      rendimiento: { titulo: "Cómo va la PC, a fondo", clase: "pide-revisar", avanzada: true, nodos: $("#pag-rendimiento"), cargar: () => PAGINAS.rendimiento.pausado ? null : PAGINAS.rendimiento.cargar(), cada: () => PAGINAS.rendimiento.cada() },
      horarios: { titulo: "Horarios", nodos: Horarios.panel(), cargar: () => Horarios.cargar() },
      dormido: { titulo: "Servidor dormido", clase: "pide-horarios", nodos: this.cajaDormido, cargar: () => this.cargarDormido() },
      identidad: { titulo: "En la lista de servidores", clase: "pide-ajustes", nodos: [el("div", { class: "fila-icono" }, el("span", { class: "icono-servidor" }, this.iconoImg),
          el("div", { class: "fila-item-txt" }, el("b", {}, "Imagen del servidor"), el("span", { class: "muted peq" }, "Sale junto al nombre en la lista de servidores.")),
          el("span", { class: "espacio" }), boton("Cambiar imagen", "pincel", "mini gris", () => this.cambiarIcono())), this.colorServidor, this.mensaje.caja], cargar: () => this.cargarIdentidad() },
      chat: { titulo: "En el chat", clase: "solo-dueno", nodos: [el("div", { class: "ajustes-rejilla" }, control("Nombre en el chat", this.nombreMsg)),
          nota("Así sales en el chat cuando mandas mensajes desde aquí."), pie(boton("Guardar", "check", "", () => this.guardarNombre()))], cargar: () => this.cargarNombre() },
      pc: { titulo: "Prender y dormir", clase: "solo-dueno solo-windows", nodos: this.cajaPc, cargar: () => this.cargarPc() },
      energia: { titulo: "Energía", clase: "solo-dueno solo-linux", nodos: [el("div", { class: "ajustes-rejilla" },
          botonGrande("reiniciar", "Reiniciar la PC", "Unos 2 minutos sin servidor", "", () => energiaPC("reboot")),
          botonGrande("energia", "Apagar la PC", "El servidor deja de funcionar", "peligro", () => energiaPC("poweroff"))), nota("Antes se avisa en el chat y el mundo se guarda solo.")] },
      password: { titulo: "Contraseña de la PC", clase: "solo-dueno solo-linux", nodos: this.cajaPw() },
      todos: { clase: "solo-dueno", avanzada: true, nodos: TodosLosAjustes.panel(this), cargar: () => TodosLosAjustes.cargar() },
      archivos: { clase: "solo-dueno", avanzada: true, nodos: Archivos.panel(), cargar: () => Archivos.cargar() }
    };
  },
  // 1: que quieres jugar, 3: elegir el modpack, 4: traer lo que ya tienes (crear.js)
  async crearOtro(paso) {
    if (await Servidores.cargar() && Servidores.lista.some(x => x.id === servidorAbierto && x.instalado)) return Servidores.crearOtro(paso);
    const p = PAGINAS.instalar;          // el primero, o una PC con un BlockDeck que solo sabe tener uno
    if (p.sel.cambio) p.olvidar();
    irA("instalar");
    if (paso === 1) return;
    await p.cargar();
    if (p.vista !== "asistente") return;
    if (paso === 3) p.elegir(PARA_JUGAR.find(j => j.id === "modpack")); else p.ir(paso);
  },
  pintarVersion() {
    const e = ultimoEstado || {}, v = ((e.minecraft || {}).estado || {}).version;
    vaciar(this.ahora, v ? ["Versión de ahora: ", el("b", { "data-no-tr": "" }, v)] : null);
  },
  async cargarNombre() {
    try { const s = await api("/api/sesion"); if (document.activeElement !== this.nombreMsg) this.nombreMsg.value = s.nombre_mensajes || ""; } catch { /* se queda como estaba */ }
  },
  async cargarIdentidad() {
    vaciar(this.colorServidor, Marca.selector());
    Marca.traerImagen().then(url => { for (const i of [this.iconoImg, this.mensaje.imagen]) if (url) i.src = url; else i.removeAttribute("src"); }).catch(() => {});
    await this.mensaje.cargar();
  },
  async guardarNombre() {
    const v = this.nombreMsg.value.trim();
    if (!v) return errorCampo(this.nombreMsg, "Escribe un nombre.");
    await hacer({ tipo: "nombre_mensajes", valor: v }, "Nombre guardado.");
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
      pie(boton("Usar lo recomendado", null, "gris", () => { this.ultimoMb = m.recomendado_mb; poner(m.recomendado_mb); }), this.btnRam));
    this.ultimoMb = actual; poner(Math.min(actual, m.maximo_mb));
  },
  async cambiarIcono() {
    const png = await elegirImagen();
    if (png) await (png === "archivo" ? this.fotoComoIcono() : this.ponerIcono(png));
  },
  ponerIcono(png) {
    return cambioConReinicio(this, "Cambiar imagen del servidor", "La imagen nueva saldrá en la lista de servidores.", "Cambiando la imagen...", { tipo: "icono_servidor", png });
  },
  async fotoComoIcono() {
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
    await this.ponerIcono(b64);
  },
  async cargarLoader() {
    let l; try { l = await api("/api/loader", {}); } catch (e) { return vaciar(this.loader, noCargo("No se pudo revisar Fabric Loader", e.message, () => this.cargarLoader())); }
    if (!l.actual && !l.ultima) { this.lista.loader.nodo.classList.add("oculto"); return this.repasar(); }      // este servidor no usa Fabric
    vaciar(this.loader, el("div", { class: "ajustes-rejilla" },
        control("Versión instalada", el("span", { class: "ctl-dato" }, l.actual || "no se pudo leer"), "div"),
        control("Última versión", el("span", { class: "ctl-dato" }, l.ultima || "no se pudo revisar"), "div")),
      l.desactualizado ? el("div", { class: "columna" },
        alerta("AVISO", "Hay una versión más nueva", "Algunos mods nuevos (por ejemplo VeinMiner) no funcionan con la vieja. Si el servidor no prende con la nueva, vuelve solo a la anterior."),
        pie(boton(`Actualizar a ${l.ultima}`, "descarga", "", () =>
          cambioConReinicio(this, "Actualizar Fabric Loader", `Fabric Loader pasará de ${l.actual} a ${l.ultima}. Tus mods y mundos no se tocan.`,
            "Actualizando Fabric Loader...", { tipo: "loader_actualizar", version: l.ultima }))))
      : el("p", { class: "muted peq" }, l.actual && l.ultima ? "Está al día." : ""));
  },
  async cargarPc() {
    let d;
    try { d = await api("/api/windows"); }
    catch (e) { return vaciar(this.cajaPc, noCargo("No se pudo revisar esta PC", e.message, () => this.cargarPc())); }
    if (this.cajaPc.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return;
    const o = d.opciones || {}, fw = d.firewall || {};
    const opcion = (clave, titulo, texto, soloAlla) => {
      if (soloAlla) return el("div", { class: "opcion-pc" }, control(titulo, el("span", { class: "ctl-dato" }, "Hazlo en la PC del servidor"), "div"), el("p", { class: "muted peq" }, texto));
      const sw = interruptor(o[clave], { "aria-label": titulo });
      sw.addEventListener("change", async () => {
        if (clave === "sin_sesion") aviso("Windows te va a pedir permiso: toca \"Sí\".");
        const r = await sinTocar([sw], () => hacer({ tipo: "opciones_windows", cambios: { [clave]: sw.checked } }, "Guardado."));
        if (!r.ok) sw.checked = !!o[clave];
      });
      return el("div", { class: "opcion-pc" }, control(titulo, sw), el("p", { class: "muted peq" }, texto));
    };
    vaciar(this.cajaPc,
      opcion("inicio", "Prender junto con Windows", "Cuando prendes la PC y entras a tu usuario, el servidor se prende solo, sin abrir BlockDeck."),
      opcion("sin_sesion", "Prender sin entrar a tu usuario", "El servidor se prende al prender la PC, antes de poner tu contraseña. Sirve si se va la luz y no estás. Windows pide permiso una vez.",
        !!sesionInfo.agente && sesionInfo.agente.id !== "local"),
      opcion("encerrado", "Encerrar Minecraft", o.encerrado && d.encierro && !d.encierro.ok ? d.encierro.detalle : "Minecraft y sus mods no pueden leer tus archivos. Se aplica al reiniciar el servidor."),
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
        ? "El vigilante de BlockDeck está activo: si el servidor se cae, lo vuelve a prender aunque cierres esta ventana."
        : "El vigilante de BlockDeck se activa en cuanto haya un servidor creado."));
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
      const r = await sinTocar([sw, sel], () => hacer({ tipo: "despertador", activo: sw.checked, minutos: Number(sel.value), idioma: IDIOMAS.actual },
        sw.checked ? `Servidor dormido activado (${sel.value} minutos).` : "Servidor dormido desactivado."));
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
  cajaPw() {
    this.pw1 = el("input", { type: "password", autocomplete: "off" }); this.pw2 = el("input", { type: "password", autocomplete: "off" });
    return [el("label", { class: "campo" }, el("span", {}, "Contraseña nueva (mínimo 10 caracteres)"), this.pw1),
      el("label", { class: "campo" }, el("span", {}, "Repítela"), this.pw2),
      el("p", { class: "muted peq" }, "Una frase de 4 palabras es fácil de recordar y difícil de adivinar."),
      pie(boton("Cambiar contraseña", "candado", "", () => this.cambiarPw()))];
  },
  async cambiarPw() {
    if (this.pw1.value.length < 10) return errorCampo(this.pw1, "Escribe una contraseña de 10 caracteres o más.");
    if (this.pw1.value !== this.pw2.value) return errorCampo(this.pw2, "Las dos contraseñas no coinciden. Escríbelas otra vez.");
    if (!await confirmar("Cambiar contraseña", "La próxima vez entras con la contraseña nueva.")) return;
    const r = await hacer({ tipo: "password", nueva: this.pw1.value }, "Contraseña cambiada. Guárdala en un lugar seguro.");
    if (r.ok) { this.pw1.value = this.pw2.value = ""; }
  }
};

// ------------------------------------------------------------ energia de la PC del servidor
const NOTA_PRENDER = "A distancia solo prende si está conectada por cable y tiene \"Wake on LAN\" activado en la BIOS. Por WiFi casi nunca funciona.";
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
