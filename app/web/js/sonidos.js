/* Sonidos de BlockDeck: al prender, al apagar, cuando alguien entra, cuando un respaldo queda listo y cuando algo falla. Vienen apagados.
   Los tres paquetes se hacen aqui, nota por nota: no hay archivos ni nada de otro juego. El paquete puede venir en un tema (gusto "sonido");
   si suenan, a que volumen y los archivos propios son de esta PC y no salen de ella. */
"use strict";

const EVENTOS_SONIDO = [["prender", "Se prendió el servidor", "play"], ["apagar", "Se apagó el servidor", "stop"], ["entra", "Entró un jugador", "jugadores"],
  ["respaldo", "Respaldo listo", "guardar"], ["fallo", "Algo falló", "alerta"]];
const SONIDO_MAX_BYTES = 500 * 1024, SONIDO_MAX_S = 5, SONIDOS_CADA_MS = 20000, SONIDO_NORMAL = { si: false, volumen: 60, no: [] };
// paquete -> [forma de la onda, cuanto tarda en apagarse cada nota (s), fuerza]. La cuadrada suena mas fuerte: lleva menos
const PAQUETES_SONIDO = { suave: ["sine", .5, .5], bloques: ["triangle", .16, .7], retro: ["square", .1, .16] };
// evento -> notas: [cuando empieza (s), tono (Hz)]
const NOTAS_SONIDO = {
  prender: [[0, 392], [.11, 523.25], [.22, 659.25], [.33, 783.99]], apagar: [[0, 659.25], [.13, 523.25], [.26, 392]], entra: [[0, 587.33], [.1, 880]],
  respaldo: [[0, 523.25], [.09, 659.25], [.18, 523.25], [.27, 1046.5]], fallo: [[0, 233.08], [.18, 220], [.36, 174.61]] };

// los archivos propios, en la base de datos de esta ventana: no caben junto a los gustos
const ArchivosSonido = {
  abrir() {
    return this.base ??= new Promise((bien, mal) => {
      const p = indexedDB.open("blockdeck-sonidos", 1);
      p.onupgradeneeded = () => p.result.createObjectStore("archivos");
      p.onsuccess = () => bien(p.result); p.onerror = () => mal(p.error);
    });
  },
  async hacer(modo, que) {
    const t = (await this.abrir()).transaction("archivos", modo), r = que(t.objectStore("archivos"));
    return new Promise((bien, mal) => { t.oncomplete = () => bien(r.result); t.onabort = t.onerror = () => mal(t.error); });
  },
  leer(evento) { return this.hacer("readonly", a => a.get(evento)); },
  poner(evento, v) { return this.hacer("readwrite", a => a.put(v, evento)); },
  quitar(evento) { return this.hacer("readwrite", a => a.delete(evento)); }
};

const Sonidos = {
  alCambiar: [], propios: {}, visto: null, ultimoRespaldo: null,
  todo() {
    let d = null;
    try { d = JSON.parse(localStorage.getItem("sonidos")); } catch { /* dañado: como venia */ }
    if (!esObjeto(d)) d = {};
    return { si: d.si === true, volumen: Number.isInteger(d.volumen) && d.volumen >= 0 && d.volumen <= 100 ? d.volumen : SONIDO_NORMAL.volumen, no: Array.isArray(d.no) ? EVENTOS_SONIDO.map(e => e[0]).filter(e => d.no.includes(e)) : [] };
  },
  poner(cambios) { localStorage.setItem("sonidos", JSON.stringify({ ...this.todo(), ...cambios })); this.avisar(); },
  avisar() { this.pintarBoton(); this.alCambiar.forEach(f => f()); },
  // ---------------------------------------------------------- sonar
  // el navegador solo deja sonar despues de que la persona toco algo: antes de eso no suena, y no es un error
  async salida() {
    this.audio ??= new AudioContext();
    if (this.audio.state === "suspended") await Promise.race([this.audio.resume(), new Promise(r => setTimeout(r, 300))]);
    return this.audio.state === "running" ? this.audio : null;
  },
  async tocar(evento) {
    const { si, no } = this.todo();
    if (si && !no.includes(evento)) await this.sonar(evento).catch(() => {});
  },
  async sonar(evento) {
    const audio = await this.salida();
    if (!audio) return;
    const volumen = audio.createGain();
    volumen.gain.value = (this.todo().volumen / 100) ** 2;          // al cuadrado: asi la mitad se oye como la mitad
    volumen.connect(audio.destination);
    if (!this.propios[evento]) return this.notas(audio, volumen, evento);
    const fuente = audio.createBufferSource();
    fuente.buffer = this.propios[evento].audio ??= await audio.decodeAudioData(this.propios[evento].datos.slice(0));
    fuente.connect(volumen); fuente.start();
  },
  notas(audio, volumen, evento) {
    const [onda, cola, fuerza] = PAQUETES_SONIDO[Gustos.de("sonido")], ahora = audio.currentTime + .02;
    for (const [cuando, tono] of NOTAS_SONIDO[evento]) {
      const nota = audio.createOscillator(), forma = audio.createGain(), t = ahora + cuando;
      nota.type = onda; nota.frequency.value = tono;
      forma.gain.setValueAtTime(0, t); forma.gain.linearRampToValueAtTime(fuerza, t + .008); forma.gain.exponentialRampToValueAtTime(.0001, t + .008 + cola);
      nota.connect(forma).connect(volumen); nota.start(t); nota.stop(t + cola + .05);
    }
  },
  // ---------------------------------------------------------- cuando
  // lo primero que se lee solo se anota: abrir BlockDeck no suena
  // si responde lento no dice quien juega: vale la ultima lista. Con mucha gente la lista es una muestra: tiene que haber mas que antes
  estado(st, nombres, cuantos = nombres.length) {
    const antes = this.visto, vivo = s => ["linea", "lento"].includes(s);
    this.visto = st === "lento" && antes ? { ...antes, st } : { st, nombres: vivo(st) ? nombres : [], cuantos: vivo(st) ? cuantos : 0 };
    if (!antes) return;
    if (st !== antes.st) {
      if (st === "caido") return void this.tocar("fallo");
      if (vivo(st) && !vivo(antes.st)) return void this.tocar("prender");
      if (["apagado", "durmiendo"].includes(st) && !["apagado", "durmiendo", "caido"].includes(antes.st)) return void this.tocar("apagar");
    }
    const { nombres: ahora, cuantos: hay } = this.visto, completa = hay <= ahora.length;
    if (vivo(st) && vivo(antes.st) && (completa || hay > antes.cuantos) && ahora.some(n => !antes.nombres.includes(n))) this.tocar("entra");
  },
  respaldo(ultimo) {
    const antes = this.ultimoRespaldo;
    this.ultimoRespaldo = ultimo;
    if (antes !== null && ultimo > antes) this.tocar("respaldo");
  },
  // Inicio lee el estado solo mientras se ve; con los sonidos puestos se lee tambien desde las otras pantallas
  empezar() {
    setInterval(() => { if (this.todo().si && sesionActiva && actual !== "inicio") PAGINAS.inicio.cargar().catch(() => {}); }, SONIDOS_CADA_MS);
    this.leerPropios();
  },
  async leerPropios() {
    try { for (const [e] of EVENTOS_SONIDO) { const v = await ArchivosSonido.leer(e); if (v) this.propios[e] = { nombre: v.nombre, datos: v.datos }; } }
    catch { return; }          // sin base de datos suenan los del paquete
    this.avisar();
  },
  // ---------------------------------------------------------- un archivo propio
  async ponerPropio(evento, f) {
    if (f.size > SONIDO_MAX_BYTES) throw new Error(tr("Ese sonido pesa más de 500 KB. Elige uno más corto."));
    const datos = await f.arrayBuffer();
    let audio;
    try { audio = await (this.audio ??= new AudioContext()).decodeAudioData(datos.slice(0)); } catch { throw new Error(tr("Ese archivo no es un sonido que se pueda abrir. Prueba con WAV, OGG o MP3.")); }
    if (audio.duration > SONIDO_MAX_S) throw new Error(tr("Ese sonido dura más de 5 segundos. Elige uno más corto."));
    try { await ArchivosSonido.poner(evento, { nombre: f.name.slice(0, 80), datos }); } catch { throw new Error(tr("No queda lugar en esta PC para ese sonido.")); }
    this.propios[evento] = { nombre: f.name.slice(0, 80), datos, audio };
    this.avisar();
  },
  async quitarPropio(evento) { await ArchivosSonido.quitar(evento); delete this.propios[evento]; this.avisar(); },
  // ---------------------------------------------------------- el boton de la barra: callarlos y volver a oirlos con un toque
  boton() {
    this.btn = el("button", { type: "button", class: "info info-btn", onclick: () => { const si = !this.todo().si; this.poner({ si }); if (si) this.sonar("entra").catch(() => {}); } });
    this.pintarBoton();
    return this.btn;
  },
  pintarBoton() {
    if (!this.btn) return;
    const { si } = this.todo(), dice = tr(si ? "Silenciar los sonidos" : "Volver a oír los sonidos");
    vaciar(this.btn, ico(si ? "sonido" : "silencio"));
    this.btn.title = dice; this.btn.setAttribute("aria-label", dice);
  }
};
