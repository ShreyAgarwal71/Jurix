import * as THREE from "three";

const SIZE = 1024;
const LIGHT = [126, 52, 24];
const DARK = [30, 9, 4];

function hash(x: number, y: number, seed: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453;
  return n - Math.floor(n);
}

// Value noise that repeats every `period` cells across x, so the grain meets itself where the
// texture wraps around a turned part.
function noise(x: number, y: number, period: number, seed: number): number {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const xf = x - xi;
  const yf = y - yi;
  const u = xf * xf * (3 - 2 * xf);
  const v = yf * yf * (3 - 2 * yf);
  const x0 = ((xi % period) + period) % period;
  const x1 = (x0 + 1) % period;
  const a = hash(x0, yi, seed);
  const b = hash(x1, yi, seed);
  const c = hash(x0, yi + 1, seed);
  const d = hash(x1, yi + 1, seed);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}

export type WoodTextures = { map: THREE.CanvasTexture; bump: THREE.CanvasTexture };

// Paints a mahogany grain and its matching height map: wide wavy growth bands, long streaks and
// short dark pores, all running along the length of the part.
export function createWoodTextures(): WoodTextures {
  const color = document.createElement("canvas");
  const height = document.createElement("canvas");
  color.width = color.height = height.width = height.height = SIZE;
  const colorContext = color.getContext("2d")!;
  const heightContext = height.getContext("2d")!;
  const colorData = colorContext.createImageData(SIZE, SIZE);
  const heightData = heightContext.createImageData(SIZE, SIZE);

  for (let y = 0; y < SIZE; y++) {
    const v = y / SIZE;
    for (let x = 0; x < SIZE; x++) {
      const u = x / SIZE;
      const warp = noise(u * 5, v * 1.5, 5, 1) * 1.4 + noise(u * 13, v * 3, 13, 2) * 0.5;
      const band = 0.5 + 0.5 * Math.sin((u * 11 + warp * 1.6) * Math.PI * 2);
      const streak = noise(u * 160, v * 4, 160, 3);
      const fine = noise(u * 420, v * 14, 420, 4);
      const line = Math.pow(noise(u * 90, v * 2.5, 90, 6), 3);
      const tone = Math.max(0, 0.16 * Math.pow(band, 1.5) + 0.5 * streak + 0.34 * fine - 0.3 * line);
      const poreNoise = noise(u * 600, v * 46, 600, 5);
      const pore = poreNoise > 0.8 ? (poreNoise - 0.8) * 5 : 0;
      const shade = 1 - 0.4 * pore;
      const i = (y * SIZE + x) * 4;
      colorData.data[i] = (DARK[0] + (LIGHT[0] - DARK[0]) * tone) * shade;
      colorData.data[i + 1] = (DARK[1] + (LIGHT[1] - DARK[1]) * tone) * shade;
      colorData.data[i + 2] = (DARK[2] + (LIGHT[2] - DARK[2]) * tone) * shade;
      colorData.data[i + 3] = 255;
      const level = (0.45 + 0.35 * streak + 0.2 * fine) * (1 - 0.7 * pore) * 255;
      heightData.data[i] = heightData.data[i + 1] = heightData.data[i + 2] = level;
      heightData.data[i + 3] = 255;
    }
  }
  colorContext.putImageData(colorData, 0, 0);
  heightContext.putImageData(heightData, 0, 0);

  const map = new THREE.CanvasTexture(color);
  map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(height);
  for (const texture of [map, bump]) {
    texture.wrapS = THREE.RepeatWrapping;
    texture.wrapT = THREE.MirroredRepeatWrapping;
    texture.anisotropy = 8;
  }
  return { map, bump };
}
