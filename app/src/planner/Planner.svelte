<script lang="ts">
  import { _ } from "svelte-i18n";
  import type { FixtureView, ProfileView, RigDocument, WarningView } from "./preview";
  import StageView from "./StageView.svelte";
  import {
    bytesToBase64,
    rigAdd,
    rigExport,
    rigImport,
    rigLoadProfile,
    rigRemove,
    rigRole,
    rigRoleAuto,
    rigUpdate,
    rigVenue,
  } from "./state";

  let {
    rig,
    frames,
    connected,
    send,
  }: {
    rig: RigDocument | null;
    frames: Record<number, number[]>;
    connected: boolean;
    send: (payload: string) => void;
  } = $props();

  const roles = ["front", "wash", "back", "side", "effect", "strobe", "blinder", "audience", "floor"];
  let selectedId = $state<number | null>(null);

  const selected = $derived(rig?.fixtures.find((fixture) => fixture.id === selectedId) ?? null);

  $effect(() => {
    if (rig !== null && selectedId !== null && !rig.fixtures.some((fixture) => fixture.id === selectedId)) {
      selectedId = null;
    }
  });

  function warningText(warning: WarningView): string {
    const translate = $_;
    const params = { ...warning.params };
    if (typeof params.area === "string") {
      params.area = translate(`warn.area.${params.area}`);
    }
    const text = translate(`warn.${warning.code}`, { values: params });
    return text === `warn.${warning.code}` ? warning.message : text;
  }

  function reasonText(fixture: FixtureView): string {
    const translate = $_;
    if (fixture.role_code === "") {
      return fixture.role_reason;
    }
    const text = translate(`roleReason.${fixture.role_code}`, { values: fixture.role_params });
    return text.startsWith("roleReason.") ? fixture.role_reason : text;
  }

  function channelCount(profile: ProfileView): number {
    if (profile.channels.length === 0) {
      return 0;
    }
    return Math.max(...profile.channels.map((channel) => channel.offset)) + 1;
  }

  function numberFrom(event: Event): number {
    const target = event.currentTarget;
    if (target instanceof HTMLInputElement) {
      return Number(target.value);
    }
    return 0;
  }

  function textFrom(event: Event): string {
    const target = event.currentTarget;
    return target instanceof HTMLInputElement ? target.value : "";
  }

  function checkedFrom(event: Event): boolean {
    const target = event.currentTarget;
    return target instanceof HTMLInputElement ? target.checked : false;
  }

  function update(fields: Record<string, unknown>): void {
    if (selected === null) {
      return;
    }
    send(rigUpdate(selected.id, fields));
  }

  async function readFile(event: Event, kind: "mvr" | "profile"): Promise<void> {
    const target = event.currentTarget;
    if (!(target instanceof HTMLInputElement) || target.files === null || target.files.length === 0) {
      return;
    }
    const file = target.files[0];
    const bytes = new Uint8Array(await file.arrayBuffer());
    const encoded = bytesToBase64(bytes);
    send(kind === "mvr" ? rigImport(encoded) : rigLoadProfile(file.name, encoded));
    target.value = "";
  }
</script>

<div class="planner">
  <section>
    <h2>{$_("planner.library")}</h2>
    {#if rig === null}
      <p>{$_("planner.none")}</p>
    {:else}
      <ul>
        {#each rig.library as profile (profile.key)}
          <li>
            <span>{profile.name}</span>
            <span class="meta">{profile.manufacturer} · {profile.mode} · {$_("planner.channels", { values: { count: channelCount(profile) } })}</span>
            <button type="button" onclick={() => send(rigAdd(profile.key))}>{$_("planner.place")}</button>
          </li>
        {/each}
      </ul>
      <label class="file">
        {$_("planner.addFile")}
        <input type="file" accept=".json,.gdtf,.xml,application/json" disabled={!connected} onchange={(event) => void readFile(event, "profile")} />
      </label>
    {/if}
    <h2>{$_("planner.fixtures")}</h2>
    {#if rig === null || rig.fixtures.length === 0}
      <p>{$_("planner.none")}</p>
    {:else}
      <ul>
        {#each rig.fixtures as fixture (fixture.id)}
          <li>
            <button type="button" class:selected={fixture.id === selectedId} onclick={() => (selectedId = fixture.id)}>
              {fixture.label}
            </button>
            <span class="meta">{$_(`role.${fixture.role}`)} · {fixture.universe}.{fixture.address}</span>
          </li>
        {/each}
      </ul>
    {/if}
  </section>

  <section class="view">
    <StageView {rig} {frames} {selectedId} onSelect={(id) => (selectedId = id)} onMove={(id, x, y, z) => send(rigUpdate(id, { x, y, z }))} />
    <p class="hint">{$_("show.orbit")} {$_("planner.drag")}</p>
    {#if !connected}
      <p class="hint">{$_("planner.offline")}</p>
    {/if}
    <div class="files">
      <label class="file">
        {$_("planner.import")}
        <input type="file" accept=".mvr,application/zip" disabled={!connected} onchange={(event) => void readFile(event, "mvr")} />
      </label>
      <button type="button" disabled={!connected || rig === null} onclick={() => send(rigExport())}>{$_("planner.export")}</button>
    </div>
  </section>

  <section>
    <h2>{$_("planner.venue")}</h2>
    {#if rig !== null}
      <label>{$_("planner.width")} <input type="number" step="0.1" value={rig.venue.width} onchange={(event) => send(rigVenue({ width: numberFrom(event) }))} /></label>
      <label>{$_("planner.depth")} <input type="number" step="0.1" value={rig.venue.depth} onchange={(event) => send(rigVenue({ depth: numberFrom(event) }))} /></label>
      <label>{$_("planner.height")} <input type="number" step="0.1" value={rig.venue.height} onchange={(event) => send(rigVenue({ height: numberFrom(event) }))} /></label>
      <label>{$_("planner.audience")} <input type="number" step="0.1" value={rig.venue.audience_depth} onchange={(event) => send(rigVenue({ audience_depth: numberFrom(event) }))} /></label>
    {/if}

    {#if selected !== null}
      <h2>{selected.label}</h2>
      <p>{reasonText(selected)}</p>
      <label>{$_("planner.label")} <input value={selected.label} onchange={(event) => update({ label: textFrom(event) })} /></label>
      <label>{$_("planner.universe")} <input type="number" min="1" value={selected.universe} onchange={(event) => update({ universe: numberFrom(event) })} /></label>
      <label>{$_("planner.address")} <input type="number" min="1" max="512" value={selected.address} onchange={(event) => update({ address: numberFrom(event) })} /></label>
      <label class="check">{$_("planner.hanging")} <input type="checkbox" checked={selected.placement.hanging} onchange={(event) => update({ hanging: checkedFrom(event) })} /></label>
      <p>{$_("planner.position")}</p>
      <div class="xyz">
        <input aria-label="x" type="number" step="0.1" value={selected.placement.x} onchange={(event) => update({ x: numberFrom(event) })} />
        <input aria-label="y" type="number" step="0.1" value={selected.placement.y} onchange={(event) => update({ y: numberFrom(event) })} />
        <input aria-label="z" type="number" step="0.1" value={selected.placement.z} onchange={(event) => update({ z: numberFrom(event) })} />
      </div>
      <p>{$_("planner.rotation")}</p>
      <div class="xyz">
        <input aria-label="rx" type="number" step="1" value={selected.placement.rx} onchange={(event) => update({ rx: numberFrom(event) })} />
        <input aria-label="ry" type="number" step="1" value={selected.placement.ry} onchange={(event) => update({ ry: numberFrom(event) })} />
        <input aria-label="rz" type="number" step="1" value={selected.placement.rz} onchange={(event) => update({ rz: numberFrom(event) })} />
      </div>
      <label>
        {$_("planner.role")}
        <select value={selected.role} onchange={(event) => { const target = event.currentTarget; if (target instanceof HTMLSelectElement) send(rigRole(selected.id, target.value)); }}>
          {#each roles as role (role)}
            <option value={role}>{$_(`role.${role}`)}</option>
          {/each}
        </select>
      </label>
      <button type="button" disabled={!connected || selected.role_source === "auto"} onclick={() => send(rigRoleAuto(selected.id))}>{$_("planner.auto")}</button>
      <p>{$_("planner.aim")}</p>
      <div class="xyz">
        <input aria-label="aim-x" type="number" step="0.1" value={selected.aim?.[0] ?? ""} onchange={(event) => update({ aim: [numberFrom(event), selected.aim?.[1] ?? 1, selected.aim?.[2] ?? 1.5] })} />
        <input aria-label="aim-y" type="number" step="0.1" value={selected.aim?.[1] ?? ""} onchange={(event) => update({ aim: [selected.aim?.[0] ?? 0, numberFrom(event), selected.aim?.[2] ?? 1.5] })} />
        <input aria-label="aim-z" type="number" step="0.1" value={selected.aim?.[2] ?? ""} onchange={(event) => update({ aim: [selected.aim?.[0] ?? 0, selected.aim?.[1] ?? 1, numberFrom(event)] })} />
      </div>
      <button type="button" onclick={() => update({ aim: null })}>{$_("planner.clearAim")}</button>
      <button type="button" onclick={() => send(rigRemove(selected.id))}>×</button>
    {/if}

    <h2>{$_("planner.warnings")}</h2>
    {#if rig === null || rig.warnings.length === 0}
      <p>{$_("planner.noWarnings")}</p>
    {:else}
      <ul class="warnings">
        {#each rig.warnings as warning, index (`${warning.code}-${index}`)}
          <li class={warning.severity}>
            <strong>{$_(`warn.severity.${warning.severity}`)}</strong>
            {warningText(warning)}
            <span class="meta">{$_(`warn.action.${warning.action}`)}</span>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
</div>

<style>
  .planner {
    display: grid;
    grid-template-columns: minmax(14rem, 18rem) minmax(16rem, 1fr) minmax(15rem, 19rem);
    gap: 0.85rem;
    align-items: start;
  }

  .planner > section {
    background: var(--nl-surface);
    border: 1px solid var(--nl-border);
    border-radius: var(--nl-radius-lg);
    padding: 0.85rem;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
  }

  ul {
    list-style: none;
    padding: 0;
    margin: 0 0 1rem;
  }

  li {
    display: grid;
    gap: 0.2rem;
    margin-bottom: 0.55rem;
  }

  button.selected {
    background: rgba(34, 211, 238, 0.16);
    border-color: rgba(34, 211, 238, 0.55);
    color: #cffafe;
  }

  .meta {
    color: var(--nl-muted);
    font-size: 0.82rem;
  }

  label,
  .xyz {
    display: flex;
    gap: 0.4rem;
    align-items: center;
    margin: 0.35rem 0;
  }

  .check {
    justify-content: space-between;
  }

  input,
  select,
  button {
    font: inherit;
  }

  input[type="number"] {
    width: 5.5rem;
  }

  .view {
    min-width: 0;
  }

  .hint {
    margin: 0.45rem 0 0;
    color: #b7c0d4;
    font-size: 0.92rem;
  }

  .files {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
    margin-top: 0.75rem;
  }

  .file {
    display: grid;
    gap: 0.3rem;
    justify-items: start;
  }

  .warnings li.error {
    color: #b42318;
  }

  @media (max-width: 70rem) {
    .planner {
      grid-template-columns: 1fr;
    }
  }
</style>
