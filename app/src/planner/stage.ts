/**
 * Three.js DJ dance floor & live lighting simulator (ADR-032, ADR-035, ADR-036).
 *
 * Fixtures sit freely in MVR metres without forced trusses or stands.
 * Volumetric beam shaders, floor light pools, glowing lenses and atmospheric
 * haze react directly to decoded preview/0.1 DMX frames (or a steady idle look
 * before frames arrive). Strobe animation is always capped at <= 10 Hz.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { TransformControls } from "three/addons/controls/TransformControls.js";
import {
  floorHit,
  mvrToThree,
  presentationBeams,
  smokeLevel,
  type BeamView,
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

const BEAM_VERTEX = `
  varying float vHeight;
  varying vec3 vNormalDir;
  varying vec3 vViewDir;

  void main() {
    vHeight = clamp(position.y, 0.0, 1.0);
    vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
    vNormalDir = normalize(normalMatrix * normal);
    vViewDir = normalize(-mvPosition.xyz);
    gl_Position = projectionMatrix * mvPosition;
  }
`;

const BEAM_FRAGMENT = `
  uniform vec3 uColor;
  uniform float uIntensity;
  uniform float uHaze;
  varying float vHeight;
  varying vec3 vNormalDir;
  varying vec3 vViewDir;

  void main() {
    float axial = pow(1.0 - vHeight, 1.45);
    float edge = pow(abs(dot(normalize(vNormalDir), normalize(vViewDir))), 1.35);
    float core = smoothstep(0.0, 0.08, vHeight);
    float alpha = axial * edge * (0.28 + 0.72 * core) * uIntensity * (0.58 + 0.42 * uHaze);
    gl_FragColor = vec4(uColor, clamp(alpha, 0.0, 0.92));
  }
`;

const POOL_VERTEX = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const POOL_FRAGMENT = `
  uniform vec3 uColor;
  uniform float uIntensity;
  varying vec2 vUv;

  void main() {
    vec2 centered = (vUv - 0.5) * 2.0;
    float r2 = dot(centered, centered);
    float falloff = exp(-r2 * 4.2) * smoothstep(1.0, 0.35, sqrt(r2));
    gl_FragColor = vec4(uColor, clamp(falloff * uIntensity * 0.48, 0.0, 0.65));
  }
`;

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

  renderer.setClearColor("#070a10");
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#070a10");
  const camera = new THREE.PerspectiveCamera(42, 1, 0.05, 200);
  camera.position.set(6.2, 4.6, 7.2);
  const controls = new OrbitControls(camera, canvas);
  controls.target.set(0, 1.5, -1.6);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 2;
  controls.maxDistance = 28;

  const room = new THREE.Group();
  const guides = new THREE.Group();
  const bodies = new THREE.Group();
  const pools = new THREE.Group();
  const beams = new THREE.Group();
  scene.add(room, guides, pools, bodies, beams);

  scene.add(new THREE.AmbientLight("#b9c8e6", 0.42));
  scene.add(new THREE.HemisphereLight("#b8cdf2", "#141822", 0.38));
  const keyLight = new THREE.DirectionalLight("#e6f0ff", 0.72);
  keyLight.position.set(5, 9, 6);
  scene.add(keyLight);

  // Atmospheric haze disk over the dance floor (boosted when smoke is active).
  const hazeMaterial = createPoolMaterial(new THREE.Color("#88b7e8"), 0);
  const hazeMesh = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), hazeMaterial);
  hazeMesh.rotation.x = -Math.PI / 2;
  hazeMesh.position.set(0, 0.45, -1.2);
  hazeMesh.visible = false;
  scene.add(hazeMesh);

  const transform = new TransformControls(camera, canvas);
  transform.setMode("translate");
  transform.setSize(1.05);
  scene.add(transform.getHelper());

  let dragging = false;
  let dragMoved = false;
  let currentHaze = 0.25;
  let targetHaze = 0.25;

  const bodyById = new Map<number, THREE.Group>();
  const lensById = new Map<number, THREE.Mesh>();
  const beamById = new Map<number, THREE.Mesh>();
  const poolById = new Map<number, THREE.Mesh>();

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
    updateSelectionGuide(object.position);
  });

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let rig: RigDocument | null = null;
  let structureKey = "";
  let editable = true;
  let selectedId: number | null = null;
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
    const totalDepth = venue.depth + venue.audience_depth;
    const centerY = (venue.depth - venue.audience_depth) / 2;

    // Unified dark club dance floor (no theatre proscenium step or forced trusses).
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width, totalDepth),
      new THREE.MeshStandardMaterial({ color: "#101622", roughness: 0.78, metalness: 0.14 }),
    );
    floor.rotation.x = -Math.PI / 2;
    const floorAt = mvrToThree(0, centerY, 0);
    floor.position.set(floorAt[0], 0, floorAt[2]);

    // Subtle highlighted main dance-floor zone in front of the DJ booth.
    const zoneDepth = Math.max(2.5, venue.depth * 0.72);
    const danceZone = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width * 0.88, zoneDepth),
      new THREE.MeshStandardMaterial({ color: "#151d2d", roughness: 0.7, metalness: 0.16 }),
    );
    danceZone.rotation.x = -Math.PI / 2;
    const zoneAt = mvrToThree(0, zoneDepth / 2, 0);
    danceZone.position.set(zoneAt[0], 0.005, zoneAt[2]);

    // Subtle spatial reference grid on the floor.
    const grid = new THREE.GridHelper(
      Math.max(venue.width, totalDepth),
      16,
      "#293750",
      "#182233",
    );
    grid.position.set(floorAt[0], 0.008, floorAt[2]);

    // Clean back wall behind the DJ booth.
    const backWall = new THREE.Mesh(
      new THREE.PlaneGeometry(venue.width, venue.height),
      new THREE.MeshStandardMaterial({ color: "#121824", roughness: 0.92 }),
    );
    const wallAt = mvrToThree(0, venue.depth, venue.height / 2);
    backWall.position.set(wallAt[0], wallAt[1], wallAt[2]);

    room.add(floor, danceZone, grid, backWall);
    addDjBooth(room, venue.depth);
  }

  function updateSelectionGuide(position: THREE.Vector3 | null): void {
    disposeGroup(guides);
    if (position === null || position.y <= 0.08) {
      return;
    }
    const points = [new THREE.Vector3(position.x, 0.02, position.z), position.clone()];
    const lineGeo = new THREE.BufferGeometry().setFromPoints(points);
    const lineMat = new THREE.LineBasicMaterial({ color: "#22d3ee", transparent: true, opacity: 0.55 });
    const line = new THREE.Line(lineGeo, lineMat);

    const ring = new THREE.Mesh(
      new THREE.RingGeometry(0.14, 0.19, 24),
      new THREE.MeshBasicMaterial({ color: "#22d3ee", transparent: true, opacity: 0.65, side: THREE.DoubleSide }),
    );
    ring.rotation.x = -Math.PI / 2;
    ring.position.set(position.x, 0.018, position.z);
    guides.add(line, ring);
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
    lensById.clear();
    const profiles = new Map(next.library.map((item) => [item.key, item.fixture_class]));
    for (const fixture of next.fixtures) {
      const group = new THREE.Group();
      group.userData.fixtureId = fixture.id;
      const kind = profiles.get(fixture.profile_key) ?? "";
      const isSelected = fixture.id === selected;
      const lens = addBody(group, kind, isSelected, fixture.placement.hanging);
      if (lens !== null) {
        lensById.set(fixture.id, lens);
      }
      // Keep the scene clean: full label only on the selected fixture.
      if (isSelected) {
        const label = makeLabel(fixture.label);
        if (label !== null) {
          group.add(label);
        }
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
      updateSelectionGuide(selectedId !== null ? (bodyById.get(selectedId)?.position ?? null) : null);
      return;
    }
    const group = bodyById.get(selectedId);
    if (group === undefined) {
      transform.detach();
      updateSelectionGuide(null);
      return;
    }
    transform.attach(group);
    updateSelectionGuide(group.position);
  }

  function updateBeams(nextBeams: readonly BeamView[], profiles: ReadonlyMap<number, string>): void {
    const seen = new Set<number>();
    for (const beam of nextBeams) {
      seen.add(beam.fixtureId);
      const kind = profiles.get(beam.fixtureId) ?? "";
      let mesh = beamById.get(beam.fixtureId);
      if (mesh === undefined) {
        mesh = new THREE.Mesh(createBeamGeometry(), createBeamMaterial());
        beams.add(mesh);
        beamById.set(beam.fixtureId, mesh);
      }

      const direction = mvrToThree(beam.direction[0], beam.direction[1], beam.direction[2]);
      const dir = new THREE.Vector3(direction[0], direction[1], direction[2]);
      if (dir.lengthSq() < 1e-8) {
        dir.set(0, -1, 0);
      }
      dir.normalize();

      const draggedObject = dragging ? transform.object : null;
      const isDragged =
        draggedObject !== null &&
        draggedObject !== undefined &&
        draggedObject.userData.fixtureId === beam.fixtureId;
      const effectiveOriginMvr: [number, number, number] = isDragged
        ? [draggedObject.position.x, -draggedObject.position.z, draggedObject.position.y]
        : beam.origin;

      const hit = floorHit(effectiveOriginMvr, beam.direction);
      const shape = beamShape(kind);
      const desiredLength = shape.length * (0.55 + Math.min(beam.intensity, 1) * 0.45);
      const length = hit !== null ? Math.min(desiredLength, hit.distance) : desiredLength;
      const radiusAtEnd = shape.radius * (length / Math.max(shape.length, 0.1));
      mesh.scale.set(Math.max(radiusAtEnd, 0.1), Math.max(length, 0.05), Math.max(radiusAtEnd, 0.1));

      if (isDragged) {
        mesh.position.copy(draggedObject.position);
      } else {
        const origin = mvrToThree(beam.origin[0], beam.origin[1], beam.origin[2]);
        mesh.position.set(origin[0], origin[1], origin[2]);
      }
      mesh.quaternion.setFromUnitVectors(UP, dir);

      const lit = beam.intensity > 0.02;
      const mat = mesh.material;
      if (mat instanceof THREE.ShaderMaterial) {
        (mat.uniforms.uColor.value as THREE.Color).setRGB(beam.color[0], beam.color[1], beam.color[2]);
        mat.uniforms.uIntensity.value = lit ? 0.22 + beam.intensity * 0.78 : 0;
        mat.uniforms.uHaze.value = currentHaze;
      }
      mesh.userData.strobeHz = beam.strobeHz;
      mesh.userData.lit = lit;

      // Update glowing lens on the fixture housing.
      const lens = lensById.get(beam.fixtureId);
      if (lens !== undefined && lens.material instanceof THREE.MeshBasicMaterial) {
        if (lit) {
          lens.material.color.setRGB(
            0.35 + beam.color[0] * 0.65,
            0.35 + beam.color[1] * 0.65,
            0.35 + beam.color[2] * 0.65,
          );
        } else {
          lens.material.color.set("#1f2736");
        }
        lens.userData.strobeHz = beam.strobeHz;
        lens.userData.lit = lit;
      }

      // Floor light pool right where the beam strikes the dance floor.
      let pool = poolById.get(beam.fixtureId);
      if (hit !== null && lit) {
        if (pool === undefined) {
          pool = new THREE.Mesh(
            new THREE.PlaneGeometry(2, 2),
            createPoolMaterial(new THREE.Color(beam.color[0], beam.color[1], beam.color[2]), beam.intensity),
          );
          pool.rotation.x = -Math.PI / 2;
          pools.add(pool);
          poolById.set(beam.fixtureId, pool);
        }
        const hitThree = mvrToThree(hit.point[0], hit.point[1], 0);
        pool.position.set(hitThree[0], 0.015, hitThree[2]);
        const poolRadius = Math.max(0.45, radiusAtEnd * 1.45);
        pool.scale.set(poolRadius, poolRadius, 1);
        if (pool.material instanceof THREE.ShaderMaterial) {
          (pool.material.uniforms.uColor.value as THREE.Color).setRGB(beam.color[0], beam.color[1], beam.color[2]);
          pool.material.uniforms.uIntensity.value = beam.intensity;
        }
        pool.userData.strobeHz = beam.strobeHz;
        pool.userData.lit = true;
      } else if (pool !== undefined) {
        pool.visible = false;
        pool.userData.lit = false;
      }
    }

    for (const [id, mesh] of beamById) {
      if (!seen.has(id)) {
        beams.remove(mesh);
        mesh.geometry.dispose();
        disposeMaterial(mesh.material);
        beamById.delete(id);
      }
    }
    for (const [id, pool] of poolById) {
      if (!seen.has(id)) {
        pools.remove(pool);
        pool.geometry.dispose();
        disposeMaterial(pool.material);
        poolById.delete(id);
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

  function strobeVisible(mesh: THREE.Object3D, time: number): boolean {
    const rawHz = mesh.userData.strobeHz;
    const hz = typeof rawHz === "number" ? Math.min(Math.max(rawHz, 0), 10) : 0;
    const lit = mesh.userData.lit === true;
    return hz > 0 ? lit && Math.sin(time * hz * Math.PI * 2) > 0 : lit;
  }

  function tick(): void {
    frame = requestAnimationFrame(tick);
    const time = performance.now() / 1000;
    currentHaze += (targetHaze - currentHaze) * 0.08;

    hazeMesh.visible = currentHaze > 0.3;
    hazeMaterial.uniforms.uIntensity.value = Math.max(0, (currentHaze - 0.25) * 0.55);

    for (const [id, mesh] of beamById) {
      const visible = strobeVisible(mesh, time);
      mesh.visible = visible;
      if (mesh.material instanceof THREE.ShaderMaterial) {
        mesh.material.uniforms.uHaze.value = currentHaze;
      }
      const pool = poolById.get(id);
      if (pool !== undefined) {
        pool.visible = visible && pool.userData.lit === true;
      }
      const lens = lensById.get(id);
      if (lens !== undefined) {
        lens.visible = true;
        if (lens.material instanceof THREE.MeshBasicMaterial && mesh.userData.strobeHz > 0) {
          lens.material.opacity = visible ? 1 : 0.2;
        }
      }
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
      disposeGroup(guides);
      disposeGroup(bodies);
      disposeGroup(pools);
      disposeGroup(beams);
      bodyById.clear();
      lensById.clear();
      beamById.clear();
      poolById.clear();
      structureKey = "";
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
    attachGizmo();
    const smoke = smokeLevel(next, frames);
    targetHaze = 0.25 + smoke * 0.75;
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
      disposeGroup(guides);
      disposeGroup(bodies);
      disposeGroup(pools);
      disposeGroup(beams);
      hazeMesh.geometry.dispose();
      hazeMaterial.dispose();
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

export function createBeamMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color("#ffffff") },
      uIntensity: { value: 0.5 },
      uHaze: { value: 0.25 },
    },
    vertexShader: BEAM_VERTEX,
    fragmentShader: BEAM_FRAGMENT,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
}

function createPoolMaterial(color: THREE.Color, intensity: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: color },
      uIntensity: { value: intensity },
    },
    vertexShader: POOL_VERTEX,
    fragmentShader: POOL_FRAGMENT,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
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

function addDjBooth(parent: THREE.Group, depth: number): void {
  const booth = new THREE.Group();
  const deskMat = new THREE.MeshStandardMaterial({ color: "#192234", roughness: 0.5, metalness: 0.35 });
  const desk = new THREE.Mesh(new THREE.BoxGeometry(1.9, 1.02, 0.72), deskMat);
  desk.position.y = 0.51;

  // Subtle aurora accent strip on the front of the DJ booth.
  const trim = new THREE.Mesh(
    new THREE.BoxGeometry(1.76, 0.04, 0.02),
    new THREE.MeshBasicMaterial({ color: "#22d3ee" }),
  );
  trim.position.set(0, 0.94, 0.37);

  // Twin jog platter accents on the deck top so DJ orientation is unmistakable.
  const platterGeo = new THREE.CylinderGeometry(0.16, 0.16, 0.03, 20);
  const deckA = new THREE.Mesh(platterGeo, new THREE.MeshBasicMaterial({ color: "#22d3ee" }));
  deckA.position.set(-0.46, 1.04, 0);
  const deckB = new THREE.Mesh(platterGeo.clone(), new THREE.MeshBasicMaterial({ color: "#a855f7" }));
  deckB.position.set(0.46, 1.04, 0);

  booth.add(desk, trim, deckA, deckB);
  const at = mvrToThree(0, Math.max(1.2, depth * 0.86), 0);
  booth.position.set(at[0], 0, at[2]);
  parent.add(booth);
}

function addBody(group: THREE.Group, kind: string, selected: boolean, hanging: boolean): THREE.Mesh | null {
  const color = selected ? "#22d3ee" : bodyColor(kind);
  const material = new THREE.MeshStandardMaterial({ color, roughness: 0.38, metalness: 0.35 });
  const sign = hanging ? -1 : 1;
  if (kind === "moving_head") {
    const base = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.08, 0.22), material);
    const yoke = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.12, 0.08), material);
    yoke.position.y = sign * 0.1;
    const head = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.13, 0.24, 16), material);
    head.position.y = sign * 0.22;
    const lens = new THREE.Mesh(
      new THREE.CircleGeometry(0.085, 18),
      new THREE.MeshBasicMaterial({ color: "#e6f7ff", transparent: true }),
    );
    lens.rotation.x = hanging ? Math.PI / 2 : -Math.PI / 2;
    lens.position.set(0, sign * 0.35, 0);
    group.add(base, yoke, head, lens);
    return lens;
  }
  if (kind === "strobe") {
    const bar = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.14, 0.18), material);
    const face = new THREE.Mesh(
      new THREE.BoxGeometry(0.58, 0.04, 0.08),
      new THREE.MeshBasicMaterial({ color: "#f6f8fc", transparent: true }),
    );
    face.position.y = sign * 0.08;
    group.add(bar, face);
    return face;
  }
  if (kind === "smoke") {
    const body = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.24, 0.3), material);
    group.add(body);
    return null;
  }
  const radius = kind === "wash" ? 0.21 : 0.14;
  const can = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius * 0.84, 0.26, 18), material);
  const lens = new THREE.Mesh(
    new THREE.CircleGeometry(radius * 0.74, 18),
    new THREE.MeshBasicMaterial({ color: "#ffe7c2", transparent: true }),
  );
  lens.rotation.x = hanging ? Math.PI / 2 : -Math.PI / 2;
  lens.position.y = sign * 0.14;
  group.add(can, lens);
  return lens;
}

function bodyColor(kind: string): string {
  if (kind === "wash") {
    return "#3b475e";
  }
  if (kind === "moving_head") {
    return "#232c3d";
  }
  if (kind === "strobe") {
    return "#475569";
  }
  if (kind === "dimmer") {
    return "#3d4657";
  }
  if (kind === "smoke") {
    return "#334155";
  }
  return "#2e394d";
}

function beamShape(kind: string): { radius: number; length: number } {
  if (kind === "moving_head") {
    return { radius: 0.22, length: 5.8 };
  }
  if (kind === "strobe") {
    return { radius: 1.25, length: 3.0 };
  }
  if (kind === "wash") {
    return { radius: 0.92, length: 4.8 };
  }
  if (kind === "dimmer") {
    return { radius: 0.6, length: 3.6 };
  }
  return { radius: 0.52, length: 4.6 };
}

function makeLabel(text: string): THREE.Sprite | null {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 64;
  const context = canvas.getContext("2d");
  if (context === null) {
    return null;
  }
  context.fillStyle = "rgba(8, 11, 17, 0.86)";
  context.fillRect(10, 12, 236, 40);
  context.strokeStyle = "rgba(34, 211, 238, 0.65)";
  context.lineWidth = 3;
  context.strokeRect(10, 12, 236, 40);
  context.fillStyle = "#eef2f9";
  context.font = "600 24px sans-serif";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(text, 128, 32);
  const texture = new THREE.CanvasTexture(canvas);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false }));
  sprite.scale.set(0.76, 0.19, 1);
  sprite.position.set(0, 0.34, 0);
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
  if (object instanceof THREE.Line || object instanceof THREE.LineSegments) {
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
