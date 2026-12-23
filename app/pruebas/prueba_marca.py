# revisar: 240 s por prueba
# revisar: 1 por proceso
"""Tu servidor, tu marca: mensaje con colores, color e imagen de cada servidor y plantillas."""
import base64, json, os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import AJUSTES, Panel, S  # noqa: E402
from prueba_interfaz import ConNavegador, ajuste, andar, menu  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIRMAR = "#modal .botones .btn:last-child"
MUNDO, REGLAS = "[data-cat=identidad]", "#pag-reglas"
CAMPO = MUNDO + " .mensaje input"
VISTA = MUNDO + " .juego-mensaje"
# los 16 colores de Minecraft (codigo -> color), como estan en el juego
DEL_JUEGO = {"0": "#000000", "1": "#0000AA", "2": "#00AA00", "3": "#00AAAA", "4": "#AA0000", "5": "#AA00AA", "6": "#FFAA00", "7": "#AAAAAA",
             "8": "#555555", "9": "#5555FF", "a": "#55FF55", "b": "#55FFFF", "c": "#FF5555", "d": "#FF55FF", "e": "#FFFF55", "f": "#FFFFFF"}
IGUALES = {"hardcore": "false", "force-gamemode": "true"}
PLANTILLAS = {
    "amigos": {"gamemode": "survival", "difficulty": "normal", "pvp": "true", "spawn-monsters": "true", **IGUALES},
    "creativo": {"gamemode": "creative", "difficulty": "peaceful", "pvp": "false", "spawn-monsters": "false", **IGUALES},
    "peques": {"gamemode": "survival", "difficulty": "peaceful", "pvp": "false", "spawn-monsters": "false", **IGUALES}}


def escribir_de_verdad(cambios):
    """Lo que queda en server.properties si la PC del servidor recibe esos cambios (con una carpeta personal de mentira)."""
    limpio, _ = S.validar_cambio("ajustes_servidor", {"cambios": cambios})
    with tempfile.TemporaryDirectory() as casa:
        os.makedirs(os.path.join(casa, "minecraft-server"))
        ruta = os.path.join(casa, "minecraft-server", "server.properties")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("".join(f"{k}={v}\n" for k, v in AJUSTES.items()))
        entorno = {**os.environ, "HOME": casa, "USERPROFILE": casa, "PYTHONIOENCODING": "utf-8"}
        correr = lambda *a: json.loads(subprocess.run([sys.executable, os.path.join(RAIZ, "minipc", "mundos_mods.py"), *a], capture_output=True, env=entorno, timeout=60).stdout)
        r = correr("props", *[f"{k}={v}" for k, v in limpio["cambios"].items()])
        assert r["ok"], r
        with open(ruta, encoding="utf-8") as f:
            return dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l), correr("info")["ajustes"]


class PruebaPlantillas(ConNavegador):
    def test_cada_plantilla_escribe_los_ajustes_esperados(self):
        for nombre, esperado in PLANTILLAS.items():
            with self.subTest(nombre), Panel() as panel, self.navegador.abrir(panel) as g:
                andar(g, (*ajuste("mundo"), f"{REGLAS} [data-plantilla={nombre}]", CONFIRMAR))
                enviado = panel.enviadas("/api/accion")
                self.assertEqual(len(enviado), 1)
                self.assertEqual((enviado[0]["tipo"], enviado[0]["cuando"]), ("ajustes_servidor", "ahora"))      # un solo reinicio
                self.assertEqual({k: v for k, v in enviado[0]["cambios"].items() if AJUSTES[k] == v}, {})         # solo lo que cambia
                archivo, _ = escribir_de_verdad(enviado[0]["cambios"])
                self.assertEqual({k: archivo[k] for k in esperado}, esperado)
                self.assertEqual({k: v for k, v in archivo.items() if k not in esperado}, {k: v for k, v in AJUSTES.items() if k not in esperado})
                self.assertEqual(g.problemas(), [])

    def test_si_ya_esta_asi_lo_dice_y_no_reinicia(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            panel.ajustes = {**panel.ajustes, **PLANTILLAS["peques"]}
            andar(g, (*ajuste("mundo"), f"{REGLAS} [data-plantilla=peques]"))
            self.assertEqual(g.p.locator(f"{REGLAS} [data-plantilla] .pill.ok:visible").count(), 1)
            self.assertFalse(g.p.locator("#modal").is_visible())
            self.assertEqual(panel.enviadas("/api/accion"), [])


class PruebaMensaje(ConNavegador):
    def pintar(self, g, codigo, desde=None, hasta=None):
        if desde is not None:
            g.p.locator(CAMPO).evaluate("(c, [a, b]) => { c.focus(); c.setSelectionRange(a, b); }", [desde, hasta])
        g.tocar(f"{MUNDO} .mensaje [data-valor='{codigo}']")

    def trozos(self, g):
        """[(texto, color que se ve)] de la vista previa"""
        return [tuple(x) for x in g.p.locator(VISTA + " > span").evaluate_all("""ss => ss.map(s => [s.textContent,
          "#" + getComputedStyle(s).color.match(/\\d+/g).slice(0, 3).map(n => (+n).toString(16).padStart(2, "0")).join("").toUpperCase()])""")]

    def test_la_vista_previa_usa_los_colores_del_juego(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("identidad"))
            self.assertEqual(self.trozos(g), [(AJUSTES["motd"], DEL_JUEGO["7"])])          # sin color, el juego lo pone gris
            for codigo, color in DEL_JUEGO.items():
                self.pintar(g, codigo)
                self.assertEqual(self.trozos(g), [(AJUSTES["motd"], color)], codigo)
                self.assertEqual(g.p.evaluate("PAGINAS.ajustes.mensaje.cambios.motd"), f"§{codigo}{AJUSTES['motd']}")

    def test_pintar_una_palabra_y_guardar(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("identidad"))
            g.escribir(CAMPO, "Casa de Ana")
            self.pintar(g, "6", 0, 4)
            self.pintar(g, "b", 8, 11)
            self.assertEqual(self.trozos(g), [("Casa", DEL_JUEGO["6"]), (" de ", DEL_JUEGO["7"]), ("Ana", DEL_JUEGO["b"])])
            # escribir en medio no pierde los colores
            g.p.locator(CAMPO).evaluate("c => c.setSelectionRange(4, 4)")
            g.p.keyboard.type("s")
            self.assertEqual(self.trozos(g)[0], ("Casas", DEL_JUEGO["6"]))
            andar(g, (MUNDO + " .pie-cat .btn:last-child",))
            self.assertIn("Casas de Ana", g.p.locator("#modal").inner_text())
            self.assertNotIn("§", g.p.locator("#modal").inner_text())
            g.tocar(CONFIRMAR)
            cambios = panel.enviadas("/api/accion")[0]["cambios"]
            self.assertEqual(cambios, {"motd": "§6Casas§r de §bAna"})
            archivo, leido = escribir_de_verdad(cambios)
            self.assertEqual(archivo["motd"], "\\u00A76Casas\\u00A7r de \\u00A7bAna")       # como lo guarda Minecraft
            self.assertEqual(leido["motd"], cambios["motd"])
            self.assertEqual(g.problemas(), [])

    def test_abre_lo_que_ya_tenia_y_quitar_colores_lo_limpia(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            panel.ajustes = {**panel.ajustes, "motd": "§6§lHola §Rtodos §x§kraro"}
            andar(g, ajuste("identidad"))
            self.assertEqual(g.p.locator(CAMPO).input_value(), "Hola todos raro")
            self.assertEqual(self.trozos(g)[:2], [("Hola ", DEL_JUEGO["6"]), ("todos ", DEL_JUEGO["7"])])
            self.assertIn("700", g.p.locator(VISTA + " > span").first.evaluate("s => getComputedStyle(s).fontWeight"))
            self.assertEqual(g.p.evaluate("PAGINAS.ajustes.mensaje.cambios"), {})
            g.tocar(MUNDO + " .mensaje .btn:has-text('Quitar colores')")
            self.assertEqual(g.p.evaluate("PAGINAS.ajustes.mensaje.cambios.motd"), "Hola todos raro")


    def test_el_mensaje_se_puede_vaciar_y_quedar_igual_no_cuenta(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, ajuste("identidad"))
            for texto, esperado in (("Otro", {"motd": "Otro"}), ("", {"motd": ""}), (AJUSTES["motd"], {})):
                g.escribir(CAMPO, texto)
                self.assertEqual(g.p.evaluate("PAGINAS.ajustes.mensaje.cambios"), esperado)
            g.tocar(MUNDO + " .mensaje .btn:has-text('Negrita')")
            self.assertEqual(g.p.evaluate("PAGINAS.ajustes.mensaje.cambios.motd"), "§l" + AJUSTES["motd"])
            g.tocar(MUNDO + " .mensaje .btn:has-text('Negrita')")
            self.assertEqual(g.p.evaluate("PAGINAS.ajustes.mensaje.cambios"), {})


class PruebaLimites(unittest.TestCase):
    def test_los_colores_no_cuentan_como_letras(self):
        letras = "x" * 59
        muchos = "".join("§" + c + "x" for c in ("ab" * 30)[:59])
        for bien in (letras, "§6" + letras, muchos, "§6§lHola§r"):
            self.assertTrue(S.validar_cambio("ajustes_servidor", {"cambios": {"motd": bien}}))
        for mal in (letras + "x", "§6" + letras + "x", "§zhola", "hola§", "§6" * 400 + "a", "§6a\nb"):
            with self.subTest(mal[:20]), self.assertRaises(ValueError):
                S.validar_cambio("ajustes_servidor", {"cambios": {"motd": mal}})

    def test_la_lista_de_pendientes_no_ensena_los_codigos(self):
        self.assertEqual(S.validar_cambio("ajustes_servidor", {"cambios": {"motd": "§6Casa§r de §bAna"}})[1], "Ajustes: motd=Casa de Ana")


class PruebaMarca(ConNavegador):
    def test_el_color_se_ve_en_inicio_y_en_la_lista_y_se_puede_quitar(self):
        with Panel(modo="agente", guardados=("a1b2", "dormida")) as panel, self.navegador.abrir(panel) as g:
            self.assertEqual(g.p.locator(".srv-img[data-acento], #infoConexion[data-acento]").count(), 0)
            andar(g, (*ajuste("identidad"), f"{MUNDO} .muestra[data-valor=morado]"))
            self.assertEqual(g.p.locator("#infoConexion").get_attribute("data-acento"), "morado")
            andar(g, (menu("inicio"),))
            self.assertEqual(g.p.locator(".srv-img").get_attribute("data-acento"), "morado")
            g.tocar("#infoConexion")
            self.assertEqual(g.p.locator("#modal .bv-ico[data-acento=morado]").count(), 1)      # solo ese servidor
            self.assertEqual(g.p.locator("#modal .bv-ico img").count(), 1)                      # con su imagen, no un dibujo cualquiera
            g.tocar(CONFIRMAR)
            andar(g, (*ajuste("identidad"), f"{MUNDO} .btn:has-text('Quitar color')"))
            self.assertIsNone(g.p.locator("#infoConexion").get_attribute("data-acento"))
            self.assertEqual(panel.enviadas("/api/accion"), [])
            self.assertEqual(g.problemas(), [])

    def test_un_dibujo_como_imagen_del_servidor(self):
        with Panel() as panel, self.navegador.abrir(panel) as g:
            andar(g, (*ajuste("identidad"), f"{MUNDO} .fila-icono .btn:has-text('Cambiar imagen')", "#modal [data-imagen=trofeo]", CONFIRMAR))
            enviado = panel.enviadas("/api/accion")[0]
            self.assertEqual(enviado["tipo"], "icono_servidor")
            png = base64.b64decode(enviado["png"])
            self.assertEqual((png[:8], png[16:24]), (b"\x89PNG\r\n\x1a\n", (64).to_bytes(4, "big") * 2))      # 64x64, como pide Minecraft
            colores = g.p.evaluate("""async b64 => { const i = new Image(); i.src = "data:image/png;base64," + b64; await i.decode();
              const c = document.createElement("canvas").getContext("2d"); c.drawImage(i, 0, 0); const d = c.getImageData(0, 0, 64, 64).data, s = new Set();
              for (let n = 0; n < d.length; n += 4) s.add(d[n] + "," + d[n + 1] + "," + d[n + 2]); return s.size; }""", enviado["png"])
            self.assertGreater(colores, 1, "el dibujo salio en blanco")
            self.assertEqual(g.problemas(), [])


if __name__ == "__main__":
    unittest.main()
