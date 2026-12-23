import type {Plugin} from "vite";
import {defineConfig} from "vitest/config";
import react from "@vitejs/plugin-react";

/** Junta tudo num index.html só, para o montador abrir com dois cliques, sem servidor e sem internet. */
function umArquivoSo(): Plugin {
  return {
    name: "um-arquivo-so", enforce: "post",
    generateBundle(_, pacote) {
      const pagina = pacote["index.html"];
      if (pagina?.type !== "asset") return;
      let html = String(pagina.source);
      for (const [nome, parte] of Object.entries(pacote)) {
        const onde = nome.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        if (parte.type === "chunk") html = html.replace(new RegExp(`<script[^>]*src="[^"]*${onde}"[^>]*></script>`), "").replace("</body>", () => `<script type="module">${parte.code.replaceAll("</script", "<\\/script")}</script>\n</body>`);
        else if (nome.endsWith(".css")) html = html.replace(new RegExp(`<link[^>]*href="[^"]*${onde}"[^>]*>`), () => `<style>${parte.source}</style>`);
        else continue;
        delete pacote[nome];
      }
      pagina.source = html;
    },
  };
}
export default defineConfig({
  base: "./", plugins: [react(), umArquivoSo()],
  build: {assetsInlineLimit: 1e8, cssCodeSplit: false, chunkSizeWarningLimit: 4000, modulePreload: false},
  worker: {format: "iife"},          // o formato antigo é o único que o navegador aceita numa página aberta do disco
  server: {port: 5180, strictPort: true},
  test: {testTimeout: 40000},
});
