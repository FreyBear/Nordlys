<script lang="ts">
  import { onMount } from "svelte";
  import { _ } from "svelte-i18n";
  import type { RigDocument } from "./preview";
  import { attachStage, type StageHandle } from "./stage";

  let {
    rig,
    frames,
    selectedId,
    editable = true,
    onSelect,
    onMove,
  }: {
    rig: RigDocument | null;
    frames: Record<number, number[]>;
    selectedId: number | null;
    editable?: boolean;
    onSelect: (id: number | null) => void;
    onMove: (id: number, x: number, y: number, z: number) => void;
  } = $props();

  let canvas = $state<HTMLCanvasElement | null>(null);
  let handle = $state<StageHandle | null>(null);
  let webgl = $state<"pending" | "ready" | "missing">("pending");

  onMount(() => {
    if (canvas === null) {
      webgl = "missing";
      return;
    }
    const next = attachStage(canvas, { onSelect, onMove });
    handle = next;
    webgl = next.supported ? "ready" : "missing";
    return () => {
      next.dispose();
      handle = null;
    };
  });

  $effect(() => {
    handle?.setRig(rig, frames, selectedId, editable);
  });
</script>

<div class="stage-wrap" data-webgl={webgl} data-fixtures={rig?.fixtures.length ?? 0}>
  <canvas bind:this={canvas} class="stage" class:hidden={webgl === "missing"} aria-label={$_("show.stageLabel")}></canvas>
  {#if webgl === "missing"}
    <p class="fallback">{$_("planner.webgl")}</p>
  {/if}
</div>

<style>
  .stage-wrap {
    position: relative;
    min-height: 22rem;
  }

  .stage {
    width: 100%;
    height: min(70vh, 42rem);
    min-height: 22rem;
    display: block;
    border-radius: 0.6rem;
    background: #10141c;
  }

  .stage.hidden {
    display: none;
  }

  .fallback {
    margin: 0;
    min-height: 22rem;
    display: grid;
    place-items: center;
    padding: 1.5rem;
    border-radius: 0.6rem;
    background: #1b1e27;
    text-align: center;
  }
</style>
