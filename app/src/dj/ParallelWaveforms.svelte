<script lang="ts">
  import { onMount } from "svelte";
  import { _ } from "svelte-i18n";
  import type { MonitorState } from "../monitor";

  let {
    monitor,
    deckBPlaying = false,
    onSeek,
  }: {
    monitor: MonitorState;
    deckBPlaying?: boolean;
    onSeek?: (positionMs: number) => void;
  } = $props();

  let canvas = $state<HTMLCanvasElement | null>(null);

  const latestBeat = $derived.by(() => {
    for (let i = monitor.events.length - 1; i >= 0; i -= 1) {
      if (monitor.events[i].type === "beat") {
        return monitor.events[i];
      }
    }
    return null;
  });

  const nextDrop = $derived.by(() => {
    for (let i = monitor.events.length - 1; i >= 0; i -= 1) {
      if (monitor.events[i].type === "drop_in") {
        return monitor.events[i];
      }
    }
    return null;
  });

  const nextTransition = $derived.by(() => {
    for (let i = monitor.events.length - 1; i >= 0; i -= 1) {
      if (monitor.events[i].type === "transition_in") {
        return monitor.events[i];
      }
    }
    return null;
  });

  const bpm = $derived(
    typeof latestBeat?.data.bpm === "number" ? latestBeat.data.bpm : 120,
  );
  const dropBars = $derived(
    typeof nextDrop?.data.bars === "number" ? nextDrop.data.bars : null,
  );
  const transitionLabel = $derived(
    nextTransition !== null
      ? `${String(nextTransition.data.kind ?? "")} · ${String(nextTransition.data.seconds ?? "")}s`
      : "",
  );

  onMount(() => {
    const target = canvas;
    if (target === null) {
      return;
    }
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = target.getContext("2d");
    } catch {
      ctx = null;
    }
    if (ctx === null) {
      return;
    }
    const context = ctx;
    let frame = 0;

    function draw(now: number): void {
      const width = Math.max(target?.clientWidth ?? 600, 1);
      const height = Math.max(target?.clientHeight ?? 84, 1);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (target !== null && (target.width !== Math.round(width * dpr) || target.height !== Math.round(height * dpr))) {
        target.width = Math.round(width * dpr);
        target.height = Math.round(height * dpr);
      }
      context.setTransform(dpr, 0, 0, dpr, 0, 0);
      context.clearRect(0, 0, width, height);

      const t = now / 1000;
      const playingA = monitor.transport === "playing";
      const posSec = monitor.positionMs / 1000;
      const offsetA = playingA ? posSec * 48 + (t % 1) * 0.5 : posSec * 48;
      const offsetB = deckBPlaying ? t * 48 : 22;
      const playheadX = width * 0.36;

      // Center divider between Deck A and Deck B
      context.strokeStyle = "rgba(148, 163, 184, 0.16)";
      context.beginPath();
      context.moveTo(0, height / 2);
      context.lineTo(width, height / 2);
      context.stroke();

      // Beatgrid lines
      const beatPx = 30;
      for (let x = -((offsetA) % beatPx); x < width; x += beatPx) {
        const isBar = Math.round((x + offsetA) / beatPx) % 4 === 0;
        context.strokeStyle = isBar ? "rgba(255, 255, 255, 0.14)" : "rgba(148, 163, 184, 0.06)";
        context.beginPath();
        context.moveTo(x, 0);
        context.lineTo(x, height);
        context.stroke();
      }

      // Deck A waveform (Cyan, highlighting upcoming drop in Violet)
      const dropAheadPx = dropBars !== null ? Math.min(width - playheadX - 24, Math.max(48, dropBars * 24)) : null;
      for (let x = 0; x < width; x += 4) {
        const p = (x + offsetA) * 0.045;
        const amp = (0.24 + 0.68 * Math.abs(Math.sin(p) * Math.cos(p * 0.37))) * (height * 0.21);
        const past = x < playheadX;
        const inDrop = dropAheadPx !== null && x >= playheadX + dropAheadPx;
        context.fillStyle = past
          ? "rgba(34, 211, 238, 0.32)"
          : inDrop
            ? "rgba(168, 85, 247, 0.9)"
            : "rgba(34, 211, 238, 0.85)";
        context.fillRect(x, height * 0.25 - amp, 2.5, amp * 2);
      }

      // Deck B waveform (Violet)
      for (let x = 0; x < width; x += 4) {
        const p = (x + offsetB) * 0.05;
        const amp = (0.2 + 0.6 * Math.abs(Math.cos(p * 0.88) * Math.sin(p * 0.31))) * (height * 0.19);
        context.fillStyle = x > playheadX ? "rgba(168, 85, 247, 0.78)" : "rgba(168, 85, 247, 0.28)";
        context.fillRect(x, height * 0.75 - amp, 2.5, amp * 2);
      }

      // Playhead
      context.fillStyle = "#ffffff";
      context.fillRect(playheadX - 1, 0, 2, height);

      // Look-ahead drop marker
      if (dropAheadPx !== null) {
        const dx = playheadX + dropAheadPx;
        context.fillStyle = "#f59e0b";
        context.fillRect(dx - 1, 0, 2, height);
        context.font = "600 11px monospace";
        context.fillText("DROP", dx + 5, 12);
      }

      frame = requestAnimationFrame(draw);
    }

    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  });

  function onClick(event: MouseEvent): void {
    if (onSeek === undefined || monitor.durationMs <= 0 || canvas === null) {
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / (rect.width || 1)));
    onSeek(ratio * monitor.durationMs);
  }
</script>

<div class="wave-card nl-panel">
  <div class="wave-head">
    <div class="deck-pill">
      <span class="badge badge-a mono">A</span>
      <span class="track-name">{monitor.trackId || $_("dj.noTrackShort")}</span>
      <span class="bpm-a mono">{bpm.toFixed(1)} BPM</span>
    </div>
    <div class="horizon-pills mono">
      {#if dropBars !== null}
        <span class="pill pill-amber">{$_("dj.dropIn", { values: { bars: dropBars } })}</span>
      {/if}
      {#if transitionLabel !== ""}
        <span class="pill pill-emerald">{transitionLabel}</span>
      {/if}
    </div>
    <div class="deck-pill">
      <span class="muted">{$_("show.nextTitle")}</span>
      <span class="badge badge-b mono">B</span>
    </div>
  </div>
  <div class="wave-wrap nl-inset">
    <canvas
      bind:this={canvas}
      class="wave-canvas"
      aria-label={$_("dj.waveformLabel")}
      onclick={onClick}
    ></canvas>
  </div>
</div>

<style>
  .wave-card {
    padding: 0.6rem 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
  }

  .wave-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    font-size: 0.8rem;
  }

  .deck-pill {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    min-width: 0;
  }

  .track-name {
    font-weight: 600;
    color: var(--nl-text);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 20rem;
  }

  .bpm-a {
    color: var(--nl-cyan);
    font-weight: 600;
  }

  .muted {
    color: var(--nl-muted);
  }

  .badge {
    padding: 0.1rem 0.42rem;
    border-radius: 0.35rem;
    font-weight: 700;
    font-size: 0.75rem;
  }

  .badge-a {
    background: rgba(34, 211, 238, 0.18);
    color: var(--nl-cyan);
  }

  .badge-b {
    background: rgba(168, 85, 247, 0.2);
    color: #d8b4fe;
  }

  .horizon-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }

  .pill {
    padding: 0.12rem 0.5rem;
    border-radius: 0.4rem;
    font-size: 0.75rem;
    font-weight: 600;
  }

  .pill-amber {
    background: rgba(245, 158, 11, 0.18);
    border: 1px solid rgba(245, 158, 11, 0.4);
    color: #fcd34d;
  }

  .pill-emerald {
    background: rgba(16, 185, 129, 0.16);
    border: 1px solid rgba(16, 185, 129, 0.35);
    color: #6ee7b7;
  }

  .wave-wrap {
    padding: 0.3rem;
    overflow: hidden;
  }

  .wave-canvas {
    width: 100%;
    height: 82px;
    display: block;
    cursor: pointer;
  }
</style>
