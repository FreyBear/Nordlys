<script lang="ts">
  import { onMount } from "svelte";
  import "./i18n";
  import { _ } from "svelte-i18n";
  import { initialMonitorState, reduceMonitor, wsUrlFromSearch, type MonitorState } from "./monitor";
  import Planner from "./planner/Planner.svelte";
  import { initialPlannerState, reducePlanner, type PlannerState } from "./planner/state";
  import SettingsPanel from "./SettingsPanel.svelte";
  import ShowPanel from "./ShowPanel.svelte";

  let monitor: MonitorState = $state(initialMonitorState());
  let planner: PlannerState = $state(initialPlannerState());
  let view = $state<"show" | "rig" | "settings">("show");
  let socket: WebSocket | null = null;

  const connected = $derived(monitor.connection === "open");

  function connect(url: string): void {
    socket?.close();
    monitor = initialMonitorState(url);
    planner = initialPlannerState();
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
      planner = step.state;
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
    if (socket !== null && socket.readyState === WebSocket.OPEN) {
      socket.send(payload);
    }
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

<main class:wide={view === "rig"}>
  <h1>Nordlys</h1>
  <nav>
    <button type="button" class:active={view === "show"} onclick={() => (view = "show")}>{$_("nav.show")}</button>
    <button type="button" class:active={view === "rig"} onclick={() => (view = "rig")}>{$_("nav.rig")}</button>
    <button type="button" class:active={view === "settings"} onclick={() => (view = "settings")}>{$_("nav.settings")}</button>
  </nav>
  {#if view === "show"}
    <ShowPanel state={monitor} {send} reconnect={() => connect(monitor.url)} />
  {:else if view === "rig"}
    <Planner rig={planner.rig} frames={planner.frames} {connected} {send} />
  {:else}
    <SettingsPanel />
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

  main.wide {
    max-width: 76rem;
  }

  nav {
    display: flex;
    gap: 0.5rem;
    margin: 0.75rem 0 1rem;
  }

  button.active {
    outline: 2px solid currentColor;
  }

  button {
    font: inherit;
  }
</style>
