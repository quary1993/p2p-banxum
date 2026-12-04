import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";
import { fileURLToPath } from "node:url";

import { scopeAdminStyles } from "./src/adminConsole/adminCssScope";

const emptyFixturesPath = fileURLToPath(new URL("./src/investorPortal/fixtures.empty.ts", import.meta.url));
const emptyAdminFixturesPath = fileURLToPath(new URL("./src/adminConsole/adminFixtures.empty.ts", import.meta.url));
const emptySiteFixturesPath = fileURLToPath(new URL("./src/site/siteFixtures.empty.ts", import.meta.url));

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");

  if (mode === "production" && env.VITE_PREVIEW === "true") {
    throw new Error("VITE_PREVIEW=true is not allowed for production builds.");
  }

  return {
    plugins: [react()],
    resolve: {
      alias: mode === "production"
        ? [
          {
            find: /^\.\/(?:investorPortal\/)?fixtures$/,
            replacement: emptyFixturesPath
          },
          {
            find: /^\.\/adminFixtures$/,
            replacement: emptyAdminFixturesPath
          },
          {
            // The public site's preview data (design sample projects) stays out of production.
            find: /^\.\/siteFixtures$/,
            replacement: emptySiteFixturesPath
          }
        ]
        : []
    },
    css: {
      // Audit S4-9: every rule of src/styles.css (the admin stylesheet) goes below :where(html.bxa).
      postcss: { plugins: [scopeAdminStyles()] }
    },
    build: {
      rollupOptions: {
        output: {
          // QA 2026-12-04: the worker of the PDF reader (pdfjs-dist) is an ES module with the
          // extension .mjs. nginx has no MIME type for .mjs: it sends application/octet-stream,
          // and a browser refuses a module script of that type, so no document could be shown.
          // The build gives the file the extension .js, which every web server sends as JavaScript.
          assetFileNames: (asset) =>
            [...(asset.names ?? []), asset.name ?? ""].some((name) => name.endsWith(".mjs"))
              ? "assets/[name]-[hash].js"
              : "assets/[name]-[hash][extname]"
        }
      }
    },
    server: {
      port: 5173,
      proxy: {
        "/api": "http://localhost:8000"
      }
    },
    test: {
      environment: "jsdom",
      setupFiles: "./src/test/setup.ts"
    }
  };
});
