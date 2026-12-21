/* Ayuda: que hacer en cada caso */
"use strict";

definir("ayuda", {
  cada: null,
  crear(r) {
    const ini = () => PAGINAS.inicio;
    const verDirs = () => { irA("inicio"); setTimeout(() => Guia.verTarjeta(ini().tarjetaDirs), 60); };
    const pasosNum = (...t) => el("ol", { class: "ayuda-pasos" }, t.map(x => el("li", {}, x)));
    const revisar = (...t) => el("ul", { class: "ayuda-revisar" }, t.map(x => el("li", {}, ico("check"), el("span", {}, x))));
    const caso = (id, icono, color, titulo, extra, cuerpo, ...botones) => {
      const ay = extra ? ayuda(extra) : null;
      return el("section", { class: "tarjeta ayuda-caso", id },
        h3(0, 0, [orbe(icono, color), titulo], ay ? el("span", { class: "acciones" }, ay.boton) : null),
        ay ? ay.texto : null, cuerpo, botones.length ? el("div", { class: "grupo-btn" }, botones) : null);
    };
    const opcionEmpezar = (icono, titulo, texto, fn) => el("button", { type: "button", class: "opcion", onclick: fn },
      orbe(icono, "", true), el("div", {}, el("b", {}, titulo), el("span", {}, texto)), ico("flecha", "opcion-flecha"));
    vaciar(r,
      barraPag(el("p", { class: "muted" }, "Elige lo que te pasa y sigue los pasos."), el("span", { class: "espacio" }),
        boton("Mostrar primeros pasos", "lista", "gris mini", () => Guia.mostrarPasos())),
      el("div", { class: "rejilla dos ayuda-rejilla" },
        caso("ayuda-empezar", "play", "verde", "Empezar", null,
          el("div", { class: "opciones" },
            opcionEmpezar("monitor", "Crear un servidor en esta PC", "Windows o Linux. Te guía paso a paso.", () => irA("instalar")),
            opcionEmpezar("pcs", "El servidor está en otra PC", "Abre BlockHost allá y escribe aquí su código.", () => cambiarServidor()),
            opcionEmpezar("red", "Ya tengo un servidor Linux", "Entra con su IP, usuario y contraseña.", () => cambiarServidor()))),
        caso("ayuda-no-prende", "energia", "rojo", "El servidor no prende",
          "BlockHost lee el registro del servidor y te dice el problema en palabras simples. Muchas veces trae un botón que lo arregla solo.",
          pasosNum("Toca Buscar problemas.", "Sigue el botón de la tarjeta Qué pasó.", "¿No se arregla? Copia el informe y pide ayuda."),
          boton("Buscar problemas", "seguridad", "", () => { irA("inicio"); ini().revisar(true).then(() => Guia.verTarjeta(ini().diag)); }),
          boton("Copiar para pedir ayuda", "copiar", "gris", async () => { await ini().revisar(false); ini().copiarAyuda(); })),
        caso("ayuda-amigo", "usuario", "naranja", "Mi amigo no puede entrar",
          "Java y Bedrock usan direcciones distintas. La dirección de casa solo sirve en tu misma red; desde otra casa hace falta la de internet. \"No se pudo verificar la cuenta\" viene de Microsoft: suele arreglarse solo en unos minutos.",
          revisar("El servidor está prendido.", "Su nombre está en la lista blanca, escrito igual.", "Usa la dirección correcta (Java o Bedrock, casa o internet).",
            "Tiene la misma versión de Minecraft.", "Si dice \"No se pudo verificar la cuenta\", que espere y reintente."),
          boton("Lista blanca", "lista", "", () => irASub("jugadores", "lista")),
          boton("Ver direcciones", "enlace", "gris", verDirs)),
        caso("ayuda-internet", "red", "", "Amigos desde internet",
          "playit.gg es gratis. Instálalo en la PC del servidor, crea un túnel Minecraft Java al puerto 25565 y copia la dirección que te da (algo como nombre.ply.gg). Bedrock necesita otro túnel al puerto 19132.",
          pasosNum("Instala un túnel como playit.gg en la PC del servidor.", "Copia la dirección que te da.", "Agrégala en Como entrar para no perderla."),
          boton("Editar Como entrar", "lapiz", "", () => { irA("inicio"); ini().editarDirs(); })),
        caso("ayuda-ip", "pin", "", "Cambió la IP de la PC del servidor",
          "En el router busca \"Reserva DHCP\" o \"IP fija\" y elige la PC del servidor. Así siempre tiene la misma dirección. Después corrige la dirección de casa en Como entrar.",
          el("p", { class: "muted" }, "BlockHost la vuelve a encontrar solo. Para que no cambie, reserva la IP en tu router."),
          boton("Editar Como entrar", "lapiz", "gris", () => { irA("inicio"); ini().editarDirs(); })),
        caso("ayuda-mod", "cubo", "", "Un mod rompió el servidor", null,
          el("p", { class: "muted" }, "Si el servidor no prende después de un cambio de mods, BlockHost lo deshace solo. También puedes desactivar el mod tú."),
          boton("Ir a Mods", "cubo", "gris", () => irASub("contenido", "mods"))),
        caso("ayuda-volver", "historial", "", "Quiero volver atrás", null,
          pasosNum("Abre Respaldos.", "Elige el día y toca Restaurar.", "El mundo actual se guarda aparte, por si acaso."),
          boton("Ir a Respaldos", "guardar", "gris", () => irA("deshacer")))));
  }
});
