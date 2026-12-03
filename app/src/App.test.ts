import { fireEvent, render, screen } from "@testing-library/svelte";
import { tick } from "svelte";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.svelte";

class FakeSocket {
  static readonly OPEN = 1;
  static instances: FakeSocket[] = [];
  url: string;
  sent: string[] = [];
  readyState = 0;
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onclose: ((event: Event) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    FakeSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(data);
  }

  close(): void {
    this.readyState = 3;
    this.onclose?.(new Event("close"));
  }

  open(): void {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  receive(data: unknown): void {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(data) }));
  }
}

describe("App", () => {
  beforeEach(() => {
    FakeSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeSocket);
  });

  it("shows engine status, transport and a live beat", async () => {
    render(App);
    await tick();
    expect(screen.getByRole("heading", { name: "Nordlys" }).textContent).toBe("Nordlys");
    expect(screen.getByText("Connecting to ws://127.0.0.1:8765")).toBeTruthy();

    const socket = FakeSocket.instances[0];
    expect(socket).toBeTruthy();
    socket.open();
    await tick();
    socket.receive({
      schema: "timeline/0.1",
      type: "status",
      t_ms: 0,
      plan_version: 1,
      track_id: "synthetic:grid",
      horizon_ms: 32_000,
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
    });
    socket.receive({
      schema: "timeline/0.1",
      type: "beat",
      t_ms: 0,
      plan_version: 1,
      track_id: "synthetic:grid",
      horizon_ms: 32_000,
      data: { bpm: 120, beat_in_bar: 1, bar: 1, phrase_bar: 1 },
    });
    await tick();

    expect(screen.getByText("Connected — nordlys-engine 0.0.0 (ready)")).toBeTruthy();
    expect(screen.getByText(/Transport: stopped/)).toBeTruthy();
    expect(screen.getByText("bar 1 beat 1 · 120 BPM")).toBeTruthy();

    await fireEvent.click(screen.getByRole("button", { name: "Play" }));
    expect(socket.sent).toEqual(['{"command":"play"}']);

    socket.receive({
      schema: "timeline/0.1",
      type: "state",
      t_ms: 0,
      plan_version: 1,
      track_id: "synthetic:grid",
      horizon_ms: 32_000,
      data: { transport: "playing", position_ms: 0 },
    });
    await tick();
    expect(screen.getByText(/Transport: playing/)).toBeTruthy();
  });

  it("sends punch only while the button is held", async () => {
    render(App);
    await tick();
    const socket = FakeSocket.instances[0];
    socket.open();
    await tick();
    const punch = screen.getByRole("button", { name: "Punch" });
    await fireEvent.pointerDown(punch);
    await fireEvent.pointerUp(punch);
    const sent = socket.sent.map((payload) => JSON.parse(payload) as { name?: string; active?: boolean });
    const punches = sent.filter((message) => message.name === "punch");
    expect(punches[0]?.active).toBe(true);
    expect(punches.at(-1)?.active).toBe(false);
    expect(screen.getByRole("button", { name: "Blackout" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Blitz" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Hold" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Next scene" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Build-up" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Tap tempo" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Smoke" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "House light" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "birthday" })).toBeTruthy();
  });

  it("asks the engine to go to the next track", async () => {
    render(App);
    await tick();
    const socket = FakeSocket.instances[0];
    socket.open();
    await tick();
    await fireEvent.click(screen.getByRole("button", { name: "Go to next" }));
    expect(socket.sent).toContain('{"command":"go_next"}');
  });
});
