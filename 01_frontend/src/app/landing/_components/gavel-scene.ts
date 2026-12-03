import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { createWoodTextures } from "./wood";

const CAMERA_DISTANCE = 14;
const FIELD_OF_VIEW = 30;
const REFERENCE_HEIGHT = 7.5;
const GRIP_TO_HEAD = 3.3;
const HEAD_SCALE = 0.9;
const HEAD_HALF = 0.92;
const BLOCK_HEIGHT = 0.34;
const STRIKE_SCALE = 0.7;
const LIFT_ANGLE = 1.05;

// What the page animates. x and y are fractions of half the viewport (0 is the centre, 1 the
// edge, with x capped on wide windows so the gavel stays near the text) and s is the size against
// the viewport height. strike moves the gavel from that free
// pose onto the sound block, lift raises it for the swing, block brings the sound block in.
export type GavelPose = {
  x: number;
  y: number;
  rx: number;
  ry: number;
  rz: number;
  s: number;
  free: number;
  strike: number;
  lift: number;
  block: number;
  tilt: number;
  shake: number;
};

export type GavelScene = {
  pose: GavelPose;
  blockView: () => { x: number; y: number };
  setPointer: (x: number, y: number) => void;
  dispose: () => void;
};

function points(pairs: number[][]): THREE.Vector2[] {
  return pairs.map(([radius, y]) => new THREE.Vector2(radius, y));
}

// Rounds a turned profile by cutting its corners, keeping both ends where they are.
function soften(profile: THREE.Vector2[], passes: number): THREE.Vector2[] {
  let current = profile;
  for (let pass = 0; pass < passes; pass++) {
    const next = [current[0]];
    for (let i = 0; i < current.length - 1; i++) {
      const a = current[i];
      const b = current[i + 1];
      next.push(new THREE.Vector2(a.x * 0.75 + b.x * 0.25, a.y * 0.75 + b.y * 0.25));
      next.push(new THREE.Vector2(a.x * 0.25 + b.x * 0.75, a.y * 0.25 + b.y * 0.75));
    }
    next.push(current[current.length - 1]);
    current = next;
  }
  return current;
}

// Half of the head, from the brass band outwards: a thin bead, a groove, the wide bead, a second
// groove, the end cap and the ring cut into the striking face.
const HEAD_HALF_PROFILE = [
  [0.5, 0.0],
  [0.5, 0.3],
  [0.55, 0.33],
  [0.575, 0.37],
  [0.55, 0.41],
  [0.47, 0.43],
  [0.47, 0.46],
  [0.6, 0.5],
  [0.665, 0.58],
  [0.665, 0.66],
  [0.6, 0.74],
  [0.49, 0.77],
  [0.49, 0.8],
  [0.59, 0.83],
  [0.625, 0.88],
  [0.625, 0.94],
  [0.585, 0.99],
  [0.5, 1.012],
  [0.46, 1.004],
  [0.44, 0.984],
  [0.42, 0.996],
];

// The handle by distance from the centre of the head: two collar beads, the thin neck, the
// swelling grip, and the groove before the pommel.
const HANDLE_PROFILE = [
  [0.17, 0.0],
  [0.17, 0.5],
  [0.235, 0.55],
  [0.255, 0.61],
  [0.235, 0.67],
  [0.17, 0.71],
  [0.17, 0.75],
  [0.21, 0.79],
  [0.225, 0.85],
  [0.21, 0.91],
  [0.15, 0.97],
  [0.132, 1.08],
  [0.14, 1.5],
  [0.17, 2.1],
  [0.205, 2.7],
  [0.235, 3.2],
  [0.245, 3.6],
  [0.225, 3.92],
  [0.16, 4.04],
  [0.16, 4.09],
  [0.215, 4.15],
  [0.225, 4.26],
  [0.2, 4.38],
  [0.12, 4.47],
  [0.0, 4.5],
];

const BLOCK_PROFILE = [
  [0.0, 0.0],
  [1.02, 0.0],
  [1.1, 0.03],
  [1.1, 0.1],
  [1.0, 0.13],
  [1.0, 0.17],
  [1.08, 0.21],
  [1.08, 0.3],
  [1.03, 0.335],
  [0.96, 0.34],
];

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

// Builds the gavel and its sound block on the given canvas and draws them every frame from
// `pose`, which the page animates.
export function createGavelScene(canvas: HTMLCanvasElement, still: boolean): GavelScene {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.95;
  renderer.shadowMap.enabled = true;

  const scene = new THREE.Scene();
  const environmentSource = new RoomEnvironment();
  const generator = new THREE.PMREMGenerator(renderer);
  const environment = generator.fromScene(environmentSource, 0.04);
  scene.environment = environment.texture;
  scene.environmentIntensity = 0.65;

  const camera = new THREE.PerspectiveCamera(FIELD_OF_VIEW, 1, 0.1, 100);
  camera.position.z = CAMERA_DISTANCE;

  const key = new THREE.DirectionalLight(0xfff0dc, 2.4);
  key.position.set(-5, 8, 9);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.camera.left = key.shadow.camera.bottom = -8;
  key.shadow.camera.right = key.shadow.camera.top = 8;
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.02;
  key.shadow.radius = 5;
  const rim = new THREE.DirectionalLight(0xbfd0ff, 0.9);
  rim.position.set(6, 2, -6);
  scene.add(key, rim);

  const wood = createWoodTextures();
  const headMap = wood.map.clone();
  const headBump = wood.bump.clone();
  const faceMap = wood.map.clone();
  const faceBump = wood.bump.clone();
  headMap.repeat.set(2, 1);
  headBump.repeat.set(2, 1);
  faceMap.repeat.set(0.9, 0.22);
  faceBump.repeat.set(0.9, 0.22);
  const textures = [wood.map, wood.bump, headMap, headBump, faceMap, faceBump];

  function woodMaterial(map: THREE.Texture, bump: THREE.Texture): THREE.MeshPhysicalMaterial {
    return new THREE.MeshPhysicalMaterial({
      map,
      bumpMap: bump,
      bumpScale: 0.9,
      roughness: 0.46,
      clearcoat: 0.45,
      clearcoatRoughness: 0.3,
      side: THREE.DoubleSide,
    });
  }
  const handleMaterial = woodMaterial(wood.map, wood.bump);
  const headMaterial = woodMaterial(headMap, headBump);
  const faceMaterial = woodMaterial(faceMap, faceBump);
  const brassMaterial = new THREE.MeshStandardMaterial({
    color: 0xcfa64e,
    metalness: 1,
    roughness: 0.24,
    side: THREE.DoubleSide,
  });
  const floorMaterial = new THREE.ShadowMaterial({ opacity: 0.2 });
  const materials = [handleMaterial, headMaterial, faceMaterial, brassMaterial, floorMaterial];

  const half = points(HEAD_HALF_PROFILE);
  const mirrored = half
    .slice(1)
    .reverse()
    .map((point) => new THREE.Vector2(point.x, -point.y));
  const headGeometry = new THREE.LatheGeometry(soften([...mirrored, ...half], 2), 128);
  const bandGeometry = new THREE.LatheGeometry(
    soften(points([[0.5, -0.3], [0.522, -0.285], [0.526, -0.2], [0.526, 0.2], [0.522, 0.285], [0.5, 0.3]]), 2),
    128,
  );
  const faceGeometry = new THREE.CircleGeometry(0.42, 96);
  const handleGeometry = new THREE.LatheGeometry(
    soften(points(HANDLE_PROFILE.map(([radius, distance]) => [radius, -distance])), 2),
    96,
  );
  const blockGeometry = new THREE.LatheGeometry(soften(points(BLOCK_PROFILE), 2), 128);
  const blockTopGeometry = new THREE.CircleGeometry(0.96, 96);
  const floorGeometry = new THREE.PlaneGeometry(9, 9);
  const geometries = [
    headGeometry,
    bandGeometry,
    faceGeometry,
    handleGeometry,
    blockGeometry,
    blockTopGeometry,
    floorGeometry,
  ];

  const head = new THREE.Group();
  const faceA = new THREE.Mesh(faceGeometry, faceMaterial);
  faceA.rotation.x = -Math.PI / 2;
  faceA.position.y = 0.996;
  const faceB = new THREE.Mesh(faceGeometry, faceMaterial);
  faceB.rotation.x = Math.PI / 2;
  faceB.position.y = -0.996;
  head.add(new THREE.Mesh(headGeometry, headMaterial), new THREE.Mesh(bandGeometry, brassMaterial), faceA, faceB);
  head.rotation.z = Math.PI / 2;
  head.scale.setScalar(HEAD_SCALE);

  const body = new THREE.Group();
  body.add(head, new THREE.Mesh(handleGeometry, handleMaterial));
  body.position.y = GRIP_TO_HEAD;
  const gavel = new THREE.Group();
  gavel.add(body);

  const block = new THREE.Group();
  const blockTop = new THREE.Mesh(blockTopGeometry, faceMaterial);
  blockTop.rotation.x = -Math.PI / 2;
  blockTop.position.y = BLOCK_HEIGHT;
  block.add(new THREE.Mesh(blockGeometry, headMaterial), blockTop);

  const stage = new THREE.Group();
  stage.add(gavel, block);
  stage.traverse((object) => {
    object.castShadow = true;
    object.receiveShadow = true;
  });
  const floor = new THREE.Mesh(floorGeometry, floorMaterial);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  block.add(floor);
  scene.add(stage);

  const pose: GavelPose = { x: 0, y: 0, rx: 0, ry: 0, rz: 0, s: 1, free: 1, strike: 0, lift: 1, block: 0, tilt: 0, shake: 0 };
  const halfHeight = Math.tan((FIELD_OF_VIEW * Math.PI) / 360) * CAMERA_DISTANCE;
  let halfWidth = halfHeight;
  let reach = halfHeight;
  let unit = 1;
  let targetX = 0;
  let targetY = 0;
  let pointerX = 0;
  let pointerY = 0;

  function blockView(): { x: number; y: number } {
    return halfWidth < halfHeight ? { x: -0.36, y: -0.5 } : { x: (-0.26 * reach) / halfWidth, y: -0.62 };
  }

  function resize() {
    const width = canvas.clientWidth || 1;
    const height = canvas.clientHeight || 1;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    halfWidth = halfHeight * camera.aspect;
    reach = Math.min(halfWidth, halfHeight * 1.3);
    unit = ((halfHeight * 2) / REFERENCE_HEIGHT) * Math.min(1, Math.max(0.5, camera.aspect / 1.2));
  }
  resize();
  window.addEventListener("resize", resize);

  let frame = 0;
  function draw(now: number) {
    frame = requestAnimationFrame(draw);
    const time = still ? 0 : now / 1000;
    pointerX += (targetX - pointerX) * 0.06;
    pointerY += (targetY - pointerY) * 0.06;
    const free = still ? 0 : pose.free;

    const freeX = pose.x * reach;
    const freeY = pose.y * halfHeight + Math.sin(time * 0.9) * 0.07 * free * unit;
    const freeRx = pose.rx + pointerY * 0.16 * free + Math.sin(time * 0.7) * 0.03 * free;
    const freeRy = pose.ry + pointerX * 0.32 * free + Math.sin(time * 0.5) * 0.08 * free;

    const view = blockView();
    const strikeScale = STRIKE_SCALE * unit;
    const blockX = view.x * halfWidth;
    const blockY = view.y * halfHeight;
    const strikeX = blockX + GRIP_TO_HEAD * strikeScale;
    const strikeY = blockY + (BLOCK_HEIGHT + HEAD_HALF) * strikeScale;
    const strikeRz = Math.PI / 2 - pose.lift * LIFT_ANGLE;
    const weight = pose.strike;

    gavel.position.set(lerp(freeX, strikeX, weight), lerp(freeY, strikeY, weight), 0);
    gavel.rotation.set(freeRx * (1 - weight), freeRy * (1 - weight), lerp(pose.rz, strikeRz, weight));
    gavel.scale.setScalar(Math.max(0.0001, lerp(pose.s * unit, strikeScale, weight)));
    block.visible = pose.block > 0.001;
    block.position.set(blockX, blockY - (1 - pose.block) * halfHeight * 1.1, 0);
    block.scale.setScalar(strikeScale);
    stage.rotation.x = pose.tilt;
    camera.position.x = Math.sin(now * 0.09) * pose.shake * 0.07;
    camera.position.y = Math.cos(now * 0.071) * pose.shake * 0.07;

    renderer.render(scene, camera);
  }
  frame = requestAnimationFrame(draw);

  return {
    pose,
    blockView,
    setPointer(x, y) {
      targetX = x;
      targetY = y;
    },
    dispose() {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
      for (const geometry of geometries) geometry.dispose();
      for (const material of materials) material.dispose();
      for (const texture of textures) texture.dispose();
      environment.dispose();
      environmentSource.dispose();
      generator.dispose();
      renderer.dispose();
    },
  };
}
