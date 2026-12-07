import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    // The backend port docker compose publishes; 127.0.0.1, not localhost, because
    // localhost may resolve to IPv6 ::1, where that port is not published.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    // A timezone west of UTC, so a date shown one day early fails here, not for a user.
    env: { TZ: "America/New_York" },
    setupFiles: ["./src/setupTests.ts"],
  },
});
