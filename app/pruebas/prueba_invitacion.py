"""Invitaciones de un solo uso: el codigo deja pedir entrar, y solo entra quien el dueno acepta.

    cd app && python -m unittest pruebas.prueba_invitacion -v
"""
import base64
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import agente
import pareo
import permisos
import puerta
from pruebas import prueba_agente

UNA_SEMANA = 7 * 86400


class PruebaInvitacion(unittest.TestCase):
    setUp, tearDown = prueba_agente.PruebaAgente.setUp, prueba_agente.PruebaAgente.tearDown
    _llamar, _emparejar, _accion = prueba_agente.PruebaAgente._llamar, prueba_agente.PruebaAgente._emparejar, prueba_agente.PruebaAgente._accion

    def _dueno(self, ruta, cuerpo=None):
        st, r, _ = self._llamar("POST" if cuerpo is not None else "GET", ruta, cuerpo, cred=self.local["credencial"])
        return st, r

    def _invitar(self, permiso="ayudante", dura="siempre", **mas):
        st, r = self._dueno("/api/agente/invitar", {"permiso": permiso, "dura": dura, **mas})
        self.assertEqual(st, 200, r)
        return r["codigo"]

    def _pedir(self, codigo, **quien):
        st, datos = self._emparejar(codigo, **quien)
        self.assertEqual((st, datos["espera"]), (200, True))
        return datos["credencial"]

    def _piden(self):
        return self._dueno("/api/agente/invitacion")[1]["piden"]

    def _aceptar(self, si=True):
        return self._dueno("/api/agente/aceptar", {"id": self._piden()[0]["id"], "si": si})

    def _ping(self, cred):
        st, r, _ = self._llamar("GET", "/api/ping", cred=cred)
        return st, r.get("motivo")

    # ---------- entrar ----------
    def test_sin_aceptar_no_hay_acceso(self):
        cred = self._pedir(self._invitar(), nombre="PC de Ana")
        self.assertEqual(self._ping(cred), (401, "espera"))
        self.assertEqual(self._accion(cred, "servicio", accion="stop")[0], 401)
        self.assertEqual(self.estado["pcs"].lista(), [])
        p, = self._piden()
        self.assertEqual((p["nombre"], p["permiso"], p["ya"]), ("PC de Ana", "ayudante", False))
        self.assertEqual(p["desde"], "127.0.0.1")
        self.assertNotIn("hash", p)
        self.assertEqual(self._aceptar(), (200, {"ok": True, "nombre": "PC de Ana"}))
        self.assertEqual(self._ping(cred), (200, None))
        self.assertEqual(self._accion(cred, "restaurar")[0], 403)
        self.assertEqual(self._piden(), [])

    def test_rechazar(self):
        cred = self._pedir(self._invitar())
        ident = self._piden()[0]["id"]
        self.assertTrue(self._aceptar(si=False)[1]["ok"])
        self.assertEqual(self._ping(cred), (401, "rechazada"))
        self.assertFalse(self._dueno("/api/agente/aceptar", {"id": ident, "si": True})[1]["ok"])       # ya se dijo que no
        self.assertEqual(self._ping(cred), (401, "rechazada"))
        self.assertEqual(self.estado["pcs"].lista(), [])

    def test_si_nadie_contesta_deja_de_esperar(self):
        cred = self._pedir(self._invitar())
        ident = self._piden()[0]["id"]
        self.estado["piden"][ident]["hasta"] = time.time() - 1
        self.assertEqual(self._piden(), [])
        self.assertFalse(self._dueno("/api/agente/aceptar", {"id": ident, "si": True})[1]["ok"])
        self.assertEqual(self._ping(cred), (401, "rechazada"))
        self.estado["piden"][ident]["hasta"] = time.time() - agente.VIDA_RECHAZO_S - 1
        self.assertEqual(self._ping(cred), (401, None))
        self.assertEqual(self.estado["piden"], {})

    def test_solo_el_dueno_invita_y_acepta(self):
        ayudante = self.estado["pcs"].agregar("a", "A", "ayudante")
        medida = self.estado["pcs"].agregar("m", "M", "medida", list(permisos.INTERRUPTORES))
        pedida = self._pedir(self._invitar())
        ident = self._piden()[0]["id"]
        for cred, st in ((ayudante, 403), (medida, 403), (pedida, 401), (None, 401)):
            with self.subTest(st):
                self.assertEqual(self._llamar("POST", "/api/agente/aceptar", {"id": ident, "si": True}, cred=cred)[0], st)
                self.assertEqual(self._llamar("POST", "/api/agente/invitar", {"permiso": "dueno"}, cred=cred)[0], st)
                self.assertEqual(self._llamar("GET", "/api/agente/invitacion", cred=cred)[0], st)
        self.assertEqual(self._ping(pedida), (401, "espera"))

    def test_dos_duenos_a_la_vez_cuenta_el_primero(self):
        self._pedir(self._invitar())
        ident, salidas = self._piden()[0]["id"], []
        hilos = [threading.Thread(target=lambda si=si: salidas.append(self._dueno("/api/agente/aceptar", {"id": ident, "si": si})[1]["ok"])) for si in (True, False, True)]
        [h.start() for h in hilos]
        [h.join() for h in hilos]
        self.assertEqual(sorted(salidas), [False, False, True])

    # ---------- el codigo ----------
    def test_un_codigo_usado_no_entra(self):
        codigo = self._invitar()
        self._pedir(codigo)
        self.assertEqual(self._emparejar(codigo, id_pc="otra"), (409, {"error": "sin_codigo"}))
        self.assertEqual(self._dueno("/api/agente/invitacion")[1]["fin"], "usado")

    def test_un_codigo_vencido_no_entra(self):
        codigo = self._invitar()
        self.assertLessEqual(self._dueno("/api/agente/invitacion")[1]["expira_s"], 600)
        self.estado["codigos"]._vence = time.time() - 1
        self.assertEqual(self._emparejar(codigo)[0], 409)
        self.assertEqual(self._dueno("/api/agente/invitacion")[1]["fin"], "vencido")

    def test_tres_fallos_lo_queman(self):
        codigo = self._invitar()
        malo = "000000" if codigo != "000000" else "111111"
        with mock.patch.object(pareo, "ESPERA_FALLO_S", 0):
            for _ in range(3):
                self.assertEqual(self._emparejar(malo)[0], 403)
        self.assertEqual(self._dueno("/api/agente/invitacion")[1]["fin"], "quemado")
        self.estado["intentos"].bien("127.0.0.1")              # aunque pruebe desde otra direccion
        self.assertEqual(self._emparejar(codigo)[0], 409)
        self.assertEqual(self.estado["piden"], {})

    def test_el_mismo_numero_de_antes_no_trae_el_permiso_nuevo(self):
        """Empieza con una invitacion de mirar y termina cuando ya hay otra de dueno que salio con el mismo numero."""
        with mock.patch.object(pareo.secrets, "randbelow", return_value=123456):
            codigo = self._invitar("mirar")
            co = pareo.PareoControlador(codigo)
            msg = base64.b64encode(co.paso1()).decode()
            _, r, vista = self._llamar("POST", "/pareo/inicio", {"id_pc": "x", "nombre_pc": "X", "msg": msg})
            self._invitar("dueno")
        prueba = base64.b64encode(co.paso2(base64.b64decode(r["msg"]), vista)).decode()
        st, r, _ = self._llamar("POST", "/pareo/confirmar", {"sesion": r["sesion"], "prueba": prueba})
        self.assertEqual((st, r), (409, {"error": "sin_codigo"}))
        self.assertEqual(self.estado["piden"], {})

    def test_una_invitacion_nueva_no_borra_a_quien_ya_espera(self):
        cred = self._pedir(self._invitar("mirar"), id_pc="uno")
        self._invitar("dueno")
        self.assertEqual([p["permiso"] for p in self._piden()], ["mirar"])
        self._aceptar()
        self.assertEqual(self._accion(cred, "restaurar")[0], 403)

    # ---------- una PC que ya tenia acceso ----------
    def test_repetir_con_el_id_de_otra_pc_no_la_toca_hasta_aceptar(self):
        vieja = self.estado["pcs"].agregar("pc1", "PC de Ana", "mirar")
        nueva = self._pedir(self._invitar("ayudante"), id_pc="pc1", nombre="Intruso")
        self.assertTrue(self._piden()[0]["ya"])
        self.assertEqual(self._ping(vieja)[0], 200)
        self._aceptar()
        self.assertEqual((self._ping(vieja)[0], self._ping(nueva)[0]), (401, 200))
        self.assertEqual(len(self.estado["pcs"].lista()), 1)

    # ---------- hasta cuando ----------
    def test_vale_desde_que_se_acepta_y_se_corta_solo(self):
        cred = self._pedir(self._invitar("ayudante", "semana"))
        self._aceptar()
        pc, = self.estado["pcs"].lista()
        self.assertAlmostEqual(pc["vence"], time.time() + UNA_SEMANA, delta=5)
        self.assertEqual((self._ping(cred), pc["vencida"]), ((200, None), False))
        self.estado["pcs"]._cambiar("pc1", vence=int(time.time()) - 1)
        self.assertEqual(self._ping(cred), (401, "vencida"))
        self.assertTrue(self.estado["pcs"].lista()[0]["vencida"])

    def test_al_vencer_se_corta_lo_que_tenga_abierto(self):
        cred = self._pedir(self._invitar("ayudante", "dia"))
        self._aceptar()
        entro, seguir, fin = threading.Event(), threading.Event(), []

        def lenta(manejador):
            entro.set()
            seguir.wait(15)
            return manejador._json({"ok": True})

        def llamar():
            try:
                fin.append(self._ping(cred))
            except OSError as e:
                fin.append(type(e).__name__)
        with mock.patch.object(prueba_agente._FalsoManejador, "do_GET", lenta):
            h = threading.Thread(target=llamar)
            h.start()
            self.assertTrue(entro.wait(10))
            self.estado["pcs"]._cambiar("pc1", vence=1)
            h.join(puerta.VIGILAR_CADA_S + 6)
            seguir.set()
        self.assertFalse(h.is_alive())
        self.assertIsInstance(fin[0], str)

    def test_un_dato_roto_en_el_archivo_no_deja_entrar(self):
        cred = self.estado["pcs"].agregar("pc1", "PC", "ayudante", dura=60)
        for malo in ("nunca", [1], True, {"a": 1}, -5):
            with self.subTest(malo):
                self.estado["pcs"]._cambiar("pc1", vence=malo)
                self.assertEqual(self._ping(cred), (401, "vencida"))

    def test_un_dueno_no_tiene_fin(self):
        for malo in ({"permiso": "dueno", "dura": "dia"}, {"permiso": "ayudante", "dura": "siglo"}, {"permiso": "ayudante", "dura": 5}, {"permiso": "rey"}, {}, {"permiso": ["dueno"]},
                     {"permiso": "medida"}, {"permiso": "medida", "puede": ["dueno"]}, {"permiso": "medida", "puede": [["consola"]]}):
            with self.subTest(malo):
                self.assertEqual(self._dueno("/api/agente/invitar", malo)[0], 400)
        self.assertIsNone(self.estado["codigos"].vigente())
        self.estado["pcs"].agregar("pc1", "PC", "ayudante", dura=60)
        self.assertTrue(self._dueno("/api/agente/permiso", {"id": "pc1", "permiso": "dueno"})[1]["ok"])
        self.assertEqual(self.estado["pcs"].lista()[0]["vence"], 0)

    def test_a_medida_lleva_sus_interruptores(self):
        cred = self._pedir(self._invitar("medida", puede=["respaldos"]))
        self._aceptar()
        self.assertEqual((self._accion(cred, "respaldo_ahora")[0], self._accion(cred, "servicio")[0]), (200, 403))

    def test_fuera_de_casa_no_se_invita(self):
        self.estado["casa"] = mock.Mock(en_casa=lambda: False)
        self.assertEqual(self._dueno("/api/agente/invitar", {"permiso": "mirar"})[0], 409)

    # ---------- lo que queda escrito ----------
    def test_la_bitacora_lo_cuenta_y_nada_lleva_la_credencial(self):
        cred = self._pedir(self._invitar(), nombre="PC\n<b>de Ana")
        self._aceptar()
        lineas = self._dueno("/api/agente/bitacora")[1]["lineas"]
        self.assertEqual([(x["tipo"], x["dato"]) for x in lineas], [("acceso_dado", "PC<b>de Ana"), ("pc_nueva", "Ayudante"), ("invitacion", "")])
        for n in os.listdir(self.tmp):
            if os.path.isfile(os.path.join(self.tmp, n)):
                with open(os.path.join(self.tmp, n), encoding="utf-8", errors="replace") as f:
                    self.assertNotIn(cred, f.read(), n)
        with open(self.estado["pcs"].ruta, encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["hash"], pareo._sha(cred))


if __name__ == "__main__":
    unittest.main()
