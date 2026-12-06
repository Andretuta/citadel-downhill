// Three-band gouache ramp with antialiased band edges (GAME_DESIGN §1.5 "Diffuse ramp").
import { Fn, fwidth, clamp, smoothstep, float, vec3, dot, max, min, floor } from 'three/tsl';

/* eslint-disable @typescript-eslint/no-explicit-any */
type N = any;

/** Antialiased step: 0 below edge, 1 above, ramp width from screen derivatives. */
export const stepAA = Fn(([edge, x]: [N, N]) => {
  const w = clamp(fwidth(x), 0.02, 0.06);
  return smoothstep(edge.sub(w), edge.add(w), x);
});

/** Returns vec3(bandA, bandB, bandC). */
export const bands = Fn(([k]: [N]) => {
  const a = stepAA(float(0.3), k);
  const b = max(stepAA(float(0.02), k).sub(a), 0);
  const c = max(float(1).sub(a).sub(b), 0);
  return vec3(a, b, c);
});

/** Posterize a 0..1 value into n flat steps (index 0..n-1). */
export const posterize = (x: N, n: number) => min(floor(clamp(x, 0, 0.9999).mul(n)), n - 1);

export const ndotl = (n: N, l: N) => dot(n, l);
