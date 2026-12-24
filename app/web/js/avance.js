/* Por donde va un trabajo largo: en que paso esta y, si se puede medir, cuanto lleva */
"use strict";

const AVANCE_CADA_MS = 700;

// Lo que se ve es lo que contesta el programa en /api/avance. Si no contesta (una PC con un BlockDeck anterior), queda el titulo.
const Avances = {
  n: 0,          // cuantas paginas estan mostrando su propio trabajo
  // -> funcion para dejar de mirar
  empezar(caja, titulo, nota) {
    const cuerpo = el("div", { class: "avance-cuerpo" });
    const tarjetaAvance = el("section", { class: "tarjeta avance", "aria-label": titulo }, el("div", { class: "avance-cab" }, el("span", { class: "girando" }),
      el("div", {}, el("h2", {}, titulo), nota ? el("p", { class: "muted peq" }, nota) : null)), cuerpo);
    vaciar(caja, tarjetaAvance);
    let sigue = true, firma = "", dicho = "";
    const contar = t => {       // para quien no ve: que empezo y cada paso nuevo, una vez; no cada numero
      const paso = t.pasos.length > 1 ? t.pasos[t.paso - 1] : "";
      if (paso && paso !== dicho) decir(dicho = paso);
    };
    decir(titulo);
    const mirar = async () => {
      let t;
      try { t = (await api("/api/avance")).trabajo; } catch { return; }       // el error de verdad lo dice el trabajo
      if (!sigue) return;
      if (!tarjetaAvance.isConnected && caja.isConnected) vaciar(caja, tarjetaAvance);      // la pagina se volvio a cargar mientras tanto
      const f = JSON.stringify(t);
      if (t && f !== firma) { firma = f; pintarAvance(cuerpo, t); contar(t); }
      setTimeout(mirar, AVANCE_CADA_MS);
    };
    mirar();
    return () => { sigue = false; tarjetaAvance.remove(); };
  }
};
// lo mismo mientras dure `trabajo` (una promesa); devuelve lo que ella devuelva
async function conAvance(caja, titulo, nota, trabajo) {
  const parar = Avances.empezar(caja, titulo, nota);
  Avances.n++;
  try { return await trabajo; } finally { Avances.n--; parar(); }
}

// la barra con su numero; `nombre`: de que es, para el lector de pantalla
const barraTrabajo = (pct, nombre, clase, clave) => el("div", { class: "barra-instalar", role: "progressbar", "aria-label": nombre, "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": pct },
  barra(pct, clase, clave), el("b", { class: "num" }, pct + "%"));
function pintarAvance(cuerpo, t) {
  const medido = t.pct !== null && t.pct !== undefined, clave = `avance ${t.paso}`;
  if (medido && t.pct === 0) BARRAS.delete(clave);        // la barra de otro trabajo no se queda llena
  vaciar(cuerpo,
    medido ? barraTrabajo(t.pct, t.pasos[t.paso - 1], "", clave) : null,
    t.pasos.length > 1 ? el("ol", { class: "avance-pasos" }, t.pasos.map((texto, i) => el("li", { class: i + 1 < t.paso ? "hecho" : i + 1 === t.paso ? "ahora" : null,
      "aria-current": i + 1 === t.paso ? "step" : null }, el("span", { class: "paso-num" }, i + 1 < t.paso ? ico("check") : String(i + 1)), el("span", {}, texto)))) : null);
}

// Lo primero que se pregunta antes de reiniciar: ¿hay alguien jugando? Si no se puede saber, se cuenta como que si.
async function hayGente() {
  try {
    const e = await api("/api/estado"), mc = (e.minecraft || {}).estado || {};
    if (!((e.servicios || {}).minecraft || {}).activo) return false;
    return !(mc.en_linea && mc.jugadores === 0);
  } catch { return true; }
}
