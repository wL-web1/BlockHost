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
    new IntersectionObserver(e => this.repite(e[e.length - 1].intersectionRatio >= this.VISIBLE),
      { root: caja, rootMargin: `-${getComputedStyle(todo).getPropertyValue("--barra").trim()} 0px 0px 0px`, threshold: [0, this.VISIBLE] }).observe($(".hero-acciones"));
  },
  // con la tarjeta del servidor a la vista, su estado y Prender o Apagar ya se ven: aqui se quitan
  repite(si) {
    const arriba = $("#accionSrv").contains(document.activeElement);
    $(".principal").classList.toggle("con-hero", si);
    if (si && arriba) { const b = $(".hero [data-foco=prender-apagar]"); if (b) b.focus({ preventScroll: true }); }
  }
};
