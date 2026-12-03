/**
 * Three.js room. Fixtures sit in MVR metres. Beams use the decoded DMX state,
 * or a steady idle look when no preview frame has arrived.
 * OrbitControls orbits the room. TransformControls moves the selected fixture.
 * If WebGL is missing the handle reports `supported: false` and draws nothing.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { TransformControls } from "three/addons/controls/TransformControls.js";
import {
  mvrToThree,
  presentationBeams,
  type BeamView,
  type FixtureView,
  type RigDocument,
} from "./preview";

export interface StageHooks {
  onSelect: (id: number | null) => void;
  onMove: (id: number, x: number, y: number, z: number) => void;
}

export interface StageHandle {
  supported: boolean;
  setRig: (
    rig: RigDocument | null,
    frames: Readonly<Record<number, readonly number[]>>,
    selectedId: number | null,
    editable: boolean,
  ) => void;
  dispose: () => void;
}

const UP = new THREE.Vector3(0, 1, 0);

export function attachStage(canvas: HTMLCanvasElement, hooks: StageHooks): StageHandle {
  if (!webglAvailable()) {
    return idle();
  }
  let renderer: THREE.WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
    });
  } catch {
    return idle();
  }
  if (renderer.getContext() === null) {
    renderer.dispose();
    return idle();
  }

  renderer.setClearColor("#10141c");
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#10141c");
  const camera = new THREE.PerspectiveCamera(42, 1, 0.05, 200);
  camera.position.set(6.4, 4.8, 6.6);
  const controls = new OrbitControls(camera, canvas);
  controls.target.set(0, 2.1, -1.4);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 2;
  controls.maxDistance = 28;

  const room = new THREE.Group();
  const trusses = new THREE.Group();
  const bodies = new THREE.Group();
  const beams = new THREE.Group();
  scene.add(room, trusses, bodies, beams);
  scene.add(new THREE.AmbientLight("#d5dbe8", 0.55));
  scene.add(new THREE.HemisphereLight("#c9d4ea", "#2a241c", 0.45));
  const sun = new THREE.DirectionalLight("#fff4e4", 1.1);
  sun.position.set(4, 8, 6);
  scene.add(sun);

  const transform = new TransformControls(camera, canvas);
  transform.setMode("translate");
  transform.setSize(1.15);
  scene.add(transform.getHelper());
  let dragging = false;
  let dragMoved = false;
  transform.addEventListener("dragging-changed", (event) => {
    const active = event.value === true;
    if (!active && dragging && dragMoved) {
      dragMoved = false;
      const object = transform.object;
      const id = object?.userData.fixtureId;
      if (object !== undefined && object !== null && typeof id === "number") {
        hooks.onMove(id, object.position.x, -object.position.z, object.position.y);
      }
    }
    dragging = active;
    if (dragging) {
      dragMoved = false;
    }
    controls.enabled = !dragging;
  });
  transform.addEventListener("objectChange", () => {
    if (!dragging) {
      return;
    }
    const object = transform.object;
    const id = object?.userData.fixtureId;
    if (object === undefined || object === null || typeof id !== "number") {
      return;
    }
    dragMoved = true;
    const beam = beamById.get(id);
    if (beam !== undefined) {
      beam.position.copy(object.position);
    }
  });

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let rig: RigDocument | null = null;
  let structureKey = "";
  let trussKey = "";
  let editable = true;
  let selectedId: number | null = null;
  const bodyById = new Map<number, THREE.Group>();
  const beamById = new Map<number, THREE.Mesh>();
  let frame = 0;
  let pointerDown: { x: number; y: number } | null = null;

  function resize(): void {
    const width = Math.max(canvas.clientWidth, 1);
    const height = Math.max(canvas.clientHeight, 1);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  }

  const observer = new ResizeObserver(() => resize());
  observer.observe(canvas);
  resize();

  function rebuildRoom(next: RigDocument): void {
    disposeGroup(room);
    const venue = next.venue;
    const stage = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width, venue.depth),
      new THREE.MeshStandardMaterial({ color: "#5a4a3a", roughness: 0.9 }),
    );
    stage.rotation.x = -Math.PI / 2;
    const stageCenter = mvrToThree(0, venue.depth / 2, 0);
    stage.position.set(stageCenter[0], 0, stageCenter[2]);
    const audience = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width, venue.audience_depth),
      new THREE.MeshStandardMaterial({ color: "#1c2433", roughness: 1 }),
    );
    audience.rotation.x = -Math.PI / 2;
    const audienceCenter = mvrToThree(0, -venue.audience_depth / 2, 0);
    audience.position.set(audienceCenter[0], 0, audienceCenter[2]);
    const lip = new THREE.Mesh(
      new THREE.BoxGeometry(venue.width, 0.08, 0.12),
      new THREE.MeshStandardMaterial({ color: "#c4b39a" }),
    );
    lip.position.set(0, 0.04, 0);
    const wall = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width, venue.height),
      new THREE.MeshStandardMaterial({ color: "#232833" }),
    );
    const wallAt = mvrToThree(0, venue.depth, venue.height / 2);
    wall.position.set(wallAt[0], wallAt[1], wallAt[2]);
    const grid = new THREE.GridHelper(
      Math.max(venue.width, venue.depth + venue.audience_depth),
      16,
      "#44506a",
      "#2c3548",
    );
    grid.position.y = 0.02;
    room.add(stage, audience, lip, wall, grid);
  }

  function trussKeyOf(next: RigDocument): string {
    return next.fixtures
      .filter((fixture) => fixture.placement.hanging && fixture.placement.z >= 1.5)
      .map(
        (fixture) =>
          `${fixture.id}:${fixture.placement.x.toFixed(2)}:${fixture.placement.y.toFixed(2)}:${fixture.placement.z.toFixed(2)}`,
      )
      .join("|");
  }

  function rebuildTrusses(next: RigDocument): void {
    disposeGroup(trusses);
    addTrusses(trusses, next.fixtures);
  }

  function structureOf(next: RigDocument, selected: number | null, canEdit: boolean): string {
    return [
      next.venue.width,
      next.venue.depth,
      next.venue.height,
      next.venue.audience_depth,
      selected,
      canEdit,
      ...next.fixtures.map(
        (fixture) =>
          `${fixture.id}:${fixture.label}:${fixture.profile_key}:${fixture.placement.hanging}:${fixture.role}`,
      ),
    ].join("|");
  }

  function rebuildFixtures(next: RigDocument, selected: number | null): void {
    disposeGroup(bodies);
    bodyById.clear();
    const profiles = new Map(next.library.map((item) => [item.key, item.fixture_class]));
    for (const fixture of next.fixtures) {
      const group = new THREE.Group();
      group.userData.fixtureId = fixture.id;
      const kind = profiles.get(fixture.profile_key) ?? "";
      addBody(group, kind, fixture.id === selected);
      const label = makeLabel(fixture.label);
      if (label !== null) {
        group.add(label);
      }
      const at = mvrToThree(fixture.placement.x, fixture.placement.y, fixture.placement.z);
      group.position.set(at[0], at[1], at[2]);
      bodies.add(group);
      bodyById.set(fixture.id, group);
    }
  }

  function syncPositions(next: RigDocument): void {
    const dragged = dragging ? transform.object : null;
    for (const fixture of next.fixtures) {
      const group = bodyById.get(fixture.id);
      if (group === undefined || group === dragged) {
        continue;
      }
      const at = mvrToThree(fixture.placement.x, fixture.placement.y, fixture.placement.z);
      group.position.set(at[0], at[1], at[2]);
    }
  }

  function attachGizmo(): void {
    if (!editable || selectedId === null) {
      transform.detach();
      return;
    }
    const group = bodyById.get(selectedId);
    if (group === undefined) {
      transform.detach();
      return;
    }
    transform.attach(group);
  }

  function updateBeams(nextBeams: readonly BeamView[], profiles: ReadonlyMap<number, string>): void {
    const seen = new Set<number>();
    for (const beam of nextBeams) {
      seen.add(beam.fixtureId);
      const kind = profiles.get(beam.fixtureId) ?? "";
      let mesh = beamById.get(beam.fixtureId);
      if (mesh === undefined) {
        mesh = new THREE.Mesh(
          createBeamGeometry(),
          new THREE.MeshBasicMaterial({
            transparent: true,
            opacity: 0.45,
            depthWrite: false,
            side: THREE.FrontSide,
            blending: THREE.AdditiveBlending,
          }),
        );
        beams.add(mesh);
        beamById.set(beam.fixtureId, mesh);
      }
      const material = mesh.material;
      if (material instanceof THREE.MeshBasicMaterial) {
        material.color.setRGB(beam.color[0], beam.color[1], beam.color[2]);
        material.opacity = beam.intensity <= 0.02 ? 0 : 0.18 + beam.intensity * 0.62;
      }
      const shape = beamShape(kind);
      const length = shape.length * (0.45 + Math.min(beam.intensity, 1) * 0.55);
      mesh.scale.set(shape.radius, Math.max(length, 0.05), shape.radius);
      const direction = mvrToThree(beam.direction[0], beam.direction[1], beam.direction[2]);
      const dir = new THREE.Vector3(direction[0], direction[1], direction[2]);
      if (dir.lengthSq() < 1e-8) {
        dir.set(0, -1, 0);
      }
      dir.normalize();
      const draggedObject = dragging ? transform.object : null;
      if (draggedObject !== null && draggedObject !== undefined && draggedObject.userData.fixtureId === beam.fixtureId) {
        mesh.position.copy(draggedObject.position);
      } else {
        const origin = mvrToThree(beam.origin[0], beam.origin[1], beam.origin[2]);
        mesh.position.set(origin[0], origin[1], origin[2]);
      }
      mesh.quaternion.setFromUnitVectors(UP, dir);
      mesh.userData.strobeHz = beam.strobeHz;
      mesh.userData.lit = beam.intensity > 0.02;
    }
    for (const [id, mesh] of beamById) {
      if (!seen.has(id)) {
        beams.remove(mesh);
        mesh.geometry.dispose();
        disposeMaterial(mesh.material);
        beamById.delete(id);
      }
    }
  }

  function setPointer(event: PointerEvent): void {
    const rect = canvas.getBoundingClientRect();
    const width = rect.width || 1;
    const height = rect.height || 1;
    pointer.x = ((event.clientX - rect.left) / width) * 2 - 1;
    pointer.y = -((event.clientY - rect.top) / height) * 2 + 1;
  }

  function onPointerDown(event: PointerEvent): void {
    pointerDown = { x: event.clientX, y: event.clientY };
  }

  function onPointerUp(event: PointerEvent): void {
    if (pointerDown === null || dragging || transform.axis !== null) {
      pointerDown = null;
      return;
    }
    const moved = Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y);
    pointerDown = null;
    if (moved > 5 || rig === null) {
      return;
    }
    setPointer(event);
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(bodies.children, true);
    let id: number | null = null;
    for (const hit of hits) {
      let object: THREE.Object3D | null = hit.object;
      while (object !== null) {
        if (typeof object.userData.fixtureId === "number") {
          id = object.userData.fixtureId;
          break;
        }
        object = object.parent;
      }
      if (id !== null) {
        break;
      }
    }
    hooks.onSelect(id);
  }

  canvas.addEventListener("pointerdown", onPointerDown);
  canvas.addEventListener("pointerup", onPointerUp);

  function tick(): void {
    frame = requestAnimationFrame(tick);
    const time = performance.now() / 1000;
    for (const mesh of beamById.values()) {
      const rawHz = mesh.userData.strobeHz;
      const hz = typeof rawHz === "number" ? Math.min(Math.max(rawHz, 0), 10) : 0;
      const lit = mesh.userData.lit === true;
      mesh.visible = hz > 0 ? lit && Math.sin(time * hz * Math.PI * 2) > 0 : lit;
    }
    controls.update();
    renderer.render(scene, camera);
  }

  function setRig(
    next: RigDocument | null,
    frames: Readonly<Record<number, readonly number[]>>,
    selected: number | null,
    canEdit: boolean,
  ): void {
    rig = next;
    editable = canEdit;
    selectedId = selected;
    transform.enabled = canEdit;
    if (next === null) {
      disposeGroup(trusses);
      disposeGroup(bodies);
      disposeGroup(beams);
      bodyById.clear();
      beamById.clear();
      structureKey = "";
      trussKey = "";
      transform.detach();
      return;
    }
    const key = structureOf(next, selected, canEdit);
    if (key !== structureKey) {
      structureKey = key;
      rebuildRoom(next);
      rebuildFixtures(next, selected);
    } else {
      syncPositions(next);
    }
    const nextTrussKey = trussKeyOf(next);
    if (!dragging && nextTrussKey !== trussKey) {
      trussKey = nextTrussKey;
      rebuildTrusses(next);
    }
    attachGizmo();
    const profiles = new Map(
      next.fixtures.map((fixture) => [
        fixture.id,
        next.library.find((item) => item.key === fixture.profile_key)?.fixture_class ?? "",
      ]),
    );
    updateBeams(presentationBeams(next, frames), profiles);
  }

  frame = requestAnimationFrame(tick);

  return {
    supported: true,
    setRig,
    dispose(): void {
      cancelAnimationFrame(frame);
      observer.disconnect();
      canvas.removeEventListener("pointerdown", onPointerDown);
      canvas.removeEventListener("pointerup", onPointerUp);
      transform.detach();
      transform.dispose();
      controls.dispose();
      disposeGroup(room);
      disposeGroup(trusses);
      disposeGroup(bodies);
      disposeGroup(beams);
      renderer.dispose();
    },
  };
}

/**
 * Unit beam cone with the apex at the origin (fixture) widening along +Y.
 */
export function createBeamGeometry(): THREE.ConeGeometry {
  const geometry = new THREE.ConeGeometry(1, 1, 24, 1, true);
  geometry.rotateX(Math.PI);
  geometry.translate(0, 0.5, 0);
  return geometry;
}

export function webglAvailable(): boolean {
  try {
    const probe = document.createElement("canvas");
    return (probe.getContext("webgl2") ?? probe.getContext("webgl")) !== null;
  } catch {
    return false;
  }
}

function idle(): StageHandle {
  return {
    supported: false,
    setRig(): void {
      return;
    },
    dispose(): void {
      return;
    },
  };
}

function addTrusses(parent: THREE.Group, fixtures: readonly FixtureView[]): void {
  const clusters = new Map<string, FixtureView[]>();
  for (const fixture of fixtures) {
    if (!fixture.placement.hanging || fixture.placement.z < 1.5) {
      continue;
    }
    const key = `${Math.round(fixture.placement.y * 2)}:${Math.round(fixture.placement.z * 2)}`;
    const list = clusters.get(key);
    if (list === undefined) {
      clusters.set(key, [fixture]);
    } else {
      list.push(fixture);
    }
  }
  const metal = new THREE.MeshStandardMaterial({ color: "#c5ceda", metalness: 0.55, roughness: 0.35 });
  for (const cluster of clusters.values()) {
    if (cluster.length < 2) {
      continue;
    }
    const xs = cluster.map((fixture) => fixture.placement.x);
    const y = cluster.reduce((sum, fixture) => sum + fixture.placement.y, 0) / cluster.length;
    const z = cluster.reduce((sum, fixture) => sum + fixture.placement.z, 0) / cluster.length;
    const minX = Math.min(...xs) - 0.55;
    const maxX = Math.max(...xs) + 0.55;
    const bar = new THREE.Mesh(new THREE.BoxGeometry(maxX - minX, 0.1, 0.1), metal);
    const at = mvrToThree((minX + maxX) / 2, y, z);
    bar.position.set(at[0], at[1], at[2]);
    parent.add(bar);
    for (const x of [minX, maxX]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.08, Math.max(z, 0.2), 0.08), metal);
      const legAt = mvrToThree(x, y, z / 2);
      leg.position.set(legAt[0], legAt[1], legAt[2]);
      parent.add(leg);
    }
  }
}

function addBody(group: THREE.Group, kind: string, selected: boolean): void {
  const color = selected ? "#f2c14e" : bodyColor(kind);
  const material = new THREE.MeshStandardMaterial({ color, roughness: 0.42, metalness: 0.18 });
  if (kind === "moving_head") {
    const yoke = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.1, 0.12), material);
    const head = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.2, 0.24), material);
    head.position.y = -0.18;
    const lens = new THREE.Mesh(
      new THREE.CircleGeometry(0.07, 16),
      new THREE.MeshBasicMaterial({ color: selected ? "#fff4c8" : "#d7ecff" }),
    );
    lens.position.set(0, -0.18, 0.13);
    group.add(yoke, head, lens);
    return;
  }
  if (kind === "strobe") {
    const bar = new THREE.Mesh(new THREE.BoxGeometry(0.78, 0.16, 0.2), material);
    const face = new THREE.Mesh(
      new THREE.BoxGeometry(0.66, 0.05, 0.02),
      new THREE.MeshBasicMaterial({ color: "#f6f4ee" }),
    );
    face.position.y = -0.09;
    group.add(bar, face);
    return;
  }
  if (kind === "smoke") {
    group.add(new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.28, 0.32), material));
    return;
  }
  const radius = kind === "wash" ? 0.24 : 0.16;
  const can = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius * 0.86, 0.3, 16), material);
  const lens = new THREE.Mesh(
    new THREE.CircleGeometry(radius * 0.72, 18),
    new THREE.MeshBasicMaterial({ color: selected ? "#fff1c2" : "#ffe7c2" }),
  );
  lens.rotation.x = Math.PI / 2;
  lens.position.y = -0.16;
  group.add(can, lens);
}

function bodyColor(kind: string): string {
  if (kind === "wash") {
    return "#e0a84a";
  }
  if (kind === "moving_head") {
    return "#2a3142";
  }
  if (kind === "strobe") {
    return "#efeae2";
  }
  if (kind === "dimmer") {
    return "#c9a36a";
  }
  if (kind === "smoke") {
    return "#6e7584";
  }
  return "#d7deea";
}

function beamShape(kind: string): { radius: number; length: number } {
  if (kind === "moving_head") {
    return { radius: 0.16, length: 5.2 };
  }
  if (kind === "strobe") {
    return { radius: 1.15, length: 2.4 };
  }
  if (kind === "wash") {
    return { radius: 0.72, length: 4.4 };
  }
  if (kind === "dimmer") {
    return { radius: 0.48, length: 2.1 };
  }
  return { radius: 0.42, length: 4.2 };
}

function makeLabel(text: string): THREE.Sprite | null {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 64;
  const context = canvas.getContext("2d");
  if (context === null) {
    return null;
  }
  context.fillStyle = "rgba(10, 12, 18, 0.78)";
  context.fillRect(8, 10, 240, 44);
  context.fillStyle = "#f5f7fb";
  context.font = "600 28px sans-serif";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(text, 128, 32);
  const texture = new THREE.CanvasTexture(canvas);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false }));
  sprite.scale.set(0.78, 0.2, 1);
  sprite.position.set(0, 0.36, 0);
  return sprite;
}

function disposeGroup(group: THREE.Group): void {
  for (const child of [...group.children]) {
    group.remove(child);
    disposeObject(child);
  }
}

function disposeObject(object: THREE.Object3D): void {
  if (object instanceof THREE.Mesh) {
    object.geometry.dispose();
    disposeMaterial(object.material);
  }
  if (object instanceof THREE.Sprite) {
    const material = object.material;
    if (material instanceof THREE.SpriteMaterial) {
      material.map?.dispose();
      material.dispose();
    }
  }
  if (object instanceof THREE.LineSegments) {
    object.geometry.dispose();
    disposeMaterial(object.material);
  }
  for (const child of object.children) {
    disposeObject(child);
  }
}

function disposeMaterial(material: THREE.Material | THREE.Material[]): void {
  if (Array.isArray(material)) {
    for (const item of material) {
      item.dispose();
    }
    return;
  }
  material.dispose();
}
