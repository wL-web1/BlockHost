# revisar: 240 s por prueba
# revisar: 1 por proceso
"""1.7.0, fase 2: botones, tarjetas, fondos, iconos, letra y colores por funcion. Se elija lo que se elija, todo se lee y nada se corta."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_apariencia import CORTADOS, MINIMA  # noqa: E402
from prueba_css import contraste, encima  # noqa: E402

TEXTO, LINEA = 4.5, 3
ROLES = ["fondo", "tarjetas", "texto", "acento", "ok", "aviso", "peligro"]
# cada token ya calculado (color-mix incluido), como [r, g, b, a]
COLORES = """nombres => { const l = document.createElement('canvas'); l.width = l.height = 1; const x = l.getContext('2d', { willReadFrequently: true }), s = document.createElement('span');
  document.body.append(s); const sal = {};
  for (const n of nombres) { s.style.color = `var(${n})`; const c = getComputedStyle(s).color; const m = /^color\\(srgb ([\\d.e-]+) ([\\d.e-]+) ([\\d.e-]+)(?: \\/ ([\\d.]+))?/.exec(c);
    const v = m ? [m[1] * 255, m[2] * 255, m[3] * 255, m[4] ?? 1] : c.match(/[\\d.]+/g); sal[n] = [+v[0], +v[1], +v[2], v[3] === undefined ? 1 : +v[3]]; }
  s.remove(); return sal; }"""
SUPERFICIES = ("--fondo", "--sup", "--sup2", "--sup3")


def ilegibles(g):
    """Las parejas de colores que no llegan al minimo con lo que esta puesto ahora."""
    nombres = [*SUPERFICIES, "--sup-alta", "--riel", "--consola-fondo", "--texto", "--suave", "--tenue", "--acento", "--acento-hover", "--acento-presionado", "--sobre-acento",
               "--acento-tenue", "--ok", "--aviso", "--peligro", "--info", "--dormido", "--sobre-peligro", "--ok-tenue", "--aviso-tenue", "--peligro-tenue", "--info-tenue", "--dormido-tenue",
               "--ctl-borde", "--borde-fuerte"]
    v = {k: tuple(c) for k, c in g.p.evaluate(COLORES, nombres).items()}
    pares = [(t, f, v[t], v[f], TEXTO) for f in (*SUPERFICIES, "--consola-fondo") for t in ("--texto", "--suave", "--tenue", "--acento", "--ok", "--aviso", "--peligro", "--info", "--dormido")]
    pares += [("--texto", "--sup-alta", v["--texto"], v["--sup-alta"], TEXTO), ("--acento-hover", "--sup", v["--acento-hover"], v["--sup"], TEXTO), ("--sobre-peligro", "--peligro", v["--sobre-peligro"], v["--peligro"], TEXTO)]
    pares += [("--sobre-acento", t, v["--sobre-acento"], v[t], TEXTO) for t in ("--acento", "--acento-hover", "--acento-presionado")]
    for c in ("--acento", "--ok", "--aviso", "--peligro", "--info", "--dormido"):
        for f in ("--sup", "--sup2"):
            tinte = encima(v[c + "-tenue"], v[f])
            pares += [(c, f"{c}-tenue en {f}", v[c], tinte, TEXTO), ("--texto", f"{c}-tenue en {f}", v["--texto"], tinte, TEXTO)]
    pares += [(b, f, v[b], v[f], LINEA) for b in ("--ctl-borde", "--borde-fuerte") for f in ("--fondo", "--sup")]
    return [f"{a} sobre {b}: {contraste(x, y):.2f}" for a, b, x, y, minimo in pares if contraste(x, y) < minimo - .02]


class PruebaColoresPorFuncion(pi.ConNavegador):
    def revisar(self, tema, estilo):
        azar = random.Random(f"{tema}{estilo}")
        raros = [dict(zip(ROLES, [c] * 7)) for c in ("#000000", "#ffffff", "#7f7f7f", "#ff0000")] + [{"fondo": "#ffffff", "tarjetas": "#000000"}, {"fondo": "#000000", "tarjetas": "#ffffff"}, {"texto": "#777777"}, {"fondo": "#150a0b"}, {"acento": "#ffff00"}]
        raros += [{r: f"#{azar.randrange(1 << 24):06x}" for r in azar.sample(ROLES, azar.randint(1, 7))} for _ in range(40)]
        with Panel() as p, self.navegador.abrir(p, tema) as g:
            g.p.evaluate("e => Apariencia.poner('estilo', e)", estilo)
            for i, colores in enumerate(raros):
                g.p.evaluate("([t, c, f]) => Gustos.poner({ colores: { [t]: c }, fondo: f })", [tema, colores, ("cielo", "cuadricula", "imagen", "degradado")[i % 4]])
                with self.subTest(tema=tema, estilo=estilo, colores=colores):
                    self.assertEqual(ilegibles(g), [])

    def test_se_lee_en_claro(self): self.revisar("claro", "pizarra")
    def test_se_lee_en_oscuro(self): self.revisar("oscuro", "pizarra")
    def test_se_lee_en_claro_con_cielo(self): self.revisar("claro", "cielo")
    def test_se_lee_en_oscuro_con_cielo(self): self.revisar("oscuro", "cielo")

    def test_cada_tema_tiene_los_suyos_y_quitarlos_deja_todo_igual(self):
        with Panel() as p, self.navegador.abrir(p, "oscuro") as g:
            estilo = "document.body.getAttribute('style') || ''"
            antes = g.p.evaluate(estilo)
            g.p.evaluate("Gustos.poner({ colores: { oscuro: { fondo: '#150a0b', ok: '#33cc99' } } })")
            self.assertEqual(g.p.evaluate("getComputedStyle(document.body).getPropertyValue('--fondo').trim()"), "#150a0b")
            g.p.evaluate("aplicarTema('claro')")
            self.assertEqual(g.p.evaluate(estilo), antes)          # el claro no tiene colores propios
            g.p.evaluate("aplicarTema('oscuro'); Gustos.poner({ colores: {} })")
            self.assertEqual(g.p.evaluate(estilo), antes)

    def test_elegir_un_color_lo_dice_si_lo_ajusto_y_se_puede_volver(self):
        with Panel() as p, self.navegador.abrir(p, "oscuro") as g:
            g.p.evaluate("irA('ajustes/colores')")
            g.quieta()
            fila = g.p.locator("[data-cat=colores] [data-rol=texto]")
            fila.locator("input[type=color]").evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('change')); }", "#222222")
            self.assertIn("Lo aclaré", fila.inner_text())
            self.assertEqual(g.p.evaluate("Gustos.de('colores')"), {"oscuro": {"texto": "#222222"}})
            g.tocar("[data-cat=colores] .pie-cat .btn")
            self.assertEqual(g.p.evaluate("[Gustos.de('colores'), localStorage.getItem('gustos')]"), [{}, None])
            self.assertEqual(g.problemas(), [])


class PruebaFormas(pi.ConNavegador):
    FORMAS = {"botonForma": ("solido", "contorno", "relieve"), "botonEsquinas": ("normal", "rectas", "suaves", "pildora"), "tarjeta": ("plana", "elevada", "cristal", "compacta"),
              "iconos": ("color", "fichas", "tonos", "tecnico", "bloques", "clasico"), "tipo": ("onest", "consola", "pc")}

    def test_cada_opcion_se_elige_se_guarda_y_se_ve(self):
        MIRA = {"botonForma": ".btn:not(.gris)", "botonEsquinas": ".btn:not(.gris)", "tarjeta": ".tarjeta", "iconos": "#menu [data-pag=inicio] .icono", "tipo": "body"}
        ver = """s => { const e = document.querySelector('#pag-inicio ' + s) || document.querySelector(s), c = getComputedStyle(e);
          return [c.backgroundColor, c.boxShadow, c.borderRadius, c.padding, c.fill, c.fontFamily, c.backdropFilter,  c.borderColor, [...e.children].map(x => getComputedStyle(x).display + getComputedStyle(x).fill).join()].join('|'); }"""
        with Panel() as p, self.navegador.abrir(p) as g:
            for clave, opciones in self.FORMAS.items():
                vistas = set()
                for v in opciones:
                    parte = "letra" if clave == "tipo" else "formas"
                    g.p.evaluate("p => irA('ajustes/' + p)", parte)
                    g.tocar(f"[data-cat={parte}] [data-clave={clave}] [data-valor={v}]")
                    self.assertEqual(g.p.evaluate("c => Gustos.de(c)", clave), v)
                    g.p.evaluate("irA('inicio')")
                    vistas.add(g.p.evaluate(ver, MIRA[clave]))
                self.assertEqual(len(vistas), len(opciones), clave)
            g.quieta()
            self.assertEqual(g.problemas(), [])

    def test_letra_y_forma_no_cortan_nada_en_la_ventana_mas_chica(self):
        for tipo in ("consola", "pc"):
            for idioma in ("es", "pt"):
                with self.subTest(tipo=tipo, idioma=idioma), Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p, idioma=idioma, tamano=MINIMA) as g:
                    g.p.evaluate("t => Gustos.poner({ tipo: t, botonForma: 'relieve', botonEsquinas: 'pildora', tarjeta: 'compacta' })", tipo)
                    for lugar in ("inicio", "jugadores", "mundo", "contenido", "deshacer", "ayudantes", "consola", "ayuda", "ajustes/letra", "ajustes/formas", "ajustes/colores"):
                        g.p.evaluate("r => irA(r)", lugar)
                        g.quieta()
                        self.assertEqual(g.p.evaluate(CORTADOS), [], lugar)

    def test_los_datos_raros_no_entran(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            for malo in ({"colores": {"oscuro": {"fondo": "url(x)"}}}, {"colores": {"oscuro": {"borde": "#ffffff"}}}, {"colores": {"noche": {}}}, {"colores": []}, {"tipo": "Comic Sans"}, {"botonForma": 3}, {"iconos": "x;}"}):
                with self.subTest(malo):
                    self.assertEqual(len(g.p.evaluate("d => Gustos.problemas(d)", malo)), 1)


if __name__ == "__main__":
    unittest.main()
