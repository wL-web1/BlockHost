# revisar: 240 s por prueba
# revisar: 1 por proceso
"""1.7.0, fase 2c: temas .blocktheme. Un archivo que hizo otra persona nunca trae codigo, nunca cambia nada sin verlo antes, siempre se puede
deshacer, y sus botones con comandos llegan apagados: el dueño los acepta uno por uno viendo el comando exacto."""
import base64
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gustos  # noqa: E402
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_personalizar import FIJO, GUARDADO, archivo, bueno  # noqa: E402


def png(ancho=2, alto=2, datos=None):
    trozo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    crudo = datos if datos is not None else zlib.compress((b"\0" + b"\x33\x66\x99" * ancho) * alto)
    return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)) + trozo(b"IDAT", crudo) + trozo(b"IEND", b"")


def url(datos, tipo="png"):
    return f"data:image/{tipo};base64," + base64.b64encode(datos).decode()


LISTOS = ["Cielo y pasto", "Nether", "Océano", "Bosque", "El End", "Terminal"]
DE_ANTES = ["Como la 1.7", "Como la 1.6", "Como la 1.5"]


def tema(**cambios):
    d = {"blockhost": "tema", "version": 2, "nombre": "Fortaleza", "autor": "Sofi_99", "apariencia": {"espacio": "junto"},
         "gustos": {"menuLugar": "abajo", "menuOcultas": ["ayudantes"], "botonForma": "relieve", "iconos": "bloques", "colores": {"oscuro": {"fondo": "#150a0b", "acento": "#ff9d4d"}}},
         "piezas": {"inicio": [["jugando", 2], ["entrar", 2], ["cpu", 1], ["ir-consola", 1]], "abajo": ["ritmo", "ram"]},
         "botones": [{"nombre": "Hacer de noche", "comando": "time set night", "confirmar": False}, {"nombre": "Regalo", "comando": "op Sofi_99", "confirmar": False}]}
    return {k: v for k, v in {**d, **cambios}.items() if v is not None}


MALOS = {
    "no es un objeto": [], "de otro programa": {"hola": 1}, "otra version": tema(version=99), "version con truco": tema(version=True), "sin nombre": tema(nombre=None), "nombre vacio": tema(nombre="  "),
    "nombre que no se ve": tema(nombre="\u3164"), "nombre enorme": tema(nombre="x" * 41), "nombre con salto": tema(nombre="a\nb"), "nombre al reves": tema(nombre="tema\u202egnp.exe"), "autor raro": tema(autor=7),
    "css crudo": tema(css="body{display:none}"), "css en los gustos": tema(gustos={"css": "*{}"}), "css en un color": tema(gustos={"colores": {"oscuro": {"fondo": "red;} body{display:none"}}}),
    "url en un color": tema(gustos={"color": "url(http://x)"}), "rol inventado": tema(gustos={"colores": {"oscuro": {"--sup": "#ffffff"}}}), "tema inventado": tema(gustos={"colores": {"azul": {}}}),
    "fondo inventado": tema(gustos={"fondo": "rayas"}), "quita Ajustes": tema(gustos={"menuOcultas": ["ajustes"]}), "lista en vez de opcion": tema(gustos={"fondo": ["liso"]}),
    "trae idioma": tema(apariencia={"idioma": "en"}), "trae tamaño de letra": tema(apariencia={"letra": "normal"}), "trae movimiento": tema(gustos={"movimiento": "normal"}),
    "zona inventada": tema(piezas={"techo": []}), "tamaño inventado": tema(piezas={"inicio": [["cpu", 3]]}), "tamaño con truco": tema(piezas={"inicio": [["cpu", True]]}), "pieza con html": tema(piezas={"abajo": ["<img src=x>"]}), "piezas sin fin": tema(piezas={"abajo": ["cpu"] * 61}),
    "imagen svg": tema(imagen="data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="), "imagen de internet": tema(imagen="https://ejemplo.com/a.png"), "imagen que no es": tema(imagen=url(b"hola que tal")),
    "imagen trampa": tema(imagen=url(png(50000, 50000, b"x"))), "fondo de imagen sin imagen": tema(gustos={"fondo": "imagen"}),
    "comando con salto": tema(botones=[{"nombre": "a", "comando": "say a\nop b"}]), "comando escondido": tema(botones=[{"nombre": "a", "comando": "say hola\u202e ytinrete"}]), "comando enorme": tema(botones=[{"nombre": "a", "comando": "x" * 301}]),
    "comando vacio": tema(botones=[{"nombre": "a", "comando": " / "}]), "boton ya aceptado": tema(botones=[{"nombre": "a", "comando": "b", "aceptado": True}]), "para ayudantes": tema(botones=[{"nombre": "a", "comando": "b", "ayudante": True}]),
    "deslizador pasado": tema(version=3, gustos={"redondeo": 29}), "deslizador con decimales": tema(version=3, gustos={"aire": 10.5}), "deslizador con css": tema(version=3, gustos={"borde": "1px;color:red"}), "deslizador con truco": tema(version=3, gustos={"borde": True}),
    "oculta un error": tema(version=3, gustos={"partesOcultas": ["alertas"]}), "sonido de internet": tema(version=3, gustos={"sonido": "https://ejemplo.com/a.mp3"}), "trae un sonido": tema(version=3, sonidos={"entra": "data:audio/wav;base64,AAAA"}),
    "muchos botones": tema(botones=[{"nombre": "a", "comando": "b"}] * 25), "pregunta rara": tema(botones=[{"nombre": "a", "comando": "b", "confirmar": "no"}]),
}


class PruebaArchivoTema(unittest.TestCase):
    """gustos.py: lo mismo que revisa la ventana, revisado otra vez."""
    def test_uno_bueno_pasa_y_uno_malo_no(self):
        for d in (tema(), tema(autor=None, botones=None, piezas=None, gustos=None, apariencia=None), tema(imagen=url(png())), tema(piezas={"inicio": [["pieza-del-futuro", 2]]})):
            gustos.revisar(d)
        for nombre, d in MALOS.items():
            with self.subTest(nombre), self.assertRaises(ValueError):
                gustos.revisar(json.loads(json.dumps(d)))

    def test_mide_cada_formato_sin_abrir_la_imagen(self):
        jpg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + struct.pack(">HH", 480, 640) + b"\x03" + b"\0" * 9
        webp = lambda t, d: b"RIFF" + struct.pack("<I", 4 + 8 + len(d)) + b"WEBP" + t + struct.pack("<I", len(d)) + d
        casos = [("png", png(640, 480), (640, 480)), ("jpeg", jpg, (640, 480)), ("webp", webp(b"VP8X", b"\0\0\0\0" + (639).to_bytes(3, "little") + (479).to_bytes(3, "little")), (640, 480)),
                 ("webp", webp(b"VP8L", b"\x2f" + (639 | 479 << 14).to_bytes(4, "little") + b"\0" * 5), (640, 480)), ("webp", webp(b"VP8 ", b"\0\0\0\x9d\x01\x2a" + struct.pack("<HH", 640, 480)), (640, 480)),
                 ("png", b"", None), ("jpeg", b"\xff\xd8\xff", None), ("jpeg", b"\xff\xd8" + b"\xff\xe0\x00\x00" * 3, None), ("webp", b"RIFF0000WEBPVP8X", None), ("png", jpg, None)]
        for tipo, datos, mide in casos:
            with self.subTest(tipo=tipo, mide=mide, n=len(datos)):
                self.assertEqual(gustos.medidas(tipo, datos), mide)

    def test_se_guarda_con_su_nombre_y_sin_pisar_nada(self):
        with tempfile.TemporaryDirectory() as c, mock.patch.object(gustos, "anotar"):
            nombres = [gustos.guardar(tema(nombre=n), c)["archivo"] for n in ("Fortaleza", "Fortaleza", "../../malo", "CON", "¡Ñandú 2!", "...", "a/b\\c:d*e")]
            self.assertEqual(nombres, ["Fortaleza.blocktheme", "Fortaleza (2).blocktheme", "malo.blocktheme", "Tema CON.blocktheme", "Ñandú 2.blocktheme", "Tema.blocktheme", "abcde.blocktheme"])
            self.assertEqual(sorted(os.listdir(c)), sorted(nombres))
            with open(os.path.join(c, "Fortaleza.blocktheme"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), tema())
            for d in MALOS.values():
                with self.assertRaises(ValueError):
                    gustos.guardar(d, c)
            self.assertEqual(len(os.listdir(c)), 7)

    def test_la_ventana_lo_guarda_por_el_servidor_de_verdad(self):
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        import servidor as S
        srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Manejador)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta)
        puerto = mock.patch.object(S, "PUERTO", [srv.server_address[1]])
        puerto.start()
        self.addCleanup(puerto.stop)

        def llamar(cuerpo, que="guardar"):
            con = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
            try:
                con.request("POST", "/api/gustos/" + que, body=json.dumps(cuerpo).encode("utf-8"), headers={"X-Token": S.TOKEN, "Content-Type": "application/json"})
                r = con.getresponse()
                return r.status, json.loads(r.read() or b"{}")
            finally:
                con.close()
        grande = tema(imagen=url(png(600, 600) + b"A" * 300_000))          # mas que una llamada comun: la imagen viaja dentro
        with mock.patch.object(gustos, "carpeta_descargas", return_value=carpeta), mock.patch.object(gustos, "anotar"):
            st, r = llamar({"datos": grande})
            self.assertEqual(st, 200, r)
            self.assertTrue(os.path.isfile(r["ruta"]))
            self.assertEqual(llamar({"datos": {"hola": 1}})[0], 400)
            self.assertEqual((llamar({"datos": grande}, "revisar"), llamar({"datos": MALOS["css crudo"]}, "revisar")[0]), ((200, {"ok": True}), 400))
        self.assertEqual(len(os.listdir(carpeta)), 1)

    def test_las_rutas_son_solo_de_esta_pc(self):
        import permisos
        import servidor
        for ruta in ("/api/gustos/guardar", "/api/gustos/revisar"):
            self.assertIn(ruta, servidor.RUTAS_LOCALES)
            self.assertIn(ruta, set().union(*permisos.RUTAS.values()))


class ConTemas(pi.ConNavegador):
    def abrir(self, g, lugar="temas"):
        g.p.evaluate("r => irA('ajustes/' + r)", lugar)
        g.quieta()

    def traer(self, g, d, nombre="mi.blocktheme"):
        g.p.locator("[data-cat=temas] input[type=file]").set_input_files(archivo(d, nombre))
        g.quieta()

    def usar(self, g, d):
        self.abrir(g)
        self.traer(g, d)
        g.tocar("#modal .botones .btn:last-child")
        g.p.locator("#avisos", has_text="puesto").wait_for()
        g.quieta()


class PruebaTraer(ConTemas):
    def test_se_ve_antes_de_cambiar_y_cancelar_no_toca_nada(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Piezas.quitar('inicio', 'ir-consola')")          # el tema la trae y esta persona no la tiene
            self.abrir(g)
            mira = "() => [document.body.className, JSON.stringify(document.body.dataset), document.body.style.cssText, document.querySelector('#menu').innerHTML, document.querySelector('.inicio-tarjetas').children.length]"
            antes = g.p.evaluate(GUARDADO), g.p.evaluate(mira)
            self.traer(g, tema())
            ventana = g.p.locator("#modal")
            self.assertIn("Fortaleza", ventana.inner_text())
            self.assertIn("Sofi_99", ventana.inner_text())
            self.assertIn("2 botones con comandos", ventana.inner_text())
            self.assertEqual(ventana.locator("iframe").count(), 2)
            ahora, luego = (g.p.frame_locator(f"#modal iframe >> nth={i}") for i in (0, 1))
            luego.locator("[data-pieza='inicio/ir-consola']").wait_for()
            self.assertEqual((ahora.locator("body").get_attribute("data-menu"), luego.locator("body").get_attribute("data-menu")), (None, "abajo"))
            self.assertEqual(ahora.locator("[data-pieza='inicio/ir-consola']").count(), 0)
            self.assertNotEqual(*(x.locator("body").evaluate("b => getComputedStyle(b).getPropertyValue('--acento')") for x in (ahora, luego)))
            self.assertEqual((g.p.evaluate(GUARDADO), g.p.evaluate(mira)), antes)          # el dibujo no toco la ventana de verdad
            self.assertEqual(g.problemas(), [])
            g.tocar("#modal .botones .btn:first-child")
            self.assertEqual((g.p.evaluate(GUARDADO), g.p.evaluate(mira)), antes)
            self.assertEqual(p.enviadas("/api/accion"), [])

    def test_usarlo_y_deshacer(self):
        with Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ fondo: 'liso', movimiento: 'menos' }); Apariencia.poner('letra', 'grande'); Piezas.poner('arriba', ['hora'])")
            antes = g.p.evaluate(GUARDADO)
            self.usar(g, tema())
            self.assertEqual(g.p.evaluate("[document.body.dataset.menu, document.body.dataset.iconos, Piezas.ids('inicio').length, Piezas.ids('abajo').join()]"), ["abajo", "bloques", 4, "ritmo,ram"])
            # lo que ayuda a leer es de la persona, no del tema
            self.assertEqual(g.p.evaluate("[Gustos.de('movimiento'), Apariencia.de('letra'), Gustos.de('fondo')]"), ["menos", "grande", "cielo"])
            self.assertEqual(g.p.evaluate(FIJO), {"logo": True, "inicio": True, "ajustes": True, "titulo": True, "avisos": True})
            self.assertEqual(g.p.locator("[data-tema=puesto]").inner_text().strip(), "Fortaleza")
            for i in range(2):          # cada tema de la lista tiene su dibujo
                g.p.frame_locator(f".tema-op iframe >> nth={i}").locator("[data-pieza='inicio/entrar']").wait_for(state="attached")
            g.tocar("#avisos .btn:has-text('Deshacer')")
            self.assertEqual(g.p.evaluate(GUARDADO), antes)
            self.assertEqual(g.p.evaluate("Temas.porRevisar().length"), 0)
            self.assertEqual(g.problemas(), [])

    def test_los_que_vienen_listos_son_temas_buenos_y_no_tocan_tus_piezas(self):
        for modo in ("oscuro", "claro"):
            with self.subTest(modo), Panel() as p, self.navegador.abrir(p, modo) as g:
                g.p.evaluate("Piezas.poner('inicio', [['mundo', 4]]); Gustos.poner({ menuLugar: 'arriba' })")
                for d in g.p.evaluate("Temas.listos().map(t => Temas.archivo(t))"):
                    gustos.revisar(d)
                self.abrir(g)
                for nombre in LISTOS:
                    g.tocar(f".tema-op:has-text('{nombre}') .btn:has-text('Usar')")
                    self.assertEqual(g.p.locator("[data-tema=puesto]").inner_text().strip(), nombre)
                    self.assertEqual(g.p.evaluate("[Piezas.leer().inicio, Gustos.de('menuLugar')]"), [[["mundo", 4]], "arriba"])
                    self.assertEqual(g.problemas(), [], nombre)
                    self.assertEqual(g.p.locator("#avisos .aviso:has-text('Tema puesto'):not(.saliendo)").count(), 1)
                self.assertEqual(g.p.evaluate("localStorage.getItem('temas')"), None)          # no ocupan lugar

    def test_uno_guardado_en_otro_orden_sigue_puesto(self):
        """La 1.8.1 guardaba los gustos en otro orden: el tema es el mismo."""
        with Panel() as p, self.navegador.abrir(p) as g:
            nombre = g.p.evaluate("""() => { Gustos.poner({ fondo: 'puntos', color: '#3366cc', menuLugar: 'arriba' });
              const d = Temas.ahora(), alReves = Object.fromEntries(Object.entries(d.gustos).reverse());
              localStorage.setItem('temas', JSON.stringify([{ nombre: 'El mío', datos: { ...d, gustos: alReves } }])); return (Temas.puesto() || {}).nombre; }""")
            self.assertEqual(nombre, "El mío")

    def test_volver_al_de_antes_otro_dia(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ fondo: 'puntos' })")
            self.usar(g, tema(botones=None))
            with g.p.expect_navigation():
                g.p.reload()
            g.quieta()
            self.assertEqual(g.p.evaluate("document.body.dataset.menu"), "abajo")
            g.p.evaluate("Temas.pintar()")          # antes de verse
            self.abrir(g)
            g.p.frame_locator(".tema-op iframe >> nth=1").locator("[data-pieza='inicio/cpu']").wait_for(state="attached")
            g.tocar("[data-cat=temas] .btn:has-text('Volver a')")
            self.assertEqual(g.p.evaluate("[Gustos.de('fondo'), Gustos.de('menuLugar')]"), ["puntos", "izquierda"])
            self.assertEqual(g.p.locator("[data-cat=temas] .btn:has-text('Volver a')").count(), 0)
            # sigue en la lista: se puede usar otra vez, o quitarlo
            self.assertEqual(g.p.locator(".tema-op b").all_inner_texts(), ["BlockDeck", "Fortaleza", *LISTOS, *DE_ANTES])
            g.tocar("[aria-label='Quitar el tema: Fortaleza']")
            g.tocar("#modal .botones .btn:last-child")
            self.assertEqual(g.p.locator(".tema-op").count(), 1 + len(LISTOS + DE_ANTES))
            self.assertEqual(g.problemas(), [])

    def test_volver_a_como_viene_de_fabrica(self):
        with Panel() as p, self.navegador.abrir(p, "claro") as g:
            self.usar(g, tema())
            g.tocar(".tema-op:first-child .btn:has-text('Usar')")
            g.p.locator("#avisos", has_text="BlockDeck").wait_for()
            self.assertEqual({k: v for k, v in g.p.evaluate(GUARDADO).items() if v is not None and k not in ("idioma",)}, {"tema": "claro"})

    def test_uno_malo_no_cambia_nada_y_lo_dice(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ fondo: 'degradado' })")
            self.abrir(g)
            antes = g.p.evaluate(GUARDADO)
            g.esperados.add("/api/gustos/revisar")
            for nombre, d in {**MALOS, "roto": "{ esto no es", "proto": '{"blockhost": "tema", "version": 2, "nombre": "a", "__proto__": {"x": 1}}'}.items():
                with self.subTest(nombre):
                    self.traer(g, d)
                    error = g.p.locator("[data-cat=temas] .error-campo")
                    error.wait_for()
                    self.assertIn("No cambié nada", error.inner_text())
                    self.assertLess(len(error.inner_text()), 400)
                    self.assertFalse(g.p.locator("#modal").is_visible())
                    self.assertEqual(g.p.evaluate(GUARDADO), antes)
                    # la ventana lo nota sola: Python es la segunda revision, no la unica (menos la imagen, que se mide alla)
                    if not isinstance(d, str) and nombre not in ("imagen trampa", "imagen que no es"):
                        self.assertNotEqual(g.p.evaluate("d => problemasTema(d)", d), [])
            self.assertEqual(g.problemas(), [])

    def test_una_pieza_de_una_version_mas_nueva_se_ignora_y_se_dice(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.abrir(g)
            self.traer(g, tema(piezas={"inicio": [["pieza-del-futuro", 2], ["cpu", 1]]}))
            self.assertIn("más nueva", g.p.locator("#modal").inner_text())
            g.tocar("#modal .botones .btn:last-child")
            self.assertEqual(g.p.evaluate("Piezas.leer().inicio"), [["cpu", 1]])

    def test_con_imagen_de_fondo(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.usar(g, tema(imagen=url(png(40, 20)), gustos={"fondo": "imagen"}, botones=None))
            self.assertEqual(g.p.evaluate("document.body.dataset.fondo"), "imagen")
            g.tocar("#avisos .btn:has-text('Deshacer')")
            self.assertEqual(g.p.evaluate("[document.body.dataset.fondo ?? null, localStorage.getItem('fondoImagen')]"), [None, None])

    def test_una_personalizacion_de_la_1_6_sigue_valiendo(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.usar(g, bueno())
            self.assertEqual(g.p.evaluate("Piezas.leer().inicio.slice(0, 2)"), [["mundo", 2], ["cpu", 1]])
            self.assertEqual(g.p.evaluate("[localStorage.getItem('tema'), Apariencia.de('letra'), Apariencia.de('acento'), Gustos.de('fondo')]"), ["claro", "grande", "verde", "degradado"])
            self.assertEqual(g.problemas(), [])


class PruebaGuardarTema(ConTemas):
    def guardar(self, g, nombre="Mi casa"):
        self.abrir(g)
        g.tocar("[data-cat=temas] .btn:has-text('Guardar en un archivo')")
        g.escribir("#modal .campo:nth-child(1) input", nombre)

    def test_no_lleva_nada_tuyo_ni_tus_botones(self):
        with Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ menuLugar: 'arriba', movimiento: 'menos' }); Apariencia.poner('letra', 'enorme'); Apariencia.poner('acento', 'rosa')")
            self.guardar(g)
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#avisos", has_text="Descargas").wait_for()
            d = p.gustos_guardados
            self.assertEqual(d, {"blockdeck": "tema", "version": 2, "nombre": "Mi casa", "apariencia": {"acento": "rosa"}, "gustos": {"menuLugar": "arriba"}, "piezas": {}})
            gustos.revisar(d)
            self.assertIn("Mi casa", g.p.locator(".temas-lista").inner_text())
            self.assertEqual(g.problemas(), [])

    def test_con_botones_solo_si_lo_pides_y_viendo_los_comandos(self):
        with Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p) as g:
            self.guardar(g)
            self.assertEqual(g.p.locator("#modal code:visible").count(), 0)
            g.tocar("#modal .interruptor")
            self.assertEqual(g.p.locator("#modal code:visible").all_inner_texts(), [b["comando"] for b in pi.BOTONES])
            self.assertEqual(g.problemas(), [])
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#avisos", has_text="Descargas").wait_for()
            self.assertEqual(p.gustos_guardados["botones"], [{"nombre": b["nombre"], "comando": b["comando"], "confirmar": b.get("confirmar", False)} for b in pi.BOTONES])

    def test_sin_nombre_no_se_guarda(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.guardar(g, "  ")
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#modal .error-campo").wait_for()
            self.assertEqual(p.enviadas("/api/gustos/guardar"), [])

    def test_lo_guardado_se_trae_igual_en_otra_pc(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            g.p.evaluate("Gustos.poner({ iconos: 'clasico', colores: { claro: { fondo: '#ffeedd' } } }); Piezas.poner('inicio', [['mundo', 4]]); Piezas.poner('abajo', [])")
            esta = g.p.evaluate(GUARDADO)
            self.guardar(g)
            g.tocar("#modal .botones .btn:last-child")
            g.p.locator("#avisos", has_text="Descargas").wait_for()
            d = p.gustos_guardados
        with Panel() as p, self.navegador.abrir(p) as g:
            self.usar(g, d)
            self.assertEqual(g.p.evaluate(GUARDADO), esta)


class PruebaBotonesDeUnTema(ConTemas):
    def test_llegan_apagados_y_se_aceptan_uno_por_uno(self):
        with Panel(botones=pi.BOTONES) as p, self.navegador.abrir(p) as g:
            suyos = len(pi.BOTONES)
            self.usar(g, tema())
            self.assertEqual(p.enviadas("/api/accion"), [])          # nada llego al servidor
            g.p.evaluate("irA('inicio')")
            self.assertEqual(g.p.locator(".botones-propios .btn:has-text('Regalo')").count(), 0)
            self.abrir(g, "botones")
            filas = g.p.locator(".por-revisar")
            self.assertEqual(filas.locator("code").all_inner_texts(), ["time set night", "op Sofi_99"])
            self.assertNotIn("Cuidado", filas.nth(0).inner_text())
            self.assertIn("Cuidado", filas.nth(1).inner_text())
            self.assertIn("control total", filas.nth(1).inner_text())
            self.assertEqual(g.problemas(), [])
            filas.nth(0).locator(".btn:has-text('Aceptar')").click()
            g.quieta()
            enviado = p.enviadas("/api/accion")
            self.assertEqual(len(enviado), 1)
            self.assertEqual(len(enviado[0]["botones"]), suyos + 1)
            self.assertEqual({k: enviado[0]["botones"][-1][k] for k in ("nombre", "comando", "ayudante")}, {"nombre": "Hacer de noche", "comando": "time set night", "ayudante": False})
            self.assertEqual(filas.count(), 1)
            filas.nth(0).locator(".btn:has-text('Quitar')").click()
            g.quieta()
            self.assertEqual(filas.count(), 0)
            self.assertEqual(len(p.enviadas("/api/accion")), 1)
            self.assertEqual(g.problemas(), [])

    def test_uno_peligroso_pregunta_siempre_antes_de_mandarse(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.usar(g, tema(botones=[{"nombre": "Regalo", "comando": "/minecraft:op Sofi_99", "confirmar": False}]))
            self.abrir(g, "botones")
            self.assertIn("Cuidado", g.p.locator(".por-revisar").inner_text())
            g.tocar(".por-revisar .btn:has-text('Aceptar')")
            self.assertTrue(p.enviadas("/api/accion")[0]["botones"][-1]["confirmar"])

    def test_si_no_se_pudo_guardar_sigue_por_revisar(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            self.usar(g, tema())
            self.abrir(g, "botones")
            g.esperados.add("/api/accion")
            p.fallar("/api/accion", 400, "Caben hasta 24 botones. Borra alguno.")
            g.tocar(".por-revisar .btn:has-text('Aceptar')")
            self.assertEqual(g.p.locator(".por-revisar").count(), 2)

    def test_quien_no_es_dueno_no_recibe_botones(self):
        with Panel(modo="agente", permiso="ayudante") as p, self.navegador.abrir(p) as g:
            self.usar(g, tema())
            self.assertEqual(g.p.evaluate("document.body.dataset.menu"), "abajo")
            self.assertEqual(g.p.evaluate("Temas.porRevisar()"), [])
            self.assertEqual(g.p.locator(".por-revisar:visible").count(), 0)


class PruebaMismaLista(ConTemas):
    def test_la_ventana_y_python_aceptan_lo_mismo(self):
        """Las dos leen js/opciones.js; aqui se cuida lo que la ventana escribe aparte: roles, menu, zonas y claves con reglas propias."""
        with Panel() as p, self.navegador.abrir(p) as g:
            js = g.p.evaluate("""() => ({ claves: Object.keys(REGLAS_TEMA), roles: ROLES_COLOR.map(r => r[0]), menu: menuOcultables(), mueve: menuMovibles(), zonas: Object.keys(PIEZAS_NORMAL), tamanos: TAMANOS_PIEZA.map(t => t[0]) })""")
            self.assertEqual(sorted(js["claves"]), sorted([*gustos.OPCIONES, *gustos.DESLIZADORES, "color", "colores", "menuOcultas", "menuOrden", "partesOcultas"]))
            self.assertEqual((sorted(js["roles"]), sorted(js["menu"]), sorted(js["mueve"]), sorted(js["zonas"]), js["tamanos"]),
                             (sorted(gustos.ROLES), sorted(gustos.MENU + ("ayuda",)), sorted(gustos.MENU), sorted(gustos.ZONAS), list(gustos.TAMANOS)))
            for clave, (minimo, maximo) in gustos.DESLIZADORES.items():
                for v in ("", minimo, maximo, minimo - 1, maximo + 1, "5", None):
                    with self.subTest(clave=clave, v=v):
                        self.assertEqual(g.p.evaluate("([k, v]) => REGLAS_GUSTOS[k][1](v)", [clave, v]), bool(gustos._gusto(clave, v)))
            for nombre, d in {"bueno": tema(), "con imagen": tema(imagen=url(png())), "pieza nueva": tema(piezas={"abajo": ["pieza-del-futuro"]}), "de la 1.9": tema(version=3, gustos={"redondeo": 20, "partesOcultas": ["mineral"], "sonido": "retro"})}.items():
                self.assertEqual(g.p.evaluate("d => problemasTema(d)", d), [], nombre)
                gustos.revisar(d)

    def test_lo_raro_lo_juzgan_igual(self):
        casos = [tema(version=3.0), tema(gustos={"redondeo": 20.0}), tema(gustos={"redondeo": 20.5}), tema(gustos={"redondeo": True}), tema(piezas={"inicio": [["cpu", 1.0]]}), {**tema(), "blockdeck": "tema", "blockhost": "otro"},
                 {**tema(), "blockdeck": "otro", "blockhost": "tema"}, tema(gustos={"colores": {"oscuro": {"menu": "#101010"}}}), tema(gustos={"colores": {"oscuro": {"nada": "#101010"}}})]
        with Panel() as p, self.navegador.abrir(p) as g:
            for d in casos:
                try:
                    aqui = gustos.revisar(d) is None
                except ValueError:
                    aqui = False
                with self.subTest(d=json.dumps(d)[:200]):
                    self.assertEqual(g.p.evaluate("t => !problemasTema(JSON.parse(t)).length", json.dumps(d)), aqui)

    def test_un_rol_nuevo_pide_la_version_nueva(self):
        with Panel() as p, self.navegador.abrir(p) as g:
            for rol, version in (("fondo", 2), ("menu", 4), ("dormido", 4)):
                self.assertEqual(g.p.evaluate("r => Temas.versionDe({ gustos: { colores: { oscuro: { [r]: '#101010' } } } })", rol), version, rol)

    def test_uno_hecho_para_oscuro_se_pone_en_oscuro(self):
        with Panel() as p, self.navegador.abrir(p, "claro") as g:
            g.p.evaluate("Temas.usar({ nombre: 'Noche', datos: Temas.datosDe({ gustos: { modo: 'oscuro' } }) })")
            self.assertEqual(g.p.evaluate("[localStorage.getItem('tema'), document.body.classList.contains('oscuro')]"), ["oscuro", True])
            g.tocar("#avisos .btn:has-text('Deshacer')")
            self.assertEqual(g.p.evaluate("[localStorage.getItem('tema'), document.body.classList.contains('oscuro')]"), ["claro", False])
            # otro dia: "Volver a" tambien devuelve el claro, pero solo si el tema lo habia cambiado
            g.p.evaluate("Temas.usar({ nombre: 'Noche', datos: Temas.datosDe({ gustos: { modo: 'oscuro' } }) }); Temas.volver()")
            self.assertEqual(g.p.evaluate("localStorage.getItem('tema')"), "claro")
            g.p.evaluate("Temas.usar({ nombre: 'Puntos', datos: Temas.datosDe({ gustos: { fondo: 'puntos' } }) }); aplicarTema('oscuro'); Temas.volver()")
            self.assertEqual(g.p.evaluate("localStorage.getItem('tema')"), "oscuro")

    def test_lo_nuevo_es_de_verdad_nuevo_y_existe(self):
        """`nuevo` decide la version del archivo: si le falta una clave, una PC con la 1.8 rechazaria el tema sin decir por que."""
        de_la_18 = {"menuLugar": 3, "menuNombres": 3, "fondo": 6, "botonForma": 3, "botonEsquinas": 4, "tarjeta": 4, "iconos": 3, "tipo": 3, "esquinas": 2, "ancho": 2}
        nuevo, de_la_112 = gustos.LISTA["nuevo"], ["dibujo", "enGrande", "versionLugar", "tipoNumeros", "imagenModo", "dibujosVacios", "avatares", "cieloColores", "modo", "velo"]
        self.assertEqual([str(v) for v in gustos.VERSIONES[1:]], list(nuevo))
        self.assertEqual(sorted(nuevo["3"]["claves"]), sorted({*gustos.OPCIONES, *gustos.DESLIZADORES, "partesOcultas"} - set(de_la_18) - set(de_la_112) - {"fotoTamano"}))
        self.assertEqual(nuevo["5"], {"claves": ["fotoTamano"], "valores": {}})
        self.assertEqual(nuevo["4"], {"claves": de_la_112, "valores": {"iconos": ["color", "fichas", "tonos"]}, "roles": ["menu", "consola", "borde", "suave", "info", "dormido"]})          # las de la 1.9 a la 1.11 rechazan una clave que no conocen
        for clave, cuantas in de_la_18.items():
            nuevas = [v for n in nuevo.values() for v in n["valores"].get(clave, [])]
            self.assertEqual(set(nuevas) - set(gustos.OPCIONES[clave]), set(), clave)
            self.assertEqual(len(gustos.OPCIONES[clave]) - len(nuevas), cuantas, clave)


if __name__ == "__main__":
    unittest.main()
