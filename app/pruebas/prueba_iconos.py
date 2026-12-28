# revisar: 240 s por prueba
"""Los iconos (ICONOS en js/base.js, de Lucide): estan todos los de siempre, cada uno que se usa existe, su dibujo es valido
y cabe en la rejilla de 24, el trazo es el de Lucide y su licencia viaja en el paquete."""
import glob, importlib.util, os, re, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
from prueba_css import contraste, rgb  # noqa: E402
from prueba_interfaz import ConNavegador  # noqa: E402

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WEB = os.path.join(RAIZ, "app", "web")
LICENCIA = os.path.join(WEB, "LICENCIA-iconos.txt")
# los nombres se usan en todo el codigo y en data-ico: ninguno se pierde
DE_SIEMPRE = set("""corazon estrella inicio jugadores usuario deshacer rehacer tareas seguridad proyecto cpu ram temp disco juego servidor red
grafica campana nube usb guardar mensaje tp salir buscar lista consola llave candado registro check cubo reloj copiar carpeta capas energia
reiniciar play pausa stop basura mas lapiz luna sol varita alerta info ok enlace trofeo pin monitor flecha abajo arriba descarga enviar puerta
historial engranaje x volver pincel pcs ayuda""".split())
LETRA_CHICA = {"color": 16, "bloques": 12}          # lado de cada dibujo hecho con cuadros
ARIDAD = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}
MARGEN = 0.5       # Lucide deja 2 de margen; un extremo redondeado o una curva pueden pasar un poco


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def iconos():
    bloque = re.search(r"\nconst ICONOS = \{\n(.*?)\n\};", leer(os.path.join(WEB, "js", "base.js")), re.S).group(1)
    return {m.group(1): re.findall(r'"([^"]*)"', m.group(2)) for m in re.finditer(r"^\s+(\w+): \[(.*)\],$", bloque, re.M)}


# ---------------------------------------------------------------- un "d" de path: comandos con sus numeros y puntos dentro de la rejilla
def fichas(d):
    i, sal = 0, []
    while i < len(d):
        c = d[i]
        if c in " ,\t\n":
            i += 1
        elif c.upper() in ARIDAD:
            sal.append(c)
            i += 1
        else:
            m = re.match(r"-?(\d+\.?\d*|\.\d+)(e-?\d+)?", d[i:])
            if not m:
                raise ValueError(f"no se entiende {d[i:i + 10]!r}")
            sal.append(float(m.group(0)))
            i += m.end()
    return sal


def puntos(d):
    """Los puntos por donde pasa el trazo (finales de cada tramo). ValueError si el dibujo esta mal escrito."""
    f = fichas(d)
    if not f or f[0] not in ("M", "m"):
        raise ValueError("no empieza con M")
    x = y = x0 = y0 = 0.0
    sal, i = [], 0
    while i < len(f):
        cmd = f[i]
        if not isinstance(cmd, str):
            raise ValueError("numero sin comando")
        i += 1
        n = ARIDAD[cmd.upper()]
        args = []
        while i < len(f) and not isinstance(f[i], str):
            args.append(f[i])
            i += 1
        if n == 0:
            if args:
                raise ValueError("Z con numeros")
            x, y = x0, y0
            continue
        if not args or len(args) % n:
            raise ValueError(f"{cmd} con {len(args)} numeros")
        rel = cmd.islower()
        for k in range(0, len(args), n):
            a = args[k:k + n]
            if cmd.upper() == "A" and (a[3] not in (0, 1) or a[4] not in (0, 1)):
                raise ValueError("bandera de arco que no es 0 ni 1")
            if cmd.upper() == "H":
                x = x + a[0] if rel else a[0]
            elif cmd.upper() == "V":
                y = y + a[0] if rel else a[0]
            else:
                x, y = (x + a[-2], y + a[-1]) if rel else (a[-2], a[-1])
            if cmd.upper() == "M" and k == 0:
                x0, y0 = x, y
            sal.append((x, y))
    return sal


class PruebaDibujos(unittest.TestCase):
    def test_estan_todos_los_de_siempre(self):
        self.assertEqual(DE_SIEMPRE - set(iconos()), set())

    def test_cada_dibujo_es_valido_y_cabe(self):
        for nombre, ds in iconos().items():
            self.assertTrue(ds, nombre)
            for d in ds:
                with self.subTest(nombre, d=d[:40]):
                    for x, y in puntos(d):
                        self.assertTrue(-MARGEN <= x <= 24 + MARGEN and -MARGEN <= y <= 24 + MARGEN, (x, y))

    def test_nota_un_dibujo_mal_escrito(self):
        for malo in ("L2 2", "M2 2 L3", "M2 2 x", "M2 2 A1 1 0 2 0 3 3", "M2 2Z3"):
            with self.subTest(malo), self.assertRaises(ValueError):
                puntos(malo)
        self.assertEqual(puntos("M2 2h4v4H2z"), [(2, 2), (6, 2), (6, 6), (2, 6)])

    def test_trazo_como_lucide(self):
        css = re.sub(r"/\*.*?\*/", "", leer(os.path.join(WEB, "app.css")), flags=re.S)
        regla = re.search(r"(?m)^\.icono \{([^}]*)\}", css).group(1)
        for parte in ("fill: none", "stroke: currentColor", "stroke-width: var(--trazo)", "stroke-linecap: round", "stroke-linejoin: round"):
            self.assertIn(parte, regla)
        self.assertEqual(re.findall(r"--trazo:\s*([^;]+);", css), ["2"])       # uno solo, igual en los dos temas


# ---------------------------------------------------------------- cada nombre que se usa existe
def argumentos(texto, desde):
    """Los argumentos de la llamada que abre en texto[desde] == "(", partidos por comas de primer nivel."""
    nivel, actual, sal, i, cadena = 0, "", [], desde, None
    while i < len(texto):
        c = texto[i]
        if cadena:
            actual += c
            if c == "\\":
                actual += texto[i + 1]
                i += 1
            elif c == cadena:
                cadena = None
        elif c in "\"'`":
            cadena, actual = c, actual + c
        elif c in "([{":
            nivel += 1
            if nivel > 1:
                actual += c
        elif c in ")]}":
            nivel -= 1
            if nivel == 0:
                return sal + [actual.strip()]
            actual += c
        elif c == "," and nivel == 1:
            sal.append(actual.strip())
            actual = ""
        else:
            actual += c
        i += 1
    return sal + [actual.strip()]


FUERA_DE_COMILLAS = r'\?(?=(?:[^"]*"[^"]*")*[^"]*$)'


def usados():
    """{nombre: donde} de los iconos escritos tal cual en el codigo."""
    sal = {}
    def anotar(texto, donde):
        for nombre in re.findall(r'"([\w-]+)"', texto):
            sal.setdefault(nombre, donde)
    # en que argumento va el icono: ico("x"), orbe("x"), botonIco("x"), boton(texto, "x"), chip(texto, "x")
    llamadas = {"ico": 0, "orbe": 0, "botonIco": 0, "boton": 1, "chip": 1}
    for ruta in glob.glob(os.path.join(WEB, "js", "*.js")):
        js, archivo = leer(ruta), os.path.basename(ruta)
        for m in re.finditer(r"(?<![\w.$])(ico|orbe|botonIco|boton|chip)\(", js):
            if re.search(r"(function|const)\s+$", js[max(0, m.start() - 9):m.start()]):
                continue
            args = argumentos(js, m.end() - 1)
            if len(args) > llamadas[m.group(1)]:
                arg = args[llamadas[m.group(1)]]
                anotar(re.split(FUERA_DE_COMILLAS, arg, maxsplit=1)[-1], f"{archivo}: {m.group(1)}(")     # t === "oscuro" ? "sol" : "luna": lo de despues del ?
        for m in re.finditer(r"\bicono:\s*(\"[\w-]+\")", js):
            anotar(m.group(1), f"{archivo}: icono:")
    secciones = leer(os.path.join(WEB, "js", "mapa.js"))      # [pagina, icono, "Titulo", ...]
    for m in re.finditer(r'\[\s*"[\w/-]+",\s*("[\w-]+"),\s*"[A-ZÁÉÍÓÚÑ¿]', secciones):
        anotar(m.group(1), "mapa.js")
    for m in re.finditer(r'data-ico(?:-btn)?="([\w-]+)"', leer(os.path.join(WEB, "index.html"))):
        anotar(f'"{m.group(1)}"', "index.html: data-ico")
    return sal


def dibujos(archivo, constante):
    bloque = re.search(rf"\nconst {constante} = \{{\n(.*?)\n\}};", leer(os.path.join(WEB, "js", archivo)), re.S).group(1)
    return {m.group(1): re.findall(r'"([^"]*)"', m.group(2)) for m in re.finditer(r"^\s+(\w+): \[(.*)\],$", bloque, re.M)}


class PruebaDeCuadros(unittest.TestCase):
    COLOR, BLOQUES = dibujos("iconos-color.js", "ICONOS_COLOR"), dibujos("iconos-bloques.js", "ICONOS_BLOQUES")

    def test_todos_tienen_el_suyo_y_ninguno_queda_de_linea(self):
        self.assertEqual(set(iconos()) - set(self.BLOQUES), set())
        self.assertEqual((set(self.BLOQUES) | set(self.COLOR)) - set(iconos()), set())
        mapa = leer(os.path.join(WEB, "js", "mapa.js"))
        lugares = set(re.findall(r'\["[\w/-]+", "([\w-]+)", "[A-ZÁÉÍÓÚÑ¿]', mapa))
        self.assertGreater(len(lugares), 12)
        self.assertEqual(lugares - set(self.COLOR), set(), "el menu y Ajustes van a color")

    def test_miden_lo_que_deben_y_cada_color_existe(self):
        css = leer(os.path.join(WEB, "app.css"))
        for grupo, lado in ((self.COLOR, LETRA_CHICA["color"]), (self.BLOQUES, LETRA_CHICA["bloques"])):
            for nombre, f in grupo.items():
                with self.subTest(nombre, lado=lado):
                    self.assertEqual([len(x) for x in f], [lado] * lado)
        for letra in sorted(set("".join("".join(f) for f in self.COLOR.values())) - {"."}):
            with self.subTest(letra=letra):
                self.assertIn(f".px-{letra} {{ fill: var(--px-{letra}); }}", css)
                self.assertRegex(css, rf"--px-{letra}: #[0-9a-f]{{6}};")

    def test_cada_ficha_tiene_su_color_y_el_blanco_se_ve_encima(self):
        css, base = leer(os.path.join(WEB, "app.css")), leer(os.path.join(WEB, "js", "base.js"))
        fichas_de = re.search(r"const FICHA_DE = \{(.*?)\};", base, re.S).group(1)
        tonos = set(re.findall(r': "(\w+)"', fichas_de))
        self.assertEqual(set(re.findall(r"(\w+): \"", fichas_de)) - set(iconos()), set())
        for tono in sorted(tonos):
            with self.subTest(tono):
                self.assertGreaterEqual(contraste(rgb(re.search(rf"--ficha-{tono}: (#[0-9a-f]{{6}});", css).group(1)), (255, 255, 255)), 3)
                self.assertIn(f"[data-ficha={tono}] {{ --ficha: var(--ficha-{tono}); }}", css)


class PruebaUsados(unittest.TestCase):
    def test_cada_nombre_que_se_usa_existe(self):
        hay, vistos = iconos(), usados()
        self.assertGreater(len(vistos), 50)          # que de verdad los encuentra
        self.assertEqual({n: d for n, d in vistos.items() if n not in hay}, {})

    def test_encuentra_los_de_cada_forma(self):
        texto = 'boton("Ir", "flecha", "", () => x(1, 2)); orbe(p ? "alerta" : "info"); chip(t, "reloj"); botonIco("x", "gris", "Cerrar")'
        self.assertEqual(argumentos(texto, texto.index("(")), ['"Ir"', '"flecha"', '""', "() => x(1, 2)"])


class PruebaEnPantalla(ConNavegador):
    def test_el_navegador_los_dibuja_dentro_de_la_rejilla(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            malos = g.p.evaluate("""() => Object.keys(ICONOS).flatMap(n => {
              const s = ico(n); s.setAttribute("width", "24"); s.setAttribute("height", "24"); document.body.append(s);
              const b = s.getBBox(), largo = [...s.querySelectorAll("path")].reduce((t, p) => t + p.getTotalLength(), 0); s.remove();
              return largo > 0 && b.x >= 0 && b.y >= 0 && b.x + b.width <= 24 && b.y + b.height <= 24 ? [] : [`${n}: ${b.x},${b.y} ${b.width}x${b.height} largo ${largo}`];
            })""")
            self.assertEqual(malos, [])
            g.p.evaluate("document.body.append(ico('no-existe'))")
            self.assertIn("icono que no existe: no-existe", g.problemas())


    def test_a_color_donde_dice_de_que_es_y_de_un_color_en_los_botones(self):
        ver = """s => { const i = document.querySelector(s), se = q => { const n = i.querySelector(q); return !!n && getComputedStyle(n).display !== 'none'; };
          return { color: se('.ico-color'), bloque: se('.ico-bloque'), linea: se('path:not(.ico-bloque)') }; }"""
        menu, boton = "#menu [data-pag=inicio] .icono", ".hero-acciones .btn .icono"
        with Panel(modo="windows") as panel, self.navegador.abrir(panel) as g:
            de_fabrica = {menu: {"color": True, "bloque": False, "linea": False}, boton: {"color": False, "bloque": True, "linea": False}}
            for donde, espera in de_fabrica.items():
                self.assertEqual(g.p.evaluate(ver, donde), espera, donde)
            for estilo in ("fichas", "tonos", "tecnico"):
                g.p.evaluate("v => Gustos.poner({ iconos: v })", estilo)
                for donde in (menu, boton):
                    self.assertEqual(g.p.evaluate(ver, donde), {"color": False, "bloque": False, "linea": True}, (estilo, donde))
            self.assertEqual(g.p.evaluate("[...document.querySelectorAll('use')].filter(u => !document.querySelector(u.getAttribute('href'))).length"), 0)
            self.assertEqual(g.problemas(), [])

    def test_la_vista_previa_tambien_los_dibuja(self):
        with Panel(modo="windows") as panel, self.navegador.abrir(panel) as g:
            g.p.evaluate("irA('ajustes/formas')")
            g.quieta()
            dentro = g.p.frame_locator("[data-cat=formas] iframe").locator("#menu [data-pag=inicio] .ico-color")
            self.assertGreater(dentro.evaluate("u => u.getBBox().width"), 0)

    def test_con_los_nombres_a_la_vista_sale_el_de_la_app(self):
        se_ve = "() => document.querySelector('.riel-nombre').checkVisibility()"
        for ancho, nombres, lugar, espera in ((1280, "auto", "izquierda", True), (1280, "nunca", "izquierda", False), (1040, "auto", "izquierda", False), (1040, "siempre", "izquierda", True),
                                              (1280, "siempre", "arriba", True), (1040, "siempre", "arriba", False)):
            with self.subTest(ancho=ancho, nombres=nombres, lugar=lugar), Panel(modo="windows") as panel, self.navegador.abrir(panel, tamano=(ancho, 700)) as g:
                g.p.evaluate("([n, l]) => Gustos.poner({ menuNombres: n, menuLugar: l })", [nombres, lugar])
                self.assertEqual(g.p.evaluate(se_ve), espera)
                self.assertTrue(g.p.locator(".riel-logo").is_visible())
                if espera:          # sin los nombres, lo que sale del menu es el letrero de cada seccion
                    self.assertEqual(g.p.evaluate("(() => { const m = document.querySelector('#menu'); return m.scrollWidth - m.clientWidth; })()"), 0)
                self.assertEqual(g.problemas(), [])


# ---------------------------------------------------------------- licencia
class PruebaLicencia(unittest.TestCase):
    def test_esta_y_dice_cual(self):
        texto = leer(LICENCIA)
        for parte in ("Lucide", "ISC License", "Permission to use, copy, modify", "Cole Bemis"):
            self.assertIn(parte, texto)
        self.assertIn("LICENCIA-iconos.txt", leer(os.path.join(WEB, "js", "base.js")))

    def test_viaja_en_el_paquete(self):
        spec = importlib.util.spec_from_file_location("empaquetar_iconos", os.path.join(RAIZ, "build", "empaquetar.py"))
        empaquetar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(empaquetar)
        with tempfile.TemporaryDirectory() as tmp:
            empaquetar.copiar_web(tmp)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "web", "LICENCIA-iconos.txt")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "web", "fuentes", "LICENCIA-onest.txt")))
        # el instalador de Windows lleva la carpeta entera
        self.assertRegex(leer(os.path.join(RAIZ, "build", "instalador.iss")), r'Source: "salida\\BlockDeck\\\*";.*recursesubdirs')


if __name__ == "__main__":
    unittest.main()
