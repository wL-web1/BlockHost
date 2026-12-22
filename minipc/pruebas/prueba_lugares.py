"""Un respaldo llega a varios lugares a la vez, se guardan los que tocan y los avisos salen cuando toca.

Los lugares son carpetas temporales y los discos, de mentira.
"""
import json
import os
import re
import shutil
import sys
import tarfile
import time
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prueba_respaldo import ConCasa, VIEJOS  # noqa: E402

import lugares as L  # noqa: E402

DIA = 86400


def dias(*cuantos, hoy=date(2026, 12, 21)):
    return [f"novamc-{hoy - timedelta(days=n)}_0400.tar.gz" for n in cuantos]


class PruebaCuantos(unittest.TestCase):
    def test_un_anio_de_respaldos_diarios_deja_justo_los_que_tocan(self):
        hay = []
        for n in range(365, -1, -1):
            nuevo = dias(n)[0]
            hay = sorted(L.que_se_queda([*hay, nuevo], L.GUARDAR, nuevo))
        #        los 7 ultimos          domingos (el mas nuevo de cada semana)   fin de mes
        self.assertEqual(hay, sorted({*dias(*range(7)), *dias(1, 8, 15), *dias(21, 51)}))
        self.assertLessEqual(len(hay), 14)

    def test_un_fijado_nunca_se_borra_y_no_ocupa_lugar(self):
        solo = {"ultimos": 2, "semanas": 0, "meses": 0}
        self.assertEqual(L.que_se_queda(dias(0, 1, 2, 300), solo, dias(0)[0], fijados=dias(1, 300)), set(dias(0, 1, 2, 300)))

    def test_un_danado_no_ocupa_el_lugar_de_uno_bueno(self):
        solo = {"ultimos": 2, "semanas": 0, "meses": 0}
        self.assertEqual(L.que_se_queda(dias(0, 1, 2, 3), solo, dias(0)[0], danados=dias(1)), set(dias(0, 1, 2)))

    def test_el_recien_hecho_se_queda_aunque_el_reloj_este_mal(self):
        viejo = "novamc-2001-01-01_0000.tar.gz"
        self.assertIn(viejo, L.que_se_queda([viejo, *dias(0, 1, 2)], {"ultimos": 1, "semanas": 0, "meses": 0}, viejo))

    def test_numeros_raros_no(self):
        for g in ({"ultimos": 0}, {"ultimos": True}, {"ultimos": 7.5}, {"semanas": -1}, {"x": 1}, [], None, {"meses": "3"}, {"ultimos": 1000}):
            self.assertIsNone(L.guardar_ok(g), g)
        self.assertEqual(L.guardar_ok({"semanas": 0}), {"ultimos": 7, "semanas": 0, "meses": 3})


class ConLugares(ConCasa):
    def lugar(self, nombre, **mas):
        ruta = os.path.join(self.casa, nombre)
        os.makedirs(ruta, exist_ok=True)
        self.pedir(op="poner", lugar={"ruta": ruta, **mas})
        return next(x for x in self.lista()["lugares"] if x["ruta"] == ruta)

    def pedir(self, bien=True, **d):
        codigo, salida = self.correr(self.R.cambiar_lugares, json.dumps(d))
        self.assertEqual(codigo == 0, bien, salida or codigo)
        return salida

    def diario(self):
        with mock.patch.object(self.R, "conectar_rcon", lambda avisar=True: None):
            codigo, salida = self.correr(self.R.main, True)
        self.assertEqual(codigo, 0, salida)
        return salida

    def en(self, lugar):
        return L.nombres(os.path.join(lugar["ruta"], "novamc-respaldos"))

    def usb(self, nombre):
        ruta = os.path.join(self.casa, nombre)
        os.makedirs(ruta, exist_ok=True)
        return {"ruta": ruta, "tipo": "usb", "nombre": nombre}


class PruebaVariosLugares(ConLugares):
    def test_a_tres_lugares_y_si_uno_falla_los_demas_terminan(self):
        a, b, c = self.lugar("disco"), self.lugar("red"), self.lugar("OneDrive")
        self.assertEqual([x["tipo"] for x in (a, b, c)], ["carpeta", "carpeta", "nube"])
        shutil.rmtree(os.path.join(b["ruta"], "novamc-respaldos"))
        self.respaldar()
        nuevo = self.nombres()[0]
        self.assertEqual((self.en(a), self.en(b), self.en(c)), ([nuevo], [], [nuevo]))
        va = {x["id"]: x for x in self.lista()["lugares"]}
        self.assertEqual([va[x["id"]]["estado"]["bien"] for x in (a, b, c)], [True, False, True])
        self.assertIn("Conéctalo o quítalo", va[b["id"]]["estado"]["error"])
        self.assertTrue(va[a["id"]]["libre_gb"] > 0)
        self.assertFalse(va[b["id"]]["conectado"])
        self.assertEqual([x["lugar"] for x in self.lista()["avisos"]], [b["id"]])
        self.assertFalse(self.lista()["copia"]["bien"])          # una app vieja tambien se entera

    def test_cada_lugar_guarda_los_suyos(self):
        a, b = self.lugar("a", guardar={"ultimos": 1, "semanas": 0, "meses": 0}), self.lugar("b", guardar={"ultimos": 3, "semanas": 0, "meses": 0})
        for x in (a, b):
            for n in ("novamc-2026-01-01_0400.tar.gz", "novamc-2026-01-02_0400.tar.gz", "novamc-2026-01-03_0400.tar.gz", "mis fotos.zip"):
                with open(os.path.join(x["ruta"], "novamc-respaldos", n), "wb") as f:
                    f.write(b"x")
        self.respaldar()
        self.assertEqual((len(self.en(a)), len(self.en(b))), (1, 3))
        self.assertTrue(os.path.exists(os.path.join(a["ruta"], "novamc-respaldos", "mis fotos.zip")))
        self.pedir(op="poner", lugar={"id": b["id"], "guardar": {"ultimos": 2}})
        self.assertEqual(next(x for x in self.lista()["lugares"] if x["id"] == b["id"])["guardar"], {"ultimos": 2, "semanas": 0, "meses": 0})

    def test_a_la_nube_van_sin_contrasenas_y_a_un_disco_completos(self):
        self.escribir("server.properties", b"level-name=Mi mundo\nrcon.password=SuperSecreta9\n")
        nube, disco = self.lugar("Dropbox"), self.lugar("disco")
        self.respaldar()
        for x, hay in ((nube, False), (disco, True)):
            ruta = os.path.join(x["ruta"], "novamc-respaldos", self.nombres()[0])
            self.assertEqual(self.R.revisar(ruta), "")
            with tarfile.open(ruta) as t:
                self.assertEqual(b"SuperSecreta9" in t.extractfile("minecraft-server/server.properties").read(), hay, x["tipo"])
        self.assertEqual([n for n in os.listdir(self.respaldos) if n.endswith(".parcial")], [])

    def test_lugares_que_no_se_aceptan(self):
        a = self.lugar("a")
        for ruta in ("relativa", "", None, 5, self.srv, self.respaldos, os.path.join(self.casa, "no-existe"), a["ruta"], os.path.join(a["ruta"], "novamc-respaldos"), "C:\\x\ny"):
            with self.subTest(ruta=ruta):
                self.pedir(bien=False, op="poner", lugar={"ruta": ruta})
        self.pedir(bien=False, op="poner", lugar={"id": "00000000", "guardar": {"ultimos": 1}})
        self.pedir(bien=False, op="nada")
        self.assertEqual(len(self.lista()["lugares"]), 1)
        for n in range(L.MAX_LUGARES - 1):
            self.lugar(f"l{n}")
        os.makedirs(os.path.join(self.casa, "uno-mas"))
        self.pedir(bien=False, op="poner", lugar={"ruta": os.path.join(self.casa, "uno-mas")})

    def test_quitar_un_lugar_no_borra_lo_que_hay(self):
        a = self.lugar("a")
        self.respaldar()
        self.pedir(op="quitar", id=a["id"])
        self.assertEqual((self.lista()["lugares"], self.en(a)), ([], self.nombres()))

    def test_la_carpeta_de_antes_pasa_a_ser_un_lugar(self):
        ruta = os.path.join(self.casa, "vieja")
        os.makedirs(os.path.join(ruta, "novamc-respaldos"))
        L.guardar_json(self.R.LUGARES.config_f, {"dormir": 1, "respaldos": {"conservar": 5, "carpeta": ruta}})
        x = self.lista()["lugares"][0]
        self.assertEqual((x["ruta"], x["guardar"]), (ruta, {"ultimos": 5, "semanas": 0, "meses": 0}))
        self.respaldar()
        self.assertEqual(self.en(x), self.nombres())
        self.lugar("otro")
        self.assertEqual([x["ruta"] for x in self.lista()["lugares"]], [ruta, os.path.join(self.casa, "otro")])
        self.pedir(op="quitar", id=x["id"])
        self.assertEqual(len(self.lista()["lugares"]), 1)          # no vuelve a salir

    def test_una_usb_se_reconoce_aunque_cambie_de_letra_y_no_se_escribe_en_otra(self):
        e, f = self.usb("E"), self.usb("F")
        with mock.patch.object(L, "discos", lambda: [e]):
            lugar = self.lugar("E")
            self.respaldar()
        self.assertEqual(lugar["tipo"], "usb")
        os.remove(os.path.join(self.respaldos, self.nombres()[0]))
        shutil.rmtree(f["ruta"])
        shutil.move(e["ruta"], f["ruta"])          # la misma USB, ahora en F
        otra = self.usb("E")                      # y en E hay otra
        os.makedirs(os.path.join(otra["ruta"], "novamc-respaldos"))
        guardado = next(x for x in self.R.LUGARES.todos())
        with mock.patch.object(L, "discos", lambda: [otra, f]):
            self.assertEqual(self.R.LUGARES.encontrar(guardado), os.path.join(f["ruta"], "novamc-respaldos"))
            self.respaldar()
        self.assertEqual((len(L.nombres(os.path.join(f["ruta"], "novamc-respaldos"))), L.nombres(os.path.join(otra["ruta"], "novamc-respaldos"))), (1, []))

    def test_un_disco_que_no_contesta_no_deja_esperando(self):
        self.lugar("a")
        with mock.patch.object(L, "ESPERA_LUGAR_S", 0.05), mock.patch.object(L.Lugares, "encontrar", lambda *_: time.sleep(2)):
            antes = time.time()
            self.assertFalse(self.lista()["lugares"][0]["conectado"])
        self.assertLess(time.time() - antes, 1.5)

    def test_fijar_y_soltar(self):
        self.respaldar()
        nombre = self.nombres()[0]
        self.pedir(op="fijar", archivo=nombre, si=True)
        self.assertEqual(self.lista()["fijados"], [nombre])
        codigo, _ = self.correr(self.R.borrar, nombre)
        self.assertNotEqual(codigo, 0)
        self.assertEqual(self.nombres(), [nombre])
        self.pedir(op="fijar", archivo=nombre, si=False)
        self.assertEqual(self.lista()["fijados"], [])
        for malo in ("../x", "novamc-2026-01-01_0400.tar.gz/../..", None):
            self.pedir(bien=False, op="fijar", archivo=malo, si=True)


class PruebaDosPCs(ConLugares):
    """Dos PCs que guardan en el mismo disco de red: cada una borraba los viejos de la otra."""

    def setUp(self):
        super().setUp()
        self.disco = os.path.join(self.casa, "red")
        self.base = os.path.join(self.disco, "novamc-respaldos")
        os.makedirs(self.disco)

    def otra_pc(self):
        """Los lugares de otra PC, con su propia carpeta personal y un respaldo suyo de la misma hora."""
        casa = os.path.join(self.casa, "otra")
        os.makedirs(os.path.join(casa, "respaldos"), exist_ok=True)
        with mock.patch.dict(os.environ, {"HOME": casa, "USERPROFILE": casa}):
            return L.Lugares(self.R.perfil.actual(ident="principal"), lambda t: None)

    def copiar(self, lugares, nombre, texto):
        ruta = os.path.join(lugares.destino, nombre)
        os.makedirs(lugares.destino, exist_ok=True)
        with open(ruta, "w") as f:
            f.write(texto)
        lugar = lugares.todos()[0]
        self.assertEqual(lugares.copiar(lugar, nombre, lambda x: ruta), "")

    def test_cada_una_en_su_carpeta(self):
        una, otra = self.R.LUGARES, self.otra_pc()
        for x in (una, otra):
            self.assertEqual(x.poner({"ruta": self.disco, "guardar": {"ultimos": 1, "semanas": 0, "meses": 0}}), "")
        self.assertNotEqual(una.carpeta_de({"ruta": self.disco}), otra.carpeta_de({"ruta": self.disco}))
        self.copiar(una, VIEJOS[0], "de una")
        for n in VIEJOS[:3]:
            self.copiar(otra, n, "de la otra")
        self.assertEqual(L.nombres(self.base), VIEJOS[:1])
        with open(os.path.join(self.base, VIEJOS[0])) as f:
            self.assertEqual(f.read(), "de una")
        self.assertEqual(L.nombres(otra.carpeta_de({"ruta": self.disco})), [VIEJOS[2]])
        self.copiar(una, VIEJOS[1], "de una")
        self.assertEqual(L.nombres(self.base), [VIEJOS[1]])          # los suyos si los rota

    def test_las_que_ya_compartian_dejan_de_borrarse(self):
        """Con la version de antes las dos escribian en la misma carpeta."""
        self.poner_viejos(3, carpeta=self.base)
        una, otra = self.R.LUGARES, self.otra_pc()
        for x in (una, otra):
            x.escribir({"carpeta": self.disco, "guardar": {"ultimos": 1, "semanas": 0, "meses": 0}})
        self.poner_viejos(1)          # solo el primero es de esta PC
        self.copiar(una, VIEJOS[3], "de una")
        self.assertEqual(L.nombres(self.base), VIEJOS[1:4])
        self.copiar(otra, VIEJOS[4], "de la otra")
        self.assertEqual(L.nombres(self.base), VIEJOS[1:4])

    def test_una_pc_nueva_ve_y_trae_lo_que_habia(self):
        """Se dano la PC: en la nueva se conecta el disco de siempre para volver a poner el mundo."""
        vieja, nueva = self.otra_pc(), self.R.LUGARES
        vieja.poner({"ruta": self.disco})
        self.copiar(vieja, VIEJOS[0], "el mundo")
        nueva.poner({"ruta": self.disco})
        lugar = nueva.ver()[0]
        self.assertEqual([c["archivo"] for c in lugar["copias"]], VIEJOS[:1])
        self.assertEqual(nueva.traer(lugar["id"], VIEJOS[0]), "")
        with open(os.path.join(self.respaldos, VIEJOS[0])) as f:
            self.assertEqual(f.read(), "el mundo")

    def test_una_usb_compartida_guarda_su_marca(self):
        discos = [self.usb("red")]
        with mock.patch.object(L, "discos", lambda: discos):
            una, otra = self.R.LUGARES, self.otra_pc()
            for x in (una, otra):
                self.assertEqual(x.poner({"ruta": self.disco}), "")
            self.copiar(una, VIEJOS[0], "de una")
            self.copiar(otra, VIEJOS[0], "de la otra")
            os.rename(self.disco, self.disco + "-F")          # otra letra
            discos[:] = [self.usb("red-F")]
            self.copiar(otra, VIEJOS[1], "de la otra")
            self.assertEqual(L.nombres(os.path.join(self.disco + "-F", "novamc-respaldos")), VIEJOS[:1])

    def test_a_una_nube_no_se_pisa_lo_de_otra_pc(self):
        una = self.R.LUGARES
        lugar = {"id": "0" * 8, "ruta": "nube", "tipo": "remoto", "nombre": "Nube", "guardar": {"ultimos": 1, "semanas": 0, "meses": 0}}
        donde = mock.Mock(spec=L.nube.EnNube)
        donde.nombres.return_value, donde.copias.return_value, donde.libre_gb.return_value = VIEJOS[:3], [], 1
        os.makedirs(una.destino, exist_ok=True)
        ruta = os.path.join(una.destino, VIEJOS[2])
        with open(ruta, "w") as f:
            f.write("x")
        with mock.patch.object(una, "abrir", return_value=donde):
            self.assertIn("otra PC", una.copiar(lugar, VIEJOS[2], lambda x: ruta))
            donde.subir.assert_not_called()
            self.assertEqual(una.copiar(lugar, VIEJOS[3], lambda x: ruta), "")
        donde.borrar.assert_not_called()


class PruebaDiario(ConLugares):
    def test_si_nadie_jugo_no_se_repite_pero_llega_a_donde_falta(self):
        self.diario()
        antes = self.nombres()
        os.rename(os.path.join(self.respaldos, antes[0]), os.path.join(self.respaldos, "novamc-2026-01-05_0400.tar.gz"))
        antes = self.nombres()
        e = self.R._estado()
        self.R._anotar(quieto={**e["quieto"], "archivo": antes[0]}, revisados={antes[0]: next(iter(e["revisados"].values()))})
        self.escribir("Mi mundo/region/r.0.0.mca", b"el terreno lo reescribe solo")
        self.escribir("Mi mundo/level.dat", b"la hora")
        self.escribir("logs/latest.log", b"otra linea")
        a = self.lugar("a")
        self.assertIn("Nadie jugó", self.diario())
        self.assertEqual((self.nombres(), self.en(a)), (antes, antes))
        self.assertNotIn("También lo copié", self.diario())          # ya esta ahi: no se copia otra vez
        for ruta in ("Mi mundo/playerdata/ana.dat", "server.properties", "mods/otro.jar", "Mi mundo/datapacks/ñandú/data/x.json", "plugins/Tienda/data/precios.yml"):
            with self.subTest(ruta=ruta):
                self.escribir(ruta, ruta.encode() + b" cambio")
                self.assertNotIn("Nadie jugó", self.diario())
                self.assertIn("Nadie jugó", self.diario())
        self.assertNotIn("Nadie jugó", self.respaldar())          # si la persona lo pide, se hace

    def test_una_vez_al_mes_se_prueba_el_mas_nuevo_de_cada_lugar(self):
        a = self.lugar("a")
        self.diario()
        l, ruta = self.R.LUGARES, os.path.join(a["ruta"], "novamc-respaldos", self.nombres()[0])
        prueba = lambda: l.estado()["lugares"][a["id"]].get("prueba")
        self.assertIsNone(prueba())
        l.probar_si_toca(self.R.revisar, time.time() + 31 * DIA)
        self.assertTrue(prueba()["bien"])
        with open(ruta, "r+b") as f:
            f.truncate(500)
        l.probar_si_toca(self.R.revisar, time.time() + 40 * DIA)
        self.assertTrue(prueba()["bien"])          # todavia no toca
        l.probar_si_toca(self.R.revisar, time.time() + 62 * DIA)
        self.assertFalse(prueba()["bien"])
        self.assertIn("dañado", self.lista()["avisos"][0]["titulo"])
        self.diario()          # y al dia siguiente se copia otra vez
        self.assertEqual(self.R.revisar(ruta), "")


class PruebaTraer(ConLugares):
    def test_uno_que_solo_esta_en_un_lugar_vuelve_y_se_puede_restaurar(self):
        a, b = self.lugar("a"), self.lugar("b")
        self.respaldar()
        nombre = self.nombres()[0]
        os.remove(os.path.join(self.respaldos, nombre))
        self.assertEqual([c["archivo"] for c in self.lista()["lugares"][0]["copias"]], [nombre])
        ruta = os.path.join(a["ruta"], "novamc-respaldos", nombre)
        with open(ruta, "r+b") as f:
            f.truncate(700)
        codigo, salida = self.correr(self.R.traer, a["id"], nombre)
        self.assertEqual((codigo != 0, f"Hay otra igual en {b['nombre']}" in salida), (True, True), salida)
        self.assertEqual(self.nombres(), [])
        self.assertEqual(self.correr(self.R.traer, b["id"], nombre)[0], 0)
        self.assertEqual((self.nombres(), self.R.revisar(os.path.join(self.respaldos, nombre))), ([nombre], ""))
        for ident, n in ((b["id"], "../../x"), ("zz", nombre), (b["id"], "novamc-2020-01-01_0000.tar.gz")):
            os.remove(os.path.join(self.respaldos, nombre)) if self.nombres() else None
            self.assertNotEqual(self.correr(self.R.traer, ident, n)[0], 0)


class PruebaSalud(unittest.TestCase):
    AHORA = 1_800_000_000

    def ver(self, tipo="usb", **estado):
        return L.salud([{"id": "a", "tipo": tipo, "nombre": "E:"}], {"lugares": {"a": estado}}, self.AHORA)

    def test_avisa_en_cada_caso_y_se_calla_con_todo_bien(self):
        self.assertEqual(self.ver(bien=True, copiado=self.AHORA - DIA), [])
        self.assertEqual(self.ver(), [])          # recien agregado
        self.assertEqual(self.ver("carpeta", bien=True, copiado=self.AHORA - 9 * DIA), [])          # no salva de un disco danado: no se cuenta
        self.assertRegex(self.ver(bien=True, copiado=self.AHORA - 5 * DIA)[0]["titulo"], r"^Llevas 5 días")
        self.assertEqual([x["titulo"] for x in self.ver(bien=False, error="El disco está lleno.", copiado=self.AHORA)], ["No se pudo copiar en la USB E:"])

    def test_los_tipos_de_lugar(self):
        casa = os.path.expanduser("~")
        with mock.patch.object(L, "discos", lambda: []):
            for ruta, tipo in ((r"\\NAS\juegos", "red"), (os.path.join(casa, "Google Drive", "x"), "nube"), (os.path.join(casa, "OneDrive - Casa"), "nube"),
                               (os.path.join(casa, "Boxeo"), "carpeta"), (os.path.join(casa, "Documentos"), "carpeta")):
                self.assertEqual(L.tipo_de(ruta), tipo, ruta)
        self.assertTrue(re.fullmatch(r"[0-9a-f]{8}", os.urandom(4).hex()))


class PruebaAguanta(ConLugares):
    """De la revision de seguridad."""

    def test_una_copia_a_medias_de_un_corte_de_luz_no_se_sube(self):
        nube = self.lugar("OneDrive")
        os.makedirs(self.respaldos, exist_ok=True)
        with open(os.path.join(self.respaldos, "sin-secretos.parcial"), "wb") as f:
            f.write(b"a medias")
        self.respaldar()
        ruta = os.path.join(nube["ruta"], "novamc-respaldos", self.nombres()[0])
        self.assertEqual(self.R.revisar(ruta), "")

    def test_un_respaldo_cambiado_por_otro_no_se_usa(self):
        x = self.lugar("disco")
        self.respaldar()
        nombre, = self.nombres()
        alla = os.path.join(x["ruta"], "novamc-respaldos", nombre)
        with tarfile.open(alla, "w:gz") as t:          # sano, pero no es el que se guardo
            t.add(__file__, "otro.txt")
        os.remove(os.path.join(self.respaldos, nombre))
        codigo, salida = self.correr(self.R.traer, x["id"], nombre)
        self.assertNotEqual(codigo, 0)
        self.assertIn("alguien lo cambió", salida)
        self.assertEqual(self.nombres(), [])

    def test_uno_que_abierto_llena_el_disco_se_rechaza(self):
        self.respaldar()
        self.assertIn("no cabe", self.R.revisar(os.path.join(self.respaldos, self.nombres()[0]), cabe=3))

    def test_si_uno_falla_de_forma_rara_los_demas_siguen(self):
        malo, bueno = self.lugar("disco"), self.lugar("otro")
        subir = L.EnCarpeta.subir
        def raro(yo, origen, archivo):
            if yo.carpeta.startswith(malo["ruta"]):
                raise tarfile.ReadError("raro")
            return subir(yo, origen, archivo)
        with mock.patch.object(L.EnCarpeta, "subir", raro):
            self.respaldar()
        self.assertEqual((len(self.en(malo)), len(self.en(bueno))), (0, 1))

    def test_dos_a_la_vez_no_se_pisan(self):
        import threading
        yo = self.R.LUGARES
        hilos = [threading.Thread(target=yo._anotar_lugar, args=(f"{i:08x}",), kwargs={"hora": i}) for i in range(12)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertEqual(len(yo.estado()["lugares"]), 12)


if __name__ == "__main__":
    unittest.main()
