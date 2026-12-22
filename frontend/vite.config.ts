/// <reference types="vitest/config" />
import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";

const backend = process.env.API_URL ?? "http://127.0.0.1:8000";

/** Absolute URLs in index.html (social cards need them); empty VITE_SITE_URL keeps them relative. */
function siteUrl(url: string): Plugin {
  return { name: "site-url", transformIndexHtml: (html) => html.replaceAll("__SITE_URL__", url.replace(/\/$/, "")) };
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), siteUrl(loadEnv(mode, process.cwd(), "VITE_").VITE_SITE_URL ?? "")],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: backend, ws: true, changeOrigin: false },
      "/webhooks": backend,
      "/tts": backend,
      "/robots.txt": backend,
      "/sitemap.xml": backend,
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    css: false,
  },
}));
