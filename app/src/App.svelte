<script lang="ts">
  import { onMount } from "svelte";
  import "./i18n";
  import { _ } from "svelte-i18n";
  import LibraryPanel from "./LibraryPanel.svelte";
  import { initialMonitorState, reduceMonitor, wsUrlFromSearch, type MonitorState } from "./monitor";
  import { demoRig } from "./planner/demoRig";
  import { applyLocal } from "./planner/local";
  import Planner from "./planner/Planner.svelte";
  import { reducePlanner, type PlannerState } from "./planner/state";
  import SettingsPanel from "./SettingsPanel.svelte";
  import ShowPanel from "./ShowPanel.svelte";

  const HINT_KEY = "nordlys.hint.dismissed";

  let monitor: MonitorState = $state(initialMonitorState());
  let planner: PlannerState = $state({ rig: demoRig(), frames: {} });
  let view = $state<"show" | "rig" | "library" | "settings">("show");
  let hint = $state(typeof localStorage === "undefined" || localStorage.getItem(HINT_KEY) !== "1");
  let socket: WebSocket | null = null;

  const connected = $derived(monitor.connection === "open");

  function connect(url: string): void {
    socket?.close();
    monitor = initialMonitorState(url);
    planner = { rig: planner.rig ?? demoRig(), frames: {} };
    const ws = new WebSocket(url);
    socket = ws;
    ws.onopen = () => {
      if (socket !== ws) {
        return;
      }
      monitor = { ...monitor, connection: "open" };
    };
    ws.onmessage = (event: MessageEvent<string>) => {
      if (socket !== ws || typeof event.data !== "string") {
        return;
      }
      monitor = reduceMonitor(monitor, event.data);
      const step = reducePlanner(planner, event.data);
      planner = step.state.rig === null ? { ...step.state, rig: planner.rig ?? demoRig() } : step.state;
      if (step.exportFile !== null) {
        downloadMvr(step.exportFile.filename, step.exportFile.mvr_base64);
      }
    };
    ws.onclose = () => {
      if (socket === ws) {
        monitor = { ...monitor, connection: "closed" };
      }
    };
  }

  function send(payload: string): void {
    const local = applyLocal(planner, payload);
    if (local !== null) {
      planner = local;
    }
    if (socket !== null && socket.readyState === WebSocket.OPEN) {
      socket.send(payload);
    }
  }

  function dismissHint(): void {
    hint = false;
    localStorage.setItem(HINT_KEY, "1");
  }

  function downloadMvr(filename: string, encoded: string): void {
    const binary = atob(encoded);
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  onMount(() => {
    connect(wsUrlFromSearch(window.location.search));
    return () => {
      socket?.close();
    };
  });
</script>

<main>
  <header>
    <h1>Nordlys</h1>
    <p class="tag">{$_("nav.tagline")}</p>
  </header>
  {#if hint}
    <aside class="hint">
      <p>{$_("hint.body")}</p>
      <button type="button" onclick={dismissHint}>{$_("hint.dismiss")}</button>
    </aside>
  {/if}
  {#if !connected}
    <aside class="engine" role="status">
      <strong>{$_("engine.title")}</strong>
      <p>{$_("engine.body")}</p>
      <code>{$_("engine.command")}</code>
    </aside>
  {/if}
  <nav aria-label={$_("nav.label")}>
    <button type="button" role="tab" aria-selected={view === "show"} class:active={view === "show"} onclick={() => (view = "show")}>{$_("nav.show")}</button>
    <button type="button" role="tab" aria-selected={view === "rig"} class:active={view === "rig"} onclick={() => (view = "rig")}>{$_("nav.rig")}</button>
    <button type="button" role="tab" aria-selected={view === "library"} class:active={view === "library"} onclick={() => (view = "library")}>{$_("nav.library")}</button>
    <button type="button" role="tab" aria-selected={view === "settings"} class:active={view === "settings"} onclick={() => (view = "settings")}>{$_("nav.settings")}</button>
  </nav>
  {#if view === "show"}
    <ShowPanel {monitor} rig={planner.rig} frames={planner.frames} {send} reconnect={() => connect(monitor.url)} />
  {:else if view === "rig"}
    <Planner rig={planner.rig} frames={planner.frames} {connected} {send} />
  {:else if view === "library"}
    <LibraryPanel state={monitor} />
  {:else}
    <SettingsPanel url={monitor.url} onReconnect={(url) => connect(url)} />
  {/if}
</main>

<style>
  :global(:root) {
    color-scheme: dark;
    font-family: "Segoe UI", sans-serif;
    line-height: 1.45;
    background: #10131a;
    color: #e8ebf4;
  }

  :global(body) {
    margin: 0;
    background: #10131a;
  }

  :global(button),
  :global(input),
  :global(select) {
    font: inherit;
    color: inherit;
    background: #1c2230;
    border: 1px solid #343c50;
    border-radius: 0.4rem;
  }

  :global(button) {
    padding: 0.35rem 0.7rem;
    cursor: pointer;
  }

  :global(button:disabled) {
    opacity: 0.45;
    cursor: default;
  }

  :global(h1),
  :global(h2) {
    font-weight: 650;
    letter-spacing: -0.01em;
  }

  main {
    max-width: 88rem;
    margin: 0 auto;
    padding: 0.85rem 1rem 2rem;
  }

  header {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem 1rem;
    align-items: baseline;
  }

  h1 {
    margin: 0;
    font-size: 1.6rem;
  }

  .tag {
    margin: 0;
    color: #9aa6bd;
  }

  nav {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    margin: 0.75rem 0 1rem;
  }

  nav button {
    background: transparent;
    border-color: transparent;
  }

  nav button.active {
    background: #243044;
    border-color: #7eb6ff;
  }

  .hint,
  .engine {
    display: flex;
    flex-wrap: wrap;
    gap: 0.6rem 1rem;
    align-items: center;
    margin: 0.6rem 0;
    padding: 0.7rem 0.85rem;
    border-radius: 0.6rem;
  }

  .hint {
    background: #1a2436;
    border: 1px solid #35507a;
  }

  .engine {
    background: #2a2116;
    border: 1px solid #8a6232;
  }

  .hint p,
  .engine p {
    margin: 0;
    flex: 1 1 18rem;
  }

  code {
    display: block;
    flex: 1 1 100%;
    padding: 0.45rem 0.6rem;
    overflow-x: auto;
    border-radius: 0.35rem;
    background: #0e121a;
  }
</style>
