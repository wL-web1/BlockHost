// Carga idiomas.js y los diccionarios en ingles sin navegador y dice que textos (JSON por stdin) no tienen traduccion.
//   node pruebas/revisar_idiomas.js app/web < textos.json   ->  JSON con los que faltan
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");
const web = process.argv[2];
const memoria = { idioma: "en" };
const ctx = vm.createContext({
  navigator: { language: "en-US", languages: ["en-US"] },
  localStorage: { getItem: k => memoria[k] ?? null, setItem: (k, v) => { memoria[k] = v; }, removeItem: k => { delete memoria[k]; } },
  location: { reload() {} }, document: {}, console,
});
const archivos = ["idiomas.js", ...fs.readdirSync(path.join(web, "idiomas")).filter(f => f.endsWith(".js")).sort().map(f => "idiomas/" + f)];
// const/let de un guion no quedan en el contexto: se exporta IDIOMAS a mano
vm.runInContext(fs.readFileSync(path.join(web, "idiomas.js"), "utf8") + "\nglobalThis.IDIOMAS = IDIOMAS;", ctx, { filename: "idiomas.js" });
for (const f of archivos.slice(1)) vm.runInContext(fs.readFileSync(path.join(web, f), "utf8"), ctx, { filename: f });
const textos = JSON.parse(fs.readFileSync(0, "utf8"));
if (process.argv[3] === "--traducir") process.stdout.write(JSON.stringify(textos.map(t => ctx.IDIOMAS.tr(t))));
else process.stdout.write(JSON.stringify(textos.filter(t => !ctx.IDIOMAS.cubre(t))));
