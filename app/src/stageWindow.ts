/**
 * Detachable 3D stage window coordination (ADR-036).
 *
 * Opening `?window=stage` renders a dedicated full-viewport 3D stage preview
 * suited for a secondary monitor or classroom projector. When available,
 * BroadcastChannel mirrors local demo-rig edits and live frames between the
 * main booth window and the detached stage window.
 */

import type { RigDocument } from "./planner/preview";

const CHANNEL_NAME = "nordlys.stage.sync";

export type StageMode = "off" | "docked" | "popout";

export interface StageSyncMessage {
  kind: "snapshot";
  rig: RigDocument | null;
  frames: Record<number, number[]>;
  scene: string;
}

export function isStageWindowSearch(search: string): boolean {
  return new URLSearchParams(search).get("window") === "stage";
}

export function stageWindowUrl(baseHref: string, wsUrl: string): string {
  const url = new URL(baseHref);
  url.searchParams.set("window", "stage");
  url.searchParams.set("ws", wsUrl);
  return url.toString();
}

export function openStageChannel(): BroadcastChannel | null {
  if (typeof BroadcastChannel === "undefined") {
    return null;
  }
  try {
    return new BroadcastChannel(CHANNEL_NAME);
  } catch {
    return null;
  }
}

export function isStageSyncMessage(value: unknown): value is StageSyncMessage {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const msg = value as Record<string, unknown>;
  return msg.kind === "snapshot" && typeof msg.frames === "object" && msg.frames !== null;
}

export function rigHasSmoke(rig: RigDocument | null): boolean {
  if (rig === null) {
    return false;
  }
  const profiles = new Map(rig.library.map((profile) => [profile.key, profile]));
  return rig.fixtures.some((fixture) => {
    const profile = profiles.get(fixture.profile_key);
    if (profile === undefined) {
      return false;
    }
    return (
      profile.fixture_class === "smoke" ||
      profile.channels.some((channel) => channel.kind === "smoke")
    );
  });
}
