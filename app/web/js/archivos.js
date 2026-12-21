/* Servidor, Archivos (solo experto y solo del dueño): los de configuracion de la carpeta del servidor, para cambiarlos a mano.
   Cuales se pueden abrir, las contraseñas tapadas y las copias para deshacer son cosa de minipc/archivos.py */
"use strict";

const MAX_FILAS_ARCHIVOS = 100;
const Archivos = {
  todos: [], abierto: null,
  panel() {
    this.q = el("input", { type: "search", placeholder: "Buscar un archivo", "aria-label": "Buscar un archivo", spellcheck: "false" });
    this.q.addEventListener("input", () => this.filtrar());
    this.filas = el("div", { class: "lista-filas" }); this.nota = el("p", { class: "muted peq", role: "status" });
    this.lista = el("div", { class: "columna" },
      el("p", { class: "muted" }, "Un cambio mal hecho puede hacer que el servidor no prenda. Cada vez que guardas queda una copia para deshacerlo."),
      el("div", { class: "buscador-fila" }, el("label", { class: "buscador-caja" }, ico("buscar"), this.q)), this.filas, this.nota);
    this.texto = el("textarea", { class: "mono editor-archivo", wrap: "off", spellcheck: "false", autocapitalize: "off", "aria-label": "Texto del archivo", "data-no-tr": "" });
    this.texto.addEventListener("input", () => this.marcar());
    this.nombre = el("b", { "data-no-tr": "", class: "editor-nombre" }); this.avisos = el("div", { class: "columna" });
    this.guardarBtn = boton("Guardar", "guardar", "", () => this.guardar());
    this.deshacerBtn = boton("Deshacer lo último", "deshacer", "gris", () => this.deshacer());
    this.editor = el("div", { class: "columna oculto" },
      el("div", { class: "fila-enlace" }, boton("Todos los archivos", "volver", "gris mini", () => this.cerrar()), this.nombre),
      this.avisos, this.texto, pie(this.deshacerBtn, this.guardarBtn));
    return [this.lista, this.editor];
  },
  async cargar() {
    let r;
    try { r = await api("/api/archivos", {}); }
    catch (e) { vaciar(this.nota); return vaciar(this.filas, noCargo("No se pudieron leer los archivos", e.message, () => this.cargar())); }
    this.todos = r.archivos;
    this.filtrar();
  },
  filtrar() {
    const palabras = this.q.value.toLowerCase().split(/\s+/).filter(Boolean), hay = this.todos.filter(a => palabras.every(p => a.ruta.toLowerCase().includes(p)));
    vaciar(this.filas, hay.slice(0, MAX_FILAS_ARCHIVOS).map(a => this.fila(a)));
    vaciar(this.nota, !hay.length ? "Ningún archivo se llama así." : hay.length > MAX_FILAS_ARCHIVOS ? `Se ven ${MAX_FILAS_ARCHIVOS} de ${hay.length}. Escribe para encontrar los demás.` : null);
  },
  fila(a) {
    const corte = a.ruta.lastIndexOf("/");
    return el("div", { class: "fila-item" }, el("div", { class: "fila-item-txt" }, el("span", { "data-no-tr": "", class: "editor-nombre" }, a.ruta.slice(corte + 1)), corte > 0 ? crudo(a.ruta.slice(0, corte), "muted peq") : null),
      el("span", { class: "muted peq fila-item-tam" }, `${Math.max(1, Math.round(a.bytes / 1024))} KB`),
      boton("Abrir", "lapiz", "mini gris", () => this.abrir(a.ruta)));
  },
  async abrir(ruta) {
    let d;
    try { d = await api("/api/archivos/leer", { ruta }); } catch (e) { return aviso(e.message, "mal"); }
    this.pintar(d);
    ponerFoco(this.texto);
    this.texto.setSelectionRange(0, 0);
  },
  pintar(d) {
    this.abierto = d; this.nombre.textContent = d.ruta; this.texto.value = d.texto; this.texto.scrollTop = 0;
    this.lista.classList.add("oculto"); this.editor.classList.remove("oculto");
    vaciar(this.avisos, d.nota === "listas" ? alerta("INFO", "Mejor cámbialo en Jugadores", "Con el servidor prendido, Minecraft puede borrar lo que cambies aquí.") : null,
      d.tapados ? el("p", { class: "muted peq" }, "Las contraseñas salen tapadas con puntos. Si no las tocas, se quedan como están.") : null);
    this.marcar();
  },
  cambio() { return !!this.abierto && this.texto.value !== this.abierto.texto; },
  marcar() {
    this.guardarBtn.disabled = !this.cambio();
    this.deshacerBtn.disabled = this.cambio() || !this.abierto.copias;
  },
  async cerrar() {
    if (this.cambio() && !await confirmar("Salir sin guardar", "Lo que escribiste en este archivo se pierde.", true)) return;
    const ruta = this.abierto.ruta;
    this.abierto = null; this.texto.value = "";
    this.editor.classList.add("oculto"); this.lista.classList.remove("oculto");
    await this.cargar();
    const fila = [...this.filas.children].find(f => f.textContent.includes(ruta.split("/").pop()));
    ponerFoco(fila ? $("button", fila) : this.q);
  },
  // `datos`: la accion. Si sale mal (mal escrito, o cambio mientras tanto) lo escrito se queda en la pantalla
  async pedir(datos) {
    const { ruta, huella } = this.abierto, controles = [this.texto, this.guardarBtn, this.deshacerBtn];
    let nuevo = null;
    await sinTocar(controles, async () => {
      try {
        const r = await api("/api/accion", { ...datos, ruta, huella });
        aviso(r.mensaje);
        nuevo = await api("/api/archivos/leer", { ruta });
      } catch (e) { vaciar(this.avisos, alerta("AVISO", "No se guardó", textoError(e.message))); this.avisos.scrollIntoView({ block: "nearest" }); }
    });
    if (nuevo) { const arriba = this.texto.scrollTop; this.pintar(nuevo); this.texto.scrollTop = arriba; this.avisos.append(this.falta()); }
    this.marcar();
  },
  falta() {
    const prendido = !!(((ultimoEstado || {}).minecraft || {}).estado || {}).en_linea;
    return prendido ? alerta("INFO", "Falta reiniciar el servidor", "El cambio se nota cuando vuelva a prender.", boton("Reiniciar", "reiniciar", "mini gris", () => servicio("minecraft", "restart")))
      : alerta("INFO", "Se nota al prender el servidor");
  },
  guardar() { return this.pedir({ tipo: "archivo_guardar", texto: this.texto.value }); },
  async deshacer() {
    if (await confirmar("Deshacer el último cambio", "El archivo vuelve a como estaba antes de la última vez que lo guardaste aquí.", false, "Deshacer")) await this.pedir({ tipo: "archivo_deshacer" });
  }
};
