import * as THREE from "three";
import { describe, expect, it } from "vitest";
import { autoArrangeDanceFloor, autoOrientPlacement } from "./autoLayout";
import { demoRig } from "./demoRig";
import { applyLocal } from "./local";
import { beamDirection, floorHit, presentationBeams, smokeLevel } from "./preview";
import { createBeamGeometry, createBeamMaterial } from "./stage";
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

  it("builds a volumetric additive shader material for beams", () => {
    const material = createBeamMaterial();
    expect(material.transparent).toBe(true);
    expect(material.depthWrite).toBe(false);
    expect(material.blending).toBe(THREE.AdditiveBlending);
    expect(material.uniforms.uHaze.value).toBeGreaterThan(0);
    material.dispose();
  });

  it("projects downward beams onto the dance floor and reads DMX smoke level", () => {
    const hit = floorHit([0, 2, 3.6], [0, 0, -1]);
    expect(hit).not.toBeNull();
    expect(hit?.point).toEqual([0, 2, 0]);
    expect(hit?.distance).toBeCloseTo(3.6);
    expect(floorHit([0, 2, 3.6], [0, 1, 0.2])).toBeNull();

    const rig = demoRig();
    expect(smokeLevel(rig, {})).toBe(0);
    const frame = Array.from({ length: 512 }, () => 0);
    frame[59] = 255; // Demo smoke fixture sits at address 60 (0-indexed 59).
    expect(smokeLevel(rig, { 1: frame })).toBeCloseTo(1);
  });

  it("auto-arranges fixtures symmetrically around and above the dance floor", () => {
    const rig = demoRig();
    const placed = autoArrangeDanceFloor(rig);
    expect(placed).toHaveLength(rig.fixtures.length);
    const byId = new Map(placed.map((item) => [item.id, item]));
    const washL = byId.get(3);
    const washR = byId.get(4);
    const headL = byId.get(6);
    const headR = byId.get(7);
    const smoke = byId.get(11);
    expect(washL && washR ? washL.x + washR.x : 99).toBeCloseTo(0);
    expect(headL && headR ? headL.x + headR.x : 99).toBeCloseTo(0);
    expect(headL?.aim).not.toBeNull();
    expect(smoke?.hanging).toBe(false);
    expect(smoke?.z).toBeCloseTo(0.25);
    for (const item of placed) {
      expect(Math.abs(item.x)).toBeLessThanOrEqual(rig.venue.width / 2);
      expect(item.z).toBeGreaterThan(0);
      expect(item.z).toBeLessThan(rig.venue.height);
    }
  });

  it("auto-orients floor lamps upward as uplights and perimeter overhead lamps inward", () => {
    const venue = demoRig().venue;

    // Par dragged down to floor on the left -> standing uplight pointing upward & inward (+X, +Z).
    const floorOrient = autoOrientPlacement(-4, 2, 0.25, venue, "par");
    expect(floorOrient.hanging).toBe(false);
    const floorDir = beamDirection(
      { x: -4, y: 2, z: 0.25, ...floorOrient },
      null,
      null,
    );
    expect(floorDir[2]).toBeGreaterThan(0.4);
    expect(floorDir[0]).toBeGreaterThan(0.2);

    // Par mounted high on the left perimeter -> hanging, angled down & inward (+X, -Z).
    const sideOrient = autoOrientPlacement(-4.2, 2, 3.4, venue, "par");
    expect(sideOrient.hanging).toBe(true);
    const sideDir = beamDirection(
      { x: -4.2, y: 2, z: 3.4, ...sideOrient },
      null,
      null,
    );
    expect(sideDir[2]).toBeLessThan(-0.6);
    expect(sideDir[0]).toBeGreaterThan(0.2);
  });
});
