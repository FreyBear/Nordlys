/**
 * The room the shell draws before the engine sends rig/0.1.
 *
 * Positions, addresses and profile keys match nordlys_engine.fixtures.demo.
 * The engine snapshot replaces this document when it arrives.
 */

import type { ChannelView, FixtureView, ProfileView, RigDocument } from "./preview";

const STROBE_KEY = "ofl:nordlys/nordlys-strobe/2ch";

const STROBE_SPANS = [
  { dmx_from: 0, dmx_to: 9, effect: "closed", hz_from: null, hz_to: null },
  { dmx_from: 10, dmx_to: 249, effect: "strobe", hz_from: 1, hz_to: 20 },
  { dmx_from: 250, dmx_to: 255, effect: "open", hz_from: null, hz_to: null },
];

const WHEEL = [
  { dmx: 0, rgb: [1, 0, 0] },
  { dmx: 85, rgb: [0, 1, 0] },
  { dmx: 170, rgb: [0, 0, 1] },
  { dmx: 255, rgb: [1, 1, 1] },
];

export function demoRig(): RigDocument {
  return {
    name: "Demo",
    venue: { name: "Room", width: 10, depth: 6, height: 4, audience_depth: 8 },
    library: demoLibrary(),
    fixtures: demoFixtures(),
    warnings: [],
  };
}

function demoLibrary(): ProfileView[] {
  return [
    profile("nordlys/rgb", "RGB par", "par", "4ch", [
      channel(0, "intensity"),
      channel(1, "red"),
      channel(2, "green"),
      channel(3, "blue"),
    ]),
    profile("nordlys/wheel", "Color wheel wash", "wash", "2ch", [
      channel(0, "intensity"),
      channel(1, "color_wheel", [], WHEEL),
    ]),
    profile("nordlys/head", "Moving head", "moving_head", "7ch", [
      channel(0, "intensity"),
      channel(1, "red"),
      channel(2, "green"),
      channel(3, "blue"),
      channel(4, "strobe", STROBE_SPANS),
      channel(5, "pan"),
      channel(6, "tilt"),
    ]),
    profile("nordlys/dimmer", "Dimmer", "dimmer", "1ch", [channel(0, "intensity")]),
    profile("nordlys/smoke", "Smoke", "smoke", "1ch", [channel(0, "smoke")]),
    profile(STROBE_KEY, "Nordlys Strobe", "strobe", "2ch", [
      channel(0, "intensity"),
      channel(1, "strobe", STROBE_SPANS),
    ]),
  ];
}

function demoFixtures(): FixtureView[] {
  return [
    fixture(1, "Front L", "nordlys/rgb", "4ch", 1, "front", "color_front", { y: 1.4, at: 2 }, -3.2, 1.4, 3.7, true),
    fixture(2, "Front R", "nordlys/rgb", "4ch", 5, "front", "color_front", { y: 1.4, at: 2 }, 3.2, 1.4, 3.7, true),
    fixture(3, "Wash L", "nordlys/wheel", "2ch", 40, "wash", "color_wash", { y: 1.4 }, -1.6, 1.4, 3.7, true),
    fixture(4, "Wash R", "nordlys/wheel", "2ch", 42, "wash", "color_wash", { y: 1.4 }, 1.6, 1.4, 3.7, true),
    fixture(5, "Strobe", STROBE_KEY, "2ch", 70, "strobe", "strobe_only", {}, 0, 1.4, 3.7, true),
    fixture(6, "Head L", "nordlys/head", "7ch", 20, "effect", "moving_beam", { y: 2.8, at: 4 }, -1.3, 2.8, 3.85, true, [-0.6, 2.2, 1.6]),
    fixture(7, "Head R", "nordlys/head", "7ch", 30, "effect", "moving_beam", { y: 2.8, at: 4 }, 1.3, 2.8, 3.85, true, [0.6, 2.2, 1.6]),
    fixture(8, "Side L", "nordlys/rgb", "4ch", 9, "side", "color_side", { x: 4.6, at: 2.8 }, -4.6, 3.2, 3.2, true),
    fixture(9, "Side R", "nordlys/rgb", "4ch", 13, "side", "color_side", { x: 4.6, at: 2.8 }, 4.6, 3.2, 3.2, true),
    fixture(10, "House", "nordlys/dimmer", "1ch", 50, "audience", "intensity_house", { y: -3, z: 3.4, at: 2 }, 0, -3, 3.4, true),
    fixture(11, "Smoke", "nordlys/smoke", "1ch", 60, "effect", "smoke", {}, -4.2, 0.5, 0.25, false),
  ];
}

function profile(key: string, name: string, fixtureClass: string, mode: string, channels: ChannelView[]): ProfileView {
  return {
    key,
    name,
    manufacturer: "Nordlys",
    fixture_class: fixtureClass,
    mode,
    source: key.startsWith("ofl:") ? "ofl" : "builtin",
    channels,
  };
}

function channel(
  offset: number,
  kind: string,
  spans: ChannelView["spans"] = [],
  wheel: ChannelView["wheel"] = [],
): ChannelView {
  return { offset, kind, spans, wheel };
}

function fixture(
  id: number,
  label: string,
  profileKey: string,
  mode: string,
  address: number,
  role: string,
  roleCode: string,
  roleParams: Record<string, number>,
  x: number,
  y: number,
  z: number,
  hanging: boolean,
  aim: [number, number, number] | null = null,
): FixtureView {
  return {
    id,
    uuid: "",
    profile_key: profileKey,
    mode,
    universe: 1,
    address,
    role,
    role_source: "auto",
    role_code: roleCode,
    role_params: roleParams,
    role_reason: "",
    placement: { x, y, z, rx: 0, ry: 0, rz: 0, hanging },
    aim,
    label,
  };
}
