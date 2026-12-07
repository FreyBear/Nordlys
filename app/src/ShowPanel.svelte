<script lang="ts">
  import { _ } from "svelte-i18n";
  import DjLightBar from "./dj/DjLightBar.svelte";
  import JogWheel from "./dj/JogWheel.svelte";
  import ParallelWaveforms from "./dj/ParallelWaveforms.svelte";
  import {
    eventSummary,
    formatPosition,
    goNextCommand,
    levelCommand,
    markCommand,
    pauseCommand,
    playCommand,
    seekCommand,
    type MonitorState,
    type TimelineEvent,
  } from "./monitor";
  import { autoOrientPlacement } from "./planner/autoLayout";
  import type { RigDocument } from "./planner/preview";
  import StageView from "./planner/StageView.svelte";
  import { rigUpdate } from "./planner/state";
  import type { StageMode } from "./stageWindow";

  let {
    monitor,
    rig,
    frames,
    djMode,
    stageMode,
    techMode,
    send,
    reconnect,
    onStageMode,
  }: {
    monitor: MonitorState;
    rig: RigDocument | null;
    frames: Record<number, number[]>;
    djMode: "autopilot" | "manual";
    stageMode: StageMode;
    techMode: boolean;
    send: (payload: string) => void;
    reconnect: () => void;
    onStageMode: (mode: StageMode) => void;
  } = $props();

  let selectedId = $state<number | null>(null);
  let level = $state("safe");
  let pitchA = $state(0);
  let pitchB = $state(0);
  let deckBPlaying = $state(false);
  let crossfader = $state(20);
  let eqA = $state({ hi: 50, mid: 50, low: 50 });
  let eqB = $state({ hi: 50, mid: 50, low: 50 });
  let volA = $state(100);
  let volB = $state(85);
  let markOpen = $state(false);
  let markNote = $state("");
  let lastMarkedAt = $state("");

  const selected = $derived(rig?.fixtures.find((fixture) => fixture.id === selectedId) ?? null);
  const positionLabel = $derived(formatPosition(monitor.positionMs));
  const durationLabel = $derived(formatPosition(monitor.durationMs));
  const connected = $derived(monitor.connection === "open");
  const playingA = $derived(monitor.transport === "playing");

  const baseBpm = $derived.by(() => {
    for (let i = monitor.events.length - 1; i >= 0; i -= 1) {
      const candidate = monitor.events[i].data.bpm;
      if (monitor.events[i].type === "beat" && typeof candidate === "number") {
        return candidate;
      }
    }
    return 128;
  });

  const effectiveBpmA = $derived(baseBpm * (1 + pitchA / 100));
  const effectiveBpmB = $derived(baseBpm * (1 + pitchB / 100));

  const latestEvent = $derived(monitor.events.at(-1) ?? null);

  const statusText = $derived.by(() => {
    const translate = $_;
    if (monitor.connection === "connecting") {
      return translate("status.connecting", { values: { url: monitor.url } });
    }
    if (monitor.connection === "closed") {
      return translate("status.closed", { values: { url: monitor.url } });
    }
    const engine = monitor.engineLabel === "" ? translate("status.engine") : monitor.engineLabel;
    const ready = monitor.ready ? translate("status.ready") : translate("status.notReady");
    return translate("status.open", { values: { engine, ready } });
  });

  function numberFrom(event: Event): number {
    const target = event.currentTarget;
    if (target instanceof HTMLInputElement || target instanceof HTMLSelectElement) {
      return Number(target.value);
    }
    return 0;
  }

  function onSeek(event: Event): void {
    const target = event.currentTarget;
    if (!(target instanceof HTMLInputElement)) {
      return;
    }
    send(seekCommand(Number(target.value)));
  }

  function seekTo(ms: number): void {
    if (!connected || monitor.durationMs <= 0) {
      return;
    }
    const clamped = Math.min(monitor.durationMs, Math.max(0, ms));
    send(seekCommand(clamped));
  }

  function nudgeDeckA(deltaMs: number): void {
    if (connected && monitor.durationMs > 0) {
      seekTo(monitor.positionMs + deltaMs);
    }
  }

  function selectLevel(next: string): void {
    level = next;
    send(levelCommand(next));
  }

  function submitMark(): void {
    send(markCommand(markNote.trim()));
    lastMarkedAt = positionLabel;
    markNote = "";
    markOpen = false;
  }

  function onKeydown(event: KeyboardEvent): void {
    if (!connected || event.ctrlKey || event.metaKey || event.altKey) {
      return;
    }
    const target = event.target;
    if (
      target instanceof HTMLInputElement ||
      target instanceof HTMLTextAreaElement ||
      target instanceof HTMLSelectElement
    ) {
      return;
    }
    if (event.key === "m" || event.key === "M") {
      event.preventDefault();
      if (markOpen) {
        submitMark();
      } else {
        markOpen = true;
      }
    }
  }

  function moveFixture(id: number, x: number, y: number, z: number): void {
    if (rig === null) {
      send(rigUpdate(id, { x, y, z }));
      return;
    }
    const fixture = rig.fixtures.find((item) => item.id === id);
    if (fixture === undefined) {
      send(rigUpdate(id, { x, y, z }));
      return;
    }
    const kind = rig.library.find((item) => item.key === fixture.profile_key)?.fixture_class ?? "";
    const orient = autoOrientPlacement(x, y, z, rig.venue, kind);
    send(rigUpdate(id, { x, y, z, hanging: orient.hanging, rx: orient.rx, ry: orient.ry, rz: orient.rz }));
  }

  function rowKey(event: TimelineEvent): string {
    const bars = event.data.bars;
    const extra = typeof bars === "number" ? String(bars) : "";
    return `${event.type}-${event.t_ms}-${extra}`;
  }
</script>

<svelte:window onkeydown={onKeydown} />

<div class="booth">
  {#if stageMode === "docked"}
    <section class="docked-stage nl-panel">
      <div class="docked-head">
        <div class="docked-title">
          <span class="dot cyan-dot"></span>
          <strong>{$_("show.previewTitle")}</strong>
          <span class="muted">{$_("show.orbit")}</span>
        </div>
        <div class="docked-actions">
          <button type="button" onclick={() => onStageMode("popout")}>{$_("stage.popout")}</button>
          <button type="button" onclick={() => onStageMode("off")}>{$_("stage.off")}</button>
        </div>
      </div>
      <StageView
        {rig}
        {frames}
        {selectedId}
        onSelect={(id) => (selectedId = id)}
        onMove={moveFixture}
      />
      {#if selected}
        <div class="nudge">
          <strong>{selected.label}</strong>
          <span class="muted">{$_("planner.drag")}</span>
          <div class="xyz">
            <input aria-label="x" type="number" step="0.1" value={selected.placement.x} onchange={(event) => moveFixture(selected.id, numberFrom(event), selected.placement.y, selected.placement.z)} />
            <input aria-label="y" type="number" step="0.1" value={selected.placement.y} onchange={(event) => moveFixture(selected.id, selected.placement.x, numberFrom(event), selected.placement.z)} />
            <input aria-label="z" type="number" step="0.1" value={selected.placement.z} onchange={(event) => moveFixture(selected.id, selected.placement.x, selected.placement.y, numberFrom(event))} />
          </div>
        </div>
      {/if}
    </section>
  {/if}

  <ParallelWaveforms {monitor} {deckBPlaying} onSeek={seekTo} />

  <div class="status-strip nl-inset">
    <span class="status-text">{statusText}</span>
    <span class="transport mono" aria-live="polite">
      {$_("show.transportLine", {
        values: { transport: monitor.transport, position: positionLabel, duration: durationLabel },
      })}
      {#if monitor.backend} · {monitor.backend}{/if}
      {#if monitor.trackId} · {monitor.trackId}{/if}
    </span>
    {#if latestEvent !== null}
      <span class="latest-beat mono">{eventSummary(latestEvent)}</span>
    {/if}
    <div class="strip-actions">
      {#if markOpen}
        <form
          class="mark-form"
          onsubmit={(event) => {
            event.preventDefault();
            submitMark();
          }}
        >
          <input
            aria-label={$_("show.markNote")}
            placeholder={$_("show.markPlaceholder")}
            bind:value={markNote}
            onkeydown={(event) => {
              if (event.key === "Escape") {
                markOpen = false;
              }
            }}
          />
          <button type="submit" class="mini-btn nl-btn-amber">{$_("show.markSave")}</button>
        </form>
      {:else}
        <button
          type="button"
          class="mini-btn"
          disabled={!connected}
          title={$_("show.markHint")}
          onclick={() => (markOpen = true)}
        >{$_("show.mark")}</button>
      {/if}
      {#if lastMarkedAt}
        <span class="marked-pill mono">{$_("show.markedAt", { values: { time: lastMarkedAt } })}</span>
      {/if}
      <button type="button" class="mini-btn" onclick={reconnect} disabled={monitor.connection === "connecting"}>
        {$_("show.reconnect")}
      </button>
    </div>
  </div>

  {#if monitor.lastError}
    <p class="error" role="alert">{monitor.lastError}</p>
  {/if}

  {#if djMode === "manual"}
    <section class="manual-grid" aria-label={$_("dj.manualLabel")}>
      <!-- DECK A -->
      <article class="deck deck-a nl-panel">
        <header class="deck-head">
          <span class="deck-tag tag-a mono">DECK A</span>
          <span class="deck-track">{monitor.trackId || $_("dj.noTrackShort")}</span>
          <span class="deck-bpm mono cyan">
            {effectiveBpmA.toFixed(1)}
            <small class="muted">{pitchA >= 0 ? "+" : ""}{pitchA.toFixed(1)}%</small>
          </span>
        </header>

        <div class="platter-row">
          <JogWheel
            accent="#22d3ee"
            playing={playingA}
            bpm={effectiveBpmA}
            label="DECK A"
            pitchPercent={pitchA}
            onNudge={nudgeDeckA}
          />
          <label class="pitch-box">
            <span class="mono muted">+8%</span>
            <input
              type="range"
              min="-8"
              max="8"
              step="0.1"
              value={pitchA}
              aria-label={$_("dj.pitchA")}
              oninput={(event) => (pitchA = numberFrom(event))}
            />
            <span class="mono muted">-8%</span>
            <span class="pitch-title">{$_("dj.tempo")}</span>
          </label>
        </div>

        <div class="cue-row mono">
          <button type="button" disabled={!connected || monitor.durationMs === 0} onclick={() => seekTo(0)}>1 · Intro</button>
          <button type="button" disabled={!connected || monitor.durationMs === 0} onclick={() => seekTo(monitor.durationMs * 0.25)}>2 · Build</button>
          <button type="button" disabled={!connected || monitor.durationMs === 0} onclick={() => seekTo(monitor.durationMs * 0.5)}>3 · Drop</button>
          <button type="button" disabled={!connected || monitor.durationMs === 0} onclick={() => seekTo(monitor.durationMs * 0.75)}>4 · Outro</button>
        </div>

        <div class="transport-row">
          <button type="button" class:nl-btn-cyan={playingA} onclick={() => send(playCommand())} disabled={!connected}>{$_("show.play")}</button>
          <button type="button" onclick={() => send(pauseCommand())} disabled={!connected}>{$_("show.pause")}</button>
          <button type="button" disabled={!connected} onclick={() => seekTo(0)}>CUE</button>
          <button type="button" class="nl-btn-emerald" disabled={!connected} onclick={() => (pitchA = 0)}>SYNC</button>
        </div>

        <label class="seek-row">
          <span>{$_("show.seek")}</span>
          <input
            type="range"
            min="0"
            max={monitor.durationMs}
            value={monitor.positionMs}
            disabled={!connected || monitor.durationMs === 0}
            onchange={onSeek}
          />
        </label>
      </article>

      <!-- CENTER 2-CHANNEL MIXER -->
      <article class="mixer nl-panel" aria-label={$_("dj.mixer")}>
        <header class="mixer-head">{$_("dj.mixer")}</header>
        <div class="eq-columns">
          <div class="eq-strip">
            <span class="mono cyan">A</span>
            <label>HI <input type="range" min="0" max="100" value={eqA.hi} oninput={(e) => (eqA = { ...eqA, hi: numberFrom(e) })} /></label>
            <label>MID <input type="range" min="0" max="100" value={eqA.mid} oninput={(e) => (eqA = { ...eqA, mid: numberFrom(e) })} /></label>
            <label>LOW <input type="range" min="0" max="100" value={eqA.low} oninput={(e) => (eqA = { ...eqA, low: numberFrom(e) })} /></label>
            <label>VOL <input type="range" min="0" max="100" value={volA} oninput={(e) => (volA = numberFrom(e))} /></label>
          </div>
          <div class="eq-strip">
            <span class="mono violet">B</span>
            <label>HI <input type="range" min="0" max="100" value={eqB.hi} oninput={(e) => (eqB = { ...eqB, hi: numberFrom(e) })} /></label>
            <label>MID <input type="range" min="0" max="100" value={eqB.mid} oninput={(e) => (eqB = { ...eqB, mid: numberFrom(e) })} /></label>
            <label>LOW <input type="range" min="0" max="100" value={eqB.low} oninput={(e) => (eqB = { ...eqB, low: numberFrom(e) })} /></label>
            <label>VOL <input type="range" min="0" max="100" value={volB} oninput={(e) => (volB = numberFrom(e))} /></label>
          </div>
        </div>
        <div class="crossfader-box nl-inset">
          <div class="xf-labels mono">
            <span class="cyan">A</span>
            <span>{$_("dj.crossfader")}</span>
            <span class="violet">B</span>
          </div>
          <input
            type="range"
            min="0"
            max="100"
            value={crossfader}
            aria-label={$_("dj.crossfader")}
            oninput={(event) => (crossfader = numberFrom(event))}
          />
        </div>
        <button type="button" class="nl-btn-violet go-next-btn" onclick={() => send(goNextCommand())} disabled={!connected}>
          {$_("show.goNext")}
        </button>
      </article>

      <!-- DECK B -->
      <article class="deck deck-b nl-panel">
        <header class="deck-head">
          <span class="deck-tag tag-b mono">DECK B</span>
          <span class="deck-track">{$_("show.nextTitle")}</span>
          <span class="deck-bpm mono violet">
            {effectiveBpmB.toFixed(1)}
            <small class="muted">{pitchB >= 0 ? "+" : ""}{pitchB.toFixed(1)}%</small>
          </span>
        </header>

        <div class="platter-row">
          <label class="pitch-box">
            <span class="mono muted">+8%</span>
            <input
              type="range"
              min="-8"
              max="8"
              step="0.1"
              value={pitchB}
              aria-label={$_("dj.pitchB")}
              oninput={(event) => (pitchB = numberFrom(event))}
            />
            <span class="mono muted">-8%</span>
            <span class="pitch-title">{$_("dj.tempo")}</span>
          </label>
          <JogWheel
            accent="#a855f7"
            playing={deckBPlaying}
            bpm={effectiveBpmB}
            label="DECK B"
            pitchPercent={pitchB}
          />
        </div>

        <div class="cue-row mono">
          <button type="button" disabled={!connected}>1 · Mix In</button>
          <button type="button" disabled={!connected}>2 · Build</button>
          <button type="button" disabled={!connected}>3 · Drop</button>
          <button type="button" disabled={!connected}>4 · Outro</button>
        </div>

        <div class="transport-row">
          <button type="button" class:nl-btn-violet={deckBPlaying} onclick={() => (deckBPlaying = !deckBPlaying)} disabled={!connected}>
            {deckBPlaying ? $_("dj.pauseB") : $_("dj.playB")}
          </button>
          <button type="button" disabled={!connected} onclick={() => (deckBPlaying = false)}>CUE B</button>
          <button type="button" class="nl-btn-emerald" disabled={!connected} onclick={() => (pitchB = pitchA)}>SYNC B</button>
        </div>

        <p class="deck-note">{$_("dj.deckBNote")}</p>
      </article>
    </section>
  {:else}
    <!-- AUTOPILOT CONSOLE -->
    <section class="auto-grid" aria-label={$_("dj.autopilotLabel")}>
      <article class="auto-main nl-panel">
        <header class="auto-head">
          <div class="auto-badge mono">{$_("dj.autopilotBadge")}</div>
          <div class="auto-transport">
            <button type="button" class:nl-btn-cyan={playingA} onclick={() => send(playCommand())} disabled={!connected}>{$_("show.play")}</button>
            <button type="button" onclick={() => send(pauseCommand())} disabled={!connected}>{$_("show.pause")}</button>
            <button type="button" class="nl-btn-violet" onclick={() => send(goNextCommand())} disabled={!connected}>{$_("show.goNext")}</button>
          </div>
        </header>

        <div class="flow-cards">
          <div class="flow-card nl-inset card-a">
            <div class="flow-tag mono cyan">{$_("show.nowPlaying")} · DECK A</div>
            <div class="flow-title">{monitor.trackId || $_("show.noTrack")}</div>
            <div class="flow-meta mono">{positionLabel} / {durationLabel}</div>
          </div>

          <div class="flow-bridge nl-inset">
            <div class="bridge-title">{$_("show.level")}</div>
            <select
              aria-label={$_("show.level")}
              disabled={!connected}
              value={level}
              onchange={(event) => {
                const target = event.currentTarget;
                if (target instanceof HTMLSelectElement) {
                  selectLevel(target.value);
                }
              }}
            >
              <option value="safe">{$_("show.safe")}</option>
              <option value="steered">{$_("show.steered")}</option>
              <option value="exploratory">{$_("show.exploratory")}</option>
              <option value="manual">{$_("show.manual")}</option>
            </select>
          </div>

          <div class="flow-card nl-inset card-b">
            <div class="flow-tag mono violet">{$_("show.nextTitle")} · DECK B</div>
            <div class="flow-title muted">{$_("show.nextEmpty")}</div>
          </div>
        </div>

        <label class="seek-row">
          <span>{$_("show.seek")}</span>
          <input
            type="range"
            min="0"
            max={monitor.durationMs}
            value={monitor.positionMs}
            disabled={!connected || monitor.durationMs === 0}
            onchange={onSeek}
          />
        </label>
      </article>

      <aside class="auto-side nl-panel">
        <h3>{$_("dj.directorSummary")}</h3>
        <div class="summary-rows">
          <div class="nl-inset summary-row">
            <span class="muted">{$_("dj.activeScene")}</span>
            <strong class="mono cyan">{monitor.previewScene || "Auto"}</strong>
          </div>
          <div class="nl-inset summary-row">
            <span class="muted">{$_("show.strobeLimit")}</span>
            <strong class="mono">≤{monitor.controls.strobeHz} Hz</strong>
          </div>
          <div class="nl-inset summary-row">
            <span class="muted">{$_("dj.failsafe")}</span>
            <strong class="mono emerald">2.5s → 18%</strong>
          </div>
        </div>
        <button type="button" class="nl-btn-cyan" onclick={() => onStageMode(stageMode === "off" ? "docked" : "popout")}>
          {stageMode === "off" ? $_("dj.openStageDocked") : $_("stage.popout")}
        </button>
      </aside>
    </section>
  {/if}

  <DjLightBar {monitor} {rig} {send} />

  {#if techMode}
    <section class="tech-events nl-panel">
      <h3>{$_("show.events")}</h3>
      {#if monitor.events.length === 0}
        <p class="muted">{$_("show.none")}</p>
      {:else}
        <div class="events">
          <table>
            <caption>{$_("show.caption")}</caption>
            <thead>
              <tr>
                <th>{$_("show.time")}</th>
                <th>{$_("show.type")}</th>
                <th>{$_("show.detail")}</th>
              </tr>
            </thead>
            <tbody>
              {#each monitor.events as event (rowKey(event))}
                <tr>
                  <td class="mono">{formatPosition(event.t_ms)}</td>
                  <td class="mono">{event.type}</td>
                  <td>{eventSummary(event)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    </section>
  {/if}
</div>

<style>
  .booth {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .docked-stage {
    overflow: hidden;
    padding: 0.65rem 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .docked-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.82rem;
  }

  .docked-title {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem;
  }

  .docked-actions {
    display: flex;
    gap: 0.35rem;
  }

  .dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 999px;
    display: inline-block;
  }

  .cyan-dot {
    background: var(--nl-cyan);
  }

  .nudge {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.82rem;
  }

  .xyz {
    display: flex;
    gap: 0.35rem;
  }

  .xyz input {
    width: 4.8rem;
    padding: 0.25rem 0.4rem;
  }

  .status-strip {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem 0.85rem;
    padding: 0.45rem 0.75rem;
    font-size: 0.8rem;
  }

  .status-text {
    color: var(--nl-muted);
  }

  .transport {
    color: var(--nl-text);
  }

  .latest-beat {
    color: var(--nl-cyan);
    font-weight: 600;
  }

  .mini-btn {
    padding: 0.22rem 0.55rem;
    font-size: 0.78rem;
  }

  .strip-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
  }

  .mark-form {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
  }

  .mark-form input {
    padding: 0.2rem 0.45rem;
    font-size: 0.78rem;
    width: 14rem;
  }

  .marked-pill {
    font-size: 0.75rem;
    color: #fcd34d;
  }

  .error {
    margin: 0;
    padding: 0.5rem 0.75rem;
    border-radius: var(--nl-radius-md);
    background: rgba(239, 68, 68, 0.14);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: #fecaca;
    font-size: 0.85rem;
  }

  .manual-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.35fr) minmax(13rem, 0.85fr) minmax(0, 1.35fr);
    gap: 0.75rem;
    align-items: stretch;
  }

  .deck {
    padding: 0.8rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 0.65rem;
  }

  .deck-a {
    border-top: 2px solid rgba(34, 211, 238, 0.7);
  }

  .deck-b {
    border-top: 2px solid rgba(168, 85, 247, 0.7);
  }

  .deck-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    font-size: 0.84rem;
  }

  .deck-tag {
    padding: 0.14rem 0.48rem;
    border-radius: 0.35rem;
    font-weight: 700;
    font-size: 0.75rem;
  }

  .tag-a {
    background: rgba(34, 211, 238, 0.18);
    color: var(--nl-cyan);
  }

  .tag-b {
    background: rgba(168, 85, 247, 0.2);
    color: #d8b4fe;
  }

  .deck-track {
    font-weight: 600;
    flex: 1;
    min-width: 0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .deck-bpm {
    font-weight: 700;
    display: flex;
    align-items: baseline;
    gap: 0.3rem;
  }

  .platter-row {
    display: flex;
    align-items: center;
    justify-content: space-around;
    gap: 0.75rem;
    padding: 0.25rem 0;
  }

  .pitch-box {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.75rem;
    min-width: 6.5rem;
  }

  .pitch-box input {
    width: 6.2rem;
  }

  .pitch-title {
    color: var(--nl-muted);
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }

  .cue-row {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.35rem;
  }

  .cue-row button {
    font-size: 0.74rem;
    padding: 0.35rem 0.25rem;
  }

  .transport-row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(4.2rem, 1fr));
    gap: 0.4rem;
  }

  .transport-row button {
    font-weight: 650;
    font-size: 0.82rem;
    padding: 0.5rem 0.4rem;
  }

  .seek-row {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    font-size: 0.78rem;
    color: var(--nl-muted);
  }

  .seek-row input {
    flex: 1;
  }

  .deck-note {
    margin: 0;
    font-size: 0.76rem;
    color: var(--nl-muted);
  }

  .mixer {
    padding: 0.8rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 0.65rem;
  }

  .mixer-head {
    text-align: center;
    font-size: 0.76rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--nl-muted);
    font-weight: 650;
  }

  .eq-columns {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.6rem;
  }

  .eq-strip {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
    font-size: 0.74rem;
    color: var(--nl-muted);
  }

  .eq-strip label {
    display: flex;
    flex-direction: column;
    gap: 0.18rem;
  }

  .eq-strip input {
    width: 100%;
  }

  .crossfader-box {
    padding: 0.5rem 0.6rem;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
  }

  .xf-labels {
    display: flex;
    justify-content: space-between;
    font-size: 0.74rem;
    color: var(--nl-muted);
  }

  .crossfader-box input {
    width: 100%;
  }

  .go-next-btn {
    width: 100%;
    font-weight: 650;
    font-size: 0.82rem;
  }

  .auto-grid {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(15rem, 1fr);
    gap: 0.75rem;
  }

  .auto-main {
    padding: 0.85rem;
    border-top: 2px solid rgba(16, 185, 129, 0.7);
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .auto-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
  }

  .auto-badge {
    padding: 0.2rem 0.6rem;
    border-radius: 0.45rem;
    background: rgba(16, 185, 129, 0.16);
    border: 1px solid rgba(16, 185, 129, 0.4);
    color: #6ee7b7;
    font-size: 0.78rem;
    font-weight: 700;
  }

  .auto-transport {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
  }

  .flow-cards {
    display: grid;
    grid-template-columns: minmax(0, 1.2fr) minmax(9rem, 0.8fr) minmax(0, 1.2fr);
    gap: 0.6rem;
    align-items: stretch;
  }

  .flow-card {
    padding: 0.65rem 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
  }

  .card-a {
    border-left: 3px solid var(--nl-cyan);
  }

  .card-b {
    border-left: 3px solid var(--nl-violet);
  }

  .flow-tag {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
  }

  .flow-title {
    font-size: 0.92rem;
    font-weight: 600;
  }

  .flow-meta {
    font-size: 0.78rem;
    color: var(--nl-muted);
  }

  .flow-bridge {
    padding: 0.6rem;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 0.35rem;
    font-size: 0.78rem;
  }

  .bridge-title {
    color: var(--nl-amber);
    font-weight: 600;
  }

  .flow-bridge select {
    padding: 0.3rem 0.45rem;
  }

  .auto-side {
    padding: 0.85rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 0.65rem;
  }

  .auto-side h3,
  .tech-events h3 {
    margin: 0;
    font-size: 0.8rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--nl-muted);
  }

  .summary-rows {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }

  .summary-row {
    padding: 0.45rem 0.65rem;
    display: flex;
    justify-content: space-between;
    font-size: 0.8rem;
  }

  .tech-events {
    padding: 0.8rem;
    border-color: rgba(245, 158, 11, 0.38);
  }

  .events {
    max-height: 15rem;
    overflow-y: auto;
    margin-top: 0.5rem;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
  }

  caption {
    text-align: left;
    color: var(--nl-muted);
    margin-bottom: 0.35rem;
  }

  th,
  td {
    text-align: left;
    padding: 0.25rem 0.5rem;
    border-bottom: 1px solid var(--nl-border);
  }

  .cyan {
    color: var(--nl-cyan);
  }

  .violet {
    color: #d8b4fe;
  }

  .emerald {
    color: #6ee7b7;
  }

  .muted {
    color: var(--nl-muted);
  }

  @media (max-width: 68rem) {
    .manual-grid,
    .auto-grid,
    .flow-cards {
      grid-template-columns: 1fr;
    }
  }
</style>
