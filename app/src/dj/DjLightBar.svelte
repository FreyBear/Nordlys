<script lang="ts">
  import { onDestroy } from "svelte";
  import { _ } from "svelte-i18n";
  import { controlCommand, holdCommand } from "../controls";
  import type { MonitorState } from "../monitor";
  import type { RigDocument } from "../planner/preview";
  import { rigHasSmoke } from "../stageWindow";

  let {
    monitor,
    rig,
    send,
  }: {
    monitor: MonitorState;
    rig: RigDocument | null;
    send: (payload: string) => void;
  } = $props();

  const repeats = new Map<string, number>();
  const connected = $derived(monitor.connection === "open");
  const hasSmoke = $derived(rigHasSmoke(rig));
  const colors = ["birthday", "sponsor", "warm", "cool", "white", "theme"];

  const momentary = $derived([
    { name: "black", label: $_("show.black"), down: monitor.controls.black, tone: "red" },
    { name: "punch", label: $_("show.punch"), down: monitor.controls.punch, tone: "white" },
    { name: "blitz", label: $_("show.blitz"), down: monitor.controls.blitz, tone: "cyan" },
    { name: "buildup", label: $_("show.buildup"), down: monitor.controls.buildup, tone: "amber" },
  ]);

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
</script>

<section class="light-bar nl-panel" aria-label={$_("show.dj")}>
  <div class="bar-header">
    <div class="bar-title">
      <h2>{$_("show.dj")}</h2>
      {#if monitor.previewScene}
        <span class="scene-pill mono">{$_("show.scene", { values: { scene: monitor.previewScene } })}</span>
      {/if}
      {#if monitor.controls.tapBpm}
        <span class="scene-pill mono">{$_("show.tapBpm", { values: { bpm: monitor.controls.tapBpm.toFixed(1) } })}</span>
      {/if}
      {#if monitor.controls.black}
        <span class="blackout-pill" role="status">{$_("show.blackoutBanner")}</span>
      {/if}
    </div>
    <div class="bar-meta">
      <label class="strobe-select">
        <span>{$_("show.strobeLimit")}</span>
        <select
          disabled={!connected}
          value={String(monitor.controls.strobeHz)}
          onchange={(event) => send(controlCommand("strobe_limit", { value: numberFrom(event) }))}
        >
          <option value="10">{$_("show.strobe10")}</option>
          <option value="3">{$_("show.strobe3")}</option>
        </select>
      </label>
      <div class="colors" role="group" aria-label={$_("dj.colors")}>
        {#each colors as preset (preset)}
          <button
            type="button"
            class="chip"
            class:nl-btn-cyan={monitor.controls.colorPreset === preset}
            disabled={!connected}
            onclick={() => send(controlCommand("color_preset", { preset }))}
          >{$_(`color.${preset}`)}</button>
        {/each}
      </div>
    </div>
  </div>

  <div class="deck-grid">
    <div class="faders">
      <label class="fader nl-inset">
        <span class="fader-top">
          <span>{$_("show.master")}</span>
          <strong class="mono cyan">{Math.round(monitor.controls.master * 100)}%</strong>
        </span>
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
      <label class="fader nl-inset">
        <span class="fader-top">
          <span>{$_("show.energy")}</span>
          <strong class="mono violet">{Math.round(monitor.controls.energy * 100)}%</strong>
        </span>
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
    </div>

    <div class="momentary">
      {#each momentary as pad (pad.name)}
        <button
          type="button"
          class="pad tone-{pad.tone}"
          class:nl-btn-red={pad.down && pad.tone === "red"}
          class:nl-btn-cyan={pad.down && (pad.tone === "cyan" || pad.tone === "white")}
          class:nl-btn-amber={pad.down && pad.tone === "amber"}
          disabled={!connected}
          onpointerdown={(event) => press(pad.name, event, true)}
          onpointerup={(event) => press(pad.name, event, false)}
          onpointerleave={() => release(pad.name)}
          onpointercancel={() => release(pad.name)}
        >{pad.label}</button>
      {/each}
    </div>

    <div class="utilities">
      <button
        type="button"
        class:nl-btn-amber={monitor.controls.hold}
        disabled={!connected}
        onclick={() => send(controlCommand("hold", { active: !monitor.controls.hold }))}
      >{$_("show.hold")}</button>
      <button
        type="button"
        disabled={!connected}
        onclick={() => send(controlCommand("next_scene"))}
      >{$_("show.nextScene")}</button>
      <button
        type="button"
        disabled={!connected}
        onclick={() => send(controlCommand("tap_tempo"))}
      >{$_("show.tap")}</button>
      {#if hasSmoke}
        <button
          type="button"
          class:nl-btn-cyan={monitor.controls.smoke}
          disabled={!connected}
          onclick={() => send(controlCommand("smoke"))}
        >{$_("show.smoke")}</button>
      {/if}
      <button
        type="button"
        class:nl-btn-cyan={monitor.controls.houseLight}
        disabled={!connected}
        onclick={() => send(controlCommand("house_light", { active: !monitor.controls.houseLight }))}
      >{$_("show.house")}</button>
    </div>
  </div>
</section>

<style>
  .light-bar {
    padding: 0.75rem 0.85rem;
    display: flex;
    flex-direction: column;
    gap: 0.65rem;
  }

  .bar-header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.6rem;
  }

  .bar-title {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
  }

  h2 {
    margin: 0;
    font-size: 0.8rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--nl-muted);
  }

  .scene-pill {
    font-size: 0.78rem;
    padding: 0.14rem 0.5rem;
    border-radius: 0.4rem;
    background: rgba(34, 211, 238, 0.12);
    border: 1px solid rgba(34, 211, 238, 0.3);
    color: #a5f3fc;
  }

  .blackout-pill {
    font-size: 0.78rem;
    font-weight: 700;
    padding: 0.15rem 0.55rem;
    border-radius: 0.4rem;
    background: var(--nl-red);
    color: #fff;
    letter-spacing: 0.04em;
  }

  .bar-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.55rem;
  }

  .strobe-select {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.8rem;
    color: var(--nl-muted);
  }

  .strobe-select select {
    padding: 0.22rem 0.45rem;
    font-size: 0.8rem;
  }

  .colors {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem;
  }

  .chip {
    padding: 0.22rem 0.52rem;
    font-size: 0.78rem;
    text-transform: capitalize;
  }

  .deck-grid {
    display: grid;
    grid-template-columns: minmax(14rem, 1.1fr) minmax(16rem, 1.5fr) minmax(14rem, 1.3fr);
    gap: 0.65rem;
    align-items: stretch;
  }

  .faders {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.5rem;
  }

  .fader {
    padding: 0.45rem 0.6rem;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 0.35rem;
    font-size: 0.8rem;
  }

  .fader-top {
    display: flex;
    justify-content: space-between;
    color: var(--nl-muted);
  }

  .cyan {
    color: var(--nl-cyan);
  }

  .violet {
    color: #d8b4fe;
  }

  .momentary {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.45rem;
  }

  .pad {
    user-select: none;
    touch-action: none;
    font-weight: 700;
    font-size: 0.82rem;
    padding: 0.65rem 0.4rem;
  }

  .tone-red {
    border-color: rgba(239, 68, 68, 0.42);
    color: #fca5a5;
  }

  .tone-white {
    border-color: rgba(226, 232, 240, 0.32);
    color: #f8fafc;
  }

  .tone-cyan {
    border-color: rgba(34, 211, 238, 0.42);
    color: #67e8f9;
  }

  .tone-amber {
    border-color: rgba(245, 158, 11, 0.42);
    color: #fcd34d;
  }

  .utilities {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    align-items: stretch;
  }

  .utilities button {
    flex: 1 1 5rem;
    font-size: 0.8rem;
    font-weight: 500;
  }

  @media (max-width: 68rem) {
    .deck-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
