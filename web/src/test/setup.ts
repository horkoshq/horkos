// The web tests' setup, run before every test file: see setupFiles in vitest.config.ts.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Testing Library only cleans up on its own when test globals are on, and they are off here.
afterEach(() => {
  cleanup();
});
