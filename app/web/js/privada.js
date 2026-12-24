/* Ayudantes -> "Desde otra casa": entrar por una red privada (Tailscale). BlockDeck no la instala ni la toca: solo dice que falta */
"use strict";

const Privada = {
  // la fila de Ayudantes; null si no se puede saber (un BlockDeck de antes)
  async fila() {
    const hay = sesionInfo.agente || estaPCDaCodigos();
    const d = hay ? await api("/api/agente/privada").catch(() => null) : { activa: false };
    if (!d) return null;
    const sw = interruptor(d.activa, { id: "otraCasaSw", onchange: () => this.poner(sw) });
    return el("div", { class: "columna apretada", id: "desdeOtraCasa" },
      control([el("b", {}, "Desde otra casa"), el("span", { class: "muted peq" }, "Por una red privada entre ustedes. Nada queda abierto a internet.")], sw),
      el("div", {}, boton("Cómo se hace", "ayuda", "mini gris", () => this.pasos())),
      d.activa && !d.conectado ? alerta("AVISO", "Falta un paso en la PC del servidor", "Mientras tanto nadie entra desde otra casa.") : null);
  },
  async poner(sw) {
    const activa = sw.checked;
    try {
      if (activa && !sesionInfo.agente && !estaPCDaCodigos()) {          // la primera vez esta PC se prepara
        const r = await prepararEstaPC();
        if (!r || !r.ok) throw new Error((r && r.error) || "No se prendió.");
      }
      const r = await api("/api/agente/privada", { activa });
      if (!r.ok) throw new Error(r.error || "No se pudo. Prueba otra vez.");
      aviso(activa ? "Prendido: ya pueden ayudarte desde otra casa." : "Apagado: nadie entra desde otra casa.");
      if (activa) await this.pasos();
    } catch (e) { sw.checked = !activa; if (e.message !== "Sin sesion") aviso(e.message, "mal"); }
    if (actual === "ayudantes") PAGINAS.ayudantes.cargar();
  },
  abrir: pagina => api("/api/abrir_privada", { pagina }).catch(e => aviso(e.message, "mal")),
  // cada paso: titulo, que hacer, su boton y, si se puede saber, si ya esta
  lista(d) {
    const enlace = (texto, pagina) => boton(texto, "enlace", "mini gris", () => this.abrir(pagina));
    return [
      ["Instala Tailscale en la PC del servidor", "Descárgalo, ábrelo y termina de instalarlo.", enlace("Descargar Tailscale", "bajar"), !!d.instalado],
      ["Entra con tu cuenta", "Abre Tailscale en esa PC y entra. Si no tienes cuenta, ahí mismo la creas.", null, !!d.conectado],
      ["Comparte esa PC con tu ayudante", "En el menú de esa PC toca Share y luego Copy invite link. Mándaselo solo a él: vale una vez, por 30 días.", enlace("Ver mis PCs en Tailscale", "compartir")],
      ["Tu ayudante instala Tailscale y abre ese enlace", "Lo hace en su PC. Compartir así no te deja entrar a la suya."],
      ["Dale una invitación", "En su BlockDeck toca Tengo una invitación y escribe el código.", boton("Agregar otra PC", "mas", "mini", () => $("#modal").cerrar("invitar"))],
    ].map(([titulo, texto, accion, hecho], i) => el("li", { class: "paso-tunel" + (hecho ? " hecho" : "") },
      el("span", { class: "paso-num", "aria-hidden": "true" }, hecho ? ico("check") : String(i + 1)),
      el("div", { class: "columna" }, el("span", { class: "pc-nombre" }, el("b", {}, titulo), hecho === undefined ? null : el("span", { class: "pill " + (hecho ? "ok" : "aviso") }, hecho ? "Listo" : "Falta")),
        hecho ? null : [el("p", { class: "muted peq" }, texto), accion ? el("div", {}, accion) : null])));
  },
  async pasos() {
    const lista = el("ol", { class: "pasos-tunel", id: "pasosOtraCasa" });
    let visto = null, vivo = true;
    const mirar = async () => {
      if (!vivo) return;
      const d = sesionInfo.agente || estaPCDaCodigos() ? await api("/api/agente/privada").catch(() => ({})) : {}, clave = `${d.instalado}|${d.conectado}`;
      if (clave !== visto) { visto = clave; vaciar(lista, this.lista(d)); }
      this.reloj = setTimeout(mirar, 5000);
    };
    clearTimeout(this.reloj);
    await mirar();
    const que = await modal([orbe("red"), "Ayudar desde otra casa"], lista, [{ texto: "Cerrar", clase: "gris", valor: null }]);
    vivo = false; clearTimeout(this.reloj);
    if (que === "invitar") await agregarOtraPC(() => { if (actual === "ayudantes") PAGINAS.ayudantes.cargar(); });
  },
  // para quien ayuda, donde se escribe el codigo
  ayuda: () => { const a = ayudaQ("¿El servidor está en otra casa?", "Instala Tailscale en esta PC y abre el enlace que te mandó el dueño. Después escribe aquí el código."); a.append(boton("Descargar Tailscale", "enlace", "mini gris", () => Privada.abrir("bajar"))); return a; }
};
