/** Same timings as the DMX keeper (ADR-029). The shell shows this; it does not send DMX. */

export const ALIVE_MS = 100;
export const HOLD_MS = 2500;
export const FADE_MS = 4000;

export type FailsafePhase = "live" | "hold" | "fade" | "work";

export function failsafePhase(silenceMs: number): FailsafePhase {
  if (!Number.isFinite(silenceMs) || silenceMs < ALIVE_MS) {
    return "live";
  }
  if (silenceMs < HOLD_MS) {
    return "hold";
  }
  if (silenceMs < HOLD_MS + FADE_MS) {
    return "fade";
  }
  return "work";
}
