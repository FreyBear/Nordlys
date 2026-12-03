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

  let {
    state,
    send,
    reconnect,
  }: {
    state: MonitorState;
    send: (payload: string) => void;
    reconnect: () => void;
  } = $props();

  const repeats = new Map<string, number>();
  const positionLabel = $derived(formatPosition(state.positionMs));
  const durationLabel = $derived(formatPosition(state.durationMs));
  const connected = $derived(state.connection === "open");
  const colors = ["birthday", "sponsor", "warm", "cool", "white", "theme"];
  const momentary = $derived([
    { name: "black", label: $_("show.black"), down: state.controls.black },
    { name: "punch", label: $_("show.punch"), down: state.controls.punch },
    { name: "blitz", label: $_("show.blitz"), down: state.controls.blitz },
    { name: "buildup", label: $_("show.buildup"), down: state.controls.buildup },
  ]);

  const statusText = $derived.by(() => {
    const translate = $_;
    if (state.connection === "connecting") {
      return translate("status.connecting", { values: { url: state.url } });
    }
    if (state.connection === "closed") {
      return translate("status.closed", { values: { url: state.url } });
    }
    const engine = state.engineLabel === "" ? translate("status.engine") : state.engineLabel;
    const ready = state.ready ? translate("status.ready") : translate("status.notReady");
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

<p class="status">{statusText}</p>
<p class="transport" aria-live="polite">
  {$_("show.transportLine", {
    values: { transport: state.transport, position: positionLabel, duration: durationLabel },
  })}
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
  <button type="button" onclick={reconnect} disabled={state.connection === "connecting"}>{$_("show.reconnect")}</button>
  <label>
    {$_("show.seek")}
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
{#if state.controls.black}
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
      value={state.controls.master}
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
      value={state.controls.energy}
      disabled={!connected}
      oninput={(event) => send(controlCommand("energy", { value: numberFrom(event) }))}
    />
  </label>
  <label>
    {$_("show.strobeLimit")}
    <select
      disabled={!connected}
      value={String(state.controls.strobeHz)}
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
    <button type="button" class:down={state.controls.hold} disabled={!connected} onclick={() => send(controlCommand("hold", { active: !state.controls.hold }))}>{$_("show.hold")}</button>
    <button type="button" disabled={!connected} onclick={() => send(controlCommand("next_scene"))}>{$_("show.nextScene")}</button>
    <button type="button" disabled={!connected} onclick={() => send(controlCommand("tap_tempo"))}>{$_("show.tap")}</button>
    <button type="button" class:down={state.controls.smoke} disabled={!connected} onclick={() => send(controlCommand("smoke"))}>{$_("show.smoke")}</button>
    <button type="button" class:down={state.controls.houseLight} disabled={!connected} onclick={() => send(controlCommand("house_light", { active: !state.controls.houseLight }))}>{$_("show.house")}</button>
  </div>
  <div class="pads">
    {#each colors as preset (preset)}
      <button
        type="button"
        class:down={state.controls.colorPreset === preset}
        disabled={!connected}
        onclick={() => send(controlCommand("color_preset", { preset }))}
      >{$_(`color.${preset}`)}</button>
    {/each}
  </div>
  {#if state.controls.tapBpm}
    <p>{$_("show.tapBpm", { values: { bpm: state.controls.tapBpm.toFixed(1) } })}</p>
  {/if}
  {#if state.previewScene}
    <p>{$_("show.scene", { values: { scene: state.previewScene } })}</p>
  {/if}
</div>
<h2>{$_("show.events")}</h2>
{#if state.events.length === 0}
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

<style>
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
</style>
