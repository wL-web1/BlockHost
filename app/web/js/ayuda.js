/* Ayuda: un buscador y una lista de temas; cada tema se abre en su propia pagina, con sus pasos y su boton */
"use strict";

definir("ayuda", {
  cada: null,
  cargar() { this.abrirGuia.classList.toggle("oculto", !infoLogin.guia); },       // solo si ya esta publicada en algun lado
  // primero se ve, y luego se guarda o se copia ese mismo texto
  async reportar() {
    aviso("Armando el reporte...");
    let r;
    try { r = await api("/api/reporte", {}); } catch (e) { return aviso(e.message, "mal"); }
    if (!r.ok) return aviso(r.error || "No se pudo armar el reporte.", "mal");
    const que = await modal([orbe("registro"), "Reportar un problema"], el("div", { class: "columna" },
      el("p", { class: "muted peq" }, "Esto es todo lo que lleva el archivo. No se manda a nadie: tú lo compartes."),
      el("pre", { class: "registro-diag", "data-no-tr": "", tabindex: "0", role: "group", "aria-label": "Reporte" }, r.texto)),
      [{ texto: "Cerrar", clase: "gris", valor: null }, { texto: "Copiar", clase: "gris", icono: "copiar", valor: "copiar" },
        { texto: "Guardar archivo", icono: "descarga", valor: "guardar" }]);
    if (que === "copiar") return alPortapapeles(r.texto, "Copiado. Pégalo donde pidas ayuda.");
    if (que !== "guardar") return;
    const g = await api("/api/reporte", { guardar: true }).catch(e => ({ error: e.message }));
    if (!g.ok) return aviso(g.error || "No se pudo guardar el reporte.", "mal");
    modal([orbe("check", "verde"), "Reporte guardado"], el("div", { class: "columna" }, el("p", {}, "Está en tu carpeta de Descargas:"), crudo(g.ruta, "codigo-ruta")), [{ texto: "Cerrar" }]);
  },
  crear(r) {
    this.q = el("input", { type: "search", placeholder: "¿Qué te pasa? Por ejemplo: no entra", "aria-label": "Buscar en la ayuda", maxlength: "60", spellcheck: "false" });
    this.q.addEventListener("input", () => this.filtrar());
    this.abrirGuia = boton("Abrir la guía", "enlace", "gris oculto", () => api("/api/abrir_guia", { idioma: IDIOMAS.actual })
      .then(x => x.ok ? aviso("Abriendo la guía...") : aviso(x.error, "mal")).catch(e => aviso(e.message, "mal")));
    this.abrirGuia.id = "abrirGuia";
    this.filas = this.temas().map(t => ({ ...t, fila: el("button", { type: "button", class: "categoria", "data-tema": t.id, onclick: () => this.abrir(t.id) },
      el("span", { class: "categoria-ico" }, ico(t.icono)), el("span", { class: "categoria-txt" }, el("b", {}, t.titulo), el("span", {}, t.resumen)), ico("flecha", "categoria-flecha")) }));
    this.nada = el("div", { class: "oculto" });
    this.lista = el("div", { class: "columna panel-ayuda" }, el("div", { class: "buscar-ayuda" }, this.q, boton("Ver el recorrido", "play", "gris", () => Recorrido.empezar()), this.abrirGuia),
      el("div", { class: "categorias", id: "temasAyuda" }, this.filas.map(t => t.fila)), this.nada);
    this.titulo = el("h2", { class: "sub-titulo" });
    this.cuerpo = el("section", { class: "tarjeta tema-ayuda", id: "temaAyuda" });
    this.vista = el("div", { class: "vista-cat oculto" }, el("div", { class: "sub-cab" }, boton("Volver", "volver", "gris", () => this.abrir(null)), this.titulo), this.cuerpo);
    vaciar(r, this.lista, this.vista);
    if (!this.escuchaEsc) {             // crear otra vez no suma otro: se escucha una sola vez
      this.escuchaEsc = true;
      document.addEventListener("keydown", ev => {
        if (ev.key === "Escape" && actual === "ayuda" && this.tema && $("#cubiertaModal").classList.contains("oculto")) { this.abrir(null); ev.preventDefault(); }
      });
    }
  },
  abrir(id, sinFoco) {
    const antes = this.tema, t = this.filas.find(x => x.id === id);
    this.tema = t ? id : null;
    this.lista.classList.toggle("oculto", !!t); this.vista.classList.toggle("oculto", !t);
    $(".contenido").scrollTop = 0;
    if (t) { this.titulo.textContent = tr(t.titulo); vaciar(this.cuerpo, t.cuerpo(), pie(...t.botones().filter(Boolean))); }
    if (sinFoco) return;
    animarEntrada(t ? this.vista : this.lista, t ? "entra-der" : "entra-izq");
    const donde = t ? this.vista.querySelector(".sub-cab .btn") : (this.filas.find(x => x.id === antes) || {}).fila;
    if (donde) donde.focus();
  },
  // cada palabra que escribio tiene que estar en el tema: en su titulo, su resumen, sus pasos o sus otras formas de decirlo
  filtrar() {
    const simple = x => x.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(), palabras = simple(this.q.value).split(/[^\p{L}\p{N}]+/u).filter(p => p.length > 1);
    let quedan = 0;
    for (const t of this.filas) {
      const texto = simple(t.fila.textContent + " " + t.cuerpo().textContent + " " + tr(t.claves || ""));
      const si = palabras.every(p => texto.includes(p));
      t.fila.classList.toggle("oculto", !si); quedan += si;
    }
    this.nada.classList.toggle("oculto", quedan > 0);
    if (!quedan) vaciar(this.nada, vacioBonito("letrero", "Nada con esas palabras", "Prueba con otra, o arma un reporte para que alguien te ayude.",
      boton("Ver todos los temas", "lista", "mini", () => { this.q.value = ""; this.filtrar(); this.q.focus(); })));
    decir(quedan ? `Temas: ${quedan}` : "Nada con esas palabras");
  },
  temas() {
    const ini = () => PAGINAS.inicio, texto = t => el("p", { class: "muted" }, t);
    const pasos = (...t) => el("ol", { class: "ayuda-pasos" }, t.map(x => el("li", {}, x)));
    const revisa = (...t) => el("ul", { class: "ayuda-revisar" }, t.map(x => el("li", {}, ico("check"), el("span", {}, x))));
    const opcion = (icono, titulo, detalle, fn) => el("button", { type: "button", class: "opcion", onclick: fn },
      orbe(icono, "", true), el("div", {}, el("b", {}, titulo), el("span", {}, detalle)), ico("flecha", "opcion-flecha"));
    const reportar = clase => boton("Reportar un problema", "registro", clase, () => this.reportar());
    return [
      { id: "empezar", icono: "play", titulo: "¿Cómo empiezo?", resumen: "Crear un servidor o usar uno que ya tienes", claves: "nuevo instalar primera vez",
        cuerpo: () => el("div", { class: "opciones" },
          opcion("monitor", "Crear un servidor en esta PC", "Windows o Linux. Te guía paso a paso.", () => irA("instalar")),
          opcion("pcs", "El servidor está en otra PC", "Abre BlockDeck allá y escribe aquí su código.", () => cambiarServidor()),
          opcion("red", "Ya tengo un servidor Linux", "Entra con su IP, usuario y contraseña.", () => cambiarServidor())),
        botones: () => [boton("Mostrar primeros pasos", "lista", "gris", () => Guia.mostrarPasos())] },
      { id: "no-prende", icono: "energia", titulo: "El servidor no prende", resumen: "BlockDeck busca la causa y la arregla", claves: "no abre se cierra se apaga falla",
        cuerpo: () => pasos("Toca Buscar problemas.", "Sigue el botón de la tarjeta Qué pasó.", "¿No se arregla? Copia el informe y pide ayuda."),
        botones: () => [reportar("gris"), boton("Buscar problemas", "seguridad", "", () => { irA("inicio"); ini().revisar(true).then(() => Guia.verTarjeta(ini().diag)); })] },
      { id: "amigo", icono: "usuario", titulo: "Mi amigo no puede entrar", resumen: "Escribe su nombre y sale la causa", claves: "no deja conectar lista blanca",
        cuerpo: () => el("div", { class: "columna" }, texto("Revisa esto. Si no aparece la causa, BlockDeck la busca con el nombre de tu amigo."),
          revisa("El servidor está prendido.", "Su nombre está en la lista blanca, escrito igual.", "Usa la dirección correcta: en PC una, en celular o consola otra.",
            "Tiene la misma versión de Minecraft.", "Si dice \"No se pudo verificar la cuenta\", que espere y reintente.")),
        botones: () => [boton("Ver la lista blanca", "lista", "gris", () => irASub("jugadores", "lista")), boton("Buscar la causa", "buscar", "", () => irA("invitar"))] },
      { id: "internet", icono: "red", titulo: "¿Cómo entran desde otra casa?", resumen: "Con tu router o con un túnel gratis", claves: "internet lejos playit puerto dirección",
        cuerpo: () => pasos("Abre Invitar amigos.", "Toca Abrir la entrada. Si tu router no puede, sigue los pasos del túnel.", "Copia la invitación y mándasela a tu amigo."),
        botones: () => [boton("Invitar amigos", "jugadores", "", () => irA("invitar"))] },
      { id: "celular", icono: "juego", titulo: "¿Cómo entran desde celular o consola?", resumen: "Xbox, PlayStation, Switch, Android e iPhone", claves: "bedrock teléfono geyser",
        cuerpo: () => pasos("Activa Consola y celular. Se hace una vez.", "Tu amigo escanea el código QR, o escribe la dirección y el puerto.", "Entra con su cuenta de Xbox. No compra Minecraft Java."),
        botones: () => [boton("Invitar en celular", "juego", "", () => irA("invitar/celular"))] },
      { id: "mod", icono: "cubo", titulo: "Un mod rompió el servidor", resumen: "Se deshace solo o lo desactivas tú", claves: "plugin choca falla",
        cuerpo: () => texto("Si el servidor no prende después de un cambio de mods, BlockDeck lo deshace solo. También puedes desactivar el mod tú mismo."),
        botones: () => [boton("Ir a Mods", "cubo", "", () => irASub("contenido", "mods"))] },
      { id: "volver", icono: "historial", titulo: "Quiero volver atrás", resumen: "Vuelve al mundo de otro día", claves: "respaldo restaurar borré perdí",
        cuerpo: () => pasos("Abre Respaldos.", "Elige el día y toca Restaurar.", "El mundo actual se guarda aparte, por si acaso."),
        botones: () => [boton("Ir a Respaldos", "guardar", "", () => irA("deshacer"))] },
      { id: "version", icono: "reiniciar", titulo: "¿Cómo cambio la versión?", resumen: "Otra versión de Minecraft u otro tipo", claves: "actualizar paper fabric vanilla forge",
        cuerpo: () => pasos("Abre Cambiar la versión.", "Elige el tipo y la versión.", "BlockDeck hace un respaldo antes, y tu mundo se queda."),
        botones: () => [boton("Cambiar la versión", "reiniciar", "solo-dueno", () => CambioVersion.abrir(PAGINAS.instalar))] },
      { id: "ayudante", icono: "llave", titulo: "Quiero que alguien me ayude", resumen: "Dale permiso en el juego o desde otra PC", claves: "administrar operador moderador comandos",
        cuerpo: () => pasos("Abre Ayudantes.", "Toca Invitar a alguien a ayudar.", "Elige si ayuda dentro del juego o desde otra PC de tu casa."),
        botones: () => [boton("Invitar a alguien a ayudar", "llave", "solo-dueno", () => { irA("ayudantes"); invitarAyudante(); })] },
      { id: "reporte", icono: "registro", titulo: "Quiero pedir ayuda", resumen: "Arma un archivo para quien te ayuda", claves: "reporte informe soporte problema",
        cuerpo: () => texto("El archivo lleva lo que hace falta para ayudarte. Sin IPs, nombres, carpetas ni contraseñas, y tú decides a quién dárselo."),
        botones: () => [reportar("")] },
    ];
  }
});
