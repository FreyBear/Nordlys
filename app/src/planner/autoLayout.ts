/**
 * Plug-and-play fixture placement around and above a DJ dance floor.
 *
 * Places whatever lamps the user owns symmetrically for balanced floor coverage
 * relative to the DJ booth, without requiring trusses or stands.
 */

import type { FixtureView, RigDocument, VenueView } from "./preview";

export interface AutoPlacement {
  id: number;
  x: number;
  y: number;
  z: number;
  rx: number;
  ry: number;
  rz: number;
  hanging: boolean;
  aim: [number, number, number] | null;
}

export interface AutoOrientation {
  hanging: boolean;
  rx: number;
  ry: number;
  rz: number;
}

/**
 * Automatically orient a fixture based on where it is placed in the room.
 * - Near the floor (z < 1.2 m): standing uplight angled upward toward the dance floor.
 * - Overhead (z >= 1.2 m): hanging light angled gently inward onto the dance floor.
 * - Smoke machines always stand level on the floor.
 */
export function autoOrientPlacement(
  x: number,
  y: number,
  z: number,
  venue: VenueView,
  kind: string,
): AutoOrientation {
  if (kind === "smoke") {
    return { hanging: false, rx: 0, ry: 0, rz: 0 };
  }
  const danceY = Math.max(1.0, venue.depth * 0.34);

  if (z < 1.2) {
    // Floor uplight: stand upright and tilt upward toward the dance floor / wall.
    const targetZ = Math.max(2.6, venue.height * 0.85);
    const vx = -x * 0.65;
    const vy = (danceY - y) * 0.65;
    const vz = Math.max(1.4, targetZ - z);
    const len = Math.hypot(vx, vy, vz) || 1;
    const dx = vx / len;
    const dy = vy / len;
    const dz = Math.min(0.99, Math.max(0.45, vz / len));
    // Matches preview.ts beamDirection for hanging=false (local=[0,-1,0], ry=0):
    // dir = [sin(rz)*cos(rx), -cos(rz)*cos(rx), -sin(rx)]
    const rx = round1((-Math.asin(dz) * 180) / Math.PI);
    const rz = Math.hypot(dx, dy) < 1e-4 ? 0 : round1((Math.atan2(dx, -dy) * 180) / Math.PI);
    return { hanging: false, rx, ry: 0, rz };
  }

  // Overhead / high fixture: hang and angle gently inward toward the dance floor center.
  const vx = -x;
  const vy = danceY - y;
  const horiz = Math.hypot(vx, vy);
  if (horiz < 1.4 || kind === "dimmer") {
    return { hanging: true, rx: 0, ry: 0, rz: 0 };
  }
  const dropZ = Math.max(1.2, z);
  const rawPitchRad = Math.atan2(horiz * 0.55, dropZ);
  const pitchRad = Math.min((42 * Math.PI) / 180, rawPitchRad);
  const yawRad = Math.atan2(-vy, -vx);
  // Matches preview.ts beamDirection for hanging=true (local=[0,0,-1], rx=0):
  // dir = [-cos(rz)*sin(ry), -sin(rz)*sin(ry), -cos(ry)]
  return {
    hanging: true,
    rx: 0,
    ry: round1((pitchRad * 180) / Math.PI),
    rz: round1((yawRad * 180) / Math.PI),
  };
}

export function autoArrangeDanceFloor(rig: RigDocument): AutoPlacement[] {
  const profiles = new Map(rig.library.map((item) => [item.key, item.fixture_class]));
  const width = Math.max(4, rig.venue.width);
  const depth = Math.max(3, rig.venue.depth);
  const height = Math.max(2.4, rig.venue.height);
  const audienceDepth = Math.max(2, rig.venue.audience_depth);

  const highZ = round2(Math.min(height - 0.25, Math.max(2.6, height * 0.9)));
  const midZ = round2(Math.min(height - 0.4, Math.max(2.3, height * 0.8)));
  const halfW = width * 0.42;

  const groups: Record<string, FixtureView[]> = {
    moving_head: [],
    wash: [],
    par: [],
    strobe: [],
    dimmer: [],
    smoke: [],
    other: [],
  };

  for (const fixture of rig.fixtures) {
    const kind = profiles.get(fixture.profile_key) ?? "other";
    if (kind in groups) {
      groups[kind].push(fixture);
    } else {
      groups.other.push(fixture);
    }
  }

  const results: AutoPlacement[] = [];
  const push = (
    fixture: FixtureView,
    kind: string,
    x: number,
    y: number,
    z: number,
    aim: [number, number, number] | null = null,
  ): void => {
    const orient = autoOrientPlacement(x, y, z, rig.venue, kind);
    results.push({
      id: fixture.id,
      x,
      y,
      z,
      rx: orient.rx,
      ry: orient.ry,
      rz: orient.rz,
      hanging: orient.hanging,
      aim,
    });
  };

  // Wash fixtures: wide symmetric wash over the front/center of the dance floor.
  spreadX(groups.wash.length, halfW * 0.65).forEach((x, index) => {
    push(groups.wash[index], "wash", x, round2(depth * 0.25), highZ);
  });

  // Par fixtures: first two frame the front floor, extras flank the left/right edges.
  const frontPars = groups.par.slice(0, 2);
  const sidePars = groups.par.slice(2);
  spreadX(frontPars.length, halfW * 0.82).forEach((x, index) => {
    push(frontPars[index], "par", x, round2(depth * 0.22), highZ);
  });
  sidePars.forEach((fixture, index) => {
    const side = index % 2 === 0 ? -1 : 1;
    const row = Math.floor(index / 2);
    const rows = Math.max(1, Math.ceil(sidePars.length / 2));
    const y = round2(depth * (0.48 + (row / Math.max(1, rows)) * 0.24));
    push(fixture, "par", round2(side * halfW), y, midZ);
  });

  // Moving heads: symmetric over the dance floor, aimed inward onto the floor center.
  spreadX(groups.moving_head.length, halfW * 0.55).forEach((x, index) => {
    const aimX = round2(x * 0.45);
    push(groups.moving_head[index], "moving_head", x, round2(depth * 0.48), highZ, [
      aimX,
      round2(depth * 0.28),
      1.4,
    ]);
  });

  // Strobes: centered high above the dance floor for uniform drop hits.
  spreadX(groups.strobe.length, halfW * 0.5).forEach((x, index) => {
    push(groups.strobe[index], "strobe", x, round2(depth * 0.28), highZ);
  });

  // Dimmers / house lights: over outer dance floor / audience area.
  spreadX(groups.dimmer.length, halfW * 0.5).forEach((x, index) => {
    push(groups.dimmer[index], "dimmer", x, round2(-Math.min(3.0, audienceDepth * 0.35)), midZ);
  });

  // Smoke machines: floor-standing at the side edge so haze drifts across the floor.
  groups.smoke.forEach((fixture, index) => {
    const side = index % 2 === 0 ? -1 : 1;
    push(fixture, "smoke", round2(side * halfW * 0.95), round2(depth * 0.2), 0.25);
  });

  // Any other fixture classes: spread cleanly around mid-floor.
  spreadX(groups.other.length, halfW * 0.7).forEach((x, index) => {
    push(groups.other[index], "other", x, round2(depth * 0.38), midZ);
  });

  return results;
}

function spreadX(count: number, span: number): number[] {
  if (count <= 0) {
    return [];
  }
  if (count === 1) {
    return [0];
  }
  const positions: number[] = [];
  for (let i = 0; i < count; i += 1) {
    const ratio = (i / (count - 1)) * 2 - 1;
    positions.push(round2(ratio * span));
  }
  return positions;
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

function round1(value: number): number {
  return Math.round(value * 10) / 10;
}
