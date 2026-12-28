/* Buscar en toda la app: se escribe lo que se quiere hacer y se llega a la opcion. Lo que hay sale de mapa.js, de los
   catalogos de ajustes y de los titulos y botones que ya estan en cada pantalla: una opcion nueva se encuentra sola */
"use strict";

// Las otras formas de decirlo no se leen en pantalla: son lo que alguien podria escribir. Por eso llevan palabras fuera del glosario
// lugar -> [icono, nombre, otras formas de decirlo]. Los grupos de Servidor y Ajustes ya estan en GRUPOS
const LUGARES_BUSCADOR = {
  "jugadores/conectados": ["jugadores", "Jugando", "quién está conectado, expulsar, sacar, bloquear, teletransportar, dar objetos"],
  "jugadores/lista": ["candado", "Lista blanca", "permitir, dejar entrar, whitelist, solo mis amigos"],
  "jugadores/roles": ["llave", "Roles", "operador, administrador, permisos, op, moderador"],
  "jugadores/estadisticas": ["grafica", "Estadísticas", "horas jugadas, muertes, ranking"],
  "jugadores/invitar/pc": ["enlace", "Invitar amigos", "cómo entrar, dirección, ip, compartir, internet, túnel, playit, paquete de mods para amigos, probar desde afuera, nombre fijo, duckdns, dynu"],
  "jugadores/invitar/celular": ["enlace", "Invitar a celular o consola", "bedrock, xbox, playstation, switch, teléfono, código qr"],
  "mundo/mundos": ["red", "Mundos", "crear mundo, traer mundo, cambiar de mundo, semilla, copiar mapa"],
  "mundo/mundos/preparar": ["varita", "Preparar el mundo", "chunky, pregenerar, generar terreno, chunks, tirones, lag al explorar"],
  "ajustes/reglas": ["tareas", "Reglas de juego", "dificultad, modo de juego, creativo, supervivencia, pvp"],
  "mundo/datapacks": ["cubo", "Datapacks", "data pack, recetas, misiones, estructuras, cambiar el juego, zip"],
  "contenido/mods": ["cubo", "Mods y plugins", "instalar, agregar, complementos"],
  "contenido/modpacks": ["cubo", "Modpacks", "muchos mods juntos, paquete"],
  "contenido/texturas": ["pincel", "Texturas", "paquete de recursos, apariencia de los bloques"],
  "deshacer/lugares": ["disco", "Lugares de los respaldos", "nube, google drive, onedrive, dropbox, usb, otro disco, copiar respaldos, disco de red"],
  "deshacer/diario": ["reloj", "Hora del respaldo diario", "cada cuándo, automático"],
  "ajustes/ram": ["ram", "Memoria RAM", "gigas, lento, va mal, tirones, lag"],
  "ajustes/version": ["reiniciar", "Cambiar la versión", "actualizar minecraft, paper, fabric, otro servidor"],
  "ajustes/cerrar": ["monitor", "Al cerrar BlockDeck", "segundo plano, junto al reloj, la x, minimizar, bandeja, abrir con windows, al prender la pc, inicio automático"],
  "ajustes/energia": ["energia", "Reiniciar o apagar la PC", "energía"],
  "ajustes/dormido": ["luna", "Servidor dormido", "apagar solo, ahorrar luz, sin jugadores"],
  "ajustes/horarios": ["reloj", "Horarios", "reiniciar solo, prender solo, programar"],
  "ayudantes": ["llave", "Ayudar desde otra casa", "red privada, tailscale, otra ciudad, lejos, vpn"],
  "ajustes/letra": ["sol", "Apariencia e idioma", "tema oscuro, claro, colores, inglés, portugués, tamaño de letra, fuente, tipografía, modo noche, números, cielo"],
  "ajustes/colores": ["pincel", "Colores", "color de fondo, color de las tarjetas, color del texto, color principal, paleta, color del menú, color de la consola, color de los bordes"],
  "ajustes/formas": ["varita", "Botones, tarjetas e iconos", "forma de los botones, esquinas, píldora, relieve, sombra, cristal, iconos, bloques, avatares, dibujos, iconos a color"],
  "ajustes/fondo": ["pincel", "Fondo y movimiento", "imagen de fondo, foto, fondo de pantalla, animaciones, menos movimiento, ancho, pantalla ancha, fondo más oscuro, repetir la imagen"],
  "ajustes/barras": ["lista", "Menú y barras", "ocultar secciones, ordenar el menú, mover el menú abajo o arriba, quitar del menú, nombres de los iconos, barra de la izquierda, barra de arriba, franja de abajo, quitar la franja, hora, botón buscar, prender y apagar arriba, procesador, memoria, jugadores"],
  "ajustes/tarjetas": ["inicio", "Piezas de Inicio", "ordenar inicio, quitar tarjetas, agregar tarjetas, accesos rápidos, tamaño y ancho de las tarjetas, último respaldo, mundo, ayudantes conectados"],
  "ajustes/botones": ["enviar", "Tus botones", "crear un botón, comandos rápidos, atajos, macros"],
  "ajustes/temas": ["descarga", "Temas", "guardar y traer, exportar, importar, compartir mi tema, blocktheme, copiar mi personalización a otra pc, volver a como venía, restablecer"],
  "ajustes/avisos": ["campana", "Avisos", "discord, notificaciones"],
  "ajustes/seguridad": ["seguridad", "Seguridad", "pin, bloquear, contraseña, revisar"],
  "ajustes/sesion": ["enlace", "Conexión", "cambiar de servidor, salir"],
  "ajustes/acerca": ["info", "Buscar actualizaciones", "versión de blockdeck, actualizar blockdeck, novedades, qué hay de nuevo, última versión, acerca de"],
};
// otras formas de decir cada seccion
const CLAVES_SECCION = { inicio: "prender, apagar, reiniciar, estado", deshacer: "copia de seguridad, restaurar, deshacer, volver atrás, guardar el mundo",
  ayudantes: "administrar entre varios, dar acceso, otra persona, permiso", ayuda: "no puedo entrar, problema, reporte, recorrido" };
const MAX_RESULTADOS = 8;
const enPlano = t => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

const Buscador = {
  empezar() {
    vaciar($("#buscarTodo"), ico("buscar"), "Buscar");
    $("#buscarTodo").addEventListener("click", () => this.abrir());
    document.addEventListener("keydown", e => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k" && sesionActiva && !ventanaAbierta() && !$("#app").classList.contains("oculto")) { e.preventDefault(); this.abrir(); }
    });
  },
  // lo que esta persona no puede ver tampoco se ofrece: mismas clases y mismo CSS que la pantalla
  seVe(ruta, nodo) {
    const [sec, sub] = ruta.split("/"), menu = $(`#menu [data-pag=${sec}]`);
    if (menu && Buscador.sinPermiso(menu)) return false;
    if (sec === "consola") return puedo("consola");
    const p = PAGINAS[sec];
    if (GRUPOS[sec] && sub) {
      const pieza = p.lista[sub];
      if (p.cajas[sub] ? !p.todasVisibles(sub).length : !p.seVe(sub)) return false;
    }
    for (let e = nodo; e && !e.classList.contains("pagina"); e = e.parentElement)
      if (/(^|\s)(solo-|no-mirar|pide-)/.test(e.className) && getComputedStyle(e).display === "none") return false;
    return true;
  },
  // lo que se quito del menu a gusto si se encuentra; lo que esta PC no puede ver, no
  sinPermiso(menu) {
    const aGusto = menu.classList.contains("por-gusto");
    menu.classList.remove("por-gusto");
    const no = getComputedStyle(menu).display === "none";
    menu.classList.toggle("por-gusto", aGusto);
    return no;
  },
  // { ruta, icono, nombre, donde, claves, nodo }
  indice() {
    const lista = [], poner = (ruta, icono, nombre, donde, claves, nodo) => { if (this.seVe(ruta, nodo)) lista.push({ ruta, icono, nombre: tr(nombre), donde, claves: claves ? tr(claves) : "", nodo }); };
    const seccion = id => tr(TITULOS[id]);
    for (const s of SECCIONES.filter(Boolean)) poner(s[0], s[1], s[2], "", CLAVES_SECCION[s[0]]);
    for (const [ruta, [icono, nombre, claves]] of Object.entries(LUGARES_BUSCADOR)) poner(ruta, icono, nombre, seccion(ruta.split("/")[0]), claves);
    for (const [sec, grupos] of Object.entries(GRUPOS)) {
      for (const [g, icono, nombre, detalle, piezas] of grupos) {
        const donde = seccion(sec);
        poner(piezas.length ? `${sec}/${g}` : g, icono, nombre, donde, detalle);
        for (const p of piezas) {
          const { titulo, nodo } = PAGINAS[sec].lista[p];
          if (titulo) poner(`${sec}/${p}`, icono, titulo, `${donde} › ${tr(nombre)}`, "", nodo);
          for (const o of nodo.querySelectorAll(".ctl-etq, .categoria-txt b, .campo > span")) {
            const t = (o.querySelector("b") || o).textContent.trim();
            if (t) poner(`${sec}/${p}`, icono, t, `${donde} › ${tr(nombre)}`, "", o);
          }
        }
      }
    }
    const reglas = `${seccion("mundo")} › ${tr("Reglas de juego")}`;
    for (const [clave, nombre] of AJUSTES_INFO) {
      if (clave === "motd") poner("ajustes/identidad", "varita", nombre, seccion("ajustes"));
      else if (DISTANCIAS.includes(clave)) poner("ajustes/distancias", "ram", nombre, seccion("ajustes"));
      else if (puedo("ajustes")) poner("ajustes/reglas", "tareas", nombre, reglas);
    }
    for (const nombre of Object.values(REGLAS_INFO)) poner("ajustes/reglas", "tareas", nombre, reglas);
    // la misma opcion por dos caminos sale una vez
    const vistas = new Set();
    return lista.filter(x => { const k = x.ruta.split("/")[0] + "|" + enPlano(x.nombre); return !vistas.has(k) && vistas.add(k); });
  },
  // cada palabra tiene que estar. Primero lo que empieza igual, luego lo que lo lleva en el nombre y al final las otras formas de decirlo
  buscar(texto, indice) {
    const q = enPlano(texto).trim(), palabras = q.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
    if (!palabras.length) return [];
    const puntos = x => {
      const n = enPlano(x.nombre), todo = `${n} ${enPlano(x.donde)} ${enPlano(x.claves)}`;
      if (!palabras.every(p => todo.includes(p))) return 0;
      return n === q ? 5 : n.startsWith(q) ? 4 : palabras.every(p => n.includes(p)) ? 3 : palabras.some(p => n.includes(p)) ? 2 : 1;
    };
    return indice.map(x => [puntos(x), x]).filter(([p]) => p).sort((a, b) => b[0] - a[0]).slice(0, MAX_RESULTADOS).map(([, x]) => x);
  },
  async abrir() {
    const indice = this.indice(), campo = el("input", { type: "search", placeholder: "Ej.: memoria, invitar, respaldo", "aria-label": "Qué quieres hacer", autocomplete: "off", spellcheck: "false" });
    const lista = el("div", { class: "buscador-lista", id: "resultadosBuscar" }), ir = x => $("#modal").cerrar(x);
    const pintar = () => {
      const hay = this.buscar(campo.value, indice), escribio = campo.value.trim();
      vaciar(lista, hay.map(x => el("button", { type: "button", class: "buscador-res", "data-ruta": x.ruta, onclick: () => ir(x) }, ico(x.icono),
        el("span", {}, el("b", { "data-no-tr": "" }, x.nombre), x.donde ? el("span", { class: "muted peq", "data-no-tr": "" }, x.donde) : null), ico("flecha", "categoria-flecha"))),
      !hay.length && escribio ? el("div", { class: "columna" }, el("p", { class: "muted" }, "No hay nada con esas palabras."),
        boton("Buscar en Ayuda", "ayuda", "gris", () => ir({ ayuda: escribio }))) : null);
      if (escribio) decir(hay.length ? `Resultados: ${hay.length}` : "No hay nada con esas palabras.");
    };
    campo.addEventListener("input", pintar);
    const cuerpo = el("div", { class: "buscador", onkeydown: ev => {
      const bs = [...lista.querySelectorAll("button")], i = bs.indexOf(document.activeElement);
      if (ev.key === "Enter" && ev.target === campo && bs.length) { ev.preventDefault(); ev.stopPropagation(); bs[0].click(); }
      else if (ev.key === "ArrowDown" && i < bs.length - 1) { ev.preventDefault(); bs[i + 1].focus(); }
      else if (ev.key === "ArrowUp" && i >= 0) { ev.preventDefault(); (bs[i - 1] || campo).focus(); }
    } }, campo, lista);
    const x = await modal("Buscar", cuerpo, [{ texto: "Cerrar", clase: "gris", valor: null }]);
    if (!x) return;
    if (x.ayuda) return irA("ayuda", () => { const a = PAGINAS.ayuda; a.abrir(null, true); a.q.value = x.ayuda; a.filtrar(); a.q.focus(); });
    irA(x.ruta, () => ponerFoco($("#tituloPag")));
    this.senalar(x);
  },
  // resalta la opcion; si su pantalla todavia se esta leyendo, espera un momento a que salga
  senalar(x, vueltas = 15) {
    const vivo = x.nodo && x.nodo.isConnected ? x.nodo
      : [...document.querySelectorAll(".pagina.visible :is(.ctl-etq, h2, h3, .campo > span)")].find(e => e.checkVisibility() && enPlano(e.textContent).trim() === enPlano(x.nombre));
    if (vivo && vivo.checkVisibility()) return Guia.verTarjeta(vivo.closest(".ctl, .campo, .categoria, .tarjeta, .pieza") || vivo);
    if (vueltas && x.ruta.includes("/")) setTimeout(() => this.senalar(x, vueltas - 1), 200);
  }
};
