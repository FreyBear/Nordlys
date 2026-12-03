import { describe, expect, it } from "vitest";
import { demoRig } from "./demoRig";
import { applyLocal } from "./local";
import { presentationBeams } from "./preview";
import { createBeamGeometry } from "./stage";
import { rigAdd, rigUpdate } from "./state";

describe("demo rig", () => {
  it("places a truss of washes, spots and a strobe without overlapping addresses", () => {
    const rig = demoRig();
    const labels = rig.fixtures.map((fixture) => fixture.label);
    expect(labels).toEqual(
      expect.arrayContaining(["Wash L", "Wash R", "Head L", "Head R", "Strobe", "Front L"]),
    );
    expect(rig.venue.depth).toBeGreaterThan(0);
    const spans = rig.fixtures.map((fixture) => {
      const profile = rig.library.find((item) => item.key === fixture.profile_key);
      const count = profile === undefined ? 1 : Math.max(...profile.channels.map((channel) => channel.offset)) + 1;
      return [fixture.address, fixture.address + count - 1] as const;
    });
    spans.sort((a, b) => a[0] - b[0]);
    for (let index = 1; index < spans.length; index += 1) {
      expect(spans[index][0]).toBeGreaterThan(spans[index - 1][1]);
    }
  });

  it("shows idle beams before a preview frame, then follows the dimmer", () => {
    const rig = demoRig();
    const idle = presentationBeams(rig, {});
    const wash = idle.find((beam) => beam.fixtureId === 3);
    expect(wash).toBeTruthy();
    expect(wash?.intensity).toBeGreaterThan(0.4);
    expect(idle.every((beam) => beam.strobeHz === 0)).toBe(true);

    const frame = Array.from({ length: 512 }, () => 0);
    frame[0] = 255;
    frame[1] = 255;
    const live = presentationBeams(rig, { 1: frame });
    const front = live.find((beam) => beam.fixtureId === 1);
    expect(front?.intensity).toBeCloseTo(1);
    expect(front?.color[0]).toBeCloseTo(1);
    expect(front?.color[1]).toBeCloseTo(0);
  });

  it("moves a fixture in the window without the engine", () => {
    const moved = applyLocal({ rig: demoRig(), frames: {} }, rigUpdate(3, { x: 0.4, z: 2.5 }));
    expect(moved).not.toBeNull();
    const wash = moved?.rig?.fixtures.find((fixture) => fixture.id === 3);
    expect(wash?.placement.x).toBe(0.4);
    expect(wash?.placement.z).toBe(2.5);
    expect(wash?.placement.y).toBe(1.4);
  });

  it("allocates the first free DMX gap when adding a fixture offline", () => {
    const dimmer = applyLocal({ rig: demoRig(), frames: {} }, rigAdd("nordlys/dimmer"));
    expect(dimmer?.rig?.fixtures.at(-1)?.address).toBe(17);

    const par = applyLocal({ rig: demoRig(), frames: {} }, rigAdd("nordlys/rgb"));
    expect(par?.rig?.fixtures.at(-1)?.address).toBe(44);
  });

  it("orients the beam cone apex at the lamp and widens along +Y", () => {
    const geometry = createBeamGeometry();
    const positions = geometry.getAttribute("position");
    let minRadiusAtOrigin = Number.POSITIVE_INFINITY;
    let maxRadiusAtOrigin = 0;
    let minRadiusAtEnd = Number.POSITIVE_INFINITY;
    for (let index = 0; index < positions.count; index += 1) {
      const y = positions.getY(index);
      const radius = Math.hypot(positions.getX(index), positions.getZ(index));
      if (Math.abs(y) < 1e-4) {
        minRadiusAtOrigin = Math.min(minRadiusAtOrigin, radius);
        maxRadiusAtOrigin = Math.max(maxRadiusAtOrigin, radius);
      } else if (Math.abs(y - 1) < 1e-4) {
        minRadiusAtEnd = Math.min(minRadiusAtEnd, radius);
      }
    }
    geometry.dispose();
    expect(minRadiusAtOrigin).toBeCloseTo(0);
    expect(maxRadiusAtOrigin).toBeCloseTo(0);
    expect(minRadiusAtEnd).toBeCloseTo(1);
  });
});
