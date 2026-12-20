import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === "build" ? "/static/spa/" : "/",
  build: {
    outDir: "../static/spa",
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/media": "http://127.0.0.1:8000",
      "/admin": "http://127.0.0.1:8000",
      "/kalender/prenumerera": "http://127.0.0.1:8000",
      "/icalendar.php": "http://127.0.0.1:8000",
      "/matrikel/export": "http://127.0.0.1:8000",
      "/static/images": "http://127.0.0.1:8000",
    },
  },
}));
