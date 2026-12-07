/**
 * Decode a preview/0.1 DMX frame into beams.
 *
 * The formulas match nordlys_engine.fixtures.preview_state and rig.beam_direction.
 * Pan 0.5 and tilt 0.5 keep the fixture's rest direction. A hung fixture rests
 * pointing down. Tilt lifts the beam. This is the simulator convention.
 */

export interface ChannelSpan {
  dmx_from: number;
  dmx_to: number;
  effect: string;
  hz_from: number | null;
  hz_to: number | null;
}

export interface WheelSlot {
  dmx: number;
  rgb: number[] | null;
}

export interface ChannelView {
  offset: number;
  kind: string;
  spans: ChannelSpan[];
  wheel: WheelSlot[];
}

export interface ProfileView {
  key: string;
  name: string;
  manufacturer: string;
  fixture_class: string;
  mode: string;
  source: string;
  channels: ChannelView[];
  channel_count?: number;
}

export interface PlacementView {
  x: number;
  y: number;
  z: number;
  rx: number;
  ry: number;
  rz: number;
  hanging: boolean;
}

export interface FixtureView {
  id: number;
  uuid: string;
  profile_key: string;
  mode: string;
  universe: number;
  address: number;
  role: string;
  role_source: string;
  role_code: string;
  role_params: Record<string, number | string>;
  role_reason: string;
  placement: PlacementView;
  aim: [number, number, number] | null;
  label: string;
}

export interface VenueView {
  name: string;
  width: number;
  depth: number;
  height: number;
  audience_depth: number;
}

export interface WarningView {
  code: string;
  severity: string;
  action: string;
  params: Record<string, number | string>;
  fixture_ids: number[];
  message: string;
}

export interface RigDocument {
  name: string;
  venue: VenueView;
  fixtures: FixtureView[];
  library: ProfileView[];
  warnings: WarningView[];
}

export interface BeamView {
  fixtureId: number;
  intensity: number;
  color: [number, number, number];
  pan: number | null;
  tilt: number | null;
  strobeHz: number;
  origin: [number, number, number];
  direction: [number, number, number];
}

type Vec = [number, number, number];

export function beamsFromRig(
  rig: RigDocument,
  frames: Readonly<Record<number, readonly number[]>>,
): BeamView[] {
  const profiles = new Map(rig.library.map((profile) => [profile.key, profile]));
  return rig.fixtures.map((fixture) => {
    const profile = profiles.get(fixture.profile_key);
    const frame = frames[fixture.universe] ?? [];
    return beamFromFrame(fixture, profile, frame);
  });
}

/**
 * Maximum active smoke output (0..1) across any smoke fixture in the current DMX frames.
 */
export function smokeLevel(
  rig: RigDocument,
  frames: Readonly<Record<number, readonly number[]>>,
): number {
  const profiles = new Map(rig.library.map((profile) => [profile.key, profile]));
  let maxSmoke = 0;
  for (const fixture of rig.fixtures) {
    const profile = profiles.get(fixture.profile_key);
    const frame = frames[fixture.universe];
    if (profile === undefined || frame === undefined || frame.length === 0) {
      continue;
    }
    for (const channel of profile.channels) {
      if (channel.kind !== "smoke") {
        continue;
      }
      const index = fixture.address - 1 + channel.offset;
      const raw = index >= 0 && index < frame.length ? frame[index] : 0;
      maxSmoke = Math.max(maxSmoke, raw / 255);
    }
  }
  return maxSmoke;
}

/**
 * Intersect a beam ray in MVR metres (Z up, floor at Z = 0) with the dance floor.
 * Returns null if the beam does not point downward toward the floor.
 */
export function floorHit(
  origin: readonly [number, number, number],
  direction: readonly [number, number, number],
  maxDistance = 18,
): { point: [number, number, number]; distance: number } | null {
  const [ox, oy, oz] = origin;
  const [dx, dy, dz] = direction;
  if (oz <= 0.05 || dz >= -0.05) {
    return null;
  }
  const distance = -oz / dz;
  if (!Number.isFinite(distance) || distance <= 0 || distance > maxDistance) {
    return null;
  }
  return {
    point: [ox + dx * distance, oy + dy * distance, 0],
    distance,
  };
}

/**
 * Beams for the picture. A universe with no preview frame yet uses a steady
 * idle look, so the room is visible before the engine connects. Strobing is
 * never part of that idle look. Once a frame arrives, the bytes win.
 */
export function presentationBeams(
  rig: RigDocument,
  frames: Readonly<Record<number, readonly number[]>>,
): BeamView[] {
  const profiles = new Map(rig.library.map((profile) => [profile.key, profile]));
  return rig.fixtures.map((fixture) => {
    const profile = profiles.get(fixture.profile_key);
    const frame = frames[fixture.universe];
    if (frame !== undefined && frame.length > 0) {
      return beamFromFrame(fixture, profile, frame);
    }
    return idleBeam(fixture, profile);
  });
}

export function idleBeam(fixture: FixtureView, profile: ProfileView | undefined): BeamView {
  const kind = profile?.fixture_class ?? "";
  let intensity = 0.55;
  let color: Vec = [1, 0.72, 0.45];
  let pan = 0.5;
  let tilt = 0.5;
  if (kind === "wash") {
    intensity = 0.72;
    color = fixture.placement.x < 0 ? [1, 0.48, 0.16] : [0.3, 0.55, 1];
  } else if (kind === "moving_head") {
    intensity = 0.8;
    color = [1, 1, 1];
    tilt = 0.36;
    pan = fixture.placement.x < 0 ? 0.42 : 0.58;
  } else if (kind === "strobe") {
    intensity = 0.85;
    color = [0.95, 0.97, 1];
  } else if (kind === "dimmer") {
    intensity = 0.22;
    color = [1, 0.78, 0.42];
  } else if (kind === "smoke") {
    intensity = 0;
  } else if (kind === "par") {
    intensity = 0.62;
    color = fixture.placement.x < 0 ? [1, 0.28, 0.42] : [0.25, 0.82, 1];
  }
  return {
    fixtureId: fixture.id,
    intensity,
    color,
    pan,
    tilt,
    strobeHz: 0,
    origin: [fixture.placement.x, fixture.placement.y, fixture.placement.z],
    direction: beamDirection(fixture.placement, pan, tilt),
  };
}

export function beamFromFrame(
  fixture: FixtureView,
  profile: ProfileView | undefined,
  frame: readonly number[],
): BeamView {
  const at = (kind: string): number | null => {
    const channel = profile?.channels.find((item) => item.kind === kind);
    if (channel === undefined) {
      return null;
    }
    const index = fixture.address - 1 + channel.offset;
    const value = frame[index];
    return typeof value === "number" ? value : null;
  };
  const dimmer = at("intensity");
  const red = at("red");
  const green = at("green");
  const blue = at("blue");
  const wheel = profile?.channels.find((item) => item.kind === "color_wheel");
  const panByte = at("pan");
  const tiltByte = at("tilt");
  const strobe = profile?.channels.find((item) => item.kind === "strobe");

  let intensity = dimmer === null ? 0 : dimmer / 255;
  let color: Vec = [1, 1, 1];
  if (red !== null || green !== null || blue !== null) {
    color = [red === null ? 0 : red / 255, green === null ? 0 : green / 255, blue === null ? 0 : blue / 255];
    if (dimmer === null) {
      intensity = Math.max(...color);
    }
  } else if (wheel !== undefined) {
    color = wheelColor(at("color_wheel"), wheel.wheel);
  }

  const pan = panByte === null ? null : panByte / 255;
  const tilt = tiltByte === null ? null : tiltByte / 255;
  let strobeHz = 0;
  if (strobe !== undefined) {
    const value = at("strobe");
    if (value !== null) {
      strobeHz = commandedStrobeHz(value, strobe.spans) ?? 0;
    }
  }
  return {
    fixtureId: fixture.id,
    intensity,
    color,
    pan,
    tilt,
    strobeHz,
    origin: [fixture.placement.x, fixture.placement.y, fixture.placement.z],
    direction: beamDirection(fixture.placement, pan, tilt),
  };
}

export function commandedStrobeHz(value: number, spans: readonly ChannelSpan[]): number | null {
  for (const span of spans) {
    if (span.effect !== "strobe" || span.hz_from === null || span.hz_to === null) {
      continue;
    }
    if (span.dmx_from <= value && value <= span.dmx_to) {
      if (span.dmx_to === span.dmx_from) {
        return Math.max(span.hz_from, span.hz_to);
      }
      const fraction = (value - span.dmx_from) / (span.dmx_to - span.dmx_from);
      return span.hz_from + fraction * (span.hz_to - span.hz_from);
    }
  }
  return null;
}

export function beamDirection(placement: PlacementView, pan: number | null, tilt: number | null): Vec {
  const local: Vec = placement.hanging ? [0, 0, -1] : [0, -1, 0];
  let direction = apply(rotationMatrix(placement.rx, placement.ry, placement.rz), local);
  direction = rotateZ(direction, ((pan ?? 0.5) - 0.5) * Math.PI * 2);
  direction = tiltAround(direction, ((tilt ?? 0.5) - 0.5) * Math.PI);
  return unit(direction);
}

/** MVR +X right, +Y upstage, +Z up. Three.js is Y-up, and the camera sits in the audience. */
export function mvrToThree(x: number, y: number, z: number): Vec {
  return [x, z, -y];
}

function rotationMatrix(rxDeg: number, ryDeg: number, rzDeg: number): number[][] {
  const rx = (rxDeg * Math.PI) / 180;
  const ry = (ryDeg * Math.PI) / 180;
  const rz = (rzDeg * Math.PI) / 180;
  const cx = Math.cos(rx);
  const sx = Math.sin(rx);
  const cy = Math.cos(ry);
  const sy = Math.sin(ry);
  const cz = Math.cos(rz);
  const sz = Math.sin(rz);
  return [
    [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
    [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
    [-sy, cy * sx, cy * cx],
  ];
}

function apply(matrix: number[][], vector: Vec): Vec {
  return [
    matrix[0][0] * vector[0] + matrix[0][1] * vector[1] + matrix[0][2] * vector[2],
    matrix[1][0] * vector[0] + matrix[1][1] * vector[1] + matrix[1][2] * vector[2],
    matrix[2][0] * vector[0] + matrix[2][1] * vector[1] + matrix[2][2] * vector[2],
  ];
}

function rotateZ(vector: Vec, radians: number): Vec {
  const c = Math.cos(radians);
  const s = Math.sin(radians);
  return [c * vector[0] - s * vector[1], s * vector[0] + c * vector[1], vector[2]];
}

function tiltAround(vector: Vec, radians: number): Vec {
  const up: Vec = [0, 0, 1];
  let right = cross(up, vector);
  if (length(right) < 1e-8) {
    right = [1, 0, 0];
  } else {
    right = unit(right);
  }
  const c = Math.cos(radians);
  const s = Math.sin(radians);
  const termC = scale(vector, c);
  const termS = scale(cross(right, vector), s);
  const termD = scale(right, dot(right, vector) * (1 - c));
  return [termC[0] + termS[0] + termD[0], termC[1] + termS[1] + termD[1], termC[2] + termS[2] + termD[2]];
}

function wheelColor(value: number | null, slots: readonly WheelSlot[]): Vec {
  if (value === null || slots.length === 0) {
    return [1, 1, 1];
  }
  const slot = slots.reduce((best, item) => (Math.abs(item.dmx - value) < Math.abs(best.dmx - value) ? item : best));
  if (slot.rgb === null || slot.rgb.length !== 3) {
    return [1, 1, 1];
  }
  return [slot.rgb[0], slot.rgb[1], slot.rgb[2]];
}

function cross(a: Vec, b: Vec): Vec {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}

function dot(a: Vec, b: Vec): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function scale(vector: Vec, factor: number): Vec {
  return [vector[0] * factor, vector[1] * factor, vector[2] * factor];
}

function length(vector: Vec): number {
  return Math.sqrt(dot(vector, vector));
}

function unit(vector: Vec): Vec {
  const amount = length(vector);
  if (amount < 1e-8) {
    return [0, 0, -1];
  }
  return scale(vector, 1 / amount);
}
