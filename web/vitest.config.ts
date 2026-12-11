import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config.ts";

// https://vitest.dev/config/
export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      coverage: {
        provider: "v8",
        include: ["src/**/*.{ts,tsx}"],
        exclude: ["src/**/*.test.{ts,tsx}", "src/test/**", "src/main.tsx"],
        thresholds: {
          lines: 90,
          statements: 90,
          functions: 90,
          branches: 90,
        },
      },
    },
  }),
);
