/* La barra de arriba: se separa del contenido al bajar, y no repite lo que ya dice la tarjeta del servidor en Inicio */
"use strict";

const BarraSup = {
  VISIBLE: 0.99,         // lo que tiene que verse de los botones del servidor para no repetirlos arriba
  empezar() {
    const caja = $(".contenido"), todo = $(".principal");
    caja.addEventListener("scroll", () => {
      todo.style.setProperty("--ancho-scroll", `${caja.offsetWidth - caja.clientWidth}px`);      // el vidrio no tapa la barra de desplazamiento
      todo.classList.toggle("bajado", caja.scrollTop > 0);
    }, { passive: true });
    const mide = new ResizeObserver(() => this.caber());
    for (const n of [".barra-sup", "#tituloPag", "#infoConexion", "#estadoSrv", "#accionSrv"]) mide.observe($(n));
    new IntersectionObserver(e => this.repite(e[e.length - 1].intersectionRatio >= this.VISIBLE),
      { root: caja, rootMargin: `-${getComputedStyle(todo).getPropertyValue("--barra").trim()} 0px 0px 0px`, threshold: [0, this.VISIBLE] }).observe($(".hero-acciones"));
  },
  // al cambiar de seccion, sin esperar al que vigila: si no, por un instante se ven dos botones de Prender o Apagar
  mirar() {
    const b = $(".hero-acciones").getBoundingClientRect(), caja = $(".contenido").getBoundingClientRect(), barra = parseFloat(getComputedStyle($(".principal")).getPropertyValue("--barra")) || 0;
    this.repite(b.height > 0 && b.top >= caja.top + barra && b.bottom <= caja.bottom);
  },
  // los datos que la persona puso arriba (piezas.js). Sin una lectura buena no se ensena ninguno
  datos(hay) {
    for (const [id, n] of Object.entries(Piezas.nodos)) if (!id.startsWith("ir-") && id !== "sonido") {
      const d = hay ? Franja.dato(id) : null;
      if (d) d.classList.add("en-barra");
      if (n.textContent !== (d ? d.textContent : "")) vaciar(n, d);
    }
    this.caber();
  },
  // el titulo y los botones van primero: si no cabe todo, se esconden los accesos y los datos, de atras para adelante
  caber() {
    const barra = $(".barra-sup"), h1 = $("#tituloPag"), sobra = () => barra.scrollWidth > barra.clientWidth + 1 || h1.scrollWidth > h1.clientWidth + 1;
    const quitables = Piezas.ids("arriba").filter(i => !PIEZAS_DE_LA_BARRA[i] || i === "hora").map(i => Piezas.nodoArriba(i));
    for (const n of quitables) n.classList.remove("no-cabe");
    while (quitables.length && sobra()) quitables.pop().classList.add("no-cabe");
  },
  // con la tarjeta del servidor a la vista, su estado y Prender o Apagar ya se ven: aqui se quitan
  repite(si) {
    const arriba = $("#accionSrv").contains(document.activeElement);
    $(".principal").classList.toggle("con-hero", si);
    if (si && arriba) { const b = $(".hero [data-foco=prender-apagar]"); if (b) b.focus({ preventScroll: true }); }
  }
};
