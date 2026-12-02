import { render, screen } from "@testing-library/svelte";
import { describe, expect, it } from "vitest";
import App from "./App.svelte";

describe("App", () => {
  it("shows the phase 0 placeholder", () => {
    render(App);
    expect(screen.getByRole("heading", { name: "Nordlys" }).textContent).toBe("Nordlys");
    expect(screen.getByText("Phase 0 shell. The engine is not connected.")).toBeTruthy();
  });
});
