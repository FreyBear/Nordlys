<script lang="ts">
  import { onMount } from "svelte";
  import "./theme.css";
  import "./i18n";
  import { _ } from "svelte-i18n";
  import LibraryPanel from "./LibraryPanel.svelte";
  import { initialMonitorState, reduceMonitor, wsUrlFromSearch, type MonitorState } from "./monitor";
  import { demoRig } from "./planner/demoRig";
  import { applyLocal } from "./planner/local";
  import Planner from "./planner/Planner.svelte";
  import StageView from "./planner/StageView.svelte";
  import { reducePlanner, type PlannerState } from "./planner/state";
  import { rigUpdate } from "./planner/state";
  import SettingsPanel from "./SettingsPanel.svelte";
  import ShowPanel from "./ShowPanel.svelte";
  import {
    isStageSyncMessage,
    isStageWindowSearch,
    openStageChannel,
    stageWindowUrl,
    type StageMode,
  } from "./stageWindow";

  const HINT_KEY = "nordlys.hint.dismissed";

  let monitor: MonitorState = $state(initialMonitorState());
  let planner: PlannerState = $state({ rig: demoRig(), frames: {} });
  let view = $state<"show" | "rig" | "library" | "settings">("show");
  let djMode = $state<"autopilot" | "manual">("autopilot");
  let stageMode = $state<StageMode>("off");
  let techMode = $state(false);
  let stageWindowOnly = $state(false);
  let hint = $state(typeof localStorage === "undefined" || localStorage.getItem(HINT_KEY) !== "1");
  let socket: WebSocket | null = null;
  let channel: BroadcastChannel | null = null;
  let popup: Window | null = null;

  const connected = $derived(monitor.connection === "open");

  function broadcastStage(): void {
    if (stageWindowOnly || channel === null) {
      return;
    }
    try {
      channel.postMessage({
        kind: "snapshot",
        rig: planner.rig,
        frames: planner.frames,
        scene: monitor.previewScene,
      });
    } catch {
      // Ignore serialization issues on closed channels.
    }
  }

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
      broadcastStage();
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
      broadcastStage();
    }
    if (socket !== null && socket.readyState === WebSocket.OPEN) {
      socket.send(payload);
    }
  }

  function setStageMode(next: StageMode): void {
    if (next === "popout") {
      const targetUrl = stageWindowUrl(window.location.href, monitor.url);
      const opened = window.open(targetUrl, "nordlys-stage", "width=1040,height=680");
      if (opened !== null) {
        popup = opened;
        stageMode = "popout";
        window.setTimeout(broadcastStage, 250);
        return;
      }
      // Fall back to docked if popups are blocked.
      stageMode = "docked";
      return;
    }
    if (popup !== null && !popup.closed) {
      popup.close();
      popup = null;
    }
    stageMode = next;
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
    stageWindowOnly = isStageWindowSearch(window.location.search);
    channel = openStageChannel();
    if (stageWindowOnly && channel !== null) {
      channel.onmessage = (event: MessageEvent<unknown>) => {
        if (isStageSyncMessage(event.data)) {
          planner = {
            rig: event.data.rig ?? planner.rig,
            frames: event.data.frames,
          };
          if (event.data.scene) {
            monitor = { ...monitor, previewScene: event.data.scene };
          }
        }
      };
    }
    connect(wsUrlFromSearch(window.location.search));
    return () => {
      socket?.close();
      channel?.close();
      if (popup !== null && !popup.closed) {
        popup.close();
      }
    };
  });
</script>

{#if stageWindowOnly}
  <main class="stage-window">
    <header class="stage-bar">
      <div class="brand">
        <span class="aurora-mark" aria-hidden="true"></span>
        <h1>Nordlys</h1>
        <span class="tag">{$_("stage.windowTitle")}</span>
      </div>
      <div class="stage-status mono">
        <span>{monitor.previewScene || $_("stage.demoLook")}</span>
        <span class="pill" class:live={connected}>{connected ? $_("status.ready") : $_("stage.offline")}</span>
      </div>
    </header>
    <div class="stage-body">
      <StageView
        rig={planner.rig}
        frames={planner.frames}
        selectedId={null}
        editable={false}
        onSelect={() => {}}
        onMove={(id, x, y, z) => send(rigUpdate(id, { x, y, z }))}
      />
    </div>
  </main>
{:else}
  <div class="app-shell">
    <header class="topbar">
      <div class="topbar-left">
        <div class="brand">
          <span class="aurora-mark" aria-hidden="true"></span>
          <div class="brand-text">
            <h1>Nordlys</h1>
            <p class="tag">{$_("nav.tagline")}</p>
          </div>
        </div>
        <nav aria-label={$_("nav.label")}>
          <button type="button" role="tab" aria-selected={view === "show"} class:active={view === "show"} onclick={() => (view = "show")}>{$_("nav.show")}</button>
          <button type="button" role="tab" aria-selected={view === "rig"} class:active={view === "rig"} onclick={() => (view = "rig")}>{$_("nav.rig")}</button>
          <button type="button" role="tab" aria-selected={view === "library"} class:active={view === "library"} onclick={() => (view = "library")}>{$_("nav.library")}</button>
          <button type="button" role="tab" aria-selected={view === "settings"} class:active={view === "settings"} onclick={() => (view = "settings")}>{$_("nav.settings")}</button>
        </nav>
      </div>

      <div class="topbar-center">
        <div class="segmented" role="group" aria-label={$_("dj.modeSwitch")}>
          <button
            type="button"
            class:nl-btn-emerald={djMode === "autopilot"}
            aria-pressed={djMode === "autopilot"}
            onclick={() => {
              djMode = "autopilot";
              view = "show";
            }}
          >{$_("dj.autopilot")}</button>
          <button
            type="button"
            class:nl-btn-violet={djMode === "manual"}
            aria-pressed={djMode === "manual"}
            onclick={() => {
              djMode = "manual";
              view = "show";
            }}
          >{$_("dj.manualDj")}</button>
        </div>

        <div class="segmented" role="group" aria-label={$_("stage.selector")}>
          <span class="seg-label">3D</span>
          <button type="button" class:nl-btn-cyan={stageMode === "off"} onclick={() => setStageMode("off")}>{$_("stage.off")}</button>
          <button type="button" class:nl-btn-cyan={stageMode === "docked"} onclick={() => setStageMode("docked")}>{$_("stage.docked")}</button>
          <button type="button" class:nl-btn-cyan={stageMode === "popout"} onclick={() => setStageMode("popout")}>{$_("stage.popout")}</button>
        </div>
      </div>

      <div class="topbar-right">
        <span class="conn-pill mono" class:conn-live={connected}>
          <span class="conn-dot"></span>
          {connected ? $_("stage.live") : $_("stage.demo")}
        </span>
        <button
          type="button"
          class:nl-btn-amber={techMode}
          aria-pressed={techMode}
          onclick={() => (techMode = !techMode)}
        >{techMode ? $_("mode.technician") : $_("mode.operator")}</button>
      </div>
    </header>

    <main>
      {#if hint}
        <aside class="banner banner-hint">
          <p>{$_("hint.body")}</p>
          <button type="button" onclick={dismissHint}>{$_("hint.dismiss")}</button>
        </aside>
      {/if}
      {#if !connected}
        <aside class="banner banner-engine" role="status">
          <strong>{$_("engine.title")}</strong>
          <p>{$_("engine.body")}</p>
          <code class="mono">{$_("engine.command")}</code>
        </aside>
      {/if}

      {#if view === "show"}
        <ShowPanel
          {monitor}
          rig={planner.rig}
          frames={planner.frames}
          {djMode}
          {stageMode}
          {techMode}
          {send}
          reconnect={() => connect(monitor.url)}
          onStageMode={setStageMode}
        />
      {:else if view === "rig"}
        <Planner rig={planner.rig} frames={planner.frames} {connected} {send} />
      {:else if view === "library"}
        <LibraryPanel state={monitor} />
      {:else}
        <SettingsPanel url={monitor.url} onReconnect={(url) => connect(url)} />
      {/if}
    </main>
  </div>
{/if}

<style>
  .app-shell {
    min-height: 100vh;
    background: var(--nl-base);
    display: flex;
    flex-direction: column;
  }

  .topbar {
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--nl-void);
    border-bottom: 1px solid var(--nl-border);
    padding: 0.55rem 1rem;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.65rem 1rem;
  }

  .topbar-left,
  .topbar-center,
  .topbar-right {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.65rem;
  }

  .brand {
    display: flex;
    align-items: center;
    gap: 0.55rem;
  }

  .aurora-mark {
    width: 1.85rem;
    height: 1.85rem;
    border-radius: 0.5rem;
    background: linear-gradient(135deg, rgba(34, 211, 238, 0.32), rgba(45, 212, 191, 0.2), rgba(168, 85, 247, 0.35));
    border: 1px solid rgba(34, 211, 238, 0.45);
    box-shadow: 0 0 14px rgba(34, 211, 238, 0.16);
    flex-shrink: 0;
  }

  .brand-text {
    display: flex;
    flex-direction: column;
    line-height: 1.15;
  }

  h1 {
    margin: 0;
    font-size: 1.05rem;
  }

  .tag {
    margin: 0;
    font-size: 0.72rem;
    color: var(--nl-muted);
  }

  nav,
  .segmented {
    display: inline-flex;
    align-items: center;
    gap: 0.2rem;
    padding: 0.2rem;
    border-radius: var(--nl-radius-md);
    background: var(--nl-base);
    border: 1px solid var(--nl-border);
  }

  nav button,
  .segmented button {
    background: transparent;
    border-color: transparent;
    box-shadow: none;
    padding: 0.28rem 0.62rem;
    font-size: 0.8rem;
    color: var(--nl-muted);
  }

  nav button.active {
    background: var(--nl-elevated);
    border-color: rgba(34, 211, 238, 0.45);
    color: var(--nl-text);
  }

  .seg-label {
    font-size: 0.74rem;
    color: var(--nl-dim);
    padding: 0 0.35rem;
    font-weight: 700;
  }

  .conn-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.28rem 0.6rem;
    border-radius: var(--nl-radius-sm);
    font-size: 0.78rem;
    background: rgba(245, 158, 11, 0.12);
    border: 1px solid rgba(245, 158, 11, 0.35);
    color: #fcd34d;
  }

  .conn-pill.conn-live {
    background: rgba(16, 185, 129, 0.12);
    border-color: rgba(16, 185, 129, 0.38);
    color: #6ee7b7;
  }

  .conn-dot {
    width: 0.45rem;
    height: 0.45rem;
    border-radius: 999px;
    background: currentColor;
  }

  main {
    width: 100%;
    max-width: 92rem;
    margin: 0 auto;
    padding: 0.85rem 1rem 2rem;
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .banner {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem 0.9rem;
    align-items: center;
    padding: 0.6rem 0.85rem;
    border-radius: var(--nl-radius-md);
    font-size: 0.82rem;
  }

  .banner-hint {
    background: rgba(34, 211, 238, 0.08);
    border: 1px solid rgba(34, 211, 238, 0.28);
  }

  .banner-engine {
    background: rgba(245, 158, 11, 0.1);
    border: 1px solid rgba(245, 158, 11, 0.35);
  }

  .banner p {
    margin: 0;
    flex: 1 1 18rem;
  }

  code {
    display: block;
    flex: 1 1 100%;
    padding: 0.4rem 0.6rem;
    overflow-x: auto;
    border-radius: var(--nl-radius-sm);
    background: var(--nl-void);
    border: 1px solid var(--nl-border);
    color: #67e8f9;
    font-size: 0.78rem;
  }

  .stage-window {
    min-height: 100vh;
    max-width: none;
    padding: 0.75rem;
    background: var(--nl-void);
  }

  .stage-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
    padding: 0.45rem 0.75rem;
    border-radius: var(--nl-radius-md);
    background: var(--nl-surface);
    border: 1px solid var(--nl-border);
  }

  .stage-status {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    font-size: 0.8rem;
    color: var(--nl-muted);
  }

  .pill {
    padding: 0.15rem 0.5rem;
    border-radius: 0.35rem;
    background: rgba(245, 158, 11, 0.15);
    color: #fcd34d;
  }

  .pill.live {
    background: rgba(16, 185, 129, 0.18);
    color: #6ee7b7;
  }

  .stage-body {
    flex: 1;
  }
</style>
