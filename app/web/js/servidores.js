/* Varios servidores en la misma PC: cual esta abierto, abrir otro, crear y borrar */
"use strict";

const SERVIDOR_PRIMERO = "principal";
let servidorVisto = SERVIDOR_PRIMERO;      // el que dice cada respuesta
let servidorAbierto = null;                // el que se ve en pantalla: va en cada peticion, y si desde otra PC abrieron otro no se hace nada
const conServidor = base => base + (servidorVisto === SERVIDOR_PRIMERO ? "" : "/" + servidorVisto);

// desde otra PC se abrio otro servidor: se recarga para no mandar nada al que no es
function otroServidor() {
  if (Servidores.cambiando) return;
  Servidores.volver("Desde otra PC se abrió otro servidor. Ahora ves ese.");
}

const Servidores = {
  lista: [], nombres: {}, clavePC: "", cambiando: false,
  // la pantalla se carga otra vez con el servidor abierto; el aviso sale al terminar
  volver(texto) {
    this.cambiando = true;
    if (texto) sessionStorage.setItem("avisoServidor", texto);
    location.reload();
  },
  // -> true si la PC abierta sabe tener varios (una con un BlockDeck de antes, no)
  async cargar() {
    this.clavePC = claveAbierta ? claveAbierta.split("/")[0] : "";
    try {
      const [r, p] = await Promise.all([api("/api/servidores"), api("/api/proyecto")]);
      this.lista = r.servidores || []; this.nombres = p.nombres || {};
      return this.lista.length > 0;
    } catch { this.lista = []; return false; }
  },
  clave(x) { return this.clavePC + (x.id === SERVIDOR_PRIMERO ? "" : "/" + x.id); },
  nombre(x) { return this.nombres[this.clave(x)] || x.nombre || "Mi servidor"; },
  // al entrar: el boton de arriba dice el nombre si hay varios, y el nombre que le puso otra PC tambien vale aqui
  async alEntrar() {
    const texto = sessionStorage.getItem("avisoServidor");
    if (texto) { sessionStorage.removeItem("avisoServidor"); aviso(texto); }
    if (!await this.cargar()) return;
    const este = this.lista.find(x => x.id === servidorAbierto);
    if (!este) return;
    if (este.nombre && !this.nombres[this.clave(este)]) await this.guardarNombre(este.nombre).catch(() => {});
    if (this.lista.length > 1) vaciar($("#infoConexion"), ico("servidor"), el("span", { "data-no-tr": "" }, this.nombre(este)), ico("abajo"));
  },
  async guardarNombre(nombre) {
    const p = await api("/api/proyecto");
    await api("/api/proyecto/guardar", { nombre, direcciones: p.direcciones || [] });
    this.nombres[claveAbierta] = nombre;
    if (PAGINAS.inicio) { PAGINAS.inicio.p = await api("/api/proyecto"); PAGINAS.inicio.pintarDirs(); }
  },
  // el nombre se cambia en Inicio; aqui solo se le avisa a la PC del servidor, para que las demas PCs lo vean
  avisarNombre(nombre) {
    if (this.lista.length) api("/api/accion", { tipo: "servidor_nombrar", servidor: servidorAbierto, nombre }).then(() => this.alEntrar()).catch(() => {});
  },
  estado(x) {
    const e = !x.instalado ? "Falta crearlo" : x.prendido ? "Prendido" : "Apagado";
    return x.id === servidorAbierto ? tr("Abierto ahora") + " · " + tr(e) : x.pendientes ? tr(e) + " · " + tr("Tiene cambios pendientes") : e;
  },
  fila(x) {
    const abierto = x.id === servidorAbierto;
    const op = el("button", { type: "button", class: "bv-opcion" + (abierto ? " abierto" : ""), disabled: abierto || !puedo("prender") ? "" : null,
      onclick: () => $("#modal").cerrar({ abrir: x.id }) },
      Marca.caja(this.clave(x), "servidor"), el("span", { class: "bv-txt" }, el("b", { "data-no-tr": "" }, this.nombre(x)), el("span", {}, this.estado(x))));
    return el("div", { class: "sel-fila" }, op, abierto && soyDueno() ? botonIco("basura", "gris", `Borrar ${this.nombre(x)}`, () => $("#modal").cerrar({ borrar: x.id })) : null);
  },
  // lo que sale en "Tus servidores" de la PC abierta
  grupo() {
    return [el("h3", { class: "sel-titulo" }, sesionInfo.modo === "local" ? "En esta PC" : crudo(sesionInfo.host)), this.lista.map(x => this.fila(x)),
      soyDueno() ? el("button", { type: "button", class: "bv-opcion", onclick: () => $("#modal").cerrar({ crear: true }) }, el("span", { class: "bv-ico" }, ico("mas")),
        el("span", { class: "bv-txt" }, el("b", {}, "Crear otro servidor"), el("span", {}, "Con su propio mundo, mods y respaldos."))) : null];
  },
  async elegir(e) {
    if (e.abrir) return this.mandar({ tipo: "servidor_abrir", servidor: e.abrir });
    if (e.crear) return this.crearOtro();
    const x = this.lista.find(s => s.id === e.borrar), nombre = this.nombre(x);
    if (!await confirmar(`Borrar ${nombre}`, "Se apaga y se borran su mundo, sus mods y sus ajustes. Antes se guarda un último respaldo.", true, "Borrar servidor")) return undefined;
    aviso("Borrando el servidor. Puede tardar unos minutos.");
    return this.mandar({ tipo: "servidor_borrar", servidor: x.id }, () => Marca.olvidar(this.clave(x)));
  },
  // el de ahora sigue como esta. `paso`: donde empieza el asistente cuando la pantalla se cargue otra vez (crear.js)
  async crearOtro(paso = 1) {
    const nombre = await pedir("Crear otro servidor", "¿Cómo se llama?", "", "Puedes tener los dos prendidos a la vez. Cada uno usa su propia RAM.", "Siguiente");
    if (!nombre) return;
    sessionStorage.setItem("servidorAntes", servidorAbierto);
    sessionStorage.setItem("servidorNuevo", JSON.stringify({ nombre, paso }));
    await this.mandar({ tipo: "servidor_crear", nombre });
    if (!this.cambiando) sessionStorage.removeItem("servidorNuevo");          // no se pudo
  },
  // "Atras" en la primera pantalla de crear: el que estaba abierto antes, o Inicio si no hay otro. El nuevo sigue en la lista: "Falta crearlo"
  async dejarDeCrear() {
    await this.cargar();
    const otros = this.lista.filter(x => x.instalado && x.id !== servidorAbierto);
    const x = otros.find(o => o.id === sessionStorage.getItem("servidorAntes")) || otros[0];
    return x ? this.mandar({ tipo: "servidor_abrir", servidor: x.id }) : irA("inicio");
  },
  async mandar(datos, alTerminar) {
    let r;
    this.cambiando = true;                  // lo que conteste "ya es otro servidor" es por esto
    try { r = await api("/api/accion", datos); } catch (e) { r = { mensaje: e.message }; }
    if (!r.ok) { this.cambiando = false; return r.cancelado ? undefined : aviso(r.mensaje || "No se pudo. Prueba otra vez.", "mal"); }
    if (alTerminar) alTerminar();
    return this.volver(datos.tipo === "servidor_borrar" ? r.mensaje : "");
  },
};
