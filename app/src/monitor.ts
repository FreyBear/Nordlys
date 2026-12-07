/** WebSocket monitor state for the timeline, plus DJ control state. */

import { controlsFrom, initialControls, type ControlView } from "./controls";

export const DEFAULT_WS_URL = "ws://127.0.0.1:8765";

export interface TimelineEvent {
  schema: string;
  type: string;
  t_ms: number;
  plan_version: number;
  track_id: string;
  horizon_ms: number;
  data: Record<string, unknown>;
  revises?: number;
}

export interface MonitorState {
  connection: "connecting" | "open" | "closed";
  url: string;
  engineLabel: string;
  ready: boolean;
  transport: string;
  positionMs: number;
  durationMs: number;
  backend: string;
  trackId: string;
  events: TimelineEvent[];
  lastError: string;
  controls: ControlView;
  previewScene: string;
}

export function initialMonitorState(url: string = DEFAULT_WS_URL): MonitorState {
  return {
    connection: "connecting",
    url,
    engineLabel: "",
    ready: false,
    transport: "stopped",
    positionMs: 0,
    durationMs: 0,
    backend: "",
    trackId: "",
    events: [],
    lastError: "",
    controls: initialControls(),
    previewScene: "",
  };
}

export function wsUrlFromSearch(search: string): string {
  const params = new URLSearchParams(search);
  const url = params.get("ws");
  return url === null || url === "" ? DEFAULT_WS_URL : url;
}

export function playCommand(): string {
  return JSON.stringify({ command: "play" });
}

export function pauseCommand(): string {
  return JSON.stringify({ command: "pause" });
}

export function seekCommand(positionMs: number): string {
  return JSON.stringify({ command: "seek", position_ms: Math.round(positionMs) });
}

export function goNextCommand(): string {
  return JSON.stringify({ command: "go_next" });
}

export function levelCommand(level: string, direction = "up"): string {
  return JSON.stringify({ command: "level", level, direction });
}

export function markCommand(note = ""): string {
  return JSON.stringify({ command: "mark", note });
}

export function formatPosition(ms: number): string {
  const safe = Number.isFinite(ms) && ms > 0 ? Math.floor(ms) : 0;
  const minutes = Math.floor(safe / 60_000);
  const seconds = Math.floor((safe % 60_000) / 1000);
  const millis = safe % 1000;
  return `${pad(minutes, 2)}:${pad(seconds, 2)}.${pad(millis, 3)}`;
}

export function eventSummary(event: TimelineEvent): string {
  const data = event.data;
  switch (event.type) {
    case "beat":
      return `bar ${text(data.bar)} beat ${text(data.beat_in_bar)} · ${text(data.bpm)} BPM`;
    case "bar":
      return `bar ${text(data.bar)}`;
    case "phrase":
      return `phrase ${text(data.phrase)} at bar ${text(data.bar)}`;
    case "drop_in":
      return `${text(data.bars)} bars → ${formatPosition(numberValue(data.at_ms))}`;
    case "section":
      return text(data.name);
    case "energy":
      return `now ${text(data.now)}`;
    case "transition_in":
      return `${text(data.kind)} in ${text(data.seconds)}s`;
    case "track_change":
      return `to ${text(data.to_track)}`;
    case "state":
      return text(data.transport);
    case "mark":
      return `#${text(data.number)} ${text(data.note)}`.trim();
    default:
      return "";
  }
}

export function reduceMonitor(state: MonitorState, raw: string): MonitorState {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { ...state, lastError: "Malformed engine message" };
  }
  if (!isRecord(parsed)) {
    return { ...state, lastError: "Engine message is not a timeline event" };
  }
  if (parsed.schema === "control/0.1" && parsed.type === "state" && isRecord(parsed.data)) {
    return { ...state, controls: controlsFrom(parsed.data), lastError: "" };
  }
  if (parsed.schema === "preview/0.1") {
    const scene = typeof parsed.scene === "string" ? parsed.scene : state.previewScene;
    return { ...state, previewScene: scene, lastError: "" };
  }
  if (parsed.schema === "rig/0.1") {
    return state;
  }
  if (!isTimelineEvent(parsed)) {
    return { ...state, lastError: "Engine message is not a timeline event" };
  }
  if (parsed.type === "status") {
    return applyStatus(state, parsed);
  }
  if (parsed.type === "error") {
    return { ...state, lastError: text(parsed.data.message) || "Engine error" };
  }
  if (parsed.type === "state") {
    const transport = text(parsed.data.transport) || state.transport;
    const positionMs = numberValue(parsed.data.position_ms);
    const changed = transport !== state.transport;
    return {
      ...state,
      transport,
      positionMs,
      trackId: parsed.track_id || state.trackId,
      events: changed ? upsert(state.events, parsed) : state.events,
      lastError: "",
    };
  }
  return { ...state, events: upsert(state.events, parsed), lastError: "" };
}

function applyStatus(state: MonitorState, event: TimelineEvent): MonitorState {
  const data = event.data;
  const engine = text(data.engine);
  const version = text(data.version);
  return {
    ...state,
    engineLabel: engine === "" ? version : `${engine} ${version}`,
    ready: data.ready === true,
    transport: text(data.transport) || state.transport,
    positionMs: numberValue(data.position_ms),
    durationMs: numberValue(data.duration_ms),
    backend: text(data.backend),
    trackId: event.track_id || state.trackId,
    lastError: "",
  };
}

function upsert(events: TimelineEvent[], event: TimelineEvent): TimelineEvent[] {
  const key = musicalKey(event);
  const next = events.filter((item) => musicalKey(item) !== key);
  next.push(event);
  next.sort((a, b) => a.t_ms - b.t_ms || a.type.localeCompare(b.type));
  return next.slice(-200);
}

function musicalKey(event: TimelineEvent): string {
  const bars = event.type === "drop_in" ? text(event.data.bars) : "";
  return `${event.type}|${event.t_ms}|${bars}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isTimelineEvent(value: unknown): value is TimelineEvent {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const event = value as Record<string, unknown>;
  return (
    event.schema === "timeline/0.1" &&
    typeof event.type === "string" &&
    typeof event.t_ms === "number" &&
    typeof event.plan_version === "number" &&
    typeof event.track_id === "string" &&
    typeof event.horizon_ms === "number" &&
    typeof event.data === "object" &&
    event.data !== null
  );
}

function text(value: unknown): string {
  if (typeof value === "string" || typeof value === "number") {
    return String(value);
  }
  return "";
}

function numberValue(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function pad(value: number, width: number): string {
  return String(value).padStart(width, "0");
}
