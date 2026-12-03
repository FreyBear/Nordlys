import { describe, expect, it } from "vitest";
import { beamDirection, beamFromFrame, commandedStrobeHz, type FixtureView, type ProfileView } from "./preview";

const head: ProfileView = {
  key: "nordlys/head",
  name: "Moving head",
  manufacturer: "Nordlys",
  fixture_class: "moving_head",
  mode: "7ch",
  source: "builtin",
  channels: [
    { offset: 0, kind: "intensity", spans: [], wheel: [] },
    { offset: 1, kind: "red", spans: [], wheel: [] },
    { offset: 2, kind: "green", spans: [], wheel: [] },
    { offset: 3, kind: "blue", spans: [], wheel: [] },
    {
      offset: 4,
      kind: "strobe",
      spans: [
        { dmx_from: 0, dmx_to: 9, effect: "closed", hz_from: null, hz_to: null },
        { dmx_from: 10, dmx_to: 249, effect: "strobe", hz_from: 1, hz_to: 20 },
        { dmx_from: 250, dmx_to: 255, effect: "open", hz_from: null, hz_to: null },
      ],
      wheel: [],
    },
    { offset: 5, kind: "pan", spans: [], wheel: [] },
    { offset: 6, kind: "tilt", spans: [], wheel: [] },
  ],
};

const fixture: FixtureView = {
  id: 2,
  uuid: "head",
  profile_key: "nordlys/head",
  mode: "7ch",
  universe: 1,
  address: 20,
  role: "effect",
  role_source: "auto",
  role_code: "moving_beam",
  role_params: {},
  role_reason: "",
  placement: { x: 0, y: 2, z: 3.6, rx: 0, ry: 0, rz: 0, hanging: true },
  aim: null,
  label: "Head",
};

describe("preview beams", () => {
  it("matches a rendered DMX frame for dimmer, color, pan, tilt and strobe", () => {
    const frame = new Array<number>(512).fill(0);
    // Bytes produced by render_frames for intensity 0.5, red, pan 0.25, tilt 0.8, strobe 4 Hz.
    const bytes = [128, 255, 0, 51, 47, 64, 204];
    bytes.forEach((value, index) => {
      frame[19 + index] = value;
    });
    const beam = beamFromFrame(fixture, head, frame);
    expect(beam.intensity).toBeCloseTo(128 / 255);
    expect(beam.color[0]).toBeCloseTo(1);
    expect(beam.color[1]).toBe(0);
    expect(beam.color[2]).toBeCloseTo(51 / 255);
    expect(beam.pan).toBeCloseTo(64 / 255);
    expect(beam.tilt).toBeCloseTo(204 / 255);
    expect(beam.strobeHz).toBeCloseTo(commandedStrobeHz(47, head.channels[4].spans) ?? 0);
    expect(beam.strobeHz).toBeCloseTo(3.941, 2);
    expect(frame[19] / 255).toBeCloseTo(beam.intensity);
    expect(frame[20] / 255).toBeCloseTo(beam.color[0]);
    expect(frame[23]).toBe(47);
    expect(beam.direction[1]).toBeGreaterThan(0.5);
  });

  it("points a hung fixture down at rest and forward when tilt is full", () => {
    const placement = { x: 0, y: 0, z: 3, rx: 0, ry: 0, rz: 0, hanging: true };
    expect(beamDirection(placement, 0.5, 0.5)).toEqual([0, 0, -1]);
    const lifted = beamDirection(placement, 0.5, 1);
    expect(lifted[0]).toBeCloseTo(0);
    expect(lifted[1]).toBeCloseTo(1);
    expect(lifted[2]).toBeCloseTo(0);
  });
});
