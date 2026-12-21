/* Contenido: Mods (o Plugins, ver mods.js), Modpacks y Texturas en pestanas */
"use strict";

definir("contenido", {
  ...paginaPestanas([["mods", "Mods"], ["modpacks", "Modpacks"], ["texturas", "Texturas"]], "Tipo de contenido"),
  alCrear() { if (PAGINAS.mods.t) PAGINAS.mods.nombrar(); }
});

// el modpack que tiene este servidor, y crear uno con otro
definir("modpacks", {
  cada: null,
  crear(r) {
    this.puesto = el("div", { class: "columna" });
    vaciar(r, el("section", { class: "tarjeta" }, h3(0, 0, "En este servidor"), this.puesto),
      el("section", { class: "tarjeta" }, h3(0, 0, "Jugar un modpack"), el("p", { class: "muted" }, "Un modpack trae muchos mods ya juntos, con su versión de Minecraft. Se juega en un servidor nuevo: el que ya tienes se guarda aparte."),
        pie(boton("Elegir un modpack", "buscar", "solo-dueno", () => PAGINAS.servidor.crearOtro(3)))));
  },
  async cargar() {
    let d;
    try { d = await api("/api/para_jugar", {}); } catch (e) { return vaciar(this.puesto, noCargo("No se pudo revisar", e.message, () => this.cargar())); }
    vaciar(this.puesto, d.modpack ? el("div", { class: "lista-dirs" }, ParaJugar.fila(d.modpack.nombre, d.modpack.version, d.modpack.slug && ParaJugar.enlace("modpack", d.modpack.slug)))
      : el("p", { class: "muted" }, "Este servidor no usa un modpack."));
  }
});
