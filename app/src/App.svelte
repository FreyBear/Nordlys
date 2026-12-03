<script lang="ts">
  import { onMount } from "svelte";
  import { controlCommand, holdCommand } from "./controls";
  import {
    eventSummary,
    formatPosition,
    goNextCommand,
    initialMonitorState,
    levelCommand,
    pauseCommand,
    playCommand,
    reduceMonitor,
    seekCommand,
    wsUrlFromSearch,
    type MonitorState,
    type TimelineEvent,
  } from "./monitor";

  let state: MonitorState = $state(initialMonitorState());
  let socket: WebSocket | null = null;
  const repeats = new Map<string, number>();

  const positionLabel = $derived(formatPosition(state.positionMs));
  const durationLabel = $derived(formatPosition(state.durationMs));
  const connected = $derived(state.connection === "open");
  const statusText = $derived(statusLabel(state));
  const blackout = $derived(state.controls.black);
  const colors = ["birthday", "sponsor", "warm", "cool", "white", "theme"];
  const momentary = $derived([
    { name: "black", label: "Blackout", down: state.controls.black },
    { name: "punch", label: "Punch", down: state.controls.punch },
    { name: "blitz", label: "Blitz", down: state.controls.blitz },
    { name: "buildup", label: "Build-up", down: state.controls.buildup },
  ]);

  function connect(url: string): void {
    socket?.close();
    state = initialMonitorState(url);
    const ws = new WebSocket(url);
    socket = ws;
    ws.onopen = () => {
      if (socket !== ws) {
        return;
      }
      state = { ...state, connection: "open" };
    };
    ws.onmessage = (event: MessageEvent<string>) => {
      if (socket !== ws || typeof event.data !== "string") {
        return;
      }
      state = reduceMonitor(state, event.data);
    };
    ws.onclose = () => {
      if (socket === ws) {
        stopRepeats();
        state = { ...state, connection: "closed" };
      }
    };
  }

  function send(payload: string): void {
    if (socket !== null && socket.readyState === WebSocket.OPEN) {
      socket.send(payload);
    }
  }

  function stopRepeats(): void {
    for (const timer of repeats.values()) {
      window.clearInterval(timer);
    }
    repeats.clear();
  }

  function hold(name: string, active: boolean): void {
    const existing = repeats.get(name);
    if (existing !== undefined) {
      window.clearInterval(existing);
      repeats.delete(name);
    }
    send(holdCommand(name, active));
    if (active) {
      repeats.set(
        name,
        window.setInterval(() => send(holdCommand(name, true)), 250),
      );
    }
  }

  function press(name: string, event: PointerEvent, active: boolean): void {
    if (active) {
      event.preventDefault();
    }
    hold(name, active);
  }

  function release(name: string): void {
    if (repeats.has(name)) {
      hold(name, false);
    }
  }

  function numberFrom(event: Event): number {
    const target = event.currentTarget;
    if (target instanceof HTMLInputElement || target instanceof HTMLSelectElement) {
      return Number(target.value);
    }
    return 0;
  }

  function rowKey(event: TimelineEvent): string {
    const bars = event.data.bars;
    const extra = typeof bars === "number" ? String(bars) : "";
    return `${event.type}-${event.t_ms}-${extra}`;
  }

  function onSeek(event: Event): void {
    const target = event.currentTarget;
    if (!(target instanceof HTMLInputElement)) {
      return;
    }
    send(seekCommand(Number(target.value)));
  }

  onMount(() => {
    connect(wsUrlFromSearch(window.location.search));
    return () => {
      stopRepeats();
      socket?.close();
    };
  });

  function statusLabel(current: MonitorState): string {
    if (current.connection === "connecting") {
      return `Connecting to ${current.url}`;
    }
    if (current.connection === "closed") {
      return `Disconnected from ${current.url}. Lights hold, then a dim work light.`;
    }
    const engine = current.engineLabel === "" ? "engine" : current.engineLabel;
    const ready = current.ready ? "ready" : "not ready";
    return `Connected — ${engine} (${ready})`;
  }
</script>

<main>
  <h1>Nordlys</h1>
  <p class="status">{statusText}</p>
  <p class="transport" aria-live="polite">
    Transport: {state.transport} · {positionLabel} / {durationLabel}
    {#if state.backend}
      · {state.backend}
    {/if}
    {#if state.trackId}
      · {state.trackId}
    {/if}
  </p>
  {#if state.lastError}
    <p class="error" role="alert">{state.lastError}</p>
  {/if}
  <div class="controls">
    <button type="button" onclick={() => send(playCommand())} disabled={!connected}>Play</button>
    <button type="button" onclick={() => send(pauseCommand())} disabled={!connected}>Pause</button>
    <label>
      Next-track level
      <select
        disabled={!connected}
        onchange={(event) => {
          const target = event.currentTarget;
          if (target instanceof HTMLSelectElement) {
            send(levelCommand(target.value));
          }
        }}
      >
        <option value="safe">Safe</option>
        <option value="steered">Steered</option>
        <option value="exploratory">Exploratory</option>
        <option value="manual">Manual</option>
      </select>
    </label>
    <button type="button" onclick={() => send(goNextCommand())} disabled={!connected}>Go to next</button>
    <button type="button" onclick={() => connect(state.url)} disabled={state.connection === "connecting"}>
      Reconnect
    </button>
    <label>
      Seek
      <input
        type="range"
        min="0"
        max={state.durationMs}
        value={state.positionMs}
        disabled={!connected || state.durationMs === 0}
        onchange={onSeek}
      />
    </label>
  </div>
  {#if blackout}
    <p class="blackout" role="status">Blackout</p>
  {/if}
  <h2>DJ controls</h2>
  <div class="deck">
    <label>
      Master fade
      <input
        type="range"
        min="0"
        max="1"
        step="0.01"
        value={state.controls.master}
        disabled={!connected}
        oninput={(event) => send(controlCommand("master", { value: numberFrom(event) }))}
      />
    </label>
    <label>
      Energy
      <input
        type="range"
        min="0"
        max="1"
        step="0.01"
        value={state.controls.energy}
        disabled={!connected}
        oninput={(event) => send(controlCommand("energy", { value: numberFrom(event) }))}
      />
    </label>
    <label>
      Strobe limit
      <select
        disabled={!connected}
        value={String(state.controls.strobeHz)}
        onchange={(event) => send(controlCommand("strobe_limit", { value: numberFrom(event) }))}
      >
        <option value="10">10 Hz</option>
        <option value="3">3 Hz sensitive</option>
      </select>
    </label>
    <div class="pads">
      {#each momentary as pad (pad.name)}
        <button
          type="button"
          class:down={pad.down}
          disabled={!connected}
          onpointerdown={(event) => press(pad.name, event, true)}
          onpointerup={() => release(pad.name)}
          onpointerleave={() => release(pad.name)}
          onpointercancel={() => release(pad.name)}
        >{pad.label}</button>
      {/each}
      <button type="button" class:down={state.controls.hold} disabled={!connected} onclick={() => send(controlCommand("hold", { active: !state.controls.hold }))}>Hold</button>
      <button type="button" disabled={!connected} onclick={() => send(controlCommand("next_scene"))}>Next scene</button>
      <button type="button" disabled={!connected} onclick={() => send(controlCommand("tap_tempo"))}>Tap tempo</button>
      <button type="button" class:down={state.controls.smoke} disabled={!connected} onclick={() => send(controlCommand("smoke"))}>Smoke</button>
      <button type="button" class:down={state.controls.houseLight} disabled={!connected} onclick={() => send(controlCommand("house_light", { active: !state.controls.houseLight }))}>House light</button>
    </div>
    <div class="pads">
      {#each colors as preset (preset)}
        <button
          type="button"
          class:down={state.controls.colorPreset === preset}
          disabled={!connected}
          onclick={() => send(controlCommand("color_preset", { preset }))}
        >{preset}</button>
      {/each}
    </div>
    {#if state.controls.tapBpm}
      <p>Tap tempo {state.controls.tapBpm.toFixed(1)} BPM</p>
    {/if}
    {#if state.previewScene}
      <p>Scene {state.previewScene}</p>
    {/if}
  </div>
  <h2>Live events</h2>
  {#if state.events.length === 0}
    <p>No events yet.</p>
  {:else}
    <div class="events">
      <table>
        <caption>Look-ahead timeline events</caption>
        <thead>
          <tr>
            <th>Time</th>
            <th>Type</th>
            <th>Detail</th>
          </tr>
        </thead>
        <tbody>
          {#each state.events as event (rowKey(event))}
            <tr>
              <td>{formatPosition(event.t_ms)}</td>
              <td>{event.type}</td>
              <td>{eventSummary(event)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</main>

<style>
  :global(:root) {
    color-scheme: light dark;
    font-family: sans-serif;
    line-height: 1.5;
  }

  :global(body) {
    margin: 0;
  }

  main {
    max-width: 52rem;
    margin: 2rem auto;
    padding: 0 1.25rem 3rem;
  }

  .status,
  .transport {
    margin: 0.25rem 0;
  }

  .error {
    color: #b42318;
  }

  .blackout {
    margin: 0.5rem 0;
    padding: 0.4rem 0.6rem;
    background: #111;
    color: #fff;
    font-weight: 700;
  }

  .deck {
    display: grid;
    gap: 0.75rem;
    margin-bottom: 1.5rem;
  }

  .pads {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }

  button.down {
    outline: 2px solid currentColor;
  }

  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
    margin: 1rem 0;
  }

  button,
  input {
    font: inherit;
  }

  label {
    display: flex;
    gap: 0.5rem;
    align-items: center;
    flex: 1 1 12rem;
  }

  input[type="range"] {
    flex: 1;
  }

  .events {
    max-height: 28rem;
    overflow: auto;
    border: 1px solid color-mix(in srgb, CanvasText 25%, transparent);
  }

  table {
    width: 100%;
    border-collapse: collapse;
  }

  caption {
    text-align: left;
    padding: 0.4rem 0.5rem;
  }

  th,
  td {
    text-align: left;
    padding: 0.35rem 0.5rem;
    border-bottom: 1px solid color-mix(in srgb, CanvasText 15%, transparent);
    white-space: nowrap;
  }

  td:last-child {
    white-space: normal;
  }
</style>
