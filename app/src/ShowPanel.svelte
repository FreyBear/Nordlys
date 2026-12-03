<script lang="ts">
  import { onDestroy } from "svelte";
  import { _ } from "svelte-i18n";
  import { controlCommand, holdCommand } from "./controls";
  import {
    eventSummary,
    formatPosition,
    goNextCommand,
    levelCommand,
    pauseCommand,
    playCommand,
    seekCommand,
    type MonitorState,
    type TimelineEvent,
  } from "./monitor";
  import type { RigDocument } from "./planner/preview";
  import StageView from "./planner/StageView.svelte";
  import { rigUpdate } from "./planner/state";

  let {
    monitor,
    rig,
    frames,
    send,
    reconnect,
  }: {
    monitor: MonitorState;
    rig: RigDocument | null;
    frames: Record<number, number[]>;
    send: (payload: string) => void;
    reconnect: () => void;
  } = $props();

  let selectedId = $state<number | null>(null);
  const selected = $derived(rig?.fixtures.find((fixture) => fixture.id === selectedId) ?? null);

  const repeats = new Map<string, number>();
  const positionLabel = $derived(formatPosition(monitor.positionMs));
  const durationLabel = $derived(formatPosition(monitor.durationMs));
  const connected = $derived(monitor.connection === "open");
  const colors = ["birthday", "sponsor", "warm", "cool", "white", "theme"];
  const momentary = $derived([
    { name: "black", label: $_("show.black"), down: monitor.controls.black },
    { name: "punch", label: $_("show.punch"), down: monitor.controls.punch },
    { name: "blitz", label: $_("show.blitz"), down: monitor.controls.blitz },
    { name: "buildup", label: $_("show.buildup"), down: monitor.controls.buildup },
  ]);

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

  $effect(() => {
    if (!connected) {
      stopRepeats();
    }
  });

  onDestroy(() => {
    for (const name of repeats.keys()) {
      send(holdCommand(name, false));
    }
    stopRepeats();
  });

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
</script>

<div class="layout">
  <section class="picture">
    <h2>{$_("show.previewTitle")}</h2>
    <StageView
      {rig}
      {frames}
      {selectedId}
      onSelect={(id) => (selectedId = id)}
      onMove={(id, x, y, z) => send(rigUpdate(id, { x, y, z }))}
    />
    <p class="orbit">{$_("show.orbit")}</p>
    {#if selected}
      <div class="nudge">
        <strong>{selected.label}</strong>
        <span>{$_("planner.drag")}</span>
        <div class="xyz">
          <input aria-label="x" type="number" step="0.1" value={selected.placement.x} onchange={(event) => send(rigUpdate(selected.id, { x: numberFrom(event) }))} />
          <input aria-label="y" type="number" step="0.1" value={selected.placement.y} onchange={(event) => send(rigUpdate(selected.id, { y: numberFrom(event) }))} />
          <input aria-label="z" type="number" step="0.1" value={selected.placement.z} onchange={(event) => send(rigUpdate(selected.id, { z: numberFrom(event) }))} />
        </div>
      </div>
    {/if}
  </section>
  <section class="side">
<p class="status">{statusText}</p>
    <h2>{$_("show.nowPlaying")}</h2>
    {#if monitor.trackId}
      <p class="track">{monitor.trackId}</p>
    {:else}
      <p class="empty">{$_("show.noTrack")}</p>
    {/if}
<p class="transport" aria-live="polite">
  {$_("show.transportLine", {
    values: { transport: monitor.transport, position: positionLabel, duration: durationLabel },
  })}
  {#if monitor.backend}
    · {monitor.backend}
  {/if}
  {#if monitor.trackId}
    · {monitor.trackId}
  {/if}
</p>
{#if monitor.lastError}
  <p class="error" role="alert">{monitor.lastError}</p>
{/if}
<div class="controls">
  <button type="button" onclick={() => send(playCommand())} disabled={!connected}>{$_("show.play")}</button>
  <button type="button" onclick={() => send(pauseCommand())} disabled={!connected}>{$_("show.pause")}</button>
  <label>
    {$_("show.level")}
    <select
      disabled={!connected}
      onchange={(event) => {
        const target = event.currentTarget;
        if (target instanceof HTMLSelectElement) {
          send(levelCommand(target.value));
        }
      }}
    >
      <option value="safe">{$_("show.safe")}</option>
      <option value="steered">{$_("show.steered")}</option>
      <option value="exploratory">{$_("show.exploratory")}</option>
      <option value="manual">{$_("show.manual")}</option>
    </select>
  </label>
  <button type="button" onclick={() => send(goNextCommand())} disabled={!connected}>{$_("show.goNext")}</button>
  <button type="button" onclick={reconnect} disabled={monitor.connection === "connecting"}>{$_("show.reconnect")}</button>
  <label>
    {$_("show.seek")}
    <input
      type="range"
      min="0"
      max={monitor.durationMs}
      value={monitor.positionMs}
      disabled={!connected || monitor.durationMs === 0}
      onchange={onSeek}
    />
  </label>
</div>
{#if monitor.controls.black}
  <p class="blackout" role="status">{$_("show.blackoutBanner")}</p>
{/if}
<h2>{$_("show.dj")}</h2>
<div class="deck">
  <label>
    {$_("show.master")}
    <input
      type="range"
      min="0"
      max="1"
      step="0.01"
      value={monitor.controls.master}
      disabled={!connected}
      oninput={(event) => send(controlCommand("master", { value: numberFrom(event) }))}
    />
  </label>
  <label>
    {$_("show.energy")}
    <input
      type="range"
      min="0"
      max="1"
      step="0.01"
      value={monitor.controls.energy}
      disabled={!connected}
      oninput={(event) => send(controlCommand("energy", { value: numberFrom(event) }))}
    />
  </label>
  <label>
    {$_("show.strobeLimit")}
    <select
      disabled={!connected}
      value={String(monitor.controls.strobeHz)}
      onchange={(event) => send(controlCommand("strobe_limit", { value: numberFrom(event) }))}
    >
      <option value="10">{$_("show.strobe10")}</option>
      <option value="3">{$_("show.strobe3")}</option>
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
    <button type="button" class:down={monitor.controls.hold} disabled={!connected} onclick={() => send(controlCommand("hold", { active: !monitor.controls.hold }))}>{$_("show.hold")}</button>
    <button type="button" disabled={!connected} onclick={() => send(controlCommand("next_scene"))}>{$_("show.nextScene")}</button>
    <button type="button" disabled={!connected} onclick={() => send(controlCommand("tap_tempo"))}>{$_("show.tap")}</button>
    <button type="button" class:down={monitor.controls.smoke} disabled={!connected} onclick={() => send(controlCommand("smoke"))}>{$_("show.smoke")}</button>
    <button type="button" class:down={monitor.controls.houseLight} disabled={!connected} onclick={() => send(controlCommand("house_light", { active: !monitor.controls.houseLight }))}>{$_("show.house")}</button>
  </div>
  <div class="pads">
    {#each colors as preset (preset)}
      <button
        type="button"
        class:down={monitor.controls.colorPreset === preset}
        disabled={!connected}
        onclick={() => send(controlCommand("color_preset", { preset }))}
      >{$_(`color.${preset}`)}</button>
    {/each}
  </div>
  {#if monitor.controls.tapBpm}
    <p>{$_("show.tapBpm", { values: { bpm: monitor.controls.tapBpm.toFixed(1) } })}</p>
  {/if}
  {#if monitor.previewScene}
    <p>{$_("show.scene", { values: { scene: monitor.previewScene } })}</p>
  {/if}
    <h2>{$_("show.nextTitle")}</h2>
    <p class="empty">{$_("show.nextEmpty")}</p>
</div>
  </section>
</div>
<h2>{$_("show.events")}</h2>
{#if monitor.events.length === 0}
  <p>{$_("show.none")}</p>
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
            <td>{formatPosition(event.t_ms)}</td>
            <td>{event.type}</td>
            <td>{eventSummary(event)}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
{/if}

<style>
  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1.5fr) minmax(18rem, 26rem);
    gap: 1rem;
    align-items: start;
  }

  .picture,
  .side {
    min-width: 0;
  }

  .orbit,
  .empty {
    margin: 0.4rem 0 0;
    color: #b7c0d4;
  }

  .track {
    margin: 0.2rem 0 0.4rem;
    font-size: 1.05rem;
  }

  .nudge {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    margin-top: 0.6rem;
  }

  .xyz {
    display: flex;
    gap: 0.35rem;
  }

  .xyz input {
    width: 5rem;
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
  input,
  select {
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

  @media (max-width: 64rem) {
    .layout {
      grid-template-columns: 1fr;
    }
  }
</style>
