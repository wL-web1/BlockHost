/* Por donde pasan tus amigos hasta tu PC, en que parte se corta y que se puede hacer (Invitar amigos). El estado lo dice minipc/router.py */
"use strict";

const PARADAS_RED = [["Tus amigos", "jugadores"], ["Internet", "red"], ["Tu compañía", "nube"], ["Tu router", "puerta"], ["Tu PC", "monitor"]];
const EN_COMPANIA = 2, EN_ROUTER = 3;
// corta: en que parada; compania y router: su letrero; salida: la otra cosa que se puede hacer; tunel: si un tunel sirve
const CASOS_RED = {
  cerrado: { titulo: "La entrada está cerrada", texto: "Tus amigos de otras casas todavía no pueden entrar. BlockDeck puede abrir la entrada en tu router: solo Minecraft, nada más de tu PC.",
    corta: EN_ROUTER, compania: "Deja pasar", router: "Cerrado", tunel: true },
  abierto: { titulo: "La entrada está abierta", texto: "Tus amigos entran con la dirección de arriba. Si tu compañía de internet la cambia, aquí sale la nueva.",
    compania: "Deja pasar", router: "Abierto" },
  proveedor: { titulo: "Tu compañía de internet no deja entrar directo", texto: "Usa la misma dirección para varias casas, así que nadie puede llegar a tu router desde afuera. No es culpa de tu PC ni del router.",
    corta: EN_COMPANIA, compania: "Aquí se corta", router: "Bien", tunel: true,
    salida: { titulo: "Pedir una dirección propia", texto: ["Llama a tu compañía y pide una \"IP pública\". Algunas la dan gratis y otras la cobran."], boton: "Copiar qué decirles", icono: "copiar",
      hacer: () => alPortapapeles(tr("Hola. Quiero abrir un servidor de juegos en mi casa, pero mi conexión comparte la dirección con otras casas (CGNAT). ¿Me pueden dar una dirección IP pública? ¿Cuánto cuesta?"), "Copiado. Mándaselo a tu compañía o léelo por teléfono.") } },
  dos_routers: { titulo: "Tienes dos routers, uno detrás del otro", texto: "Suele pasar cuando conectas tu propio router al aparato de la compañía. BlockDeck solo puede abrir el que está junto a tu PC; el otro sigue cerrado.",
    corta: EN_ROUTER, compania: "Deja pasar", router: "Uno sigue cerrado", tunel: true,
    salida: { titulo: "Dejar uno solo a cargo", pasos: ["Entra a la página del aparato de la compañía.", "Busca \"modo puente\" (bridge) y actívalo.", "Reinicia los dos y vuelve aquí."], boton: "Ya lo hice, revisar", icono: "reiniciar" } },
  sin_internet: { titulo: "Tu router no tiene internet", texto: "Contesta, pero no tiene dirección de internet. En tu casa se puede seguir jugando con el mismo WiFi.",
    corta: EN_COMPANIA, compania: "Sin señal", router: "Contesta", salida: { boton: "Revisar otra vez", icono: "reiniciar" } },
  ocupado: { titulo: "Otra PC de tu casa ya usa esa entrada", texto: "BlockDeck no la toca, para no dejar sin entrada a esa PC. Un túnel no la necesita.",
    corta: EN_ROUTER, compania: "Deja pasar", router: "Ocupado", tunel: true },
  sin_router: { titulo: "Tu router no deja que BlockDeck abra la entrada", texto: "No contestó o tiene apagada esa opción. Puedes prenderla en la página del router o usar un túnel, que no la necesita.",
    corta: EN_ROUTER, compania: "Sin saber", router: "No contesta", tunel: true, nota: "En la página del router, esa opción se llama UPnP.", salida: { boton: "Ya la prendí, revisar", icono: "reiniciar" } },
};
const Camino = {
  dibujo(c) {
    const dice = [null, null, c.compania, c.router, "Prendida"];
    return el("ol", { class: "camino" + (c.corta === undefined ? " entera" : ""), "aria-label": "Por dónde pasan tus amigos" }, PARADAS_RED.map(([nombre, icono], i) =>
      el("li", { class: "parada" + (i === c.corta ? " no" : c.corta === undefined || i < c.corta ? " pasa" : "") },
        el("span", { class: "parada-caja" }, ico(icono)), el("b", {}, nombre), dice[i] ? el("small", { class: "muted" }, dice[i]) : null)));
  },
  cabeza(estado, libre) {
    const c = CASOS_RED[estado];
    return el("div", { class: "columna" }, el("b", { class: "caso-titulo" }, c.titulo), el("p", {}, libre ? `BlockDeck puede abrir la ${libre} para este servidor sin tocar la otra. Tus amigos escriben la dirección con ese número.` : c.texto), this.dibujo(c));
  },
  // `guia`: los pasos del tunel, que salen al pedirlos; `revisar`: volver a preguntarle al router; `abrir`: boton de abrir la entrada, si se puede
  // `libre`: el numero de otra entrada que se puede abrir si la de siempre esta ocupada
  pintar(estado, guia, revisar, abrir, libre) {
    const c = CASOS_RED[estado], s = c.salida;
    const pasos = el("div", { class: "oculto", id: "guiaTunel" }, guia);
    const btnTunel = !c.tunel ? null : boton(abrir ? "Prefiero un túnel" : "Usar un túnel", "", abrir ? "gris" : "", () => {
      const oculto = pasos.classList.toggle("oculto");
      btnTunel.setAttribute("aria-expanded", String(!oculto));
      if (!oculto) pasos.scrollIntoView({ behavior: menosMovimiento() ? "auto" : "smooth", block: "nearest" });
    });
    if (btnTunel) { btnTunel.setAttribute("aria-expanded", "false"); btnTunel.setAttribute("aria-controls", "guiaTunel"); }
    const btnSalida = s ? boton(s.boton, s.icono, c.tunel ? "gris" : "", s.hacer || revisar) : null;
    const dos = s && s.titulo && c.tunel;
    return [this.cabeza(estado, libre),
      dos ? el("div", { class: "opciones-red" },
        el("div", { class: "opcion-red" }, el("b", {}, s.titulo), s.pasos ? el("ol", { class: "lista-simple muted peq" }, s.pasos.map(x => el("li", {}, x))) : el("p", { class: "muted peq" }, s.texto), pie(btnSalida)),
        el("div", { class: "opcion-red" }, el("b", {}, "Usar un túnel de playit.gg"), el("p", { class: "muted peq" }, "Gratis. Tus amigos entran con una dirección que te da playit.gg, sin tocar el router."), pie(btnTunel)))
        : pie(btnSalida, btnTunel, abrir), c.nota ? masOpciones(el("p", { class: "muted peq" }, c.nota)) : null, pasos];
  },
};
