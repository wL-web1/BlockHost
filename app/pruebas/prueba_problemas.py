# revisar: 120 s por prueba
"""La tarjeta de problemas de Inicio: una causa principal, lo demas plegado, y botones de una lista fija que nunca borran nada."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402
from prueba_interfaz import DOS_FALTAN as DOS, FALTA, JAVA_VIEJA as JAVA, NADIE_SABE  # noqa: E402
from programa import S  # noqa: E402

CHUNKY = FALTA.format("Chunky", "chunky")
NO_ENTRA = "[18:20:12] [Server thread/INFO]: Disconnecting Griefer99 (/192.168.1.80:51234): You are not white-listed on this server!\n"
PIE = "#pag-inicio .diag .problema-pie"
BOTONES = f"{PIE} .btn:not(.cerrar), #pag-inicio .diag .mas-opciones .btn"


class ConTarjeta(pi.ConNavegador):
    def abrir(self, registro="", problemas=None, **panel):
        p = self.enterContext(Panel(**{"servidor": "apagado", "registro": registro, "problemas": problemas, **panel}))
        g = self.enterContext(self.navegador.abrir(p))
        g.quieta()
        g.p.locator("#pag-inicio .diag").wait_for()
        return p, g

    def botones(self, g):
        """El que se ve y los de "Más opciones"."""
        return [t.strip() for t in g.p.locator(BOTONES).all_text_contents()]

    def tocar(self, g, texto):
        b = g.p.locator(BOTONES, has_text=texto)
        if not b.is_visible():
            g.p.locator("#pag-inicio .diag .mas-opciones summary").click()
        b.click()

    def aceptar(self, g):
        g.p.locator("#modal .botones .btn:last-child").click()


class ElInforme(ConTarjeta):
    """Copiar para pedir ayuda y Ver registro nunca dan un informe vacio: esperan a la revision que ya corre, y si falla lo dicen."""
    # como recien abierta: todavia no hay informe, la revision ya va en camino y contesta cuando la prueba quiere
    RECIEN = """() => {
      const ini = PAGINAS.inicio, real = window.fetch.bind(window);
      window.__copiado = []; window.__pedidas = 0;
      navigator.clipboard.writeText = async t => { window.__copiado.push(t); };
      const puerta = new Promise(r => { window.__contestar = r; });
      window.fetch = async (u, ...a) => { if (String(u).includes('/api/diagnostico')) { window.__pedidas++; await puerta; } return real(u, ...a); };
      ini.d = null; ini.revisar(false);
    }"""

    def recien(self, falla=False):
        p, g = self.abrir(CHUNKY)
        if falla:
            p.fallar("/api/diagnostico", texto="La PC no contesta")
            g.esperados.add("/api/diagnostico")
        g.p.evaluate(self.RECIEN)
        return g

    def pedir(self, g, que):
        g.p.evaluate("que => { window.__listo = false; PAGINAS.inicio[que]().then(() => { window.__listo = true; }); }", que)
        g.p.wait_for_timeout(200)
        antes = g.p.evaluate("[window.__listo, window.__copiado.length, document.querySelectorAll('.registro-diag').length]")
        g.p.evaluate("window.__contestar()")
        g.quieta()
        self.assertEqual(antes, [False, 0, 0])          # mientras no contesta no copia ni ensena nada

    def test_copiar_espera_la_revision_que_ya_corre(self):
        g = self.recien()
        self.pedir(g, "copiarAyuda")
        self.assertEqual(g.p.evaluate("[window.__pedidas, window.__copiado.length]"), [1, 1])
        self.assertIn("chunky", g.p.evaluate("window.__copiado[0]").lower())
        self.assertNotIn("(vacío)", g.p.evaluate("window.__copiado[0]"))

    def test_ver_registro_espera_la_revision_que_ya_corre(self):
        g = self.recien()
        self.pedir(g, "verRegistro")
        self.assertIn("chunky", g.p.locator(".registro-diag").inner_text().lower())

    def no_pudo(self, que):
        g = self.recien(falla=True)
        self.pedir(g, que)
        g.p.locator(".aviso.mal", has_text="La PC no contesta").wait_for()
        self.assertEqual(g.p.evaluate("[window.__copiado.length, document.querySelectorAll('.registro-diag').length]"), [0, 0])

    def test_si_no_se_pudo_revisar_no_copia_y_lo_dice(self):
        self.no_pudo("copiarAyuda")

    def test_si_no_se_pudo_revisar_no_ensena_un_registro_vacio(self):
        self.no_pudo("verRegistro")


class LaTarjeta(ConTarjeta):
    def test_una_causa_principal_y_lo_demas_plegado(self):
        p, g = self.abrir(DOS + NO_ENTRA)
        self.assertEqual(g.p.locator(".diag .problema h3, .diag .problema .problema-titulo").first.inner_text(), "Falta el mod Cardinal Components")
        # un solo boton, y lo tecnico no se ve hasta pedirlo
        self.assertEqual(g.p.locator(PIE + " .btn").count(), 1)
        self.assertFalse(g.p.locator(".diag .problema-linea").is_visible())
        self.assertIn("which is missing", g.p.locator(".diag .problema-linea").text_content())
        tambien = g.p.locator(".diag details:not(.mas-opciones)")
        self.assertEqual(tambien.locator("summary").inner_text().strip(), "También pasó (2)")
        self.assertFalse(tambien.locator(".alerta").first.is_visible())
        tambien.locator("summary").click()
        self.assertEqual(tambien.locator(".alerta:visible").count(), 2)
        self.assertEqual(g.problemas(), [])

    def test_no_reconocida_en_amarillo_y_con_la_ayuda_primero(self):
        p, g = self.abrir(problemas=[NADIE_SABE])
        self.assertEqual(g.p.locator(".diag.grave").count(), 0)
        self.assertEqual(g.p.locator(PIE + " .btn:not(.cerrar)").all_inner_texts(), ["Copiar para pedir ayuda"])
        self.assertIn("Ver respaldos", self.botones(g))
        self.assertEqual(g.problemas(), [])

    def test_java_se_repara_con_un_boton(self):
        p, g = self.abrir(JAVA)
        self.assertNotIn("sudo", g.p.locator(".diag").inner_text())
        self.tocar(g, "Reparar Java")
        g.quieta()
        self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "reparar_java"}])

    def test_buscar_el_que_falta_abre_la_tienda_con_el_nombre(self):
        p, g = self.abrir(CHUNKY)
        self.tocar(g, "Buscar Cardinal Components")
        g.quieta()
        self.assertEqual([d["q"] for d in p.enviadas("/api/mods/buscar")], ["Cardinal Components"])
        self.assertEqual(g.p.locator("#pag-mods input[type=search]").input_value(), "Cardinal Components")

    def test_solo_un_dato_no_pone_botones_de_arreglar(self):
        p, g = self.abrir(NO_ENTRA, servidor="prendido")
        self.assertEqual(g.p.locator(PIE).count(), 0)
        self.assertEqual(g.p.locator(".diag .alerta .btn", has_text="Dejar entrar a Griefer99").count(), 1)


class DesactivarElMod(ConTarjeta):
    def test_pregunta_respalda_y_luego_lo_apaga(self):
        p, g = self.abrir(CHUNKY)
        self.tocar(g, "Desactivar Chunky")
        g.p.locator("#modal").get_by_text("no se borra").wait_for()
        self.assertEqual(p.enviadas("/api/accion"), [])
        self.aceptar(g)
        g.quieta()
        self.assertEqual(p.enviadas("/api/accion"), [{"tipo": "respaldo_ahora"}, {"tipo": "mods_apagar", "archivos": ["chunky-1.4.23.jar"], "cuando": "ahora"}])
        self.assertEqual(g.problemas(), [])

    def test_si_dice_que_no_no_pasa_nada(self):
        p, g = self.abrir(CHUNKY)
        self.tocar(g, "Desactivar Chunky")
        g.p.locator("#modal .botones .btn").first.click()
        g.quieta()
        self.assertEqual(p.enviadas("/api/accion"), [])

    def test_varios_que_fallan_se_apagan_juntos(self):
        """De uno en uno no se podria: con el otro roto el servidor no prende y el cambio se deshace."""
        p, g = self.abrir(DOS)
        self.tocar(g, "Desactivar los 2 mods")
        g.p.locator("#modal").get_by_text("Lithium, Chunky").wait_for()
        self.aceptar(g)
        g.quieta()
        self.assertEqual(p.enviadas("/api/accion")[-1]["archivos"], ["lithium-0.14.3.jar", "chunky-1.4.23.jar"])

    def test_sin_respaldo_no_se_toca_nada(self):
        p, g = self.abrir(CHUNKY)
        p._a_respaldo_ahora = lambda d: (False, "El disco está lleno.")
        self.tocar(g, "Desactivar Chunky")
        self.aceptar(g)
        g.quieta()
        self.assertEqual([d["tipo"] for d in p.enviadas("/api/accion")], ["respaldo_ahora"])

    def test_un_nombre_del_registro_que_no_esta_en_el_servidor_no_se_manda(self):
        p, g = self.abrir(FALTA.format("Raro", "raro"))
        self.tocar(g, "Desactivar Raro")
        g.quieta()
        self.assertEqual(p.enviadas("/api/accion"), [])
        self.assertEqual(g.p.locator("#pag-mods:visible, .pagina.visible #pag-mods").count(), 1)

    def test_sin_causa_segura_no_se_ofrece(self):
        p, g = self.abrir("Mod 'Chunky' (chunky) 1.0 is incompatible with any version of mod 'Lithium' (lithium), but a matching version is present: 0.14.3!")
        self.assertFalse([b for b in self.botones(g) if b.startswith("Desactivar")])

    def test_quien_no_puede_no_ve_los_botones(self):
        p, g = self.abrir(CHUNKY, modo="agente", permiso="mirar")
        self.assertFalse([b for b in self.botones(g) if b.startswith("Desactivar")])


class LosArreglos(unittest.TestCase):
    def test_java_se_arregla_en_la_app_y_nunca_con_un_comando(self):
        for texto in (JAVA, "bash: java: command not found", "ERROR: Unsupported Java detected (62.0). Only up to Java 15 is supported."):
            p = S.explicar_errores(texto)[0]
            self.assertEqual(p["arreglo"], {"accion": {"tipo": "reparar_java"}, "texto": "Reparar Java"}, p["id"])
            self.assertNotIn("sudo", p["texto"])


if __name__ == "__main__":
    unittest.main()
