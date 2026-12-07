import { fireEvent, render, screen } from "@testing-library/svelte";
import { tick } from "svelte";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.svelte";
import { setLocale } from "./i18n";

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
    localStorage.clear();
    setLocale("en");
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

  it("shows the demo room and how to start the engine before a snapshot", async () => {
    render(App);
    await tick();
    expect(screen.getByText("Engine not connected")).toBeTruthy();
    expect(screen.getByText(/python -m nordlys_engine --serve --demo/)).toBeTruthy();
    await fireEvent.click(screen.getByRole("tab", { name: "Rig" }));
    expect(screen.getByRole("button", { name: "Wash L" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Strobe" })).toBeTruthy();
    expect(screen.getByText(/no WebGL/)).toBeTruthy();
    await fireEvent.click(screen.getByRole("tab", { name: "Library" }));
    expect(screen.getByText("No music in this window")).toBeTruthy();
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

  it("switches to Norwegian and lists a placed fixture", async () => {
    render(App);
    await tick();
    const socket = FakeSocket.instances[0];
    socket.open();
    await tick();
    socket.receive({
      schema: "rig/0.1",
      type: "snapshot",
      t_ms: 0,
      data: {
        name: "Demo",
        venue: { name: "Room", width: 10, depth: 6, height: 4, audience_depth: 8 },
        fixtures: [
          {
            id: 1,
            profile_key: "nordlys/rgb",
            universe: 1,
            address: 1,
            role: "front",
            role_source: "auto",
            role_code: "color_front",
            role_params: { y: 1, at: 2 },
            role_reason: "front",
            placement: { x: -2, y: 1, z: 3.2, hanging: true },
            label: "Front L",
          },
        ],
        library: [
          {
            key: "nordlys/rgb",
            name: "RGB par",
            manufacturer: "Nordlys",
            mode: "4ch",
            source: "builtin",
            channels: [{ offset: 0, kind: "intensity" }],
          },
        ],
        warnings: [
          {
            code: "missing_strobe",
            severity: "warning",
            action: "add_strobe",
            params: {},
            fixture_ids: [],
            message: "add a strobe",
          },
        ],
      },
    });
    await tick();
    await fireEvent.click(screen.getByRole("tab", { name: "Rig" }));
    expect(screen.getByText("RGB par")).toBeTruthy();
    expect(screen.getByText("Front L")).toBeTruthy();
    expect(screen.getByText(/full effect of drops/)).toBeTruthy();
    await fireEvent.click(screen.getByRole("button", { name: "Place" }));
    expect(socket.sent.at(-1)).toContain('"profile_key":"nordlys/rgb"');

    await fireEvent.click(screen.getByRole("tab", { name: "Settings" }));
    await fireEvent.change(screen.getByLabelText("Language"), { target: { value: "nb" } });
    expect(screen.getByRole("heading", { name: "Innstillinger" })).toBeTruthy();
    await fireEvent.click(screen.getByRole("tab", { name: "Lys" }));
    expect(screen.getByRole("button", { name: "Spill" })).toBeTruthy();
  });

  it("lets the settings engine address be cleared and replaced", async () => {
    render(App);
    await tick();
    await fireEvent.click(screen.getByRole("tab", { name: "Settings" }));
    const input = screen.getByLabelText("Engine address") as HTMLInputElement;
    await fireEvent.input(input, { target: { value: "" } });
    expect(input.value).toBe("");
    expect((screen.getByRole("button", { name: "Reconnect" }) as HTMLButtonElement).disabled).toBe(true);

    await fireEvent.input(input, { target: { value: "ws://127.0.0.1:9001" } });
    await fireEvent.click(screen.getByRole("button", { name: "Reconnect" }));
    expect(FakeSocket.instances.at(-1)?.url).toBe("ws://127.0.0.1:9001");
  });

  it("switches between Autopilot and Manual DJ decks and toggles docked or pop-out 3D stage", async () => {
    const openSpy = vi.spyOn(window, "open").mockReturnValue({ closed: false, close: vi.fn() } as unknown as Window);
    render(App);
    await tick();

    // 3D preview is off by default in the DJ Booth (no WebGL fallback shown on Show tab).
    expect(screen.queryByText(/no WebGL/)).toBeNull();

    // Switch to Manual DJ mode: dual decks, jog wheels, 3-band mixer and crossfader appear.
    await fireEvent.click(screen.getByRole("button", { name: "Manual DJ" }));
    expect(screen.getByLabelText("DECK A")).toBeTruthy();
    expect(screen.getByLabelText("DECK B")).toBeTruthy();
    expect(screen.getByLabelText("Crossfader")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Play B" })).toBeTruthy();

    // Docked 3D mounts StageView inside the DJ Booth.
    await fireEvent.click(screen.getByRole("button", { name: "Docked" }));
    expect(screen.getByText(/no WebGL/)).toBeTruthy();

    // Pop-out opens the dedicated ?window=stage URL.
    await fireEvent.click(screen.getAllByRole("button", { name: "Window ↗" })[0]);
    expect(openSpy).toHaveBeenCalled();
    expect(openSpy.mock.calls[0]?.[0]).toContain("window=stage");
    openSpy.mockRestore();
  });

  it("hides the Smoke button when the patched rig has no smoke fixture", async () => {
    render(App);
    await tick();
    expect(screen.getByRole("button", { name: "Smoke" })).toBeTruthy();

    const socket = FakeSocket.instances[0];
    socket.open();
    socket.receive({
      schema: "rig/0.1",
      type: "snapshot",
      t_ms: 0,
      data: {
        name: "No Smoke",
        venue: { name: "Room", width: 8, depth: 6, height: 4, audience_depth: 6 },
        fixtures: [
          {
            id: 1,
            profile_key: "nordlys/rgb",
            universe: 1,
            address: 1,
            role: "front",
            role_source: "auto",
            role_code: "color_front",
            role_params: { y: 1, at: 2 },
            role_reason: "front",
            placement: { x: 0, y: 1, z: 3, hanging: true },
            label: "Par 1",
          },
        ],
        library: [
          {
            key: "nordlys/rgb",
            name: "RGB par",
            manufacturer: "Nordlys",
            fixture_class: "par",
            mode: "4ch",
            source: "builtin",
            channels: [{ offset: 0, kind: "intensity" }],
          },
        ],
        warnings: [],
      },
    });
    await tick();
    expect(screen.queryByRole("button", { name: "Smoke" })).toBeNull();
  });

  it("sends an operator mark bookmark with note to the session log", async () => {
    render(App);
    await tick();
    const socket = FakeSocket.instances[0];
    socket.open();
    await tick();

    await fireEvent.click(screen.getByRole("button", { name: "Mark" }));
    const note = screen.getByLabelText("Log note") as HTMLInputElement;
    await fireEvent.input(note, { target: { value: "drop felt late" } });
    await fireEvent.click(screen.getByRole("button", { name: "Save mark" }));
    expect(socket.sent).toContain('{"command":"mark","note":"drop felt late"}');
  });
});
