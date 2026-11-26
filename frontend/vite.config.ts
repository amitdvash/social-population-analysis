import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    // A timezone west of UTC, so a date shown one day early fails here, not for a user.
    env: { TZ: "America/New_York" },
    setupFiles: ["./src/setupTests.ts"],
  },
});
