/* Ajustes > Personalizar > Colores y letra: los colores por funcion (paleta.js los corrige para que se lean) y la forma de los botones,
   las tarjetas, los iconos y la letra. Se guardan con los demas gustos (personalizar.js). */
"use strict";

function panelColores() {
  const enOscuro = () => Gustos.temaDeAhora() === "oscuro", nota = el("p", { class: "muted peq" });
  const filas = ROLES_COLOR.map(([rol, nombre, para]) => {
    const elegir = el("input", { type: "color", id: "color-" + rol }), dice = el("span", { class: "color-nota peq", "aria-live": "polite" });
    elegir.addEventListener("change", () => Gustos.ponerColor(rol, elegir.value.toLowerCase()));
    const pintar = () => {
      elegir.value = Gustos.misColores()[rol] || Gustos.coloresBase[rol];
      const claros = rol === "fondo" || rol === "tarjetas" ? !enOscuro() : enOscuro();          // un fondo se mueve al lado contrario del texto
      dice.textContent = Gustos.ajustados[rol] ? tr(claros ? "Lo aclaré para que se lea" : "Lo oscurecí para que se lea") : "";
    };
    return { pintar, nodo: el("div", { class: "color-fila", "data-rol": rol }, elegir, el("label", { for: "color-" + rol }, el("b", {}, nombre), el("span", { class: "muted peq" }, para)), dice) };
  });
  const pintar = () => {
    filas.forEach(f => f.pintar());
    nota.textContent = tr(enOscuro() ? "Estos son los colores del tema oscuro. El claro tiene los suyos." : "Estos son los colores del tema claro. El oscuro tiene los suyos.");
  };
  Gustos.alCambiar.push(pintar); Apariencia.alCambiar.push(pintar); alCambiarTema.push(pintar); pintar();
  return el("div", { class: "editor" }, Previas.crear(), el("div", { class: "columna" }, nota, el("div", { class: "colores" }, filas.map(f => f.nodo)),
    pieGustos(volverGustos(() => Gustos.esNormal("colores"), () => Gustos.volver("colores")))));
}

const panelFormas = () => [el("div", { class: "ajustes-rejilla" }, segGustos("botonForma", "Botones"), segGustos("botonEsquinas", "Esquinas de los botones"),
  segGustos("tarjeta", "Tarjetas"), segGustos("iconos", "Iconos"), segGustos("tipo", "Letra")),
  pieGustos(volverGustos(() => Gustos.esNormal("formas"), () => Gustos.volver("formas")))];
