/** DJ commands shared by the operator UI. The engine treats these as momentary or levels. */

export interface ControlView {
  master: number;
  energy: number;
  black: boolean;
  punch: boolean;
  blitz: boolean;
  hold: boolean;
  houseLight: boolean;
  buildup: boolean;
  smoke: boolean;
  colorPreset: string;
  strobeHz: number;
  tapBpm: number | null;
}

export function initialControls(): ControlView {
  return {
    master: 1,
    energy: 0.5,
    black: false,
    punch: false,
    blitz: false,
    hold: false,
    houseLight: false,
    buildup: false,
    smoke: false,
    colorPreset: "",
    strobeHz: 10,
    tapBpm: null,
  };
}

export function controlCommand(
  name: string,
  fields: { active?: boolean; value?: number; preset?: string; holdMs?: number } = {},
): string {
  const body: Record<string, unknown> = { command: "control", name };
  if (fields.active !== undefined) {
    body.active = fields.active;
  }
  if (fields.value !== undefined) {
    body.value = fields.value;
  }
  if (fields.preset !== undefined) {
    body.preset = fields.preset;
  }
  if (fields.holdMs !== undefined) {
    body.hold_ms = fields.holdMs;
  }
  return JSON.stringify(body);
}

export function holdCommand(name: string, active: boolean): string {
  return controlCommand(name, { active, holdMs: active ? 800 : 0 });
}

export function controlsFrom(data: Record<string, unknown>): ControlView {
  const current = initialControls();
  return {
    master: unit(data.master, current.master),
    energy: unit(data.energy, current.energy),
    black: data.black === true,
    punch: data.punch === true,
    blitz: data.blitz === true,
    hold: data.hold === true,
    houseLight: data.house_light === true,
    buildup: data.buildup === true,
    smoke: data.smoke === true,
    colorPreset: typeof data.color_preset === "string" ? data.color_preset : "",
    strobeHz: typeof data.strobe_hz === "number" ? data.strobe_hz : 10,
    tapBpm: typeof data.tap_bpm === "number" ? data.tap_bpm : null,
  };
}

function unit(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}
