import { fileURLToPath, URL } from "node:url";
import fs from "node:fs";

import vue from "@vitejs/plugin-vue";
import AutoImport from "unplugin-auto-import/vite";
import Components from "unplugin-vue-components/vite";
import { ElementPlusResolver } from "unplugin-vue-components/resolvers";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const useHttps = env.VITE_DEV_HTTPS === "true";
  const httpsConfig = useHttps
    ? {
        key: fs.readFileSync(env.VITE_DEV_SSL_KEY || "certs/localhost.key"),
        cert: fs.readFileSync(env.VITE_DEV_SSL_CERT || "certs/localhost.crt"),
      }
    : undefined;

  return {
    plugins: [
      vue(),
      AutoImport({
        resolvers: [ElementPlusResolver()],
        dts: "src/auto-imports.d.ts",
      }),
      Components({
        resolvers: [ElementPlusResolver()],
        dts: "src/components.d.ts",
      }),
    ],
    // 业务方为麒麟系统 Firefox 78 ESR，语法需转译到该版本
    esbuild: {
      target: "firefox78",
    },
    optimizeDeps: {
      esbuildOptions: {
        target: "firefox78",
      },
    },
    build: {
      target: "firefox78",
    },
    resolve: {
      alias: {
        "@": fileURLToPath(new URL("./src", import.meta.url)),
      },
    },
    server: {
      port: 8001,
      https: httpsConfig,
      proxy: {
        "/api": {
          target: env.VITE_DEV_API_PROXY_TARGET || "http://localhost:8000",
          changeOrigin: true,
        },
      },
    },
  };
});
