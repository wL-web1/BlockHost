"""Quien puede entrar al agente: invitar, aceptar, pausar y quitar PCs, y el pareo con codigo.

Son partes del manejador de agente.py: `self.app` es el modulo servidor y `self.estado` lo que arma crear_servidor().
"""
import base64
import binascii
import hashlib
import json
import re
import secrets
import time
import unicodedata

import pareo
import permisos
import privada as red_privada

ID_LOCAL = "local"                               # la credencial de la propia PC (agente-local.json)
ID_PC_OK = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
MAC_OK = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
MAX_CUERPO_PAREO = 8192
MAX_SESIONES = 64                                # pareos a medio hacer
VIDA_SESION_S = 120
VIDA_INVITACION_S = 600                          # lo que dura el codigo de una invitacion, y despues lo que se espera a que el dueno acepte
MAX_SESIONES_POR_PC = 8                          # pareos a medio hacer de una sola direccion


def macs_propias():
    """Direcciones MAC de esta PC (para prenderla con Wake-on-LAN), activas primero."""
    try:
        import psutil
        direcciones, estados = psutil.net_if_addrs(), psutil.net_if_stats()
    except Exception:
        return []
    macs, vistas = [], set()
    for nombre, lista in direcciones.items():
        for a in lista:
            if a.family != psutil.AF_LINK:
                continue
            mac = str(a.address).replace("-", ":").lower()
            if not MAC_OK.match(mac) or mac == "00:00:00:00:00:00" or mac in vistas:
                continue
            vistas.add(mac)
            st = estados.get(nombre)
            macs.append({"interfaz": nombre[:40], "mac": mac, "activa": bool(st and st.isup),
                         "wifi": bool(re.search(r"wi-?fi|wlan|wireless|inal", nombre, re.I))})
    macs.sort(key=lambda m: not m["activa"])
    return macs[:6]                       # la respuesta de descubrimiento tiene que caber en un paquete chico


def nombre_limpio(nombre):
    """El nombre que dice tener otra PC, para enseñarlo: sin letras disfrazadas (NFKC), sin controles y sin montones de marcas (hay idiomas que usan dos)."""
    limpio, marcas = "", 2
    for c in unicodedata.normalize("NFKC", nombre[:256]):
        marcas = marcas + 1 if unicodedata.category(c).startswith("M") else 0
        if c.isprintable() and marcas <= 2:
            limpio += c
    return " ".join(limpio.split())[:64]


def _b64(b):
    return base64.b64encode(b).decode("ascii")


def _de_b64(t):
    if not isinstance(t, str) or len(t) > 4096:
        raise ValueError
    return base64.b64decode(t, validate=True)


class Invitaciones:
    """Invitar, aceptar y cambiar lo que puede cada PC."""
    # ----- invitaciones: el codigo solo deja pedir entrar; entra cuando el dueno toca Aceptar -----
    def _codigo_con(self, oferta):
        with self.estado["lock"]:                      # lo que se ofrece va con ese codigo, no con el siguiente
            self.estado["oferta"] = oferta
            return self.estado["codigos"].nuevo(VIDA_INVITACION_S if oferta["aceptar"] else None)

    def _invitar(self):
        try:
            oferta = permisos.invitacion_valida(self._cuerpo(2000))
        except ValueError:
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        codigo = self._codigo_con({**oferta, "aceptar": True})
        self._anotar_quien("invitacion")
        self.app.anotar(f"agente: invitacion de {oferta['permiso']} creada (por {self._quien})")
        return self._enviar({"codigo": codigo, "expira_s": VIDA_INVITACION_S})

    def _invitacion(self):
        """Como va el codigo y quien esta esperando. `ya`: esa PC ya tenia acceso y se le cambiaria por este."""
        cod, ahora, tienen = self.estado["codigos"], time.time(), {p["id"] for p in self.estado["pcs"].lista()}
        with self.estado["lock"]:
            piden = [{**{k: p[k] for k in ("id", "nombre", "permiso", "puede", "dura", "desde")}, "ya": p["id_pc"] in tienen}
                     for p in self.estado["piden"].values() if not p["no"] and ahora < p["hasta"]]
        return self._enviar({"codigo": cod.vigente(), "expira_s": cod.restante_s(), "fin": cod.fin, "piden": piden})

    def _aceptar(self):
        try:
            d = self._cuerpo(2000)
        except ValueError:
            d = {}
        ident, si = d.get("id"), d.get("si")
        if not isinstance(ident, str) or not isinstance(si, bool):
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        with self.estado["lock"]:                      # dos toques o dos duenos a la vez: cuenta el primero
            p = self.estado["piden"].get(ident)
            if not p or p["no"] or time.time() >= p["hasta"]:
                return self._enviar({"ok": False, "error": "Esa PC ya no está esperando. Haz otra invitación."})
            if si:
                self.estado["pcs"].agregar_hash(p["id_pc"], p["nombre"], p["hash"], p["permiso"], p["puede"], p["dura"])
                del self.estado["piden"][ident]
            else:
                p["no"] = True
        if si:                                    # si ya tenia acceso, lo de antes se corta: vale lo de ahora
            self.estado["conexiones"].cortar(p["id_pc"], salvo=self.connection)
            self.estado["bitacora"].anotar(p["id_pc"], p["nombre"], "pc_nueva", {"permiso": permisos.NOMBRES[p["permiso"]]})
        self._anotar_quien("acceso_dado" if si else "acceso_rechazado", {"nombre": p["nombre"]})
        self.app.anotar(f"agente: la PC {p['id_pc']} {'entra' if si else 'fue rechazada'} (por {self._quien})")
        return self._enviar({"ok": True, "nombre": p["nombre"]})

    def _poner_privada(self):
        """El interruptor "Desde otra casa". Al apagarlo se corta lo que este abierto por ahi."""
        try:
            activa = self._cuerpo(2000).get("activa")
        except ValueError:
            activa = None
        if not isinstance(activa, bool):
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        red = self.estado["privada"]
        red.poner(activa)
        if not activa:
            self.server.lugares.cortar_de(lambda ip: red.es_de_ella("", ip), salvo=self._lugar)
        self._anotar_quien("privada_si" if activa else "privada_no")
        self.app.anotar(f"agente: desde otra casa {'prendido' if activa else 'apagado'} (por {self._quien})")
        return self._enviar({"ok": True, **red_privada.para_ver(red)})

    def _nombre_de(self, id_pc):
        return next((p["nombre"] for p in self.estado["pcs"].lista() if p["id"] == id_pc), "")

    def _quitar(self):
        try:
            id_pc = self._cuerpo(2000).get("id")
        except ValueError:
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        nombre = self._nombre_de(id_pc)
        ok = isinstance(id_pc, str) and self.estado["pcs"].quitar(id_pc)
        if ok:
            self.estado["conexiones"].cortar(id_pc, salvo=self.connection)
            self._anotar_quien("acceso_quitado", {"nombre": nombre})
            self.estado["visto"].pop(id_pc, None)
            self.app.anotar(f"agente: acceso quitado a la PC {id_pc} (por {self._quien})")
        return self._enviar({"ok": bool(ok)})

    def _pausar(self):
        try:
            d = self._cuerpo(2000)
        except ValueError:
            d = {}
        id_pc, si = d.get("id"), d.get("pausada")
        if not isinstance(id_pc, str) or not isinstance(si, bool):
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        if id_pc == self._quien:                      # despues no podria reanudarse
            return self._enviar({"ok": False, "error": "No puedes pausar la PC que estás usando."}, 400)
        ok = self.estado["pcs"].pausar(id_pc, si)
        if ok:
            if si:
                self.estado["conexiones"].cortar(id_pc)
            self._anotar_quien("acceso_pausado" if si else "acceso_reanudado", {"nombre": self._nombre_de(id_pc)})
            self.app.anotar(f"agente: acceso de la PC {id_pc} {'en pausa' if si else 'de vuelta'} (por {self._quien})")
        return self._enviar({"ok": ok})

    def _salir(self):
        """Quien ayuda se va solo: su credencial deja de servir y no hace falta que el dueno haga nada."""
        if self._quien == ID_LOCAL:
            return self._enviar({"error": "Esta es la PC del servidor: siempre tiene acceso."}, 400)
        ok = self.estado["pcs"].quitar(self._quien)
        if ok:
            self.estado["conexiones"].cortar(self._quien, salvo=self.connection)
            self._anotar_quien("acceso_dejado")
            self.estado["visto"].pop(self._quien, None)
            self.app.anotar(f"agente: la PC {self._quien} dejo de tener acceso porque quiso")
        return self._enviar({"ok": ok})

    def _poner_permiso(self):
        try:
            d = self._cuerpo(2000)
        except ValueError:
            d = {}
        id_pc, permiso = d.get("id"), d.get("permiso")
        try:
            medida = permisos.medida_valida(permiso, d.get("puede"))
            if not isinstance(id_pc, str):
                raise ValueError
        except (ValueError, TypeError):
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        ok = self.estado["pcs"].poner_permiso(id_pc, permiso, medida)
        if ok:
            self.estado["conexiones"].cortar(id_pc, salvo=self.connection, sigue=lambda ruta: ruta == "/api/accion" or permisos.puede(permiso, ruta, medida=medida))
            self.app.anotar(f"agente: la PC {id_pc} ahora es {permiso} (por {self._quien})")
            self._anotar_quien("permiso", {"nombre": f"{self._nombre_de(id_pc)}: {permisos.NOMBRES[permiso]}"})
        return self._enviar({"ok": ok})


class Pareo:
    """El codigo de 6 numeros: la otra PC demuestra que lo sabe sin mandarlo."""
    def _sirve_aqui(self, oferta):
        """El codigo que entra sin Aceptar (el de la terminal) no sirve desde otra casa, por la red privada."""
        return oferta["aceptar"] or not (self.estado["privada"] and self.estado["privada"].es_de_ella(self.connection.getsockname()[0], self.client_address[0]))

    def _pareo_inicio(self):
        ip = self.client_address[0]
        if self.estado["intentos"].bloqueada(ip):
            self._tirar_cuerpo()
            return self._enviar({"error": "espera"}, 429)
        try:
            d = self._cuerpo(MAX_CUERPO_PAREO)
            id_pc, nombre, msg = d.get("id_pc"), d.get("nombre_pc"), _de_b64(d.get("msg"))
            if not (isinstance(id_pc, str) and ID_PC_OK.match(id_pc) and id_pc != ID_LOCAL):
                raise ValueError
            if not isinstance(nombre, str):
                raise ValueError
            nombre = nombre_limpio(nombre)
            if not nombre:
                raise ValueError
        except (ValueError, binascii.Error):
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        with self.estado["lock"]:
            codigo, oferta = self.estado["codigos"].vigente(), self.estado["oferta"]
        if codigo is None or not self._sirve_aqui(oferta):
            return self._enviar({"error": "sin_codigo"}, 409)
        pa = pareo.PareoAgente(codigo, self.estado["huella"])
        try:
            msg_s = pa.paso1(msg)
        except Exception:
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        sesion = secrets.token_urlsafe(16)
        ahora = time.time()
        with self.estado["lock"]:
            ses = self.estado["sesiones"]
            for k in [k for k, v in ses.items() if ahora - v["creada"] > VIDA_SESION_S]:
                del ses[k]
            if len(ses) >= MAX_SESIONES or sum(v["ip"] == ip for v in ses.values()) >= MAX_SESIONES_POR_PC:
                return self._enviar({"error": "ocupado"}, 503)
            ses[sesion] = {"pareo": pa, "codigo": codigo, "oferta": oferta, "id_pc": id_pc, "nombre": nombre, "creada": ahora, "ip": ip}
        return self._enviar({"sesion": sesion, "msg": _b64(msg_s)})

    def _pareo_confirmar(self):
        try:
            d = self._cuerpo(MAX_CUERPO_PAREO)
            sid, prueba_c = d.get("sesion"), _de_b64(d.get("prueba"))
            if not isinstance(sid, str):
                raise ValueError
        except (ValueError, binascii.Error):
            return self._enviar({"error": "Faltan datos o están mal escritos. Revísalos y prueba otra vez."}, 400)
        cod = self.estado["codigos"]
        vencido, prueba_s, cred, oferta = False, None, None, None
        with self.estado["lock"]:
            s = self.estado["sesiones"].pop(sid, None)        # cada pareo se confirma una sola vez
            if s is None or time.time() - s["creada"] > VIDA_SESION_S:
                return self._enviar({"error": "sesion_no_valida"}, 400)
            if cod.vigente() != s["codigo"] or s["oferta"] is not self.estado["oferta"] or not self._sirve_aqui(s["oferta"]):      # vencio, se uso o se cambio por otro (aunque salga el mismo numero)
                vencido = True
            else:
                prueba_s = s["pareo"].confirmar(prueba_c)
                if prueba_s is None:
                    cod.fallo(esperar=False)          # se cuenta aqui, contra el codigo de esta sesion
                    self.estado["intentos"].fallo(self.client_address[0])
                else:
                    cod.usar()
                    self.estado["intentos"].bien(self.client_address[0])
                    oferta = s["oferta"]
                    quien = {"id_pc": s["id_pc"], "nombre": s["nombre"], **{k: oferta[k] for k in ("permiso", "puede", "dura")}}
                    if oferta["aceptar"]:                 # la credencial va, pero no sirve hasta que el dueno acepte
                        cred, ident = secrets.token_urlsafe(32), secrets.token_urlsafe(12)
                        self.estado["piden"][ident] = {**quien, "id": ident, "desde": self.client_address[0], "hash": hashlib.sha256(cred.encode()).hexdigest(), "hasta": time.time() + VIDA_INVITACION_S, "no": False}
                    else:
                        cred = self.estado["pcs"].agregar(**quien)
                        self.estado["bitacora"].anotar(s["id_pc"], s["nombre"], "pc_nueva", {"permiso": permisos.NOMBRES[oferta["permiso"]]})
        if vencido:
            return self._enviar({"error": "sin_codigo"}, 409)
        if prueba_s is None:
            time.sleep(pareo.ESPERA_FALLO_S)              # frena la fuerza bruta (fuera del lock)
            self.app.anotar(f"agente: codigo equivocado desde {self.client_address[0]}")
            return self._enviar({"error": "codigo_incorrecto"}, 403)
        self.app.anotar(f"agente: PC {'pide entrar' if oferta['aceptar'] else 'emparejada'}: {s['nombre']} ({s['id_pc']})")
        datos = json.dumps({"credencial": cred, "id": self.estado["id"], "nombre": self.estado["nombre"],
                            "macs": macs_propias(), **({"espera": True} if oferta["aceptar"] else {})}).encode("utf-8")
        return self._enviar({"prueba": _b64(prueba_s), "datos": _b64(s["pareo"].cifrar(datos))})
