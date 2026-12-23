"""reglas.py: cada fallo conocido, con lo que escriben de verdad Fabric, Forge, NeoForge y Paper.
Los recortes salen de sus fuentes y de los registros de ejemplo de aternosorg/codex-minecraft (MIT).

    cd app && python -m unittest pruebas.prueba_reglas
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import analizador as A  # noqa: E402

CLASE = "has been compiled by a more recent version of the Java Runtime (class file version {}.0), this version of the Java Runtime only recognizes class file versions up to {}.0"
NO_CARGA = "[19:03:11] [Server thread/ERROR]: [ModernPluginLoadingStrategy] Could not load plugin '{}' in folder 'plugins/.paper-remapped'\norg.bukkit.plugin.InvalidPluginException: "


class Base(unittest.TestCase):
    def ve(self, texto, tipo, *esperados):
        """`esperados`: ids, en orden. Devuelve el primero."""
        r = A.analizar({"log": texto}, tipo)
        self.assertEqual([p["id"] for p in r], list(esperados), r)
        return r[0] if r else None

    def dice(self, p, *trozos):
        for t in trozos:
            self.assertIn(t, p["titulo"] + " | " + p["texto"])


class Java(Base):
    def test_el_servidor_pide_uno_mas_nuevo(self):
        self.dice(self.ve("java.lang.UnsupportedClassVersionError: net/minecraft/bundler/Main " + CLASE.format(65, 61), None, "java_vieja"), "necesita Java 21", "tiene Java 17")
        self.dice(self.ve('Exception in thread "main" java.lang.IllegalStateException: Current Java is 17 but we require at least 21', "forge", "java_vieja"), "necesita Java 21", "tiene Java 17")

    def test_un_java_8_no_entiende_como_se_prende_forge(self):
        for dicho in ("Error: Could not find or load main class @libraries.net.minecraftforge.forge.1.20.1-47.4.29.unix_args.txt",
                      "Error: no se ha encontrado o cargado la clase principal @libraries.net.minecraftforge.forge.1.20.1-47.4.29.win_args.txt",
                      "Fehler: Hauptklasse @libraries.net.minecraftforge.forge.1.20.1-47.4.29.unix_args.txt konnte nicht gefunden oder geladen werden"):
            self.ve(dicho, "forge", "java_vieja")
        self.ve("Error: no se ha encontrado o cargado la clase principal server.jar", None, "jar")

    def test_demasiado_nuevo_para_un_servidor_viejo(self):
        for tipo, dicho in (("forge", "Caused by: java.lang.ClassCastException: class jdk.internal.loader.ClassLoaders$AppClassLoader cannot be cast to class java.net.URLClassLoader (jdk"),
                            ("forge", "java.lang.IllegalAccessError: class cpw.mods.modlauncher.SecureJarHandler (in unnamed module @0x28a16582) cannot access class sun.security.util.ManifestEntryVerifier (in"),
                            ("paper", "Unsupported Java detected (62.0). Only up to Java 15 is supported.")):
            self.ve(dicho, tipo, "java_nueva")

    def test_un_mod_pide_uno_mas_nuevo_que_el_del_servidor(self):
        """Reparar Java no lo arregla: el del servidor es el que pide Minecraft."""
        texto = "java.lang.UnsupportedClassVersionError: testmod/testa/Main " + CLASE.format(69, 61)
        self.dice(self.ve(texto, "forge", "mod_java"), "Java 25", "Java 17")
        p = self.ve("\t - Mod 'Foo' (foo) 1.0.0 requires version 99 or later of 'Java HotSpot(TM) 64-Bit Server VM' (java), but only the wrong version is present: 25!", "fabric", "mod_java")
        self.dice(p, "Foo", "Java 25")
        self.assertEqual((p["culpable"], p["segura"]), ({"id": "foo", "nombre": "Foo"}, True))


class DependenciasDeFabric(Base):
    LOG = "[11:37:10] [main/ERROR]: Incompatible mods found!\n\t - Mod 'Indium' (indium) 1.0.27+mc1.20.1 "

    def test_falta(self):
        p = self.ve(self.LOG + "requires version 3.2.0 or later of fabric-renderer-api-v1, which is missing!", "fabric", "mod_falta")
        self.dice(p, "Falta el mod fabric-renderer-api-v1", "Indium")
        self.assertEqual((p["falta"], p["culpable"], p["segura"]), ("fabric-renderer-api-v1", {"id": "indium", "nombre": "Indium"}, True))
        for forma, falta in (("requires any version of mod pehkui, which is missing!", "pehkui"), ("requires any version of 'Fabric API' (fabric-api), which is missing!", "fabric-api")):
            self.assertEqual(self.ve(self.LOG + forma, "fabric", "mod_falta")["falta"], falta)

    def test_faltan_varios(self):
        self.ve("\n".join(self.LOG + f"requires any version of mod {x}, which is missing!" for x in ("pehkui", "origins", "pehkui")), "fabric", "mod_falta", "mod_falta")

    def test_esta_pero_en_otra_version(self):
        p = self.ve(self.LOG + "requires version 0.5.3 of mod 'Sodium' (sodium), but only the wrong version is present: 0.4.10+build.27!", "fabric", "mod_otra_version")
        self.dice(p, "Indium", "Sodium", "0.4.10+build.27")
        self.assertNotIn("segura", p)          # puede sobrar cualquiera de los dos
        self.ve(self.LOG + "requires version 1.21.1 of 'Minecraft' (minecraft), but only the wrong version is present: 1.21.11!", "fabric", "mod_version")

    def test_fabric_viejo(self):
        self.dice(self.ve("\t - Mod 'Foo' (foo) 1.0.0 requires version 99.0.0 or later of mod 'Fabric Loader' (fabricloader), but only the wrong version is present: 0.20.1!", "fabric", "mod_loader"),
                  "Foo", "0.20.1")


class DependenciasDeForge(Base):
    CABEZA = "[main/ERROR] [ne.mi.fm.lo.ModSorter/LOADING]: Missing or unsupported mandatory dependencies:\n"

    def linea(self, falta, pide, hay="[MISSING]", rango="[2.0,)"):
        return f"\tMod ID: '{falta}', Requested by: '{pide}', Expected range: '{rango}', Actual version: '{hay}'\n"

    def test_falta(self):
        for tipo in ("forge", "neoforge"):
            r = self.ve(self.CABEZA + self.linea("testb", "testa") + self.linea("testc", "testa"), tipo, "mod_falta", "mod_falta")
            self.dice(r, "Falta el mod testb", "testa")
            self.assertEqual((r["falta"], r["culpable"]), ("testb", {"id": "testa", "nombre": "testa"}))

    def test_lo_mismo_dicho_de_dos_maneras_sale_una_vez(self):
        for otra in ("ModLoadingException: Mod §etesta§r requires §6testb§r §o1 or above§r\n§7Currently, §6testb§r§7 is §o§nnot installed", "\tFailure message: Mod testa requires testb 1.0 or above\n\t\tCurrently, testb is not installed"):
            self.dice(self.ve(otra, "forge", "mod_falta"), "Falta el mod testb", "testa")
            self.assertTrue(self.ve(self.CABEZA + self.linea("testb", "testa") + otra, "neoforge", "mod_falta")["segura"])

    def test_si_dos_necesitan_el_mismo_quitar_uno_no_basta(self):
        self.assertNotIn("segura", self.ve(self.CABEZA + self.linea("lib", "a") + self.linea("lib", "b"), "forge", "mod_falta"))

    def test_otra_version(self):
        self.dice(self.ve(self.CABEZA + self.linea("testb", "testa", "1.0.0"), "forge", "mod_otra_version"), "testa", "testb", "1.0.0")
        self.dice(self.ve(self.CABEZA + self.linea("minecraft", "testa", "1.20.1"), "forge", "mod_version"), "testa")
        for cual in ("forge", "neoforge"):
            self.dice(self.ve(self.CABEZA + self.linea(cual, "testa", "47.4.29", "[999,)"), cual, "mod_loader"), "testa", "47.4.29")

    def test_las_opcionales_no_son_un_problema(self):
        opcional = "[main/ERROR]: Unsupported installed optional dependencies:\n" + self.linea("jei", "testa", "1.0")
        self.ve(opcional, "forge")
        self.ve(self.CABEZA + self.linea("testb", "testa") + opcional + "[main/INFO]: sigue", "forge", "mod_falta")

    def test_forge_1_12(self):
        p = self.ve("[Server thread/FATAL] [FML]: net.minecraftforge.fml.common.MissingModsException: Mod cofhcore (CoFH Core) requires [redstoneflux@[2.1.0,2.2.0), codechickenlib@[3.2.2,)]", "forge", "mod_necesita")
        self.dice(p, "CoFH Core", "redstoneflux, codechickenlib")


class Plugins(Base):
    def test_falta_otro(self):
        for dicho in ("org.bukkit.plugin.UnknownDependencyException: Unknown/missing dependency plugins: [Multiverse-Core, example.plugin]. Please download and install these plugins to run 'Mclogs'.",
                      "org.bukkit.plugin.UnknownDependencyException: Unknown/missing dependency plugins: [WorldEdit]",
                      "org.bukkit.plugin.UnknownDependencyException: Unknown dependency LuckPerms. Please download and install LuckPerms to run this plugin."):
            p = self.ve("[19:03:11] [Server thread/ERROR]: Could not load 'plugins/x-7.0.jar' in folder 'plugins'\n" + dicho, "paper", "plugin_falta")
            self.assertEqual((p["nivel"], p["culpable"]), ("aviso", {"archivo": "x-7.0.jar"}))          # el servidor prende sin el
        self.dice(p, "LuckPerms")

    def test_para_otro_minecraft(self):
        for dicho in ("Unsupported API version 1.25", "Plugin API version 1.20 is lower than the minimum allowed version. Please update or replace it."):
            p = self.ve(NO_CARGA.format("worldedit-7.3.jar") + dicho, "paper", "plugin_version")
            self.assertEqual(p["culpable"], {"archivo": "worldedit-7.3.jar"})

    def test_pide_un_java_mas_nuevo(self):
        self.dice(self.ve(NO_CARGA.format("mclogs.jar") + "java.lang.UnsupportedClassVersionError: gs/mclo/bukkit/MclogsPlugin " + CLASE.format(69, 65), "paper", "plugin_java"), "mclogs.jar", "Java 25", "Java 21")

    def test_repetido(self):
        for dicho in ("Ambiguous plugin name `WorldEdit' for files `plugins/we-7.0.jar' and `plugins/we-7.1.jar' in `plugins'",
                      "[ModernPluginLoadingStrategy] Ambiguous plugin name 'WorldEdit' for files 'plugins\\.paper-remapped\\we-7.0.jar' and 'plugins\\.paper-remapped\\we-7.1.jar' in 'plugins'"):
            self.dice(self.ve(dicho, "paper", "plugin_repetido"), "WorldEdit", "we-7.0.jar", "we-7.1.jar")

    def test_no_es_un_plugin_o_esta_danado(self):
        for dicho in ("Error loading plugin: java.lang.IllegalArgumentException: Directory 'plugins/a.jar' does not contain a paper-plugin.yml or plugin.yml! Could not determine plugin type, cannot load a plugin from it!",
                      "Error loading plugin: plugins/a.jar appears to be a server jar! Server jars do not belong in the plugin folder."):
            self.assertEqual(self.ve(dicho, "paper", "plugin_no_es")["culpable"], {"archivo": "a.jar"})
        self.ve("[DirectoryProviderSource] Error loading plugin: zip END header not found\njava.util.zip.ZipException: zip END header not found", "paper", "plugin_danado")


class ArchivosDeMods(Base):
    def test_repetidos(self):
        p = self.ve("[main/ERROR]: Found duplicate mods:\n\tMod ID: 'rubidium' from mod files: rubidium-0.7.1.jar, embeddium-0.3.31.jar\n", "forge", "mod_repetido")
        self.dice(p, "rubidium", "rubidium-0.7.1.jar, embeddium-0.3.31.jar")
        self.dice(self.ve("Mod §erubidium§r is present in multiple files: a.jar, b.jar", "neoforge", "mod_repetido"), "rubidium", "a.jar, b.jar")
        self.dice(self.ve("[FML/]: Found a duplicate mod Baubles at [/srv/mods/1.7.10/Baubles-1.0.jar, /srv/mods/Baubles-1.1.jar]", "forge", "mod_repetido"), "Baubles-1.0.jar, Baubles-1.1.jar")

    def test_danados(self):
        fin = "java.util.zip.ZipException: zip END header not found"
        for tipo, dicho in (("fabric", "Mod discovery failed!\nCaused by: java.lang.RuntimeException: Error analyzing [/srv/server/mods/mi mod.jar]: " + fin),
                            ("forge", "[main/ERROR]: Zip Error when loading jar file /server/mods/mi mod.jar\n" + fin),
                            ("forge", "net.minecraftforge.fml.ModLoadingException: Failed to create secure jar for \"/server/mods/mi mod.jar\" - zip END header not found")):
            p = self.ve(dicho, tipo, "mod_danado")
            self.assertEqual((p["culpable"], p["segura"]), ({"archivo": "mi mod.jar"}, True))
        self.assertNotIn("culpable", self.ve('Exception in thread "main" cpw.mods.niofs.union.UnionFileSystem$UncheckedIOException: ' + fin, "forge", "danado_sin_nombre"))

    def test_de_otro_tipo_de_servidor(self):
        for tipo, dicho in (("neoforge", "Skipping jar. File /server/mods/a.jar is for Minecraft Forge or an older version of NeoForge, and cannot be loaded"), ("forge", "File a.jar is a Fabric mod and cannot be loaded"),
                            ("neoforge", "Skipping jar. File mods/a.jar is an incompatible version of OptiFine"), ("forge", "File a.jar is a Bukkit or Bukkit-implementor (Spigot, Paper, etc.) plugin and cannot be loaded"),
                            ("fabric", "[main/WARN]: Found 1 non-fabric mod:\n\t- a.jar\n[main/INFO]: sigue")):
            p = self.ve(dicho, tipo, "mod_ajeno")
            self.dice(p, "a.jar")
            self.assertEqual(p["nivel"], "aviso")          # se lo salta y prende igual
        self.ve("File a.jar is a Fabric mod and cannot be loaded\nFile b.jar is a Fabric mod and cannot be loaded", "forge", "mod_ajeno", "mod_ajeno")
        self.dice(self.ve("[main/WARN]: Found 2 non-fabric mods:\n\t- a.jar\n\t- b c.jar\n[main/INFO]: sigue", "fabric", "mod_ajeno"), "a.jar, b c.jar")

    def test_no_es_un_mod(self):
        self.ve("File testa.jar is not a valid mod file", "forge", "mod_no_es")
        self.ve("[main/ERROR] [FML]: Unable to read the jar file testa.jar - ignoring\njava.util.zip.ZipException: error in opening zip file", "forge", "mod_no_es")
        self.assertEqual(self.ve("\tFailure message: Invalid mod file found /server/mods/testfabric.jar", "forge", "mod_invalido")["nivel"], "mal")          # este no deja prender


class SoloParaElJuego(Base):
    FORGE = "java.lang.RuntimeException: Attempted to load class net/minecraft/client/gui/screens/Screen for invalid dist DEDICATED_SERVER"

    def test_se_dice_cual_es(self):
        for tipo, dicho, culpable in (
                ("forge", "\tFailure message: Test TESTA (testa) has failed to load correctly\n\t\t" + self.FORGE, {"id": "testa", "nombre": "Test TESTA"}),
                ("neoforge", "Loading errors encountered:\n\t- Controlify (controlify) has failed to load correctly\n\t  " + self.FORGE, {"id": "controlify", "nombre": "Controlify"}),
                ("fabric", "java.lang.RuntimeException: Could not execute entrypoint stage 'main' due to errors, provided by 'foo' at 'foo.FooMain'!\n\tat a.b(C.java:1)\n"
                           "Caused by: java.lang.RuntimeException: Cannot load class foo.FooClient in environment type SERVER", {"id": "foo", "nombre": "foo"}),
                ("fabric", "[main/ERROR]: Mixin prepare for mod foo failed preparing MinecraftMixin in foo.mixins.json: org.spongepowered.asm.mixin.transformer.throwables.InvalidMixinException "
                           "Cannot load class foo.mixin.MinecraftMixin in environment type SERVER", {"id": "foo", "nombre": "foo"})):
            p = self.ve(dicho, tipo, "mod_cliente")
            self.assertEqual((p["culpable"], p["segura"]), (culpable, True))
            self.dice(p, culpable["nombre"])

    def test_si_no_se_sabe_cual_no_se_acusa_a_ninguno(self):
        for dicho in (self.FORGE, "java.lang.RuntimeException: Cannot load class foo.FooClient in environment type SERVER"):
            self.assertNotIn("culpable", self.ve(dicho, None, "mod_cliente"))


class NoSeInventa(Base):
    def test_un_registro_normal_con_avisos_de_siempre(self):
        self.ve("[main/WARN]: Ambiguity between arguments [teleport, destination] and [teleport, targets]\n[main/INFO]: No dependencies to load found. Skipping!\n"
                "[Server thread/WARN]: Mod foo recommends any version of bar, which is missing!\n[main/WARN]: Mod 'A' (a) 1.0 recommends any version of mod b, which is missing!\n"
                "[main/WARN]: @Mixin target net/minecraft/client/gui/Gui was not found foo.mixins.json:GuiMixin", "fabric")

    def test_un_plugin_que_falta_no_explica_una_caida(self):
        """Paper prende sin el: si el servidor se cayo, fue por otra cosa y se dice que no se sabe."""
        from pruebas.programa import S
        log = "Could not load 'plugins/x.jar' in 'plugins'\norg.bukkit.plugin.UnknownDependencyException: Unknown/missing dependency plugins: [Vault]"
        r = S._armar_diagnostico("failed", "dead", "", "0", log, "crash-1.txt\nDescription: Exception in server tick loop\n", "", tipo="paper")["problemas"]
        self.assertEqual([p["id"] for p in r], ["desconocido", "plugin_falta"])


if __name__ == "__main__":
    unittest.main()
