import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.tsx"],
    // Node 25 and newer ship their own empty localStorage and sessionStorage globals, and
    // vitest's jsdom environment leaves a global that already exists alone, so the tests
    // would find no storage. The workers start without Node's; Node 22 (CI) takes the flag
    // as a no-op.
    execArgv: ["--no-experimental-webstorage"],
  },
});
