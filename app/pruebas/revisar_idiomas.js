// Carga idiomas.js y los textos de un idioma sin navegador, como lo hace la pagina, y dice que textos (JSON por stdin) no tienen traduccion.
//   node pruebas/revisar_idiomas.js app/web pt < textos.json                ->  JSON con los que faltan
//   node pruebas/revisar_idiomas.js app/web pt --traducir < textos.json     ->  JSON con las traducciones
//   node pruebas/revisar_idiomas.js app/web --elegir < listas.json          ->  JSON con el idioma que toca a cada PC (["fr-CA", "pt-BR"] -> "pt")
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");
const [web, pedido, modo] = process.argv.slice(2);

function cargar(guardado, idiomasDeLaPc) {
  const archivos = [];
  const ctx = vm.createContext({
    navigator: { language: idiomasDeLaPc[0], languages: idiomasDeLaPc },
    localStorage: { getItem: k => (k === "idioma" ? guardado : null), setItem() {}, removeItem() {} },
    location: { reload() {} }, document: { write: h => archivos.push(/src="\/([^"]+)"/.exec(h)[1]) }, console,
  });
  const correr = (f, mas = "") => vm.runInContext(fs.readFileSync(path.join(web, f), "utf8") + mas, ctx, { filename: f });
  correr("idiomas.js", "\nglobalThis.IDIOMAS = IDIOMAS;");      // const/let de un guion no quedan en el contexto: se exporta a mano
  archivos.forEach(f => correr(f));
  return ctx.IDIOMAS;
}

const entrada = JSON.parse(fs.readFileSync(0, "utf8"));
let salida;
if (pedido === "--elegir") salida = entrada.map(lista => cargar(null, lista).actual);
else {
  const idiomas = cargar(pedido, ["es-MX"]);
  if (idiomas.actual !== pedido) throw new Error(`"${pedido}" no esta en la LISTA de idiomas.js`);
  salida = modo === "--traducir" ? entrada.map(t => idiomas.tr(t)) : entrada.filter(t => !idiomas.cubre(t));
}
process.stdout.write(JSON.stringify(salida));
