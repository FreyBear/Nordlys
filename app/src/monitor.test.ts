import { describe, expect, it } from "vitest";
import {
  eventSummary,
  formatPosition,
  initialMonitorState,
  pauseCommand,
  playCommand,
  reduceMonitor,
  seekCommand,
  wsUrlFromSearch,
  type TimelineEvent,
} from "./monitor";

function event(overrides: Partial<TimelineEvent> & Pick<TimelineEvent, "type">): TimelineEvent {
  return {
    schema: "timeline/0.1",
    t_ms: 0,
    plan_version: 1,
    track_id: "synthetic:grid",
    horizon_ms: 32_000,
    data: {},
    ...overrides,
  };
}

describe("monitor messages", () => {
  it("reads the engine status and ignores look-ahead when placing the playhead", () => {
    let state = initialMonitorState();
    state = reduceMonitor(
      state,
      JSON.stringify(
        event({
          type: "status",
          data: {
            engine: "nordlys-engine",
            version: "0.0.0",
            transport: "stopped",
            position_ms: 0,
            ready: true,
            duration_ms: 64_000,
            backend: "null",
            sample_rate: 48_000,
          },
        }),
      ),
    );
    expect(state.engineLabel).toBe("nordlys-engine 0.0.0");
    expect(state.ready).toBe(true);
    expect(state.durationMs).toBe(64_000);
    expect(state.backend).toBe("null");

    state = reduceMonitor(
      state,
      JSON.stringify(
        event({
          type: "beat",
          t_ms: 32_000,
          data: { bpm: 120, beat_in_bar: 1, bar: 17, phrase_bar: 1 },
        }),
      ),
    );
    expect(state.positionMs).toBe(0);
    expect(state.events).toHaveLength(1);
    expect(eventSummary(state.events[0])).toBe("bar 17 beat 1 · 120 BPM");

    state = reduceMonitor(
      state,
      JSON.stringify(
        event({
          type: "drop_in",
          t_ms: 0,
          data: { bars: 8, at_ms: 32_000, confidence: 1 },
        }),
      ),
    );
    const drop = state.events.find((item) => item.type === "drop_in");
    expect(drop).toBeTruthy();
    if (drop) {
      expect(eventSummary(drop)).toBe("8 bars → 00:32.000");
    }

    state = reduceMonitor(
      state,
      JSON.stringify(event({ type: "state", t_ms: 500, data: { transport: "playing", position_ms: 500 } })),
    );
    expect(state.transport).toBe("playing");
    expect(state.positionMs).toBe(500);

    const logged = state.events.length;
    state = reduceMonitor(
      state,
      JSON.stringify(event({ type: "state", t_ms: 600, data: { transport: "playing", position_ms: 600 } })),
    );
    expect(state.positionMs).toBe(600);
    expect(state.events).toHaveLength(logged);
  });

  it("replaces an event when the same musical key arrives again", () => {
    let state = reduceMonitor(
      initialMonitorState(),
      JSON.stringify(event({ type: "energy", t_ms: 0, plan_version: 1, data: { now: 0.2, horizon: [] } })),
    );
    state = reduceMonitor(
      state,
      JSON.stringify(event({ type: "energy", t_ms: 0, plan_version: 2, data: { now: 0.4, horizon: [] } })),
    );
    expect(state.events).toHaveLength(1);
    expect(state.events[0].plan_version).toBe(2);
    expect(eventSummary(state.events[0])).toBe("now 0.4");
  });

  it("formats commands and the clock", () => {
    expect(formatPosition(32_000)).toBe("00:32.000");
    expect(formatPosition(-5)).toBe("00:00.000");
    expect(playCommand()).toBe('{"command":"play"}');
    expect(pauseCommand()).toBe('{"command":"pause"}');
    expect(seekCommand(1500.4)).toBe('{"command":"seek","position_ms":1500}');
    expect(wsUrlFromSearch("")).toBe("ws://127.0.0.1:8765");
    expect(wsUrlFromSearch("?ws=ws://127.0.0.1:9000")).toBe("ws://127.0.0.1:9000");
  });

  it("keeps preview frames out of the timeline error", () => {
    const state = reduceMonitor(
      initialMonitorState(),
      JSON.stringify({ schema: "preview/0.1", type: "dmx", scene: "drop_hit", data: [0] }),
    );
    expect(state.lastError).toBe("");
    expect(state.previewScene).toBe("drop_hit");
    const held = reduceMonitor(
      state,
      JSON.stringify({ schema: "control/0.1", type: "state", data: { black: true, punch: true, strobe_hz: 3 } }),
    );
    expect(held.controls.black).toBe(true);
    expect(held.controls.punch).toBe(true);
    expect(held.controls.strobeHz).toBe(3);
  });

  it("leaves a rig snapshot out of the timeline error", () => {
    const state = reduceMonitor(
      initialMonitorState(),
      JSON.stringify({ schema: "rig/0.1", type: "snapshot", t_ms: 0, data: { name: "Demo" } }),
    );
    expect(state.lastError).toBe("");
  });
});
