/* Contenido: Mods (o Plugins, ver mods.js), Texturas y Mundos en pestanas */
"use strict";

const TABS_CONTENIDO = ["mods", "texturas", "mundos"];
definir("contenido", {
  cada: null, tab: "mods",
  crear(r) {
    this.tabs = pestanas([["mods", "Mods"], ["texturas", "Texturas"], ["mundos", "Mundos"]], v => this.abrir(v), "Tipo de contenido", v => "pag-" + v);
    r.prepend(barraPag(this.tabs));
    if (PAGINAS.mods.t) PAGINAS.mods.nombrar();
    this.abrir(sessionStorage.getItem("pestanaContenido") || "mods", true);
  },
  abrir(v, sinCargar) {
    if (!TABS_CONTENIDO.includes(v)) v = "mods";
    const cambio = this.tab !== v; this.tab = v;
    sessionStorage.setItem("pestanaContenido", v);
    this.tabs.marcar(v);
    for (const k of TABS_CONTENIDO) $("#pag-" + k).classList.toggle("visible", k === v);
    if (!sinCargar && cambio && actual === "contenido") programar();
  },
  cargar() { return PAGINAS[this.tab].cargar(); }
});
