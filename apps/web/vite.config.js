import { defineConfig } from "vite";
const proxy = {
  "/api/v1": {
    target: "http://127.0.0.1:" + (process.env.POLIS_PORT || "8113"),
    changeOrigin: true,
  },
};
export default defineConfig({
  server: { host: "127.0.0.1", proxy },
  preview: { host: "127.0.0.1", proxy },
});
