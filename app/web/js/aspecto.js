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
      const claros = ["fondo", "tarjetas", "menu", "consola"].includes(rol) ? !enOscuro() : enOscuro();          // un fondo se mueve al lado contrario del texto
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

// una medida que se arrastra (opciones.js): se ve al momento. Sin tocar, manda el estilo
const DESLIZADOR_PARTE = { redondeo: 6, borde: 1, sombra: 0, transparencia: 0, aire: 16, velo: 70 };          // desde donde empieza
function deslizador(clave) {
  const [nombre, minimo, maximo, paso, unidad] = LISTA_OPCIONES.deslizadores[clave];
  const barra = el("input", { type: "range", min: minimo, max: maximo, step: paso, "aria-label": nombre, "data-medida": clave }), dice = el("output", { class: "deslizador-dice" });
  const quitar = botonIco("deshacer", "mini gris", `${tr("Dejar sin cambiar")}: ${tr(nombre)}`, () => { Gustos.poner({ [clave]: "" }); barra.focus(); });
  barra.addEventListener("input", () => Gustos.poner({ [clave]: Number(barra.value) }));
  const marcar = () => {
    const v = Gustos.de(clave);
    barra.value = v === "" ? DESLIZADOR_PARTE[clave] : v; dice.textContent = v === "" ? tr("Sin cambiar") : `${v} ${unidad}`; barra.setAttribute("aria-valuetext", dice.textContent); quitar.classList.toggle("no-se-ve", v === "");
  };
  Gustos.alCambiar.push(marcar); marcar();
  return control(nombre, el("span", { class: "deslizador" }, barra, dice, quitar), "div");
}

const panelFormas = () => el("div", { class: "editor" }, Previas.crear(), el("div", { class: "columna" },
  el("div", { class: "columna apretada" }, segGustos("botonForma", "Botones"), segGustos("botonEsquinas", "Esquinas de los botones"), segGustos("tarjeta", "Tarjetas"),
    segGustos("iconos", "Iconos"), segGustos("cursor", "Cursor"), segGustos("dibujosVacios", "Dibujos cuando no hay nada"),
    segGustos("avatares", "Jugadores sin foto")),
  el("h4", {}, "A tu medida"), el("div", { class: "columna apretada" }, DESLIZADORES_FORMAS.map(deslizador)),
  pieGustos(volverGustos(() => Gustos.esNormal("formas"), () => Gustos.volver("formas")))));
