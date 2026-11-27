import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Static build for GitHub Pages: relative base, output into the repo's docs/ folder.
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "../docs",
    emptyOutDir: true,
    chunkSizeWarningLimit: 2000, // MapLibre + deck.gl chunk is lazy-loaded by the map view only
  },
});
