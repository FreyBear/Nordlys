<script lang="ts">
  import { onMount } from "svelte";

  let {
    accent,
    playing,
    bpm,
    label,
    pitchPercent = 0,
    onNudge,
  }: {
    accent: string;
    playing: boolean;
    bpm: number;
    label: string;
    pitchPercent?: number;
    onNudge?: (deltaMs: number) => void;
  } = $props();

  let canvas = $state<HTMLCanvasElement | null>(null);
  let angle = 0;
  let dragging = false;
  let lastX = 0;

  function draw(ctx: CanvasRenderingContext2D, size: number): void {
    const cx = size / 2;
    const cy = size / 2;
    const r = size / 2 - 5;
    ctx.clearRect(0, 0, size, size);

    const rim = ctx.createRadialGradient(cx, cy, r * 0.72, cx, cy, r);
    rim.addColorStop(0, "#101622");
    rim.addColorStop(0.84, "#1e293b");
    rim.addColorStop(1, "#090d15");
    ctx.fillStyle = rim;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();

    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(angle);
    for (let i = 0; i < 36; i += 1) {
      const a = (i / 36) * Math.PI * 2;
      ctx.fillStyle = i % 9 === 0 ? accent : "rgba(148,163,184,0.28)";
      ctx.beginPath();
      ctx.arc(Math.cos(a) * (r - 6), Math.sin(a) * (r - 6), i % 9 === 0 ? 2.4 : 1.3, 0, Math.PI * 2);
      ctx.fill();
    }
    for (let gr = r * 0.44; gr < r * 0.8; gr += 7) {
      ctx.strokeStyle = "rgba(255,255,255,0.05)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(0, 0, gr, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.strokeStyle = accent;
    ctx.lineWidth = 3.5;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(0, -r * 0.36);
    ctx.lineTo(0, -r * 0.82);
    ctx.stroke();
    ctx.restore();

    ctx.fillStyle = "#080b11";
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.36, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = playing ? accent : "rgba(148,163,184,0.35)";
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = "#eef2f9";
    ctx.font = "700 13px monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(bpm > 0 ? bpm.toFixed(1) : "--.-", cx, cy - 6);
    ctx.fillStyle = accent;
    ctx.font = "600 11px sans-serif";
    ctx.fillText(label, cx, cy + 10);
  }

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
    let last = performance.now();

    function tick(now: number): void {
      const dt = Math.min((now - last) / 1000, 0.1);
      last = now;
      if (playing && !dragging) {
        angle += dt * 1.9 * (1 + pitchPercent / 100);
      }
      draw(context, target?.width ?? 156);
      frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  });

  function onDown(event: PointerEvent): void {
    dragging = true;
    lastX = event.clientX;
    if (event.currentTarget instanceof HTMLCanvasElement && event.currentTarget.setPointerCapture) {
      try {
        event.currentTarget.setPointerCapture(event.pointerId);
      } catch {
        // Ignore in synthetic test environments.
      }
    }
  }

  function onMove(event: PointerEvent): void {
    if (!dragging) {
      return;
    }
    const dx = event.clientX - lastX;
    lastX = event.clientX;
    angle += dx * 0.025;
    if (Math.abs(dx) >= 2 && onNudge !== undefined) {
      onNudge(dx * 25);
    }
  }

  function onUp(): void {
    dragging = false;
  }
</script>

<canvas
  bind:this={canvas}
  width="156"
  height="156"
  class="jog"
  aria-label={label}
  onpointerdown={onDown}
  onpointermove={onMove}
  onpointerup={onUp}
  onpointercancel={onUp}
></canvas>

<style>
  .jog {
    width: 156px;
    height: 156px;
    display: block;
    cursor: grab;
    touch-action: none;
    border-radius: 999px;
  }

  .jog:active {
    cursor: grabbing;
  }
</style>
