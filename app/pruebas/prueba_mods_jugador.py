# revisar: 240 s por prueba
# revisar: 1 por proceso
"""1.7.0, fase 3A: que mods necesita cada amigo. Se dice de donde sale cada respuesta, lo que no se sabe se dice, y el dueño puede corregirlo."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pruebas.programa import S  # noqa: E402
import mods_jugador as mj  # noqa: E402
import prueba_paquete as pp  # noqa: E402
from falso.panel import Panel  # noqa: E402
import prueba_interfaz as pi  # noqa: E402

CORREGIR = "#paraJugar .btn:has-text('Revisar los mods')"


class ConCorregidos(pp.ConMods):
    def setUp(self):
        super().setUp()
        c = tempfile.TemporaryDirectory()
        self.addCleanup(c.cleanup)
        for m in self.info["mods"]:
            m["id"] = m["archivo"][:-4]
        for p in (mock.patch.object(mj, "CORREGIDOS_F", os.path.join(c.name, "mods.json")), mock.patch.object(mj, "clave_servidor", return_value="principal"), mock.patch.object(mj, "anotar"),
                  mock.patch.object(mj, "_gm", side_effect=lambda *a, **k: self.info)):
            p.start()
            self.addCleanup(p.stop)

    def lista(self):
        proyectos = {i: {"id": i, "slug": i, "title": i.title(), "client_side": lado} for i, lado in self.lados.items()}
        return {m["id"]: (m["necesita"], m["segun"]) for m in mj.clasificar(self.info["mods"], self.jars, self.versiones, proyectos, mj.corregidos())}


class PruebaClasificar(ConCorregidos):
    def test_los_cuatro_casos_y_de_donde_sale_cada_uno(self):
        self.assertEqual(self.lista(), {"mochilas": ("obligatorio", "modrinth"), "api": ("obligatorio", "otro"), "lithium": ("opcional", "modrinth"), "regiones": ("no", "modrinth"), "misterio": ("sin_comprobar", "")})

    def test_lo_que_dice_el_archivo_cuando_modrinth_no_sabe(self):
        for entorno, espera in (("server", ("no", "archivo")), ("client", ("opcional", "archivo")), ("*", ("sin_comprobar", ""))):
            self.info["mods"][-1]["entorno"] = entorno
            self.assertEqual(self.lista()["misterio"], espera)
        self.lados["lithium1"] = "unknown"
        self.assertEqual(self.lista()["lithium"], ("sin_comprobar", ""))
        for m in self.info["mods"]:          # Forge no lo dice
            m.pop("entorno")
        self.assertEqual(self.lista()["misterio"], ("sin_comprobar", ""))

    def test_lo_que_corrige_el_dueno_manda_y_sigue_al_actualizar_el_mod(self):
        mj.corregir({"cambios": {"misterio": "obligatorio", "lithium": "no", "mochilas": "opcional"}})
        r = self.lista()
        self.assertEqual((r["misterio"], r["lithium"], r["mochilas"]), (("obligatorio", "dueno"), ("no", "dueno"), ("opcional", "dueno")))
        self.assertEqual(r["api"], ("opcional", "modrinth"))          # ya nadie obligatorio la pide
        self.jars["misterio-2.jar"] = self.jars.pop("misterio.jar")
        self.info["mods"][-1]["archivo"] = "misterio-2.jar"
        self.assertEqual(self.lista()["misterio"], ("obligatorio", "dueno"))
        mj.corregir({"cambios": {"misterio": "", "lithium": ""}})          # vuelve a automatico
        self.assertEqual((self.lista()["misterio"], self.lista()["lithium"]), (("sin_comprobar", ""), ("opcional", "modrinth")))

    def test_solo_acepta_mods_puestos_y_respuestas_de_la_lista(self):
        for malo in ({}, {"cambios": []}, {"cambios": {}}, {"cambios": {"misterio": "quiza"}}, {"cambios": {"no-esta": "no"}}, {"cambios": {"misterio": ["no"]}}, {"cambios": {"misterio": "sin_comprobar"}}):
            with self.subTest(malo), self.assertRaises(ValueError):
                mj.corregir(malo)
        self.assertEqual(mj.corregidos(), {})
        with open(mj.CORREGIDOS_F, "w", encoding="utf-8") as f:
            json.dump({"principal": {"misterio": "raro", "api": 3, "lithium": "no"}}, f)
        self.assertEqual(mj.corregidos(), {"lithium": "no"})


class PruebaPaqueteCorregido(ConCorregidos):
    def test_el_paquete_sigue_lo_que_dijo_el_dueno(self):
        mj.corregir({"cambios": {"lithium": "obligatorio", "misterio": "no"}})
        r = self.armar()
        self.assertEqual([a["path"] for a in r["indice"]["files"]], ["mods/api.jar", "mods/lithium.jar", "mods/mochilas.jar"])
        self.assertEqual(r["aparte"], [])
        mj.corregir({"cambios": {"misterio": "obligatorio"}})          # no esta en Modrinth: no hay enlace oficial, asi que va aparte
        self.assertEqual(self.armar()["aparte"], ["Misterio"])

    def test_la_lista_de_invitar(self):
        import para_jugar
        para_jugar.RECORDADO.clear()
        with mock.patch.object(para_jugar, "estado_instalacion", return_value={"servidor": self.servidor}), mock.patch.object(para_jugar, "_huellas_mods", return_value=self.jars), \
                mock.patch.object(para_jugar, "_gm", return_value=self.info), mock.patch.object(para_jugar, "_modrinth_json", side_effect=self.modrinth) as m:
            r = para_jugar.para_jugar()
            self.assertEqual([x["slug"] for x in r["mods"]], ["api11111", "mochilas1"])
            self.assertEqual(len(r["lista"]), 5)
            antes = m.call_count
            mj.corregir({"cambios": {"misterio": "obligatorio"}})
            r = para_jugar.para_jugar()
            self.assertIn({"titulo": "Misterio", "slug": ""}, r["mods"])
            self.assertEqual(m.call_count, antes)          # corregir no vuelve a preguntar a internet

    def test_corregir_es_solo_del_dueno(self):
        import permisos
        self.assertFalse(permisos.puede("ayudante", "/api/accion", "mods_jugador", []))
        self.assertTrue(permisos.puede("dueno", "/api/accion", "mods_jugador", []))
        with mock.patch.object(S, "anotar", lambda *a: None):
            self.assertEqual(S.accion({"tipo": "mods_jugador", "cambios": {"misterio": "no"}})[0], 0)


class PruebaPantallaMods(pi.ConNavegador):
    def test_se_ven_los_sin_comprobar_y_el_dueno_los_corrige(self):
        with Panel(paso="abierto") as p, self.navegador.abrir(p) as g:
            pi.andar(g, (pi.INVITAR,))
            self.assertIn("1 mod sin comprobar", g.p.locator("#paraJugar").inner_text())
            g.tocar(CORREGIR)
            filas = g.p.locator("#modal .mod-jugador")
            self.assertEqual(filas.count(), len(p.mods))
            self.assertIn("Sin comprobar", filas.first.inner_text())          # lo que falta revisar va primero
            self.assertEqual(g.problemas(), [])
            filas.first.locator("select").select_option("obligatorio")
            g.tocar("#modal .botones .btn:last-child")
            enviado = p.enviadas("/api/accion")[-1]
            self.assertEqual((enviado["tipo"], list(enviado["cambios"].values())), ("mods_jugador", ["obligatorio"]))
            self.assertNotIn("sin comprobar", g.p.locator("#paraJugar").inner_text())
            self.assertEqual(g.problemas(), [])

    def test_sin_cambios_no_manda_nada_y_un_ayudante_no_corrige(self):
        with Panel(paso="abierto") as p, self.navegador.abrir(p) as g:
            pi.andar(g, (pi.INVITAR,))
            g.tocar(CORREGIR)
            g.tocar("#modal .botones .btn:last-child")
            self.assertEqual(p.enviadas("/api/accion"), [])
        with Panel(modo="agente", permiso="ayudante", paso="abierto") as p, self.navegador.abrir(p) as g:
            pi.andar(g, (pi.INVITAR,))
            self.assertFalse(g.p.locator(CORREGIR).is_visible())


if __name__ == "__main__":
    unittest.main()
