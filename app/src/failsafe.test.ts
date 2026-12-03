import { describe, expect, it } from "vitest";
import { failsafePhase } from "./failsafe";

describe("failsafe phase", () => {
  it("holds, then fades, then sits on the work light", () => {
    expect(failsafePhase(0)).toBe("live");
    expect(failsafePhase(99)).toBe("live");
    expect(failsafePhase(100)).toBe("hold");
    expect(failsafePhase(2499)).toBe("hold");
    expect(failsafePhase(2500)).toBe("fade");
    expect(failsafePhase(6499)).toBe("fade");
    expect(failsafePhase(6500)).toBe("work");
  });
});
