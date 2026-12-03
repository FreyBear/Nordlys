/** Turn engine rig/0.1 and preview/0.1 messages into planner state. */

import type { FixtureView, PlacementView, ProfileView, RigDocument, VenueView, WarningView } from "./preview";

export interface PlannerState {
  rig: RigDocument | null;
  frames: Record<number, number[]>;
}

export interface MvrExport {
  filename: string;
  mvr_base64: string;
}

export interface PlannerStep {
  state: PlannerState;
  exportFile: MvrExport | null;
}

export function initialPlannerState(): PlannerState {
  return { rig: null, frames: {} };
}

export function reducePlanner(state: PlannerState, raw: string): PlannerStep {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { state, exportFile: null };
  }
  if (!isRecord(parsed)) {
    return { state, exportFile: null };
  }
  if (parsed.schema === "preview/0.1" && typeof parsed.universe === "number" && Array.isArray(parsed.data)) {
    const data = parsed.data.filter((item): item is number => typeof item === "number");
    return {
      state: { rig: state.rig, frames: { ...state.frames, [parsed.universe]: data } },
      exportFile: null,
    };
  }
  if (parsed.schema === "rig/0.1" && parsed.type === "snapshot" && isRecord(parsed.data)) {
    const rig = parseRig(parsed.data);
    return { state: { rig: rig ?? state.rig, frames: state.frames }, exportFile: null };
  }
  if (parsed.schema === "rig/0.1" && parsed.type === "export" && isRecord(parsed.data)) {
    const filename = typeof parsed.data.filename === "string" ? parsed.data.filename : "rig.mvr";
    const encoded = parsed.data.mvr_base64;
    if (typeof encoded !== "string" || encoded === "") {
      return { state, exportFile: null };
    }
    return { state, exportFile: { filename, mvr_base64: encoded } };
  }
  return { state, exportFile: null };
}

export function rigAdd(profileKey: string): string {
  return JSON.stringify({
    command: "rig_add",
    profile_key: profileKey,
    x: 0,
    y: 1,
    z: 3.2,
    hanging: true,
  });
}

export function rigUpdate(id: number, fields: Record<string, unknown>): string {
  return JSON.stringify({ command: "rig_update", id, ...fields });
}

export function rigRole(id: number, role: string): string {
  return JSON.stringify({ command: "rig_role", id, role });
}

export function rigRoleAuto(id: number): string {
  return JSON.stringify({ command: "rig_role_auto", id });
}

export function rigRemove(id: number): string {
  return JSON.stringify({ command: "rig_remove", id });
}

export function rigVenue(fields: Record<string, unknown>): string {
  return JSON.stringify({ command: "rig_venue", ...fields });
}

export function rigImport(mvrBase64: string): string {
  return JSON.stringify({ command: "rig_import", mvr_base64: mvrBase64 });
}

export function rigExport(): string {
  return JSON.stringify({ command: "rig_export" });
}

export function rigLoadProfile(filename: string, bytesBase64: string): string {
  return JSON.stringify({ command: "rig_load_profile", filename, bytes_base64: bytesBase64 });
}

export function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunk = 0x8000;
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk));
  }
  return btoa(binary);
}

function parseRig(data: Record<string, unknown>): RigDocument | null {
  if (!isRecord(data.venue) || !Array.isArray(data.fixtures) || !Array.isArray(data.library)) {
    return null;
  }
  const venue = parseVenue(data.venue);
  if (venue === null) {
    return null;
  }
  const fixtures = data.fixtures.flatMap((item) => {
    const fixture = parseFixture(item);
    return fixture === null ? [] : [fixture];
  });
  const library = data.library.flatMap((item) => {
    const profile = parseProfile(item);
    return profile === null ? [] : [profile];
  });
  const warnings = Array.isArray(data.warnings)
    ? data.warnings.flatMap((item) => {
        const warning = parseWarning(item);
        return warning === null ? [] : [warning];
      })
    : [];
  return {
    name: typeof data.name === "string" ? data.name : "Rig",
    venue,
    fixtures,
    library,
    warnings,
  };
}

function parseVenue(raw: Record<string, unknown>): VenueView | null {
  const width = number(raw.width);
  const depth = number(raw.depth);
  const height = number(raw.height);
  const audience = number(raw.audience_depth);
  if (width === null || depth === null || height === null || audience === null) {
    return null;
  }
  return {
    name: typeof raw.name === "string" ? raw.name : "Room",
    width,
    depth,
    height,
    audience_depth: audience,
  };
}

function parseFixture(raw: unknown): FixtureView | null {
  if (!isRecord(raw) || !isRecord(raw.placement) || typeof raw.id !== "number") {
    return null;
  }
  const placement = parsePlacement(raw.placement);
  if (placement === null || typeof raw.profile_key !== "string") {
    return null;
  }
  const params = isRecord(raw.role_params) ? stringParams(raw.role_params) : {};
  return {
    id: raw.id,
    uuid: typeof raw.uuid === "string" ? raw.uuid : "",
    profile_key: raw.profile_key,
    mode: typeof raw.mode === "string" ? raw.mode : "",
    universe: number(raw.universe) ?? 1,
    address: number(raw.address) ?? 1,
    role: typeof raw.role === "string" ? raw.role : "front",
    role_source: raw.role_source === "user" ? "user" : "auto",
    role_code: typeof raw.role_code === "string" ? raw.role_code : "",
    role_params: params,
    role_reason: typeof raw.role_reason === "string" ? raw.role_reason : "",
    placement,
    aim: parseAim(raw.aim),
    label: typeof raw.label === "string" ? raw.label : raw.profile_key,
  };
}

function parsePlacement(raw: Record<string, unknown>): PlacementView | null {
  const x = number(raw.x);
  const y = number(raw.y);
  const z = number(raw.z);
  if (x === null || y === null || z === null) {
    return null;
  }
  return {
    x,
    y,
    z,
    rx: number(raw.rx) ?? 0,
    ry: number(raw.ry) ?? 0,
    rz: number(raw.rz) ?? 0,
    hanging: raw.hanging !== false,
  };
}

function parseProfile(raw: unknown): ProfileView | null {
  if (!isRecord(raw) || typeof raw.key !== "string" || typeof raw.name !== "string") {
    return null;
  }
  const channels = Array.isArray(raw.channels)
    ? raw.channels.flatMap((item) => {
        if (!isRecord(item) || typeof item.kind !== "string" || typeof item.offset !== "number") {
          return [];
        }
        return [
          {
            offset: item.offset,
            kind: item.kind,
            spans: Array.isArray(item.spans)
              ? item.spans.flatMap((span) => {
                  if (!isRecord(span) || typeof span.effect !== "string") {
                    return [];
                  }
                  const from = number(span.dmx_from);
                  const to = number(span.dmx_to);
                  if (from === null || to === null) {
                    return [];
                  }
                  return [
                    {
                      dmx_from: from,
                      dmx_to: to,
                      effect: span.effect,
                      hz_from: number(span.hz_from),
                      hz_to: number(span.hz_to),
                    },
                  ];
                })
              : [],
            wheel: Array.isArray(item.wheel)
              ? item.wheel.flatMap((slot) => {
                  if (!isRecord(slot) || typeof slot.dmx !== "number") {
                    return [];
                  }
                  const rgb = Array.isArray(slot.rgb) ? slot.rgb.filter((part): part is number => typeof part === "number") : null;
                  return [{ dmx: slot.dmx, rgb: rgb !== null && rgb.length === 3 ? rgb : null }];
                })
              : [],
          },
        ];
      })
    : [];
  return {
    key: raw.key,
    name: raw.name,
    manufacturer: typeof raw.manufacturer === "string" ? raw.manufacturer : "",
    fixture_class: typeof raw.fixture_class === "string" ? raw.fixture_class : "",
    mode: typeof raw.mode === "string" ? raw.mode : "",
    source: typeof raw.source === "string" ? raw.source : "",
    channels,
  };
}

function parseWarning(raw: unknown): WarningView | null {
  if (!isRecord(raw) || typeof raw.code !== "string" || typeof raw.severity !== "string") {
    return null;
  }
  return {
    code: raw.code,
    severity: raw.severity,
    action: typeof raw.action === "string" ? raw.action : "",
    params: isRecord(raw.params) ? stringParams(raw.params) : {},
    fixture_ids: Array.isArray(raw.fixture_ids)
      ? raw.fixture_ids.filter((item): item is number => typeof item === "number")
      : [],
    message: typeof raw.message === "string" ? raw.message : "",
  };
}

function parseAim(raw: unknown): [number, number, number] | null {
  if (!Array.isArray(raw) || raw.length !== 3) {
    return null;
  }
  const x = number(raw[0]);
  const y = number(raw[1]);
  const z = number(raw[2]);
  if (x === null || y === null || z === null) {
    return null;
  }
  return [x, y, z];
}

function stringParams(raw: Record<string, unknown>): Record<string, number | string> {
  const params: Record<string, number | string> = {};
  for (const [key, value] of Object.entries(raw)) {
    if (typeof value === "number" || typeof value === "string") {
      params[key] = value;
    }
  }
  return params;
}

function number(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
