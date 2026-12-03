/**
 * Three.js room. Fixtures sit in MVR metres. Beams use the decoded DMX state.
 * If WebGL is missing the handle reports `supported: false` and does nothing.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { beamsFromRig, mvrToThree, type BeamView, type RigDocument } from "./preview";

export interface StageHooks {
  onSelect: (id: number | null) => void;
  onMove: (id: number, x: number, y: number) => void;
}

export interface StageHandle {
  supported: boolean;
  setRig: (rig: RigDocument | null, frames: Readonly<Record<number, readonly number[]>>, selectedId: number | null) => void;
  dispose: () => void;
}

export function attachStage(canvas: HTMLCanvasElement, hooks: StageHooks): StageHandle {
  let renderer: THREE.WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  } catch {
    return idle();
  }
  if (renderer.getContext() === null) {
    renderer.dispose();
    return idle();
  }

  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#1b1e27");
  const camera = new THREE.PerspectiveCamera(45, 1, 0.05, 200);
  camera.position.set(0, 6, 10);
  const controls = new OrbitControls(camera, canvas);
  controls.target.set(0, 1.2, -2);
  controls.enableDamping = true;

  const room = new THREE.Group();
  const bodies = new THREE.Group();
  const beams = new THREE.Group();
  scene.add(room, bodies, beams);
  scene.add(new THREE.AmbientLight("#ffffff", 0.85));
  const sun = new THREE.DirectionalLight("#ffffff", 0.6);
  sun.position.set(4, 8, 2);
  scene.add(sun);

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let rig: RigDocument | null = null;
  let dragging: { id: number; z: number } | null = null;
  let fixtureKey = "";
  const bodyById = new Map<number, THREE.Mesh>();
  const beamById = new Map<number, THREE.Mesh>();
  let frame = 0;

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
    room.clear();
    const venue = next.venue;
    const stage = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width, venue.depth),
      new THREE.MeshStandardMaterial({ color: "#3a342c" }),
    );
    stage.rotation.x = -Math.PI / 2;
    const stageCenter = mvrToThree(0, venue.depth / 2, 0);
    stage.position.set(stageCenter[0], stageCenter[1], stageCenter[2]);
    stage.receiveShadow = true;
    const audience = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width, venue.audience_depth),
      new THREE.MeshStandardMaterial({ color: "#2a3142" }),
    );
    audience.rotation.x = -Math.PI / 2;
    const audienceCenter = mvrToThree(0, -venue.audience_depth / 2, 0);
    audience.position.set(audienceCenter[0], audienceCenter[1], audienceCenter[2]);
    const spanY = venue.depth + venue.audience_depth;
    const box = new THREE.Mesh(
      new THREE.BoxGeometry(venue.width, venue.height, spanY),
      new THREE.MeshBasicMaterial({ color: "#8d93a3", wireframe: true }),
    );
    const boxCenter = mvrToThree(0, (venue.depth - venue.audience_depth) / 2, venue.height / 2);
    box.position.set(boxCenter[0], boxCenter[1], boxCenter[2]);
    room.add(stage, audience, box);
  }

  function fixtureKeyOf(next: RigDocument, selected: number | null): string {
    return [
      next.venue.width,
      next.venue.depth,
      next.venue.height,
      next.venue.audience_depth,
      selected,
      ...next.fixtures.map(
        (fixture) =>
          `${fixture.id}:${fixture.placement.x}:${fixture.placement.y}:${fixture.placement.z}:${fixture.placement.rx}:${fixture.placement.ry}:${fixture.placement.rz}:${fixture.placement.hanging}:${fixture.role}`,
      ),
    ].join("|");
  }

  function rebuildFixtures(next: RigDocument, selected: number | null): void {
    bodies.clear();
    bodyById.clear();
    for (const fixture of next.fixtures) {
      const height = fixture.placement.hanging ? 0.28 : 0.45;
      const mesh = new THREE.Mesh(
        fixture.placement.hanging ? new THREE.BoxGeometry(0.35, height, 0.35) : new THREE.CylinderGeometry(0.16, 0.2, height, 10),
        new THREE.MeshStandardMaterial({
          color: fixture.id === selected ? "#f2c14e" : "#d7dbe6",
        }),
      );
      const at = mvrToThree(fixture.placement.x, fixture.placement.y, fixture.placement.z);
      mesh.position.set(at[0], at[1], at[2]);
      mesh.userData.fixtureId = fixture.id;
      bodies.add(mesh);
      bodyById.set(fixture.id, mesh);
    }
  }

  function updateBeams(nextBeams: readonly BeamView[], time: number): void {
    const seen = new Set<number>();
    for (const beam of nextBeams) {
      seen.add(beam.fixtureId);
      let mesh = beamById.get(beam.fixtureId);
      if (mesh === undefined) {
        mesh = new THREE.Mesh(
          new THREE.ConeGeometry(0.18, 4, 12, 1, true),
          new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.35, side: THREE.DoubleSide, depthWrite: false }),
        );
        beams.add(mesh);
        beamById.set(beam.fixtureId, mesh);
      }
      const material = mesh.material;
      if (material instanceof THREE.MeshBasicMaterial) {
        material.color.setRGB(beam.color[0], beam.color[1], beam.color[2]);
        material.opacity = Math.max(0.05, beam.intensity) * 0.55;
      }
      const flashing = beam.strobeHz > 0 && Math.floor(time * beam.strobeHz * 2) % 2 === 1;
      mesh.visible = beam.intensity > 0.02 && !flashing;
      const direction = mvrToThree(beam.direction[0], beam.direction[1], beam.direction[2]);
      const dir = new THREE.Vector3(direction[0], direction[1], direction[2]);
      if (dir.lengthSq() < 1e-8) {
        dir.set(0, -1, 0);
      }
      dir.normalize();
      const origin = mvrToThree(beam.origin[0], beam.origin[1], beam.origin[2]);
      const length = 4;
      mesh.position.set(origin[0] + dir.x * (length / 2), origin[1] + dir.y * (length / 2), origin[2] + dir.z * (length / 2));
      mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
    }
    for (const [id, mesh] of beamById) {
      if (!seen.has(id)) {
        beams.remove(mesh);
        mesh.geometry.dispose();
        beamById.delete(id);
      }
    }
  }

  function setPointer(event: PointerEvent): void {
    const rect = canvas.getBoundingClientRect();
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
  }

  function onPointerDown(event: PointerEvent): void {
    if (rig === null) {
      return;
    }
    setPointer(event);
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(bodies.children, false);
    const hit = hits[0]?.object;
    const id = hit?.userData.fixtureId;
    if (typeof id !== "number") {
      hooks.onSelect(null);
      return;
    }
    const fixture = rig.fixtures.find((item) => item.id === id);
    if (fixture === undefined) {
      return;
    }
    dragging = { id, z: fixture.placement.z };
    controls.enabled = false;
    hooks.onSelect(id);
    canvas.setPointerCapture(event.pointerId);
  }

  function onPointerMove(event: PointerEvent): void {
    if (dragging === null) {
      return;
    }
    setPointer(event);
    raycaster.setFromCamera(pointer, camera);
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -dragging.z);
    const point = new THREE.Vector3();
    if (raycaster.ray.intersectPlane(plane, point) === null) {
      return;
    }
    const mesh = bodyById.get(dragging.id);
    if (mesh !== undefined) {
      mesh.position.x = point.x;
      mesh.position.z = point.z;
    }
  }

  function onPointerUp(event: PointerEvent): void {
    if (dragging === null) {
      return;
    }
    const mesh = bodyById.get(dragging.id);
    const id = dragging.id;
    dragging = null;
    controls.enabled = true;
    if (mesh === undefined) {
      return;
    }
    hooks.onMove(id, mesh.position.x, -mesh.position.z);
    if (canvas.hasPointerCapture(event.pointerId)) {
      canvas.releasePointerCapture(event.pointerId);
    }
  }

  canvas.addEventListener("pointerdown", onPointerDown);
  canvas.addEventListener("pointermove", onPointerMove);
  canvas.addEventListener("pointerup", onPointerUp);
  canvas.addEventListener("pointercancel", onPointerUp);

  function tick(): void {
    frame = requestAnimationFrame(tick);
    const time = performance.now() / 1000;
    for (const mesh of beamById.values()) {
      const hz = mesh.userData.strobeHz;
      if (typeof hz === "number" && hz > 0) {
        mesh.visible = mesh.userData.lit === true && Math.floor(time * hz * 2) % 2 === 0;
      }
    }
    controls.update();
    renderer.render(scene, camera);
  }

  function setRig(
    next: RigDocument | null,
    frames: Readonly<Record<number, readonly number[]>>,
    selected: number | null,
  ): void {
    rig = next;
    if (next === null) {
      bodies.clear();
      beams.clear();
      bodyById.clear();
      beamById.clear();
      fixtureKey = "";
      return;
    }
    const key = fixtureKeyOf(next, selected);
    if (key !== fixtureKey) {
      fixtureKey = key;
      rebuildRoom(next);
      rebuildFixtures(next, selected);
    }
    const decoded = beamsFromRig(next, frames);
    updateBeams(decoded, performance.now() / 1000);
    for (const beam of decoded) {
      const mesh = beamById.get(beam.fixtureId);
      if (mesh !== undefined) {
        mesh.userData.strobeHz = beam.strobeHz;
        mesh.userData.lit = beam.intensity > 0.02;
      }
    }
  }

  frame = requestAnimationFrame(tick);

  return {
    supported: true,
    setRig,
    dispose(): void {
      cancelAnimationFrame(frame);
      observer.disconnect();
      canvas.removeEventListener("pointerdown", onPointerDown);
      canvas.removeEventListener("pointermove", onPointerMove);
      canvas.removeEventListener("pointerup", onPointerUp);
      canvas.removeEventListener("pointercancel", onPointerUp);
      controls.dispose();
      renderer.dispose();
    },
  };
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
