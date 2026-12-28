/* Inicio > Cómo entrar: la direccion que se comparte y si tus amigos ya pueden entrar. "Ya pueden" solo sale cuando una prueba contesto. */
"use strict";

const ENTRAN_CADA_MS = 600000, ENTRAN_OTRA_VEZ_MS = 60000;          // si contesto se repite cada 10 minutos; si no, cada minuto
const Entran = {
  // resultado: "si", "no" o null (no se sabe) de la direccion `clave`
  clave: null, resultado: null, hora: 0, probando: false,
  // la de internet para Java; si no hay, otra de internet; si no, la de casa
  principal(lista) { return lista.find(d => esDirInternet(d) && !esBedrock(d)) || lista.find(esDirInternet) || lista[0]; },
  dice(st, d) {
    if (!["linea", "lento"].includes(st)) return st === "durmiendo" ? ["dormido", "Se prende solo cuando alguien intenta entrar"] : ["gris", "Prende el servidor para que entren"];
    if (!esDirInternet(d)) return ["aviso", "Por ahora solo entran desde tu casa", "Abrirlo a tus amigos"];
    if (this.resultado === "si") return ["ok", "Tus amigos ya pueden entrar"];
    if (this.resultado === "no") return ["critico", "Tus amigos no pueden entrar", "Arreglar"];
    return this.probando ? ["gris", "Probando si pueden entrar..."] : ["gris", "Falta probar si pueden entrar", "Probar"];
  },
  // la del tunel la prueba la PC del servidor. La del router solo se puede probar desde internet, y eso pide el permiso del dueño (afuera.js)
  async preguntar(d) {
    if (d.nota !== Paso.nota) {
      const r = await api("/api/tunel/probar", { direccion: d.direccion, puerto: String(d.puerto || ""), bedrock: esBedrock(d) });
      return r.contesta ? "si" : r.dudoso ? null : "no";
    }
    if (!soyDueno() || !(await api("/api/afuera")).permiso) return null;
    const r = await api("/api/afuera", { direccion: d.direccion, puerto: String(d.puerto || ""), bedrock: esBedrock(d) });
    return ["si", "no"].includes(r.estado) ? r.estado : null;
  },
  async revisar(ini) {
    const d = this.principal((ini.p || {}).direcciones || []), clave = d ? JSON.stringify([claveAbierta, d.direccion, d.puerto]) : null;
    if (clave !== this.clave) { this.clave = clave; this.resultado = null; this.hora = 0; }
    if (!d || ini.st !== "linea" || !esDirInternet(d) || !puedo("revisar") || this.probando) return;
    if (Date.now() - this.hora < (this.resultado === "si" ? ENTRAN_CADA_MS : ENTRAN_OTRA_VEZ_MS)) return;
    this.probando = true; this.hora = Date.now(); this.pintar(ini);
    const r = await this.preguntar(d).catch(() => null);          // no se pudo probar: no se sabe, que no es lo mismo que "no pueden"
    this.probando = false;
    if (clave === this.clave) this.resultado = r;
    this.pintar(ini);
  },
  pintar(ini) {
    const d = this.principal((ini.p || {}).direcciones || []);
    if (!d || !ini.entranCaja) return;
    if (ini.sinConexion) return vaciar(ini.entranCaja);
    const [nivel, texto, hacer] = this.dice(ini.st, d), lista = (ultimosJugadores || {}).whitelist_activa === true;
    repintar(ini.entranCaja, el("span", { class: "pill " + nivel }, texto),
      nivel === "ok" && lista ? el("span", { class: "muted peq" }, "Solo los de tu lista blanca") : null,
      hacer ? boton(hacer, null, "gris mini", () => irA("invitar")) : null);
  }
};
