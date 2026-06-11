import { defineConfig } from "vite";
import { resolve } from "path";

export default defineConfig({
  root: ".", // project root is frontend/
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      input: resolve(__dirname, "src/main.ts"),
      output: {
        entryFileNames: "app.js",
        format: "iife", // Immediately Invoked Function Expression — attaches to window
      },
    },
  },
  esbuild: {
    // Keep top-level functions as globals for backward compat with inline onclick
    platform: "browser",
  },
});
