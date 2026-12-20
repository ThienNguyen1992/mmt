import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backendTarget = process.env.VITE_BACKEND_URL || "https://localhost:8443";

function makeProxy(ws = false) {
  return {
    target: backendTarget,
    changeOrigin: true,
    secure: false,
    ws,
    configure(proxy) {
      proxy.on("proxyRes", (proxyRes) => {
        const setCookie = proxyRes.headers["set-cookie"];
        if (Array.isArray(setCookie)) {
          // Allow Hyper-V VM accessing Vite over http://<HOST_VETH_IP>:5173 to store session cookie
          proxyRes.headers["set-cookie"] = setCookie.map((c) =>
            c.replace(/;\s*Secure/gi, "")
          );
        }
      });
    },
  };
}

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/admin": makeProxy(),
      "/auth": makeProxy(),
      "/children": makeProxy(),
      "/devices": makeProxy(),
      "/enroll": makeProxy(),
      "/policy": makeProxy(),
      "/reports": makeProxy(),
      "/requests": makeProxy(),
      "/rewards": makeProxy(),
      "/audit": makeProxy(),
      "/privacy": makeProxy(),
      "/commands": makeProxy(true),
      "/health": makeProxy(),
    },
  },
});
