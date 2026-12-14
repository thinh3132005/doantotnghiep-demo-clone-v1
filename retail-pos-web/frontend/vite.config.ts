import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  const { POS_API_PORT = "8010" } = loadEnv(mode, ".", "POS_API_");
  if (!/^\d{1,5}$/.test(POS_API_PORT) || +POS_API_PORT < 1 || +POS_API_PORT > 65535)
    throw new Error("Invalid POS_API_PORT");
  return {
    plugins: [react(), tailwindcss()],
    server: {
      host: "0.0.0.0",
      port: 5174,
      proxy: {
        "/api": {
          target: "http://127.0.0.1:" + POS_API_PORT,
          changeOrigin: true,
        },
      },
    },
  };
});
