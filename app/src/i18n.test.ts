import { describe, expect, it } from "vitest";
import { get } from "svelte/store";
import { _ } from "svelte-i18n";
import en from "./i18n/en.json";
import nb from "./i18n/nb.json";
import { setLocale } from "./i18n";

function keys(value: unknown, prefix = ""): string[] {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return [prefix];
  }
  return Object.entries(value).flatMap(([key, child]) => keys(child, prefix === "" ? key : `${prefix}.${key}`));
}

describe("translations", () => {
  it("gives Norwegian every English key", () => {
    expect(keys(nb).sort()).toEqual(keys(en).sort());
  });

  it("switches the visible language", () => {
    setLocale("nb");
    expect(get(_)("nav.settings")).toBe("Innstillinger");
    expect(get(_)("show.play")).toBe("Spill");
    setLocale("en");
    expect(get(_)("nav.settings")).toBe("Settings");
    expect(get(_)("show.play")).toBe("Play");
  });
});
