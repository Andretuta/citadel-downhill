// Hex (sRGB display) -> linear vec3 constant nodes. Colour math runs in linear.
import { Color } from 'three/webgpu';
import { vec3 } from 'three/tsl';

/* eslint-disable @typescript-eslint/no-explicit-any */
const cache = new Map<number, any>();

/** Linear-space constant for an sRGB hex. */
export function col(hex: number, gain = 1): any {
  const key = hex * 1000 + Math.round(gain * 100);
  let v = cache.get(key);
  if (!v) {
    const c = new Color(hex); // ColorManagement converts sRGB hex -> linear working space
    v = vec3(c.r * gain, c.g * gain, c.b * gain);
    cache.set(key, v);
  }
  return v;
}

export function linear(hex: number): [number, number, number] {
  const c = new Color(hex);
  return [c.r, c.g, c.b];
}
