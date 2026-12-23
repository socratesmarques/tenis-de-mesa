/* Refaz tudo o que se usa sem o Node:   npm run pronto
   - montador-de-raquete.html: o montador inteiro num arquivo, para abrir com dois cliques;
   - ../jogo/static/jogo/raquete.js e raquete-busca.js: o montador dentro do site do AI Table Tennis. */
import {copyFileSync} from "node:fs";
import {resolve} from "node:path";
import react from "@vitejs/plugin-react";
import {build} from "vite";

const aqui = p => resolve(import.meta.dirname, p);
/** O estilo para dentro do site: lá o montador fica numa "sombra" da página, sem <html> nem <body> próprios. */
const estiloDoSite = {
  name: "estilo-do-site", enforce: "pre",
  transform(css, id) {
    if (id.includes("estilo.css")) return css.replace(":root{", ":host{").replace("\nbody{", "\n.app{");
  },
};
await build({configFile: aqui("vite.config.ts"), root: aqui("."), logLevel: "warn"});
copyFileSync(aqui("dist/index.html"), aqui("montador-de-raquete.html"));
const noSite = (entrada, saida, formato) => build({
  configFile: false, root: aqui("."), logLevel: "warn", plugins: [react(), estiloDoSite], define: {"process.env.NODE_ENV": '"production"'},
  resolve: {alias: [{find: /^\.\/abrir\.ts$/, replacement: aqui("src/busca/abrir-no-site.ts")}]},
  build: {outDir: aqui("../jogo/static/jogo"), emptyOutDir: false, copyPublicDir: false, chunkSizeWarningLimit: 4000, modulePreload: false, rolldownOptions: {input: aqui(entrada), output: {format: formato, name: "raquete", entryFileNames: saida}}},
});
await noSite("src/site.tsx", "raquete.js", "es");
await noSite("src/busca/trabalhador.ts", "raquete-busca.js", "iife");
console.log("Pronto: montador-de-raquete.html, raquete.js e raquete-busca.js");
