"""Ayudar desde otra casa, con una red privada de mentira (127.0.9.x): solo por ella y solo con el interruptor.

    cd app && python -m unittest pruebas.prueba_otra_casa -v
"""
import base64
import ipaddress
import json
import os
import socket
import ssl
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import agente
import descubrir
import pareo
import privada
import puerta
from pruebas import prueba_agente
from pruebas.programa import S

PROPIA, AMIGO, DE_CASA = "127.0.9.1", "127.0.9.5", "127.0.3.5"
VISTA = {"instalado": True, "conectado": True, "ip": PROPIA, "equipos": [AMIGO]}


class PruebaOtraCasa(unittest.TestCase):
    def setUp(self):
        for objeto, nombre, valor in ((privada, "RED", ipaddress.ip_network("127.0.9.0/24")), (puerta, "es_local", lambda ip: ip == "127.0.0.1")):
            parche = mock.patch.object(objeto, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        self.en_casa = True
        self.mi_casa = mock.Mock(en_casa=lambda: self.en_casa)
        with mock.patch.object(agente, "crear_servidor", self._crear):
            prueba_agente.PruebaAgente.setUp(self)
        self.red = self.estado["privada"]
        self.cred = self.estado["pcs"].agregar("pc1", "PC de Ana", "dueno")

    def _crear(self, app, datos, puerto=0, host=None, crear=agente.crear_servidor):
        return crear(app, datos, puerto=puerto, casa=self.mi_casa, privada=privada.RedPrivada(datos, leer=lambda: VISTA))

    tearDown = prueba_agente.PruebaAgente.tearDown

    def _pedir(self, desde, hacia, ruta="/api/ping", cuerpo=None, cred=None):
        """-> (codigo, respuesta), o None si cortaron sin contestar."""
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        datos = b"" if cuerpo is None else json.dumps(cuerpo).encode()
        try:
            with socket.create_connection((hacia, self.puerto), timeout=5, source_address=(desde, 0)) as crudo, ctx.wrap_socket(crudo) as s:
                s.sendall(f"{'POST' if cuerpo is not None else 'GET'} {ruta} HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: {len(datos)}\r\n"
                          f"X-BlockHost-Credencial: {cred or self.cred}\r\n\r\n".encode() + datos)
                r = b""
                while parte := s.recv(65536):
                    r += parte
        except OSError:
            return None
        cabeza, _, resto = r.partition(b"\r\n\r\n")
        return int(cabeza.split()[1]), json.loads(resto)

    def _poner(self, activa, **mas):
        return self._pedir("127.0.0.1", "127.0.0.1", "/api/agente/privada", {"activa": activa}, **mas)

    def test_nace_apagado_y_no_entra_nadie_por_ahi(self):
        self.assertIsNone(self._pedir(AMIGO, PROPIA))
        self.assertEqual(self._pedir(DE_CASA, "127.0.0.1")[0], 200)

    def test_prendido_solo_entra_por_ella(self):
        self.assertEqual(self._poner(True, cred=self.local["credencial"])[1]["activa"], True)
        self.assertEqual(self._pedir(AMIGO, PROPIA)[0], 200)
        self.assertEqual(self._pedir(AMIGO, PROPIA, cred="mala")[0], 401)            # y con su credencial, como siempre
        self.assertIsNone(self._pedir(AMIGO, "127.0.0.1"))                           # dice venir de ella, pero llega por otra
        self.assertIsNone(self._pedir(DE_CASA, PROPIA))                              # llega a su direccion, pero no viene de ella
        self._poner(False)
        self.assertIsNone(self._pedir(AMIGO, PROPIA))

    def test_no_hace_de_casa_a_ninguna_red(self):
        self._poner(True)
        self.en_casa = False
        self.assertEqual(self._pedir(AMIGO, PROPIA)[0], 200)
        self.assertIsNone(self._pedir(DE_CASA, "127.0.0.1"))
        self.assertEqual(self._pedir("127.0.0.1", "127.0.0.1", "/api/agente/red")[1], {"casa": False})
        self.mi_casa.es_mia.assert_not_called()

    def test_al_apagarlo_se_corta_lo_que_estaba_abierto(self):
        self._poner(True)
        s = socket.create_connection((PROPIA, self.puerto), timeout=5, source_address=(AMIGO, 0))
        self.addCleanup(s.close)
        fin = threading.Event()
        while not len(self.srv.lugares) and not fin.wait(0.02):
            pass
        self._poner(False)
        self.assertEqual(s.recv(1), b"")

    def test_si_el_corte_no_llega_la_peticion_tampoco_pasa(self):
        self._poner(True)
        validar = self.estado["pcs"].validar
        with mock.patch.object(self.srv, "_se_atiende", side_effect=[True, False]), mock.patch.object(self.estado["pcs"], "validar", side_effect=validar) as v:          # al conectar si; al leer la credencial ya no
            self.assertEqual(self._pedir(AMIGO, PROPIA)[0], 401)
        self.assertEqual(v.call_count, 0)

    def test_el_interruptor_es_solo_del_dueno(self):
        medida = self.estado["pcs"].agregar("pc2", "M", "medida", list(agente.permisos.INTERRUPTORES))
        ayudante = self.estado["pcs"].agregar("pc3", "A", "ayudante")
        for cred in (medida, ayudante):
            self.assertEqual(self._poner(True, cred=cred)[0], 403)
            self.assertEqual(self._pedir("127.0.0.1", "127.0.0.1", "/api/agente/privada", cred=cred)[0], 403)
        self.assertEqual(self._poner("si")[0], 400)
        self.assertFalse(self.red.activa)

    def test_la_pantalla_no_recibe_direcciones_y_queda_escrito(self):
        st, r = self._poner(True)
        self.assertEqual((st, r), (200, {"ok": True, "activa": True, "instalado": True, "conectado": True, "otras": 1}))
        self.assertEqual(self._pedir("127.0.0.1", "127.0.0.1", "/api/agente/privada")[1], {"activa": True, "instalado": True, "conectado": True, "otras": 1})
        self.assertEqual(self.estado["bitacora"].ultimas()[0]["frase"], "Dejó entrar desde otra casa")

    def test_el_codigo_de_la_terminal_no_sirve_desde_otra_casa(self):
        self._poner(True)
        local, inicio = self.local["credencial"], {"id_pc": "x", "nombre_pc": "X", "msg": base64.b64encode(pareo.PareoControlador("123456").paso1()).decode()}
        self.assertEqual(self._pedir("127.0.0.1", "127.0.0.1", "/api/agente/codigo", {"permiso": "dueno"}, local)[0], 200)
        self.assertFalse(self._buscar(AMIGO)["codigo_abierto"])
        self.assertEqual(self._pedir(AMIGO, PROPIA, "/pareo/inicio", inicio), (409, {"error": "sin_codigo"}))
        st, r = self._pedir(DE_CASA, "127.0.0.1", "/pareo/inicio", inicio)                      # en casa si, pero no se termina desde afuera
        self.assertEqual(st, 200)
        self.assertEqual(self._pedir(AMIGO, PROPIA, "/pareo/confirmar", {"sesion": r["sesion"], "prueba": "eA=="}), (409, {"error": "sin_codigo"}))
        self.assertEqual(self._pedir("127.0.0.1", "127.0.0.1", "/api/agente/invitar", {"permiso": "mirar"}, local)[0], 200)
        self.assertTrue(self._buscar(AMIGO)["codigo_abierto"])
        self.assertEqual(self._pedir(AMIGO, PROPIA, "/pareo/inicio", inicio)[0], 200)

    # ---------- buscarse ----------
    def _buscar(self, ip):
        return agente.contestar_busqueda(self.app, self.estado, ip)

    def test_solo_se_contesta_a_quien_toca(self):
        self.assertIsNone(self._buscar(AMIGO))
        self.assertIn("macs", self._buscar(DE_CASA))
        self.red.poner(True)
        self.en_casa = False
        self.assertEqual(self._buscar(AMIGO)["id"], self.estado["id"])
        self.assertNotIn("macs", self._buscar(AMIGO))
        self.assertIsNone(self._buscar(DE_CASA))

    def test_quien_ayuda_encuentra_la_pc_sin_escribir_nada(self):
        self.red.poner(True)
        anuncia = descubrir.Anunciador(lambda ip: {**self._buscar(AMIGO), "codigo_abierto": True}, puerto=0)
        anuncia.iniciar()
        self.addCleanup(anuncia.parar)
        udp, buscar = anuncia._sock.getsockname()[1], descubrir.buscar
        # el aviso a toda la red no llega a nadie: solo se encuentra preguntandole a los equipos de la red privada
        with mock.patch.object(descubrir, "buscar", lambda ademas=(): buscar(espera=0.5, puerto=udp, destinos=[], ademas=[*ademas, *ademas])), \
                mock.patch.object(privada, "leer", return_value={**VISTA, "equipos": ["127.0.0.1"]}):
            vistas = S.buscar_agentes()
        self.assertEqual([(a["id"], a["ip"]) for a in vistas], [(self.estado["id"], "127.0.0.1")])


if __name__ == "__main__":
    unittest.main()
