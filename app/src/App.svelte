<script lang="ts">
  import { onMount } from "svelte";
  import {
    eventSummary,
    formatPosition,
    initialMonitorState,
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

  const positionLabel = $derived(formatPosition(state.positionMs));
  const durationLabel = $derived(formatPosition(state.durationMs));
  const connected = $derived(state.connection === "open");
  const statusText = $derived(statusLabel(state));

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
        state = { ...state, connection: "closed" };
      }
    };
  }

  function send(payload: string): void {
    if (socket !== null && socket.readyState === WebSocket.OPEN) {
      socket.send(payload);
    }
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
      socket?.close();
    };
  });

  function statusLabel(current: MonitorState): string {
    if (current.connection === "connecting") {
      return `Connecting to ${current.url}`;
    }
    if (current.connection === "closed") {
      return `Disconnected from ${current.url}`;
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
