/**
 * Apply a rig command in the window when the engine is not the one answering.
 * Connected edits are still sent; the next rig/0.1 snapshot replaces this copy.
 */

import type { FixtureView, ProfileView, RigDocument } from "./preview";
import type { PlannerState } from "./state";

export function applyLocal(state: PlannerState, raw: string): PlannerState | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(parsed) || typeof parsed.command !== "string" || !parsed.command.startsWith("rig_")) {
    return null;
  }
  if (parsed.command === "rig_export" || parsed.command === "rig_import" || parsed.command === "rig_load_profile") {
    return null;
  }
  if (state.rig === null) {
    return state;
  }
  const rig = edit(state.rig, parsed);
  if (rig === null) {
    return state;
  }
  return { rig, frames: state.frames };
}

function edit(rig: RigDocument, message: Record<string, unknown>): RigDocument | null {
  switch (message.command) {
    case "rig_update":
      return mapFixture(rig, message, (fixture) => updateFixture(fixture, message));
    case "rig_role":
      return mapFixture(rig, message, (fixture) => userRole(fixture, message.role));
    case "rig_remove":
      return removeFixture(rig, message);
    case "rig_add":
      return addFixture(rig, message);
    case "rig_venue":
      return updateVenue(rig, message);
    default:
      return null;
  }
}

function mapFixture(
  rig: RigDocument,
  message: Record<string, unknown>,
  change: (fixture: FixtureView) => FixtureView | null,
): RigDocument | null {
  const id = message.id;
  if (typeof id !== "number") {
    return null;
  }
  let found = false;
  const fixtures = rig.fixtures.map((fixture) => {
    if (fixture.id !== id) {
      return fixture;
    }
    found = true;
    return change(fixture) ?? fixture;
  });
  return found ? { ...rig, fixtures } : null;
}

function updateFixture(fixture: FixtureView, message: Record<string, unknown>): FixtureView {
  const placement = { ...fixture.placement };
  for (const key of ["x", "y", "z", "rx", "ry", "rz"] as const) {
    if (key in message && typeof message[key] === "number") {
      placement[key] = message[key];
    }
  }
  if (typeof message.hanging === "boolean") {
    placement.hanging = message.hanging;
  }
  let aim = fixture.aim;
  if ("aim" in message) {
    aim = parseAim(message.aim);
  }
  return {
    ...fixture,
    placement,
    aim,
    universe: typeof message.universe === "number" ? message.universe : fixture.universe,
    address: typeof message.address === "number" ? message.address : fixture.address,
    label: typeof message.label === "string" ? message.label : fixture.label,
  };
}

function userRole(fixture: FixtureView, role: unknown): FixtureView | null {
  if (typeof role !== "string" || role === "") {
    return null;
  }
  return {
    ...fixture,
    role,
    role_source: "user",
    role_code: "user",
    role_params: { role },
    role_reason: `Set by the user to ${role}.`,
  };
}

function removeFixture(rig: RigDocument, message: Record<string, unknown>): RigDocument | null {
  if (typeof message.id !== "number") {
    return null;
  }
  return { ...rig, fixtures: rig.fixtures.filter((fixture) => fixture.id !== message.id) };
}

function addFixture(rig: RigDocument, message: Record<string, unknown>): RigDocument | null {
  const key = message.profile_key;
  if (typeof key !== "string") {
    return null;
  }
  const libraryProfile = rig.library.find((item) => item.key === key);
  if (libraryProfile === undefined) {
    return null;
  }
  const id = rig.fixtures.reduce((max, fixture) => Math.max(max, fixture.id), 0) + 1;
  const universe = typeof message.universe === "number" ? message.universe : 1;
  const address =
    typeof message.address === "number" ? message.address : nextAddress(rig, libraryProfile, universe);
  const hanging = typeof message.hanging === "boolean" ? message.hanging : true;
  const fixture: FixtureView = {
    id,
    uuid: "",
    profile_key: key,
    mode: libraryProfile.mode,
    universe,
    address,
    role: "front",
    role_source: "auto",
    role_code: "",
    role_params: {},
    role_reason: "Placed in this window. The engine recalculates the role when it is connected.",
    placement: {
      x: numberOr(message.x, 0),
      y: numberOr(message.y, 1),
      z: numberOr(message.z, 3.2),
      rx: numberOr(message.rx, 0),
      ry: numberOr(message.ry, 0),
      rz: numberOr(message.rz, 0),
      hanging,
    },
    aim: "aim" in message ? parseAim(message.aim) : null,
    label: typeof message.label === "string" && message.label !== "" ? message.label : libraryProfile.name,
  };
  return { ...rig, fixtures: [...rig.fixtures, fixture] };
}

function updateVenue(rig: RigDocument, message: Record<string, unknown>): RigDocument {
  const venue = { ...rig.venue };
  if (typeof message.width === "number") {
    venue.width = message.width;
  }
  if (typeof message.depth === "number") {
    venue.depth = message.depth;
  }
  if (typeof message.height === "number") {
    venue.height = message.height;
  }
  if (typeof message.audience_depth === "number") {
    venue.audience_depth = message.audience_depth;
  }
  return { ...rig, venue };
}

function nextAddress(rig: RigDocument, profile: ProfileView, universe: number): number {
  const count = channelCount(profile);
  const spans = rig.fixtures
    .filter((fixture) => fixture.universe === universe)
    .map((fixture) => {
      const width = channelCount(rig.library.find((item) => item.key === fixture.profile_key) ?? profile);
      return [fixture.address, fixture.address + Math.max(1, width) - 1] as const;
    });
  let candidate = 1;
  while (candidate + count - 1 <= 512) {
    const end = candidate + count - 1;
    if (spans.every(([start, stop]) => end < start || candidate > stop)) {
      return candidate;
    }
    const blockers = spans.filter(([, stop]) => stop >= candidate).map(([, stop]) => stop);
    candidate = (blockers.length === 0 ? candidate : Math.max(...blockers)) + 1;
  }
  return 1;
}

function channelCount(profile: ProfileView): number {
  if (profile.channels.length === 0) {
    return 1;
  }
  return Math.max(...profile.channels.map((channel) => channel.offset)) + 1;
}

function parseAim(value: unknown): [number, number, number] | null {
  if (!Array.isArray(value) || value.length !== 3) {
    return null;
  }
  if (!value.every((item) => typeof item === "number")) {
    return null;
  }
  return [value[0], value[1], value[2]];
}

function numberOr(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
