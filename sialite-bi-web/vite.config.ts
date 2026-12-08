import babel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import path from "path";
import { defineConfig } from "vite";
import svgr from "vite-plugin-svgr";

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    svgr(),
    tailwindcss(),
    babel({ presets: [reactCompilerPreset()] }),
  ],
  resolve: {
    dedupe: [
      "react",
      "react-dom",
      "react/jsx-runtime",
      "react/jsx-dev-runtime",
      "react/compiler-runtime",
      "react-router",
    ],
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
      react: path.resolve(import.meta.dirname, "./node_modules/react"),
      "react-dom": path.resolve(import.meta.dirname, "./node_modules/react-dom"),
    },
  },
  cacheDir: "C:/datn/datn-retail-management-system/node_modules/.vite-smartbi-cache",
  optimizeDeps: {
    include: [
      "react",
      "react-dom",
      "react-router",
      "apexcharts",
      "react-apexcharts",
      "lucide-react",
    ],
  },
  server: {
    host: true,
    port: 5173,
    watch: {
      ignored: ["**/backend/**", "**/*.db", "**/*.db-wal", "**/*.db-shm"],
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8001",
        changeOrigin: false,
      },
    },
  },
});
