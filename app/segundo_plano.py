"""BlockDeck junto al reloj (Windows): la ventana se cierra y devuelve su memoria; siguen el servidor local, la sesion y los avisos.

`Residente` decide que hace la X, cuando se ve el icono y que ofrece su menu. La ventana corre en otro programa (ventana_aparte.py) y el
icono en su propio hilo (bandeja.py). En Linux y en el navegador no hay Residente: todo sigue como siempre.
"""
import json
import os
import threading
import time

import avisos
import idiomas
import permisos
import pin
from acciones import accion
from actualizar import SECCION_OK, aplicar_escondida
from bandeja import Bandeja
from cambios import _pendientes
from diario import esperar
from lugar import EN_USO
from nucleo import DATOS, OPERACION, anotar, cargar, guardar
from sesiones import SESION, _winsrv
from ventana_aparte import Ventana
from ventanas import APARTE, ESPERA_CERRAR

AJUSTES_F = os.path.join(DATOS, "segundo-plano.json")
RELOJ, CERRAR = "reloj", "cerrar"            # lo que hace la X. Sin elegir todavia: se pregunta
CONTESTA_S = 3                               # lo que se espera a la pagina: trabada, la X funciona igual
CADA_S = 30
OTRA_VEZ_S = 5 * 60                          # cada cuanto se intenta entrar otra vez, y se mira si hay version nueva
OLVIDAR_S = 20 * 60                          # sin ventana, la contrasena de una PC por IP se olvida como cuando nadie la usa
BARRA_LISTA_S = 60                           # al prender la PC, la barra de tareas tarda en aceptar iconos

RESIDENTE = [None]
TEXTOS = idiomas.de("reloj")


# ---------------------------------------------------------------- lo que eligio la persona
def leer():
    d = cargar(AJUSTES_F, {})
    d = d if isinstance(d, dict) else {}
    return {"x": d.get("x") if d.get("x") in (RELOJ, CERRAR) else None, "idioma": d.get("idioma") if d.get("idioma") in TEXTOS else idiomas.de_la_pc()}


def _guardar(**cambios):
    d = {**leer(), **cambios}
    if d != leer() or not os.path.exists(AJUSTES_F):
        guardar(AJUSTES_F, d)


def texto(clave, dato=""):
    return TEXTOS[leer()["idioma"]][clave].replace("{}", str(dato))


def ver():
    if not RESIDENTE[0]:
        return {"puede": False}
    w = _winsrv()
    inicio = w.inicio_ventana_activado()
    # Windows manda: si la persona lo apago ahi, no se abre aunque siga anotado
    return {"puede": True, "x": leer()["x"], "inicio": inicio, "apagado_en_windows": inicio and w.apagado_en_windows(w.RUN_VENTANA)}


def usar(d):
    """op: ver | poner {x, inicio} | contesta {seccion} (la pagina contesta a la X) | elegir {x, seccion} | mostrar | salir."""
    op, r = d.get("op"), RESIDENTE[0]
    if op == "mostrar":
        return {"ok": bool(r) and (r.mostrar() or r.saliendo or r.actualizando)}          # ya se le dijo que espere: que no se abra otra
    if op == "salir":          # el instalador: solo si no hay una ventana a la vista
        return {"ok": bool(r) and r.salir_si_escondida()}
    if r and isinstance(d.get("seccion"), str) and SECCION_OK.fullmatch(d["seccion"]):
        r.seccion = d["seccion"]
    if op == "contesta" and r:
        r.visto.set()
        return {"ok": True}
    if op not in ("ver", "poner", "elegir") or not r and op != "ver":
        raise ValueError("Esto solo funciona en la ventana de BlockDeck de esta PC.")
    if d.get("idioma") in TEXTOS and r:
        _guardar(idioma=d["idioma"])
    if op != "ver":
        if pin.bloqueada():
            raise ValueError("Escribe el PIN para cambiar esto.")
        if d.get("x") in (RELOJ, CERRAR):
            _guardar(x=d["x"])
        if isinstance(d.get("inicio"), bool):
            _winsrv().poner_inicio_ventana(d["inicio"])
    if op == "elegir":
        threading.Thread(target=r.hacer_x, args=(leer()["x"] or CERRAR,), daemon=True).start()
    return ver()


# ---------------------------------------------------------------- como va el servidor
def resumen():
    """{"st": sin_sesion | sin_respuesta | dormido | prendido | apagado, "jugadores": n o None}"""
    if SESION._pw is None:
        return {"st": "sin_sesion", "jugadores": None}
    try:
        with EN_USO.usando():
            if SESION.modo == "agente":
                codigo, _, cuerpo = SESION.pedir("GET", "/api/estado", timeout=20)
                e = json.loads(cuerpo) if codigo == 200 else {}
            else:
                e = SESION.json_remoto("--json")
        mc, activo = e["minecraft"].get("estado") or {}, e["servicios"]["minecraft"]["activo"]
    except Exception as ex:          # esa PC no contesta, o dijo algo que no se entiende
        return {"st": "sin_respuesta", "jugadores": None, "porque": type(ex).__name__}
    if mc.get("dormido"):
        return {"st": "dormido", "jugadores": 0}
    n = mc.get("jugadores")
    return {"st": "prendido" if activo else "apagado", "jugadores": n if activo and mc.get("en_linea") and isinstance(n, int) else None if activo else 0}


def _puede_prender():
    if SESION.modo != "agente":
        return True
    permiso = getattr(SESION, "permiso", permisos.DUENO)
    return permiso in (permisos.DUENO, permisos.AYUDANTE) or permiso == permisos.MEDIDA and "prender" in getattr(SESION, "medida", ())


def _servicio(que):
    d = {"tipo": "servicio", "nombre": "minecraft", "accion": que}
    with EN_USO.usando():
        if SESION.modo == "agente":
            codigo, _, cuerpo = SESION.pedir("POST", "/api/accion", json.dumps(d).encode(), timeout=150)
            return codigo == 200 and json.loads(cuerpo).get("ok") is True
        return accion(d)[0] == 0


class Residente:
    """entrar(): entra solo a esta PC o a la ultima, como hace la ventana al abrirse.   terminar(): cierra BlockDeck.
    al_navegador(): la ventana propia no se pudo abrir."""

    def __init__(self, url, entrar, terminar, al_navegador):
        self.url, self.entrar, self.terminar, self.al_navegador = url, entrar, terminar, al_navegador
        self.ventana = Ventana(self.al_pedir_cerrar, self.al_salir_ventana)
        self.bandeja = Bandeja(self.mostrar, self.elegir, self.menu)
        self.turno, self.visto, self.despierta = threading.RLock(), threading.Event(), threading.Event()
        self.a_la_vista = self.saliendo = self.actualizando = self.olvidada = False
        self.orden = threading.Lock()          # un Prender o Apagar a la vez, y Salir lo espera
        self.seccion = None          # donde estaba la persona al cerrar la ventana
        self.desde, self.probe, self.estado, self.haciendo = 0, 0, {"st": "sin_sesion", "jugadores": None}, None

    # ------------------------------------------------ la X
    def al_pedir_cerrar(self):
        if self.saliendo:          # ya se dijo que si: solo falta que termine el cambio
            return self._avisar_espera()
        x = leer()["x"]
        if x is None:
            if SESION._pw is not None and not pin.bloqueada() and self._decir_a_la_pagina("preguntarAlCerrar"):
                return None
            x = CERRAR
        if x == RELOJ:
            self._decir_a_la_pagina("dondeEstoy")
        return self.hacer_x(x)

    def _decir_a_la_pagina(self, funcion):
        """True si la pagina contesto. Una que no contesta no puede dejar la ventana sin cerrarse."""
        self.visto.clear()
        return self.ventana.js(f"typeof {funcion} === 'function' && {funcion}()") and self.visto.wait(CONTESTA_S)

    def _avisar_espera(self):
        self.ventana.js(f"typeof aviso === 'function' && aviso({json.dumps(ESPERA_CERRAR)}, 'mal')")

    def hacer_x(self, x):
        if x == RELOJ:
            self.esconder()
        else:
            self.salir()

    def preparar_ventana(self):
        try:
            self.ventana.preparar()
        except OSError as e:          # al abrirla se vuelve a intentar, y si no, se usa el navegador
            anotar(f"no arranco la ventana: {type(e).__name__}")

    def esconder(self):
        with self.turno:
            if self.saliendo or not self.a_la_vista:
                return
            if self.bandeja.poner():
                self.a_la_vista, self.desde, self.probe = False, time.monotonic(), time.monotonic()
                pin.usar_pin({"op": "bloquear"})          # quien la vuelva a abrir escribe el PIN, si hay
                self.ventana.cerrar()
                self.despierta.set()
                return
        anotar("no se pudo poner el icono junto al reloj; BlockDeck se cierra")          # sin icono no habria como volver
        self.salir()

    def empezar_escondida(self):
        """Al prender la PC. False si no se pudo poner el icono (y mientras tanto nadie abrio la ventana)."""
        self.desde = time.monotonic()
        self.bandeja.decir("BlockDeck")
        return self.bandeja.poner(BARRA_LISTA_S) or self.a_la_vista

    def mostrar(self, hacer=None, seccion=None):
        """hacer: prender | apagar, en cuanto la pagina entre. seccion: donde estaba antes de actualizarse; si no, donde estaba al cerrarla."""
        with self.turno:
            if self.saliendo or self.actualizando:
                if not self.a_la_vista:
                    self.bandeja.avisar("BlockDeck", texto("cerrando" if self.saliendo else "actualizando"))
                return False
            self.seccion = seccion or self.seccion
            donde = f"&p={self.seccion}" if self.seccion else ""
            if not self.ventana.abrir(self.url + donde + (f"&h={hacer}" if hacer else "")):
                self.bandeja.avisar("BlockDeck", texto("no_abrio"))
                return False
            self.a_la_vista, self.olvidada = True, False
            self.bandeja.quitar()
            return True

    def al_salir_ventana(self, se_vio):
        """El programa de la ventana termino sin que se le pidiera."""
        with self.turno:
            if self.saliendo or not self.a_la_vista:
                return
        if not se_vio:
            self.sin_ventana()
        elif leer()["x"] == RELOJ:
            self.esconder()
        else:
            self.salir()

    def sin_ventana(self):
        """Esta PC no puede abrir la ventana propia: BlockDeck sigue en el navegador, como sin segundo plano."""
        RESIDENTE[0] = APARTE[0] = None
        self.a_la_vista = False
        self.al_navegador()

    # ------------------------------------------------ salir
    def soltar(self):
        """Lo que hay que quitar antes de que BlockDeck termine, lo cierre quien lo cierre."""
        self.saliendo = True
        self.bandeja.quitar()
        self.ventana.cerrar()

    def salir(self):
        with self.turno:
            if self.saliendo:
                return
            self.saliendo = True
        if OPERACION.locked():
            anotar("BlockDeck espera a que termine el cambio en curso para cerrarse")
            self._avisar_espera()
        with self.orden:
            esperar()
            self.terminar()

    def salir_si_escondida(self):
        if self.saliendo:
            return True
        if self.a_la_vista:
            return False
        threading.Thread(target=self.salir, daemon=True).start()
        return True

    # ------------------------------------------------ el icono
    def _nombre(self):
        return avisos._servidor() or "Minecraft"

    def _lineas(self):
        """Lo que se sabe del servidor, en una o dos lineas."""
        st, n = self.estado["st"], self.estado["jugadores"]
        if self.haciendo:
            return [texto(self.haciendo)]
        if st in ("sin_sesion", "sin_respuesta"):
            return [texto(st)]
        lineas = [texto(st, self._nombre())]
        if st == "prendido" and n is not None:
            lineas.append(texto("nadie") if n == 0 else texto("uno") if n == 1 else texto("varios", n))
        return lineas

    def menu(self):
        """En el hilo del icono: solo con lo que ya se sabe."""
        st = self.estado["st"]
        piezas = [("abrir", texto("abrir"), True, True), None, *((None, t, False, False) for t in self._lineas())]
        if not self.haciendo and st in ("prendido", "apagado", "dormido") and _puede_prender():
            que = "apagar" if st == "prendido" else "prender"
            piezas.append((que, texto(que), True, False))
        return [*piezas, None, ("salir", texto("salir"), True, False)]

    def elegir(self, clave):
        if clave == "abrir":
            self.mostrar()
        elif clave == "salir":
            self.salir()
        elif clave in ("prender", "apagar"):
            self._cambiar(clave)

    def _cambiar(self, que):
        if not self.orden.acquire(blocking=False):          # ya va uno
            return
        try:
            self._cambiar_de_verdad(que)
        finally:
            self.orden.release()

    def _cambiar_de_verdad(self, que):
        # con PIN lo pide la ventana; y si alguien juega (o no se sabe), la ventana pregunta antes de sacarlo
        if pin.estado_pin()["hay"]:
            return self.mostrar(que)
        if que == "apagar":
            self.refrescar()
            if self.estado["jugadores"] != 0:
                return self.mostrar("apagar")
        self.haciendo = "prendiendo" if que == "prender" else "apagando"
        self._decir()
        try:
            bien = _servicio("start" if que == "prender" else "stop")
        except Exception as e:
            anotar(f"icono: no se pudo {que}: {type(e).__name__}: {str(e)[:150]}")
            bien = False
        finally:
            self.haciendo = None
        if not bien:
            self.bandeja.avisar(self._nombre(), texto("no_" + que))
        return self.refrescar()

    def _decir(self):
        self.bandeja.decir("\n".join(["BlockDeck", *self._lineas()]))

    def refrescar(self):
        self.estado = resumen()
        self._decir()

    # ------------------------------------------------ mientras no hay ventana
    def vigilar(self):
        while not self.saliendo:
            self.despierta.wait(CADA_S)
            self.despierta.clear()
            if self.a_la_vista or self.saliendo:
                continue
            try:
                self.vuelta(time.monotonic())
            except Exception as e:
                anotar(f"segundo plano: {type(e).__name__}: {str(e)[:150]}")

    def vuelta(self, ahora):
        if SESION.modo == "remoto" and SESION._pw is not None and ahora - self.desde > OLVIDAR_S and not OPERACION.locked() \
                and not any(p.get("cuando") == "vacio" for p in _pendientes()):
            SESION.cerrar()
            self.olvidada = True          # no se entra a otra PC en su lugar: vuelve cuando la persona abra
            anotar("sesion cerrada (por inactividad)")
        toca = ahora - self.probe > OTRA_VEZ_S
        if toca:
            self.probe = ahora
            if SESION._pw is None and not self.olvidada:
                self.entrar()
        self.refrescar()
        if toca and (self.estado["jugadores"] == 0 or self.olvidada):          # como el agente: nunca con gente jugando, y si no se sabe, tampoco
            self._actualizar()

    def _actualizar(self):
        with self.turno:
            if self.a_la_vista or self.saliendo or self.haciendo:
                return
            self.actualizando = True          # desde aqui no se abre la ventana: el cambio de archivos la cerraria
        se_va = False
        try:
            se_va = aplicar_escondida()
        finally:
            self.actualizando = bool(se_va)
