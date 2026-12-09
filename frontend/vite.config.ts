import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

const aqui = (caminho: string) => fileURLToPath(new URL(caminho, import.meta.url));

// O build vai direto para astra/web: o servidor em Python serve esses arquivos e
// ninguém precisa de Node.js para usar a ASTRA (só para mexer na interface).
export default defineConfig({
  plugins: [react()],
  base: "/web/",
  build: {
    outDir: aqui("../astra/web"),
    emptyOutDir: true,
    rollupOptions: {
      input: { index: aqui("index.html"), tv: aqui("tv.html") },
    },
  },
  server: {
    // npm run dev: a interface recarrega sozinha; a API continua no Python (porta 8800)
    proxy: { "/api": "http://127.0.0.1:8800", "/sw.js": "http://127.0.0.1:8800" },
  },
});
