/* Las piezas: cada cosa que se puede poner, quitar, mover o cambiar de tamaño en Inicio, en la barra de arriba y en la franja de abajo.
   Se guarda en esta PC (localStorage "piezas") solo lo que no es como venia. Lo que se lee de ahi se revisa: un dato raro nunca rompe la
   pantalla, y una pieza que esta version no conoce se ignora. El menu va aparte (personalizar.js), porque sus secciones son fijas. */
"use strict";

const TAMANOS_PIEZA = [[1, "Chica"], [2, "Mitad"], [4, "Entera"]];
const ZONAS_PIEZA = { inicio: "Inicio", arriba: "Arriba", abajo: "Abajo" };
// id -> [nombre, icono, donde cabe, tamaños en Inicio (el primero es el suyo), grupo al agregarla, clase de permiso]
const PIEZAS = {
  cpu: ["Procesador", "cpu", ["inicio", "arriba", "abajo"], [1, 2], "Medidas"],
  ram: ["Memoria", "ram", ["inicio", "arriba", "abajo"], [1, 2], "Medidas"],
  temp: ["Temperatura", "temp", ["inicio", "arriba", "abajo"], [1, 2], "Medidas"],
  disco: ["Disco", "disco", ["inicio", "arriba", "abajo"], [1, 2], "Medidas"],
  gente: ["Jugadores", "jugadores", ["inicio", "arriba", "abajo"], [1, 2], "Medidas"],
  ritmo: ["Rendimiento", "grafica", ["inicio", "arriba", "abajo"], [1, 2], "Medidas"],
  hace: ["Último respaldo", "guardar", ["arriba", "abajo"], [], "Medidas"],
  entrar: ["Cómo entrar", "puerta", ["inicio"], [4, 2], "Tarjetas"],
  jugando: ["Jugando ahora", "jugadores", ["inicio"], [2, 4], "Tarjetas"],
  respaldo: ["Último respaldo", "guardar", ["inicio"], [4, 2], "Tarjetas"],
  respaldar: ["Respaldar ahora", "guardar", ["inicio"], [2, 1, 4], "Accesos rápidos", "pide-respaldos"],
  botones: ["Tus botones", "enviar", ["inicio"], [4, 2], "Tarjetas"],
  pasos: ["Primeros pasos", "lista", ["inicio"], [4, 2], "Tarjetas"],
  mundo: ["Mundo", "red", ["inicio"], [2, 4], "Tarjetas"],
  ayudantes: ["Ayudantes conectados", "llave", ["inicio"], [2, 4], "Tarjetas", "solo-dueno"],
  buscar: ["Buscar", "buscar", ["arriba"], [], "Botones y hora"],
  conexion: ["Servidor abierto", "monitor", ["arriba"], [], "Botones y hora"],
  hora: ["Hora", "reloj", ["arriba", "abajo"], [], "Botones y hora"],
  estado: ["Estado del servidor", "servidor", ["arriba"], [], "Botones y hora"],
  prender: ["Prender y apagar", "energia", ["arriba"], [], "Botones y hora"],
  sonido: ["Silenciar los sonidos", "sonido", ["arriba"], [], "Botones y hora"],
  "ir-jugadores": ["Ir a Jugadores", "jugadores", ["inicio", "arriba"], [1, 2], "Accesos rápidos"],
  "ir-mundo": ["Ir a Mundo", "red", ["inicio", "arriba"], [1, 2], "Accesos rápidos"],
  "ir-contenido": ["Ir a Contenido", "cubo", ["inicio", "arriba"], [1, 2], "Accesos rápidos"],
  "ir-deshacer": ["Ir a Respaldos", "guardar", ["inicio", "arriba"], [1, 2], "Accesos rápidos"],
  "ir-consola": ["Ir a Consola", "consola", ["inicio", "arriba"], [1, 2], "Accesos rápidos", "pide-consola"],
  "ir-ayudantes": ["Ir a Ayudantes", "llave", ["inicio", "arriba"], [1, 2], "Accesos rápidos", "solo-dueno"]
};
const PIEZAS_NORMAL = {
  inicio: [["entrar", 4], ["gente", 1], ["ram", 1], ["ritmo", 1], ["respaldar", 2], ["ir-consola", 2], ["botones", 4], ["pasos", 4]],
  arriba: ["buscar", "conexion", "hora", "estado", "prender"],
  abajo: []          // vacia: solo sale cuando hay algo que avisar
};
// las que ya estan escritas en index.html; las demas se crean al ponerlas
const PIEZAS_DE_LA_BARRA = { buscar: "#buscarTodo", conexion: "#infoConexion", hora: "#infoHora", estado: "#estadoSrv", prender: "#accionSrv" };
const cabePieza = (zona, id) => typeof id === "string" && Object.hasOwn(PIEZAS, id) && PIEZAS[id][2].includes(zona);
const idPieza = x => Array.isArray(x) ? x[0] : x;
const seccionDe = id => id.slice(3);

const Piezas = {
  nodos: {},
  leer(d) {
    if (d === undefined) { try { d = JSON.parse(localStorage.getItem("piezas")); } catch { d = {}; } }
    if (!esObjeto(d)) d = {};
    return Object.fromEntries(Object.keys(PIEZAS_NORMAL).map(z => [z, this.revisada(z, d[z])]));
  },
  // sin repetidas ni desconocidas. Vacia a proposito vale; si nada de lo que traia sirve, queda como venia
  revisada(zona, lista) {
    if (!Array.isArray(lista)) return PIEZAS_NORMAL[zona];
    const vistas = new Set(), sirven = lista.filter(x => { const id = idPieza(x); return cabePieza(zona, id) && !vistas.has(id) && vistas.add(id); });
    if (lista.length && !sirven.length) return PIEZAS_NORMAL[zona];
    return zona === "inicio" ? sirven.map(x => { const id = idPieza(x), t = Array.isArray(x) ? x[1] : 0; return [id, PIEZAS[id][3].includes(t) ? t : PIEZAS[id][3][0]]; }) : sirven.map(idPieza);
  },
  ids(zona) { return this.leer()[zona].map(idPieza); },
  esNormal(...zonas) { const d = this.leer(); return zonas.every(z => JSON.stringify(d[z]) === JSON.stringify(PIEZAS_NORMAL[z])); },
  distintas(d) { return Object.fromEntries(Object.entries(d).filter(([z, l]) => JSON.stringify(l) !== JSON.stringify(PIEZAS_NORMAL[z]))); },
  escribir(d) {
    const guardar = this.distintas(d);
    if (Object.keys(guardar).length) localStorage.setItem("piezas", JSON.stringify(guardar)); else localStorage.removeItem("piezas");
  },
  guardar(d) { this.escribir(d); this.aplicar(); Gustos.alCambiar.forEach(f => f()); },
  poner(zona, lista) { this.guardar({ ...this.leer(), [zona]: this.revisada(zona, lista) }); },
  volver(...zonas) { this.guardar({ ...this.leer(), ...Object.fromEntries(zonas.map(z => [z, PIEZAS_NORMAL[z]])) }); },
  suya: (zona, id) => zona === "inicio" ? [id, PIEZAS[id][3][0]] : id,
  agregar(zona, id) { if (cabePieza(zona, id) && !this.ids(zona).includes(id)) this.poner(zona, [...this.leer()[zona], this.suya(zona, id)]); },
  quitar(zona, id) { this.poner(zona, this.leer()[zona].filter(x => idPieza(x) !== id)); },
  tamano(id, t) { this.poner("inicio", this.leer().inicio.map(x => x[0] === id ? [id, t] : x)); },
  // de una zona a otra, delante de `antes` (o al final). Si alla ya estaba, solo cambia de lugar
  pasar(id, de, a, antes) {
    if (!cabePieza(a, id)) return false;
    const d = this.leer(), sin = l => l.filter(x => idPieza(x) !== id), destino = sin(d[a]), i = destino.findIndex(x => idPieza(x) === antes);
    destino.splice(i < 0 ? destino.length : i, 0, this.suya(a, id));
    this.guardar({ ...d, [de]: sin(d[de]), [a]: destino });
    return true;
  },
  // de un archivo: que esta mal. Una pieza desconocida no es un error (puede ser de una version mas nueva): se ignora
  problemas(d) {
    if (!esObjeto(d)) return ["Lo de las piezas no se puede leer."];
    const mal = Object.keys(d).filter(k => !Object.hasOwn(PIEZAS_NORMAL, k)).map(k => `Trae algo que BlockDeck no conoce: ${k.slice(0, 40)}.`);
    const corto = x => typeof x === "string" && /^[a-z0-9-]{1,40}$/.test(x), tam = x => TAMANOS_PIEZA.some(([t]) => t === x);
    for (const z of Object.keys(PIEZAS_NORMAL)) if (Object.hasOwn(d, z)) {
      const bien = Array.isArray(d[z]) && d[z].length <= 60 && d[z].every(x => z === "inicio" ? Array.isArray(x) && x.length === 2 && corto(x[0]) && tam(x[1]) : corto(x));
      if (!bien) mal.push("Lo de las piezas no se puede leer.");
    }
    return mal;
  },
  desconocidas(d) { return Object.keys(PIEZAS_NORMAL).flatMap(z => (d[z] || []).map(idPieza).filter(id => !cabePieza(z, id))); },
  // ---------------------------------------------------------- lo que se guardaba hasta la 1.6: tarjetas, franja y barra
  deAntes(inicio, gustos) {
    const lista = v => Array.isArray(v) ? v : [], ini = esObjeto(inicio) ? inicio : {}, g = esObjeto(gustos) ? gustos : {};
    const orden = (puestas, todas, ocultas) => [...new Set([...lista(puestas).filter(i => todas.includes(i)), ...todas])].filter(i => !lista(ocultas).includes(i));
    const anchos = esObjeto(ini.anchos) ? ini.anchos : {}, tam = { entera: 4, media: 2 };
    const tarjetas = orden(ini.orden, ["pc", "entrar", "jugando", "respaldo", "botones", "pasos", ...["mundo", "ayudantes"].filter(i => lista(ini.orden).includes(i))], ini.ocultas);
    const nombres = { jugadores: "gente", estado: "ritmo", procesador: "cpu", memoria: "ram", disco: "disco", respaldo: "hace" };
    return {
      inicio: tarjetas.flatMap(i => i === "pc" ? ["cpu", "ram", "temp", "disco"].map(x => [x, 1]) : [[i, tam[anchos[i]] || PIEZAS[i][3][0]]]),
      arriba: PIEZAS_NORMAL.arriba.filter(i => !lista(g.barraOcultas).includes(i)),
      abajo: orden(g.franjaOrden, Object.keys(nombres), g.franjaOcultas).map(i => nombres[i]) };
  },
  migrar() {
    const leer = k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
    const gustos = leer("gustos"), viejas = esObjeto(gustos) && Object.keys(REGLAS_DE_ANTES).some(k => Object.hasOwn(gustos, k));
    if (localStorage.getItem("inicioTarjetas") === null && !viejas) return;
    if (localStorage.getItem("piezas") === null) this.escribir(this.deAntes(leer("inicioTarjetas"), gustos));
    localStorage.removeItem("inicioTarjetas");
    if (viejas) localStorage.setItem("gustos", JSON.stringify(Object.fromEntries(Object.entries(gustos).filter(([k]) => !Object.hasOwn(REGLAS_DE_ANTES, k)))));
  },
  // ---------------------------------------------------------- se ve
  aplicar() {
    this.aplicarBarra();
    if (typeof Tarjetas !== "undefined") Tarjetas.acomodar();
    if (typeof Franja !== "undefined") Franja.pintar();
  },
  // un boton que lleva a una seccion: en Inicio, una tarjeta que se toca; arriba, un boton de la barra
  acceso(zona, id) {
    const [nombre, icono, , , , clase] = PIEZAS[id], ir = () => irA(seccionDe(id)), corto = SECCIONES.find(s => s && s[0] === seccionDe(id))[2];
    return zona === "inicio"
      ? el("button", { type: "button", class: ("ctl ctl-boton " + (clase || "")).trim(), onclick: ir }, el("span", { class: "ctl-etq" }, ico(icono), el("span", {}, el("b", {}, corto), id === "ir-consola" ? el("span", { class: "muted peq" }, "Lo que va pasando en el servidor") : null)), ico("flecha", "categoria-flecha"))
      : el("button", { type: "button", class: ("info info-btn " + (clase || "")).trim(), onclick: ir, "aria-label": nombre }, ico(icono), corto);
  },
  nodoArriba(id) {
    if (PIEZAS_DE_LA_BARRA[id]) return $(PIEZAS_DE_LA_BARRA[id]);
    return this.nodos[id] ??= id.startsWith("ir-") ? this.acceso("arriba", id) : id === "sonido" ? Sonidos.boton() : el("span", { class: "info pieza-dato" });
  },
  aplicarBarra() {
    const barra = $(".barra-sup"), puestas = this.ids("arriba"), permiso = $("#miPermiso");
    for (const id of Object.keys(PIEZAS_DE_LA_BARRA)) this.nodoArriba(id).classList.toggle("por-gusto", !puestas.includes(id));
    for (const [id, n] of Object.entries(this.nodos)) if (!puestas.includes(id)) n.remove();
    for (const id of puestas) {
      const n = this.nodoArriba(id);
      n.dataset.pieza = "arriba/" + id;
      barra.append(n);
      if (id === "conexion" && permiso) barra.append(permiso);          // lo que puede hacer aqui va junto al servidor
    }
    if (typeof BarraSup !== "undefined") BarraSup.caber();
  }
};
