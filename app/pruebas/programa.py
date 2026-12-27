"""La app entera vista como un solo modulo, para las pruebas.

    from pruebas.programa import S             S.accion, S.DATOS...  sin saber en que archivo de app/ vive cada cosa
    mock.patch.object(S, "anotar", ...)  lo cambia en todos los modulos que lo usan, y luego lo deja como estaba
    otra = cargar_copia()                una app nueva y aparte (con las carpetas que digan HOME, LOCALAPPDATA...)
"""
import importlib
import os
import sys
import tempfile

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if APP not in sys.path:
    sys.path.insert(0, APP)

PARTES = ("servidor", "nucleo", "ventanas", "lugar", "sesiones", "ordenes", "red", "conexion", "diagnostico", "analizador", "progreso", "diario", "pasos", "cambios", "imagenes",
          "versiones", "modpacks", "traidos", "datapacks", "editor", "preparar_mundo", "crear", "cambiar", "para_jugar", "paquete", "llevar_mundo", "actualizar", "autoapagado", "seguridad", "proyecto", "respaldos", "agenda", "consolas", "acciones", "reporte", "paso", "amigo", "pin", "varios", "desinstalar", "instalado", "botones", "bandeja", "ventana_aparte", "burbuja", "avisos", "segundo_plano", "afuera", "nombre_fijo", "espera_lista", "mods_jugador")


def comprobar(modulos):
    """Una prueba nunca abre la app con los datos de la persona, aunque haya cambiado las variables."""
    temporal, datos = (os.path.normcase(os.path.realpath(r)) for r in (tempfile.gettempdir(), modulos["nucleo"].DATOS))
    if not datos.startswith(temporal + os.sep):
        raise AssertionError(f"{datos} no es una carpeta temporal: las pruebas no usan los datos de verdad")
    return modulos


class Programa:
    def __init__(self, modulos):
        object.__setattr__(self, "modulos", modulos)
        object.__setattr__(self, "_antes", {})

    def _con(self, nombre):
        return [m for m in self.modulos.values() if nombre in vars(m)]

    def __getattr__(self, nombre):
        for m in self._con(nombre):
            return getattr(m, nombre)
        raise AttributeError(nombre)

    def __setattr__(self, nombre, valor):
        donde = self._con(nombre)
        if not donde:
            raise AttributeError(nombre)
        self._antes.setdefault(nombre, []).append([(m, getattr(m, nombre)) for m in donde])
        for m in donde:
            setattr(m, nombre, valor)

    def __delattr__(self, nombre):
        """Lo que llama mock.patch al terminar: cada modulo vuelve a tener lo suyo."""
        for m, valor in self._antes[nombre].pop():
            setattr(m, nombre, valor)


def cargar_copia():
    antes = {m: sys.modules.pop(m) for m in PARTES if m in sys.modules}
    try:
        return Programa(comprobar({m: importlib.import_module(m) for m in PARTES}))
    finally:
        for m in PARTES:
            sys.modules.pop(m, None)
        sys.modules.update(antes)


def __getattr__(nombre):
    """S se carga la primera vez que alguien la pide: cargar la app ya crea su carpeta de datos."""
    if nombre != "S":
        raise AttributeError(nombre)
    globals()["S"] = Programa(comprobar({m: importlib.import_module(m) for m in PARTES}))
    return globals()["S"]
