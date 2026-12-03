<script lang="ts">
  import { onMount } from "svelte";
  import { _ } from "svelte-i18n";
  import type { RigDocument } from "./preview";
  import { attachStage, type StageHandle } from "./stage";

  let {
    rig,
    frames,
    selectedId,
    onSelect,
    onMove,
  }: {
    rig: RigDocument | null;
    frames: Record<number, number[]>;
    selectedId: number | null;
    onSelect: (id: number | null) => void;
    onMove: (id: number, x: number, y: number) => void;
  } = $props();

  let canvas = $state<HTMLCanvasElement | null>(null);
  let handle = $state<StageHandle | null>(null);
  let supported = $state(true);

  onMount(() => {
    if (canvas === null) {
      return;
    }
    const next = attachStage(canvas, { onSelect, onMove });
    handle = next;
    supported = next.supported;
    return () => {
      next.dispose();
      handle = null;
    };
  });

  $effect(() => {
    handle?.setRig(rig, frames, selectedId);
  });
</script>

<canvas bind:this={canvas} class="stage" aria-label="stage"></canvas>
{#if !supported}
  <p>{$_("planner.webgl")}</p>
{/if}

<style>
  .stage {
    width: 100%;
    height: 28rem;
    display: block;
    border-radius: 0.4rem;
    background: #1b1e27;
  }
</style>
