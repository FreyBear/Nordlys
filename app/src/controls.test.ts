import { describe, expect, it } from "vitest";
import { controlCommand, holdCommand } from "./controls";

describe("DJ commands", () => {
  it("encodes a momentary hold and a fader", () => {
    expect(JSON.parse(holdCommand("punch", true))).toEqual({
      command: "control",
      name: "punch",
      active: true,
      hold_ms: 800,
    });
    expect(JSON.parse(holdCommand("black", false))).toMatchObject({ name: "black", active: false, hold_ms: 0 });
    expect(JSON.parse(controlCommand("master", { value: 0.25 }))).toEqual({
      command: "control",
      name: "master",
      value: 0.25,
    });
    expect(JSON.parse(controlCommand("strobe_limit", { value: 3 }))).toMatchObject({
      name: "strobe_limit",
      value: 3,
    });
  });
});
