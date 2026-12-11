import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "./App.tsx";

describe("App", () => {
  it("shows the Horkos heading", () => {
    render(<App />);

    expect(screen.getByRole("heading", { level: 1, name: "Horkos" })).toBeVisible();
  });
});
