"""Todo mensaje de Python que llega a la app tiene ingles en web/idiomas/en-servidor.js.
(Las palabras, tildes y largo los vigila prueba_textos.py.)

    cd app && python -m unittest pruebas.prueba_mensajes
    cd app && python pruebas/extraer_mensajes.py --faltan      los que faltan, con su archivo
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import extraer_mensajes  # noqa: E402
import extraer_textos  # noqa: E402

NODE = shutil.which("node")
# se leen en la terminal de Linux o en Discord: la app nunca los traduce
SOLO_TERMINAL = {"minipc/alerta_discord.py", "minipc/seguridad.sh", "minipc/instalar-respaldos.sh"}
SIN_INGLES = {
    # lo que imprime `BlockHost --servidor` / `--codigo` en la terminal
    "Contraseña de Linux (solo para instalar el acceso con código): ",
    "\nTu PC: 7\n\n    Código:  7\n\nEn la otra PC abre BlockHost, toca En otra PC y luego Sí",
    "(El código vale 7 minutos.)",
    "Este programa solo funciona en la PC del servidor, con Linux.",
    "Muestra guardada en 7 (salud: 7)",
    # los ven los jugadores dentro de Minecraft
    "El servidor se está prendiendo. Vuelve a entrar en 1 minuto.",
    "Servidor dormido - entra para despertarlo",
    # interno del despertador, no sale de ahi
    "plazo vencido",
}
# textos armados con una palabra que cambia: el extractor la ve como "7", aqui va completa, como llega de verdad
ARMADOS = {
    "Instalar el 7 7": ["Instalar el mod Sodium", "Instalar el plugin Vault"],
    "Actualizar el 7 7": ["Actualizar el mod sodium.jar", "Actualizar el plugin Vault.jar"],
    "Volver los 7s a la copia 7": ["Volver los mods a la copia mods-respaldo-1", "Volver los plugins a la copia mods-respaldo-1"],
    "El servidor no prendió con los cambios. 7\n\n77": [
        "El servidor no prendió con los cambios. Todo quedó como estaba y el servidor volvió a prender.",
        "El servidor no prendió con los cambios. Todo quedó como estaba, pero el servidor sigue sin prender. Mira por qué en Inicio."],
    " Faltó 7: nunca ha entrado al servidor. Agrégalo cuando juegues ese mundo.": [],
    "Lista guardada.7": ["Lista guardada.", "Lista guardada. Faltó Ana: nunca ha entrado al servidor. Agrégalo cuando juegues ese mundo."],
    "Lista blanca 7.": ["Lista blanca prendida.", "Lista blanca apagada."],
    "Lista blanca 7. Se aplica al prender el servidor.": ["Lista blanca prendida. Se aplica al prender el servidor.",
                                                         "Lista blanca apagada. Se aplica al prender el servidor."],
    "Lista blanca 7, pero falta reiniciar el servidor para que se note. (7)": [
        "Lista blanca prendida, pero falta reiniciar el servidor para que se note. (La consola del servidor no contestó. Prueba otra vez.)"],
    "7 No se cambió nada.": ["No se pudo apagar el servidor. Prueba otra vez. No se cambió nada."],
    "7 Los cambios se deshicieron.": ["No hay un servidor creado en esta PC. Los cambios se deshicieron."],
    "7 Siguen pendientes.": ["No hay un servidor creado en esta PC. Los cambios se deshicieron. Siguen pendientes."],
    "No se pudo 7 el servidor: 7": [f"No se pudo {v} el servidor: x" for v in ("prender", "apagar", "reiniciar")],
}


def _para_la_app():
    """[(archivo, linea, texto)] de lo que puede salir en la app, con los textos armados ya completos."""
    return [(a, n, t) for a, n, texto in extraer_mensajes.mensajes() if a not in SOLO_TERMINAL and texto not in SIN_INGLES
            for t in ARMADOS.get(texto, [texto])]


@unittest.skipUnless(NODE, "hace falta node")
class PruebaMensajes(unittest.TestCase):
    maxDiff = None

    def test_todos_tienen_ingles(self):
        lista = _para_la_app()
        self.assertGreater(len(lista), 400)
        faltan = set(extraer_textos.sin_traduccion([t for _, _, t in lista]))
        self.assertFalse(faltan, "sin ingles en en-servidor.js:\n" + "\n".join(f"{a}:{n}  {t!r}" for a, n, t in lista if t in faltan))

    def test_el_ingles_no_deja_pedazos_en_espanol(self):
        textos = sorted({t for _, _, t in _para_la_app()})
        r = subprocess.run([NODE, os.path.join(AQUI, "revisar_idiomas.js"), extraer_textos.WEB, "--traducir"], input=json.dumps(textos),
                           capture_output=True, text=True, encoding="utf-8", check=True)
        espanol = re.compile(r"[áéíóúñ¿¡]|\b(el|la|los|de|que|servidor|mundo|no se|otra|esta)\b", re.I)
        malos = [f"{t!r} -> {en!r}" for t, en in zip(textos, json.loads(r.stdout)) if espanol.search(en.replace("--servidor", "").replace("-antes-de-restaurar-", ""))]
        self.assertFalse(malos, "\n".join(malos))

    def test_las_excepciones_siguen_existiendo(self):
        textos = {t for _, _, t in extraer_mensajes.mensajes()}
        self.assertEqual((SIN_INGLES | set(ARMADOS)) - textos, set())


if __name__ == "__main__":
    unittest.main()
